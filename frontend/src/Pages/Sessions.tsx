function Sessions() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Sessions</h2>
          <p>Track active and completed analytics sessions.</p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h3>Analytics Sessions</h3>
          <span>4 Active</span>
        </div>

        <div className="session-list">
          <div className="session-row">
            <div>
              <strong>Session #1001</strong>
              <p>Camera 01 · Entrance</p>
            </div>

            <span className="badge success">Running</span>
          </div>

          <div className="session-row">
            <div>
              <strong>Session #1002</strong>
              <p>Camera 02 · Parking</p>
            </div>

            <span className="badge success">Running</span>
          </div>

          <div className="session-row">
            <div>
              <strong>Session #1003</strong>
              <p>Camera 03 · Hall</p>
            </div>

            <span className="badge warning">Processing</span>
          </div>
        </div>
      </section>
    </div>
  );
}

export default Sessions;