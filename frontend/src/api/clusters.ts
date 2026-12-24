import { API_URL } from "../config";
import { TicketsApiError } from "./tickets";

export interface ClusterCoordinate {
  ticket_id: string;
  latitude: number;
  longitude: number;
}

export interface OutageClusterItem {
  cluster_id: string | null;
  feeder_id: string;
  feeder_name: string;
  section: string;
  priority: "P2";
  ticket_count: number;
  window_start: string;
  window_end: string;
  center_latitude: number;
  center_longitude: number;
  ticket_ids: string[];
  coordinates: ClusterCoordinate[];
}

export async function fetchClusters(
  staffKey: string,
): Promise<OutageClusterItem[]> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/clusters`, {
      headers: {
        "X-Staff-Key": staffKey,
      },
    });
  } catch {
    throw new TicketsApiError(
      "Could not reach the server to load outage clusters.",
    );
  }

  if (!response.ok) {
    throw new TicketsApiError(
      `Could not load outage clusters (HTTP ${response.status}).`,
      response.status,
    );
  }

  return (await response.json()) as OutageClusterItem[];
}
