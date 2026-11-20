import type { Camera } from "../types";

const TOKEN_KEY = "visionops-auth-token";
const REFRESH_TOKEN_KEY = "visionops-auth-refresh-token";
const UNAUTHORIZED_EVENT = "visionops:unauthorized";

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
};

export type Geometry = {
  type?: 'polygon' | 'line';
  points: [number, number][];
  direction?: 'in' | 'out' | 'both';
  thickness_px?: number;
};

export type ZoneRecord = {
  zone_id: string;
  camera_id: string;
  name: string;
  geometry: Geometry | null;
  rule_type: string | null;
  enabled: boolean;
};

export type LineRecord = {
  line_id: string;
  camera_id: string;
  name: string;
  geometry: Geometry | null;
  rule_type: string | null;
  enabled: boolean;
};

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function authHeaders(
  extra: Record<string, string> = {},
): Record<string, string> {
  const token = getToken();

  return token
    ? { Authorization: `Bearer ${token}`, ...extra }
    : { ...extra };
}

export function storeTokens(tokens: TokenResponse): void {
  localStorage.setItem(TOKEN_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

export function clearTokens(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function hasSession(): boolean {
  return Boolean(getToken());
}

export type CurrentUser = {
  user_id: string;
  username: string;
  email: string;
  role: string;
};

export async function fetchCurrentUser(): Promise<CurrentUser> {
  const response = await authorizedFetch('/auth/me');

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as CurrentUser;
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };

    if (typeof body.detail === "string") {
      return body.detail;
    }

    if (Array.isArray(body.detail)) {
      const messages = body.detail
        .map((item) =>
          item &&
          typeof item === "object" &&
          "msg" in item
            ? String((item as { msg: unknown }).msg)
            : null,
        )
        .filter((message): message is string => Boolean(message));

      if (messages.length > 0) {
        return messages.join("; ");
      }
    }
  } catch {
    // Fall through to the generic message.
  }

  return `Request failed (${response.status})`;
}

export class NetworkError extends Error {}

let refreshInFlight: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  const refreshToken = getRefreshToken();

  if (!refreshToken) {
    return false;
  }

  refreshInFlight = (async () => {
    try {
      const response = await fetch(
        `${getApiBaseUrl()}/auth/refresh`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        },
      );

      if (!response.ok) {
        return false;
      }

      const tokens = (await response.json()) as TokenResponse;
      storeTokens(tokens);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

function notifyUnauthorized(): void {
  clearTokens();
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
}

export function onUnauthorized(listener: () => void): () => void {
  window.addEventListener(UNAUTHORIZED_EVENT, listener);
  return () => window.removeEventListener(UNAUTHORIZED_EVENT, listener);
}

export async function authorizedFetch(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers,
  });

  if (response.status === 401 && retry) {
    if (await tryRefresh()) {
      return authorizedFetch(path, init, false);
    }

    notifyUnauthorized();
  }

  return response;
}

export async function login(
  username: string,
  password: string,
): Promise<TokenResponse> {
  let response: Response;

  try {
    response = await fetch(`${getApiBaseUrl()}/auth/login`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ username, password }),
    });
  } catch {
    throw new NetworkError(
      `Cannot reach the API at ${getApiBaseUrl()}. Is the backend running?`,
    );
  }

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as TokenResponse;
}

export async function fetchCameras(): Promise<Camera[]> {
  const response = await authorizedFetch("/cameras");

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as { cameras?: Camera[] };
  return Array.isArray(data.cameras) ? data.cameras : [];
}

export async function fetchZones(): Promise<ZoneRecord[]> {
  const response = await authorizedFetch("/zones");

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as { zones?: ZoneRecord[] };
  return Array.isArray(data.zones) ? data.zones : [];
}

export async function fetchLines(): Promise<LineRecord[]> {
  const response = await authorizedFetch("/lines");

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as { lines?: LineRecord[] };
  return Array.isArray(data.lines) ? data.lines : [];
}

export type EventRecord = {
  event_id: string;
  camera_id: string;
  timestamp: string;
  event_type: string;
  zone_id: string | null;
  rule_type: string | null;
  track_id: number | null;
  class_id: number | null;
  confidence: number | null;
  bbox: unknown;
  point: unknown;
  event_metadata: Record<string, unknown>;
  created_at: string;
};

export type EventFilters = {
  event_type?: string | null;
  camera_id?: string | null;
  zone_id?: string | null;
  track_id?: number | null;
  since?: string | null;
  until?: string | null;
  limit?: number;
  offset?: number;
};

export async function fetchEvents(filters?: EventFilters): Promise<EventRecord[]> {
  const params = new URLSearchParams();
  if (filters?.event_type) params.set("event_type", filters.event_type);
  if (filters?.camera_id) params.set("camera_id", filters.camera_id);
  if (filters?.zone_id) params.set("zone_id", filters.zone_id);
  if (filters?.track_id !== undefined) params.set("track_id", String(filters.track_id));
  if (filters?.since) params.set("since", filters.since);
  if (filters?.until) params.set("until", filters.until);
  if (filters?.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters?.offset !== undefined) params.set("offset", String(filters.offset));

  const path = params.toString() ? `/events?${params.toString()}` : "/events";
  const response = await authorizedFetch(path);

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as EventRecord[];
  return Array.isArray(data) ? data : [];
}

export type AlertRecord = {
  alert_id: string;
  camera_id: string;
  event_id: string | null;
  zone_id: string | null;
  rule_type: string | null;
  event_type: string | null;
  severity: 'info' | 'warning' | 'critical';
  title: string;
  description: string;
  status: 'active' | 'acknowledged' | 'resolved';
  triggered_at: string;
  resolved_at: string | null;
  track_id: number | null;
  class_id: number | null;
  value: number | null;
  threshold: number | null;
  source: string | null;
  alert_metadata: Record<string, unknown>;
  created_at?: string;
};

export type AlertFilters = {
  camera_id?: string | null;
  zone_id?: string | null;
  rule_type?: string | null;
  severity?: string | null;
  limit?: number;
  offset?: number;
};

export async function fetchAlerts(
  kind: 'active' | 'history',
  filters: AlertFilters = {},
): Promise<AlertRecord[]> {
  const params = new URLSearchParams();
  if (filters.camera_id) params.set("camera_id", filters.camera_id);
  if (filters.zone_id) params.set("zone_id", filters.zone_id);
  if (filters.rule_type) params.set("rule_type", filters.rule_type);
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters.offset !== undefined) params.set("offset", String(filters.offset));

  const path = params.toString()
    ? `/alerts/${kind}?${params.toString()}`
    : `/alerts/${kind}`;
  const response = await authorizedFetch(path);

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as AlertRecord[];
  return Array.isArray(data) ? data : [];
}

export async function fetchReferenceImage(
  cameraId: string,
): Promise<string> {
  const response = await authorizedFetch(
    `/cameras/${cameraId}/reference-image`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return URL.createObjectURL(await response.blob());
}

export async function postJson<T>(
  path: string,
  body: unknown,
): Promise<T> {
  const response = await authorizedFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as T;
}

export async function putJson<T>(
  path: string,
  body: unknown,
): Promise<T> {
  const response = await authorizedFetch(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as T;
}

export async function acknowledgeAlert(
  alertId: string,
): Promise<AlertRecord> {
  return postJson<AlertRecord>(
    `/alerts/${encodeURIComponent(alertId)}/acknowledge`,
    {},
  );
}

export async function startCamera(
  cameraId: string,
  source?: string,
): Promise<void> {
  await postJson(
    `/cameras/${encodeURIComponent(cameraId)}/start`,
    source ? { source } : {},
  );
}

export async function stopCamera(cameraId: string): Promise<void> {
  await postJson(
    `/cameras/${encodeURIComponent(cameraId)}/stop`,
    {},
  );
}

export async function postForm<T>(
  path: string,
  form: FormData,
): Promise<T> {
  const response = await authorizedFetch(path, {
    method: "POST",
    body: form,
  });

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as T;
}

export async function putForm<T>(
  path: string,
  form: FormData,
): Promise<T> {
  const response = await authorizedFetch(path, {
    method: "PUT",
    body: form,
  });

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as T;
}

export async function deleteResource(path: string): Promise<void> {
  const response = await authorizedFetch(path, { method: "DELETE" });

  if (!response.ok && response.status !== 404) {
    throw new Error(await errorMessage(response));
  }
}

export async function fetchHealth(): Promise<unknown> {
  const response = await fetch(`${getApiBaseUrl()}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed: ${response.status}`);
  }
  return response.json();
}

export type WorkerStatus = {
  camera_id: string;
  status: string;
  fps: number | null;
  last_frame_at: string | null;
  mjpeg_url?: string | null;
  processed_frames?: number | null;
  timestamp?: string | null;
};

export type SystemStatus = {
  workers: WorkerStatus[];
  worker_count: number;
  online_workers: number;
  fps: number;
  last_frame_at: string | null;
};

export async function fetchSystemStatus(): Promise<SystemStatus> {
  const response = await authorizedFetch('/status');

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as SystemStatus;
}

export type EventStats = {
  total: number;
  by_type: Record<string, number>;
  by_camera: Record<string, number>;
};

export async function fetchEventStats(): Promise<EventStats> {
  const response = await authorizedFetch('/events/stats');

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as EventStats;
}
