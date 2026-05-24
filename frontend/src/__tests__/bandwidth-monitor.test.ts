import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { BandwidthMonitor } from "../lib/bandwidth-monitor";
import type { FpsLevel } from "../api/screencast-types";

describe("BandwidthMonitor", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("starts with bytesPerSecond 0 and recommended FPS high", () => {
    const mon = new BandwidthMonitor();
    expect(mon.bytesPerSecond).toBe(0);
    expect(mon.recommendedFps()).toBe("high");
  });

  it("recordBytes updates bytesPerSecond calculation", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor();
    mon.recordBytes(100000);
    vi.setSystemTime(new Date(500));
    mon.recordBytes(100000);
    vi.setSystemTime(new Date(1000));
    // 200KB in 1s = 200KB/s
    expect(mon.bytesPerSecond).toBeGreaterThan(0);
  });

  it("recommends medium when bandwidth > 200 KB/s", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ windowMs: 1000 });
    // Push enough data to exceed 200KB/s
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(25000); // 250KB over 1s = 250KB/s
    }
    expect(mon.recommendedFps()).toBe("medium");
  });

  it("recommends low when bandwidth > 150 KB/s at medium FPS", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ currentFps: "medium", windowMs: 1000 });
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(20000); // 200KB over 1s
    }
    expect(mon.recommendedFps()).toBe("low");
  });

  it("recommends action-only when bandwidth > 100 KB/s at low FPS", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ currentFps: "low", windowMs: 1000 });
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(15000); // 150KB over 1s
    }
    expect(mon.recommendedFps()).toBe("action-only");
  });

  it("respects cooldown — no recommendation change within cooldownMs", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ cooldownMs: 5000, windowMs: 1000 });
    // First step-down
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(25000);
    }
    const first = mon.recommendedFps();
    expect(first).toBe("medium");

    // Immediately try another — cooldown blocks
    mon.applyRecommendation(first);
    expect(mon.shouldStepDown()).toBe(false);

    // After cooldown expires
    vi.setSystemTime(new Date(6000));
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(6000 + i * 100));
      mon.recordBytes(25000);
    }
    expect(mon.shouldStepDown()).toBe(true);
  });

  it("reset clears all state", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor();
    mon.recordBytes(100000);
    mon.reset();
    expect(mon.bytesPerSecond).toBe(0);
    expect(mon.recommendedFps()).toBe("high");
  });
});
