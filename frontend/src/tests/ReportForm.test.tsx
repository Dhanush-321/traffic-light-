import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mapState = vi.hoisted(() => ({
  clickHandler: null as null | ((event: { latlng: { lat: number; lng: number } }) => void),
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
  MapContainer: ({
    children,
    center,
  }: {
    children: ReactNode;
    center: [number, number];
  }) => (
    <div
      data-testid="mock-map"
      data-center={`${center[0]},${center[1]}`}
      onClick={() =>
        mapState.clickHandler?.({
          latlng: { lat: 11.8752, lng: 75.3711 },
        })
      }
    >
      {children}
    </div>
  ),
  TileLayer: () => null,
  Marker: ({
    position,
  }: {
    position: [number, number];
  }) => <div data-testid="mock-marker" data-position={`${position[0]},${position[1]}`} />,
  useMap: () => ({
    setView: vi.fn(),
    getZoom: () => 16,
  }),
  useMapEvents: (handlers: {
    click?: (event: { latlng: { lat: number; lng: number } }) => void;
  }) => {
    mapState.clickHandler = handlers.click ?? null;
    return null;
  },
}));

import { ReportForm } from "../components/ReportForm";

function createMockJpegFile(name = "pole.jpg", sizeBytes = 1024): File {
  const bytes = new Uint8Array(sizeBytes);
  bytes[0] = 0xff;
  bytes[1] = 0xd8;
  bytes[2] = 0xff;
  return new File([bytes], name, { type: "image/jpeg" });
}

function setGeolocation(
  implementation: Geolocation["getCurrentPosition"],
): ReturnType<typeof vi.fn> {
  const getCurrentPosition = vi.fn(implementation);
  Object.defineProperty(navigator, "geolocation", {
    configurable: true,
    value: {
      getCurrentPosition,
      watchPosition: vi.fn(),
      clearWatch: vi.fn(),
    },
  });
  return getCurrentPosition;
}

describe("ReportForm", () => {
  beforeEach(() => {
    mapState.clickHandler = null;
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:mock-preview"),
      revokeObjectURL: vi.fn(),
    });
    setGeolocation((_success, error) => {
      error?.({
        code: 1,
        message: "Permission denied",
        PERMISSION_DENIED: 1,
        POSITION_UNAVAILABLE: 2,
        TIMEOUT: 3,
      } as GeolocationPositionError);
    });
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders safety notice and privacy note", () => {
    render(<ReportForm />);

    expect(screen.getByRole("region", { name: /safety warning/i })).toBeInTheDocument();
    expect(screen.getByText(/stay well away from fallen poles/i)).toBeInTheDocument();
    expect(screen.getByText(/1912/)).toBeInTheDocument();
    expect(
      screen.getByText(/do not photograph people's faces or vehicle number plates/i),
    ).toBeInTheDocument();
  });

  it("falls back to Kannur default coordinates when GPS is denied", async () => {
    render(<ReportForm />);

    await waitFor(() => {
      expect(screen.getByText(/could not get gps location/i)).toBeInTheDocument();
    });
    expect(screen.getByText("11.874500, 75.370400")).toBeInTheDocument();
  });

  it("auto-captures browser GPS coordinates when available", async () => {
    setGeolocation((success) => {
      success({
        coords: {
          latitude: 11.880123,
          longitude: 75.365456,
          accuracy: 10,
          altitude: null,
          altitudeAccuracy: null,
          heading: null,
          speed: null,
          toJSON: () => ({}),
        },
        timestamp: Date.now(),
        toJSON: () => ({}),
      } as GeolocationPosition);
    });

    render(<ReportForm />);

    await waitFor(() => {
      expect(screen.getByText(/gps location captured/i)).toBeInTheDocument();
    });
    expect(screen.getByText("11.880123, 75.365456")).toBeInTheDocument();
  });

  it("updates coordinates when the user taps the map", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    await user.click(screen.getByTestId("mock-map"));

    expect(screen.getByText("11.875200, 75.371100")).toBeInTheDocument();
  });

  it("rejects invalid file type without calling fetch", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<ReportForm />);

    const input = screen.getByLabelText(/photo of the fault/i);
    const textFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    await user.upload(input, textFile);

    expect(screen.getByRole("alert")).toHaveTextContent(
      /please choose a jpeg or png image/i,
    );
    expect(globalThis.fetch).not.toHaveBeenCalled();
  });

  it("rejects files over 5 MB without calling fetch", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    const input = screen.getByLabelText(/photo of the fault/i);
    const oversizedFile = createMockJpegFile("huge.jpg", 5 * 1024 * 1024 + 1);
    await user.upload(input, oversizedFile);

    expect(screen.getByRole("alert")).toHaveTextContent(
      /larger than 5 mb/i,
    );
    expect(globalThis.fetch).not.toHaveBeenCalled();
  });

  it("submits multipart FormData, shows loading state, and displays ticket ID on success", async () => {
    let resolveFetch!: (value: Response) => void;
    const fetchPromise = new Promise<Response>((resolve) => {
      resolveFetch = resolve;
    });
    const fetchMock = vi.mocked(globalThis.fetch);
    fetchMock.mockReturnValue(fetchPromise);

    const user = userEvent.setup();
    render(<ReportForm />);

    const photo = createMockJpegFile("broken-pole.jpg", 2048);
    await user.upload(screen.getByLabelText(/photo of the fault/i), photo);
    expect(
      screen.getByAltText(/preview of the fault photo/i),
    ).toBeInTheDocument();

    await user.type(
      screen.getByLabelText(/description/i),
      "Leaning pole near town bus stop",
    );
    await user.click(screen.getByRole("button", { name: /submit report/i }));

    expect(
      screen.getByRole("button", { name: /submitting report/i }),
    ).toBeDisabled();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe("http://127.0.0.1:8000/reports");
    expect(options?.method).toBe("POST");
    const sentBody = options?.body as FormData;
    expect(sentBody).toBeInstanceOf(FormData);
    expect(sentBody.get("latitude")).toBe("11.8745");
    expect(sentBody.get("longitude")).toBe("75.3704");
    expect(sentBody.get("description")).toBe("Leaning pole near town bus stop");
    expect(sentBody.get("image")).toBeInstanceOf(File);

    resolveFetch(
      new Response(
        JSON.stringify({
          report_id: "rep-1234",
          ticket_id: "tkt-9876",
          status: "needs_review",
          hazard_type: "unknown",
          priority: null,
          is_duplicate: false,
          report_count: 1,
        }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      ),
    );

    await waitFor(() => {
      expect(screen.getByText(/report received/i)).toBeInTheDocument();
    });
    expect(screen.getByText("tkt-9876")).toBeInTheDocument();
    expect(screen.getByText(/needs review/i)).toBeInTheDocument();
  });

  it("shows server error detail when submission fails with HTTP error", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ detail: "Image exceeds the 5 MB size limit." }), {
        status: 413,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const user = userEvent.setup();
    render(<ReportForm />);

    await user.upload(
      screen.getByLabelText(/photo of the fault/i),
      createMockJpegFile(),
    );
    await user.click(screen.getByRole("button", { name: /submit report/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Image exceeds the 5 MB size limit.",
      );
    });
  });

  it("shows network error message when backend is unreachable", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("Failed to fetch"));

    const user = userEvent.setup();
    render(<ReportForm />);

    await user.upload(
      screen.getByLabelText(/photo of the fault/i),
      createMockJpegFile(),
    );
    await user.click(screen.getByRole("button", { name: /submit report/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /could not reach the server/i,
      );
    });
  });

  it("shows duplicate-merged confirmation message and report count when is_duplicate is true", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          report_id: "rep-5555",
          ticket_id: "tkt-existing-777",
          status: "reported",
          hazard_type: "fallen_pole",
          priority: "P1",
          is_duplicate: true,
          report_count: 3,
        }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      ),
    );

    const user = userEvent.setup();
    render(<ReportForm />);

    await user.upload(
      screen.getByLabelText(/photo of the fault/i),
      createMockJpegFile(),
    );
    await user.click(screen.getByRole("button", { name: /submit report/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/added to existing active ticket/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("tkt-existing-777")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText(/p1 — critical/i)).toBeInTheDocument();
  });

  it("immediately shows danger warning modal on snapped wire selection without API call and preserves form state", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    const photo = createMockJpegFile("pole.jpg", 2048);
    await user.upload(screen.getByLabelText(/photo of the fault/i), photo);
    await user.type(
      screen.getByLabelText(/description/i),
      "Sparking cable near school gate",
    );

    await user.selectOptions(
      screen.getByLabelText(/suspected hazard type/i),
      "snapped_wire",
    );

    const dialog = screen.getByRole("alertdialog", {
      name: /danger: stay away from fallen power lines/i,
    });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(globalThis.fetch).not.toHaveBeenCalled();

    const callLink = screen.getByRole("link", {
      name: /call kseb helpline \(1912\)/i,
    });
    expect(callLink).toHaveAttribute("href", "tel:1912");
    expect(callLink).toHaveFocus();
    expect(screen.getByRole("link", { name: "112" })).toHaveAttribute(
      "href",
      "tel:112",
    );

    await user.click(
      screen.getByRole("button", { name: /i am safe — continue report/i }),
    );
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByLabelText(/suspected hazard type/i)).toHaveValue(
      "snapped_wire",
    );
    expect(screen.getByLabelText(/description/i)).toHaveValue(
      "Sparking cable near school gate",
    );
    expect(
      screen.getByAltText(/preview of the fault photo/i),
    ).toBeInTheDocument();
  });

  it("closes danger warning modal on Escape without clearing form state", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    await user.type(screen.getByLabelText(/description/i), "Pole down");
    await user.selectOptions(
      screen.getByLabelText(/suspected hazard type/i),
      "fallen_pole",
    );
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByLabelText(/description/i)).toHaveValue("Pole down");
    expect(screen.getByLabelText(/suspected hazard type/i)).toHaveValue(
      "fallen_pole",
    );
  });

  it("triggers danger warning once when uploading a critical-keyword filename", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    await user.upload(
      screen.getByLabelText(/photo of the fault/i),
      createMockJpegFile("snapped_wire.jpg", 2048),
    );
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(globalThis.fetch).not.toHaveBeenCalled();

    await user.click(
      screen.getByRole("button", { name: /i am safe — continue report/i }),
    );
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    // Selecting a critical hazard afterward should not reopen the modal again
    await user.selectOptions(
      screen.getByLabelText(/suspected hazard type/i),
      "snapped_wire",
    );
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("does not show danger warning modal for non-critical hazards", async () => {
    const user = userEvent.setup();
    render(<ReportForm />);

    await user.selectOptions(
      screen.getByLabelText(/suspected hazard type/i),
      "lamp_out",
    );
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });
});
