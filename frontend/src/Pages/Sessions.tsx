import { useEffect, useState } from 'react';

import { Route } from 'lucide-react';
import { Link } from 'react-router-dom';

import {
  fetchTrajectoryHistory,
  type TrajectoryHistoryRecord,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  LoadingState,
  PageHeader,
} from '../components/ui';

function formatDate(value?: string | null): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function Sessions() {
  const { cameras, error: camerasError } = useCameras();
  const [sessions, setSessions] = useState<TrajectoryHistoryRecord[]>([]);
  const [cameraFilter, setCameraFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const history = await fetchTrajectoryHistory({ limit: 50 });

        if (!cancelled) {
          setSessions(history);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Failed to load recorded sessions',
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

  function cameraName(cameraId: string): string {
    return (
      cameras.find((camera) => camera.camera_id === cameraId)?.name ??
      cameraId
    );
  }

  const visibleSessions = cameraFilter
    ? sessions.filter((session) => session.camera_id === cameraFilter)
    : sessions;

  return (
    <div>
      <PageHeader
        eyebrow="ANALYTICS"
        title="Sessions"
        subtitle="Review recorded tracking sessions captured by your cameras."
      />

      {error && <ErrorBanner message={error} />}
      {camerasError && <ErrorBanner message={camerasError} />}

      <div className="card filter-panel">
        <div className="filter-grid">
          <Field label="Camera" htmlFor="session-camera-filter">
            <select
              id="session-camera-filter"
              className="select"
              value={cameraFilter}
              onChange={(event) => setCameraFilter(event.target.value)}
            >
              <option value="">All cameras</option>
              {cameras.map((camera) => (
                <option key={camera.camera_id} value={camera.camera_id}>
                  {camera.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Recorded sessions</h2>
          <p className="section-subtitle">
            {loading
              ? 'Loading sessions...'
              : `${visibleSessions.length} recorded session${visibleSessions.length === 1 ? '' : 's'}`}
          </p>
        </div>
      </div>

      <Card flush>
        {loading ? (
          <LoadingState label="Loading recorded sessions..." />
        ) : visibleSessions.length === 0 ? (
          <EmptyState
            title={
              cameraFilter
                ? 'No sessions recorded for this camera.'
                : 'No recorded sessions yet.'
            }
            text="Trajectory sessions appear here once events with tracks are recorded."
            icon={<Route size={22} />}
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Event</th>
                  <th>Camera</th>
                  <th>Type</th>
                  <th>Zone</th>
                  <th>Track</th>
                  <th>Points</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {visibleSessions.map((session) => (
                  <tr key={session.event_id}>
                    <td>
                      <Link
                        className="text-link"
                        to={`/events/${encodeURIComponent(session.event_id)}`}
                      >
                        <span className="cell-mono">{session.event_id}</span>
                      </Link>
                    </td>
                    <td>{cameraName(session.camera_id)}</td>
                    <td>
                      <Badge tone="info">{session.event_type}</Badge>
                    </td>
                    <td>{session.zone_id ?? '—'}</td>
                    <td>{session.track_id ?? '—'}</td>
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

export default Sessions;
