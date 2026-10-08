function Dashboard() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Dashboard</h2>
          <p>Overview of your video analytics system.</p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <span className="stat-label">Active Cameras</span>
          <strong>12</strong>
          <small>Currently connected</small>
        </div>

        <div className="stat-card">
          <span className="stat-label">Events Today</span>
          <strong>248</strong>
          <small>Detected events</small>
        </div>

        <div className="stat-card">
          <span className="stat-label">Active Alerts</span>
          <strong>7</strong>
          <small>Need attention</small>
        </div>

        <div className="stat-card">
          <span className="stat-label">Active Sessions</span>
          <strong>4</strong>
          <small>Running sessions</small>
        </div>
      </div>

      <div className="content-grid">
        <section className="panel">
          <div className="panel-header">
            <h3>Recent Events</h3>
            <span>Today</span>
          </div>

          <div className="empty-state">
            <div className="empty-icon">◈</div>
            <h4>No live data yet</h4>
            <p>
              Event data will appear here when the backend is connected.
            </p>
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <h3>System Status</h3>
            <span className="online">Online</span>
          </div>

          <div className="system-row">
            <span>Backend API</span>
            <strong>Ready</strong>
          </div>

          <div className="system-row">
            <span>Database</span>
            <strong>Ready</strong>
          </div>

          <div className="system-row">
            <span>WebSocket</span>
            <strong>Ready</strong>
          </div>
        </section>
      </div>
    </div>
  );
}

export default Dashboard;