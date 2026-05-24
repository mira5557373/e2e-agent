import { create } from "zustand";

export type ActiveTab = "live" | "diff" | "artifacts" | "history";

interface TimelineStoreState {
  activeTab: ActiveTab;
  subagentFilters: Set<string>;
  levelFilters: Set<string>;
  typeFilters: Set<string>;
  expandedNodes: Set<string>;

  setActiveTab: (tab: ActiveTab) => void;
  toggleSubagent: (subagent: string) => void;
  toggleLevel: (level: string) => void;
  toggleType: (type: string) => void;
  toggleExpanded: (eventId: string) => void;
  expandAll: (eventIds: string[]) => void;
  collapseAll: () => void;
  clear: () => void;
}

function toggleInSet<T>(set: Set<T>, value: T): Set<T> {
  const next = new Set(set);
  if (next.has(value)) {
    next.delete(value);
  } else {
    next.add(value);
  }
  return next;
}

const INITIAL_STATE = {
  activeTab: "live" as ActiveTab,
  subagentFilters: new Set<string>(),
  levelFilters: new Set<string>(),
  typeFilters: new Set<string>(),
  expandedNodes: new Set<string>(),
};

export const useTimelineStore = create<TimelineStoreState>((set) => ({
  ...INITIAL_STATE,

  setActiveTab: (tab) => set({ activeTab: tab }),

  toggleSubagent: (subagent) =>
    set((s) => ({ subagentFilters: toggleInSet(s.subagentFilters, subagent) })),

  toggleLevel: (level) =>
    set((s) => ({ levelFilters: toggleInSet(s.levelFilters, level) })),

  toggleType: (type) =>
    set((s) => ({ typeFilters: toggleInSet(s.typeFilters, type) })),

  toggleExpanded: (eventId) =>
    set((s) => ({ expandedNodes: toggleInSet(s.expandedNodes, eventId) })),

  expandAll: (eventIds) => set({ expandedNodes: new Set(eventIds) }),

  collapseAll: () => set({ expandedNodes: new Set() }),

  clear: () =>
    set({
      activeTab: "live",
      subagentFilters: new Set(),
      levelFilters: new Set(),
      typeFilters: new Set(),
      expandedNodes: new Set(),
    }),
}));
