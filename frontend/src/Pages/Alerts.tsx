import { useCallback, useEffect, useState } from 'react';

import { Check, CircleAlert } from 'lucide-react';

import {
  acknowledgeAlert,
  fetchAlerts,
  type AlertRecord,
} from '../Services/api';
import { useAlertNotifications } from '../state/AlertContext';
import { useCameras } from '../state/CameraContext';

type Tab = 'active' | 'history';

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

export default function Alerts() {
  const { cameras } = useCameras();
  const { alerts: liveAlerts, dismissAlert } = useAlertNotifications();
  const [tab, setTab] = useState<Tab>('active');
  const [records, setRecords] = useState<Record<Tab, AlertRecord[]>>({
    active: [],
    history: [],
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [acknowledging, setAcknowledging] = useState<string | null>(null);

  const load = useCallback(async (kind: Tab) => {
    setLoading(true);
    setError(null);

    try {
      const data = await fetchAlerts(kind);
      setRecords((previous) => ({ ...previous, [kind]: data }));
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
    void load(tab);
  }, [tab, load]);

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
          alert.status === 'active' && !known.has(alert.alert_id),
      );

      if (additions.length === 0) {
        return previous;
      }

      return {
        ...previous,
        active: [...additions, ...previous.active],
      };
    });
  }, [liveAlerts]);

  function cameraLabel(cameraId: string): string {
    return (
      cameras.find((camera) => camera.camera_id === cameraId)?.name ??
      cameraId
    );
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
