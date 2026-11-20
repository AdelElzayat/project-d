import { useRef, useState, type FormEvent } from 'react';

import {
  Camera as CameraIcon,
  Edit2,
  MapPin,
  Plus,
  Search,
  Trash2,
  Video,
} from 'lucide-react';

import { Link } from 'react-router-dom';

import {
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
  StatusPill,
} from '../components/ui';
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

  const onlineCount = cameras.filter(
    (camera) => camera.status.toLowerCase() === 'online',
  ).length;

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
      <PageHeader
        eyebrow="CONFIGURATION"
        title="Cameras & video sources"
        subtitle="Add, update, and manage your video sources."
        actions={
          <button type="button" className="button primary" onClick={openAdd}>
            <Plus size={17} />
            Add camera
          </button>
        }
      />

      <div className="stats-grid">
        <StatCard
          label="Total cameras"
          value={cameras.length}
          hint="Configured video sources"
          icon={<CameraIcon size={19} />}
        />
        <StatCard
          label="Online"
          value={onlineCount}
          hint="Streams reporting online"
          icon={<Video size={19} />}
          tone="green"
        />
        <StatCard
          label="Offline"
          value={cameras.length - onlineCount}
          hint="Need attention"
          icon={<Video size={19} />}
          tone="orange"
        />
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Video sources</h2>
          <p className="section-subtitle">
            Cameras registered in this workspace
          </p>
        </div>
      </div>

      <div className="card filter-panel">
        <div className="filter-grid">
          <Field label="Search cameras" htmlFor="camera-search">
            <div className="input-wrap">
              <Search size={16} />
              <input
                id="camera-search"
                className="input"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search cameras, locations, sources..."
              />
            </div>
          </Field>

          <div className="filter-actions">
            <span className="result-count">
              {filtered.length} source{filtered.length !== 1 ? 's' : ''}
            </span>
          </div>
        </div>
      </div>

      {loadError && <ErrorBanner message={loadError} />}

      <Card
        title="Camera sources"
        subtitle="All configured cameras and streams"
        meta={`${filtered.length} total`}
        flush
      >
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Camera</th>
                <th>Video source</th>
                <th>Location</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={5}>
                    <LoadingState label="Loading cameras..." />
                  </td>
                </tr>
              )}

              {filtered.map((camera) => (
                <tr key={camera.camera_id}>
                  <td>
                    <div className="cell-primary">
                      <div className="cell-icon">
                        <CameraIcon size={17} />
                      </div>
                      <div>
                        <strong>
                          <Link
                            className="text-link"
                            to={`/cameras/${encodeURIComponent(camera.camera_id)}`}
                          >
                            {camera.name}
                          </Link>
                        </strong>
                        <small className="mono">{camera.camera_id}</small>
                      </div>
                    </div>
                  </td>

                  <td>
                    <div className="source-cell">
                      <Video size={15} />
                      <span
                        className="mono truncate"
                        title={camera.stream_url ?? undefined}
                      >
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
                    <StatusPill status={camera.status}>
                      {statusLabel(camera.status)}
                    </StatusPill>
                  </td>

                  <td>
                    <div className="table-actions">
                      <button
                        type="button"
                        className="icon-action"
                        onClick={() => openEdit(camera)}
                        aria-label="Edit camera"
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        type="button"
                        className="icon-action danger"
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
                    <EmptyState
                      icon={<CameraIcon size={25} />}
                      title="No video sources found"
                      text="Try another search or add a camera."
                      action={
                        <button
                          type="button"
                          className="button secondary"
                          onClick={openAdd}
                        >
                          <Plus size={16} />
                          Add camera
                        </button>
                      }
                    />
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {showForm && (
        <Modal
          eyebrow={editing ? 'UPDATE SOURCE' : 'NEW SOURCE'}
          title={editing ? 'Edit camera' : 'Add a camera'}
          subtitle="Configure the video source details."
          onClose={() => setShowForm(false)}
          footer={
            <>
              <button
                type="button"
                className="button secondary"
                onClick={() => setShowForm(false)}
              >
                Cancel
              </button>
              <button
                type="submit"
                form="camera-form"
                className="button primary"
                disabled={isSaving}
              >
                {isSaving
                  ? 'Saving...'
                  : editing
                    ? 'Save changes'
                    : 'Add camera'}
              </button>
            </>
          }
        >
          <form
            id="camera-form"
            onSubmit={submit}
            style={{ display: 'grid', gap: 14 }}
          >
            <Field label="Camera name *" htmlFor="camera-name">
              <input
                id="camera-name"
                className="input"
                value={form.name}
                onChange={(event) =>
                  setForm({ ...form, name: event.target.value })
                }
                placeholder="e.g. North Entrance"
                required
              />
            </Field>

            <Field label="Video source URL *" htmlFor="camera-stream">
              <input
                id="camera-stream"
                className="input"
                value={form.stream_url}
                onChange={(event) =>
                  setForm({ ...form, stream_url: event.target.value })
                }
                placeholder="rtsp://192.168.1.10:554/stream"
                required
              />
            </Field>

            <Field label="Location" htmlFor="camera-location">
              <input
                id="camera-location"
                className="input"
                value={form.location}
                onChange={(event) =>
                  setForm({
                    ...form,
                    location: event.target.value,
                  })
                }
                placeholder="e.g. Building A - Floor 1"
              />
            </Field>

            <Field label="Status" htmlFor="camera-status">
              <select
                id="camera-status"
                className="select"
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
            </Field>

            <Field
              label="Camera credentials"
              htmlFor="camera-credentials"
              hint={
                editing
                  ? 'Leave blank to keep the stored credentials'
                  : 'username:password (optional)'
              }
            >
              <input
                id="camera-credentials"
                className="input"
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
            </Field>

            <Field
              label="Reference image"
              htmlFor="camera-reference"
              hint="PNG, JPEG, WEBP, or BMP"
            >
              <input
                id="camera-reference"
                className="input"
                ref={imageInput}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/bmp"
                onChange={(event) =>
                  setImageFile(event.target.files?.[0] ?? null)
                }
              />
            </Field>

            {formError && <ErrorBanner message={formError} />}
          </form>
        </Modal>
      )}
    </div>
  );
}
