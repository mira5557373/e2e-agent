import { describe, it, expect, beforeEach } from "vitest";

describe("timelineStore", () => {
  beforeEach(async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().clear();
  });

  it("starts with default state", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    const state = useTimelineStore.getState();
    expect(state.activeTab).toBe("live");
    expect(state.subagentFilters.size).toBe(0);
    expect(state.levelFilters.size).toBe(0);
    expect(state.typeFilters.size).toBe(0);
    expect(state.expandedNodes.size).toBe(0);
  });

  it("setActiveTab changes the active tab", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().setActiveTab("diff");
    expect(useTimelineStore.getState().activeTab).toBe("diff");
  });

  it("toggleSubagent adds and removes subagent filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleSubagent("author");
    expect(useTimelineStore.getState().subagentFilters.has("author")).toBe(true);
    useTimelineStore.getState().toggleSubagent("author");
    expect(useTimelineStore.getState().subagentFilters.has("author")).toBe(false);
  });

  it("toggleLevel adds and removes level filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleLevel("error");
    expect(useTimelineStore.getState().levelFilters.has("error")).toBe(true);
    useTimelineStore.getState().toggleLevel("error");
    expect(useTimelineStore.getState().levelFilters.has("error")).toBe(false);
  });

  it("toggleType adds and removes type filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleType("FailureClassified");
    expect(useTimelineStore.getState().typeFilters.has("FailureClassified")).toBe(true);
    useTimelineStore.getState().toggleType("FailureClassified");
    expect(useTimelineStore.getState().typeFilters.has("FailureClassified")).toBe(false);
  });

  it("toggleExpanded adds and removes expanded node", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleExpanded("e1");
    expect(useTimelineStore.getState().expandedNodes.has("e1")).toBe(true);
    useTimelineStore.getState().toggleExpanded("e1");
    expect(useTimelineStore.getState().expandedNodes.has("e1")).toBe(false);
  });

  it("expandAll adds all provided IDs", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().expandAll(["e1", "e2", "e3"]);
    const expanded = useTimelineStore.getState().expandedNodes;
    expect(expanded.size).toBe(3);
    expect(expanded.has("e1")).toBe(true);
    expect(expanded.has("e3")).toBe(true);
  });

  it("collapseAll clears all expanded nodes", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().expandAll(["e1", "e2"]);
    useTimelineStore.getState().collapseAll();
    expect(useTimelineStore.getState().expandedNodes.size).toBe(0);
  });

  it("clear resets everything", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().setActiveTab("diff");
    useTimelineStore.getState().toggleSubagent("author");
    useTimelineStore.getState().toggleExpanded("e1");
    useTimelineStore.getState().clear();
    const state = useTimelineStore.getState();
    expect(state.activeTab).toBe("live");
    expect(state.subagentFilters.size).toBe(0);
    expect(state.expandedNodes.size).toBe(0);
  });
});
