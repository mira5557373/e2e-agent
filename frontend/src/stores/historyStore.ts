import { create } from "zustand";

interface HistoryStoreState {
  frozenSeq: number | null;
  isPlaying: boolean;
  playbackSpeed: number;
  frozenFilePath: string | null;
  frozenFileContent: string | null;
  frozenFrameUrl: string | null;
  frozenFrameSeq: number | null;

  seekTo: (seq: number) => void;
  advanceTo: (seq: number) => void;
  play: () => void;
  pause: () => void;
  setSpeed: (speed: number) => void;
  setFrozenFile: (path: string | null, content: string | null) => void;
  setFrozenFrame: (url: string | null, seq: number | null) => void;
  exitHistory: () => void;
}

const INITIAL_STATE = {
  frozenSeq: null as number | null,
  isPlaying: false,
  playbackSpeed: 1,
  frozenFilePath: null as string | null,
  frozenFileContent: null as string | null,
  frozenFrameUrl: null as string | null,
  frozenFrameSeq: null as number | null,
};

export const useHistoryStore = create<HistoryStoreState>((set, get) => ({
  ...INITIAL_STATE,

  seekTo: (seq) => set({ frozenSeq: seq, isPlaying: false }),

  advanceTo: (seq) => set({ frozenSeq: seq }),

  play: () => {
    if (get().frozenSeq !== null) {
      set({ isPlaying: true });
    }
  },

  pause: () => set({ isPlaying: false }),

  setSpeed: (speed) => set({ playbackSpeed: speed }),

  setFrozenFile: (path, content) =>
    set({ frozenFilePath: path, frozenFileContent: content }),

  setFrozenFrame: (url, seq) =>
    set({ frozenFrameUrl: url, frozenFrameSeq: seq }),

  exitHistory: () => set({ ...INITIAL_STATE }),
}));
