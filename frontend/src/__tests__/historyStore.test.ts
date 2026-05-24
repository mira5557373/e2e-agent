import { describe, it, expect, beforeEach } from "vitest";

describe("historyStore", () => {
  beforeEach(async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().exitHistory();
  });

  it("starts in live mode (frozenSeq is null)", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const state = useHistoryStore.getState();
    expect(state.frozenSeq).toBeNull();
    expect(state.isPlaying).toBe(false);
    expect(state.playbackSpeed).toBe(1);
    expect(state.frozenFilePath).toBeNull();
    expect(state.frozenFileContent).toBeNull();
    expect(state.frozenFrameUrl).toBeNull();
  });

  it("seekTo sets frozenSeq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(42);
    expect(useHistoryStore.getState().frozenSeq).toBe(42);
  });

  it("advanceTo updates frozenSeq without stopping playback", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(1);
    useHistoryStore.getState().play();
    expect(useHistoryStore.getState().isPlaying).toBe(true);
    useHistoryStore.getState().advanceTo(5);
    expect(useHistoryStore.getState().frozenSeq).toBe(5);
    expect(useHistoryStore.getState().isPlaying).toBe(true);
  });

  it("play sets isPlaying to true", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(1);
    useHistoryStore.getState().play();
    expect(useHistoryStore.getState().isPlaying).toBe(true);
  });

  it("play is no-op when not frozen", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().play();
    expect(useHistoryStore.getState().isPlaying).toBe(false);
  });

  it("pause sets isPlaying to false", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(1);
    useHistoryStore.getState().play();
    useHistoryStore.getState().pause();
    expect(useHistoryStore.getState().isPlaying).toBe(false);
  });

  it("setSpeed changes playbackSpeed", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setSpeed(4);
    expect(useHistoryStore.getState().playbackSpeed).toBe(4);
  });

  it("setFrozenFile updates path and content", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setFrozenFile("tests/login.spec.ts", "code here");
    expect(useHistoryStore.getState().frozenFilePath).toBe("tests/login.spec.ts");
    expect(useHistoryStore.getState().frozenFileContent).toBe("code here");
  });

  it("setFrozenFrame updates frame URL and seq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setFrozenFrame("https://s3.example.com/frame.jpg", 10);
    expect(useHistoryStore.getState().frozenFrameUrl).toBe("https://s3.example.com/frame.jpg");
    expect(useHistoryStore.getState().frozenFrameSeq).toBe(10);
  });

  it("exitHistory resets everything", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(42);
    useHistoryStore.getState().play();
    useHistoryStore.getState().setFrozenFile("test.ts", "code");
    useHistoryStore.getState().setFrozenFrame("url", 5);
    useHistoryStore.getState().setSpeed(2);
    useHistoryStore.getState().exitHistory();
    const state = useHistoryStore.getState();
    expect(state.frozenSeq).toBeNull();
    expect(state.isPlaying).toBe(false);
    expect(state.playbackSpeed).toBe(1);
    expect(state.frozenFilePath).toBeNull();
    expect(state.frozenFileContent).toBeNull();
    expect(state.frozenFrameUrl).toBeNull();
    expect(state.frozenFrameSeq).toBeNull();
  });
});
