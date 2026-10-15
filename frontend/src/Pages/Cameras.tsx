import { useEffect, useState } from "react";

import { fetchCameras, getApiBaseUrl } from "../Services/api";

type Camera = {
  camera_id?: string;
  name?: string;
  location?: string;
  status?: string;
};

function Cameras() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchCameras()
      .then((data) => {
        if (!active) {
          return;
        }
        const list = (data as { cameras?: Camera[] }).cameras;
        if (Array.isArray(list)) {
          setCameras(list);
        }
      })
      .catch((fetchError: unknown) => {
        if (active) {
          setError(fetchError instanceof Error ? fetchError.message : "Request failed");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Cameras</h2>
          <p>Manage and monitor connected cameras. API: {getApiBaseUrl()}</p>
          {error ? <p>{error}</p> : null}
        </div>

        <button className="primary-button">+ Add Camera</button>
      </div>

      <div className="cards-grid">
        {(cameras.length > 0
          ? cameras.map((camera, index) => ({
              id: camera.camera_id ?? String(index + 1),
              name: camera.name ?? `Camera ${index + 1}`,
              zone: camera.location ?? `Zone ${index + 1}`,
              status: camera.status ?? "Connected",
            }))
          : [1, 2, 3, 4].map((camera) => ({
              id: String(camera),
              name: `Camera ${camera}`,
              zone: `Zone ${camera}`,
              status: "Connected",
            }))
        ).map((camera) => (
          <div className="camera-card" key={camera.id}>
            <div className="camera-preview">
              <span>{camera.name}</span>
              <span className="camera-live">LIVE</span>
            </div>

            <div className="camera-info">
              <div>
                <h3>{camera.name}</h3>
                <p>{camera.zone}</p>
              </div>

              <span className="connected">{camera.status}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default Cameras;