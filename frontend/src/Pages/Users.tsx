import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { Edit2, Plus, ShieldCheck, Trash2, Users as UsersIcon, X } from 'lucide-react';

import {
  createUser,
  deleteUser,
  fetchUsers,
  updateUser,
  type UserInput,
  type UserRecord,
} from '../Services/api';

type UserForm = {
  username: string;
  email: string;
  password: string;
  role: string;
};

const emptyForm: UserForm = {
  username: '',
  email: '',
  password: '',
  role: 'viewer',
};

function formatDate(value: string | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
}

export default function Users() {
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<UserRecord | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<UserForm>(emptyForm);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      setUsers(await fetchUsers());
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Could not load users.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function openAdd() {
    setEditing(null);
    setForm(emptyForm);
    setFormError(null);
    setShowForm(true);
  }

  function openEdit(user: UserRecord) {
    setEditing(user);
    setForm({
      username: user.username,
      email: user.email,
      password: '',
      role: user.role,
    });
    setFormError(null);
    setShowForm(true);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const username = form.username.trim();
    const email = form.email.trim();
    const password = form.password.trim();

    if (!username || !email || (!editing && !password)) {
      setFormError('Username, email, and password are required.');
      return;
    }

    const input: UserInput = {
      username,
      email,
      role: form.role,
      ...(password ? { password } : {}),
    };

    setSaving(true);
    setFormError(null);

    try {
      const saved = editing
        ? await updateUser(editing.user_id, input)
        : await createUser({ ...input, password });

      setUsers((previous) => {
        const exists = previous.some((user) => user.user_id === saved.user_id);
        return exists
          ? previous.map((user) => (user.user_id === saved.user_id ? saved : user))
          : [...previous, saved].sort((left, right) =>
              left.username.localeCompare(right.username),
            );
      });
      setShowForm(false);
    } catch (saveError) {
      setFormError(
        saveError instanceof Error
          ? saveError.message
          : 'Could not save the user.',
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(user: UserRecord) {
    if (!window.confirm(`Delete user ${user.username}?`)) {
      return;
    }

    setError(null);

    try {
      await deleteUser(user.user_id);
      setUsers((previous) =>
        previous.filter((item) => item.user_id !== user.user_id),
      );
    } catch (deleteError) {
      setError(
        deleteError instanceof Error
          ? deleteError.message
          : 'Could not delete the user.',
      );
    }
  }

  const roleOptions = Array.from(
    new Set(['admin', 'viewer', editing?.role ?? '']),
  ).filter(Boolean);

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ADMINISTRATION</div>
          <h1>User management</h1>
          <p>Create users and control admin or viewer access.</p>
        </div>

        <button type="button" className="primary-button" onClick={openAdd}>
          <Plus size={17} />
          Add user
        </button>
      </div>

      {error && <p className="form-error">{error}</p>}

      <div className="camera-table-wrap">
        <table className="camera-table">
          <thead>
            <tr>
              <th>USER</th>
              <th>EMAIL</th>
              <th>ROLE</th>
              <th>CREATED</th>
              <th>ACTIONS</th>
            </tr>
          </thead>

          <tbody>
            {loading && (
              <tr>
                <td colSpan={5}>
                  <div className="table-empty">Loading users...</div>
                </td>
              </tr>
            )}

            {users.map((user) => (
              <tr key={user.user_id}>
                <td>
                  <div className="table-camera">
                    <div className="table-camera-icon">
                      <UsersIcon size={17} />
                    </div>
                    <div>
                      <b>{user.username}</b>
                      <small>{user.user_id}</small>
                    </div>
                  </div>
                </td>

                <td>{user.email}</td>

                <td>
                  <span
                    className={`badge ${user.role === 'admin' ? 'success' : ''}`}
                  >
                    {user.role}
                  </span>
                </td>

                <td>{formatDate(user.created_at)}</td>

                <td>
                  <div className="table-actions">
                    <button
                      onClick={() => openEdit(user)}
                      aria-label={`Edit ${user.username}`}
                    >
                      <Edit2 size={16} />
                    </button>
                    <button
                      className="danger-action"
                      onClick={() => void handleDelete(user)}
                      aria-label={`Delete ${user.username}`}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}

            {!loading && users.length === 0 && (
              <tr>
                <td colSpan={5}>
                  <div className="table-empty">
                    <ShieldCheck size={25} />
                    <b>No users found</b>
                    <span>Add a user to give them workspace access.</span>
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
                  {editing ? 'UPDATE USER' : 'NEW USER'}
                </div>
                <h2>{editing ? 'Edit user' : 'Add a user'}</h2>
                <p>Choose the role this user should have.</p>
              </div>

              <button
                type="button"
                className="modal-close"
                onClick={() => setShowForm(false)}
                aria-label="Close form"
              >
                <X size={19} />
              </button>
            </div>

            <form onSubmit={submit} className="camera-form">
              <label>
                Username *
                <input
                  value={form.username}
                  onChange={(event) =>
                    setForm({ ...form, username: event.target.value })
                  }
                  placeholder="e.g. operator1"
                  required
                />
              </label>

              <label>
                Email *
                <input
                  type="email"
                  value={form.email}
                  onChange={(event) =>
                    setForm({ ...form, email: event.target.value })
                  }
                  placeholder="user@example.com"
                  required
                />
              </label>

              <label>
                {editing ? 'New password' : 'Password *'}
                <input
                  type="password"
                  value={form.password}
                  onChange={(event) =>
                    setForm({ ...form, password: event.target.value })
                  }
                  placeholder={editing ? 'Leave blank to keep current' : 'At least 8 characters'}
                  required={!editing}
                  minLength={8}
                />
              </label>

              <label>
                Role
                <select
                  value={form.role}
                  onChange={(event) =>
                    setForm({ ...form, role: event.target.value })
                  }
                >
                  {roleOptions.map((role) => (
                    <option key={role} value={role}>
                      {role}
                    </option>
                  ))}
                </select>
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
                  disabled={saving}
                >
                  {saving ? 'Saving...' : 'Save user'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
