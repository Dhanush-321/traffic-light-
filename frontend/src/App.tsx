import { useEffect, useState } from "react";
import { fetchHealthStatus } from "./api/health";
import { ReportForm } from "./components/ReportForm";
import { StaffDashboard } from "./components/StaffDashboard";

type ActiveView = "report" | "dashboard";

export function App() {
  const [activeView, setActiveView] = useState<ActiveView>("report");
  const [mockAi, setMockAi] = useState(false);

  useEffect(() => {
    let active = true;
    void fetchHealthStatus().then((status) => {
      if (active && status) {
        setMockAi(Boolean(status.mock_ai));
      }
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="app-root">
      <header className="top-bar">
        <div className="top-bar__inner">
          <span className="top-bar__brand">KSEB Fault Alert</span>
          <nav className="top-nav" aria-label="Main navigation">
            <button
              type="button"
              className={`nav-tab ${activeView === "report" ? "nav-tab--active" : ""}`}
              aria-current={activeView === "report" ? "page" : undefined}
              onClick={() => setActiveView("report")}
            >
              Report a Fault
            </button>
            <button
              type="button"
              className={`nav-tab ${activeView === "dashboard" ? "nav-tab--active" : ""}`}
              aria-current={activeView === "dashboard" ? "page" : undefined}
              onClick={() => setActiveView("dashboard")}
            >
              Staff Dashboard
            </button>
          </nav>
        </div>
      </header>

      {mockAi && (
        <div className="mock-ai-banner" role="status" aria-live="polite">
          <strong>Mock AI Mode Active</strong> — AI triage is running in offline
          demo mode (no live Gemini API calls).
        </div>
      )}

      <main>
        {activeView === "report" ? <ReportForm /> : <StaffDashboard />}
      </main>
    </div>
  );
}

export default App;
