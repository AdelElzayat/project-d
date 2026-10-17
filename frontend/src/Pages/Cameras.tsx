import { useState, type FormEvent } from 'react';

import {
  Camera as CameraIcon,
  Edit2,
  MapPin,
  Plus,
  Search,
  Trash2,
  Video,
  X,
} from 'lucide-react';

import { useCameras } from '../state/CameraContext';
import type { Camera } from '../types';

const emptyForm = {
  name: '',
  source: '',
  location: '',
  status: 'Online' as Camera['status'],
};

export default function Cameras() {
  const {
    cameras,
    isLoading,
    error,
    addCamera,
    updateCamera,
    deleteCamera,
  } = useCameras();

  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Camera | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');

  const filtered = cameras.filter((camera) =>
    `${camera.name} ${camera.location} ${camera.stream_url}`.toLowerCase()
      .includes(query.toLowerCase()),
  );

  function openAdd() {
    setEditing(null);
    setForm(emptyForm);
    setError('');
    setShowForm(true);
  }

  function openEdit(camera: Camera) {
    setEditing(camera);

    setForm({
      name: camera.name,
      stream_url: camera.stream_url,
      location: camera.location,
      status: camera.status,
    });

    setError('');
    setShowForm(true);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!form.name.trim() || !form.source.trim()) {
      setError('Camera name and video source are required.');
      return;
    }

    if (editing) {
      await updateCamera({
        ...editing,
        ...form,
        camera_id: editing.camera_id,
      });
    } else {
      await addCamera({
        ...form,
        camera_id: crypto.randomUUID(),
        status: 'Online',
        stream_url: form.source,
      });
    }

    setShowForm(false);
  }

  async function handleDelete(camera: Camera) {
    const confirmed = window.confirm(
      `Delete "${camera.name}"?`,
    );

    if (confirmed) {
      await deleteCamera(camera.camera_id);
    }
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">CONFIGURATION</div>
          <h1>Cameras &amp; video sources</h1>
          <p>
            Add, update, and manage your video sources.
          </p>
        </div>

        <button className="primary-button" onClick={openAdd}>
          <Plus size={17} />
          Add camera
        </button>
      </div>

      <div className="list-toolbar">
        <div className="search-box">
          <Search size={17} />

          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search cameras, locations, sources..."
          />
        </div>

        <span className="result-count">
          {filtered.length} source{filtered.length !== 1 ? 's' : ''}
        </span>
      </div>

      <div className="camera-table-wrap">
        <table className="camera-table">
          <thead>
            <tr>
              <th>CAMERA</th>
              <th>VIDEO SOURCE</th>
              <th>LOCATION</th>
              <th>STATUS</th>
              <th>ACTIONS</th>
            </tr>
          </thead>

          <tbody>
            {cameras.map((camera) => (
              <tr key={camera.camera_id}>
                <td>
                  <div className="table-camera">
                    <div className="table-camera-icon">
                      <CameraIcon size={18} />
                    </div>

                    <div>
                      <b>{camera.name}</b>
                      <small>{camera.camera_id}</small>
                    </div>
                  </div>
                </td>

                <td>
                  <div className="source-cell">
                    <Video size={15} />
                    <span title={camera.stream_url}>
                      {camera.stream_url}
                    </span>
                  </div>
                </td>
                </td>

                <td>
                  <span className="table-location">
                    <MapPin size={14} />
                    {camera.location || 'Not set'}
                  </span>
                </td>

                <td>
                  <span
                    className={`status-pill ${camera.status.toLowerCase()}`}
                  >
                    <i />
                    {camera.status}
                  </span>
                </td>

                <td>
                  <div className="table-actions">
                    <button
                      onClick={() => openEdit(camera)}
                      aria-label="Edit camera"
                    >
                      <Edit2 size={16} />
                    </button>

                    <button
                      className="danger-action"
                      onClick={() => handleDelete(camera)}
                      aria-label="Delete camera"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}

            {filtered.length === 0 && (
              <tr>
                <td colSpan={5}>
                  <div className="table-empty">
                    <CameraIcon size={25} />
                    <b>No video sources found</b>
                    <span>
                      Try another search or add a camera.
                    </span>

                    <button
                      className="secondary-button"
                      onClick={openAdd}
                    >
                      <Plus size={16} />
                      Add camera
                    </button>
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

        <div className="info-mark">i</div>

        <p>
          <b>Backend integration note</b>
          <br />
          This version uses local browser storage for demo data.
          Connect camera operations to the team API when available.
        </p>

      {showForm && (
        <div
          className="modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setShowForm(false);
            }
          }}
        >
          <div className="modal-card">
            <div className="modal-heading">
              <div>
                <div className="eyebrow">
                  {editing ? 'UPDATE SOURCE' : 'NEW SOURCE'}
                </div>

                <h2>
                  {editing ? 'Edit camera' : 'Add a camera'}
                </h2>

                <p>Configure the video source details.</p>
              </div>

              <button
                className="modal-close"
                onClick={() => setShowForm(false)}
                aria-label="Close form"
              >
                <X size={19} />
              </button>
            </div>

            <form onSubmit={submit} className="camera-form">
              <label>
                Camera name *
                <input
                  value={form.name}
                  onChange={(event) =>
                    setForm({ ...form, name: event.target.value })
                  }
                  placeholder="e.g. North Entrance"
                  required
                />
              </label>

              <label>
                Video source URL *
                <input
                  value={form.source}
                  onChange={(event) =>
                    setForm({ ...form, source: event.target.value })
                  }
                  placeholder="rtsp://192.168.1.10:554/stream"
                  required
                />
              </label>

              <label>
                Location
                <input
                  value={form.location}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      location: event.target.value,
                    })
                  }
                  placeholder="e.g. Building A - Floor 1"
                />
              </label>

              <label>
                Status
                <select
                  value={form.status}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      status: event.target.value as Camera['status'],
                    })
                  }
                >
                  <option value="Online">Online</option>
                  <option value="Offline">Offline</option>
                </select>
              </label>

              {error && <p className="form-error">{error}</p>}

              <div className="modal-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setShowForm(false)}
                >
                  Cancel
                </button>

                <button type="submit" className="primary-button">
                  {editing ? 'Save changes' : 'Add camera'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}





