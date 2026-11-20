import { useEffect, useState } from 'react';

import {
  Activity,
  ArrowUpRight,
  Camera as CameraIcon,
  CheckCircle2,
  Plus,
  Route,
  Server,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import {
  fetchEventStats,
  fetchLines,
  fetchSystemStatus,
  fetchTrajectoryHistory,
  fetchZones,
  type EventStats,
  type LineRecord,
  type SystemStatus,
  type TrajectoryHistoryRecord,
  type ZoneRecord,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatCard,
  StatusPill,
} from '../components/ui';

function formatDate(value?: string | null): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function Dashboard() {
  const { cameras, isLoading: camerasLoading, error: camerasError } = useCameras();

  const [zones, setZones] = useState<ZoneRecord[]>([]);
  const [lines, setLines] = useState<LineRecord[]>([]);
  const [stats, setStats] = useState<EventStats | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [sessions, setSessions] = useState<TrajectoryHistoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const [zoneList, lineList, eventStats, systemStatus, history] =
          await Promise.all([
            fetchZones(),
            fetchLines(),
            fetchEventStats(),
            fetchSystemStatus(),
            fetchTrajectoryHistory({ limit: 5 }),
          ]);

        if (cancelled) {
          return;
        }

        setZones(zoneList);
        setLines(lineList);
        setStats(eventStats);
        setStatus(systemStatus);
        setSessions(history);
      } catch (loadError) {
        if (!cancelled) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Failed to load dashboard data',
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, []);

  const online = cameras.filter(
    (camera) => camera.status === 'online',
  ).length;

  const eventTypes = Object.entries(stats?.by_type ?? {}).sort(
    (left, right) => right[1] - left[1],
  );

  function cameraName(cameraId: string): string {
    return (
      cameras.find((camera) => camera.camera_id === cameraId)?.name ??
      cameraId
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="OVERVIEW"
        title="Dashboard"
        subtitle="Monitor your video sources and recent analytics activity across the workspace."
        actions={
          <Link className="button primary" to="/cameras">
            <Plus size={17} />
            Add camera
          </Link>
        }
      />

      {error && <ErrorBanner message={error} />}
      {camerasError && <ErrorBanner message={camerasError} />}

      <div className="stats-grid">
        <StatCard
          label="Total cameras"
          value={camerasLoading ? '—' : cameras.length}
          hint="Configured video sources"
          icon={<CameraIcon size={19} />}
          tone="violet"
        />

        <StatCard
          label="Online sources"
          value={camerasLoading ? '—' : online}
          hint="Ready to stream"
          icon={<CheckCircle2 size={19} />}
          tone="green"
        />

        <StatCard
          label="Zones configured"
          value={loading ? '—' : zones.length}
          hint={loading ? 'Loading configuration' : `${lines.length} crossing lines`}
          icon={<Activity size={19} />}
          tone="orange"
        />

        <StatCard
          label="Events recorded"
          value={loading ? '—' : (stats?.total ?? 0)}
          hint="Across all cameras"
          icon={<Route size={19} />}
          tone="cyan"
        />
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Video sources</h2>
          <p className="section-subtitle">Your configured cameras</p>
        </div>

        <Link className="text-link" to="/cameras">
          View all <ArrowUpRight size={15} />
        </Link>
      </div>

      {camerasLoading ? (
        <Card>
          <LoadingState label="Loading cameras..." />
        </Card>
      ) : cameras.length === 0 ? (
        <Card>
          <EmptyState
            title="No cameras yet."
            text="Add a video source to get started."
            icon={<CameraIcon size={22} />}
            action={
              <Link className="button primary" to="/cameras">
                <Plus size={16} />
                Add camera
              </Link>
            }
          />
        </Card>
      ) : (
        <div className="grid-3">
          {cameras.slice(0, 3).map((camera) => (
            <Card
              key={camera.camera_id}
              title={camera.name}
              subtitle={camera.location || 'Location not set'}
              meta={
                <StatusPill status={camera.status}>
                  {camera.status === 'online' ? 'Online' : 'Offline'}
                </StatusPill>
              }
            >
              <dl className="detail-meta">
                <div>
                  <dt>Video source</dt>
                  <dd className="detail-mono">
                    {camera.stream_url || 'Not set'}
                  </dd>
                </div>
                <div>
                  <dt>Camera ID</dt>
                  <dd className="detail-mono">{camera.camera_id}</dd>
                </div>
              </dl>

              <div className="row-actions" style={{ marginTop: 14 }}>
                <Link
                  className="text-link"
                  to={`/editor?camera=${encodeURIComponent(camera.camera_id)}`}
                  aria-label={`Edit ${camera.name}`}
                >
                  Open editor <ArrowUpRight size={15} />
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}

      <div className="section-heading">
        <div>
          <h2 className="section-title">Analytics overview</h2>
          <p className="section-subtitle">Activity reported by the backend</p>
        </div>
      </div>

      {loading ? (
        <Card>
          <LoadingState label="Loading analytics..." />
        </Card>
      ) : (
        <div className="grid-2">
          <Card title="Event types" subtitle="Recorded events by type">
            {eventTypes.length === 0 ? (
              <EmptyState title="No events recorded yet." />
            ) : (
              <div className="bar-list">
                {eventTypes.map(([type, count]) => (
                  <div className="bar-row" key={type}>
                    <span className="bar-label">{type}</span>
                    <span className="bar-value">{count}</span>
                    <div className="bar-track">
                      <div
                        className="bar-fill"
                        style={{
                          width: `${stats?.total ? Math.round((count / stats.total) * 100) : 0}%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="System status" subtitle="Worker telemetry from /status">
            {status ? (
              <dl className="detail-meta">
                <div>
                  <dt>Online workers</dt>
                  <dd>{status.online_workers} / {status.worker_count}</dd>
                </div>
                <div>
                  <dt>Frames per second</dt>
                  <dd>{status.fps}</dd>
                </div>
                <div>
                  <dt>Last frame</dt>
                  <dd>{formatDate(status.last_frame_at)}</dd>
                </div>
              </dl>
            ) : (
              <EmptyState title="No status data available." />
            )}
          </Card>
        </div>
      )}

      <div className="section-heading">
        <div>
          <h2 className="section-title">Recent sessions</h2>
          <p className="section-subtitle">Latest recorded trajectories</p>
        </div>

        <Link className="text-link" to="/sessions">
          View all <ArrowUpRight size={15} />
        </Link>
      </div>

      <Card flush>
        {loading ? (
          <LoadingState label="Loading recorded sessions..." />
        ) : sessions.length === 0 ? (
          <EmptyState
            title="No recorded sessions yet."
            text="Trajectory sessions will appear here after events are recorded."
            icon={<Server size={22} />}
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Event</th>
                  <th>Camera</th>
                  <th>Type</th>
                  <th>Points</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((session) => (
                  <tr key={session.event_id}>
                    <td className="cell-mono">{session.event_id}</td>
                    <td>{cameraName(session.camera_id)}</td>
                    <td>{session.event_type}</td>
                    <td>{session.trajectory?.length ?? 0}</td>
                    <td>{formatDate(session.timestamp)}</td>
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
