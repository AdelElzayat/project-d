import { useEffect, useMemo, useState } from 'react';

import { ArrowLeft, Camera as CameraIcon, Route } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import {
  EventSnapshotNotFoundError,
  fetchEvent,
  fetchEventSnapshot,
  revokeObjectUrl,
  type EventRecord,
  type TrajectoryPoint,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/ui';

function formatDate(value: string | null | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) {
    return '—';
  }

  if (typeof value === 'object') {
    return JSON.stringify(value);
  }

  return String(value);
}

function canDisplaySnapshot(path: string | null | undefined): path is string {
  return Boolean(path) && /^(https?:\/\/|data:image\/|blob:)/i.test(path ?? '');
}

type PlottedTrajectory = {
  points: string;
  markers: { x: number; y: number; index: number }[];
};

function plotTrajectory(points: TrajectoryPoint[]): PlottedTrajectory | null {
  const valid = points.filter(
    (point) =>
      Number.isFinite(point.x) &&
      Number.isFinite(point.y)
  );

  if (valid.length === 0) {
    return null;
  }

  const minX = Math.min(...valid.map((point) => point.x));
  const maxX = Math.max(...valid.map((point) => point.x));
  const minY = Math.min(...valid.map((point) => point.y));
  const maxY = Math.max(...valid.map((point) => point.y));
  const width = Math.max(maxX - minX, 1);
  const height = Math.max(maxY - minY, 1);
  const padding = 26;
  const scale = Math.min((600 - padding * 2) / width, (340 - padding * 2) / height);
  const offsetX = (600 - width * scale) / 2 - minX * scale;
  const offsetY = (340 - height * scale) / 2 - minY * scale;
  const markers = valid.map((point, index) => ({
    x: point.x * scale + offsetX,
    y: point.y * scale + offsetY,
    index,
  }));

  return {
    points: markers.map((marker) => `${marker.x},${marker.y}`).join(' '),
    markers,
  };
}

export default function EventDetails() {
  const { eventId } = useParams<{ eventId: string }>();
  const { cameras } = useCameras();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [snapshotUrl, setSnapshotUrl] = useState<string | null>(null);
  const [snapshotLoading, setSnapshotLoading] = useState(false);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);

  useEffect(() => {
    if (!eventId) {
      return;
    }

    let cancelled = false;

    setLoading(true);
    setError(null);
    setEvent(null);

    void fetchEvent(eventId)
      .then((record) => {
        if (!cancelled) {
          setEvent(record);
        }
      })
      .catch((loadError: unknown) => {
        if (!cancelled) {
          setEvent(null);
          setError(
            loadError instanceof Error
              ? loadError.message
              : 'Could not load the event.',
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [eventId]);

  // Local snapshot paths are not directly renderable. Request them through the
  // authenticated endpoint instead, and release the resulting object URL.
  const directSnapshotUrl =
    event && canDisplaySnapshot(event.snapshot_path)
      ? event.snapshot_path
      : null;
  const shouldFetchSnapshot = Boolean(
    event && event.snapshot_path && !directSnapshotUrl,
  );

  useEffect(() => {
    let createdUrl: string | null = null;
    let cancelled = false;

    setSnapshotUrl(null);
    setSnapshotError(null);

    if (!shouldFetchSnapshot || !eventId) {
      setSnapshotLoading(false);
      return;
    }

    setSnapshotLoading(true);

    void fetchEventSnapshot(eventId)
      .then((url) => {
        createdUrl = url;

        if (cancelled) {
          revokeObjectUrl(url);
          return;
        }

        setSnapshotUrl(url);
      })
      .catch((loadError: unknown) => {
        if (cancelled) {
          return;
        }

        setSnapshotError(
          loadError instanceof EventSnapshotNotFoundError
            ? null
            : loadError instanceof Error
              ? loadError.message
              : 'Could not load the snapshot.',
        );
      })
      .finally(() => {
        if (!cancelled) {
          setSnapshotLoading(false);
        }
      });

    return () => {
      cancelled = true;
      if (createdUrl) {
        revokeObjectUrl(createdUrl);
        createdUrl = null;
      }
    };
  }, [eventId, shouldFetchSnapshot]);

  const trajectory = useMemo(
    () => plotTrajectory(event?.trajectory ?? []),
    [event],
  );

  const cameraName =
    cameras.find((camera) => camera.camera_id === event?.camera_id)?.name ??
    event?.camera_id ??
    '—';

  return (
    <div>
      <PageHeader
        eyebrow="EVENT DETAILS"
        title={event?.event_type ?? 'Event'}
        subtitle={`${formatDate(event?.timestamp)} · ${cameraName}`}
        actions={
          <div className="detail-actions">
            <Link className="button secondary" to="/events">
              <ArrowLeft size={16} />
              Back to events
            </Link>

            {event && (
              <Link
                className="button secondary"
                to={`/cameras/${encodeURIComponent(event.camera_id)}`}
              >
                <CameraIcon size={16} />
                View camera
              </Link>
            )}
          </div>
        }
      />

      {error && <ErrorBanner message={error} />}
      {loading && <LoadingState label="Loading event..." />}

      {event && (
        <>
          <div className="detail-grid">
            <Card
              title="Snapshot"
              meta={event.snapshot_path ? 'Captured frame' : 'No capture'}
            >
              {directSnapshotUrl || snapshotUrl ? (
                <img
                  className="detail-image"
                  src={directSnapshotUrl ?? snapshotUrl ?? ''}
                  alt={`Snapshot for ${event.event_id}`}
                />
              ) : (
                <div className="detail-placeholder">
                  <CameraIcon size={30} />
                  <span>
                    {snapshotLoading
                      ? 'Loading snapshot...'
                      : snapshotError
                        ? snapshotError
                        : event.snapshot_path
                          ? 'Snapshot file is not available through the API'
                          : 'No snapshot recorded for this event'}
                  </span>
                  {event.snapshot_path && !snapshotLoading && (
                    <code className="detail-mono">{event.snapshot_path}</code>
                  )}
                </div>
              )}
            </Card>

            <Card
              title="Event information"
              meta={event.status ?? 'processed'}
            >
              <dl className="detail-meta">
                <div>
                  <dt>Event ID</dt>
                  <dd className="detail-mono">{event.event_id}</dd>
                </div>
                <div>
                  <dt>Camera</dt>
                  <dd>{cameraName}</dd>
                </div>
                <div>
                  <dt>Zone</dt>
                  <dd>{event.zone_id ?? '—'}</dd>
                </div>
                <div>
                  <dt>Rule</dt>
                  <dd>{event.rule_type ?? '—'}</dd>
                </div>
                <div>
                  <dt>Track / Class</dt>
                  <dd>
                    {formatValue(event.track_id)} / {formatValue(event.class_id)}
                  </dd>
                </div>
                <div>
                  <dt>Confidence</dt>
                  <dd>
                    {typeof event.confidence === 'number'
                      ? event.confidence.toFixed(3)
                      : '—'}
                  </dd>
                </div>
                <div>
                  <dt>Bounding box</dt>
                  <dd className="detail-mono">{formatValue(event.bbox)}</dd>
                </div>
                <div>
                  <dt>Point</dt>
                  <dd className="detail-mono">{formatValue(event.point)}</dd>
                </div>
              </dl>
            </Card>
          </div>

          <div className="section-heading">
            <div>
              <h2 className="section-title">Trajectory</h2>
              <p className="section-subtitle">
                {event.trajectory?.length ?? 0} points recorded
              </p>
            </div>
          </div>

          <Card
            title="Movement path"
            meta={`${event.trajectory?.length ?? 0} points`}
          >
            {trajectory ? (
              <div className="trajectory-plot">
                <svg viewBox="0 0 600 340" role="img" aria-label="Event trajectory">
                  <polyline
                    points={trajectory.points}
                    fill="none"
                    stroke="#7564f4"
                    strokeWidth={3}
                    strokeLinejoin="round"
                  />
                  {trajectory.markers.map((marker) => (
                    <g key={marker.index}>
                      <circle
                        cx={marker.x}
                        cy={marker.y}
                        r={7}
                        fill="#7564f4"
                        stroke="white"
                        strokeWidth={2}
                      />
                      <text
                        x={marker.x}
                        y={marker.y + 3}
                        textAnchor="middle"
                        fontSize={8}
                        fill="white"
                      >
                        {marker.index + 1}
                      </text>
                    </g>
                  ))}
                </svg>
              </div>
            ) : (
              <EmptyState
                title="No trajectory points recorded for this event"
                icon={<Route size={24} />}
              />
            )}
          </Card>
        </>
      )}
    </div>
  );
}
