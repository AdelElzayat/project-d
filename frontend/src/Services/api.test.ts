import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  EventSnapshotNotFoundError,
  fetchEventSnapshot,
  getApiBaseUrl,
  revokeObjectUrl,
  startCamera,
} from './api';

const fetchMock = vi.fn();
const createObjectURL = vi.fn(() => 'blob:snapshot-1');
const revokeObjectURL = vi.fn();

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  };
}

describe('api helpers', () => {
  beforeEach(() => {
    localStorage.setItem('visionops-auth-token', 'test-token');
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: createObjectURL,
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: revokeObjectURL,
    });
    createObjectURL.mockClear();
    revokeObjectURL.mockClear();
  });

  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
    Reflect.deleteProperty(URL, 'createObjectURL');
    Reflect.deleteProperty(URL, 'revokeObjectURL');
  });

  it('fetches an authenticated snapshot as a blob and returns an object URL', async () => {
    const blob = new Blob(['jpeg-bytes'], { type: 'image/jpeg' });
    fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      blob: async () => blob,
    });

    const url = await fetchEventSnapshot('evt/42');

    expect(url).toBe('blob:snapshot-1');
    expect(createObjectURL).toHaveBeenCalledWith(blob);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [requestUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(requestUrl).toBe(
      `${getApiBaseUrl()}/events/evt%2F42/snapshot`,
    );
    expect((init.headers as Headers).get('Authorization')).toBe(
      'Bearer test-token',
    );
  });

  it('signals a missing snapshot distinctly from other request errors', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: 'Snapshot not found' }, 404),
    );

    await expect(fetchEventSnapshot('evt-missing')).rejects.toBeInstanceOf(
      EventSnapshotNotFoundError,
    );

    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'Denied' }, 403));

    await expect(fetchEventSnapshot('evt-forbidden')).rejects.toThrow('Denied');
  });

  it('revokes only blob URLs', () => {
    revokeObjectUrl('blob:snapshot-1');
    revokeObjectUrl('https://example.com/snapshot.jpg');
    revokeObjectUrl(null);

    expect(revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:snapshot-1');
  });

  it('sends start options as the options field of the POST body', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    const options = {
      speed_calibration: '/models/speed.json',
      model_size: 's',
      frame_skip: 2,
      resolution: [640, 480] as [number, number],
      classes: [0, 2],
      worker_options: { confidence: 0.5 },
    };

    await startCamera('cam 1', 'rtsp://camera/stream', options);

    const [requestUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(requestUrl).toBe(`${getApiBaseUrl()}/cameras/cam%201/start`);
    expect(init.method).toBe('POST');
    expect(JSON.parse(String(init.body))).toEqual({
      source: 'rtsp://camera/stream',
      options,
    });
  });

  it('sends an empty start body when no source or options are supplied', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    await startCamera('cam-1');

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(JSON.parse(String(init.body))).toEqual({});
  });
});
