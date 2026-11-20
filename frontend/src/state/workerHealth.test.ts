import { describe, expect, it } from 'vitest';

import {
  countOnlineWorkers,
  isWorkerOnline,
  type CameraWorkerHealth,
} from './workerHealth';

function heartbeat(timestamp: string, finished = false): CameraWorkerHealth {
  return {
    cameraId: 'cam-01',
    heartbeat: { timestamp, payload: { fps: 12, finished } },
  };
}

describe('worker health', () => {
  it('treats a recent active heartbeat as online', () => {
    const now = Date.parse('2026-11-20T12:00:10Z');
    const camera = heartbeat('2026-11-20T12:00:05Z');

    expect(isWorkerOnline(camera, now)).toBe(true);
  });

  it('treats finished and stale heartbeats as offline', () => {
    const now = Date.parse('2026-11-20T12:00:20Z');

    expect(
      isWorkerOnline(heartbeat('2026-11-20T12:00:19Z', true), now),
    ).toBe(false);
    expect(isWorkerOnline(heartbeat('2026-11-20T12:00:00Z'), now)).toBe(false);
  });

  it('counts only online workers', () => {
    const now = Date.parse('2026-11-20T12:00:10Z');
    const cameras = [
      heartbeat('2026-11-20T12:00:09Z'),
      heartbeat('2026-11-20T11:59:59Z'),
      { cameraId: 'cam-03' },
    ];

    expect(countOnlineWorkers(cameras, now)).toBe(1);
  });
});
