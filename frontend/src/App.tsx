import { useEffect, useState } from "react";
import { fetchHealthStatus } from "./api/health";
import { HeroLanding, type AppView } from "./components/HeroLanding";
import { ReportForm } from "./components/ReportForm";
import { SimulatorHub } from "./components/SimulatorHub";
import { StaffDashboard } from "./components/StaffDashboard";

function PoleWatchLogo() {
  return (
    <svg
      className="brand-logo"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M12 2.5V21.5M5.5 7H18.5M7.5 11.5H16.5M8.5 21.5H15.5"
        stroke="#38BDF8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <circle cx="6.5" cy="5.5" r="1.3" fill="#7DD3FC" />
      <circle cx="17.5" cy="5.5" r="1.3" fill="#7DD3FC" />
      <path
        d="M13.5 13L10.5 17H13L10.8 20.5"
        stroke="#2F81F7"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function App() {
  const [activeView, setActiveView] = useState<AppView>("home");
  const [dashboardFocus, setDashboardFocus] = useState<"map" | "clusters">(
    "map",
  );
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

  const openDashboard = (focus: "map" | "clusters") => {
    setDashboardFocus(focus);
    setActiveView("dashboard");
  };

  return (
    <div className="app-root">
      <div className="academic-microbar" role="note">
        ACADEMIC RESEARCH PROTOTYPE • NOT OFFICIALLY AFFILIATED WITH KSEB
      </div>

      <header className="top-bar">
        <div className="top-bar__inner">
          <button
            type="button"
            className="brand-button"
            onClick={() => setActiveView("home")}
          >
            <PoleWatchLogo />
            <span className="brand-wordmark">POLEWATCH</span>
          </button>

          <nav className="top-nav" aria-label="Main navigation">
            <button
              type="button"
              className={`nav-link ${activeView === "report" ? "nav-link--active" : ""}`}
              aria-current={activeView === "report" ? "page" : undefined}
              onClick={() => setActiveView("report")}
            >
              Report Hazard
            </button>
            <button
              type="button"
              className={`nav-link ${activeView === "dashboard" && dashboardFocus === "map" ? "nav-link--active" : ""}`}
              aria-current={
                activeView === "dashboard" && dashboardFocus === "map"
                  ? "page"
                  : undefined
              }
              onClick={() => openDashboard("map")}
            >
              Live Map
            </button>
            <button
              type="button"
              className={`nav-link ${activeView === "dashboard" && dashboardFocus === "clusters" ? "nav-link--active" : ""}`}
              aria-current={
                activeView === "dashboard" && dashboardFocus === "clusters"
                  ? "page"
                  : undefined
              }
              onClick={() => openDashboard("clusters")}
            >
              Outage Clusters
            </button>
            <button
              type="button"
              className={`nav-link ${activeView === "simulator" ? "nav-link--active" : ""}`}
              aria-current={activeView === "simulator" ? "page" : undefined}
              onClick={() => setActiveView("simulator")}
            >
              Simulator Hub
            </button>
          </nav>

          <button
            type="button"
            className="btn-staff-login"
            onClick={() => openDashboard("map")}
          >
            Staff Login
          </button>
        </div>
      </header>

      {mockAi && (
        <div className="mock-ai-banner" role="status" aria-live="polite">
          <strong>Mock AI Mode Active</strong> — AI triage is running in offline
          demo mode (no live Gemini API calls).
        </div>
      )}

      <main className="app-main">
        {activeView === "home" && <HeroLanding onNavigate={setActiveView} />}
        {activeView === "report" && <ReportForm />}
        {activeView === "dashboard" && (
          <StaffDashboard focusSection={dashboardFocus} />
        )}
        {activeView === "simulator" && (
          <SimulatorHub onOpenDashboard={() => openDashboard("map")} />
        )}
      </main>

      <footer className="site-footer">
        <div className="site-footer__inner">
          <p className="site-footer__title">
            POLEWATCH • Independent B.Tech CSE Academic Prototype
          </p>
          <p className="site-footer__text">
            Built solely as a college research prototype to assist electrical
            hazard field triage. Not an official KSEB website, portal, or
            government service. For electrical emergencies, stay away from
            fallen lines and call <strong>1912</strong>.
          </p>
        </div>
      </footer>
    </div>
  );
}

export default App;
