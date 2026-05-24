import type { FailureClassifiedEvent } from "../api/events";

const KIND_COLORS: Record<string, string> = {
  selector_not_found: "bg-red-100 text-red-800",
  selector_ambiguous: "bg-orange-100 text-orange-800",
  timing: "bg-yellow-100 text-yellow-800",
  network_failure: "bg-purple-100 text-purple-800",
  network_timeout: "bg-purple-100 text-purple-800",
  assertion_mismatch: "bg-blue-100 text-blue-800",
  compile_error: "bg-red-100 text-red-800",
  browser_crash: "bg-red-100 text-red-800",
  auth_invalid: "bg-orange-100 text-orange-800",
  timeout: "bg-yellow-100 text-yellow-800",
};

interface FailureCardProps {
  event: FailureClassifiedEvent;
}

export function FailureCard({ event }: FailureCardProps) {
  const badgeColor = KIND_COLORS[event.top_kind] ?? "bg-gray-100 text-gray-800";

  return (
    <div className="mt-1 rounded border border-red-200 bg-red-50 p-2 text-xs dark:border-red-800 dark:bg-red-900/30">
      <div className="flex items-center gap-2">
        <span className={`rounded px-1.5 py-0.5 font-medium ${badgeColor}`}>
          {event.top_kind}
        </span>
        <span className="text-gray-500 dark:text-gray-400">
          {Math.round(event.top_confidence * 100)}%
        </span>
      </div>
      {event.screenshot_url && (
        <img
          src={event.screenshot_url}
          alt="Failure screenshot"
          className="mt-1 h-20 rounded border object-cover"
        />
      )}
      {event.fix_summary && (
        <p className="mt-1 text-gray-600 dark:text-gray-400">{event.fix_summary}</p>
      )}
      {event.trace_url && (
        <a
          href={event.trace_url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-1 inline-block text-blue-600 underline dark:text-blue-400"
        >
          Open trace viewer
        </a>
      )}
    </div>
  );
}
