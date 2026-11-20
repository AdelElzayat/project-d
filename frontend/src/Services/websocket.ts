import { getToken } from "./api";

export interface LiveTrack {
  id: string;
  className: string;
  confidence: number;
  cameraId: string;
  status: string;
}

export interface LiveCounts {
  persons: number;
  vehicles: number;
  tracks: number;
  events: number;
}

export type ServerMessageType =
  | "tracks"
  | "counts"
  | "event"
  | "alert"
  | "camera_status"
  | "heartbeat";

export interface ServerMessage {
  type: ServerMessageType;
  camera_id: string;
  timestamp: string;
  payload: Record<string, unknown>;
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
  onMessage: (data: ServerMessage) => void,
  onOpen?: () => void,
  onClose?: () => void,
  onError?: () => void,
) {
  const token = getToken();
  const authenticatedUrl = token
    ? `${url}${url.includes("?") ? "&" : "?"}token=${encodeURIComponent(token)}`
    : url;
  const socket = new WebSocket(authenticatedUrl);

  socket.onopen = () => {
    console.log("WebSocket connected");

    onOpen?.();
  };

  socket.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data) as ServerMessage;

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