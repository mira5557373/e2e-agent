import { useTimelineStore } from "../stores/timelineStore";

const SUBAGENTS = ["coordinator", "explorer", "author", "debugger"] as const;
const LEVELS = ["error", "warn", "info", "debug"] as const;

interface TimelineFiltersProps {
  parentEventIds: string[];
}

export function TimelineFilters({ parentEventIds }: TimelineFiltersProps) {
  const subagentFilters = useTimelineStore((s) => s.subagentFilters);
  const levelFilters = useTimelineStore((s) => s.levelFilters);
  const toggleSubagent = useTimelineStore((s) => s.toggleSubagent);
  const toggleLevel = useTimelineStore((s) => s.toggleLevel);
  const expandAll = useTimelineStore((s) => s.expandAll);
  const collapseAll = useTimelineStore((s) => s.collapseAll);

  return (
    <div className="flex flex-wrap items-center gap-2 border-b bg-gray-50 px-3 py-1.5 text-xs dark:border-gray-700 dark:bg-gray-800">
      {SUBAGENTS.map((sa) => (
        <button
          key={sa}
          onClick={() => toggleSubagent(sa)}
          aria-pressed={subagentFilters.has(sa)}
          className={`rounded px-2 py-0.5 ${
            subagentFilters.has(sa)
              ? "bg-blue-500 text-white"
              : "bg-gray-200 text-gray-700 dark:bg-gray-600 dark:text-gray-300"
          }`}
        >
          {sa}
        </button>
      ))}
      <span className="mx-1 text-gray-300 dark:text-gray-600">|</span>
      {LEVELS.map((lv) => (
        <button
          key={lv}
          onClick={() => toggleLevel(lv)}
          aria-pressed={levelFilters.has(lv)}
          className={`rounded px-2 py-0.5 ${
            levelFilters.has(lv)
              ? "bg-blue-500 text-white"
              : "bg-gray-200 text-gray-700 dark:bg-gray-600 dark:text-gray-300"
          }`}
        >
          {lv}
        </button>
      ))}
      <span className="mx-1 text-gray-300 dark:text-gray-600">|</span>
      <button
        onClick={() => expandAll(parentEventIds)}
        className="rounded bg-gray-200 px-2 py-0.5 text-gray-700 dark:bg-gray-600 dark:text-gray-300"
      >
        Expand all
      </button>
      <button
        onClick={() => collapseAll()}
        className="rounded bg-gray-200 px-2 py-0.5 text-gray-700 dark:bg-gray-600 dark:text-gray-300"
      >
        Collapse all
      </button>
    </div>
  );
}
