import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { Edit2, Plus, Settings as SettingsIcon, Trash2 } from 'lucide-react';

import {
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
} from '../components/ui';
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

function formatShortDate(value: string | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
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

  const updatedValues = settings
    .map((setting) => setting.updated_at)
    .filter((value): value is string => Boolean(value))
    .sort();
  const lastUpdated = updatedValues[updatedValues.length - 1];

  return (
    <div>
      <PageHeader
        eyebrow="CONFIGURATION"
        title="Settings"
        subtitle="Application key/value configuration stored by the API."
        actions={
          isAdmin ? (
            <button type="button" className="button primary" onClick={openAdd}>
              <Plus size={17} />
              Add setting
            </button>
          ) : undefined
        }
      />

      <div className="stats-grid">
        <StatCard
          label="Configured keys"
          value={settings.length}
          hint="Stored application settings"
          icon={<SettingsIcon size={19} />}
        />
        <StatCard
          label="Last updated"
          value={formatShortDate(lastUpdated)}
          hint="Most recent change"
          icon={<Edit2 size={19} />}
          tone="cyan"
        />
        <StatCard
          label="Access level"
          value={isAdmin ? 'Admin' : 'Read-only'}
          hint={isAdmin ? 'Full configuration access' : 'Viewers cannot edit'}
          icon={<SettingsIcon size={19} />}
          tone={isAdmin ? 'green' : 'orange'}
        />
      </div>

      {!isAdmin && (
        <p className="readonly-note">
          Viewer access is read-only. Ask an administrator to change settings.
        </p>
      )}

      {error && <ErrorBanner message={error} />}

      <div className="section-heading">
        <div>
          <h2 className="section-title">Configuration keys</h2>
          <p className="section-subtitle">
            Values are parsed as JSON when possible
          </p>
        </div>
      </div>

      <Card
        title="Settings"
        subtitle="All stored configuration entries"
        meta={`${settings.length} keys`}
        flush
      >
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Key</th>
                <th>Value</th>
                <th>Description</th>
                <th>Updated</th>
                {isAdmin && <th>Actions</th>}
              </tr>
            </thead>

            <tbody>
              {loading && (
                <tr>
                  <td colSpan={isAdmin ? 5 : 4}>
                    <LoadingState label="Loading settings..." />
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
                          type="button"
                          className="icon-action"
                          onClick={() => openEdit(setting)}
                          aria-label={`Edit ${setting.key}`}
                        >
                          <Edit2 size={16} />
                        </button>
                        <button
                          type="button"
                          className="icon-action danger"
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
                    <EmptyState
                      icon={<SettingsIcon size={25} />}
                      title="No settings configured"
                      text={
                        isAdmin
                          ? 'Add a key to store application configuration.'
                          : 'Settings will appear here once configured.'
                      }
                    />
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {showForm && isAdmin && (
        <Modal
          eyebrow={editingKey ? 'UPDATE SETTING' : 'NEW SETTING'}
          title={editingKey ? 'Edit setting' : 'Add a setting'}
          subtitle="Values are stored as JSON when possible."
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
                form="setting-form"
                className="button primary"
                disabled={saving}
              >
                {saving ? 'Saving...' : 'Save setting'}
              </button>
            </>
          }
        >
          <form
            id="setting-form"
            onSubmit={submit}
            style={{ display: 'grid', gap: 14 }}
          >
            <Field label="Key *" htmlFor="setting-key">
              <input
                id="setting-key"
                className="input"
                value={form.key}
                onChange={(event) =>
                  setForm({ ...form, key: event.target.value })
                }
                disabled={Boolean(editingKey)}
                placeholder="e.g. zone_entry_cooldown_ms"
                required
              />
            </Field>

            <Field label="Value *" htmlFor="setting-value">
              <input
                id="setting-value"
                className="input"
                value={form.value}
                onChange={(event) =>
                  setForm({ ...form, value: event.target.value })
                }
                placeholder='e.g. 5000 or "enabled"'
                required
              />
            </Field>

            <Field label="Description" htmlFor="setting-description">
              <input
                id="setting-description"
                className="input"
                value={form.description}
                onChange={(event) =>
                  setForm({ ...form, description: event.target.value })
                }
                placeholder="What this setting controls"
              />
            </Field>

            {formError && <ErrorBanner message={formError} />}
          </form>
        </Modal>
      )}
    </div>
  );
}
