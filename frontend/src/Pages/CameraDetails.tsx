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
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusPill,
} from '../components/ui';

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
  const isOnline = camera?.status.toLowerCase() === 'online';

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
      <PageHeader
        eyebrow="CAMERA DETAILS"
        title="Camera not found"
        subtitle="This video source is no longer available."
        actions={
          <Link className="button secondary" to="/cameras">
            <ArrowLeft size={16} />
            Back to cameras
          </Link>
        }
      />
    );
  }

  if (camerasLoading) {
    return <LoadingState label="Loading camera..." />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="CAMERA DETAILS"
        title={camera?.name ?? 'Camera details'}
        subtitle={`${camera?.location || 'Location not set'} · ${cameraId}`}
        actions={
          <div className="detail-actions">
            <Link className="button secondary" to="/cameras">
              <ArrowLeft size={16} />
              Back
            </Link>

            <Link
              className="button secondary"
              to={`/editor?camera=${encodeURIComponent(cameraId ?? '')}`}
            >
              <CameraIcon size={16} />
              Edit zones
            </Link>

            <Link className="button primary" to="/live">
              <Radio size={16} />
              Live view
            </Link>
          </div>
        }
      />

      {error && <ErrorBanner message={error} />}

      <div className="detail-grid">
        <Card title="Reference image">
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
        </Card>

        <Card title="Camera information">
          <dl className="detail-meta">
            <div>
              <dt>Status</dt>
              <dd>
                <StatusPill status={camera?.status ?? 'offline'}>
                  {isOnline ? 'Online' : 'Offline'}
                </StatusPill>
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
        </Card>
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Configuration &amp; activity</h2>
          <p className="section-subtitle">
            Detection shapes and active alerts for this source
          </p>
        </div>
      </div>

      <div className="detail-grid">
        <Card
          title="Zones & lines"
          actions={
            <Link
              className="text-link"
              to={`/editor?camera=${encodeURIComponent(cameraId ?? '')}`}
            >
              Edit
            </Link>
          }
        >
          {zones.length === 0 && lines.length === 0 ? (
            <EmptyState
              title="No zones or lines configured."
              icon={<CameraIcon size={20} />}
            />
          ) : (
            <ul className="list">
              {zones.map((zone) => (
                <li key={zone.zone_id} className="list-row">
                  <span className="list-main">
                    <span className="list-title">{zone.name}</span>
                    <small className="list-sub">
                      {zone.rule_type ?? 'No rule'}
                    </small>
                  </span>
                  <Badge tone="success">Zone</Badge>
                </li>
              ))}

              {lines.map((line) => (
                <li key={line.line_id} className="list-row">
                  <span className="list-main">
                    <span className="list-title">{line.name}</span>
                    <small className="list-sub">
                      {line.rule_type ?? 'No rule'}
                    </small>
                  </span>
                  <Badge tone="warning">Line</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Active alerts"
          actions={
            <Link className="text-link" to="/alerts">
              View all
            </Link>
          }
        >
          {alerts.length === 0 ? (
            <EmptyState title="No active alerts for this camera." />
          ) : (
            <ul className="list">
              {alerts.map((alert) => (
                <li key={alert.alert_id} className="list-row">
                  <span className="list-main">
                    <span className="list-title">{alert.title}</span>
                    <small className="list-sub">
                      {formatDate(alert.triggered_at)}
                    </small>
                  </span>
                  <Badge
                    tone={
                      alert.severity === 'critical'
                        ? 'danger'
                        : alert.severity === 'info'
                          ? 'info'
                          : 'warning'
                    }
                  >
                    {alert.severity}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Recent events</h2>
          <p className="section-subtitle">Latest activity detected on this camera</p>
        </div>

        <Link className="text-link" to="/events">
          View all
        </Link>
      </div>

      <Card flush>
        {loading && events.length === 0 ? (
          <LoadingState label="Loading activity..." />
        ) : events.length === 0 ? (
          <EmptyState title="No events recorded for this camera." />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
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
          </div>
        )}
      </Card>
    </div>
  );
}
