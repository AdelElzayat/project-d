import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { Edit2, Plus, ShieldCheck, Trash2, Users as UsersIcon } from 'lucide-react';

import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
} from '../components/ui';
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

  const adminCount = users.filter((user) => user.role === 'admin').length;

  return (
    <div>
      <PageHeader
        eyebrow="ADMINISTRATION"
        title="User management"
        subtitle="Create users and control admin or viewer access."
        actions={
          <button type="button" className="button primary" onClick={openAdd}>
            <Plus size={17} />
            Add user
          </button>
        }
      />

      <div className="stats-grid">
        <StatCard
          label="Total users"
          value={users.length}
          hint="Accounts in this workspace"
          icon={<UsersIcon size={19} />}
        />
        <StatCard
          label="Administrators"
          value={adminCount}
          hint="Full access"
          icon={<ShieldCheck size={19} />}
          tone="green"
        />
        <StatCard
          label="Viewers"
          value={users.length - adminCount}
          hint="Read-only access"
          icon={<UsersIcon size={19} />}
          tone="violet"
        />
      </div>

      <div className="section-heading">
        <div>
          <h2 className="section-title">Accounts</h2>
          <p className="section-subtitle">
            Manage who can access the monitoring workspace
          </p>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      <Card
        title="Users"
        subtitle="Workspace members and their roles"
        meta={`${users.length} total`}
        flush
      >
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>User</th>
                <th>Email</th>
                <th>Role</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>
              {loading && (
                <tr>
                  <td colSpan={5}>
                    <LoadingState label="Loading users..." />
                  </td>
                </tr>
              )}

              {users.map((user) => (
                <tr key={user.user_id}>
                  <td>
                    <div className="cell-primary">
                      <div className="cell-avatar">
                        <UsersIcon size={16} />
                      </div>
                      <div>
                        <strong>{user.username}</strong>
                        <small className="mono">{user.user_id}</small>
                      </div>
                    </div>
                  </td>

                  <td>{user.email}</td>

                  <td>
                    <Badge tone={user.role === 'admin' ? 'success' : 'neutral'}>
                      {user.role}
                    </Badge>
                  </td>

                  <td>{formatDate(user.created_at)}</td>

                  <td>
                    <div className="table-actions">
                      <button
                        type="button"
                        className="icon-action"
                        onClick={() => openEdit(user)}
                        aria-label={`Edit ${user.username}`}
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        type="button"
                        className="icon-action danger"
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
                    <EmptyState
                      icon={<ShieldCheck size={25} />}
                      title="No users found"
                      text="Add a user to give them workspace access."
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
          eyebrow={editing ? 'UPDATE USER' : 'NEW USER'}
          title={editing ? 'Edit user' : 'Add a user'}
          subtitle="Choose the role this user should have."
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
                form="user-form"
                className="button primary"
                disabled={saving}
              >
                {saving ? 'Saving...' : 'Save user'}
              </button>
            </>
          }
        >
          <form
            id="user-form"
            onSubmit={submit}
            style={{ display: 'grid', gap: 14 }}
          >
            <Field label="Username *" htmlFor="user-username">
              <input
                id="user-username"
                className="input"
                value={form.username}
                onChange={(event) =>
                  setForm({ ...form, username: event.target.value })
                }
                placeholder="e.g. operator1"
                required
              />
            </Field>

            <Field label="Email *" htmlFor="user-email">
              <input
                id="user-email"
                className="input"
                type="email"
                value={form.email}
                onChange={(event) =>
                  setForm({ ...form, email: event.target.value })
                }
                placeholder="user@example.com"
                required
              />
            </Field>

            <Field
              label={editing ? 'New password' : 'Password *'}
              htmlFor="user-password"
              hint={
                editing
                  ? 'Leave blank to keep the current password'
                  : 'At least 8 characters'
              }
            >
              <input
                id="user-password"
                className="input"
                type="password"
                value={form.password}
                onChange={(event) =>
                  setForm({ ...form, password: event.target.value })
                }
                placeholder={
                  editing ? 'Leave blank to keep current' : 'At least 8 characters'
                }
                required={!editing}
                minLength={8}
              />
            </Field>

            <Field label="Role" htmlFor="user-role">
              <select
                id="user-role"
                className="select"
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
            </Field>

            {formError && <ErrorBanner message={formError} />}
          </form>
        </Modal>
      )}
    </div>
  );
}
