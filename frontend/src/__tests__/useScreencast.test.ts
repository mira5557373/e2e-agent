import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useScreencastStore } from "../stores/screencastStore";

vi.mock("../api/client", () => ({
  api: {
    setScreencastConfig: vi.fn().mockResolvedValue({ status: "applied" }),
  },
}));

describe("useScreencast", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
  });

  it("handleFrame pushes frame to screencast store", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { result } = renderHook(() => useScreencast());

    act(() => {
      result.current.handleFrame({
        event_id: "e1",
        seq: 1,
        type: "ScreencastFrame",
        parent_event_id: null,
        job_id: "job-1",
        flow_id: null,
        subagent: null,
        timestamp: 1000,
        level: "debug",
        schema_version: 1,
        event_version: 1,
        page_id: "page-1",
        jpeg_base64: "/9j/4AAQ",
        artifact_url: null,
        width: 1280,
        height: 720,
        timestamp_cdp: 1000,
      });
    });

    const state = useScreencastStore.getState();
    expect(state.latestFrame).not.toBeNull();
    expect(state.latestFrame?.width).toBe(1280);
    expect(state.isStreaming).toBe(true);
  });

  it("handleFrame ignores frames with null jpeg_base64", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { result } = renderHook(() => useScreencast());

    act(() => {
      result.current.handleFrame({
        event_id: "e1",
        seq: 1,
        type: "ScreencastFrame",
        parent_event_id: null,
        job_id: "job-1",
        flow_id: null,
        subagent: null,
        timestamp: 1000,
        level: "debug",
        schema_version: 1,
        event_version: 1,
        page_id: "page-1",
        jpeg_base64: null,
        artifact_url: "/some/path",
        width: 1280,
        height: 720,
        timestamp_cdp: 1000,
      });
    });

    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
  });

  it("changeViewport updates store and calls API", async () => {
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
});
