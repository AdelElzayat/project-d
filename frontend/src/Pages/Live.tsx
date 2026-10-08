import { useEffect, useState } from "react";

import type { LiveData, LiveTrack } from "../services/websocket";

function Live() {
  const [connected, setConnected] = useState(true);

  const [liveData, setLiveData] = useState<LiveData>({
    type: "live_update",

    counts: {
      persons: 12,
      vehicles: 4,
      tracks: 8,
      events: 23,
    },

    tracks: [
      {
        id: "1",
        className: "person",
        confidence: 0.96,
        cameraId: "camera-01",
        status: "Active",
      },

      {
        id: "2",
        className: "vehicle",
        confidence: 0.91,
        cameraId: "camera-01",
        status: "Active",
      },

      {
        id: "3",
        className: "person",
        confidence: 0.89,
        cameraId: "camera-02",
        status: "Active",
      },

      {
        id: "4",
        className: "vehicle",
        confidence: 0.94,
        cameraId: "camera-02",
        status: "Active",
      },
    ],
  });

  useEffect(() => {
    const timer = setTimeout(() => {
      setLiveData({
        type: "live_update",

        counts: {
          persons: 15,
          vehicles: 5,
          tracks: 10,
          events: 27,
        },

        tracks: [
          {
            id: "1",
            className: "person",
            confidence: 0.97,
            cameraId: "camera-01",
            status: "Active",
          },

          {
            id: "2",
            className: "vehicle",
            confidence: 0.93,
            cameraId: "camera-01",
            status: "Active",
          },

          {
            id: "3",
            className: "person",
            confidence: 0.91,
            cameraId: "camera-02",
            status: "Active",
          },

          {
            id: "4",
            className: "vehicle",
            confidence: 0.95,
            cameraId: "camera-03",
            status: "Active",
          },
        ],
      });
    }, 2000);

    return () => {
      clearTimeout(timer);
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

          {connected ? "Mock Data" : "Disconnected"}
        </div>
      </div>

      <section className="video-viewer">
        <div className="video-placeholder">
          <div className="video-icon">▣</div>

          <h3>Live Video Stream</h3>

          <p>
            Camera video stream will appear here.
          </p>

          <span>
            Video viewer placeholder
          </span>
        </div>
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