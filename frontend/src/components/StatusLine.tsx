import type { TypedJobEvent } from "../api/events";
import {
  isJobStarted,
  isJobCompleted,
  isJobFailed,
  isIndexReady,
  isFlowStarted,
  isFlowCompleted,
  isFlowAbandoned,
  isDraftStarted,
  isDraftCompleted,
  isDraftFailed,
  isTestRunStarted,
  isTestRunCompleted,
  isFailureClassified,
  isFilePatched,
  isRepairStarted,
  isBudgetWarning,
  isBudgetExhausted,
  isConfirmationRequired,
} from "../api/events";

interface StatusLineProps {
  events: TypedJobEvent[];
}

/** Derive a human-readable status string from the latest event. */
export function deriveStatus(events: TypedJobEvent[]): string {
  if (events.length === 0) return "Waiting for job to start...";

  const last = events[events.length - 1];

  if (isJobStarted(last)) return `Job started (${last.mode} mode)`;
  if (isIndexReady(last))
    return `Indexed ${last.framework} — ${last.routes} routes discovered`;
  if (isFlowStarted(last)) return `Processing flow: ${last.flow_title}`;
  if (isDraftStarted(last)) return "Drafting test spec...";
  if (isDraftCompleted(last)) return `Draft complete: ${last.path}`;
  if (isDraftFailed(last)) return `Draft failed: ${last.reason}`;
  if (isTestRunStarted(last)) return `Running ${last.spec_path}...`;
  if (isTestRunCompleted(last))
    return `Test ${last.status}: ${last.spec_path}`;
  if (isFailureClassified(last))
    return `Failure: ${last.top_kind} (${Math.round(last.top_confidence * 100)}% confidence)`;
  if (isFilePatched(last)) return `Patched: ${last.description}`;
  if (isFlowCompleted(last))
    return `Flow ${last.status} after ${last.iterations} iteration(s)`;
  if (isFlowAbandoned(last)) return `Flow abandoned: ${last.reason}`;
  if (isRepairStarted(last)) return `Repairing ${last.spec_path}`;
  if (isJobCompleted(last))
    return `Job completed — ${last.result_count} tests ($${last.total_usd})`;
  if (isJobFailed(last)) return `Job failed: ${last.reason}`;
  if (isBudgetWarning(last)) return "Budget warning — approaching limit";
  if (isBudgetExhausted(last)) return "Budget exhausted";
  if (isConfirmationRequired(last))
    return `Waiting for confirmation: ${last.prompt}`;

  // Unknown event type — just show the type field
  return last.type;
}

/** Determine the background colour class based on the last event. */
function deriveBackground(events: TypedJobEvent[]): string {
  if (events.length === 0) return "bg-gray-100 dark:bg-gray-800 dark:text-gray-300";

  const last = events[events.length - 1];
  const errorTypes = new Set([
    "JobFailed",
    "FlowAbandoned",
    "BudgetExhausted",
    "DraftFailed",
  ]);
  if (errorTypes.has(last.type))
    return "bg-red-100 text-red-900 dark:bg-red-900/30 dark:text-red-300";
  if (last.type === "JobCompleted")
    return "bg-green-100 text-green-900 dark:bg-green-900/30 dark:text-green-300";
  return "bg-gray-100 dark:bg-gray-800 dark:text-gray-300";
}

export function StatusLine({ events }: StatusLineProps) {
  const status = deriveStatus(events);
  const bg = deriveBackground(events);

  return (
    <div
      className={`px-3 py-1.5 text-sm font-medium ${bg}`}
      role="status"
      aria-live="polite"
    >
      {status}
    </div>
  );
}
