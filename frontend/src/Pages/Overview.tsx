import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  Activity,
  BellRing,
  Camera,
  RefreshCw,
  Video,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import { Card, EmptyState, ErrorBanner, PageHeader, StatCard, StatusPill } from '../components/ui';
import {
  fetchAlerts,
  fetchEventStats,
  fetchSystemStatus,
  type AlertRecord,
  type EventStats,
  type SystemStatus,
} from '../Services/api';
import { useAlertNotifications } from '../state/AlertContext';
import { useCameras } from '../state/CameraContext';

function formatTime(value: string | null): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function Overview() {
  const { cameras } = useCameras();
  const { alerts: liveAlerts } = useAlertNotifications();

  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [stats, setStats] = useState<EventStats | null>(null);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [systemStatus, eventStats, activeAlerts] = await Promise.all([
        fetchSystemStatus(),
        fetchEventStats(),
        fetchAlerts('active'),
      ]);

      setStatus(systemStatus);
      setStats(eventStats);
      setAlerts(activeAlerts);
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Could not load the overview.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const cameraName = (cameraId: string): string =>
    cameras.find((camera) => camera.camera_id === cameraId)?.name ?? cameraId;

  const eventsByCamera = useMemo(
    () =>
      Object.entries(stats?.by_camera ?? {}).sort(
        (left, right) => right[1] - left[1],
      ),
    [stats],
  );

  const activeAlerts = useMemo(() => {
    const merged = [...alerts];

    for (const alert of liveAlerts) {
      if (
        alert.status === 'active' &&
        !merged.some((item) => item.alert_id === alert.alert_id)
      ) {
        merged.unshift(alert);
      }
    }

    return merged.slice(0, 5);
  }, [alerts, liveAlerts]);

  const workers = status?.workers ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="OVERVIEW"
        title="Overview"
        subtitle="A live summary of cameras, detections, alerts, and worker activity."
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
          label="Total cameras"
          value={cameras.length}
          hint="Configured video sources"
          icon={<Camera size={19} />}
        />
        <StatCard
          label="Online workers"
          value={status?.online_workers ?? 0}
          hint={
            status ? `of ${status.worker_count} registered` : 'Awaiting status'
          }
          icon={<Video size={19} />}
          tone="green"
        />
        <StatCard
          label="Active alerts"
          value={activeAlerts.length}
          hint="Require attention"
          icon={<BellRing size={19} />}
          tone="orange"
        />
        <StatCard
          label="Events recorded"
          value={stats?.total ?? 0}
          hint="Across all cameras"
          icon={<Activity size={19} />}
        />
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Current activity</h2>
          <p className="section-subtitle">
            Detections and alerts from the monitoring workspace
          </p>
        </div>
        <Link className="text-link" to="/live">
          Open live monitor <Activity size={15} />
        </Link>
      </div>

      <div className="grid-2">
        <Card
          title="Events by camera"
          meta={`${stats?.total ?? 0} total`}
          flush
        >
          {eventsByCamera.length === 0 ? (
            <EmptyState
              title="No events recorded"
              text="Events appear here after a worker reports detections."
            />
          ) : (
            <div className="bar-list">
              {eventsByCamera.map(([cameraId, count]) => (
                <div className="bar-row" key={cameraId}>
                  <span className="bar-label">{cameraName(cameraId)}</span>
                  <span className="bar-value">{count}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{
                        width: `${Math.min(100, (count / Math.max(1, stats?.total ?? 1)) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card
          title="Active alerts"
          actions={
            <Link className="text-link" to="/alerts">
              View all
            </Link>
          }
          flush
        >
          {activeAlerts.length === 0 ? (
            <EmptyState
              title="No active alerts"
              text="The workspace has no alerts requiring attention."
            />
          ) : (
            <div className="list">
              {activeAlerts.map((alert) => (
                <div className="list-row" key={alert.alert_id}>
                  <div className="list-main">
                    <span className="list-title">{alert.title}</span>
                    <span className="list-sub">
                      {cameraName(alert.camera_id)} · {formatTime(alert.triggered_at)}
                    </span>
                  </div>
                  <span className={`alert-dot ${alert.severity}`} />
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Worker activity</h2>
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
            text="Start a camera from the Live Monitor to see it here."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Camera</th>
                  <th>Status</th>
                  <th>FPS</th>
                  <th>Last frame</th>
                </tr>
              </thead>
              <tbody>
                {workers.map((worker) => (
                  <tr key={worker.camera_id}>
                    <td>{cameraName(worker.camera_id)}</td>
                    <td>
                      <StatusPill status={worker.status} />
                    </td>
                    <td>
                      {typeof worker.fps === 'number'
                        ? worker.fps.toFixed(1)
                        : '—'}
                    </td>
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
