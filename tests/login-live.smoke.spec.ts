import { expect, test } from '@playwright/test';

const apiBaseUrl = 'http://localhost:8000';

const responseHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'content-type, authorization',
  'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
  'Content-Type': 'application/json',
};

test('logs in and opens the live page', async ({ page }) => {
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
          access_token: 'smoke-access-token',
          refresh_token: 'smoke-refresh-token',
          token_type: 'bearer',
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
        body: JSON.stringify({
          cameras: [
            {
              camera_id: 'cam-01',
              user_id: 'user-1',
              name: 'Entrance',
              location: null,
              stream_url: null,
              status: 'online',
            },
          ],
        }),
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
        body: JSON.stringify({ total: 0, by_type: {}, by_camera: {} }),
      });
      return;
    }

    if (path === '/alerts/active') {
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

  await page.goto('/login');
  await page.getByLabel('Username').fill('admin');
  // Mocked login only; the real dev seed password is random (docs/setup.md).
  await page.locator('#password').fill('admin1234');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await expect(page).toHaveURL(/\/overview$/);
  await page.getByRole('link', { name: 'Live Monitor', exact: true }).click();

  await expect(page).toHaveURL(/\/live$/);
  await expect(page.getByRole('heading', { name: 'Live Monitoring' })).toBeVisible();
  await expect(page.getByLabel('Camera', { exact: true })).toBeVisible();

  await page.getByRole('link', { name: 'Overview' }).click();

  await expect(page).toHaveURL(/\/overview$/);
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible();
});
