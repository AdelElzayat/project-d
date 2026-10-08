function Cameras() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Cameras</h2>
          <p>Manage and monitor connected cameras.</p>
        </div>

        <button className="primary-button">+ Add Camera</button>
      </div>

      <div className="cards-grid">
        {[1, 2, 3, 4].map((camera) => (
          <div className="camera-card" key={camera}>
            <div className="camera-preview">
              <span>Camera {camera}</span>
              <span className="camera-live">LIVE</span>
            </div>

            <div className="camera-info">
              <div>
                <h3>Camera {camera}</h3>
                <p>Zone {camera}</p>
              </div>

              <span className="connected">Connected</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default Cameras;