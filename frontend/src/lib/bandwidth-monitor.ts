import type { FpsLevel } from "../api/screencast-types";

interface BandwidthSample {
  bytes: number;
  timestamp: number;
}

const THRESHOLDS: Record<FpsLevel, number> = {
  high: 200_000,
  medium: 150_000,
  low: 100_000,
  "action-only": Infinity,
};

const STEP_DOWN: Record<FpsLevel, FpsLevel> = {
  high: "medium",
  medium: "low",
  low: "action-only",
  "action-only": "action-only",
};

interface BandwidthMonitorOptions {
  windowMs?: number;
  cooldownMs?: number;
  currentFps?: FpsLevel;
}

export class BandwidthMonitor {
  private samples: BandwidthSample[] = [];
  private readonly windowMs: number;
  private readonly cooldownMs: number;
  private currentFps: FpsLevel;
  private lastStepDownAt = 0;

  constructor(options: BandwidthMonitorOptions = {}) {
    this.windowMs = options.windowMs ?? 2000;
    this.cooldownMs = options.cooldownMs ?? 5000;
    this.currentFps = options.currentFps ?? "high";
  }

  recordBytes(bytes: number): void {
    this.samples.push({ bytes, timestamp: Date.now() });
    this.evictOld();
  }

  get bytesPerSecond(): number {
    this.evictOld();
    if (this.samples.length === 0) return 0;
    const total = this.samples.reduce((sum, s) => sum + s.bytes, 0);
    return (total / this.windowMs) * 1000;
  }

  recommendedFps(): FpsLevel {
    const bps = this.bytesPerSecond;
    const threshold = THRESHOLDS[this.currentFps];
    if (bps > threshold) {
      return STEP_DOWN[this.currentFps];
    }
    return this.currentFps;
  }

  shouldStepDown(): boolean {
    const now = Date.now();
    if (now - this.lastStepDownAt < this.cooldownMs) return false;
    return this.recommendedFps() !== this.currentFps;
  }

  applyRecommendation(level: FpsLevel): void {
    this.currentFps = level;
    this.lastStepDownAt = Date.now();
  }

  reset(): void {
    this.samples = [];
    this.currentFps = "high";
    this.lastStepDownAt = 0;
  }

  private evictOld(): void {
    const cutoff = Date.now() - this.windowMs;
    while (this.samples.length > 0 && this.samples[0].timestamp < cutoff) {
      this.samples.shift();
    }
  }
}
