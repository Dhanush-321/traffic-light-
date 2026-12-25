import { useEffect, useState, type FormEvent } from "react";
import {
  TICKET_PRIORITIES,
  TICKET_STATUSES,
  formatHazardType,
  formatStatus,
  isFlaggedUnrelatedPhoto,
  type Priority,
  type TicketItem,
  type TicketStatus,
  type TicketUpdateInput,
} from "../api/tickets";
import { PriorityBadge } from "./PriorityBadge";

interface TicketDetailPanelProps {
  ticket: TicketItem | null;
  onSave: (ticketId: string, update: TicketUpdateInput) => Promise<void>;
}

function formatTimestamp(isoString: string): string {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toLocaleString();
}

export function TicketDetailPanel({
  ticket,
  onSave,
}: TicketDetailPanelProps) {
  const [statusValue, setStatusValue] = useState<TicketStatus>("needs_review");
  const [priorityValue, setPriorityValue] = useState<Priority | "">("");
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);
  const [photoStatus, setPhotoStatus] = useState<
    "idle" | "loading" | "loaded" | "error"
  >("idle");

  useEffect(() => {
    if (!ticket) return;
    setStatusValue(ticket.status);
    setPriorityValue(ticket.priority ?? "");
  }, [ticket?.id, ticket?.status, ticket?.priority]);

  useEffect(() => {
    setSaveError(null);
    setSaveSuccess(null);
  }, [ticket?.id]);

  useEffect(() => {
    if (!ticket?.image_signed_url) {
      setPhotoStatus("idle");
      return;
    }
    setPhotoStatus("loading");
  }, [ticket?.id, ticket?.image_signed_url]);

  if (!ticket) {
    return (
      <section className="card detail-panel" aria-label="Ticket details">
        <p className="empty-state__text">
          Select a ticket from the list or map to view details and update its
          status or priority.
        </p>
      </section>
    );
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaveError(null);
    setSaveSuccess(null);
    setIsSaving(true);

    try {
      await onSave(ticket.id, {
        status: statusValue,
        priority: priorityValue === "" ? null : priorityValue,
      });
      setSaveSuccess("Ticket updated.");
    } catch (error) {
      setSaveError(
        error instanceof Error
          ? error.message
          : "Could not save changes to this ticket.",
      );
    } finally {
      setIsSaving(false);
    }
  };

  const isFlaggedSpam = isFlaggedUnrelatedPhoto(ticket);

  return (
    <section className="card detail-panel" aria-label="Ticket details">
      <div className="detail-panel__header">
        <div>
          <h2 className="detail-panel__title">
            {formatHazardType(ticket.hazard_type)}
          </h2>
          <p className="detail-panel__id mono">{ticket.id}</p>
        </div>
        <div className="detail-panel__badges">
          {ticket.source === "simulator" && (
            <span className="simulated-pill">Simulated</span>
          )}
          <PriorityBadge priority={ticket.priority} />
        </div>
      </div>

      {isFlaggedSpam && (
        <div className="spam-review-notice" role="note">
          <span className="spam-pill">Possible Spam / Unrelated Photo</span>
          <p className="spam-review-notice__text">
            AI flagged this submission as potentially unrelated to an electrical
            hazard. Staff review required before closing.
          </p>
        </div>
      )}

      <div className="detail-photo">
        {ticket.image_signed_url ? (
          <>
            {photoStatus === "loading" && (
              <p className="detail-photo__placeholder" role="status">
                Loading photo…
              </p>
            )}
            {photoStatus === "error" ? (
              <p className="detail-photo__placeholder" role="alert">
                Photo could not be loaded.
              </p>
            ) : (
              <img
                className="detail-photo__img"
                src={ticket.image_signed_url}
                alt="Uploaded fault photo"
                hidden={photoStatus === "loading"}
                onLoad={() => setPhotoStatus("loaded")}
                onError={() => setPhotoStatus("error")}
              />
            )}
            <a
              className="detail-photo__link"
              href={ticket.image_signed_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open full image
            </a>
          </>
        ) : (
          <p className="detail-photo__placeholder">No photo available</p>
        )}
      </div>

      {ticket.description && (
        <div className="detail-description">
          <p className="detail-description__label">Description</p>
          <p className="detail-description__text">{ticket.description}</p>
        </div>
      )}

      {ticket.source === "simulator" ? (
        <div
          className="ai-triage-box ai-triage-box--simulated"
          aria-label="Simulated telemetry summary"
        >
          <div className="ai-triage-box__header">
            <p className="detail-description__label">Simulated Telemetry</p>
            <span className="simulated-pill">Simulated</span>
          </div>
          <p className="ai-triage-box__note">
            Simulated sensor event — not a live field reading.
          </p>
          {ticket.ai_result && (
            <dl className="ai-triage-grid">
              {ticket.ai_result.event_type && (
                <div className="detail-grid__item">
                  <dt>Event</dt>
                  <dd className="mono">{ticket.ai_result.event_type}</dd>
                </div>
              )}
              {ticket.ai_result.pole_id && (
                <div className="detail-grid__item">
                  <dt>Pole ID</dt>
                  <dd className="mono">{ticket.ai_result.pole_id}</dd>
                </div>
              )}
              {typeof ticket.ai_result.voltage === "number" && (
                <div className="detail-grid__item">
                  <dt>Voltage</dt>
                  <dd>{ticket.ai_result.voltage.toFixed(1)} V</dd>
                </div>
              )}
              {typeof ticket.ai_result.tilt_degrees === "number" && (
                <div className="detail-grid__item">
                  <dt>Tilt</dt>
                  <dd>{ticket.ai_result.tilt_degrees.toFixed(1)}°</dd>
                </div>
              )}
            </dl>
          )}
        </div>
      ) : (
        <div className="ai-triage-box" aria-label="AI triage summary">
          <div className="ai-triage-box__header">
            <p className="detail-description__label">AI Triage</p>
            {ticket.ai_result?.mock && (
              <span className="mock-pill">Mock AI</span>
            )}
          </div>

          {!ticket.ai_result ? (
            <p className="ai-triage-box__note">Not triaged by AI.</p>
          ) : ticket.ai_result.error ? (
            <p className="ai-triage-box__note">
              AI triage unavailable — routed for manual review.
            </p>
          ) : (
            <dl className="ai-triage-grid">
              <div className="detail-grid__item">
                <dt>Validity</dt>
                <dd>
                  {ticket.ai_result.is_valid
                    ? "Valid fault photo"
                    : "Flagged as invalid"}
                </dd>
              </div>
              <div className="detail-grid__item">
                <dt>Confidence</dt>
                <dd>
                  {typeof ticket.ai_result.confidence === "number"
                    ? `${Math.round(ticket.ai_result.confidence * 100)}%${ticket.ai_result.confidence < 0.6 ? " (Low — review needed)" : ""}`
                    : "Unknown"}
                </dd>
              </div>
            </dl>
          )}
        </div>
      )}

      <dl className="detail-grid">
        <div className="detail-grid__item">
          <dt>Status</dt>
          <dd>{formatStatus(ticket.status)}</dd>
        </div>
        <div className="detail-grid__item">
          <dt>Reports</dt>
          <dd>
            <span
              className={`report-count-badge ${ticket.report_count > 1 ? "report-count-badge--merged" : ""}`}
            >
              {ticket.report_count} report
              {ticket.report_count === 1 ? "" : "s"}
              {ticket.report_count > 1 ? " · Merged" : ""}
            </span>
          </dd>
        </div>
        <div className="detail-grid__item">
          <dt>Coordinates</dt>
          <dd className="coords-readout">
            {ticket.latitude.toFixed(6)}, {ticket.longitude.toFixed(6)}
          </dd>
        </div>
        <div className="detail-grid__item">
          <dt>Feeder</dt>
          <dd>{ticket.feeder_id ?? "Unassigned"}</dd>
        </div>
        <div className="detail-grid__item">
          <dt>Created</dt>
          <dd>{formatTimestamp(ticket.created_at)}</dd>
        </div>
        <div className="detail-grid__item">
          <dt>Updated</dt>
          <dd>{formatTimestamp(ticket.updated_at)}</dd>
        </div>
      </dl>

      <form className="update-form" onSubmit={handleSubmit}>
        <h3 className="update-form__title">Update Ticket</h3>

        <div className="update-form__row">
          <div className="field">
            <label className="field__label" htmlFor="ticket-status-select">
              Status
            </label>
            <select
              id="ticket-status-select"
              className="select"
              value={statusValue}
              disabled={isSaving}
              onChange={(event) => {
                setStatusValue(event.target.value as TicketStatus);
                setSaveSuccess(null);
              }}
            >
              {TICKET_STATUSES.map((statusOption) => (
                <option key={statusOption} value={statusOption}>
                  {formatStatus(statusOption)}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label className="field__label" htmlFor="ticket-priority-select">
              Priority override
            </label>
            <select
              id="ticket-priority-select"
              className="select"
              value={priorityValue}
              disabled={isSaving}
              onChange={(event) => {
                setPriorityValue(event.target.value as Priority | "");
                setSaveSuccess(null);
              }}
            >
              <option value="">Unassigned (none)</option>
              {TICKET_PRIORITIES.map((priorityOption) => (
                <option key={priorityOption} value={priorityOption}>
                  {priorityOption}
                </option>
              ))}
            </select>
          </div>
        </div>

        {saveError && (
          <div className="error-banner" role="alert">
            {saveError}
          </div>
        )}

        {saveSuccess && (
          <p className="inline-success" role="status" aria-live="polite">
            {saveSuccess}
          </p>
        )}

        <button
          type="submit"
          className="btn btn--primary"
          disabled={isSaving}
        >
          {isSaving ? "Saving…" : "Save changes"}
        </button>
      </form>
    </section>
  );
}
