import { describe, it, expect, beforeEach } from "vitest";

const BASE_EVENT: {
  event_id: string;
  seq: number;
  parent_event_id: null;
  job_id: string;
  flow_id: null;
  subagent: null;
  timestamp: number;
  level: "info";
  schema_version: number;
  event_version: number;
} = {
  event_id: "e1",
  seq: 1,
  parent_event_id: null,
  job_id: "job-1",
  flow_id: null,
  subagent: null,
  timestamp: 1700000000,
  level: "info",
  schema_version: 1,
  event_version: 1,
};

describe("eventStore", () => {
  beforeEach(async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().clear();
  });

  it("starts with empty state", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    const state = useEventStore.getState();
    expect(state.events).toEqual([]);
    expect(state.currentFilePath).toBeNull();
    expect(state.fileContent).toBeNull();
    expect(state.fileVersion).toBe(0);
    expect(state.isConnected).toBe(false);
  });

  it("addEvent adds an event", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      type: "JobStarted",
      mode: "run",
    });
    expect(useEventStore.getState().events).toHaveLength(1);
    expect(useEventStore.getState().events[0].type).toBe("JobStarted");
  });

  it("tracks currentFilePath from DraftCompleted event", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      type: "DraftCompleted",
      path: "tests/e2e/login.spec.ts",
      selectors_count: 5,
      assertions_count: 3,
    });
    expect(useEventStore.getState().currentFilePath).toBe("tests/e2e/login.spec.ts");
  });

  it("updates currentFilePath from FilePatched event", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      type: "FilePatched",
      path: "tests/e2e/checkout.spec.ts",
      description: "Fixed selector",
    });
    expect(useEventStore.getState().currentFilePath).toBe("tests/e2e/checkout.spec.ts");
  });

  it("setFileContent sets file content", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().setFileContent("const x = 1;");
    expect(useEventStore.getState().fileContent).toBe("const x = 1;");
  });

  it("toggles connected state", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    expect(useEventStore.getState().isConnected).toBe(false);
    useEventStore.getState().setConnected(true);
    expect(useEventStore.getState().isConnected).toBe(true);
    useEventStore.getState().setConnected(false);
    expect(useEventStore.getState().isConnected).toBe(false);
  });

  it("clear() resets all state", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    // Populate some state first
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      type: "DraftCompleted",
      path: "tests/e2e/login.spec.ts",
      selectors_count: 5,
      assertions_count: 3,
    });
    useEventStore.getState().setFileContent("code");
    useEventStore.getState().setConnected(true);

    // Clear and verify reset
    useEventStore.getState().clear();
    const state = useEventStore.getState();
    expect(state.events).toEqual([]);
    expect(state.currentFilePath).toBeNull();
    expect(state.fileContent).toBeNull();
    expect(state.fileVersion).toBe(0);
    expect(state.isConnected).toBe(false);
  });

  it("preserves event insertion order", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      event_id: "e1",
      seq: 1,
      type: "JobStarted",
      mode: "run",
    });
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      event_id: "e2",
      seq: 2,
      type: "DraftStarted",
      mode: "generate",
    });
    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      event_id: "e3",
      seq: 3,
      type: "DraftCompleted",
      path: "tests/e2e/login.spec.ts",
      selectors_count: 5,
      assertions_count: 3,
    });

    const events = useEventStore.getState().events;
    expect(events).toHaveLength(3);
    expect(events[0].type).toBe("JobStarted");
    expect(events[1].type).toBe("DraftStarted");
    expect(events[2].type).toBe("DraftCompleted");
  });

  it("increments fileVersion on FilePatched", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    expect(useEventStore.getState().fileVersion).toBe(0);

    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      event_id: "e1",
      type: "FilePatched",
      path: "tests/e2e/login.spec.ts",
      description: "First patch",
    });
    expect(useEventStore.getState().fileVersion).toBe(1);

    useEventStore.getState().addEvent({
      ...BASE_EVENT,
      event_id: "e2",
      seq: 2,
      type: "FilePatched",
      path: "tests/e2e/login.spec.ts",
      description: "Second patch",
    });
    expect(useEventStore.getState().fileVersion).toBe(2);
  });

  it("deduplicates events by event_id", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    const event = {
      ...BASE_EVENT,
      event_id: "e1",
      type: "JobStarted" as const,
      mode: "run" as const,
    };

    useEventStore.getState().addEvent(event);
    useEventStore.getState().addEvent(event);
    useEventStore.getState().addEvent(event);

    expect(useEventStore.getState().events).toHaveLength(1);
  });

  it("addEvents adds multiple events at once", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().clear();
    useEventStore.getState().addEvents([
      { ...BASE_EVENT, event_id: "e1", seq: 1, type: "JobStarted", mode: "run" } as any,
      { ...BASE_EVENT, event_id: "e2", seq: 2, type: "FlowStarted", flow_title: "login" } as any,
    ]);
    expect(useEventStore.getState().events).toHaveLength(2);
  });

  it("addEvents deduplicates against existing events", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().clear();
    useEventStore.getState().addEvent({ ...BASE_EVENT, event_id: "e1", seq: 1, type: "JobStarted", mode: "run" } as any);
    useEventStore.getState().addEvents([
      { ...BASE_EVENT, event_id: "e1", seq: 1, type: "JobStarted", mode: "run" } as any,
      { ...BASE_EVENT, event_id: "e2", seq: 2, type: "FlowStarted", flow_title: "login" } as any,
    ]);
    expect(useEventStore.getState().events).toHaveLength(2);
  });
});
