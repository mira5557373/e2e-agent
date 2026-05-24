import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";

const mockAdvanceTo = vi.fn();
const mockPause = vi.fn();
const mockSetFrozenFile = vi.fn();
const mockSetFrozenFrame = vi.fn();

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    seekTo: vi.fn(),
    advanceTo: mockAdvanceTo,
    play: vi.fn(),
    pause: mockPause,
    setSpeed: vi.fn(),
    setFrozenFile: mockSetFrozenFile,
    setFrozenFrame: mockSetFrozenFrame,
    exitHistory: vi.fn(),
  }));
  return { useHistoryStore: store };
});

vi.mock("../api/client", () => ({
  api: {
    getFileAt: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      event_seq: 5,
      event_type: "DraftCompleted",
    }),
    getJobFile: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      content: "test('login', async () => {});",
      language: "typescript",
    }),
  },
}));

describe("useHistoryPlayback", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("fetches file-at when frozenSeq changes", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");
    const { api } = await import("../api/client");

    useHistoryStore.setState({ frozenSeq: 5 });

    renderHook(() => useHistoryPlayback("j1", [{ seq: 1 }, { seq: 5 }, { seq: 10 }] as any));

    await vi.waitFor(() => {
      expect(api.getFileAt).toHaveBeenCalledWith("j1", 5);
    });
  });

  it("advances seq on interval when playing", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");

    const events = [
      { seq: 1, event_id: "e1", type: "JobStarted" },
      { seq: 5, event_id: "e2", type: "FlowStarted" },
      { seq: 10, event_id: "e3", type: "JobCompleted" },
    ] as any;

    useHistoryStore.setState({ frozenSeq: 1, isPlaying: true, playbackSpeed: 1 });
    renderHook(() => useHistoryPlayback("j1", events));

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(mockAdvanceTo).toHaveBeenCalledWith(5);
  });

  it("pauses at last event", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");

    const events = [
      { seq: 1, event_id: "e1", type: "JobStarted" },
      { seq: 5, event_id: "e2", type: "JobCompleted" },
    ] as any;

    useHistoryStore.setState({ frozenSeq: 5, isPlaying: true, playbackSpeed: 1 });
    renderHook(() => useHistoryPlayback("j1", events));

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(mockPause).toHaveBeenCalled();
  });
});
