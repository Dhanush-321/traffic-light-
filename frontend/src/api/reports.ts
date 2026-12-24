import { API_URL } from "../config";
import type { HazardType, Priority, TicketStatus } from "./tickets";

export interface ReportCreateResponse {
  report_id: string;
  ticket_id: string;
  status: TicketStatus;
  hazard_type: HazardType;
  priority: Priority | null;
  is_duplicate: boolean;
  report_count: number;
}

export interface ReportSubmissionInput {
  image: File;
  latitude: number;
  longitude: number;
  description: string;
}

export class ReportApiError extends Error {
  statusCode?: number;

  constructor(message: string, statusCode?: number) {
    super(message);
    this.name = "ReportApiError";
    this.statusCode = statusCode;
  }
}

function extractErrorMessage(payload: unknown, statusCode: number): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const messages = detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            return String((item as { msg: unknown }).msg);
          }
          return null;
        })
        .filter((msg): msg is string => Boolean(msg));
      if (messages.length > 0) {
        return messages.join(" ");
      }
    }
  }
  return `Report submission failed (HTTP ${statusCode}). Please try again.`;
}

export async function submitReport(
  input: ReportSubmissionInput,
): Promise<ReportCreateResponse> {
  const formData = new FormData();
  formData.append("image", input.image);
  formData.append("latitude", String(input.latitude));
  formData.append("longitude", String(input.longitude));

  const trimmedDescription = input.description.trim();
  if (trimmedDescription) {
    formData.append("description", trimmedDescription);
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}/reports`, {
      method: "POST",
      body: formData,
    });
  } catch {
    throw new ReportApiError(
      "Could not reach the server. Please check your internet connection and ensure the backend is running.",
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new ReportApiError(
      extractErrorMessage(payload, response.status),
      response.status,
    );
  }

  return (await response.json()) as ReportCreateResponse;
}
