import { useState } from "react";
import { ReportForm } from "./components/ReportForm";
import { StaffDashboard } from "./components/StaffDashboard";

type ActiveView = "report" | "dashboard";

export function App() {
  const [activeView, setActiveView] = useState<ActiveView>("report");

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

      <main>
        {activeView === "report" ? <ReportForm /> : <StaffDashboard />}
      </main>
    </div>
  );
}

export default App;
