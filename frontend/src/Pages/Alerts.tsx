import { useCallback, useEffect, useState } from 'react';

import { Check, CircleAlert } from 'lucide-react';

import {
  acknowledgeAlert,
  fetchAlerts,
  fetchZones,
  type AlertFilters,
  type AlertRecord,
  type ZoneRecord,
} from '../Services/api';
import { useAlertNotifications } from '../state/AlertContext';
import { useCameras } from '../state/CameraContext';

type Tab = 'active' | 'history';

type FilterState = {
  camera_id: string;
  zone_id: string;
  rule_type: string;
  severity: string;
  since: string;
  until: string;
};

const emptyFilters: FilterState = {
  camera_id: '',
  zone_id: '',
  rule_type: '',
  severity: '',
  since: '',
  until: '',
};

function severityClass(severity: string): string {
  return severity === 'critical' || severity === 'warning' ||
    severity === 'info'
    ? severity
    : 'info';
}

function formatTime(value: string | null): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function toIso(value: string): string | undefined {
  if (!value) {
    return undefined;
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

function matchesFilters(alert: AlertRecord, filters: FilterState): boolean {
  if (filters.camera_id && alert.camera_id !== filters.camera_id) {
    return false;
  }
  if (filters.zone_id && alert.zone_id !== filters.zone_id) {
    return false;
  }
  if (filters.rule_type && alert.rule_type !== filters.rule_type) {
    return false;
  }
  if (filters.severity && alert.severity !== filters.severity) {
    return false;
  }

  const triggeredAt = Date.parse(alert.triggered_at);
  const since = toIso(filters.since);
  const until = toIso(filters.until);

  if (since && (!Number.isFinite(triggeredAt) || triggeredAt < Date.parse(since))) {
    return false;
  }
  if (until && (!Number.isFinite(triggeredAt) || triggeredAt >= Date.parse(until))) {
    return false;
  }

  return true;
}

export default function Alerts() {
  const { cameras } = useCameras();
  const { alerts: liveAlerts, dismissAlert } = useAlertNotifications();
  const [tab, setTab] = useState<Tab>('active');
  const [records, setRecords] = useState<Record<Tab, AlertRecord[]>>({
    active: [],
    history: [],
  });
  const [zones, setZones] = useState<ZoneRecord[]>([]);
  const [ruleTypes, setRuleTypes] = useState<string[]>([]);
  const [filters, setFilters] = useState<FilterState>(emptyFilters);
  const [applied, setApplied] = useState<FilterState>(emptyFilters);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [acknowledging, setAcknowledging] = useState<string | null>(null);

  const load = useCallback(async (kind: Tab, active: FilterState) => {
    setLoading(true);
    setError(null);

    const apiFilters: AlertFilters = {
      camera_id: active.camera_id || undefined,
      zone_id: active.zone_id || undefined,
      rule_type: active.rule_type || undefined,
      severity: active.severity || undefined,
      since: toIso(active.since),
      until: toIso(active.until),
      limit: 100,
    };

    try {
      const data = await fetchAlerts(kind, apiFilters);
      setRecords((previous) => ({ ...previous, [kind]: data }));
      setRuleTypes((previous) =>
        Array.from(
          new Set([
            ...previous,
            ...data
              .map((alert) => alert.rule_type)
              .filter((rule): rule is string => Boolean(rule)),
          ]),
        ).sort(),
      );
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Failed to load alerts',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(tab, applied);
  }, [tab, applied, load]);

  useEffect(() => {
    let cancelled = false;

    void fetchZones()
      .then((data) => {
        if (!cancelled) {
          setZones(data);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setZones([]);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (liveAlerts.length === 0) {
      return;
    }

    setRecords((previous) => {
      const known = new Set(
        previous.active.map((alert) => alert.alert_id),
      );
      const additions = liveAlerts.filter(
        (alert) =>
          alert.status === 'active' &&
          !known.has(alert.alert_id) &&
          matchesFilters(alert, applied),
      );

      if (additions.length === 0) {
        return previous;
      }

      return {
        ...previous,
        active: [...additions, ...previous.active],
      };
    });
  }, [liveAlerts, applied]);

  function cameraLabel(cameraId: string): string {
    return (
      cameras.find((camera) => camera.camera_id === cameraId)?.name ??
      cameraId
    );
  }

  function handleFilterChange(key: keyof FilterState, value: string) {
    setFilters((previous) => ({ ...previous, [key]: value }));
  }

  async function handleAcknowledge(alert: AlertRecord) {
    setAcknowledging(alert.alert_id);
    setError(null);

    try {
      const updated = await acknowledgeAlert(alert.alert_id);
      dismissAlert(alert.alert_id);
      setRecords((previous) => ({
        active: previous.active.filter(
          (item) => item.alert_id !== updated.alert_id,
        ),
        history: [
          updated,
          ...previous.history.filter(
            (item) => item.alert_id !== updated.alert_id,
          ),
        ],
      }));
    } catch (acknowledgeError) {
      setError(
        acknowledgeError instanceof Error
          ? acknowledgeError.message
          : 'Could not acknowledge the alert.',
      );
    } finally {
      setAcknowledging(null);
    }
  }

  const visible = records[tab];

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">MONITORING</div>
          <h1>Alerts</h1>
          <p>Review active alerts and acknowledged history.</p>
        </div>
      </div>

      <div className="alert-tabs" role="tablist" aria-label="Alert views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'active'}
          className={tab === 'active' ? 'alert-tab active' : 'alert-tab'}
          onClick={() => setTab('active')}
        >
          Active <span>{records.active.length}</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={tab === 'history'}
          className={tab === 'history' ? 'alert-tab active' : 'alert-tab'}
          onClick={() => setTab('history')}
        >
          History <span>{records.history.length}</span>
        </button>
      </div>

      <section className="detail-panel filter-panel">
        <div className="filter-grid">
          <div className="filter-field">
            <label htmlFor="alerts-camera">Camera</label>
            <select
              id="alerts-camera"
              value={filters.camera_id}
              onChange={(event) =>
                handleFilterChange('camera_id', event.target.value)
              }
            >
              <option value="">All cameras</option>
              {cameras.map((camera) => (
                <option key={camera.camera_id} value={camera.camera_id}>
                  {camera.name}
                </option>
              ))}
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="alerts-zone">Zone</label>
            <select
              id="alerts-zone"
              value={filters.zone_id}
              onChange={(event) =>
                handleFilterChange('zone_id', event.target.value)
              }
            >
              <option value="">All zones</option>
              {zones.map((zone) => (
                <option key={zone.zone_id} value={zone.zone_id}>
                  {zone.name}
                </option>
              ))}
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="alerts-rule">Rule</label>
            <select
              id="alerts-rule"
              value={filters.rule_type}
              onChange={(event) =>
                handleFilterChange('rule_type', event.target.value)
              }
            >
              <option value="">All rules</option>
              {ruleTypes.map((rule) => (
                <option key={rule} value={rule}>
                  {rule}
                </option>
              ))}
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="alerts-severity">Severity</label>
            <select
              id="alerts-severity"
              value={filters.severity}
              onChange={(event) =>
                handleFilterChange('severity', event.target.value)
              }
            >
              <option value="">All severities</option>
              <option value="info">Info</option>
              <option value="warning">Warning</option>
              <option value="critical">Critical</option>
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="alerts-since">From</label>
            <input
              id="alerts-since"
              type="datetime-local"
              value={filters.since}
              onChange={(event) =>
                handleFilterChange('since', event.target.value)
              }
            />
          </div>

          <div className="filter-field">
            <label htmlFor="alerts-until">To</label>
            <input
              id="alerts-until"
              type="datetime-local"
              value={filters.until}
              onChange={(event) =>
                handleFilterChange('until', event.target.value)
              }
            />
          </div>

          <div className="filter-actions">
            <button
              type="button"
              className="primary-button"
              onClick={() => setApplied(filters)}
            >
              Apply
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => {
                setFilters(emptyFilters);
                setApplied(emptyFilters);
              }}
            >
              Reset
            </button>
          </div>
        </div>
      </section>

      {error && <p className="form-error">{error}</p>}

      <div className="alert-list">
        {loading && visible.length === 0 && (
          <div className="table-empty">Loading alerts...</div>
        )}

        {!loading && visible.length === 0 && (
          <div className="table-empty">
            No {tab === 'active' ? 'active alerts' : 'alert history'} found.
          </div>
        )}

        {visible.map((alert) => (
          <div
            key={alert.alert_id}
            className={`alert-card ${severityClass(alert.severity)}`}
          >
            <div className="alert-icon">
              <CircleAlert size={18} />
            </div>

            <div className="alert-card-content">
              <h3>{alert.title}</h3>
              <p>{alert.description}</p>

              <small>
                {cameraLabel(alert.camera_id)} · {alert.zone_id ?? 'No zone'}{' '}
                · {formatTime(alert.triggered_at)}
              </small>

              {tab === 'history' && (
                <span className="badge success">{alert.status}</span>
              )}
            </div>

            {tab === 'active' && (
              <button
                type="button"
                className="secondary-button alert-ack-button"
                disabled={acknowledging === alert.alert_id}
                onClick={() => void handleAcknowledge(alert)}
              >
                <Check size={15} />
                {acknowledging === alert.alert_id
                  ? 'Acknowledging...'
                  : 'Acknowledge'}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
