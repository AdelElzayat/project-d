import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { Edit2, Plus, Settings as SettingsIcon, Trash2, X } from 'lucide-react';

import { useAuth } from '../auth/AuthContext';
import {
  deleteSetting,
  fetchSettings,
  upsertSetting,
  type SettingRecord,
} from '../Services/api';

type SettingForm = {
  key: string;
  value: string;
  description: string;
};

const emptyForm: SettingForm = {
  key: '',
  value: '',
  description: '',
};

function parseValue(raw: string): unknown {
  try {
    return JSON.parse(raw);
  } catch {
    return raw;
  }
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) {
    return '—';
  }

  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function formatDate(value: string | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function Settings() {
  const { role } = useAuth();
  const isAdmin = role === 'admin';
  const [settings, setSettings] = useState<SettingRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<SettingForm>(emptyForm);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      setSettings(await fetchSettings());
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Could not load settings.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function openAdd() {
    setEditingKey(null);
    setForm(emptyForm);
    setFormError(null);
    setShowForm(true);
  }

  function openEdit(setting: SettingRecord) {
    setEditingKey(setting.key);
    setForm({
      key: setting.key,
      value: formatValue(setting.value),
      description: setting.description ?? '',
    });
    setFormError(null);
    setShowForm(true);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const key = form.key.trim();

    if (!key) {
      setFormError('A setting key is required.');
      return;
    }

    setSaving(true);
    setFormError(null);

    try {
      const saved = await upsertSetting(
        key,
        parseValue(form.value),
        form.description.trim() || null,
      );

      setSettings((previous) => {
        const exists = previous.some((item) => item.key === saved.key);
        return exists
          ? previous.map((item) => (item.key === saved.key ? saved : item))
          : [...previous, saved].sort((left, right) =>
              left.key.localeCompare(right.key),
            );
      });
      setShowForm(false);
    } catch (saveError) {
      setFormError(
        saveError instanceof Error
          ? saveError.message
          : 'Could not save the setting.',
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(setting: SettingRecord) {
    if (!window.confirm(`Delete setting ${setting.key}?`)) {
      return;
    }

    setError(null);

    try {
      await deleteSetting(setting.key);
      setSettings((previous) =>
        previous.filter((item) => item.key !== setting.key),
      );
    } catch (deleteError) {
      setError(
        deleteError instanceof Error
          ? deleteError.message
          : 'Could not delete the setting.',
      );
    }
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">CONFIGURATION</div>
          <h1>Settings</h1>
          <p>Application key/value configuration stored by the API.</p>
        </div>

        {isAdmin && (
          <button type="button" className="primary-button" onClick={openAdd}>
            <Plus size={17} />
            Add setting
          </button>
        )}
      </div>

      {!isAdmin && (
        <p className="readonly-note">
          Viewer access is read-only. Ask an administrator to change settings.
        </p>
      )}

      {error && <p className="form-error">{error}</p>}

      <div className="camera-table-wrap">
        <table className="camera-table">
          <thead>
            <tr>
              <th>KEY</th>
              <th>VALUE</th>
              <th>DESCRIPTION</th>
              <th>UPDATED</th>
              {isAdmin && <th>ACTIONS</th>}
            </tr>
          </thead>

          <tbody>
            {loading && (
              <tr>
                <td colSpan={isAdmin ? 5 : 4}>
                  <div className="table-empty">Loading settings...</div>
                </td>
              </tr>
            )}

            {settings.map((setting) => (
              <tr key={setting.key}>
                <td className="setting-key">{setting.key}</td>
                <td>
                  <span className="setting-value">
                    {formatValue(setting.value)}
                  </span>
                </td>
                <td>{setting.description || '—'}</td>
                <td>{formatDate(setting.updated_at)}</td>
                {isAdmin && (
                  <td>
                    <div className="table-actions">
                      <button
                        onClick={() => openEdit(setting)}
                        aria-label={`Edit ${setting.key}`}
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        className="danger-action"
                        onClick={() => void handleDelete(setting)}
                        aria-label={`Delete ${setting.key}`}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </td>
                )}
              </tr>
            ))}

            {!loading && settings.length === 0 && (
              <tr>
                <td colSpan={isAdmin ? 5 : 4}>
                  <div className="table-empty">
                    <SettingsIcon size={25} />
                    <b>No settings configured</b>
                    <span>
                      {isAdmin
                        ? 'Add a key to store application configuration.'
                        : 'Settings will appear here once configured.'}
                    </span>
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {showForm && isAdmin && (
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
                  {editingKey ? 'UPDATE SETTING' : 'NEW SETTING'}
                </div>
                <h2>{editingKey ? 'Edit setting' : 'Add a setting'}</h2>
                <p>Values are stored as JSON when possible.</p>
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
                Key *
                <input
                  value={form.key}
                  onChange={(event) =>
                    setForm({ ...form, key: event.target.value })
                  }
                  disabled={Boolean(editingKey)}
                  placeholder="e.g. zone_entry_cooldown_ms"
                  required
                />
              </label>

              <label>
                Value *
                <input
                  value={form.value}
                  onChange={(event) =>
                    setForm({ ...form, value: event.target.value })
                  }
                  placeholder='e.g. 5000 or "enabled"'
                  required
                />
              </label>

              <label>
                Description
                <input
                  value={form.description}
                  onChange={(event) =>
                    setForm({ ...form, description: event.target.value })
                  }
                  placeholder="What this setting controls"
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
                  disabled={saving}
                >
                  {saving ? 'Saving...' : 'Save setting'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
