import { API_URL } from "../config";

export type HazardType =
  | "fallen_pole"
  | "snapped_wire"
  | "tree_on_line"
  | "leaning_pole"
  | "lamp_out"
  | "unknown";

export const TICKET_STATUSES = [
  "needs_review",
  "reported",
  "verified",
  "assigned",
  "restored",
  "rejected",
] as const;

export type TicketStatus = (typeof TICKET_STATUSES)[number];

export const TICKET_PRIORITIES = ["P1", "P2", "P3"] as const;

export type Priority = (typeof TICKET_PRIORITIES)[number];

export type ReportSource = "citizen" | "simulator";

export interface AIResult {
  is_valid?: boolean;
  hazard_type?: string;
  confidence?: number;
  mock?: boolean;
  error?: string;
  simulated?: boolean;
  source?: string;
  event_type?: string;
  pole_id?: string | null;
  voltage?: number | null;
  tilt_degrees?: number | null;
}

export interface TicketItem {
  id: string;
  feeder_id: string | null;
  hazard_type: HazardType;
  priority: Priority | null;
  status: TicketStatus;
  latitude: number;
  longitude: number;
  created_at: string;
  updated_at: string;
  report_count: number;
  image_signed_url: string | null;
  description: string | null;
  ai_result: AIResult | null;
  is_valid?: boolean | null;
  source?: ReportSource;
}

export function isFlaggedUnrelatedPhoto(ticket: TicketItem): boolean {
  if (ticket.source === "simulator") {
    return false;
  }
  if (ticket.is_valid === false) {
    return true;
  }
  if (ticket.is_valid === true) {
    return false;
  }
  return Boolean(
    ticket.ai_result &&
      !ticket.ai_result.error &&
      ticket.ai_result.is_valid === false,
  );
}

export interface TicketFilters {
  status?: TicketStatus | "";
  priority?: Priority | "";
}

export interface TicketUpdateInput {
  status?: TicketStatus;
  priority?: Priority | null;
}

export class TicketsApiError extends Error {
  statusCode?: number;

  constructor(message: string, statusCode?: number) {
    super(message);
    this.name = "TicketsApiError";
    this.statusCode = statusCode;
  }
}

export function formatStatus(status: TicketStatus): string {
  switch (status) {
    case "needs_review":
      return "Needs Review";
    case "reported":
      return "Reported";
    case "verified":
      return "Verified";
    case "assigned":
      return "Assigned";
    case "restored":
      return "Restored";
    case "rejected":
      return "Rejected";
  }
}

export function formatHazardType(hazardType: HazardType): string {
  switch (hazardType) {
    case "fallen_pole":
      return "Fallen Pole";
    case "snapped_wire":
      return "Snapped Wire";
    case "tree_on_line":
      return "Tree on Line";
    case "leaning_pole":
      return "Leaning Pole";
    case "lamp_out":
      return "Lamp Out";
    case "unknown":
      return "Unknown";
  }
}

function extractErrorMessage(payload: unknown, fallback: string): string {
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
  return fallback;
}

async function parseError(
  response: Response,
  fallback: string,
): Promise<TicketsApiError> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  return new TicketsApiError(
    extractErrorMessage(payload, fallback),
    response.status,
  );
}

export async function fetchTickets(
  staffKey: string,
  filters: TicketFilters = {},
): Promise<TicketItem[]> {
  const params = new URLSearchParams();
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.priority) {
    params.set("priority", filters.priority);
  }
  const query = params.toString() ? `?${params.toString()}` : "";

  let response: Response;
  try {
    response = await fetch(`${API_URL}/tickets${query}`, {
      headers: {
        "X-Staff-Key": staffKey,
      },
    });
  } catch {
    throw new TicketsApiError(
      "Could not reach the server. Please check that the backend is running.",
    );
  }

  if (!response.ok) {
    throw await parseError(
      response,
      `Could not load tickets (HTTP ${response.status}).`,
    );
  }

  return (await response.json()) as TicketItem[];
}

export async function patchTicket(
  staffKey: string,
  ticketId: string,
  update: TicketUpdateInput,
): Promise<TicketItem> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/tickets/${ticketId}`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "X-Staff-Key": staffKey,
      },
      body: JSON.stringify(update),
    });
  } catch {
    throw new TicketsApiError(
      "Could not reach the server. Please check that the backend is running.",
    );
  }

  if (!response.ok) {
    throw await parseError(
      response,
      `Could not update ticket (HTTP ${response.status}).`,
    );
  }

  return (await response.json()) as TicketItem;
}
