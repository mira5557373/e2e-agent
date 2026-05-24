import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { TypedJobEvent } from "../api/events";

const mockSeekTo = vi.fn();
const mockPlay = vi.fn();
const mockPause = vi.fn();
const mockSetSpeed = vi.fn();

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    seekTo: mockSeekTo,
    advanceTo: vi.fn(),
    play: mockPlay,
    pause: mockPause,
    setSpeed: mockSetSpeed,
    exitHistory: vi.fn(),
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    setFrozenFile: vi.fn(),
    setFrozenFrame: vi.fn(),
  }));
  return { useHistoryStore: store };
});

const BASE = {
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, seq: number, type: string): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq,
    parent_event_id: null,
    type,
  } as TypedJobEvent;
}

describe("HistoryScrubber", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders with min and max from events", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("min", "1");
    expect(slider).toHaveAttribute("max", "10");
  });

  it("renders empty state when no events", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    render(<HistoryScrubber events={[]} />);
    expect(screen.getByText(/no events/i)).toBeInTheDocument();
  });

  it("calls seekTo when slider changes", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "5" } });
    expect(mockSeekTo).toHaveBeenCalledWith(5);
  });

  it("renders play button", async () => {
    const user = userEvent.setup();
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const playBtn = screen.getByRole("button", { name: /play/i });
    await user.click(playBtn);
    expect(mockPlay).toHaveBeenCalled();
  });

  it("renders step forward and step backward buttons", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 5, "FlowStarted"), ev("e3", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByRole("button", { name: /step forward/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /step backward/i })).toBeInTheDocument();
  });

  it("step forward calls seekTo with next event seq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.setState({ frozenSeq: 1 });
    const user = userEvent.setup();
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 5, "FlowStarted"), ev("e3", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    await user.click(screen.getByRole("button", { name: /step forward/i }));
    expect(mockSeekTo).toHaveBeenCalledWith(5);
  });

  it("renders speed selector", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByText("1x")).toBeInTheDocument();
  });

  it("displays seq label", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.setState({ frozenSeq: 7 });
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByText("#7")).toBeInTheDocument();
  });
});
