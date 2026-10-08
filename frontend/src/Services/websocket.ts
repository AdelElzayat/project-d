export interface LiveTrack {
  id: string;
  className: string;
  confidence: number;
  cameraId: string;
  status: string;
}

export interface LiveData {
  type: string;

  counts: {
    persons: number;
    vehicles: number;
    tracks: number;
    events: number;
  };

  tracks: LiveTrack[];
}

export function connectWebSocket(
  url: string,
  onMessage: (data: LiveData) => void,
  onOpen?: () => void,
  onClose?: () => void,
  onError?: () => void,
) {
  const socket = new WebSocket(url);

  socket.onopen = () => {
    console.log("WebSocket connected");

    onOpen?.();
  };

  socket.onmessage = (event) => {
    try {
      const data: LiveData = JSON.parse(event.data);

      onMessage(data);
    } catch (error) {
      console.error("Invalid WebSocket message:", error);
    }
  };

  socket.onerror = () => {
    console.error("WebSocket error");

    onError?.();
  };

  socket.onclose = () => {
    console.log("WebSocket disconnected");

    onClose?.();
  };

  return socket;
}