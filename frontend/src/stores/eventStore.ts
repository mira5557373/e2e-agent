import { create } from "zustand";
import type { TypedJobEvent } from "../api/events";
import { isDraftCompleted, isFilePatched } from "../api/events";

interface EventStoreState {
  events: TypedJobEvent[];
  currentFilePath: string | null;
  fileContent: string | null;
  fileVersion: number;
  isConnected: boolean;

  addEvent: (event: TypedJobEvent) => void;
  addEvents: (events: TypedJobEvent[]) => void;
  setFileContent: (content: string | null) => void;
  setConnected: (connected: boolean) => void;
  clear: () => void;
}

const INITIAL_STATE = {
  events: [] as TypedJobEvent[],
  currentFilePath: null as string | null,
  fileContent: null as string | null,
  fileVersion: 0,
  isConnected: false,
};

export const useEventStore = create<EventStoreState>((set, get) => ({
  ...INITIAL_STATE,

  addEvent: (event: TypedJobEvent) => {
    const state = get();
    // Deduplicate by event_id
    if (state.events.some((e) => e.event_id === event.event_id)) {
      return;
    }

    const updates: Partial<EventStoreState> = {
      events: [...state.events, event],
    };

    // Track file path and bump version on DraftCompleted or FilePatched
    if (isDraftCompleted(event) || isFilePatched(event)) {
      updates.currentFilePath = event.path;
      updates.fileVersion = state.fileVersion + 1;
    }

    set(updates);
  },

  addEvents: (events: TypedJobEvent[]) => {
    const state = get();
    const existingIds = new Set(state.events.map((e) => e.event_id));
    const newEvents = events.filter((e) => !existingIds.has(e.event_id));
    if (newEvents.length === 0) return;

    const updates: Partial<EventStoreState> = {
      events: [...state.events, ...newEvents],
    };

    for (const event of newEvents) {
      if (isDraftCompleted(event) || isFilePatched(event)) {
        updates.currentFilePath = event.path;
        updates.fileVersion = (updates.fileVersion ?? state.fileVersion) + 1;
      }
    }

    set(updates);
  },

  setFileContent: (content: string | null) => {
    set({ fileContent: content });
  },

  setConnected: (connected: boolean) => {
    set({ isConnected: connected });
  },

  clear: () => {
    set({ ...INITIAL_STATE });
  },
}));
