export type Camera = {
  camera_id: string;
  user_id: string;
  name: string;
  location: string;
  stream_url: string;
  reference_image?: string;
  status: 'Online' | 'Offline';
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
};