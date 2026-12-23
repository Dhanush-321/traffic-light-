export const API_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export interface Coordinates {
  latitude: number;
  longitude: number;
}

export const DEFAULT_LOCATION: Coordinates = {
  latitude: 11.8745,
  longitude: 75.3704,
};

export const DEFAULT_MAP_ZOOM = 16;

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024; // 5 MB

export const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png"] as const;

export const MAX_DESCRIPTION_LENGTH = 1000;
