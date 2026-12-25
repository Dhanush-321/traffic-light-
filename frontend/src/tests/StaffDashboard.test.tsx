import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mapMocks = vi.hoisted(() => ({
  setView: vi.fn(),
}));

vi.mock("leaflet/dist/leaflet.css", () => ({}));
vi.mock("leaflet/dist/images/marker-icon.png", () => ({ default: "marker-icon.png" }));
vi.mock("leaflet/dist/images/marker-icon-2x.png", () => ({ default: "marker-icon-2x.png" }));
vi.mock("leaflet/dist/images/marker-shadow.png", () => ({ default: "marker-shadow.png" }));

vi.mock("leaflet", () => ({
  default: {
    icon: vi.fn(() => ({})),
  },
}));

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: ReactNode }) => (
    <div data-testid="mock-staff-map">{children}</div>
  ),
  TileLayer: () => null,
  Marker: () => null,
  useMap: () => ({ setView: mapMocks.setView, getZoom: () => 16 }),
  useMapEvents: () => null,
  CircleMarker: ({
    children,
    pathOptions,
    eventHandlers,
  }: {
    children?: ReactNode;
    pathOptions?: { fillColor?: string };
    eventHandlers?: { click?: () => void };
  }) => (
    <div data-testid="mock-circle-marker" data-color={pathOptions?.fillColor}>
      <button type="button" onClick={() => eventHandlers?.click?.()}>
        marker
      </button>
      {children}
    </div>
  ),
  Popup: ({ children }: { children: ReactNode }) => (
    <div data-testid="mock-popup">{children}</div>
  ),
}));

import { App } from "../App";
import type { TicketItem } from "../api/tickets";
import { StaffDashboard } from "../components/StaffDashboard";

const SAMPLE_TICKETS: TicketItem[] = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    feeder_id: "FDR-KNR-01",
    hazard_type: "fallen_pole",
    priority: "P1",
    status: "reported",
    latitude: 11.8745,
    longitude: 75.3704,
    created_at: "2026-12-23T10:00:00Z",
    updated_at: "2026-12-23T10:05:00Z",
    report_count: 2,
    image_signed_url:
      "https://example.supabase.co/storage/v1/object/sign/reports/2026/12/fallen.jpg?token=abc",
    description: "Fallen pole blocking half the road",
    ai_result: {
      is_valid: true,
      hazard_type: "fallen_pole",
      confidence: 0.92,
      mock: true,
    },
    source: "citizen",
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    feeder_id: "FDR-KNR-01",
    hazard_type: "leaning_pole",
    priority: "P2",
    status: "verified",
    latitude: 11.8748,
    longitude: 75.3707,
    created_at: "2026-12-23T10:10:00Z",
    updated_at: "2026-12-23T10:10:00Z",
    report_count: 1,
    image_signed_url: null,
    description: null,
    ai_result: null,
    source: "citizen",
  },
  {
    id: "33333333-3333-3333-3333-333333333333",
    feeder_id: null,
    hazard_type: "lamp_out",
    priority: "P3",
    status: "assigned",
    latitude: 11.8742,
    longitude: 75.3701,
    created_at: "2026-12-23T10:15:00Z",
    updated_at: "2026-12-23T10:15:00Z",
    report_count: 1,
    image_signed_url: null,
    description: null,
    ai_result: {
      is_valid: true,
      hazard_type: "lamp_out",
      confidence: 0.45,
      mock: false,
    },
    source: "citizen",
  },
  {
    id: "44444444-4444-4444-4444-444444444444",
    feeder_id: null,
    hazard_type: "unknown",
    priority: null,
    status: "needs_review",
    latitude: 11.875,
    longitude: 75.371,
    created_at: "2026-12-23T10:20:00Z",
    updated_at: "2026-12-23T10:20:00Z",
    report_count: 1,
    image_signed_url: null,
    description: null,
    ai_result: {
      is_valid: false,
      hazard_type: "unknown",
      confidence: 0.0,
      error: "gemini_timeout",
      mock: false,
    },
    source: "citizen",
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("StaffDashboard", () => {
  beforeEach(() => {
    mapMocks.setView.mockReset();
    sessionStorage.clear();
    vi.stubGlobal("fetch", vi.fn());
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn(),
        watchPosition: vi.fn(),
        clearWatch: vi.fn(),
      },
    });
  });

  it("renders PoleWatch hero landing, academic disclaimers, and switches views", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      jsonResponse({ status: "ok", database: "ok", mock_ai: false }, 200),
    );
    const user = userEvent.setup();
    render(<App />);

    expect(screen.getByText("POLEWATCH")).toBeInTheDocument();
    expect(
      screen.getByText(/academic research prototype/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/not an official kseb website/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /grid hazards made simple/i }),
    ).toBeInTheDocument();
    expect(
      screen.queryByLabelText(/interactive wireframe utility pole/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/mock ai mode active/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /report a hazard/i }));
    expect(
      screen.getByRole("heading", { name: /report streetlight \/ pole fault/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /simulator hub/i }));
    expect(
      screen.getByRole("heading", { name: /simulator hub/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^staff login$/i }));
    const keyInput = screen.getByLabelText(/staff key/i);
    expect(keyInput).toHaveValue("");
    expect(
      screen.getByRole("button", { name: /unlock dashboard/i }),
    ).toBeInTheDocument();
  });

  it("shows Mock AI Mode banner when backend /health reports mock_ai true", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      jsonResponse({ status: "ok", database: "ok", mock_ai: true }, 200),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/mock ai mode active/i)).toBeInTheDocument();
    });
  });

  it("rejects an invalid staff key and does not save it to sessionStorage", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      jsonResponse({ detail: "Invalid or missing staff key." }, 401),
    );

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await user.type(screen.getByLabelText(/staff key/i), "bad-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/invalid staff key/i);
    });
    expect(sessionStorage.getItem("kseb_staff_key")).toBeNull();
  });

  it("unlocks with valid key, renders colour-coded markers and priority text labels", async () => {
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockResolvedValue(jsonResponse(SAMPLE_TICKETS, 200));

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await user.type(screen.getByLabelText(/staff key/i), "valid-demo-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByText(/4 tickets shown/i)).toBeInTheDocument();
    });

    expect(sessionStorage.getItem("kseb_staff_key")).toBe("valid-demo-key");
    expect(sessionStorage.getItem("kseb_staff_username")).toBe("Operator");
    expect(screen.getByText(/signed in as/i)).toHaveTextContent(
      "Signed in as Operator",
    );
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/tickets",
      expect.objectContaining({
        headers: { "X-Staff-Key": "valid-demo-key" },
      }),
    );

    const markers = screen.getAllByTestId("mock-circle-marker");
    expect(markers).toHaveLength(4);
    expect(markers.map((m) => m.getAttribute("data-color"))).toEqual([
      "#dc2626",
      "#ea580c",
      "#eab308",
      "#64748b",
    ]);

    const ticketList = screen.getByRole("list");
    expect(within(ticketList).getByText("P1 — Critical")).toBeInTheDocument();
    expect(within(ticketList).getByText("P2 — High")).toBeInTheDocument();
    expect(within(ticketList).getByText("P3 — Standard")).toBeInTheDocument();
    expect(within(ticketList).getByText("Unassigned")).toBeInTheDocument();
  });

  it("displays entered operator username locally without sending it to backend and clears it on lock", async () => {
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockResolvedValue(jsonResponse(SAMPLE_TICKETS, 200));

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await user.type(screen.getByLabelText(/username/i), "arjun.kseb");
    await user.type(screen.getByLabelText(/staff key/i), "valid-demo-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByText(/signed in as/i)).toHaveTextContent(
        "Signed in as arjun.kseb",
      );
    });
    expect(sessionStorage.getItem("kseb_staff_username")).toBe("arjun.kseb");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/tickets",
      expect.objectContaining({
        headers: { "X-Staff-Key": "valid-demo-key" },
      }),
    );
    expect(JSON.stringify(fetchMock.mock.calls)).not.toContain("arjun.kseb");

    await user.click(screen.getByRole("button", { name: /^log out$/i }));
    expect(sessionStorage.getItem("kseb_staff_key")).toBeNull();
    expect(sessionStorage.getItem("kseb_staff_username")).toBeNull();
    expect(screen.getByLabelText(/username/i)).toHaveValue("");
    expect(screen.getByLabelText(/staff key/i)).toHaveValue("");
    expect(
      screen.getByRole("button", { name: /unlock dashboard/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/4 tickets shown/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/ticket list/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/ticket map/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/ticket filters/i)).not.toBeInTheDocument();
  });

  it("filters tickets by status and priority and displays empty state", async () => {
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      if (url.includes("status=verified")) {
        return jsonResponse([], 200);
      }
      return jsonResponse(SAMPLE_TICKETS, 200);
    });

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await waitFor(() => {
      expect(screen.getByText(/4 tickets shown/i)).toBeInTheDocument();
    });

    await user.selectOptions(
      screen.getByLabelText(/^status$/i, { selector: "#filter-status" }),
      "verified",
    );
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "http://127.0.0.1:8000/tickets?status=verified",
        expect.objectContaining({
          headers: { "X-Staff-Key": "valid-demo-key" },
        }),
      );
    });

    await user.selectOptions(
      screen.getByLabelText(/^priority$/i, { selector: "#filter-priority" }),
      "P1",
    );
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "http://127.0.0.1:8000/tickets?status=verified&priority=P1",
        expect.objectContaining({
          headers: { "X-Staff-Key": "valid-demo-key" },
        }),
      );
    });

    expect(
      screen.getByText(/no tickets match the current filters/i),
    ).toBeInTheDocument();
  });

  it("updates ticket status and overrides priority via PATCH and updates marker colour", async () => {
    const unassignedTicket = SAMPLE_TICKETS[3];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      if (init?.method === "PATCH") {
        return jsonResponse(
          {
            ...unassignedTicket,
            status: "verified",
            priority: "P1",
            updated_at: "2026-12-23T11:00:00Z",
          },
          200,
        );
      }
      return jsonResponse([unassignedTicket], 200);
    });

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await waitFor(() => {
      expect(screen.getByTestId("mock-circle-marker")).toHaveAttribute(
        "data-color",
        "#64748b",
      );
    });

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    await user.selectOptions(
      within(detailPanel).getByLabelText(/^status$/i),
      "verified",
    );
    await user.selectOptions(
      within(detailPanel).getByLabelText(/priority override/i),
      "P1",
    );
    await user.click(
      within(detailPanel).getByRole("button", { name: /save changes/i }),
    );

    await waitFor(() => {
      expect(within(detailPanel).getByRole("status")).toHaveTextContent(
        "Ticket updated.",
      );
    });

    expect(fetchMock).toHaveBeenCalledWith(
      `http://127.0.0.1:8000/tickets/${unassignedTicket.id}`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Staff-Key": "valid-demo-key",
        },
        body: JSON.stringify({ status: "verified", priority: "P1" }),
      },
    );

    expect(screen.getByTestId("mock-circle-marker")).toHaveAttribute(
      "data-color",
      "#dc2626",
    );
    const ticketList = screen.getByRole("list");
    expect(within(ticketList).getByText("P1 — Critical")).toBeInTheDocument();
    expect(within(ticketList).getByText("Verified")).toBeInTheDocument();
  });

  it("shows an error alert when PATCH fails", async () => {
    const ticket = SAMPLE_TICKETS[0];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      if (init?.method === "PATCH") {
        return jsonResponse({ detail: "Could not update ticket." }, 500);
      }
      return jsonResponse([ticket], 200);
    });

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: /ticket details/i }),
      ).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Could not update ticket.",
      );
    });
  });

  it("renders uploaded photo and description when image_signed_url is present", async () => {
    const ticket = SAMPLE_TICKETS[0];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockResolvedValue(jsonResponse([ticket], 200));

    render(<StaffDashboard />);

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: /ticket details/i }),
      ).toBeInTheDocument();
    });

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    const img = detailPanel.querySelector("img");
    expect(img).not.toBeNull();
    expect(img).toHaveAttribute("alt", "Uploaded fault photo");
    expect(img).toHaveAttribute("src", ticket.image_signed_url);
    expect(
      within(detailPanel).getByText("Fallen pole blocking half the road"),
    ).toBeInTheDocument();
    expect(
      within(detailPanel).getByRole("link", { name: /open full image/i }),
    ).toHaveAttribute("href", ticket.image_signed_url);
  });

  it("shows fallback text when image_signed_url is null", async () => {
    const ticket = SAMPLE_TICKETS[1];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockResolvedValue(jsonResponse([ticket], 200));

    render(<StaffDashboard />);

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: /ticket details/i }),
      ).toBeInTheDocument();
    });

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    expect(
      within(detailPanel).getByText(/no photo available/i),
    ).toBeInTheDocument();
  });

  it("displays AI triage confidence, validity, and Mock AI pill in detail panel", async () => {
    const ticket = SAMPLE_TICKETS[0];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockResolvedValue(jsonResponse([ticket], 200));

    render(<StaffDashboard />);

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: /ticket details/i }),
      ).toBeInTheDocument();
    });

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    expect(within(detailPanel).getByText("Mock AI")).toBeInTheDocument();
    expect(within(detailPanel).getByText("92%")).toBeInTheDocument();
    expect(within(detailPanel).getByText("Valid fault photo")).toBeInTheDocument();
    expect(
      within(detailPanel).getByText("2 reports · Merged"),
    ).toBeInTheDocument();
    const ticketList = screen.getByRole("list");
    expect(
      within(ticketList).getByText("2 reports · Merged"),
    ).toBeInTheDocument();
  });

  it("displays manual review note when AI triage returned an error", async () => {
    const ticket = SAMPLE_TICKETS[3];
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockResolvedValue(jsonResponse([ticket], 200));

    render(<StaffDashboard />);

    await waitFor(() => {
      expect(
        screen.getByRole("region", { name: /ticket details/i }),
      ).toBeInTheDocument();
    });

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    expect(
      within(detailPanel).getByText(/ai triage unavailable/i),
    ).toBeInTheDocument();
  });

  it("renders Outage Cluster Alerts and focuses the map when clicked", async () => {
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    const clusterAlert = {
      cluster_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      feeder_id: "FDR-KNR-01",
      feeder_name: "Kannur Town Feeder 1 (sample)",
      section: "Kannur (sample data)",
      priority: "P2",
      ticket_count: 3,
      window_start: "2026-12-23T10:00:00Z",
      window_end: "2026-12-23T10:15:00Z",
      center_latitude: 11.8752,
      center_longitude: 75.3704,
      ticket_ids: [SAMPLE_TICKETS[1].id, SAMPLE_TICKETS[2].id],
      coordinates: [
        {
          ticket_id: SAMPLE_TICKETS[1].id,
          latitude: SAMPLE_TICKETS[1].latitude,
          longitude: SAMPLE_TICKETS[1].longitude,
        },
        {
          ticket_id: SAMPLE_TICKETS[2].id,
          latitude: SAMPLE_TICKETS[2].latitude,
          longitude: SAMPLE_TICKETS[2].longitude,
        },
      ],
    };

    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/clusters")) {
        return jsonResponse([clusterAlert], 200);
      }
      return jsonResponse(SAMPLE_TICKETS, 200);
    });

    const user = userEvent.setup();
    render(<StaffDashboard />);

    const alertsRegion = await screen.findByRole("region", {
      name: /outage cluster alerts/i,
    });
    expect(
      within(alertsRegion).getByText(/kannur town feeder 1 \(sample\)/i),
    ).toBeInTheDocument();
    expect(within(alertsRegion).getByText(/FDR-KNR-01/)).toBeInTheDocument();
    expect(
      within(alertsRegion).getByText(/3 active lamp_out tickets/i),
    ).toBeInTheDocument();
    expect(
      within(alertsRegion).getAllByText("P2 — High").length,
    ).toBeGreaterThanOrEqual(1);

    await user.click(
      within(alertsRegion).getByRole("button", {
        name: /kannur town feeder 1/i,
      }),
    );

    expect(mapMocks.setView).toHaveBeenCalledWith(
      [11.8752, 75.3704],
      16,
      { animate: true },
    );

    const detailPanel = screen.getByRole("region", { name: /ticket details/i });
    expect(
      within(detailPanel).getByText(SAMPLE_TICKETS[1].id),
    ).toBeInTheDocument();
  });

  it("labels simulated telemetry tickets clearly in list and detail panel", async () => {
    const simulatedTicket: TicketItem = {
      id: "55555555-5555-5555-5555-555555555555",
      feeder_id: "FDR-KNR-01",
      hazard_type: "tree_on_line",
      priority: "P1",
      status: "reported",
      latitude: 11.8756,
      longitude: 75.3725,
      created_at: "2026-12-24T10:00:00Z",
      updated_at: "2026-12-24T10:00:00Z",
      report_count: 1,
      image_signed_url: null,
      description: "Simulated tree fall near POLE-KNR-08",
      source: "simulator",
      ai_result: {
        simulated: true,
        source: "simulator",
        event_type: "tree_on_line",
        pole_id: "POLE-KNR-08",
        voltage: 0.0,
        tilt_degrees: 38.0,
      },
    };
    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      if (String(input).endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      return jsonResponse([simulatedTicket], 200);
    });

    render(<StaffDashboard />);

    const detailPanel = await screen.findByRole("region", {
      name: /ticket details/i,
    });
    expect(
      within(detailPanel).getAllByText("Simulated").length,
    ).toBeGreaterThanOrEqual(1);
    expect(
      within(detailPanel).getByText(/simulated sensor event/i),
    ).toBeInTheDocument();
    expect(within(detailPanel).getByText("POLE-KNR-08")).toBeInTheDocument();
    expect(within(detailPanel).getByText("0.0 V")).toBeInTheDocument();
    expect(within(detailPanel).getByText("38.0°")).toBeInTheDocument();

    const ticketList = screen.getByRole("list");
    expect(within(ticketList).getByText("Simulated")).toBeInTheDocument();
  });

  it("clears active filters and loaded tickets on Log Out so re-login starts fresh", async () => {
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      if (url.includes("status=verified")) {
        return jsonResponse([SAMPLE_TICKETS[1]], 200);
      }
      return jsonResponse(SAMPLE_TICKETS, 200);
    });

    const user = userEvent.setup();
    render(<StaffDashboard />);

    await user.type(screen.getByLabelText(/staff key/i), "valid-demo-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByText(/4 tickets shown/i)).toBeInTheDocument();
    });

    await user.selectOptions(
      screen.getByLabelText(/^status$/i, { selector: "#filter-status" }),
      "verified",
    );
    await waitFor(() => {
      expect(screen.getByText(/1 ticket shown/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /^log out$/i }));
    expect(screen.getByRole("button", { name: /unlock dashboard/i })).toBeInTheDocument();
    expect(screen.queryByText(/1 ticket shown/i)).not.toBeInTheDocument();

    fetchMock.mockClear();
    await user.type(screen.getByLabelText(/staff key/i), "valid-demo-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByText(/4 tickets shown/i)).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/tickets",
      expect.objectContaining({
        headers: { "X-Staff-Key": "valid-demo-key" },
      }),
    );
    expect(
      screen.getByLabelText(/^status$/i, { selector: "#filter-status" }),
    ).toHaveValue("");
  });

  it("switches navbar button to Log Out while signed in and disables Simulator Hub after logout", async () => {
    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return jsonResponse({ status: "ok", database: "ok", mock_ai: false }, 200);
      }
      if (url.endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      return jsonResponse(SAMPLE_TICKETS, 200);
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /^staff login$/i }));
    await user.type(screen.getByLabelText(/username/i), "maya.ops");
    await user.type(screen.getByLabelText(/staff key/i), "valid-demo-key");
    await user.click(screen.getByRole("button", { name: /unlock dashboard/i }));

    await waitFor(() => {
      expect(screen.getByText(/4 tickets shown/i)).toBeInTheDocument();
    });

    const navbar = screen.getAllByRole("banner")[0];
    expect(
      within(navbar).getByRole("button", { name: /^log out$/i }),
    ).toBeInTheDocument();
    expect(
      within(navbar).queryByRole("button", { name: /^staff login$/i }),
    ).not.toBeInTheDocument();

    // Log out via the navbar button
    await user.click(
      within(navbar).getByRole("button", { name: /^log out$/i }),
    );
    expect(sessionStorage.getItem("kseb_staff_key")).toBeNull();
    expect(sessionStorage.getItem("kseb_staff_username")).toBeNull();
    expect(
      within(navbar).getByRole("button", { name: /^staff login$/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /unlock dashboard/i }),
    ).toBeInTheDocument();

    // Simulator Hub reflects logged-out state
    await user.click(
      within(navbar).getByRole("button", { name: /simulator hub/i }),
    );
    const requiredButtons = screen.getAllByRole("button", {
      name: /staff login required/i,
    });
    expect(requiredButtons.length).toBe(5);
    for (const button of requiredButtons) {
      expect(button).toBeDisabled();
    }
  });

  it("shows Possible Spam / Unrelated Photo badge for is_valid false and keeps needs_review status", async () => {
    const flaggedTicket: TicketItem = {
      id: "aaaa1111-1111-1111-1111-111111111111",
      feeder_id: null,
      hazard_type: "unknown",
      priority: null,
      status: "needs_review",
      latitude: 11.8745,
      longitude: 75.3704,
      created_at: "2026-12-25T10:00:00Z",
      updated_at: "2026-12-25T10:00:00Z",
      report_count: 1,
      image_signed_url: null,
      description: "Random selfie",
      is_valid: false,
      ai_result: {
        is_valid: false,
        hazard_type: "unknown",
        confidence: 0.2,
        mock: false,
      },
      source: "citizen",
    };

    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      if (String(input).endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      return jsonResponse([flaggedTicket], 200);
    });

    render(<StaffDashboard />);

    const detailPanel = await screen.findByRole("region", {
      name: /ticket details/i,
    });
    const ticketList = screen.getByRole("list");

    expect(
      within(ticketList).getByText("Possible Spam / Unrelated Photo"),
    ).toBeInTheDocument();
    expect(within(ticketList).getByText("Needs Review")).toBeInTheDocument();

    expect(
      within(detailPanel).getByText("Possible Spam / Unrelated Photo"),
    ).toBeInTheDocument();
    expect(
      within(detailPanel).getByText(
        /ai flagged this submission as potentially unrelated to an electrical hazard\. staff review required before closing\./i,
      ),
    ).toBeInTheDocument();
    expect(
      within(detailPanel).getByLabelText(/^status$/i),
    ).toHaveValue("needs_review");
  });

  it("does not show Possible Spam / Unrelated Photo badge when is_valid is true, omitted, or AI errored", async () => {
    const validTicket: TicketItem = {
      ...SAMPLE_TICKETS[0],
      is_valid: true,
    };
    const omittedTicket: TicketItem = {
      ...SAMPLE_TICKETS[1],
      ai_result: null,
    };
    const errorTicket: TicketItem = {
      ...SAMPLE_TICKETS[2],
      status: "needs_review",
      priority: null,
      is_valid: null,
      ai_result: {
        is_valid: false,
        hazard_type: "unknown",
        confidence: 0.0,
        error: "gemini_http_503",
        mock: false,
      },
    };

    sessionStorage.setItem("kseb_staff_key", "valid-demo-key");
    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      if (String(input).endsWith("/clusters")) {
        return jsonResponse([], 200);
      }
      return jsonResponse([validTicket, omittedTicket, errorTicket], 200);
    });

    render(<StaffDashboard />);

    await waitFor(() => {
      expect(screen.getByText(/3 tickets shown/i)).toBeInTheDocument();
    });
    expect(
      screen.queryByText("Possible Spam / Unrelated Photo"),
    ).not.toBeInTheDocument();
  });
});
