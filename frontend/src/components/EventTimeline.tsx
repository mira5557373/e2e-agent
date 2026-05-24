import { useCallback, useEffect, useMemo, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import type { TypedJobEvent } from "../api/events";
import { isFailureClassified } from "../api/events";
import { buildTimelineTree, flattenVisibleNodes } from "../lib/timeline-tree";
import type { TimelineNode } from "../lib/timeline-tree";
import { useTimelineStore } from "../stores/timelineStore";
import { FailureCard } from "./FailureCard";

function matchesFilters(
  ev: TypedJobEvent,
  subagentFilters: Set<string>,
  levelFilters: Set<string>,
): boolean {
  if (subagentFilters.size > 0 && !subagentFilters.has(ev.subagent as string)) {
    return false;
  }
  if (levelFilters.size > 0 && !levelFilters.has(ev.level)) {
    return false;
  }
  return true;
}

function filterVisibleNodes(
  nodes: TimelineNode[],
  subagentFilters: Set<string>,
  levelFilters: Set<string>,
): TimelineNode[] {
  if (subagentFilters.size === 0 && levelFilters.size === 0) return nodes;
  return nodes.filter((n) => matchesFilters(n.event, subagentFilters, levelFilters));
}

interface EventTimelineProps {
  events: TypedJobEvent[];
}

export function EventTimeline({ events }: EventTimelineProps) {
  const parentRef = useRef<HTMLDivElement>(null);
  const expandedNodes = useTimelineStore((s) => s.expandedNodes);
  const subagentFilters = useTimelineStore((s) => s.subagentFilters);
  const levelFilters = useTimelineStore((s) => s.levelFilters);
  const toggleExpanded = useTimelineStore((s) => s.toggleExpanded);

  const tree = useMemo(() => buildTimelineTree(events), [events]);
  const flatNodes = useMemo(
    () => flattenVisibleNodes(tree, expandedNodes),
    [tree, expandedNodes],
  );
  const visibleNodes = useMemo(
    () => filterVisibleNodes(flatNodes, subagentFilters, levelFilters),
    [flatNodes, subagentFilters, levelFilters],
  );

  const virtualizer = useVirtualizer({
    count: visibleNodes.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 36,
    overscan: 10,
  });

  const scrollToBottom = useCallback(() => {
    if (parentRef.current) {
      parentRef.current.scrollTop = parentRef.current.scrollHeight;
    }
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [events.length, scrollToBottom]);

  const handleItemKeyDown = useCallback(
    (e: React.KeyboardEvent, index: number, node: TimelineNode) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        const next = parentRef.current?.querySelector(
          `[data-index="${index + 1}"]`,
        ) as HTMLElement | null;
        next?.focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        const prev = parentRef.current?.querySelector(
          `[data-index="${index - 1}"]`,
        ) as HTMLElement | null;
        prev?.focus();
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (node.hasChildren) {
          toggleExpanded(node.event.event_id);
        }
      }
    },
    [toggleExpanded],
  );

  if (events.length === 0) {
    return <p className="p-3 text-sm text-gray-500">No events yet.</p>;
  }

  return (
    <div ref={parentRef} className="max-h-64 overflow-y-auto bg-white dark:bg-gray-900">
      <ul
        role="tree"
        aria-label="Event timeline"
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          position: "relative",
          width: "100%",
        }}
      >
        {virtualizer.getVirtualItems().map((vItem) => {
          const node = visibleNodes[vItem.index];
          const ev = node.event;
          return (
            <li
              key={ev.event_id}
              role="treeitem"
              tabIndex={0}
              aria-expanded={node.hasChildren ? expandedNodes.has(ev.event_id) : undefined}
              data-index={vItem.index}
              ref={virtualizer.measureElement}
              onKeyDown={(e) => handleItemKeyDown(e, vItem.index, node)}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                transform: `translateY(${vItem.start}px)`,
              }}
              className="border-b px-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-blue-400 dark:border-gray-700 dark:text-gray-300"
            >
              <div
                className="flex items-center gap-2"
                style={{ paddingLeft: `${node.depth * 20}px` }}
              >
                {node.hasChildren && (
                  <button
                    onClick={() => toggleExpanded(ev.event_id)}
                    aria-label={expandedNodes.has(ev.event_id) ? "collapse" : "expand"}
                    className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300"
                  >
                    {expandedNodes.has(ev.event_id) ? "▼" : "▶"}
                  </button>
                )}
                <span className="text-gray-400">#{ev.seq}</span>
                <span className="font-mono font-medium">{ev.type}</span>
                {ev.subagent && (
                  <span className="rounded bg-gray-100 px-1 text-gray-500 dark:bg-gray-700 dark:text-gray-400">
                    {ev.subagent}
                  </span>
                )}
              </div>
              {isFailureClassified(ev) && (
                <div style={{ paddingLeft: `${node.depth * 20}px` }}>
                  <FailureCard event={ev} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
