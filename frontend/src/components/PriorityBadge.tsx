import type { Priority } from "../api/tickets";

export interface PriorityDisplay {
  label: string;
  shortLabel: string;
  color: string;
  borderColor: string;
  className: string;
}

export function getPriorityDisplay(priority: Priority | null): PriorityDisplay {
  switch (priority) {
    case "P1":
      return {
        label: "P1 — Critical",
        shortLabel: "P1",
        color: "#dc2626",
        borderColor: "#991b1b",
        className: "priority-badge--p1",
      };
    case "P2":
      return {
        label: "P2 — High",
        shortLabel: "P2",
        color: "#ea580c",
        borderColor: "#9a3412",
        className: "priority-badge--p2",
      };
    case "P3":
      return {
        label: "P3 — Standard",
        shortLabel: "P3",
        color: "#eab308",
        borderColor: "#854d0e",
        className: "priority-badge--p3",
      };
    case null:
      return {
        label: "Unassigned",
        shortLabel: "Unassigned",
        color: "#64748b",
        borderColor: "#334155",
        className: "priority-badge--none",
      };
  }
}

export function PriorityBadge({ priority }: { priority: Priority | null }) {
  const display = getPriorityDisplay(priority);
  return (
    <span className={`priority-badge ${display.className}`}>
      <span
        className="priority-badge__dot"
        aria-hidden="true"
        style={{
          backgroundColor: display.color,
          borderColor: display.borderColor,
        }}
      />
      <span>{display.label}</span>
    </span>
  );
}
