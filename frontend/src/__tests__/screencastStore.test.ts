import { describe, it, expect, beforeEach } from "vitest";
import { useScreencastStore } from "../stores/screencastStore";
import type { FrameEntry } from "../api/screencast-types";

function makeFrame(overrides: Partial<FrameEntry> = {}): FrameEntry {
  return {
    jpeg_base64: "/9j/4AAQSkZJRg==",
    width: 1280,
    height: 720,
    timestamp: Date.now(),
    byteSize: 14,
    ...overrides,
  };
}

describe("screencastStore", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
  });

  it("initial state matches defaults", () => {
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
    expect(state.viewport).toBe("desktop");
    expect(state.fpsLevel).toBe("high");
    expect(state.isStreaming).toBe(false);
    expect(state.bytesPerSecond).toBe(0);
  });

  it("pushFrame updates latestFrame and sets streaming true", () => {
    const frame = makeFrame();
    useScreencastStore.getState().pushFrame(frame);
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBe(frame);
    expect(state.isStreaming).toBe(true);
  });

  it("pushFrame increments frameCount", () => {
    useScreencastStore.getState().pushFrame(makeFrame());
    useScreencastStore.getState().pushFrame(makeFrame());
    expect(useScreencastStore.getState().frameCount).toBe(2);
  });

  it("setViewport updates viewport", () => {
    useScreencastStore.getState().setViewport("mobile");
    expect(useScreencastStore.getState().viewport).toBe("mobile");
  });

  it("setFpsLevel updates fpsLevel", () => {
    useScreencastStore.getState().setFpsLevel("low");
    expect(useScreencastStore.getState().fpsLevel).toBe("low");
  });

  it("setBytesPerSecond updates the rate", () => {
    useScreencastStore.getState().setBytesPerSecond(150000);
    expect(useScreencastStore.getState().bytesPerSecond).toBe(150000);
  });

  it("setStreaming updates isStreaming", () => {
    useScreencastStore.getState().setStreaming(true);
    expect(useScreencastStore.getState().isStreaming).toBe(true);
    useScreencastStore.getState().setStreaming(false);
    expect(useScreencastStore.getState().isStreaming).toBe(false);
  });

  it("clear resets all state to defaults", () => {
    useScreencastStore.getState().pushFrame(makeFrame());
    useScreencastStore.getState().setViewport("mobile");
    useScreencastStore.getState().setFpsLevel("low");
    useScreencastStore.getState().clear();
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
    expect(state.viewport).toBe("desktop");
    expect(state.fpsLevel).toBe("high");
    expect(state.isStreaming).toBe(false);
    expect(state.frameCount).toBe(0);
  });
});
