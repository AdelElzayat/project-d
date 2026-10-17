import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from 'react';

import type { Camera } from '../types';

const initialCameras: Camera[] = [
  {
    id: 'cam-north',
    name: 'North Entrance',
    source: 'rtsp://192.168.1.101:554/stream1',
    location: 'Building A - Ground floor',
    status: 'Online',
  },
  {
    id: 'cam-lobby',
    name: 'Main Lobby',
    source: 'rtsp://192.168.1.102:554/stream1',
    location: 'Building A - Lobby',
    status: 'Online',
  },
  {
    id: 'cam-parking',
    name: 'Parking Area',
    source: 'rtsp://192.168.1.103:554/stream1',
    location: 'Outdoor - Parking',
    status: 'Offline',
  },
];

type CameraContextType = {
  cameras: Camera[];
  addCamera: (camera: Camera) => void;
  updateCamera: (camera: Camera) => void;
  deleteCamera: (id: string) => void;
};

const CameraContext =
  createContext<CameraContextType | null>(null);

export function CameraProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [cameras, setCameras] = useState<Camera[]>(() => {
    try {
      const stored = localStorage.getItem('visionops-cameras');

      return stored
        ? (JSON.parse(stored) as Camera[])
        : initialCameras;
    } catch {
      return initialCameras;
    }
  });

  function persist(next: Camera[]) {
    setCameras(next);
    localStorage.setItem(
      'visionops-cameras',
      JSON.stringify(next),
    );
  }

  function addCamera(camera: Camera) {
    persist([...cameras, camera]);
  }

  function updateCamera(camera: Camera) {
    persist(
      cameras.map((item) =>
        item.id === camera.id ? camera : item,
      ),
    );
  }

  function deleteCamera(id: string) {
    persist(cameras.filter((camera) => camera.id !== id));
  }

  return (
    <CameraContext.Provider
      value={{
        cameras,
        addCamera,
        updateCamera,
        deleteCamera,
      }}
    >
      {children}
    </CameraContext.Provider>
  );
}

export function useCameras() {
  const context = useContext(CameraContext);

  if (!context) {
    throw new Error(
      'useCameras must be used inside CameraProvider',
    );
  }

  return context;
}