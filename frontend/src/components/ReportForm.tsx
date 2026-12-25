import { useCallback, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import {
  submitReport,
  type ReportCreateResponse,
} from "../api/reports";
import {
  formatHazardType,
  formatStatus,
  type HazardType,
} from "../api/tickets";
import {
  DEFAULT_LOCATION,
  MAX_DESCRIPTION_LENGTH,
  type Coordinates,
} from "../config";
import { DangerWarningModal } from "./DangerWarningModal";
import { LocationPickerMap } from "./LocationPickerMap";
import { PhotoPicker } from "./PhotoPicker";
import { PriorityBadge } from "./PriorityBadge";
import { SafetyBanner } from "./SafetyBanner";

type SelectableHazardType = "" | Exclude<HazardType, "unknown">;

const HAZARD_OPTIONS: ReadonlyArray<{
  value: SelectableHazardType;
  label: string;
}> = [
  { value: "", label: "Not sure — let AI detect from photo" },
  { value: "snapped_wire", label: "Snapped Wire / Fallen Power Line" },
  { value: "fallen_pole", label: "Fallen / Broken Pole" },
  { value: "tree_on_line", label: "Tree on Power Line" },
  { value: "leaning_pole", label: "Leaning Pole" },
  { value: "lamp_out", label: "Streetlight Lamp Out" },
];

const CRITICAL_LINE_HAZARDS: ReadonlySet<SelectableHazardType> = new Set([
  "snapped_wire",
  "fallen_pole",
  "tree_on_line",
]);

const CRITICAL_FILENAME_RE = /(wire|line|fallen|snap)/i;

export function ReportForm() {
  const [hazardType, setHazardType] = useState<SelectableHazardType>("");
  const [showDangerWarning, setShowDangerWarning] = useState(false);
  const hasWarnedRef = useRef(false);
  const [image, setImage] = useState<File | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [location, setLocation] = useState<Coordinates>(DEFAULT_LOCATION);
  const [description, setDescription] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submittedReport, setSubmittedReport] =
    useState<ReportCreateResponse | null>(null);

  const triggerDangerWarningOnce = useCallback(() => {
    if (hasWarnedRef.current) {
      return;
    }
    hasWarnedRef.current = true;
    setShowDangerWarning(true);
  }, []);

  const handleDismissDangerWarning = useCallback(() => {
    setShowDangerWarning(false);
  }, []);

  const handleHazardChange = (event: ChangeEvent<HTMLSelectElement>) => {
    const nextValue = event.target.value as SelectableHazardType;
    setHazardType(nextValue);
    setSubmitError(null);
    if (CRITICAL_LINE_HAZARDS.has(nextValue)) {
      triggerDangerWarningOnce();
    } else if (!image || !CRITICAL_FILENAME_RE.test(image.name)) {
      hasWarnedRef.current = false;
    }
  };

  const handlePhotoSelect = useCallback(
    (selectedFile: File | null, error: string | null) => {
      setImage(selectedFile);
      setPhotoError(error);
      setSubmitError(null);
      if (
        selectedFile &&
        !error &&
        (CRITICAL_LINE_HAZARDS.has(hazardType) ||
          CRITICAL_FILENAME_RE.test(selectedFile.name))
      ) {
        triggerDangerWarningOnce();
      } else if (!selectedFile && !CRITICAL_LINE_HAZARDS.has(hazardType)) {
        hasWarnedRef.current = false;
      }
    },
    [hazardType, triggerDangerWarningOnce],
  );

  const handleLocationChange = useCallback((coords: Coordinates) => {
    setLocation(coords);
    setSubmitError(null);
  }, []);

  const handleReset = () => {
    setHazardType("");
    setShowDangerWarning(false);
    hasWarnedRef.current = false;
    setImage(null);
    setPhotoError(null);
    setDescription("");
    setSubmitError(null);
    setSubmittedReport(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitError(null);

    if (!image) {
      setPhotoError("Please attach a JPEG or PNG photo of the fault.");
      return;
    }

    setIsSubmitting(true);
    try {
      const result = await submitReport({
        image,
        latitude: location.latitude,
        longitude: location.longitude,
        description,
      });
      setSubmittedReport(result);
    } catch (error) {
      setSubmitError(
        error instanceof Error
          ? error.message
          : "Something went wrong while submitting the report.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  if (submittedReport) {
    const isMerged = Boolean(submittedReport.is_duplicate);
    return (
      <div className="page-shell">
        <header className="page-header">
          <h1 className="page-title">Report Streetlight / Pole Fault</h1>
        </header>

        <SafetyBanner />

        <section
          className="card success-card"
          role="status"
          aria-live="polite"
        >
          <p
            className={`success-card__badge ${isMerged ? "success-card__badge--merged" : ""}`}
          >
            {isMerged ? "Merged with Existing Ticket" : "Submitted"}
          </p>
          <h2 className="success-card__title">
            {isMerged ? "Added to existing active ticket" : "Report received"}
          </h2>
          <p className="success-card__text">
            {isMerged
              ? "A fault at this location is already being tracked. Your report has been added and counted to help KSEB prioritise it."
              : "Thank you. Your report has been logged for KSEB section staff review."}
          </p>

          <dl className="success-details">
            <div className="success-details__row">
              <dt>Ticket ID</dt>
              <dd className="mono">{submittedReport.ticket_id}</dd>
            </div>
            <div className="success-details__row">
              <dt>Detected Hazard</dt>
              <dd>{formatHazardType(submittedReport.hazard_type)}</dd>
            </div>
            <div className="success-details__row">
              <dt>Priority</dt>
              <dd>
                <PriorityBadge priority={submittedReport.priority} />
              </dd>
            </div>
            <div className="success-details__row">
              <dt>Status</dt>
              <dd>{formatStatus(submittedReport.status)}</dd>
            </div>
            {isMerged && (
              <div className="success-details__row">
                <dt>Reports Logged</dt>
                <dd>{submittedReport.report_count}</dd>
              </div>
            )}
          </dl>

          <button
            type="button"
            className="btn btn--primary"
            onClick={handleReset}
          >
            Submit another report
          </button>
        </section>
      </div>
    );
  }

  return (
    <div className="page-shell">
      <header className="page-header">
        <h1 className="page-title">Report Streetlight / Pole Fault</h1>
        <p className="page-subtitle">
          Help KSEB locate broken poles, fallen wires, or streetlight outages.
          No login required.
        </p>
      </header>

      <SafetyBanner />

      <form
        className="card report-form"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={isSubmitting}
      >
        <div className="field">
          <label className="field__label" htmlFor="fault-hazard-type">
            Suspected hazard type{" "}
            <span className="field__optional">(optional)</span>
          </label>
          <select
            id="fault-hazard-type"
            className="select"
            disabled={isSubmitting}
            value={hazardType}
            onChange={handleHazardChange}
          >
            {HAZARD_OPTIONS.map((option) => (
              <option key={option.value || "auto"} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <p className="field__hint">
            Used for instant safety warnings only. Final classification is
            confirmed during AI and staff triage.
          </p>
        </div>

        <PhotoPicker
          file={image}
          error={photoError}
          disabled={isSubmitting}
          onSelect={handlePhotoSelect}
        />

        <LocationPickerMap
          location={location}
          disabled={isSubmitting}
          onChange={handleLocationChange}
        />

        <div className="field">
          <label className="field__label" htmlFor="fault-description">
            Description <span className="field__optional">(optional)</span>
          </label>
          <textarea
            id="fault-description"
            className="textarea"
            rows={3}
            maxLength={MAX_DESCRIPTION_LENGTH}
            disabled={isSubmitting}
            placeholder="Add any helpful landmarks or details (e.g., pole near bus stop, lamp flickering)."
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
          <p className="field__hint field__counter">
            {description.length} / {MAX_DESCRIPTION_LENGTH} characters
          </p>
        </div>

        {submitError && (
          <div className="error-banner" role="alert">
            {submitError}
          </div>
        )}

        <button
          type="submit"
          className="btn btn--primary"
          disabled={isSubmitting}
        >
          {isSubmitting ? "Submitting report…" : "Submit report"}
        </button>
      </form>

      <DangerWarningModal
        isOpen={showDangerWarning}
        onDismiss={handleDismissDangerWarning}
      />
    </div>
  );
}
