export type Camera = {
  camera_id: string;
  user_id: string;
  name: string;
  location: string | null;
  stream_url: string | null;
  reference_image?: string | null;
  status: 'online' | 'offline';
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
