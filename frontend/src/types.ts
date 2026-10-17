export type Camera = {
  id: string;
  name: string;
  source: string;
  location: string;
  status: 'Online' | 'Offline';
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