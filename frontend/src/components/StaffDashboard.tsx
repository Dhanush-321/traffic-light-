import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { fetchClusters, type OutageClusterItem } from "../api/clusters";
import {
  TICKET_PRIORITIES,
  TICKET_STATUSES,
  TicketsApiError,
  fetchTickets,
  formatHazardType,
  formatStatus,
  isFlaggedUnrelatedPhoto,
  patchTicket,
  type Priority,
  type TicketItem,
  type TicketStatus,
  type TicketUpdateInput,
} from "../api/tickets";
import { PriorityBadge } from "./PriorityBadge";
import { StaffTicketMap, type MapFocusTarget } from "./StaffTicketMap";
import { TicketDetailPanel } from "./TicketDetailPanel";

const SESSION_STORAGE_KEY = "kseb_staff_key";
const SESSION_USERNAME_KEY = "kseb_staff_username";
const DEFAULT_OPERATOR_NAME = "Operator";

function formatShortTimestamp(isoString: string): string {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getStoredKey(): string | null {
  try {
    return sessionStorage.getItem(SESSION_STORAGE_KEY);
  } catch {
    return null;
  }
}

function setStoredKey(key: string): void {
  try {
    sessionStorage.setItem(SESSION_STORAGE_KEY, key);
  } catch {
    // Ignore storage quota/privacy restrictions; key stays in React state.
  }
}

function clearStoredKey(): void {
  try {
    sessionStorage.removeItem(SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage restrictions.
  }
}

function getStoredUsername(): string | null {
  try {
    const value = sessionStorage.getItem(SESSION_USERNAME_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

function setStoredUsername(username: string): void {
  try {
    sessionStorage.setItem(SESSION_USERNAME_KEY, username);
  } catch {
    // Ignore storage restrictions; username stays in React state.
  }
}

function clearStoredUsername(): void {
  try {
    sessionStorage.removeItem(SESSION_USERNAME_KEY);
  } catch {
    // Ignore storage restrictions.
  }
}

interface StaffDashboardProps {
  focusSection?: "map" | "clusters";
  onAuthChange?: (signedIn: boolean) => void;
}

export function StaffDashboard({
  focusSection = "map",
  onAuthChange,
}: StaffDashboardProps) {
  const alertsRef = useRef<HTMLElement | null>(null);
  const [staffKey, setStaffKey] = useState<string | null>(() => getStoredKey());
  const [staffUsername, setStaffUsername] = useState<string>(
    () => getStoredUsername() ?? DEFAULT_OPERATOR_NAME,
  );
  const [usernameInput, setUsernameInput] = useState("");
  const [keyInput, setKeyInput] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isUnlocking, setIsUnlocking] = useState(false);

  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [clusters, setClusters] = useState<OutageClusterItem[]>([]);
  const [focusedClusterFeederId, setFocusedClusterFeederId] = useState<
    string | null
  >(null);
  const [mapFocusTarget, setMapFocusTarget] = useState<MapFocusTarget | null>(
    null,
  );
  const [statusFilter, setStatusFilter] = useState<TicketStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<Priority | "">("");
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const handleLogout = useCallback(
    (reason?: string) => {
      clearStoredKey();
      clearStoredUsername();
      setStaffKey(null);
      setStaffUsername(DEFAULT_OPERATOR_NAME);
      setUsernameInput("");
      setKeyInput("");
      setShowKey(false);
      setTickets([]);
      setClusters([]);
      setFocusedClusterFeederId(null);
      setMapFocusTarget(null);
      setSelectedTicketId(null);
      setStatusFilter("");
      setPriorityFilter("");
      setLoadError(null);
      setAuthError(reason ?? null);
      onAuthChange?.(false);
    },
    [onAuthChange],
  );

  const loadClusters = useCallback(async (activeKey: string) => {
    try {
      const clusterData = await fetchClusters(activeKey);
      setClusters(clusterData);
      setFocusedClusterFeederId((current) =>
        current && clusterData.some((c) => c.feeder_id === current)
          ? current
          : null,
      );
    } catch (error) {
      if (error instanceof TicketsApiError && error.statusCode === 401) {
        return;
      }
      setClusters([]);
    }
  }, []);

  const loadTickets = useCallback(
    async (
      activeKey: string,
      status: TicketStatus | "",
      priority: Priority | "",
    ) => {
      setIsLoading(true);
      setLoadError(null);
      try {
        const data = await fetchTickets(activeKey, { status, priority });
        setTickets(data);
        setSelectedTicketId((currentId) => {
          if (currentId && data.some((t) => t.id === currentId)) {
            return currentId;
          }
          return data[0]?.id ?? null;
        });
        void loadClusters(activeKey);
      } catch (error) {
        if (error instanceof TicketsApiError && error.statusCode === 401) {
          handleLogout(
            "Invalid staff key. Please check your X-Staff-Key and try again.",
          );
          return;
        }
        setLoadError(
          error instanceof Error
            ? error.message
            : "Could not load tickets. Please try again.",
        );
      } finally {
        setIsLoading(false);
      }
    },
    [handleLogout, loadClusters],
  );

  useEffect(() => {
    if (!staffKey) return;
    void loadTickets(staffKey, statusFilter, priorityFilter);
  }, [staffKey, statusFilter, priorityFilter, loadTickets]);

  useEffect(() => {
    if (focusSection === "clusters" && clusters.length > 0) {
      alertsRef.current?.scrollIntoView?.({
        behavior: "smooth",
        block: "nearest",
      });
    }
  }, [focusSection, clusters.length]);

  const handleUnlock = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedKey = keyInput.trim();
    if (!trimmedKey) {
      setAuthError("Please enter the staff key.");
      return;
    }

    setAuthError(null);
    setIsUnlocking(true);
    try {
      const initialTickets = await fetchTickets(trimmedKey, {
        status: statusFilter,
        priority: priorityFilter,
      });
      const resolvedUsername = usernameInput.trim() || DEFAULT_OPERATOR_NAME;
      setStoredKey(trimmedKey);
      setStoredUsername(resolvedUsername);
      setStaffUsername(resolvedUsername);
      setUsernameInput("");
      setTickets(initialTickets);
      setSelectedTicketId(initialTickets[0]?.id ?? null);
      setKeyInput("");
      setStaffKey(trimmedKey);
      onAuthChange?.(true);
    } catch (error) {
      if (error instanceof TicketsApiError && error.statusCode === 401) {
        setAuthError(
          "Invalid staff key. Please check your X-Staff-Key and try again.",
        );
      } else {
        setAuthError(
          error instanceof Error
            ? error.message
            : "Could not unlock dashboard. Please try again.",
        );
      }
    } finally {
      setIsUnlocking(false);
    }
  };

  const handleSaveTicket = useCallback(
    async (ticketId: string, update: TicketUpdateInput) => {
      if (!staffKey) return;
      try {
        const updated = await patchTicket(staffKey, ticketId, update);
        setTickets((prev) =>
          prev.map((item) => (item.id === updated.id ? updated : item)),
        );
        void loadClusters(staffKey);
      } catch (error) {
        if (error instanceof TicketsApiError && error.statusCode === 401) {
          handleLogout(
            "Your staff key was rejected. Please re-enter X-Staff-Key.",
          );
        }
        throw error;
      }
    },
    [staffKey, handleLogout, loadClusters],
  );

  const handleFocusCluster = useCallback(
    (cluster: OutageClusterItem) => {
      setFocusedClusterFeederId(cluster.feeder_id);
      setMapFocusTarget({
        latitude: cluster.center_latitude,
        longitude: cluster.center_longitude,
        zoom: 16,
        key: Date.now(),
      });
      if (cluster.ticket_ids.length > 0) {
        const match = tickets.find((t) => cluster.ticket_ids.includes(t.id));
        if (match) {
          setSelectedTicketId(match.id);
        }
      }
    },
    [tickets],
  );

  const focusedCluster =
    clusters.find((c) => c.feeder_id === focusedClusterFeederId) ?? null;
  const highlightedTicketIds = focusedCluster?.ticket_ids ?? [];

  const selectedTicket =
    tickets.find((item) => item.id === selectedTicketId) ?? null;

  if (!staffKey) {
    return (
      <div className="page-shell">
        <header className="page-header">
          <h1 className="page-title">Operations Dashboard</h1>
          <p className="page-subtitle">
            Enter your section staff key to review tickets and update priorities.
          </p>
        </header>

        <section className="card auth-card" aria-label="Staff access">
          <form className="auth-form" onSubmit={handleUnlock} noValidate>
            <div className="field">
              <label className="field__label" htmlFor="staff-username-input">
                Username <span className="field__optional">(display only)</span>
              </label>
              <input
                id="staff-username-input"
                className="text-input"
                type="text"
                autoComplete="username"
                placeholder="Enter any operator username"
                value={usernameInput}
                disabled={isUnlocking}
                onChange={(event) => {
                  setUsernameInput(event.target.value);
                  setAuthError(null);
                }}
              />
            </div>

            <div className="field">
              <label className="field__label" htmlFor="staff-key-input">
                Staff Key (X-Staff-Key)
              </label>
              <div className="key-input-row">
                <input
                  id="staff-key-input"
                  className="text-input"
                  type={showKey ? "text" : "password"}
                  autoComplete="off"
                  placeholder="Enter staff key"
                  value={keyInput}
                  disabled={isUnlocking}
                  onChange={(event) => {
                    setKeyInput(event.target.value);
                    setAuthError(null);
                  }}
                />
                <button
                  type="button"
                  className="btn btn--secondary btn--small"
                  onClick={() => setShowKey((prev) => !prev)}
                >
                  {showKey ? "Hide" : "Show"}
                </button>
              </div>
              <p className="field__hint">
                Stored only for this browser tab session (never hardcoded).
              </p>
            </div>

            {authError && (
              <div className="error-banner" role="alert">
                {authError}
              </div>
            )}

            <button
              type="submit"
              className="btn btn--primary"
              disabled={isUnlocking}
            >
              {isUnlocking ? "Verifying…" : "Unlock Dashboard"}
            </button>
          </form>
        </section>
      </div>
    );
  }

  return (
    <div className="dashboard-shell">
      <header className="dashboard-header">
        <div>
          <h1 className="page-title">Operations Dashboard</h1>
          <div className="dashboard-header__meta">
            <p className="page-subtitle">
              {tickets.length} ticket{tickets.length === 1 ? "" : "s"} shown
            </p>
            <span className="operator-pill">
              Signed in as <strong>{staffUsername}</strong>
            </span>
            <button
              type="button"
              className="btn-logout"
              onClick={() => handleLogout()}
            >
              Log Out
            </button>
          </div>
        </div>

        <div className="dashboard-header__actions">
          <button
            type="button"
            className="btn btn--secondary btn--small"
            disabled={isLoading}
            onClick={() =>
              void loadTickets(staffKey, statusFilter, priorityFilter)
            }
          >
            {isLoading ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </header>

      <section className="card filter-bar" aria-label="Ticket filters">
        <div className="field">
          <label className="field__label" htmlFor="filter-status">
            Status
          </label>
          <select
            id="filter-status"
            className="select"
            value={statusFilter}
            onChange={(event) =>
              setStatusFilter(event.target.value as TicketStatus | "")
            }
          >
            <option value="">All statuses</option>
            {TICKET_STATUSES.map((statusOption) => (
              <option key={statusOption} value={statusOption}>
                {formatStatus(statusOption)}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label className="field__label" htmlFor="filter-priority">
            Priority
          </label>
          <select
            id="filter-priority"
            className="select"
            value={priorityFilter}
            onChange={(event) =>
              setPriorityFilter(event.target.value as Priority | "")
            }
          >
            <option value="">All priorities</option>
            {TICKET_PRIORITIES.map((priorityOption) => (
              <option key={priorityOption} value={priorityOption}>
                {priorityOption}
              </option>
            ))}
          </select>
        </div>
      </section>

      {loadError && (
        <div className="error-banner" role="alert">
          {loadError}
        </div>
      )}

      {clusters.length > 0 && (
        <section
          ref={alertsRef}
          className="card cluster-alerts"
          role="region"
          aria-label="Outage cluster alerts"
        >
          <div className="cluster-alerts__header">
            <h2 className="cluster-alerts__title">
              Outage Cluster Alerts ({clusters.length})
            </h2>
            <PriorityBadge priority="P2" />
          </div>
          <p className="cluster-alerts__subtitle">
            3 or more active lamp outages detected on the same feeder within 30
            minutes. Click an alert to focus the map.
          </p>
          <ul className="cluster-alert-list">
            {clusters.map((cluster) => {
              const isFocused = cluster.feeder_id === focusedClusterFeederId;
              return (
                <li key={cluster.feeder_id}>
                  <button
                    type="button"
                    className={`cluster-alert-card ${isFocused ? "cluster-alert-card--active" : ""}`}
                    aria-pressed={isFocused}
                    onClick={() => handleFocusCluster(cluster)}
                  >
                    <div className="cluster-alert-card__top">
                      <span className="cluster-alert-card__feeder">
                        {cluster.feeder_name}{" "}
                        <span className="mono">({cluster.feeder_id})</span>
                      </span>
                      <PriorityBadge priority={cluster.priority} />
                    </div>
                    <p className="cluster-alert-card__meta">
                      <span>
                        {cluster.ticket_count} active lamp_out tickets
                      </span>
                      <span>Focus on map</span>
                    </p>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {isLoading && tickets.length === 0 ? (
        <section className="card empty-state" role="status" aria-live="polite">
          <p className="empty-state__text">Loading tickets…</p>
        </section>
      ) : tickets.length === 0 ? (
        <>
          <StaffTicketMap
            tickets={[]}
            selectedTicketId={null}
            onSelectTicket={setSelectedTicketId}
            focusTarget={mapFocusTarget}
          />
          <section className="card empty-state" role="status" aria-live="polite">
            <p className="empty-state__text">
              No tickets match the current filters.
            </p>
          </section>
        </>
      ) : (
        <div className="dashboard-grid">
          <div className="dashboard-grid__main">
            <StaffTicketMap
              tickets={tickets}
              selectedTicketId={selectedTicketId}
              onSelectTicket={setSelectedTicketId}
              focusTarget={mapFocusTarget}
              highlightedTicketIds={highlightedTicketIds}
            />

            <TicketDetailPanel
              ticket={selectedTicket}
              onSave={handleSaveTicket}
            />
          </div>

          <section className="card ticket-list-card" aria-label="Ticket list">
            <h2 className="ticket-list-card__title">Tickets</h2>
            <ul className="ticket-list">
              {tickets.map((ticket) => {
                const isSelected = ticket.id === selectedTicketId;
                return (
                  <li key={ticket.id}>
                    <button
                      type="button"
                      className={`ticket-card ${isSelected ? "ticket-card--selected" : ""}`}
                      aria-pressed={isSelected}
                      onClick={() => setSelectedTicketId(ticket.id)}
                    >
                      <div className="ticket-card__top">
                        <PriorityBadge priority={ticket.priority} />
                        <span className="status-pill">
                          {formatStatus(ticket.status)}
                        </span>
                      </div>

                      <p className="ticket-card__hazard">
                        <span>{formatHazardType(ticket.hazard_type)}</span>
                        {ticket.source === "simulator" && (
                          <span className="simulated-pill">Simulated</span>
                        )}
                      </p>

                      {isFlaggedUnrelatedPhoto(ticket) && (
                        <div className="ticket-card__flags">
                          <span className="spam-pill">
                            Possible Spam / Unrelated Photo
                          </span>
                        </div>
                      )}

                      <p className="ticket-card__meta">
                        <span className="mono">
                          {ticket.id.slice(0, 8)}
                        </span>
                        <span
                          className={`report-count-badge ${ticket.report_count > 1 ? "report-count-badge--merged" : ""}`}
                        >
                          {ticket.report_count} report
                          {ticket.report_count === 1 ? "" : "s"}
                          {ticket.report_count > 1 ? " · Merged" : ""}
                        </span>
                      </p>

                      <p className="ticket-card__meta coords-readout">
                        <span>
                          {ticket.latitude.toFixed(5)},{" "}
                          {ticket.longitude.toFixed(5)}
                        </span>
                        <span>{formatShortTimestamp(ticket.created_at)}</span>
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
