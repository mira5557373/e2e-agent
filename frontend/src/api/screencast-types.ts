export type ViewportMode = "desktop" | "mobile";

export type FpsLevel = "high" | "medium" | "low" | "action-only";

export const FPS_LEVELS: readonly FpsLevel[] = [
  "high",
  "medium",
  "low",
  "action-only",
] as const;

export function fpsLevelToNumber(level: FpsLevel): number {
  switch (level) {
    case "high":
      return 10;
    case "medium":
      return 5;
    case "low":
      return 2;
    case "action-only":
      return 0;
  }
}

export interface FrameEntry {
  jpeg_base64: string;
  width: number;
  height: number;
  timestamp: number;
  byteSize: number;
}

export interface ScreencastState {
  viewport: ViewportMode;
  fpsLevel: FpsLevel;
  isStreaming: boolean;
  latestFrame: FrameEntry | null;
  bytesPerSecond: number;
}

export const DEFAULT_SCREENCAST_STATE: ScreencastState = {
  viewport: "desktop",
  fpsLevel: "high",
  isStreaming: false,
  latestFrame: null,
  bytesPerSecond: 0,
};
