function Alerts() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Alerts</h2>
          <p>Monitor important system and detection alerts.</p>
        </div>
      </div>

      <div className="alert-list">
        <div className="alert-card critical">
          <div className="alert-icon">!</div>

          <div>
            <h3>Unauthorized Zone Activity</h3>
            <p>Camera 03 detected activity in a restricted zone.</p>
            <small>2 minutes ago</small>
          </div>
        </div>

        <div className="alert-card warning">
          <div className="alert-icon">!</div>

          <div>
            <h3>Camera Connection Warning</h3>
            <p>Camera 07 connection is unstable.</p>
            <small>15 minutes ago</small>
          </div>
        </div>

        <div className="alert-card info">
          <div className="alert-icon">i</div>

          <div>
            <h3>Session Started</h3>
            <p>A new analytics session has started.</p>
            <small>30 minutes ago</small>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Alerts;