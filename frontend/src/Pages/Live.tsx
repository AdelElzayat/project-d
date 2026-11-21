import { useEffect, useMemo, useState } from 'react';

import {
  Activity,
  BellRing,
  Car,
  Play,
  Square,
  Users,
  Video,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  PageHeader,
  StatCard,
  StatusPill,
} from '../components/ui';
import { useAuth } from '../auth/AuthContext';
import {
  fetchAlerts,
  fetchStreamToken,
  getApiBaseUrl,
  getCachedStreamToken,
  startCamera,
  stopCamera,
  type AlertRecord,
} from '../Services/api';
import type { LiveData, LiveTrack, ServerMessage } from '../Services/websocket';
import { connectWebSocket } from '../Services/websocket';
import { useAlertNotifications } from '../state/AlertContext';
import { useCameras } from '../state/CameraContext';

type LiveSnapshot = {
  counts: LiveData['counts'];
  tracks: LiveTrack[];
};

const emptyCounts: LiveData['counts'] = {
  persons: 0,
  vehicles: 0,
  tracks: 0,
  events: 0,
};

function emptySnapshot(): LiveSnapshot {
  return { counts: { ...emptyCounts }, tracks: [] };
}

function applyMessage(
  previous: Record<string, LiveSnapshot>,
  message: ServerMessage,
): Record<string, LiveSnapshot> {
  const cameraId = message.camera_id;

  if (!cameraId) {
    return previous;
  }

  const current = previous[cameraId] ?? emptySnapshot();

  if (message.type === 'tracks') {
    const payload = message.payload as {
      tracks?: Array<{
        track_id?: number;
        id?: string | number;
        class_id?: number;
        className?: string;
        confidence?: number;
        camera_id?: string;
        status?: string;
      }>;
      counts?: Partial<LiveData['counts']>;
    };
    const tracks: LiveTrack[] = (payload.tracks ?? []).map((track, index) => ({
      id: String(track.track_id ?? track.id ?? index),
      className: track.className ?? `class-${track.class_id ?? 0}`,
      confidence: Number(track.confidence ?? 0),
      cameraId: String(track.camera_id ?? cameraId),
      status: String(track.status ?? 'Active'),
    }));

    return {
      ...previous,
      [cameraId]: {
        counts: {
          ...current.counts,
          tracks: tracks.length,
          ...(payload.counts ?? {}),
        },
        tracks,
      },
    };
  }

  if (message.type === 'counts') {
    const counts = message.payload as Partial<LiveData['counts']>;

    return {
      ...previous,
      [cameraId]: {
        ...current,
        counts: { ...current.counts, ...counts },
      },
    };
  }

  if (message.type === 'event' || message.type === 'alert') {
    return {
      ...previous,
      [cameraId]: {
        ...current,
        counts: {
          ...current.counts,
          events: current.counts.events + 1,
        },
      },
    };
  }

  return previous;
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString();
}

function buildMjpegUrl(cameraId: string, streamToken?: string): string {
  const token = streamToken ?? getCachedStreamToken(cameraId);

  return `${getApiBaseUrl()}/stream/${encodeURIComponent(cameraId)}${token ? `?token=${encodeURIComponent(token)}` : ''}`;
}

function Live() {
  const { role } = useAuth();
  const { cameras } = useCameras();
  const { alerts: liveAlerts } = useAlertNotifications();

  const [selectedCameraId, setSelectedCameraId] = useState('');
  const [secondaryCameraId, setSecondaryCameraId] = useState('');
  const [connected, setConnected] = useState(false);
  const [failedStreams, setFailedStreams] = useState<Record<string, boolean>>({});
  const [streamTokens, setStreamTokens] = useState<Record<string, string>>({});
  const [liveByCamera, setLiveByCamera] = useState<
    Record<string, LiveSnapshot>
  >({});
  const [activeAlerts, setActiveAlerts] = useState<AlertRecord[]>([]);
  const [alertError, setAlertError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<'start' | 'stop' | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  useEffect(() => {
    if (cameras.length === 0) {
      setSelectedCameraId('');
      setSecondaryCameraId('');
      return;
    }

    if (!cameras.some((camera) => camera.camera_id === selectedCameraId)) {
      setSelectedCameraId(cameras[0].camera_id);
    }

    if (
      secondaryCameraId &&
      (!cameras.some((camera) => camera.camera_id === secondaryCameraId) ||
        secondaryCameraId === selectedCameraId)
    ) {
      setSecondaryCameraId('');
    }
  }, [cameras, selectedCameraId, secondaryCameraId]);

  useEffect(() => {
    const apiBase = getApiBaseUrl();
    const wsBase = apiBase.startsWith('https')
      ? apiBase.replace(/^https/, 'wss')
      : apiBase.replace(/^http/, 'ws');
    const socket = connectWebSocket(
      `${wsBase}/ws`,
      (message: ServerMessage) => {
        setLiveByCamera((previous) => applyMessage(previous, message));
      },
      () => setConnected(true),
      () => setConnected(false),
      () => setConnected(false),
    );

    return () => socket.close();
  }, []);

  useEffect(() => {
    let cancelled = false;

    if (!selectedCameraId) {
      setActiveAlerts([]);
      setAlertError(null);
      return;
    }

    fetchAlerts('active', { camera_id: selectedCameraId })
      .then((data) => {
        if (!cancelled) {
          setActiveAlerts(data);
          setAlertError(null);
        }
      })
      .catch((loadError) => {
        if (!cancelled) {
          setAlertError(
            loadError instanceof Error
              ? loadError.message
              : 'Could not load active alerts.',
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedCameraId]);

  const selectedCamera = cameras.find(
    (camera) => camera.camera_id === selectedCameraId,
  );
  const snapshot = liveByCamera[selectedCameraId] ?? emptySnapshot();

  const feedIds = [selectedCameraId, secondaryCameraId].filter(
    (id, index, ids) => id && ids.indexOf(id) === index,
  );
  const feedKey = feedIds.join('|');

  useEffect(() => {
    if (!feedKey) {
      return;
    }

    let cancelled = false;
    const cameraIds = feedKey.split('|');

    const refresh = () => {
      Promise.all(
        cameraIds.map(async (cameraId) => {
          try {
            return [cameraId, await fetchStreamToken(cameraId, true)] as const;
          } catch {
            return null;
          }
        }),
      ).then((results) => {
        if (cancelled) {
          return;
        }
        setStreamTokens((previous) => {
          const next = { ...previous };
          for (const result of results) {
            if (result) {
              next[result[0]] = result[1];
            }
          }
          return next;
        });
      });
    };

    refresh();
    const interval = window.setInterval(refresh, 4 * 60 * 1000);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [feedKey]);

  const feeds = feedIds.map((cameraId) => ({
    cameraId,
    name:
      cameras.find((camera) => camera.camera_id === cameraId)?.name ??
      cameraId,
    url: buildMjpegUrl(cameraId, streamTokens[cameraId]),
  }));

  useEffect(() => {
    setFailedStreams({});
    setActionError(null);
    setActionNotice(null);
  }, [selectedCameraId, secondaryCameraId]);

  const classCounts = useMemo(() => {
    const counts: Record<string, number> = {};

    for (const track of snapshot.tracks) {
      counts[track.className] = (counts[track.className] ?? 0) + 1;
    }

    return Object.entries(counts).sort(
      (left, right) => right[1] - left[1] || left[0].localeCompare(right[0]),
    );
  }, [snapshot.tracks]);

  const cameraAlerts = useMemo(() => {
    const merged = [...activeAlerts];

    for (const alert of liveAlerts) {
      if (
        alert.camera_id === selectedCameraId &&
        alert.status === 'active' &&
        !merged.some((item) => item.alert_id === alert.alert_id)
      ) {
        merged.unshift(alert);
      }
    }

    return merged.slice(0, 5);
  }, [activeAlerts, liveAlerts, selectedCameraId]);

  async function handleControl(action: 'start' | 'stop') {
    if (!selectedCameraId) {
      return;
    }

    setBusyAction(action);
    setActionError(null);
    setActionNotice(null);

    try {
      if (action === 'start') {
        await startCamera(
          selectedCameraId,
          selectedCamera?.stream_url ?? undefined,
          selectedCamera?.worker_options ?? undefined,
        );
      } else {
        await stopCamera(selectedCameraId);
      }

      setActionNotice(
        `${action === 'start' ? 'Start' : 'Stop'} command sent to the worker.`,
      );
    } catch (controlError) {
      setActionError(
        controlError instanceof Error
          ? controlError.message
          : `Could not ${action} the camera.`,
      );
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="MONITORING"
        title="Live Monitoring"
        subtitle="Real-time video analytics and tracking."
        actions={
          <StatusPill status={connected ? 'online' : 'critical'}>
            {connected ? 'Live' : 'Disconnected'}
          </StatusPill>
        }
      />

      {actionError && <ErrorBanner message={actionError} />}
      {alertError && <ErrorBanner message={alertError} />}

      {actionNotice && <div className="live-notice">{actionNotice}</div>}

      <Card
        title="Stream source"
        subtitle={
          selectedCamera
            ? `${selectedCamera.name} · ${selectedCameraId}`
            : 'No camera selected'
        }
      >
        <div className="page-actions">
          <div className="live-control-field">
            <Field label="Camera" htmlFor="live-camera">
              <select
                id="live-camera"
                className="select"
                value={selectedCameraId}
                onChange={(event) => setSelectedCameraId(event.target.value)}
              >
                <option value="">Select a camera</option>

                {cameras.map((camera) => (
                  <option
                    key={camera.camera_id}
                    value={camera.camera_id}
                  >
                    {camera.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>

          <div className="live-control-field">
            <Field
              label="Second camera (optional)"
              htmlFor="live-secondary-camera"
            >
              <select
                id="live-secondary-camera"
                className="select"
                value={secondaryCameraId}
                onChange={(event) =>
                  setSecondaryCameraId(event.target.value)
                }
              >
                <option value="">None</option>

                {cameras.map((camera) => (
                  <option
                    key={camera.camera_id}
                    value={camera.camera_id}
                    disabled={camera.camera_id === selectedCameraId}
                  >
                    {camera.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>

          {role === 'admin' && selectedCameraId && (
            <div className="live-actions">
              <button
                type="button"
                className="button primary"
                disabled={busyAction !== null}
                onClick={() => void handleControl('start')}
              >
                <Play size={15} />
                {busyAction === 'start' ? 'Starting...' : 'Start'}
              </button>

              <button
                type="button"
                className="button secondary"
                disabled={busyAction !== null}
                onClick={() => void handleControl('stop')}
              >
                <Square size={14} />
                {busyAction === 'stop' ? 'Stopping...' : 'Stop'}
              </button>
            </div>
          )}
        </div>
      </Card>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Video feed</h2>
          <p className="section-subtitle">
            Live frames published by the selected workers
          </p>
        </div>
      </div>

      {feeds.length === 0 ? (
        <Card flush>
          <div className="video-frame">
            <EmptyState
              icon={<Video size={24} />}
              title="Live Video Stream"
              text="Select a camera to view its live stream."
            />
          </div>
        </Card>
      ) : (
        <div className="live-feed-grid">
          {feeds.map((feed) => (
            <LiveFeed
              key={feed.cameraId}
              cameraId={feed.cameraId}
              name={feed.name}
              url={feed.url}
              failed={Boolean(failedStreams[feed.cameraId])}
              onFailure={() =>
                setFailedStreams((previous) => ({
                  ...previous,
                  [feed.cameraId]: true,
                }))
              }
              onRetry={() => {
                fetchStreamToken(feed.cameraId, true)
                  .then((token) =>
                    setStreamTokens((previous) => ({
                      ...previous,
                      [feed.cameraId]: token,
                    })),
                  )
                  .catch(() => undefined);
                setFailedStreams((previous) => ({
                  ...previous,
                  [feed.cameraId]: false,
                }));
              }}
            />
          ))}
        </div>
      )}

      <div className="live-sections">
        <div className="stats-grid">
          <StatCard
            label="Persons"
            value={snapshot.counts.persons}
            hint="Detected people"
            icon={<Users size={19} />}
          />

          <StatCard
            label="Vehicles"
            value={snapshot.counts.vehicles}
            hint="Detected vehicles"
            icon={<Car size={19} />}
            tone="cyan"
          />

          <StatCard
            label="Active Tracks"
            value={snapshot.counts.tracks}
            hint="Currently tracked"
            icon={<Activity size={19} />}
            tone="violet"
          />

          <StatCard
            label="Events"
            value={snapshot.counts.events}
            hint="Session events"
            icon={<BellRing size={19} />}
            tone="orange"
          />
        </div>

        <div className="grid-2">
          <Card
            title="Class counts"
            meta={`${classCounts.length} classes`}
            flush
          >
            {classCounts.length === 0 ? (
              <EmptyState
                title="No active detections"
                text="Object classes appear here while the worker is running."
              />
            ) : (
              <div className="list">
                {classCounts.map(([className, count]) => (
                  <div
                    className="list-row"
                    key={className}
                  >
                    <div className="list-main">
                      <span className="list-title">{className}</span>
                    </div>
                    <span className="list-value">{count}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card
            title="Active alerts"
            actions={
              <Link
                className="text-link"
                to="/alerts"
              >
                View all
              </Link>
            }
            flush
          >
            {cameraAlerts.length === 0 ? (
              <EmptyState
                title="No active alerts"
                text="Alerts for this camera are shown here in real time."
              />
            ) : (
              <div className="list">
                {cameraAlerts.map((alert) => (
                  <div
                    className="list-row"
                    key={alert.alert_id}
                  >
                    <div className="list-main">
                      <span className="list-title">{alert.title}</span>
                      <span className="list-sub">{alert.description}</span>
                      <span className="list-sub">
                        {formatTime(alert.triggered_at)}
                      </span>
                    </div>
                    <span className={`alert-dot ${alert.severity}`} />
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <Card
          title="Active Tracks"
          meta={`${snapshot.tracks.length} tracks`}
          flush
        >
          {snapshot.tracks.length === 0 ? (
            <EmptyState
              title="No active tracks"
              text="Tracks appear here while the worker is running."
            />
          ) : (
            <div className="list">
              {snapshot.tracks.map((track) => (
                <TrackRow
                  key={track.id}
                  track={track}
                />
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

type LiveFeedProps = {
  cameraId: string;
  name: string;
  url: string;
  failed: boolean;
  onFailure: () => void;
  onRetry: () => void;
};

function LiveFeed({
  cameraId,
  name,
  url,
  failed,
  onFailure,
  onRetry,
}: LiveFeedProps) {
  return (
    <Card
      title={name}
      subtitle={cameraId}
      actions={<Badge tone="info">MJPEG</Badge>}
      flush
    >
      <div className="video-frame">
        {failed ? (
          <EmptyState
            icon={<Video size={24} />}
            title="Live Video Stream"
            text="Start the worker to publish the MJPEG stream."
            action={
              <button
                type="button"
                className="button secondary"
                onClick={onRetry}
              >
                Retry stream
              </button>
            }
          />
        ) : (
          <img
            key={url}
            className="video-stream"
            src={url}
            alt={`Live video stream for ${name}`}
            onError={onFailure}
          />
        )}
      </div>
    </Card>
  );
}

type TrackRowProps = {
  track: LiveTrack;
};

function TrackRow({
  track,
}: TrackRowProps) {
  return (
    <div className="list-row">
      <div className="list-main">
        <span className="list-title">
          #{track.id} · {track.className}
        </span>

        <span className="list-sub">
          Camera: {track.cameraId}
        </span>
      </div>

      <div className="list-meta">
        <span className="list-value">
          {(track.confidence * 100).toFixed(1)}%
        </span>

        <span className="list-sub">Confidence</span>
      </div>

      <Badge tone="success">{track.status}</Badge>
    </div>
  );
}

export default Live;
