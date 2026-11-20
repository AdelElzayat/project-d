import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  Activity,
  BellRing,
  Camera,
  RefreshCw,
  Video,
} from 'lucide-react';
import { Link } from 'react-router-dom';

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
      <div className="page-heading">
        <div>
          <div className="eyebrow">OVERVIEW</div>
          <h1>Overview</h1>
          <p>
            A live summary of cameras, detections, alerts, and worker
            activity.
          </p>
        </div>

        <button
          type="button"
          className="secondary-button"
          disabled={loading}
          onClick={() => void load()}
        >
          <RefreshCw size={15} />
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {error && <p className="form-error">{error}</p>}

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span>Total cameras</span>
            <div className="stat-icon purple">
              <Camera size={19} />
            </div>
          </div>
          <strong>{cameras.length}</strong>
          <small>Configured video sources</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Online workers</span>
            <div className="stat-icon green">
              <Video size={19} />
            </div>
          </div>
          <strong>{status?.online_workers ?? 0}</strong>
          <small>
            {status ? `of ${status.worker_count} registered` : 'Awaiting status'}
          </small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Active alerts</span>
            <div className="stat-icon orange">
              <BellRing size={19} />
            </div>
          </div>
          <strong>{activeAlerts.length}</strong>
          <small>Require attention</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Events recorded</span>
            <div className="stat-icon blue">
              <Activity size={19} />
            </div>
          </div>
          <strong>{stats?.total ?? 0}</strong>
          <small>Across all cameras</small>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <h2>Current activity</h2>
          <p>Detections and alerts from the monitoring workspace</p>
        </div>

        <Link
          className="text-link"
          to="/live"
        >
          Open live monitor <Activity size={15} />
        </Link>
      </div>

      <div className="content-grid">
        <section className="panel">
          <div className="panel-header">
            <h3>Events by camera</h3>

            <span>{stats?.total ?? 0} total</span>
          </div>

          {eventsByCamera.length === 0 ? (
            <div className="tracks-empty">
              <h4>No events recorded</h4>

              <p>Events appear here after a worker reports detections.</p>
            </div>
          ) : (
            <div className="class-count-list">
              {eventsByCamera.map(([cameraId, count]) => (
                <div
                  className="class-count-row"
                  key={cameraId}
                >
                  <strong>{cameraName(cameraId)}</strong>

                  <span>{count}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-header">
            <h3>Active alerts</h3>

            <Link
              className="text-link"
              to="/alerts"
            >
              View all
            </Link>
          </div>

          {activeAlerts.length === 0 ? (
            <div className="tracks-empty">
              <h4>No active alerts</h4>

              <p>The workspace has no alerts requiring attention.</p>
            </div>
          ) : (
            <div className="live-alert-list">
              {activeAlerts.map((alert) => (
                <div
                  className="live-alert-row"
                  key={alert.alert_id}
                >
                  <span className={`alert-dot ${alert.severity}`}></span>

                  <div className="live-alert-body">
                    <strong>{alert.title}</strong>

                    <span>{cameraName(alert.camera_id)}</span>

                    <small>{formatTime(alert.triggered_at)}</small>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <div className="section-heading">
        <div>
          <h2>Worker activity</h2>
          <p>Cameras currently publishing frames</p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h3>Workers</h3>

          <span>{status?.online_workers ?? 0} online</span>
        </div>

        {workers.length === 0 ? (
          <div className="tracks-empty">
            <h4>No workers registered</h4>

            <p>Start a camera from the Live Monitor to see it here.</p>
          </div>
        ) : (
          <div className="overview-table-wrap">
            <table className="detail-table">
              <thead>
                <tr>
                  <th>CAMERA</th>
                  <th>STATUS</th>
                  <th>FPS</th>
                  <th>LAST FRAME</th>
                </tr>
              </thead>

              <tbody>
                {workers.map((worker) => (
                  <tr key={worker.camera_id}>
                    <td>{cameraName(worker.camera_id)}</td>

                    <td>
                      <span
                        className={`status-pill ${worker.status === 'online' ? '' : 'offline'}`}
                      >
                        <i />
                        {worker.status}
                      </span>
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
      </section>
    </div>
  );
}
