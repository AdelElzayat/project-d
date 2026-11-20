export const WORKER_STALE_MS = 10_000;

export type WorkerStatusRecord = {
  eventType: string;
  timestamp: string;
  details: Record<string, unknown>;
};

export type WorkerHeartbeatRecord = {
  timestamp: string;
  payload: Record<string, unknown>;
};

export type CameraWorkerHealth = {
  cameraId: string;
  status?: WorkerStatusRecord;
  heartbeat?: WorkerHeartbeatRecord;
};

export function isWorkerOnline(
  health: CameraWorkerHealth,
  now: number = Date.now(),
): boolean {
  if (!health.heartbeat || health.heartbeat.payload.finished === true) {
    return false;
  }

  const heartbeatAt = Date.parse(health.heartbeat.timestamp);
  return Number.isFinite(heartbeatAt) && now - heartbeatAt <= WORKER_STALE_MS;
}

export function countOnlineWorkers(
  cameras: CameraWorkerHealth[],
  now: number = Date.now(),
): number {
  return cameras.filter((camera) => isWorkerOnline(camera, now)).length;
}
