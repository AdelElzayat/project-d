export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
}

export async function login(email: string, password: string): Promise<unknown> {
  const response = await fetch(`${getApiBaseUrl()}/auth/login`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ username: email, password }),
  });
  if (!response.ok) {
    throw new Error(`Login failed: ${response.status}`);
  }
  return response.json();
}

export async function fetchCameras(): Promise<unknown> {
  const response = await fetch(`${getApiBaseUrl()}/cameras`);
  if (!response.ok) {
    throw new Error(`Failed to fetch cameras: ${response.status}`);
  }
  return response.json();
}

export async function fetchHealth(): Promise<unknown> {
  const response = await fetch(`${getApiBaseUrl()}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed: ${response.status}`);
  }
  return response.json();
}