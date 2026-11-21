import { expect, test, type Page } from '@playwright/test';

const apiBaseUrl = 'http://localhost:8000';

const responseHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'content-type, authorization',
  'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
  'Content-Type': 'application/json',
};

const cameras = [
  {
    camera_id: 'cam-01',
    user_id: 'user-1',
    name: 'Entrance',
    location: null,
    stream_url: null,
    status: 'online',
  },
  {
    camera_id: 'cam-02',
    user_id: 'user-1',
    name: 'Loading Dock',
    location: null,
    stream_url: null,
    status: 'online',
  },
];

const activeAlert = {
  alert_id: 'alert-1',
  camera_id: 'cam-01',
  event_id: 'evt-1',
  zone_id: 'zone-1',
  rule_type: 'speed_limit',
  event_type: 'speed_alert',
  severity: 'warning',
  title: 'Speed limit exceeded',
  description: 'Vehicle exceeded the configured limit.',
  status: 'active',
  triggered_at: '2026-11-21T10:00:00Z',
  resolved_at: null,
  track_id: 7,
  class_id: 2,
  value: 55,
  threshold: 40,
  source: 'rule_engine',
  alert_metadata: {},
  created_at: '2026-11-21T10:00:00Z',
};

const events = [
  {
    event_id: 'evt-1',
    camera_id: 'cam-01',
    timestamp: '2026-11-21T10:00:00Z',
    event_type: 'line_crossing',
    zone_id: 'zone-1',
    rule_type: 'line_crossing',
    track_id: 7,
    class_id: 2,
    confidence: 0.91,
    bbox: null,
    point: null,
    event_metadata: {},
    created_at: '2026-11-21T10:00:00Z',
  },
];

async function mockApi(page: Page) {
  await page.route(`${apiBaseUrl}/**`, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;

    if (request.method() === 'OPTIONS') {
      await route.fulfill({ status: 204, headers: responseHeaders });
      return;
    }

    if (path === '/auth/login') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({
          access_token: 'feature-freeze-access-token',
          refresh_token: 'feature-freeze-refresh-token',
          token_type: 'bearer',
        }),
      });
      return;
    }

    if (request.method() === 'POST' && path === '/auth/logout') {
      await route.fulfill({ status: 204, headers: responseHeaders, body: '' });
      return;
    }

    if (path.startsWith('/stream/') && path.endsWith('/token')) {
      const cameraId = path.split('/')[2];
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({
          token: `stream-token-${cameraId}`,
          token_type: 'stream',
          expires_in: 300,
        }),
      });
      return;
    }

    if (path === '/auth/me') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({
          user_id: 'user-1',
          username: 'admin',
          email: 'admin@example.com',
          role: 'admin',
        }),
      });
      return;
    }

    if (path === '/cameras') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({ cameras }),
      });
      return;
    }

    if (path === '/status') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({
          workers: [],
          worker_count: 0,
          online_workers: 0,
          fps: 0,
          last_frame_at: null,
        }),
      });
      return;
    }

    if (path === '/events/stats') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({ total: events.length, by_type: {}, by_camera: {} }),
      });
      return;
    }

    if (path === '/events') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify(events),
      });
      return;
    }

    if (path === '/zones') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify({ zones: [] }),
      });
      return;
    }

    if (path === '/alerts/active') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify([activeAlert]),
      });
      return;
    }

    if (path === '/alerts/history') {
      await route.fulfill({
        status: 200,
        headers: responseHeaders,
        body: JSON.stringify([]),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      headers: responseHeaders,
      body: JSON.stringify([]),
    });
  });
}

async function signIn(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Username').fill('admin');
  // Mocked login only; the real dev seed password is random (docs/setup.md).
  await page.locator('#password').fill('admin1234');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/overview$/);
}

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test('logs in with mocked admin credentials', async ({ page }) => {
  await signIn(page);

  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible();
});

test('opens live view with both camera feeds', async ({ page }) => {
  await signIn(page);

  await page.getByRole('link', { name: 'Live Monitor', exact: true }).click();

  await expect(page).toHaveURL(/\/live$/);
  await expect(page.getByRole('heading', { name: 'Live Monitoring' })).toBeVisible();
  await expect(page.getByLabel('Camera', { exact: true })).toBeVisible();

  await page.getByLabel('Second camera (optional)').selectOption('cam-02');

  const feeds = page.locator('.live-feed-grid');
  await expect(feeds.getByText('Entrance', { exact: true })).toBeVisible();
  await expect(feeds.getByText('Loading Dock', { exact: true })).toBeVisible();
});

test('shows active alerts on the alerts page', async ({ page }) => {
  await signIn(page);

  await page.getByRole('link', { name: 'Alerts', exact: true }).click();

  await expect(page).toHaveURL(/\/alerts$/);
  await expect(page.getByRole('heading', { name: 'Alerts', level: 1 })).toBeVisible();
  await expect(page.getByText('Speed limit exceeded')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Acknowledge' })).toBeVisible();
});

test('shows detected events in the event log', async ({ page }) => {
  await signIn(page);

  await page.getByRole('link', { name: 'Events', exact: true }).click();

  await expect(page).toHaveURL(/\/events$/);
  await expect(page.getByRole('heading', { name: 'Events', level: 1 })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'evt-1' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'line_crossing' })).toBeVisible();
});
