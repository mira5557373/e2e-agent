import { create } from "zustand";
import type { FrameEntry, FpsLevel, ViewportMode } from "../api/screencast-types";

interface ScreencastStoreState {
  latestFrame: FrameEntry | null;
  viewport: ViewportMode;
  fpsLevel: FpsLevel;
  isStreaming: boolean;
  bytesPerSecond: number;
  frameCount: number;

  pushFrame: (frame: FrameEntry) => void;
  setViewport: (viewport: ViewportMode) => void;
  setFpsLevel: (level: FpsLevel) => void;
  setStreaming: (streaming: boolean) => void;
  setBytesPerSecond: (rate: number) => void;
  clear: () => void;
}

const INITIAL_STATE = {
  latestFrame: null as FrameEntry | null,
  viewport: "desktop" as ViewportMode,
  fpsLevel: "high" as FpsLevel,
  isStreaming: false,
  bytesPerSecond: 0,
  frameCount: 0,
};

export const useScreencastStore = create<ScreencastStoreState>((set, get) => ({
  ...INITIAL_STATE,

  pushFrame: (frame: FrameEntry) => {
    set({
      latestFrame: frame,
      isStreaming: true,
      frameCount: get().frameCount + 1,
    });
  },

  setViewport: (viewport: ViewportMode) => set({ viewport }),

  setFpsLevel: (level: FpsLevel) => set({ fpsLevel: level }),

  setStreaming: (streaming: boolean) => set({ isStreaming: streaming }),

  setBytesPerSecond: (rate: number) => set({ bytesPerSecond: rate }),

  clear: () => set({ ...INITIAL_STATE }),
}));
