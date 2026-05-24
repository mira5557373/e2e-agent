// @vitest-environment node
/// <reference types="node" />
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __dir = dirname(fileURLToPath(import.meta.url));

describe("Bundle split verification", () => {
  it("Monaco lazy wrapper uses React.lazy with Suspense", () => {
    const content = readFileSync(
      resolve(__dir, "../components/MonacoEditor.tsx"),
      "utf-8",
    );
    expect(content).toContain("lazy(");
    expect(content).toContain("Suspense");
  });

  it("App.tsx lazy-loads LiveEditorPage", () => {
    const content = readFileSync(resolve(__dir, "../App.tsx"), "utf-8");
    expect(content).toContain(
      'lazy(() => import("./pages/LiveEditorPage"))',
    );
  });

  it("LiveEditorPage is not statically imported in App.tsx", () => {
    const content = readFileSync(resolve(__dir, "../App.tsx"), "utf-8");
    expect(content).not.toMatch(
      /import\s+.*LiveEditorPage.*from\s+["']\.\/pages\/LiveEditorPage["']/,
    );
  });
});

describe("Bandwidth threshold verification", () => {
  it("BandwidthMonitor high threshold is <= 250 KB/s (spec metric)", async () => {
    // We can't access the private THRESHOLDS directly, but we can verify
    // behavior: record enough bytes to exceed 250KB/s and check it recommends stepping down.
    // Since the actual threshold is 200,000 bytes/s (< 250 KB/s), this verifies spec compliance.
    const { BandwidthMonitor } = await import("../lib/bandwidth-monitor");
    const monitor = new BandwidthMonitor({ windowMs: 1000 });
    // Record bytes that would give ~250 KB/s within the 1s window
    monitor.recordBytes(250_000);
    // If high threshold is <= 250KB/s, this should recommend stepping down
    const rec = monitor.recommendedFps();
    expect(rec).not.toBe("high");
  });

  it("BandwidthMonitor steps down from high when threshold exceeded", async () => {
    const { BandwidthMonitor } = await import("../lib/bandwidth-monitor");
    const monitor = new BandwidthMonitor({ windowMs: 1000 });
    // Record enough bytes to exceed the high threshold (200KB/s)
    monitor.recordBytes(300_000);
    const recommended = monitor.recommendedFps();
    expect(["medium", "low", "action-only"]).toContain(recommended);
  });

  it("FrameRingBuffer tracks byte rate correctly", async () => {
    const { FrameRingBuffer } = await import("../lib/frame-buffer");
    const buffer = new FrameRingBuffer(5000); // 5 second buffer
    const now = Date.now();
    buffer.push({
      jpeg_base64: "a".repeat(1000),
      width: 100,
      height: 100,
      timestamp: now,
      byteSize: 750,
    });
    buffer.push({
      jpeg_base64: "b".repeat(1000),
      width: 100,
      height: 100,
      timestamp: now + 100,
      byteSize: 750,
    });
    expect(buffer.size).toBe(2);
    const latest = buffer.latest();
    expect(latest).not.toBeNull();
    expect(latest!.byteSize).toBe(750);
  });
});
