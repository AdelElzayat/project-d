import { useRef, useState, type FormEvent } from 'react';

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

import { Link } from 'react-router-dom';

import { useCameras, type CameraInput } from '../state/CameraContext';
import type { Camera } from '../types';

type CameraForm = {
  name: string;
  stream_url: string;
  location: string;
  status: 'online' | 'offline';
  credentials: string;
};

const emptyForm: CameraForm = {
  name: '',
  stream_url: '',
  location: '',
  status: 'online',
  credentials: '',
};

function statusLabel(status: string): string {
  return status.toLowerCase() === 'online' ? 'Online' : 'Offline';
}

export default function Cameras() {
  const {
    cameras,
    isLoading,
    error: loadError,
    addCamera,
    updateCamera,
    deleteCamera,
  } = useCameras();

  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Camera | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<CameraForm>(emptyForm);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [formError, setFormError] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const imageInput = useRef<HTMLInputElement>(null);

  const filtered = cameras.filter((camera) =>
    `${camera.name} ${camera.location ?? ''} ${camera.stream_url ?? ''}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );

  function resetForm() {
    setForm(emptyForm);
    setImageFile(null);
    setFormError('');

    if (imageInput.current) {
      imageInput.current.value = '';
    }
  }

  function openAdd() {
    setEditing(null);
    resetForm();
    setShowForm(true);
  }

  function openEdit(camera: Camera) {
    setEditing(camera);
    setForm({
      name: camera.name,
      stream_url: camera.stream_url ?? '',
      location: camera.location ?? '',
      status: camera.status.toLowerCase() === 'online' ? 'online' : 'offline',
      credentials: '',
    });
    setImageFile(null);
    setFormError('');

    if (imageInput.current) {
      imageInput.current.value = '';
    }

    setShowForm(true);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!form.name.trim() || !form.stream_url.trim()) {
      setFormError('Camera name and video source are required.');
      return;
    }

    const payload: CameraInput = {
      name: form.name.trim(),
      stream_url: form.stream_url.trim(),
      location: form.location.trim(),
      status: form.status,
      credentials: form.credentials.trim() || undefined,
      reference_image: imageFile,
    };

    setIsSaving(true);
    setFormError('');

    try {
      if (editing) {
        await updateCamera(editing.camera_id, payload);
      } else {
        await addCamera(payload);
      }

      setShowForm(false);
      resetForm();
    } catch (saveError) {
      setFormError(
        saveError instanceof Error
          ? saveError.message
          : 'Could not save the camera.',
      );
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete(camera: Camera) {
    const confirmed = window.confirm(
      `Delete "${camera.name}"?`,
    );

    if (!confirmed) return;

    try {
      await deleteCamera(camera.camera_id);
    } catch (deleteError) {
      window.alert(
        deleteError instanceof Error
          ? deleteError.message
          : 'Could not delete the camera.',
      );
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

      {loadError && <p className="form-error">{loadError}</p>}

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
            {isLoading && (
              <tr>
                <td colSpan={5}>
                  <div className="table-empty">
                    <span>Loading cameras...</span>
                  </div>
                </td>
              </tr>
            )}

            {filtered.map((camera) => (
              <tr key={camera.camera_id}>
                <td>
                  <div className="table-camera">
                    <div className="table-camera-icon">
                      <CameraIcon size={18} />
                    </div>

                    <div>
                      <b>
                        <Link
                          to={`/cameras/${encodeURIComponent(camera.camera_id)}`}
                        >
                          {camera.name}
                        </Link>
                      </b>
                      <small>{camera.camera_id}</small>
                    </div>
                  </div>
                </td>

                <td>
                  <div className="source-cell">
                    <Video size={15} />
                    <span title={camera.stream_url ?? undefined}>
                      {camera.stream_url || 'Not set'}
                    </span>
                  </div>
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
                    {statusLabel(camera.status)}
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
                      onClick={() => void handleDelete(camera)}
                      aria-label="Delete camera"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}

            {!isLoading && filtered.length === 0 && (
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
                  value={form.stream_url}
                  onChange={(event) =>
                    setForm({ ...form, stream_url: event.target.value })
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
                      status: event.target.value as CameraForm['status'],
                    })
                  }
                >
                  <option value="online">Online</option>
                  <option value="offline">Offline</option>
                </select>
              </label>

              <label>
                Camera credentials
                <input
                  type="password"
                  value={form.credentials}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      credentials: event.target.value,
                    })
                  }
                  placeholder={
                    editing
                      ? 'Leave blank to keep the stored credentials'
                      : 'username:password (optional)'
                  }
                  autoComplete="new-password"
                />
              </label>

              <label>
                Reference image
                <input
                  ref={imageInput}
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/bmp"
                  onChange={(event) =>
                    setImageFile(event.target.files?.[0] ?? null)
                  }
                />
              </label>

              {formError && <p className="form-error">{formError}</p>}

              <div className="modal-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setShowForm(false)}
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  className="primary-button"
                  disabled={isSaving}
                >
                  {isSaving
                    ? 'Saving...'
                    : editing
                      ? 'Save changes'
                      : 'Add camera'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
