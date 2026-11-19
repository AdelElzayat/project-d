import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

import { useAuth } from '../auth/AuthContext';
import {
  deleteResource,
  fetchCameras,
  postForm,
  putForm,
} from '../Services/api';
import type { Camera } from '../types';

export type CameraInput = {
  name: string;
  stream_url: string;
  location: string;
  status: 'online' | 'offline';
  credentials?: string;
  reference_image?: File | null;
};

type CameraContextType = {
  cameras: Camera[];
  isLoading: boolean;
  error: string | null;
  addCamera: (camera: CameraInput) => Promise<void>;
  updateCamera: (cameraId: string, camera: CameraInput) => Promise<void>;
  deleteCamera: (id: string) => Promise<void>;
};

const CameraContext =
  createContext<CameraContextType | null>(null);

function toFormData(camera: CameraInput): FormData {
  const form = new FormData();

  form.append('name', camera.name);

  if (camera.location) {
    form.append('location', camera.location);
  }

  if (camera.stream_url) {
    form.append('stream_url', camera.stream_url);
  }

  form.append('status', camera.status);

  if (camera.credentials) {
    form.append('credentials', camera.credentials);
  }

  if (camera.reference_image) {
    form.append('reference_image', camera.reference_image);
  }

  return form;
}

export function CameraProvider({
  children,
}: {
  children: ReactNode;
}) {
  const { isAuthenticated } = useAuth();
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      if (!isAuthenticated) {
        setCameras([]);
        setError(null);
        setIsLoading(false);
        return;
      }

      try {
        setIsLoading(true);
        setError(null);
        const list = await fetchCameras();

        if (!cancelled) {
          setCameras(list);
        }
      } catch (fetchError) {
        if (!cancelled) {
          setError(
            fetchError instanceof Error
              ? fetchError.message
              : 'Request failed',
          );
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  async function addCamera(camera: CameraInput) {
    const created = await postForm<Camera>(
      '/cameras',
      toFormData(camera),
    );

    setCameras((previous) => [...previous, created]);
  }

  async function updateCamera(cameraId: string, camera: CameraInput) {
    const updated = await putForm<Camera>(
      `/cameras/${cameraId}`,
      toFormData(camera),
    );

    setCameras((previous) =>
      previous.map((item) =>
        item.camera_id === cameraId ? updated : item,
      ),
    );
  }

  async function deleteCamera(id: string) {
    await deleteResource(`/cameras/${id}`);
    setCameras((previous) =>
      previous.filter((item) => item.camera_id !== id),
    );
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
