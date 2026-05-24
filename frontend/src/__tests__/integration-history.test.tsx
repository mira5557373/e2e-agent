// ---------------------------------------------------------------------------
// Integration tests — History playback and reconnection
// Exercises real zustand stores (historyStore, eventStore) and lightweight
// component rendering for HistoryScrubber and ReconnectToast.
// ---------------------------------------------------------------------------

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import type { TypedJobEvent } from "../api/events";

// === MOCKS (must come before component imports) ============================

vi.mock("../api/client", () => ({
  api: {
    getFileAt: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      event_seq: 5,
      event_type: "DraftCompleted",
    }),
    getJobFile: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      content: "// frozen content",
      language: "typescript",
    }),
    setScreencastConfig: vi.fn().mockResolvedValue({}),
  },
}));

// === HELPERS ===============================================================

const BASE_EVENT = {
  job_id: "j1",
  flow_id: null,
  subagent: null,
  timestamp: 0,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, seq: number, type: string): TypedJobEvent {
  return {
    ...BASE_EVENT,
    event_id: id,
    seq,
    parent_event_id: null,
    type,
  } as TypedJobEvent;
}

// === TESTS: HISTORY PLAYBACK ==============================================

describe("Integration: History Playback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("seekTo updates frozenSeq and sets isPlaying to false", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().exitHistory();

    useHistoryStore.getState().seekTo(5);

    expect(useHistoryStore.getState().frozenSeq).toBe(5);
    expect(useHistoryStore.getState().isPlaying).toBe(false);
  });

  it("play after seekTo sets isPlaying to true", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().exitHistory();

    useHistoryStore.getState().seekTo(5);
    useHistoryStore.getState().play();

    expect(useHistoryStore.getState().isPlaying).toBe(true);
  });

  it("exitHistory resets all frozen state", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");

    // Set up non-initial state
    useHistoryStore.getState().seekTo(5);
    useHistoryStore.getState().play();
    useHistoryStore.getState().setFrozenFile("test.ts", "code");
    useHistoryStore.getState().setFrozenFrame("url", 3);

    // Reset
    useHistoryStore.getState().exitHistory();

    const state = useHistoryStore.getState();
    expect(state.frozenSeq).toBeNull();
    expect(state.isPlaying).toBe(false);
    expect(state.frozenFilePath).toBeNull();
    expect(state.frozenFrameUrl).toBeNull();
  });

  it("HistoryScrubber slider change triggers seekTo", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().exitHistory();

    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];

    render(<HistoryScrubber events={events} />);

    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "7" } });

    expect(useHistoryStore.getState().frozenSeq).toBe(7);
  });
});

// === TESTS: RECONNECTION ==================================================

describe("Integration: Reconnection", () => {
  it("eventStore.addEvents deduplicates batch events", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().clear();

    // Add one event first
    useEventStore.getState().addEvent(ev("e1", 1, "JobStarted"));

    // Add a batch that includes the duplicate plus new events
    useEventStore.getState().addEvents([
      ev("e1", 1, "JobStarted"),
      ev("e2", 2, "FlowStarted"),
      ev("e3", 3, "FlowCompleted"),
    ]);

    expect(useEventStore.getState().events).toHaveLength(3);
    expect(useEventStore.getState().events.map((e) => e.event_id)).toEqual([
      "e1",
      "e2",
      "e3",
    ]);
  });

  it("ReconnectToast shows when visible=true", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    render(<ReconnectToast visible={true} />);
    expect(screen.getByText(/reconnecting/i)).toBeInTheDocument();
  });

  it("ReconnectToast hides when visible=false", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    const { container } = render(<ReconnectToast visible={false} />);
    expect(container.firstChild).toBeNull();
  });
});
