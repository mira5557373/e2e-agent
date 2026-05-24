import { describe, it, expect } from "vitest";
import type {
  ViewportMode,
  FpsLevel,
  FrameEntry,
  ScreencastState,
} from "../api/screencast-types";
import {
  FPS_LEVELS,
  fpsLevelToNumber,
  DEFAULT_SCREENCAST_STATE,
} from "../api/screencast-types";

describe("screencast-types", () => {
  it("FPS_LEVELS contains all four levels in descending order", () => {
    expect(FPS_LEVELS).toEqual(["high", "medium", "low", "action-only"]);
  });

  it("fpsLevelToNumber maps each level to the correct FPS value", () => {
    expect(fpsLevelToNumber("high")).toBe(10);
    expect(fpsLevelToNumber("medium")).toBe(5);
    expect(fpsLevelToNumber("low")).toBe(2);
    expect(fpsLevelToNumber("action-only")).toBe(0);
  });

  it("DEFAULT_SCREENCAST_STATE has correct initial values", () => {
    expect(DEFAULT_SCREENCAST_STATE.viewport).toBe("desktop");
    expect(DEFAULT_SCREENCAST_STATE.fpsLevel).toBe("high");
    expect(DEFAULT_SCREENCAST_STATE.isStreaming).toBe(false);
    expect(DEFAULT_SCREENCAST_STATE.latestFrame).toBeNull();
    expect(DEFAULT_SCREENCAST_STATE.bytesPerSecond).toBe(0);
  });

  it("ViewportMode accepts desktop and mobile", () => {
    const d: ViewportMode = "desktop";
    const m: ViewportMode = "mobile";
    expect(d).toBe("desktop");
    expect(m).toBe("mobile");
  });

  it("FrameEntry shape has required fields", () => {
    const entry: FrameEntry = {
      jpeg_base64: "/9j/4AAQ",
      width: 1280,
      height: 720,
      timestamp: 1000,
      byteSize: 8,
    };
    expect(entry.width).toBe(1280);
    expect(entry.byteSize).toBe(8);
  });
});
