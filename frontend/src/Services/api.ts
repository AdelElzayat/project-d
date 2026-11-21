import type { Camera, WorkerStartOptions } from "../types";

export type { CameraRecord, WorkerStartOptions } from "../types";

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
  clearStreamTokens();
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

type StreamTokenResponse = {
  token: string;
  token_type: string;
  expires_in: number;
};

const streamTokenCache = new Map<string, { token: string; expiresAt: number }>();

export function clearStreamTokens(): void {
  streamTokenCache.clear();
}

export function getCachedStreamToken(cameraId: string): string | null {
  const cached = streamTokenCache.get(cameraId);
  return cached && cached.expiresAt > Date.now() ? cached.token : null;
}

/** Fetch a short-lived, camera-scoped credential for an MJPEG <img> URL. */
export async function fetchStreamToken(
  cameraId: string,
  force = false,
): Promise<string> {
  const cached = streamTokenCache.get(cameraId);
  if (!force && cached && cached.expiresAt > Date.now() + 30_000) {
    return cached.token;
  }

  const response = await authorizedFetch(
    `/stream/${encodeURIComponent(cameraId)}/token`,
  );
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const body = (await response.json()) as StreamTokenResponse;
  const lifetime = Math.max(0, body.expires_in - 15);
  streamTokenCache.set(cameraId, {
    token: body.token,
    expiresAt: Date.now() + lifetime * 1000,
  });
  return body.token;
}

/** Revoke the server-side session before clearing local credentials. */
export async function logout(): Promise<void> {
  const token = getToken();
  clearStreamTokens();
  if (!token) {
    return;
  }

  try {
    await fetch(`${getApiBaseUrl()}/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    // A local logout must still complete when the API is unreachable.
  }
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

export type TrajectoryPoint = {
  x: number;
  y: number;
};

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
  trajectory?: TrajectoryPoint[] | null;
  snapshot_path?: string | null;
  status?: string;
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

export async function fetchEvent(eventId: string): Promise<EventRecord> {
  const response = await authorizedFetch(
    `/events/${encodeURIComponent(eventId)}`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as EventRecord;
}

/** Raised when the event exists but has no snapshot available from the API. */
export class EventSnapshotNotFoundError extends Error {
  constructor() {
    super('Snapshot not found');
    this.name = 'EventSnapshotNotFoundError';
  }
}

/**
 * Fetch an event snapshot through the authenticated API. An <img> tag cannot
 * send the Authorization header, so hand callers a blob URL instead of the
 * raw bytes. Callers must release the URL with `revokeObjectUrl`.
 */
export async function fetchEventSnapshot(eventId: string): Promise<string> {
  const response = await authorizedFetch(
    `/events/${encodeURIComponent(eventId)}/snapshot`,
  );

  if (response.status === 404) {
    throw new EventSnapshotNotFoundError();
  }

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return URL.createObjectURL(await response.blob());
}

/** Release an object URL previously returned by fetchEventSnapshot. */
export function revokeObjectUrl(url: string | null | undefined): void {
  if (url?.startsWith('blob:')) {
    URL.revokeObjectURL(url);
  }
}

export type TrajectoryHistoryRecord = {
  event_id: string;
  camera_id: string;
  timestamp: string;
  event_type: string;
  zone_id: string | null;
  track_id: number | null;
  trajectory: TrajectoryPoint[];
};

export async function fetchTrajectoryHistory(
  filters: EventFilters = {},
): Promise<TrajectoryHistoryRecord[]> {
  const params = new URLSearchParams();
  if (filters.event_type) params.set('event_type', filters.event_type);
  if (filters.camera_id) params.set('camera_id', filters.camera_id);
  if (filters.zone_id) params.set('zone_id', filters.zone_id);
  if (filters.track_id !== undefined) {
    params.set('track_id', String(filters.track_id));
  }
  if (filters.since) params.set('since', filters.since);
  if (filters.until) params.set('until', filters.until);
  if (filters.limit !== undefined) params.set('limit', String(filters.limit));
  if (filters.offset !== undefined) params.set('offset', String(filters.offset));

  const query = params.toString();
  const response = await authorizedFetch(
    `/events/trajectories/history${query ? `?${query}` : ''}`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as TrajectoryHistoryRecord[];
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
  since?: string | null;
  until?: string | null;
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
  if (filters.since) params.set("since", filters.since);
  if (filters.until) params.set("until", filters.until);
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
  options?: WorkerStartOptions,
): Promise<void> {
  const body: { source?: string; options?: WorkerStartOptions } = {};

  if (source) {
    body.source = source;
  }

  if (options) {
    body.options = options;
  }

  await postJson(
    `/cameras/${encodeURIComponent(cameraId)}/start`,
    body,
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

export type AnalyticsFilters = {
  since?: string | null;
  until?: string | null;
  camera_id?: string | null;
  bucket?: 'minute' | 'hour' | 'day';
};

export type CountBucket = {
  bucket_start: string;
  count: number;
};

export type ClassCount = {
  class_id: number;
  count: number;
};

export type ZoneCount = {
  zone_id: string;
  count: number;
};

function analyticsParams(filters: AnalyticsFilters = {}): string {
  const params = new URLSearchParams();
  if (filters.since) params.set('since', filters.since);
  if (filters.until) params.set('until', filters.until);
  if (filters.camera_id) params.set('camera_id', filters.camera_id);
  if (filters.bucket) params.set('bucket', filters.bucket);
  return params.toString();
}

export async function fetchCountsOverTime(
  filters: AnalyticsFilters = {},
): Promise<CountBucket[]> {
  const query = analyticsParams(filters);
  const response = await authorizedFetch(
    `/analytics/counts-over-time${query ? `?${query}` : ''}`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as CountBucket[];
}

export async function fetchCountsPerClass(
  filters: AnalyticsFilters = {},
): Promise<ClassCount[]> {
  const query = analyticsParams(filters);
  const response = await authorizedFetch(
    `/analytics/counts-per-class${query ? `?${query}` : ''}`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as ClassCount[];
}

export async function fetchCountsPerZone(
  filters: AnalyticsFilters = {},
): Promise<ZoneCount[]> {
  const query = analyticsParams(filters);
  const response = await authorizedFetch(
    `/analytics/counts-per-zone${query ? `?${query}` : ''}`,
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  return (await response.json()) as ZoneCount[];
}

export type UserRecord = {
  user_id: string;
  username: string;
  email: string;
  role: string;
  created_at?: string;
  updated_at?: string;
};

export type UserInput = {
  username: string;
  email: string;
  password?: string;
  role: string;
};

export async function fetchUsers(): Promise<UserRecord[]> {
  const response = await authorizedFetch('/users');

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as { users?: UserRecord[] };
  return Array.isArray(data.users) ? data.users : [];
}

export async function createUser(input: UserInput): Promise<UserRecord> {
  return postJson<UserRecord>('/users', input);
}

export async function updateUser(
  userId: string,
  input: Partial<UserInput>,
): Promise<UserRecord> {
  return putJson<UserRecord>(
    `/users/${encodeURIComponent(userId)}`,
    input,
  );
}

export async function deleteUser(userId: string): Promise<void> {
  await deleteResource(`/users/${encodeURIComponent(userId)}`);
}

export type SettingRecord = {
  key: string;
  value: unknown;
  description: string | null;
  created_at?: string;
  updated_at?: string;
};

export async function fetchSettings(): Promise<SettingRecord[]> {
  const response = await authorizedFetch('/settings');

  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }

  const data = (await response.json()) as SettingRecord[];
  return Array.isArray(data) ? data : [];
}

export async function upsertSetting(
  key: string,
  value: unknown,
  description?: string | null,
): Promise<SettingRecord> {
  return putJson<SettingRecord>(
    `/settings/${encodeURIComponent(key)}`,
    description === undefined ? { value } : { value, description },
  );
}

export async function deleteSetting(key: string): Promise<void> {
  await deleteResource(`/settings/${encodeURIComponent(key)}`);
}
