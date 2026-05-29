// Maps a status string to a uniform, semantic badge across the app.
const LABELS: Record<string, string> = {
  compliant: "Compliant",
  flagged: "Flagged",
  rejected: "Rejected",
  needs_info: "Needs info",
  reviewed: "Reviewed",
  processing: "Processing",
};

const VARIANT: Record<string, string> = {
  compliant: "badge-compliant",
  flagged: "badge-flagged",
  rejected: "badge-rejected",
  needs_info: "badge-needs_info",
  reviewed: "badge-compliant",
  processing: "badge-info",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge badge-dot ${VARIANT[status] ?? "badge-neutral"}`}>
      {LABELS[status] ?? status}
    </span>
  );
}
