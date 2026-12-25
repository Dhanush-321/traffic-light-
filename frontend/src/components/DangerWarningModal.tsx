import { useEffect, useRef } from "react";

interface DangerWarningModalProps {
  isOpen: boolean;
  onDismiss: () => void;
}

const SAFETY_RULES = [
  "Assume every fallen or sagging wire is live and energized.",
  "Keep yourself and others at least 10 meters (33 feet) away.",
  "Do not touch the wire, pole, nearby fences, trees, or standing water.",
  "If in a vehicle touching a wire, stay inside and wait for help.",
] as const;

export function DangerWarningModal({
  isOpen,
  onDismiss,
}: DangerWarningModalProps) {
  const primaryActionRef = useRef<HTMLAnchorElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    previousFocusRef.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    primaryActionRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onDismiss();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previousFocusRef.current?.focus();
    };
  }, [isOpen, onDismiss]);

  if (!isOpen) {
    return null;
  }

  return (
    <div className="danger-modal-backdrop" role="presentation">
      <div
        className="danger-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="danger-warning-title"
        aria-describedby="danger-warning-rules"
      >
        <div className="danger-modal__header">
          <div className="danger-modal__icon" aria-hidden="true">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none">
              <path
                d="M12 3L2.2 20H21.8L12 3Z"
                stroke="#EF4444"
                strokeWidth="1.9"
                strokeLinejoin="round"
                fill="rgba(239, 68, 68, 0.16)"
              />
              <path
                d="M12 9V13.5"
                stroke="#FCA5A5"
                strokeWidth="2"
                strokeLinecap="round"
              />
              <circle cx="12" cy="17" r="1.15" fill="#FCA5A5" />
            </svg>
          </div>
          <span className="danger-modal__badge">P1 CRITICAL HAZARD ALERT</span>
        </div>

        <h2 id="danger-warning-title" className="danger-modal__title">
          DANGER: Stay Away From Fallen Power Lines
        </h2>

        <ul id="danger-warning-rules" className="danger-modal__list">
          {SAFETY_RULES.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>

        <div className="danger-modal__actions">
          <a
            ref={primaryActionRef}
            href="tel:1912"
            className="btn-danger-call"
          >
            Call KSEB Helpline (1912)
          </a>
          <button
            type="button"
            className="btn-danger-dismiss"
            onClick={onDismiss}
          >
            I Am Safe — Continue Report
          </button>
        </div>

        <p className="danger-modal__emergency">
          For life-threatening emergencies, call{" "}
          <a className="danger-modal__emergency-link" href="tel:112">
            112
          </a>{" "}
          immediately.
        </p>

        <p className="danger-modal__disclaimer">
          PoleWatch is an independent academic prototype and does not replace
          calling emergency services.
        </p>
      </div>
    </div>
  );
}
