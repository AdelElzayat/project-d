import {
  Activity,
  ArrowUpRight,
  Camera,
  CheckCircle2,
  Clock3,
  Plus,
} from 'lucide-react';

import { Link } from 'react-router-dom';
import { useCameras } from '../state/CameraContext';

export default function Dashboard() {
  const { cameras } = useCameras();

  const online = cameras.filter(
    (camera) => camera.status === 'online',
  ).length;

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">OVERVIEW</div>
          <h1>Dashboard</h1>
          <p>
            Monitor your video sources and configure your
            analysis areas.
          </p>
        </div>

        <Link className="primary-button" to="/cameras">
          <Plus size={17} />
          Add camera
        </Link>
      </div>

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
            <span>Online sources</span>
            <div className="stat-icon green">
              <CheckCircle2 size={19} />
            </div>
          </div>
          <strong>{online}</strong>
          <small>Ready to stream · Demo data</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Zones configured</span>
            <div className="stat-icon orange">
              <Activity size={19} />
            </div>
          </div>
          <strong>04</strong>
          <small>Demo statistic</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Last updated</span>
            <div className="stat-icon blue">
              <Clock3 size={19} />
            </div>
          </div>
          <strong className="stat-time">Just now</strong>
          <small>Local demo workspace</small>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <h2>Video sources</h2>
          <p>Your configured cameras</p>
        </div>

        <Link className="text-link" to="/cameras">
          View all <ArrowUpRight size={15} />
        </Link>
      </div>

      <div className="camera-grid">
        {cameras.slice(0, 3).map((camera, index) => (
          <div className="camera-card" key={camera.camera_id}>
            <div className={`camera-thumb thumb-${index + 1}`}>
              <span className="camera-live">
                <i
                  className={
                    camera.status === 'online' ? '' : 'offline'
                  }
                />
                {camera.status.toUpperCase()}
              </span>

              <Camera size={36} className="thumb-video-icon" />

              <span className="thumb-id">
                CAM-{String(index + 1).padStart(2, '0')}
              </span>
            </div>

            <div className="camera-card-body">
              <div>
                <h3>{camera.name}</h3>
                <p>{camera.location || 'Location not set'}</p>
              </div>

              <Link
                to={`/editor?camera=${camera.camera_id}`}
                className="icon-link"
                aria-label={`Edit ${camera.name}`}
              >
                <ArrowUpRight size={17} />
              </Link>
            </div>

            <div className="camera-card-foot">
              <span>
                <span
                  className={`tiny-status ${
                    camera.status === 'online'
                      ? 'online'
                      : 'offline'
                  }`}
                />
                {camera.status === 'online' ? 'Online' : 'Offline'}
              </span>

              <span>Video source</span>
            </div>
          </div>
        ))}

        {cameras.length === 0 && (
          <div className="empty-state">
            No cameras yet. Add a video source to get started.
          </div>
        )}
      </div>

      <div className="editor-promo">
        <div className="promo-icon">
          <Activity size={23} />
        </div>

        <div>
          <h3>Define your monitoring areas</h3>
          <p>
            Draw zones and lines over a camera reference image.
          </p>
        </div>

        <Link to="/editor" className="secondary-button">
          Open zone editor <ArrowUpRight size={16} />
        </Link>
      </div>
    </div>
  );
}