import { useCallback, useEffect, useState } from 'react';

import {
  Activity,
  Database,
  Radio,
  RefreshCw,
  Server,
} from 'lucide-react';

import {
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  StatCard,
  StatusPill,
} from '../components/ui';
import {
  fetchEventStats,
  fetchHealth,
  fetchSystemStatus,
  type SystemStatus,
} from '../Services/api';
import { useWorkerHealth } from '../state/AlertContext';

type HealthPayload = {
  status?: string;
  app_name?: string;
  environment?: string;
};

const REFRESH_INTERVAL_MS = 10_000;

function formatTime(value: string | null | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function SystemHealth() {
  const { cameras, onlineCount } = useWorkerHealth();
  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [databaseReady, setDatabaseReady] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [checkedAt, setCheckedAt] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);

    try {
      const [healthResult, statusResult, statsResult] =
        await Promise.allSettled([
          fetchHealth(),
          fetchSystemStatus(),
          fetchEventStats(),
        ]);

      if (healthResult.status === 'fulfilled') {
        setHealth(healthResult.value as HealthPayload);
      }

      if (statusResult.status === 'fulfilled') {
        setStatus(statusResult.value);
      }

      if (statsResult.status === 'fulfilled') {
        setDatabaseReady(true);
      } else if (healthResult.status === 'fulfilled') {
        setDatabaseReady(false);
      }

      if (healthResult.status === 'rejected') {
        setError('Could not reach the API health endpoint.');
      } else if (statusResult.status === 'rejected') {
        setError('Could not load the worker status feed.');
      } else {
        setError(null);
      }

      setCheckedAt(new Date().toLocaleTimeString());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  const apiOnline = health?.status === 'ok';
  const apiValue = health ? (apiOnline ? 'Online' : 'Degraded') : '—';
  const databaseValue =
    databaseReady === true ? 'Connected' : databaseReady === false ? 'Error' : '—';
  const streamLive = onlineCount > 0;
  const streamValue = streamLive ? 'Live' : 'Idle';
  const workers = status?.workers ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="SYSTEM"
        title="System Health"
        subtitle="Status of the API, data services, and monitoring workers."
        actions={
          <button
            type="button"
            className="button secondary"
            disabled={loading}
            onClick={() => void load()}
          >
            <RefreshCw size={15} />
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
        }
      />

      {error && <ErrorBanner message={error} />}

      <div className="stats-grid">
        <StatCard
          label="API service"
          value={apiValue}
          hint={
            health
              ? `${health.app_name ?? 'API'} · ${health.environment ?? 'unknown'}`
              : 'Awaiting health check'
          }
          icon={<Server size={19} />}
          tone={apiOnline ? 'green' : 'violet'}
        />
        <StatCard
          label="Database"
          value={databaseValue}
          hint={
            databaseReady === null
              ? 'Awaiting connection check'
              : 'Event aggregation query'
          }
          icon={<Database size={19} />}
          tone={databaseReady === false ? 'red' : 'blue'}
        />
        <StatCard
          label="Event stream"
          value={streamValue}
          hint={`${onlineCount} of ${cameras.length} cameras live`}
          icon={<Radio size={19} />}
          tone={streamLive ? 'orange' : 'blue'}
        />
        <StatCard
          label="Online workers"
          value={status?.online_workers ?? 0}
          hint={
            status
              ? `of ${status.worker_count} registered`
              : 'Awaiting worker status'
          }
          icon={<Activity size={19} />}
          tone="green"
        />
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Service checks</h2>
          <p className="section-subtitle">Dependency status reported by the backend</p>
        </div>
      </div>

      <Card
        title="Services"
        meta={checkedAt ? `Checked ${checkedAt}` : '—'}
        flush
      >
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Service</th>
                <th>Status</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>API service</td>
                <td>
                  <StatusPill status={apiOnline ? 'online' : 'offline'} />
                </td>
                <td>{health?.environment ?? 'No health response'}</td>
              </tr>
              <tr>
                <td>Database</td>
                <td>
                  <StatusPill
                    status={databaseReady === true ? 'online' : 'offline'}
                  />
                </td>
                <td>
                  {databaseReady === null
                    ? 'Not checked yet'
                    : databaseReady
                      ? 'Event aggregation query succeeded'
                      : 'Event aggregation query failed'}
                </td>
              </tr>
              <tr>
                <td>Event stream</td>
                <td>
                  <StatusPill status={streamLive ? 'online' : 'offline'} />
                </td>
                <td>
                  {onlineCount} of {cameras.length} cameras sending heartbeats
                </td>
              </tr>
              <tr>
                <td>Worker supervisor</td>
                <td>
                  <StatusPill status={status ? 'online' : 'offline'} />
                </td>
                <td>{status?.worker_count ?? 0} registered workers</td>
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Worker status</h2>
          <p className="section-subtitle">Cameras currently publishing frames</p>
        </div>
      </div>

      <Card
        title="Workers"
        meta={`${status?.online_workers ?? 0} online`}
        flush
      >
        {workers.length === 0 ? (
          <EmptyState
            title="No workers registered"
            text="Start a camera or a demo worker to see it here."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Camera</th>
                  <th>Status</th>
                  <th>FPS</th>
                  <th>Processed frames</th>
                  <th>Last frame</th>
                </tr>
              </thead>
              <tbody>
                {workers.map((worker) => (
                  <tr key={worker.camera_id}>
                    <td>{worker.camera_id}</td>
                    <td>
                      <StatusPill status={worker.status} />
                    </td>
                    <td>
                      {typeof worker.fps === 'number'
                        ? worker.fps.toFixed(1)
                        : '—'}
                    </td>
                    <td>{worker.processed_frames ?? '—'}</td>
                    <td>{formatTime(worker.last_frame_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
