import { useEffect, useState } from 'react';

import { ArrowLeft, Camera as CameraIcon, Radio } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import {
  fetchAlerts,
  fetchEvents,
  fetchLines,
  fetchReferenceImage,
  fetchZones,
  type AlertRecord,
  type EventRecord,
  type LineRecord,
  type ZoneRecord,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';

function formatDate(value?: string): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function CameraDetails() {
  const { cameraId } = useParams<{ cameraId: string }>();
  const { cameras, isLoading: camerasLoading } = useCameras();
  const camera = cameras.find((item) => item.camera_id === cameraId);

  const [zones, setZones] = useState<ZoneRecord[]>([]);
  const [lines, setLines] = useState<LineRecord[]>([]);
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [referenceUrl, setReferenceUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const id = cameraId;

    if (!id) {
      return;
    }

    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const [zoneList, lineList, eventList, alertList] = await Promise.all([
          fetchZones(),
          fetchLines(),
          fetchEvents({ camera_id: id, limit: 5 }),
          fetchAlerts('active', { camera_id: id, limit: 5 }),
        ]);

        if (cancelled) {
          return;
        }

        setZones(zoneList.filter((zone) => zone.camera_id === id));
        setLines(lineList.filter((line) => line.camera_id === id));
        setEvents(eventList);
        setAlerts(alertList);
      } catch (loadError) {
        if (!cancelled) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Failed to load camera details',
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
  }, [cameraId]);

  useEffect(() => {
    if (!cameraId || !camera?.reference_image) {
      setReferenceUrl(null);
      return;
    }

    let cancelled = false;
    let objectUrl: string | null = null;

    void fetchReferenceImage(cameraId)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }

        objectUrl = url;
        setReferenceUrl(url);
      })
      .catch(() => {
        if (!cancelled) {
          setReferenceUrl(null);
        }
      });

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [cameraId, camera?.reference_image]);

  if (!camera && !camerasLoading) {
    return (
      <div>
        <div className="page-heading">
          <div>
            <div className="eyebrow">CAMERA DETAILS</div>
            <h1>Camera not found</h1>
            <p>This video source is no longer available.</p>
          </div>

          <Link className="secondary-button" to="/cameras">
            <ArrowLeft size={16} />
            Back to cameras
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">CAMERA DETAILS</div>
          <h1>{camera?.name ?? 'Loading camera...'}</h1>
          <p>
            {camera?.location || 'Location not set'} · {cameraId}
          </p>
        </div>

        <div className="detail-actions">
          <Link className="secondary-button" to="/cameras">
            <ArrowLeft size={16} />
            Back
          </Link>

          <Link
            className="secondary-button"
            to={`/editor?camera=${encodeURIComponent(cameraId ?? '')}`}
          >
            <CameraIcon size={16} />
            Edit zones
          </Link>

          <Link className="primary-button" to="/live">
            <Radio size={16} />
            Live view
          </Link>
        </div>
      </div>

      {error && <p className="form-error">{error}</p>}

      <div className="detail-grid">
        <section className="detail-panel">
          <h3>Reference image</h3>

          {referenceUrl ? (
            <img
              className="detail-image"
              src={referenceUrl}
              alt={`${camera?.name ?? 'Camera'} reference`}
            />
          ) : (
            <div className="detail-placeholder">
              <CameraIcon size={30} />
              <span>No reference image configured</span>
            </div>
          )}
        </section>

        <section className="detail-panel">
          <h3>Camera information</h3>

          <dl className="detail-meta">
            <div>
              <dt>Status</dt>
              <dd>
                <span className={`status-pill ${camera?.status ?? 'offline'}`}>
                  <i />
                  {camera?.status === 'online' ? 'Online' : 'Offline'}
                </span>
              </dd>
            </div>

            <div>
              <dt>Location</dt>
              <dd>{camera?.location || 'Not set'}</dd>
            </div>

            <div>
              <dt>Video source</dt>
              <dd className="detail-mono">
                {camera?.stream_url || 'Not set'}
              </dd>
            </div>

            <div>
              <dt>Camera ID</dt>
              <dd>{cameraId}</dd>
            </div>

            <div>
              <dt>Created</dt>
              <dd>{formatDate(camera?.created_at)}</dd>
            </div>
          </dl>
        </section>
      </div>

      <div className="detail-grid">
        <section className="detail-panel">
          <div className="detail-panel-head">
            <h3>Zones &amp; lines</h3>

            <Link
              className="text-link"
              to={`/editor?camera=${encodeURIComponent(cameraId ?? '')}`}
            >
              Edit
            </Link>
          </div>

          {zones.length === 0 && lines.length === 0 ? (
            <p className="detail-empty">No zones or lines configured.</p>
          ) : (
            <ul className="detail-list">
              {zones.map((zone) => (
                <li key={zone.zone_id}>
                  <span>
                    {zone.name}
                    <small>{zone.rule_type ?? 'No rule'}</small>
                  </span>
                  <span className="badge success">Zone</span>
                </li>
              ))}

              {lines.map((line) => (
                <li key={line.line_id}>
                  <span>
                    {line.name}
                    <small>{line.rule_type ?? 'No rule'}</small>
                  </span>
                  <span className="badge warning">Line</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="detail-panel">
          <div className="detail-panel-head">
            <h3>Active alerts</h3>

            <Link className="text-link" to="/alerts">
              View all
            </Link>
          </div>

          {alerts.length === 0 ? (
            <p className="detail-empty">No active alerts for this camera.</p>
          ) : (
            <ul className="detail-list">
              {alerts.map((alert) => (
                <li key={alert.alert_id}>
                  <span>
                    {alert.title}
                    <small>{formatDate(alert.triggered_at)}</small>
                  </span>
                  <span className={`badge ${alert.severity}`}>
                    {alert.severity}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="detail-panel">
        <div className="detail-panel-head">
          <h3>Recent events</h3>

          <Link className="text-link" to="/events">
            View all
          </Link>
        </div>

        {loading && events.length === 0 ? (
          <p className="detail-empty">Loading activity...</p>
        ) : events.length === 0 ? (
          <p className="detail-empty">No events recorded for this camera.</p>
        ) : (
          <table className="detail-table">
            <thead>
              <tr>
                <th>Type</th>
                <th>Zone</th>
                <th>Track</th>
                <th>Time</th>
              </tr>
            </thead>

            <tbody>
              {events.map((event) => (
                <tr key={event.event_id}>
                  <td>{event.event_type}</td>
                  <td>{event.zone_id || '—'}</td>
                  <td>
                    {event.track_id !== null ? event.track_id : '—'}
                  </td>
                  <td>{formatDate(event.timestamp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
