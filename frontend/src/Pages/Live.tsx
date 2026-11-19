import { useEffect, useRef, useState } from "react";

import { getApiBaseUrl } from "../Services/api";
import type { LiveData, LiveTrack, ServerMessage } from "../Services/websocket";
import { connectWebSocket } from "../Services/websocket";

function Live() {
  const [connected, setConnected] = useState(false);
  const [streamFailed, setStreamFailed] = useState(false);

  const mjpegUrl =
    import.meta.env.VITE_MJPEG_URL ?? "http://127.0.0.1:8001/stream.mjpg";

  const [liveData, setLiveData] = useState<LiveData>({
    type: "live_update",

    counts: {
      persons: 0,
      vehicles: 0,
      tracks: 0,
      events: 0,
    },

    tracks: [],
  });

  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const apiBase = getApiBaseUrl();
    const wsBase = apiBase.startsWith("https")
      ? apiBase.replace(/^https/, "wss")
      : apiBase.replace(/^http/, "ws");
    socketRef.current = connectWebSocket(
      `${wsBase}/ws`,
      (message: ServerMessage) => {
        if (message.type === "tracks") {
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
            counts?: Partial<LiveData["counts"]>;
          };
          const tracks: LiveTrack[] = (payload.tracks ?? []).map((track, index) => ({
            id: String(track.track_id ?? track.id ?? index),
            className: track.className ?? `class-${track.class_id ?? 0}`,
            confidence: Number(track.confidence ?? 0),
            cameraId: String(track.camera_id ?? message.camera_id),
            status: String(track.status ?? "Active"),
          }));
          setLiveData((previous) => ({
            ...previous,
            type: "live_update",
            counts: {
              ...previous.counts,
              tracks: tracks.length,
              ...(payload.counts ?? {}),
            },
            tracks,
          }));
        } else if (message.type === "counts") {
          const counts = message.payload as Partial<LiveData["counts"]>;
          setLiveData((previous) => ({
            ...previous,
            counts: { ...previous.counts, ...counts },
          }));
        } else if (message.type === "event" || message.type === "alert") {
          setLiveData((previous) => ({
            ...previous,
            counts: { ...previous.counts, events: previous.counts.events + 1 },
          }));
        }
      },
      () => setConnected(true),
      () => setConnected(false),
      () => setConnected(false),
    );

    return () => {
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, []);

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
              ? "connection-status connected"
              : "connection-status"
          }
        >
          <span></span>

          {connected ? "Live" : "Disconnected"}
        </div>
      </div>

      <section className="video-viewer">
        {streamFailed ? (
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
            className="video-stream"
            src={mjpegUrl}
            alt="Live video stream"
            onError={() => setStreamFailed(true)}
          />
        )}
      </section>

      <section className="live-stats">
        <LiveStat
          title="Persons"
          value={liveData.counts.persons}
        />

        <LiveStat
          title="Vehicles"
          value={liveData.counts.vehicles}
        />

        <LiveStat
          title="Active Tracks"
          value={liveData.counts.tracks}
        />

        <LiveStat
          title="Events"
          value={liveData.counts.events}
        />
      </section>

      <section className="panel tracks-panel">
        <div className="panel-header">
          <h3>Active Tracks</h3>

          <span>
            {liveData.tracks.length} tracks
          </span>
        </div>

        <div className="tracks-list">
          {liveData.tracks.map((track) => (
            <TrackRow
              key={track.id}
              track={track}
            />
          ))}
        </div>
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