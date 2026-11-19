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
  points: [number, number][];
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
