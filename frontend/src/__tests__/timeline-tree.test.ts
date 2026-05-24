import { describe, it, expect } from "vitest";
import type { TypedJobEvent } from "../api/events";
import { buildTimelineTree, flattenVisibleNodes, collectAllParentIds } from "../lib/timeline-tree";

const BASE = {
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, type: string, parentId: string | null = null): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq: parseInt(id.replace("e", "")),
    parent_event_id: parentId,
    type,
  } as TypedJobEvent;
}

describe("buildTimelineTree", () => {
  it("returns empty array for no events", () => {
    expect(buildTimelineTree([])).toEqual([]);
  });

  it("creates flat roots when no parent_event_id", () => {
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(2);
    expect(tree[0].event.event_id).toBe("e1");
    expect(tree[0].depth).toBe(0);
    expect(tree[0].children).toEqual([]);
    expect(tree[1].event.event_id).toBe("e2");
  });

  it("nests children under parent by parent_event_id", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "TestRunStarted", "e1"),
    ];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].children).toHaveLength(2);
    expect(tree[0].children[0].event.event_id).toBe("e2");
    expect(tree[0].children[0].depth).toBe(1);
    expect(tree[0].children[1].event.event_id).toBe("e3");
  });

  it("handles multi-level nesting", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].children).toHaveLength(1);
    expect(tree[0].children[0].children).toHaveLength(1);
    expect(tree[0].children[0].children[0].depth).toBe(2);
  });

  it("orphan events become roots", () => {
    const events = [ev("e2", "DraftStarted", "missing_parent")];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].depth).toBe(0);
  });

  it("counts hasChildren correctly", () => {
    const events = [ev("e1", "FlowStarted"), ev("e2", "DraftStarted", "e1")];
    const tree = buildTimelineTree(events);
    expect(tree[0].hasChildren).toBe(true);
    expect(tree[0].children[0].hasChildren).toBe(false);
  });
});

describe("flattenVisibleNodes", () => {
  it("returns only roots when nothing expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "JobCompleted"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set());
    expect(flat).toHaveLength(2);
    expect(flat[0].event.event_id).toBe("e1");
    expect(flat[1].event.event_id).toBe("e3");
  });

  it("includes children when parent is expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "TestRunStarted", "e1"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1"]));
    expect(flat).toHaveLength(3);
    expect(flat[0].event.event_id).toBe("e1");
    expect(flat[1].event.event_id).toBe("e2");
    expect(flat[2].event.event_id).toBe("e3");
  });

  it("hides grandchildren when only root expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1"]));
    expect(flat).toHaveLength(2);
    expect(flat[1].event.event_id).toBe("e2");
  });

  it("shows grandchildren when both levels expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1", "e2"]));
    expect(flat).toHaveLength(3);
  });
});

describe("collectAllParentIds", () => {
  it("returns empty for no events", () => {
    expect(collectAllParentIds([])).toEqual([]);
  });

  it("returns empty when no nodes have children", () => {
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    const tree = buildTimelineTree(events);
    expect(collectAllParentIds(tree)).toEqual([]);
  });

  it("includes root-level parents", () => {
    const events = [ev("e1", "FlowStarted"), ev("e2", "DraftStarted", "e1")];
    const tree = buildTimelineTree(events);
    expect(collectAllParentIds(tree)).toEqual(["e1"]);
  });

  it("includes nested parents recursively", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    const ids = collectAllParentIds(tree);
    expect(ids).toContain("e1");
    expect(ids).toContain("e2");
    expect(ids).toHaveLength(2);
  });
});
