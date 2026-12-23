import { API_URL } from "../config";

export interface HealthStatus {
  status: "ok" | "error";
  database: "ok" | "unreachable";
  mock_ai: boolean;
}

export async function fetchHealthStatus(): Promise<HealthStatus | null> {
  try {
    const response = await fetch(`${API_URL}/health`);
    if (!response.ok && response.status !== 503) {
      return null;
    }
    return (await response.json()) as HealthStatus;
  } catch {
    return null;
  }
}
