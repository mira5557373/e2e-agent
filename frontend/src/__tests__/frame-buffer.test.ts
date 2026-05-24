import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import type { FrameEntry } from "../api/screencast-types";
import { FrameRingBuffer } from "../lib/frame-buffer";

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

describe("FrameRingBuffer", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("starts empty with size 0 and latest null", () => {
    const buf = new FrameRingBuffer(3000);
    expect(buf.size).toBe(0);
    expect(buf.latest()).toBeNull();
  });

  it("push adds a frame, latest returns it", () => {
    const buf = new FrameRingBuffer(3000);
    const frame = makeFrame({ timestamp: 1000 });
    buf.push(frame);
    expect(buf.size).toBe(1);
    expect(buf.latest()).toBe(frame);
  });

  it("evicts frames older than bufferDurationMs", () => {
    vi.setSystemTime(new Date(0));
    const buf = new FrameRingBuffer(3000);
    buf.push(makeFrame({ timestamp: 0 }));
    buf.push(makeFrame({ timestamp: 1000 }));

    vi.setSystemTime(new Date(3500));
    buf.push(makeFrame({ timestamp: 3500 }));

    // Frame at t=0 should be evicted (3500 - 0 > 3000)
    // Frame at t=1000 should stay (3500 - 1000 = 2500 < 3000)
    expect(buf.size).toBe(2);
  });

  it("clear removes all frames", () => {
    const buf = new FrameRingBuffer(3000);
    buf.push(makeFrame());
    buf.push(makeFrame());
    buf.clear();
    expect(buf.size).toBe(0);
    expect(buf.latest()).toBeNull();
  });

  it("byteRate calculates bytes per second over a window", () => {
    vi.setSystemTime(new Date(0));
    const buf = new FrameRingBuffer(5000);

    buf.push(makeFrame({ timestamp: 0, byteSize: 10000 }));
    vi.setSystemTime(new Date(500));
    buf.push(makeFrame({ timestamp: 500, byteSize: 10000 }));
    vi.setSystemTime(new Date(1000));
    buf.push(makeFrame({ timestamp: 1000, byteSize: 10000 }));

    // 30000 bytes over 1000ms window = 30000 bytes/sec
    const rate = buf.byteRate(1000);
    expect(rate).toBe(30000);
  });

  it("byteRate returns 0 when empty", () => {
    const buf = new FrameRingBuffer(3000);
    expect(buf.byteRate(1000)).toBe(0);
  });

  it("totalBytesReceived tracks cumulative bytes", () => {
    const buf = new FrameRingBuffer(3000);
    buf.push(makeFrame({ byteSize: 100 }));
    buf.push(makeFrame({ byteSize: 200 }));
    expect(buf.totalBytesReceived).toBe(300);
  });
});
