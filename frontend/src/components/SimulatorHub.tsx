import { useState } from "react";
import { API_URL } from "../config";

const SESSION_STORAGE_KEY = "kseb_staff_key";

interface ScenarioSpec {
  id: string;
  title: string;
  summary: string;
  priorityNote: string;
  command: string;
  events: Array<Record<string, unknown>>;
}

const SCENARIOS: ScenarioSpec[] = [
  {
    id: "normal",
    title: "Normal Heartbeat",
    summary:
      "Healthy telemetry from POLE-KNR-01 and POLE-KNR-02 (230V nominal). Creates no fault tickets.",
    priorityNote: "Healthy • No ticket",
    command: ".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario normal",
    events: [
      {
        event_type: "normal",
        pole_id: "POLE-KNR-01",
        feeder_id: "FDR-KNR-01",
        latitude: 11.8745,
        longitude: 75.3704,
        voltage: 230.4,
        tilt_degrees: 0.5,
      },
    ],
  },
  {
    id: "leaning",
    title: "Leaning Pole (Tilt Sensor)",
    summary:
      "Triggers a simulated 24.5° tilt alarm south of POLE-KNR-03 to test P2 classification.",
    priorityNote: "P2 — High",
    command: ".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario leaning",
    events: [
      {
        event_type: "tilt",
        pole_id: "SIM-POLE-SOUTH",
        latitude: 11.8732,
        longitude: 75.3704,
        voltage: 228.5,
        tilt_degrees: 24.5,
        description: "Simulated tilt alarm: pole leaning after heavy wind",
      },
    ],
  },
  {
    id: "tree_fall",
    title: "Tree on Line",
    summary:
      "Simulates a tree branch crossing the overhead line at POLE-KNR-08 (FDR-KNR-02) with zero voltage.",
    priorityNote: "P1 — Critical",
    command: ".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario tree_fall",
    events: [
      {
        event_type: "tree_on_line",
        pole_id: "POLE-KNR-08",
        feeder_id: "FDR-KNR-02",
        latitude: 11.8756,
        longitude: 75.3725,
        voltage: 0.0,
        tilt_degrees: 38.0,
        description: "Simulated tree fall on overhead line near POLE-KNR-08",
      },
    ],
  },
  {
    id: "duplicate_storm",
    title: "Duplicate Storm Merge",
    summary:
      "Sends a lamp_out (P3) followed by a fallen_pole (P1) ~17 m away at POLE-KNR-06 to verify merging and priority escalation.",
    priorityNote: "P3 → P1 Escalation",
    command:
      ".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario duplicate_storm",
    events: [
      {
        event_type: "lamp_out",
        pole_id: "POLE-KNR-06",
        feeder_id: "FDR-KNR-02",
        latitude: 11.8751,
        longitude: 75.3718,
        voltage: 0.0,
        description: "Simulated storm report 1: lamp dropped out at POLE-KNR-06",
      },
      {
        event_type: "fallen_pole",
        pole_id: "POLE-KNR-06",
        feeder_id: "FDR-KNR-02",
        latitude: 11.87522,
        longitude: 75.3719,
        voltage: 0.0,
        tilt_degrees: 85.0,
        description: "Simulated storm report 2: pole snapped ~17 m away",
      },
    ],
  },
  {
    id: "feeder_outage",
    title: "3-Lamp Feeder Outage Burst",
    summary:
      "Fires 3 spaced lamp_out events on FDR-KNR-01 (POLE-KNR-03/04/05) to trigger a P2 Outage Cluster Alert.",
    priorityNote: "P2 — Outage Cluster",
    command:
      ".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario feeder_outage",
    events: [
      {
        event_type: "lamp_out",
        pole_id: "POLE-KNR-03",
        feeder_id: "FDR-KNR-01",
        latitude: 11.87435,
        longitude: 75.3706,
        voltage: 0.0,
        description: "Simulated lamp outage #1 on FDR-KNR-01 (POLE-KNR-03)",
      },
      {
        event_type: "lamp_out",
        pole_id: "POLE-KNR-04",
        feeder_id: "FDR-KNR-01",
        latitude: 11.87475,
        longitude: 75.3702,
        voltage: 0.0,
        description: "Simulated lamp outage #2 on FDR-KNR-01 (POLE-KNR-04)",
      },
      {
        event_type: "lamp_out",
        pole_id: "POLE-KNR-05",
        feeder_id: "FDR-KNR-01",
        latitude: 11.8752,
        longitude: 75.37065,
        voltage: 0.0,
        description: "Simulated lamp outage #3 on FDR-KNR-01 (POLE-KNR-05)",
      },
    ],
  },
];

interface SimulatorHubProps {
  onOpenDashboard: () => void;
}

export function SimulatorHub({ onOpenDashboard }: SimulatorHubProps) {
  const [runningId, setRunningId] = useState<string | null>(null);
  const [resultMessage, setResultMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  let sessionStaffKey: string | null = null;
  try {
    sessionStaffKey = sessionStorage.getItem(SESSION_STORAGE_KEY);
  } catch {
    sessionStaffKey = null;
  }

  const handleRunLive = async (scenario: ScenarioSpec) => {
    if (!sessionStaffKey) {
      setErrorMessage("Sign in via Staff Login first to run live telemetry scenarios.");
      return;
    }

    setRunningId(scenario.id);
    setResultMessage(null);
    setErrorMessage(null);

    try {
      let lastSummary = "";
      for (const event of scenario.events) {
        const response = await fetch(`${API_URL}/telemetry`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Staff-Key": sessionStaffKey,
          },
          body: JSON.stringify({
            ...event,
            timestamp: new Date().toISOString(),
          }),
        });
        if (!response.ok) {
          throw new Error(`Telemetry request failed (HTTP ${response.status}).`);
        }
        const body = (await response.json()) as {
          message?: string;
          priority?: string | null;
          is_duplicate?: boolean;
          report_count?: number;
        };
        lastSummary = body.message ?? "Event accepted.";
      }
      setResultMessage(
        `${scenario.title} complete (${scenario.events.length} event${scenario.events.length === 1 ? "" : "s"}): ${lastSummary}`,
      );
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Could not send simulated telemetry.",
      );
    } finally {
      setRunningId(null);
    }
  };

  return (
    <div className="dashboard-shell">
      <header className="dashboard-header">
        <div>
          <p className="hero__kicker">TELEMETRY SANDBOX • SIMULATED DATA</p>
          <h1 className="page-title">Simulator Hub</h1>
          <p className="page-subtitle">
            Run deterministic sensor scenarios against{" "}
            <span className="mono">POST /telemetry</span>. All generated tickets
            are clearly labelled as <span className="simulated-pill">Simulated</span>.
          </p>
        </div>

        <div className="dashboard-header__actions">
          <button
            type="button"
            className="btn btn--secondary btn--small"
            onClick={onOpenDashboard}
          >
            {sessionStaffKey ? "Open Live Map →" : "Staff Login →"}
          </button>
        </div>
      </header>

      <section className="card sim-cli-card" aria-label="PowerShell CLI usage">
        <p className="detail-description__label">Run All Scenarios (PowerShell)</p>
        <pre className="sim-code">
          {".\\venv\\Scripts\\python.exe simulator\\simulate.py --scenario all"}
        </pre>
        {!sessionStaffKey && (
          <p className="field__hint">
            To trigger scenarios straight from this page, unlock the dashboard
            with your staff key via <strong>Staff Login</strong>.
          </p>
        )}
      </section>

      {errorMessage && (
        <div className="error-banner" role="alert">
          {errorMessage}
        </div>
      )}

      {resultMessage && (
        <p className="inline-success" role="status" aria-live="polite">
          {resultMessage}
        </p>
      )}

      <div className="sim-grid">
        {SCENARIOS.map((scenario) => (
          <article key={scenario.id} className="card sim-card">
            <div className="sim-card__header">
              <h2 className="sim-card__title">{scenario.title}</h2>
              <span className="status-pill">{scenario.priorityNote}</span>
            </div>
            <p className="sim-card__summary">{scenario.summary}</p>
            <pre className="sim-code sim-code--compact">{scenario.command}</pre>
            <button
              type="button"
              className="btn btn--primary"
              disabled={!sessionStaffKey || runningId !== null}
              onClick={() => void handleRunLive(scenario)}
            >
              {runningId === scenario.id
                ? "Sending telemetry…"
                : sessionStaffKey
                  ? "Run Live Scenario"
                  : "Staff Login Required"}
            </button>
          </article>
        ))}
      </div>
    </div>
  );
}
