import { useState } from "react";
import type { TypedJobEvent, CostUpdateEvent } from "../api/events";
import { isCostUpdate } from "../api/events";

interface CostTickerProps {
  events: TypedJobEvent[];
}

export function CostTicker({ events }: CostTickerProps) {
  const [showBreakdown, setShowBreakdown] = useState(false);
  const latest = events.findLast((e): e is CostUpdateEvent => isCostUpdate(e));

  if (!latest) return null;

  const entries = Object.entries(latest.breakdown);

  return (
    <span
      className="relative cursor-default text-sm font-medium text-gray-700 dark:text-gray-300"
      onMouseEnter={() => setShowBreakdown(true)}
      onMouseLeave={() => setShowBreakdown(false)}
    >
      ${latest.total_usd.toFixed(2)}
      {showBreakdown && entries.length > 0 && (
        <span
          role="tooltip"
          className="absolute left-0 top-full z-10 mt-1 rounded border bg-white p-2 shadow-md dark:border-gray-600 dark:bg-gray-700"
        >
          {entries.map(([name, data]) => (
            <span key={name} className="flex justify-between gap-4 text-xs">
              <span>{name}</span>
              <span>${data.usd.toFixed(2)}</span>
            </span>
          ))}
        </span>
      )}
    </span>
  );
}
