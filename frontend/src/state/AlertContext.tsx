import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { ArrowUpRight, BellRing, X } from 'lucide-react';
import { Link, Outlet } from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import { getApiBaseUrl, type AlertRecord } from '../Services/api';
import { connectWebSocket, type ServerMessage } from '../Services/websocket';

type AlertNotificationsContextType = {
  alerts: AlertRecord[];
  dismissAlert: (alertId: string) => void;
};

const AlertNotificationsContext =
  createContext<AlertNotificationsContextType | null>(null);

function alertFromMessage(message: ServerMessage): AlertRecord | null {
  const payload = message.payload;
  const alertId = String(payload.alert_id ?? '');

  if (!alertId) {
    return null;
  }

  return {
    alert_id: alertId,
    camera_id: message.camera_id,
    event_id: (payload.event_id as string | null) ?? null,
    zone_id: (payload.zone_id as string | null) ?? null,
    rule_type: (payload.rule_type as string | null) ?? null,
    event_type: (payload.event_type as string | null) ?? null,
    severity: (payload.severity as AlertRecord['severity']) ?? 'warning',
    title: String(payload.title ?? 'New alert'),
    description: String(payload.description ?? ''),
    status: (payload.status as AlertRecord['status']) ?? 'active',
    triggered_at: String(payload.triggered_at ?? message.timestamp),
    resolved_at: (payload.resolved_at as string | null) ?? null,
    track_id: (payload.track_id as number | null) ?? null,
    class_id: (payload.class_id as number | null) ?? null,
    value: (payload.value as number | null) ?? null,
    threshold: (payload.threshold as number | null) ?? null,
    source: (payload.source as string | null) ?? null,
    alert_metadata: (payload.metadata as Record<string, unknown>) ?? {},
    created_at: message.timestamp,
  };
}

function AlertToasts({
  alerts,
  onDismiss,
}: {
  alerts: AlertRecord[];
  onDismiss: (alertId: string) => void;
}) {
  return (
    <div className="alert-toast-stack" aria-live="polite">
      {alerts.map((alert) => (
        <div
          key={alert.alert_id}
          className={`alert-toast ${alert.severity}`}
        >
          <div className="alert-toast-icon">
            <BellRing size={17} />
          </div>

          <div className="alert-toast-body">
            <strong>{alert.title}</strong>
            <span>{alert.description}</span>
            <small>{alert.camera_id}</small>
          </div>

          <div className="alert-toast-actions">
            <Link
              to="/alerts"
              aria-label="View alerts"
              onClick={() => onDismiss(alert.alert_id)}
            >
              <ArrowUpRight size={15} />
            </Link>

            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => onDismiss(alert.alert_id)}
            >
              <X size={15} />
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

export function AlertNotificationsProvider({
  children,
}: {
  children?: ReactNode;
}) {
  const { isAuthenticated } = useAuth();
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);

  useEffect(() => {
    if (!isAuthenticated) {
      setAlerts([]);
      return;
    }

    const apiBase = getApiBaseUrl();
    const wsBase = apiBase.startsWith('https')
      ? apiBase.replace(/^https/, 'wss')
      : apiBase.replace(/^http/, 'ws');
    const socket = connectWebSocket(`${wsBase}/ws`, (message) => {
      if (message.type !== 'alert') {
        return;
      }

      const alert = alertFromMessage(message);

      if (!alert || alert.status !== 'active') {
        return;
      }

      setAlerts((previous) =>
        [
          alert,
          ...previous.filter((item) => item.alert_id !== alert.alert_id),
        ].slice(0, 4),
      );
    });

    return () => socket.close();
  }, [isAuthenticated]);

  const dismissAlert = useCallback((alertId: string) => {
    setAlerts((previous) =>
      previous.filter((item) => item.alert_id !== alertId),
    );
  }, []);

  const value = useMemo(
    () => ({ alerts, dismissAlert }),
    [alerts, dismissAlert],
  );

  return (
    <AlertNotificationsContext.Provider value={value}>
      {children ?? <Outlet />}
      <AlertToasts alerts={alerts} onDismiss={dismissAlert} />
    </AlertNotificationsContext.Provider>
  );
}

export function useAlertNotifications() {
  const context = useContext(AlertNotificationsContext);

  if (!context) {
    throw new Error(
      'useAlertNotifications must be used inside AlertNotificationsProvider',
    );
  }

  return context;
}
