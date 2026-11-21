/** Options forwarded to the worker when a camera is started. */
export type WorkerStartOptions = {
  speed_calibration?: string | null;
  model_size?: string | null;
  frame_skip?: number | null;
  resolution?: string | [number, number] | null;
  classes?: string | number[] | null;
  worker_options?: Record<string, unknown> | null;
  // The backend also accepts arbitrary worker-specific flags.
  [option: string]: unknown;
};

/** A camera record as returned by the API. */
export type CameraRecord = Camera;

export type Camera = {
  camera_id: string;
  user_id: string;
  name: string;
  location: string | null;
  stream_url: string | null;
  reference_image?: string | null;
  status: 'online' | 'offline';
  worker_options?: WorkerStartOptions | null;
  created_at?: string;
  updated_at?: string;
};

export type Drawing = {
  id: string;
  type: 'Zone' | 'Line';
  points: {
    x: number;
    y: number;
  }[];
  label: string;
  remoteId?: string;
};
