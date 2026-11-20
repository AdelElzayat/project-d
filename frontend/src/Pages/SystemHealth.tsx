import {
  Activity,
  Database,
  Radio,
  Server,
} from 'lucide-react';

export default function SystemHealth() {
  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">SYSTEM</div>
          <h1>System Health</h1>
          <p>
            Status of the API, data services, and monitoring workers.
          </p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span>API service</span>
            <div className="stat-icon purple">
              <Server size={19} />
            </div>
          </div>
          <strong>—</strong>
          <small>Awaiting health check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Database</span>
            <div className="stat-icon blue">
              <Database size={19} />
            </div>
          </div>
          <strong>—</strong>
          <small>Awaiting connection check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Event stream</span>
            <div className="stat-icon orange">
              <Radio size={19} />
            </div>
          </div>
          <strong>—</strong>
          <small>Awaiting connection check</small>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>Online workers</span>
            <div className="stat-icon green">
              <Activity size={19} />
            </div>
          </div>
          <strong>—</strong>
          <small>Awaiting worker status</small>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <h2>Service checks</h2>
          <p>Dependency status reported by the backend</p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h3>Services</h3>
          <span>—</span>
        </div>

        <div className="tracks-empty">
          <h4>No health data yet</h4>
          <p>Service checks will appear here once the health endpoint is wired in.</p>
        </div>
      </section>

      <div className="section-heading">
        <div>
          <h2>Worker status</h2>
          <p>Cameras currently publishing frames</p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h3>Workers</h3>
          <span>—</span>
        </div>

        <div className="tracks-empty">
          <h4>No workers registered</h4>
          <p>Worker details will appear here once the status feed is wired in.</p>
        </div>
      </section>
    </div>
  );
}
