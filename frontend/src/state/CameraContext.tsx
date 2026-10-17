import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from 'react';

import { fetchCameras } from '../Services/api';
import type { Camera } from '../types';

const initialCameras: Camera[] = []

type CameraContextType = {
  cameras: Camera[];
  isLoading: boolean;
  error: string | null;
  addCamera: (camera: Omit<Camera, 'camera_id' | 'created_at' | 'updated_at'>) => Promise<void>;
  updateCamera: (camera: Camera) => Promise<void>;
  deleteCamera: (id: string) => Promise<void>;
};

const CameraContext =
  createContext<CameraContextType | null>(null);

export function CameraProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadCameras() {
    try {
      setIsLoading(true);
      setError(null);
      const data = await fetchCameras();
      const list = (data as { cameras?: Camera[] }).cameras;
      if (Array.isArray(list)) {
        setCameras(list);
      }
    } catch (fetchError) {
      setError(fetchError instanceof Error ? fetchError.message : 'Request failed');
    } finally {
      setIsLoading(false);
    }
  }

  async function addCamera(camera: Omit<Camera, 'camera_id' | 'created_at' | 'updated_at'>) {
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'}/cameras`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(camera),
    });
    if (!response.ok) {
      throw new Error(`Failed to add camera: ${response.status}`);
    }
    const newCamera = await response.json();
    setCameras((prev) => [...prev, newCamera as Camera]);
  }

  async function updateCamera(updated: Camera) {
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'}/cameras/${updated.camera_id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updated),
    });
    if (!response.ok) {
      throw new Error(`Failed to update camera: ${response.status}`);
    }
    const updatedCamera = await response.json();
    setCameras((prev) => prev.map((c) => (c.camera_id === updated.camera_id ? updatedCamera as Camera : c)));
  }

  async function deleteCamera(id: string) {
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'}/cameras/${id}`, {
      method: 'DELETE',
    });
    if (!response.ok) {
      throw new Error(`Failed to delete camera: ${response.status}`);
    }
    setCameras((prev) => prev.filter((c) => c.camera_id !== id));
  }

  return (
    <CameraContext.Provider
      value={{ cameras, isLoading, error, addCamera, updateCamera, deleteCamera }}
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