import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useScreencastStore } from "../stores/screencastStore";
import { useEventStore } from "../stores/eventStore";
import type { ScreencastFrameEvent } from "../api/events";

vi.mock("../api/client", () => ({
  api: {
    setScreencastConfig: vi.fn().mockResolvedValue({ status: "applied" }),
    getWsToken: vi.fn().mockResolvedValue({ token: "test-token" }),
  },
}));

function makeScreencastFrame(seq: number): ScreencastFrameEvent {
  return {
    event_id: `e-${seq}`,
    seq,
    type: "ScreencastFrame",
    parent_event_id: null,
    job_id: "job-1",
    flow_id: null,
    subagent: null,
    timestamp: Date.now(),
    level: "debug",
    schema_version: 1,
    event_version: 1,
    page_id: "page-1",
    jpeg_base64:
      "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABsSFBcUERsXFhceHBsgKEIrKCUlKFE6PTBCYFVlZF9V",
    artifact_url: null,
    width: 1280,
    height: 720,
    timestamp_cdp: 1000 + seq,
  };
}

describe("screencast end-to-end flow", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
    useEventStore.getState().clear();
  });

  it("ScreencastFrame events end up in screencast store, not event store", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");

    const { result } = renderHook(() => useScreencast("job-1"));

    act(() => {
      result.current.handleFrame(makeScreencastFrame(1));
      result.current.handleFrame(makeScreencastFrame(2));
      result.current.handleFrame(makeScreencastFrame(3));
    });

    // Frames go to screencast store
    expect(useScreencastStore.getState().frameCount).toBe(3);
    expect(useScreencastStore.getState().isStreaming).toBe(true);
    expect(useScreencastStore.getState().latestFrame?.width).toBe(1280);

    // Event store should be empty (no ScreencastFrame events there)
    expect(useEventStore.getState().events).toHaveLength(0);
  });

  it("viewport change persists in store and triggers API call", async () => {
    const { api } = await import("../api/client");
    const { useScreencast } = await import("../hooks/useScreencast");

    const { result } = renderHook(() => useScreencast("job-1"));

    await act(async () => {
      await result.current.changeViewport("mobile");
    });

    expect(useScreencastStore.getState().viewport).toBe("mobile");
    expect(api.setScreencastConfig).toHaveBeenCalledWith("job-1", {
      fps_level: "high",
      viewport: "mobile",
    });
  });

  it("multiple rapid frames update latest correctly", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");

    const { result } = renderHook(() => useScreencast());

    act(() => {
      for (let i = 1; i <= 20; i++) {
        result.current.handleFrame(makeScreencastFrame(i));
      }
    });

    expect(useScreencastStore.getState().frameCount).toBe(20);
    expect(useScreencastStore.getState().latestFrame).not.toBeNull();
  });
});
