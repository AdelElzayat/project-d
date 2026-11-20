import {
  Activity,
  Database,
  Radio,
  Server,
} from 'lucide-react';

export default function SystemHealth() {
  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">SYSTEM</div>
          <h1 className="page-title">System Health</h1>
          <p className="page-subtitle">
            Status of the API, data services, and monitoring workers.
          </p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">API service</span>
            <div className="stat-icon tone-violet">
              <Server size={19} />
            </div>
          </div>
          <strong className="stat-value">—</strong>
          <small className="stat-hint">Awaiting health check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Database</span>
            <div className="stat-icon tone-blue">
              <Database size={19} />
            </div>
          </div>
          <strong className="stat-value">—</strong>
          <small className="stat-hint">Awaiting connection check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Event stream</span>
            <div className="stat-icon tone-orange">
              <Radio size={19} />
            </div>
          </div>
          <strong className="stat-value">—</strong>
          <small className="stat-hint">Awaiting connection check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Online workers</span>
            <div className="stat-icon tone-green">
              <Activity size={19} />
            </div>
          </div>
          <strong className="stat-value">—</strong>
          <small className="stat-hint">Awaiting worker status</small>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Service checks</h2>
          <p className="section-subtitle">Dependency status reported by the backend</p>
        </div>
      </div>

      <section className="card">
        <div className="card-header">
          <div className="card-title">Services</div>
          <span className="card-meta">—</span>
        </div>

        <div className="empty-state">
          <div className="empty-title">No health data yet</div>
          <p className="empty-text">
            Service checks will appear here once the health endpoint is wired in.
          </p>
        </div>
      </section>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Worker status</h2>
          <p className="section-subtitle">Cameras currently publishing frames</p>
        </div>
      </div>

      <section className="card">
        <div className="card-header">
          <div className="card-title">Workers</div>
          <span className="card-meta">—</span>
        </div>

        <div className="empty-state">
          <div className="empty-title">No workers registered</div>
          <p className="empty-text">
            Worker details will appear here once the status feed is wired in.
          </p>
        </div>
      </section>
    </div>
  );
}
