import { useEffect, useMemo, useState } from 'react';

import { Play, Square } from 'lucide-react';
import { Link } from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import {
  fetchAlerts,
  getApiBaseUrl,
  getToken,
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

function Live() {
  const { role } = useAuth();
  const { cameras } = useCameras();
  const { alerts: liveAlerts } = useAlertNotifications();

  const [selectedCameraId, setSelectedCameraId] = useState('');
  const [connected, setConnected] = useState(false);
  const [streamFailed, setStreamFailed] = useState(false);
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
      return;
    }

    if (!cameras.some((camera) => camera.camera_id === selectedCameraId)) {
      setSelectedCameraId(cameras[0].camera_id);
    }
  }, [cameras, selectedCameraId]);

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

  const token = getToken();
  const mjpegUrl = selectedCameraId
    ? `${getApiBaseUrl()}/stream/${encodeURIComponent(selectedCameraId)}${token ? `?token=${encodeURIComponent(token)}` : ''}`
    : '';

  useEffect(() => {
    setStreamFailed(false);
    setActionError(null);
    setActionNotice(null);
  }, [mjpegUrl]);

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
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Live Monitoring</h2>

          <p>
            Real-time video analytics and tracking.
          </p>
        </div>

        <div
          className={
            connected
              ? 'connection-status connected'
              : 'connection-status'
          }
        >
          <span></span>

          {connected ? 'Live' : 'Disconnected'}
        </div>
      </div>

      <section className="live-controls">
        <label>
          <span>Camera</span>

          <select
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
        </label>

        {role === 'admin' && selectedCameraId && (
          <div className="live-actions">
            <button
              type="button"
              className="primary-button"
              disabled={busyAction !== null}
              onClick={() => void handleControl('start')}
            >
              <Play size={15} />
              {busyAction === 'start' ? 'Starting...' : 'Start'}
            </button>

            <button
              type="button"
              className="secondary-button"
              disabled={busyAction !== null}
              onClick={() => void handleControl('stop')}
            >
              <Square size={14} />
              {busyAction === 'stop' ? 'Stopping...' : 'Stop'}
            </button>
          </div>
        )}
      </section>

      {actionError && <p className="form-error">{actionError}</p>}

      {actionNotice && <p className="live-notice">{actionNotice}</p>}

      <section className="video-viewer">
        {!selectedCameraId ? (
          <div className="video-placeholder">
            <div className="video-icon">▣</div>

            <h3>Live Video Stream</h3>

            <p>
              Select a camera to view its live stream.
            </p>
          </div>
        ) : streamFailed ? (
          <div className="video-placeholder">
            <div className="video-icon">▣</div>

            <h3>Live Video Stream</h3>

            <p>
              Start the worker to publish the MJPEG stream.
            </p>

            <button
              className="secondary-button"
              onClick={() => setStreamFailed(false)}
            >
              Retry stream
            </button>
          </div>
        ) : (
          <img
            key={mjpegUrl}
            className="video-stream"
            src={mjpegUrl}
            alt={`Live video stream for ${selectedCamera?.name ?? selectedCameraId}`}
            onError={() => setStreamFailed(true)}
          />
        )}
      </section>

      <section className="live-stats">
        <LiveStat
          title="Persons"
          value={snapshot.counts.persons}
        />

        <LiveStat
          title="Vehicles"
          value={snapshot.counts.vehicles}
        />

        <LiveStat
          title="Active Tracks"
          value={snapshot.counts.tracks}
        />

        <LiveStat
          title="Events"
          value={snapshot.counts.events}
        />
      </section>

      <div className="content-grid">
        <section className="panel">
          <div className="panel-header">
            <h3>Class counts</h3>

            <span>{classCounts.length} classes</span>
          </div>

          {classCounts.length === 0 ? (
            <div className="tracks-empty">
              <h4>No active detections</h4>

              <p>Object classes appear here while the worker is running.</p>
            </div>
          ) : (
            <div className="class-count-list">
              {classCounts.map(([className, count]) => (
                <div
                  className="class-count-row"
                  key={className}
                >
                  <strong>{className}</strong>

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

          {alertError && <p className="form-error">{alertError}</p>}

          {cameraAlerts.length === 0 ? (
            <div className="tracks-empty">
              <h4>No active alerts</h4>

              <p>Alerts for this camera are shown here in real time.</p>
            </div>
          ) : (
            <div className="live-alert-list">
              {cameraAlerts.map((alert) => (
                <div
                  className="live-alert-row"
                  key={alert.alert_id}
                >
                  <span className={`alert-dot ${alert.severity}`}></span>

                  <div className="live-alert-body">
                    <strong>{alert.title}</strong>

                    <span>{alert.description}</span>

                    <small>{formatTime(alert.triggered_at)}</small>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel tracks-panel">
        <div className="panel-header">
          <h3>Active Tracks</h3>

          <span>
            {snapshot.tracks.length} tracks
          </span>
        </div>

        {snapshot.tracks.length === 0 ? (
          <div className="tracks-empty">
            <h4>No active tracks</h4>

            <p>Tracks appear here while the worker is running.</p>
          </div>
        ) : (
          <div className="tracks-list">
            {snapshot.tracks.map((track) => (
              <TrackRow
                key={track.id}
                track={track}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

type LiveStatProps = {
  title: string;
  value: number;
};

function LiveStat({
  title,
  value,
}: LiveStatProps) {
  return (
    <div className="live-stat-card">
      <span>{title}</span>

      <strong>{value}</strong>
    </div>
  );
}

type TrackRowProps = {
  track: LiveTrack;
};

function TrackRow({
  track,
}: TrackRowProps) {
  return (
    <div className="track-row">
      <div className="track-id">
        <strong>#{track.id}</strong>
      </div>

      <div>
        <strong>{track.className}</strong>

        <span>
          Camera: {track.cameraId}
        </span>
      </div>

      <div>
        <strong>
          {(track.confidence * 100).toFixed(1)}%
        </strong>

        <span>Confidence</span>
      </div>

      <span className="badge success">
        {track.status}
      </span>
    </div>
  );
}

export default Live;
