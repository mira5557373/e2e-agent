import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";

let capturedOnEvent: ((event: unknown) => void) | null = null;
let capturedOnStateChange: ((state: string) => void) | null = null;
let capturedOnScreencastFrame: ((event: unknown) => void) | null = null;
const mockDisconnect = vi.fn();
const mockConnect = vi.fn(
  (
    _jobId: string,
    _token: string,
    onEvent: (event: unknown) => void,
    onStateChange?: (state: string) => void,
    onScreencastFrame?: (event: unknown) => void,
  ) => {
    capturedOnEvent = onEvent;
    capturedOnStateChange = onStateChange ?? null;
    capturedOnScreencastFrame = onScreencastFrame ?? null;
  },
);

vi.mock("../api/client", () => ({
  api: {
    getWsToken: vi.fn().mockResolvedValue({ token: "ws-tok" }),
    getJobFile: vi.fn().mockResolvedValue({
      path: "test.spec.ts",
      content: "// content",
      language: "typescript",
    }),
  },
}));

vi.mock("../api/ws", () => ({
  JobWebSocket: vi.fn().mockImplementation(() => ({
    connect: mockConnect,
    disconnect: mockDisconnect,
    connected: true,
  })),
}));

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

describe("useJobStream", () => {
  beforeEach(async () => {
    mockConnect.mockClear();
    mockDisconnect.mockClear();
    capturedOnEvent = null;
    capturedOnStateChange = null;
    capturedOnScreencastFrame = null;
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.getState().clear();
  });

  it("connects JobWebSocket on mount with job ID", async () => {
    const { useJobStream } = await import("../hooks/useJobStream");

    renderHook(() => useJobStream("job-1"));

    await waitFor(() => {
      expect(mockConnect).toHaveBeenCalledWith(
        "job-1",
        "ws-tok",
        expect.any(Function),
        expect.any(Function),
        expect.any(Function),
      );
    });
  });

  it("disconnects on unmount", async () => {
    const { useJobStream } = await import("../hooks/useJobStream");

    const { unmount } = renderHook(() => useJobStream("job-1"));

    await waitFor(() => {
      expect(mockConnect).toHaveBeenCalled();
    });

    unmount();

    expect(mockDisconnect).toHaveBeenCalled();
  });

  it("drives isConnected via onStateChange callback", async () => {
    const { useJobStream } = await import("../hooks/useJobStream");
    const { useEventStore } = await import("../stores/eventStore");

    renderHook(() => useJobStream("job-1"));

    await waitFor(() => {
      expect(capturedOnStateChange).not.toBeNull();
    });

    expect(useEventStore.getState().isConnected).toBe(false);

    act(() => capturedOnStateChange!("connected"));
    expect(useEventStore.getState().isConnected).toBe(true);

    act(() => capturedOnStateChange!("disconnected"));
    expect(useEventStore.getState().isConnected).toBe(false);
  });

  it("passes an onScreencastFrame callback as 5th argument to JobWebSocket.connect", async () => {
    const { useJobStream } = await import("../hooks/useJobStream");

    renderHook(() => useJobStream("job-1"));

    await waitFor(() => {
      expect(mockConnect).toHaveBeenCalled();
    });

    // Verify 5th argument (onScreencastFrame callback) was captured
    expect(capturedOnScreencastFrame).not.toBeNull();
    expect(typeof capturedOnScreencastFrame).toBe("function");
  });

  it("adds events to store when messages arrive", async () => {
    const { useJobStream } = await import("../hooks/useJobStream");
    const { useEventStore } = await import("../stores/eventStore");

    renderHook(() => useJobStream("job-1"));

    await waitFor(() => {
      expect(capturedOnEvent).not.toBeNull();
    });

    act(() => {
      capturedOnEvent!({
        ...BASE_EVENT,
        type: "JobStarted",
        mode: "run",
      });
    });

    const events = useEventStore.getState().events;
    expect(events).toHaveLength(1);
    expect(events[0].type).toBe("JobStarted");
  });
});
