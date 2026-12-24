import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  TICKET_PRIORITIES,
  TICKET_STATUSES,
  TicketsApiError,
  fetchTickets,
  formatHazardType,
  formatStatus,
  patchTicket,
  type Priority,
  type TicketItem,
  type TicketStatus,
  type TicketUpdateInput,
} from "../api/tickets";
import { PriorityBadge } from "./PriorityBadge";
import { StaffTicketMap } from "./StaffTicketMap";
import { TicketDetailPanel } from "./TicketDetailPanel";

const SESSION_STORAGE_KEY = "kseb_staff_key";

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

export function StaffDashboard() {
  const [staffKey, setStaffKey] = useState<string | null>(() => getStoredKey());
  const [keyInput, setKeyInput] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isUnlocking, setIsUnlocking] = useState(false);

  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<TicketStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<Priority | "">("");
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const handleLock = useCallback((reason?: string) => {
    clearStoredKey();
    setStaffKey(null);
    setTickets([]);
    setSelectedTicketId(null);
    setLoadError(null);
    setAuthError(reason ?? null);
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
      } catch (error) {
        if (error instanceof TicketsApiError && error.statusCode === 401) {
          handleLock(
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
    [handleLock],
  );

  useEffect(() => {
    if (!staffKey) return;
    void loadTickets(staffKey, statusFilter, priorityFilter);
  }, [staffKey, statusFilter, priorityFilter, loadTickets]);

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
      setStoredKey(trimmedKey);
      setTickets(initialTickets);
      setSelectedTicketId(initialTickets[0]?.id ?? null);
      setKeyInput("");
      setStaffKey(trimmedKey);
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
      } catch (error) {
        if (error instanceof TicketsApiError && error.statusCode === 401) {
          handleLock(
            "Your staff key was rejected. Please re-enter X-Staff-Key.",
          );
        }
        throw error;
      }
    },
    [staffKey, handleLock],
  );

  const selectedTicket =
    tickets.find((item) => item.id === selectedTicketId) ?? null;

  if (!staffKey) {
    return (
      <div className="page-shell">
        <header className="page-header">
          <h1 className="page-title">KSEB Staff Dashboard</h1>
          <p className="page-subtitle">
            Enter your section staff key to review tickets and update priorities.
          </p>
        </header>

        <section className="card auth-card" aria-label="Staff access">
          <form className="auth-form" onSubmit={handleUnlock} noValidate>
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
          <h1 className="page-title">KSEB Staff Dashboard</h1>
          <p className="page-subtitle">
            {tickets.length} ticket{tickets.length === 1 ? "" : "s"} shown
          </p>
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
          <button
            type="button"
            className="btn btn--secondary btn--small"
            onClick={() => handleLock()}
          >
            Lock / Change Key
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
                        {formatHazardType(ticket.hazard_type)}
                      </p>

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
