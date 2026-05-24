# P4-M2: CDP Screencast Stream — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the existing CDP screencast backend (P2-M4) to the live editor frontend (P4-M1) via WebSocket streaming, delivering a canvas-based viewer with 3-second sliding buffer, adaptive FPS step-down, and viewport switching.

**Architecture:** ScreencastFrame events emitted by the backend `ScreencastSession` flow through the existing `EventRelay → Redis pubsub → WebSocket stream` pipeline to the frontend. The frontend intercepts ScreencastFrame events in `JobWebSocket`, routing them to a dedicated `screencastStore` (separate from `eventStore` to avoid bloating the timeline). A `FrameRingBuffer` holds 3 seconds of decoded frames for stutter resilience. A `<canvas>`-based `ScreencastCanvas` component renders the latest frame via `requestAnimationFrame`. A `BandwidthMonitor` tracks bytes/second and triggers adaptive FPS step-down (10→5→2→action-only) via a REST control endpoint. The backend worker watches a Redis key for FPS/viewport commands and adjusts the live `ScreencastSession` accordingly.

**Tech Stack:** React 19, TypeScript, Zustand, Vitest, `<canvas>` API, FastAPI, Redis pubsub

---

## File Structure

### Frontend — New Files
| File | Responsibility |
|------|---------------|
| `frontend/src/api/screencast-types.ts` | Domain types: `ViewportMode`, `FpsLevel`, `FrameEntry`, `ScreencastConfig` |
| `frontend/src/lib/frame-buffer.ts` | `FrameRingBuffer` — 3-sec sliding window of decoded frames + byte-rate tracking |
| `frontend/src/lib/bandwidth-monitor.ts` | `BandwidthMonitor` — tracks bytes/sec, recommends FPS level, cooldown on step-down |
| `frontend/src/stores/screencastStore.ts` | Zustand store: latest frame, viewport, FPS level, streaming status, bandwidth |
| `frontend/src/hooks/useScreencast.ts` | Hook: wires WS screencast callback → store → bandwidth monitor → auto-FPS control |
| `frontend/src/components/ScreencastCanvas.tsx` | `<canvas>` renderer: draws latest frame, "No signal" placeholder, aspect-ratio scaling |
| `frontend/src/components/ViewportSwitcher.tsx` | Desktop/Mobile toggle bar above the canvas |
| `frontend/src/__tests__/screencast-types.test.ts` | Type export tests |
| `frontend/src/__tests__/frame-buffer.test.ts` | FrameRingBuffer unit tests |
| `frontend/src/__tests__/bandwidth-monitor.test.ts` | BandwidthMonitor unit tests |
| `frontend/src/__tests__/screencastStore.test.ts` | Zustand store tests |
| `frontend/src/__tests__/ScreencastCanvas.test.tsx` | Canvas component tests |
| `frontend/src/__tests__/ViewportSwitcher.test.tsx` | Viewport switcher tests |
| `frontend/src/__tests__/useScreencast.test.ts` | Hook integration tests |

### Frontend — Modified Files
| File | Change |
|------|--------|
| `frontend/src/api/events.ts` | Add `ScreencastFrameEvent` interface + type guard + union member |
| `frontend/src/api/ws.ts` | Add `onScreencastFrame` callback routing in `onmessage` handler |
| `frontend/src/api/client.ts` | Add `setScreencastConfig(jobId, config)` method |
| `frontend/src/api/types.ts` | Add `ScreencastConfigRequest`, `ScreencastConfigResponse` types |
| `frontend/src/hooks/useJobStream.ts` | Wire `onScreencastFrame` callback from WS to screencast store |
| `frontend/src/pages/LiveEditorPage.tsx` | Replace placeholder with `ScreencastCanvas` + `ViewportSwitcher` |
| `frontend/src/__tests__/events.test.ts` | Add ScreencastFrame parse/guard tests |
| `frontend/src/__tests__/ws.test.ts` | Add ScreencastFrame routing tests |
| `frontend/src/__tests__/LiveEditorPage.test.tsx` | Update for screencast panel |

### Backend — New Files
| File | Responsibility |
|------|---------------|
| `e2e_agent/service/routers/screencast.py` | REST endpoint: `POST /api/jobs/{job_id}/screencast` — writes FPS/viewport config to Redis |
| `e2e_agent/service/workers/screencast_ctrl.py` | `ScreencastControlWatcher` — async task watching Redis key, applies FPS changes to session |
| `tests/test_screencast_ctrl.py` | Backend screencast control watcher tests |
| `tests/test_screencast_endpoint.py` | Backend REST endpoint tests |

### Backend — Modified Files
| File | Change |
|------|--------|
| `e2e_agent/cdp/frames.py` | Add `set_max_fps(fps)` method for dynamic FPS adjustment |
| `e2e_agent/cdp/session.py` | Add `set_fps(fps)` method, expose `sessions` registry |
| `e2e_agent/cdp/handlers.py` | Expose `sessions` dict for external access by control watcher |
| `e2e_agent/service/workers/relay.py` | Skip DB persistence for ScreencastFrame events (ephemeral) |
| `e2e_agent/service/routers/__init__.py` | Register `screencast_router` |
| `tests/test_cdp_frames.py` | Add `set_max_fps` tests |
| `tests/test_cdp_session.py` | Add `set_fps` tests |
| `tests/test_relay.py` | Add ScreencastFrame persistence-skip test |

---

## Tasks

### Task 1: ScreencastFrame frontend event type

**Files:**
- Modify: `frontend/src/api/events.ts`
- Test: `frontend/src/__tests__/events.test.ts`

- [ ] **Step 1: Write the failing test**

In `frontend/src/__tests__/events.test.ts`, add a test for the new ScreencastFrame event type and type guard:

```typescript
import {
  // ... existing imports ...
  isScreencastFrame,
} from "../api/events";

// Inside "parseEvent — all event types roundtrip" describe block:
it("ScreencastFrame", () => {
  const event = parseEvent(
    makeRaw({
      type: "ScreencastFrame",
      page_id: "page-1",
      jpeg_base64: "/9j/4AAQSkZJRg==",
      artifact_url: null,
      width: 1280,
      height: 720,
      timestamp_cdp: 1716500001.5,
    }),
  );
  expect(isScreencastFrame(event)).toBe(true);
  if (isScreencastFrame(event)) {
    expect(event.page_id).toBe("page-1");
    expect(event.jpeg_base64).toBe("/9j/4AAQSkZJRg==");
    expect(event.artifact_url).toBeNull();
    expect(event.width).toBe(1280);
    expect(event.height).toBe(720);
    expect(event.timestamp_cdp).toBe(1716500001.5);
  }
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/events.test.ts`
Expected: FAIL — `isScreencastFrame` is not exported from `../api/events`

- [ ] **Step 3: Write minimal implementation**

In `frontend/src/api/events.ts`, add the interface, union member, and type guard:

```typescript
export interface ScreencastFrameEvent extends BaseEvent {
  type: "ScreencastFrame";
  page_id: string;
  jpeg_base64: string | null;
  artifact_url: string | null;
  width: number;
  height: number;
  timestamp_cdp: number;
}
```

Add `ScreencastFrameEvent` to the `TypedJobEvent` union (before `GenericEvent`):

```typescript
export type TypedJobEvent =
  // ... existing members ...
  | ScreencastFrameEvent
  | GenericEvent;
```

Add the type guard:

```typescript
export function isScreencastFrame(e: TypedJobEvent): e is ScreencastFrameEvent {
  return e.type === "ScreencastFrame";
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/events.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/events.ts frontend/src/__tests__/events.test.ts
git commit -m "feat(p4-m2): add ScreencastFrameEvent type and type guard"
```

---

### Task 2: Screencast domain types

**Files:**
- Create: `frontend/src/api/screencast-types.ts`
- Create: `frontend/src/__tests__/screencast-types.test.ts`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/screencast-types.test.ts`:

```typescript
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/screencast-types.test.ts`
Expected: FAIL — module `../api/screencast-types` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/api/screencast-types.ts`:

```typescript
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/screencast-types.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/screencast-types.ts frontend/src/__tests__/screencast-types.test.ts
git commit -m "feat(p4-m2): add screencast domain types and FPS-level mapping"
```

---

### Task 3: FrameRingBuffer

**Files:**
- Create: `frontend/src/lib/frame-buffer.ts`
- Create: `frontend/src/__tests__/frame-buffer.test.ts`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/frame-buffer.test.ts`:

```typescript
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/frame-buffer.test.ts`
Expected: FAIL — `../lib/frame-buffer` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/lib/frame-buffer.ts`:

```typescript
import type { FrameEntry } from "../api/screencast-types";

export class FrameRingBuffer {
  private frames: FrameEntry[] = [];
  private _totalBytes = 0;
  private readonly bufferMs: number;
  private readonly maxFrames: number;

  constructor(bufferDurationMs: number, maxFrames = 100) {
    this.bufferMs = bufferDurationMs;
    this.maxFrames = maxFrames;
  }

  push(frame: FrameEntry): void {
    this._totalBytes += frame.byteSize;
    this.frames.push(frame);
    this.evict();
  }

  latest(): FrameEntry | null {
    return this.frames.length > 0 ? this.frames[this.frames.length - 1] : null;
  }

  clear(): void {
    this.frames = [];
  }

  get size(): number {
    return this.frames.length;
  }

  get totalBytesReceived(): number {
    return this._totalBytes;
  }

  byteRate(windowMs: number): number {
    if (this.frames.length === 0) return 0;
    const now = Date.now();
    const cutoff = now - windowMs;
    let bytes = 0;
    for (const f of this.frames) {
      if (f.timestamp >= cutoff) bytes += f.byteSize;
    }
    return windowMs > 0 ? (bytes / windowMs) * 1000 : 0;
  }

  private evict(): void {
    const cutoff = Date.now() - this.bufferMs;
    while (this.frames.length > 0 && this.frames[0].timestamp < cutoff) {
      this.frames.shift();
    }
    while (this.frames.length > this.maxFrames) {
      this.frames.shift();
    }
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/frame-buffer.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/frame-buffer.ts frontend/src/__tests__/frame-buffer.test.ts
git commit -m "feat(p4-m2): FrameRingBuffer with 3-sec sliding window and byte-rate tracking"
```

---

### Task 4: BandwidthMonitor

**Files:**
- Create: `frontend/src/lib/bandwidth-monitor.ts`
- Create: `frontend/src/__tests__/bandwidth-monitor.test.ts`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/bandwidth-monitor.test.ts`:

```typescript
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
    const mon = new BandwidthMonitor();
    // Push enough data to exceed 200KB/s
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(25000); // 250KB over 1s = 250KB/s
    }
    expect(mon.recommendedFps()).toBe("medium");
  });

  it("recommends low when bandwidth > 150 KB/s at medium FPS", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ currentFps: "medium" });
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(20000); // 200KB over 1s
    }
    expect(mon.recommendedFps()).toBe("low");
  });

  it("recommends action-only when bandwidth > 100 KB/s at low FPS", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ currentFps: "low" });
    for (let i = 0; i < 10; i++) {
      vi.setSystemTime(new Date(i * 100));
      mon.recordBytes(15000); // 150KB over 1s
    }
    expect(mon.recommendedFps()).toBe("action-only");
  });

  it("respects cooldown — no recommendation change within cooldownMs", () => {
    vi.setSystemTime(new Date(0));
    const mon = new BandwidthMonitor({ cooldownMs: 5000 });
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/bandwidth-monitor.test.ts`
Expected: FAIL — `../lib/bandwidth-monitor` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/lib/bandwidth-monitor.ts`:

```typescript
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/bandwidth-monitor.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/bandwidth-monitor.ts frontend/src/__tests__/bandwidth-monitor.test.ts
git commit -m "feat(p4-m2): BandwidthMonitor with adaptive FPS step-down and cooldown"
```

---

### Task 5: Screencast Zustand store

**Files:**
- Create: `frontend/src/stores/screencastStore.ts`
- Create: `frontend/src/__tests__/screencastStore.test.ts`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/screencastStore.test.ts`:

```typescript
import { describe, it, expect, beforeEach } from "vitest";
import { useScreencastStore } from "../stores/screencastStore";
import type { FrameEntry } from "../api/screencast-types";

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

describe("screencastStore", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
  });

  it("initial state matches defaults", () => {
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
    expect(state.viewport).toBe("desktop");
    expect(state.fpsLevel).toBe("high");
    expect(state.isStreaming).toBe(false);
    expect(state.bytesPerSecond).toBe(0);
  });

  it("pushFrame updates latestFrame and sets streaming true", () => {
    const frame = makeFrame();
    useScreencastStore.getState().pushFrame(frame);
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBe(frame);
    expect(state.isStreaming).toBe(true);
  });

  it("pushFrame increments frameCount", () => {
    useScreencastStore.getState().pushFrame(makeFrame());
    useScreencastStore.getState().pushFrame(makeFrame());
    expect(useScreencastStore.getState().frameCount).toBe(2);
  });

  it("setViewport updates viewport", () => {
    useScreencastStore.getState().setViewport("mobile");
    expect(useScreencastStore.getState().viewport).toBe("mobile");
  });

  it("setFpsLevel updates fpsLevel", () => {
    useScreencastStore.getState().setFpsLevel("low");
    expect(useScreencastStore.getState().fpsLevel).toBe("low");
  });

  it("setBytesPerSecond updates the rate", () => {
    useScreencastStore.getState().setBytesPerSecond(150000);
    expect(useScreencastStore.getState().bytesPerSecond).toBe(150000);
  });

  it("setStreaming updates isStreaming", () => {
    useScreencastStore.getState().setStreaming(true);
    expect(useScreencastStore.getState().isStreaming).toBe(true);
    useScreencastStore.getState().setStreaming(false);
    expect(useScreencastStore.getState().isStreaming).toBe(false);
  });

  it("clear resets all state to defaults", () => {
    useScreencastStore.getState().pushFrame(makeFrame());
    useScreencastStore.getState().setViewport("mobile");
    useScreencastStore.getState().setFpsLevel("low");
    useScreencastStore.getState().clear();
    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
    expect(state.viewport).toBe("desktop");
    expect(state.fpsLevel).toBe("high");
    expect(state.isStreaming).toBe(false);
    expect(state.frameCount).toBe(0);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/screencastStore.test.ts`
Expected: FAIL — `../stores/screencastStore` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/stores/screencastStore.ts`:

```typescript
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/screencastStore.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/stores/screencastStore.ts frontend/src/__tests__/screencastStore.test.ts
git commit -m "feat(p4-m2): screencast Zustand store for frame, viewport, and FPS state"
```

---

### Task 6: JobWebSocket screencast routing

**Files:**
- Modify: `frontend/src/api/ws.ts`
- Modify: `frontend/src/__tests__/ws.test.ts`

- [ ] **Step 1: Write the failing test**

Add to `frontend/src/__tests__/ws.test.ts` inside the `describe("JobWebSocket")` block:

```typescript
// -----------------------------------------------------------------------
// 8. ScreencastFrame events route to onScreencastFrame callback
// -----------------------------------------------------------------------

it("routes ScreencastFrame events to onScreencastFrame callback", async () => {
  const { JobWebSocket } = await import("../api/ws");
  const onEvent = vi.fn();
  const onScreencast = vi.fn();
  const ws = new JobWebSocket();
  ws.connect("job-1", "tok", onEvent, undefined, onScreencast);

  const mock = MockWebSocket.instances[0];
  mock.simulateOpen();

  const frame = makeRaw({
    type: "ScreencastFrame",
    page_id: "page-1",
    jpeg_base64: "/9j/4AAQ",
    artifact_url: null,
    width: 1280,
    height: 720,
    timestamp_cdp: 1000,
  });
  mock.simulateMessage(frame);

  expect(onScreencast).toHaveBeenCalledTimes(1);
  expect(onScreencast.mock.calls[0][0].type).toBe("ScreencastFrame");
  expect(onEvent).not.toHaveBeenCalled();
});

it("non-ScreencastFrame events still go to onEvent when onScreencastFrame is set", async () => {
  const { JobWebSocket } = await import("../api/ws");
  const onEvent = vi.fn();
  const onScreencast = vi.fn();
  const ws = new JobWebSocket();
  ws.connect("job-1", "tok", onEvent, undefined, onScreencast);

  const mock = MockWebSocket.instances[0];
  mock.simulateOpen();

  mock.simulateMessage(makeRaw({ type: "JobStarted", mode: "run" }));

  expect(onEvent).toHaveBeenCalledTimes(1);
  expect(onScreencast).not.toHaveBeenCalled();
});

it("ScreencastFrame falls through to onEvent when no onScreencastFrame provided", async () => {
  const { JobWebSocket } = await import("../api/ws");
  const onEvent = vi.fn();
  const ws = new JobWebSocket();
  ws.connect("job-1", "tok", onEvent);

  const mock = MockWebSocket.instances[0];
  mock.simulateOpen();

  const frame = makeRaw({
    type: "ScreencastFrame",
    page_id: "page-1",
    jpeg_base64: "/9j/4AAQ",
    artifact_url: null,
    width: 1280,
    height: 720,
    timestamp_cdp: 1000,
  });
  mock.simulateMessage(frame);

  expect(onEvent).toHaveBeenCalledTimes(1);
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/ws.test.ts`
Expected: FAIL — `connect` does not accept 5th argument, ScreencastFrame not routed

- [ ] **Step 3: Write minimal implementation**

Modify `frontend/src/api/ws.ts`:

Add `onScreencastFrame` callback field and parameter:

```typescript
private onScreencastFrame: ((event: TypedJobEvent) => void) | null = null;
```

Update `connect` signature to accept an optional 5th parameter:

```typescript
connect(
  jobId: string,
  token: string,
  onEvent: (event: TypedJobEvent) => void,
  onStateChange?: (state: ConnectionState) => void,
  onScreencastFrame?: (event: TypedJobEvent) => void,
): void {
  this.disconnect();
  this.jobId = jobId;
  this.token = token;
  this.onEvent = onEvent;
  this.onStateChange = onStateChange ?? null;
  this.onScreencastFrame = onScreencastFrame ?? null;
  this.intentionalClose = false;
  this.retryCount = 0;
  this.openSocket();
}
```

Update `onmessage` handler in `openSocket` to route ScreencastFrame:

```typescript
this.ws.onmessage = (ev: MessageEvent) => {
  try {
    const event = parseEvent(ev.data);
    if (event.type === "ScreencastFrame" && this.onScreencastFrame) {
      this.onScreencastFrame(event);
    } else {
      this.onEvent?.(event);
    }
  } catch {
    /* skip malformed messages */
  }
};
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/ws.test.ts`
Expected: PASS (all 13 tests)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/ws.ts frontend/src/__tests__/ws.test.ts
git commit -m "feat(p4-m2): route ScreencastFrame events to dedicated callback in JobWebSocket"
```

---

### Task 7: ScreencastCanvas component

**Files:**
- Create: `frontend/src/components/ScreencastCanvas.tsx`
- Create: `frontend/src/__tests__/ScreencastCanvas.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/ScreencastCanvas.test.tsx`:

```typescript
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import type { FrameEntry } from "../api/screencast-types";

describe("ScreencastCanvas", () => {
  it("renders 'No signal' placeholder when frame is null", () => {
    render(<ScreencastCanvas frame={null} />);
    expect(screen.getByText("No signal")).toBeInTheDocument();
  });

  it("renders a canvas element when frame is provided", () => {
    const frame: FrameEntry = {
      jpeg_base64: "/9j/4AAQSkZJRg==",
      width: 1280,
      height: 720,
      timestamp: Date.now(),
      byteSize: 14,
    };
    const { container } = render(<ScreencastCanvas frame={frame} />);
    const canvas = container.querySelector("canvas");
    expect(canvas).toBeInTheDocument();
  });

  it("applies correct CSS classes for layout", () => {
    const { container } = render(<ScreencastCanvas frame={null} />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("bg-gray-900");
  });

  it("canvas has data-testid for e2e targeting", () => {
    const frame: FrameEntry = {
      jpeg_base64: "/9j/4AAQSkZJRg==",
      width: 1280,
      height: 720,
      timestamp: Date.now(),
      byteSize: 14,
    };
    render(<ScreencastCanvas frame={frame} />);
    expect(screen.getByTestId("screencast-canvas")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/ScreencastCanvas.test.tsx`
Expected: FAIL — `../components/ScreencastCanvas` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/components/ScreencastCanvas.tsx`:

```tsx
import { useCallback, useEffect, useRef } from "react";
import type { FrameEntry } from "../api/screencast-types";

interface ScreencastCanvasProps {
  frame: FrameEntry | null;
}

export function ScreencastCanvas({ frame }: ScreencastCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const drawFrame = useCallback((entry: FrameEntry) => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const img = new Image();
    img.onload = () => {
      const container = containerRef.current;
      if (!container) return;
      const { clientWidth, clientHeight } = container;
      canvas.width = clientWidth;
      canvas.height = clientHeight;

      const scale = Math.min(
        clientWidth / entry.width,
        clientHeight / entry.height,
      );
      const w = entry.width * scale;
      const h = entry.height * scale;
      const x = (clientWidth - w) / 2;
      const y = (clientHeight - h) / 2;

      ctx.fillStyle = "#111827";
      ctx.fillRect(0, 0, clientWidth, clientHeight);
      ctx.drawImage(img, x, y, w, h);
    };
    img.src = `data:image/jpeg;base64,${entry.jpeg_base64}`;
  }, []);

  useEffect(() => {
    if (frame) {
      drawFrame(frame);
    }
  }, [frame, drawFrame]);

  if (!frame) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-gray-900 text-gray-500">
        <div className="text-center">
          <p className="text-lg">No signal</p>
          <p className="text-sm">Waiting for screencast frames...</p>
        </div>
      </div>
    );
  }

  return (
    <div ref={containerRef} className="h-full w-full bg-gray-900">
      <canvas
        ref={canvasRef}
        data-testid="screencast-canvas"
        aria-label="Live browser screencast"
        className="h-full w-full"
      />
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/ScreencastCanvas.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ScreencastCanvas.tsx frontend/src/__tests__/ScreencastCanvas.test.tsx
git commit -m "feat(p4-m2): ScreencastCanvas component with aspect-ratio scaling and placeholder"
```

---

### Task 8: ViewportSwitcher component

**Files:**
- Create: `frontend/src/components/ViewportSwitcher.tsx`
- Create: `frontend/src/__tests__/ViewportSwitcher.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/ViewportSwitcher.test.tsx`:

```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ViewportSwitcher } from "../components/ViewportSwitcher";

describe("ViewportSwitcher", () => {
  it("renders Desktop and Mobile buttons", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} />,
    );
    expect(screen.getByRole("button", { name: /desktop/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /mobile/i })).toBeInTheDocument();
  });

  it("highlights the active viewport", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} />,
    );
    const desktop = screen.getByRole("button", { name: /desktop/i });
    expect(desktop.className).toContain("bg-blue-600");
  });

  it("calls onChange with 'mobile' when Mobile is clicked", () => {
    const onChange = vi.fn();
    render(
      <ViewportSwitcher active="desktop" onChange={onChange} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /mobile/i }));
    expect(onChange).toHaveBeenCalledWith("mobile");
  });

  it("calls onChange with 'desktop' when Desktop is clicked", () => {
    const onChange = vi.fn();
    render(
      <ViewportSwitcher active="mobile" onChange={onChange} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /desktop/i }));
    expect(onChange).toHaveBeenCalledWith("desktop");
  });

  it("displays FPS level badge when provided", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="medium" />,
    );
    expect(screen.getByText("5 FPS")).toBeInTheDocument();
  });

  it("displays FPS badge for all levels", () => {
    const { rerender } = render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="high" />,
    );
    expect(screen.getByText("10 FPS")).toBeInTheDocument();

    rerender(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="low" />,
    );
    expect(screen.getByText("2 FPS")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/ViewportSwitcher.test.tsx`
Expected: FAIL — `../components/ViewportSwitcher` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/components/ViewportSwitcher.tsx`:

```tsx
import type { FpsLevel, ViewportMode } from "../api/screencast-types";
import { fpsLevelToNumber } from "../api/screencast-types";

interface ViewportSwitcherProps {
  active: ViewportMode;
  onChange: (viewport: ViewportMode) => void;
  fpsLevel?: FpsLevel;
}

const VIEWPORTS: { mode: ViewportMode; label: string }[] = [
  { mode: "desktop", label: "Desktop" },
  { mode: "mobile", label: "Mobile" },
];

export function ViewportSwitcher({
  active,
  onChange,
  fpsLevel,
}: ViewportSwitcherProps) {
  return (
    <div className="flex items-center gap-2 border-b bg-gray-800 px-3 py-1.5">
      <div className="flex rounded bg-gray-700" role="group">
        {VIEWPORTS.map(({ mode, label }) => (
          <button
            key={mode}
            role="button"
            onClick={() => onChange(mode)}
            className={`px-3 py-1 text-xs font-medium transition-colors ${
              active === mode
                ? "bg-blue-600 text-white"
                : "text-gray-400 hover:text-gray-200"
            } ${mode === "desktop" ? "rounded-l" : "rounded-r"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {fpsLevel && (
        <span className="ml-auto text-xs text-gray-500">
          {fpsLevelToNumber(fpsLevel) > 0
            ? `${fpsLevelToNumber(fpsLevel)} FPS`
            : "Action only"}
        </span>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/ViewportSwitcher.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ViewportSwitcher.tsx frontend/src/__tests__/ViewportSwitcher.test.tsx
git commit -m "feat(p4-m2): ViewportSwitcher component with desktop/mobile toggle and FPS badge"
```

---

### Task 9: Screencast API client method

**Files:**
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/__tests__/client.test.ts`

- [ ] **Step 1: Write the failing test**

Add to `frontend/src/__tests__/client.test.ts` inside the existing `describe("ApiClient")` block (uses the same `globalThis.fetch` mock pattern as the other tests):

```typescript
it("setScreencastConfig sends POST with fps_level and viewport", async () => {
  const { ApiClient } = await import("../api/client");
  const client = new ApiClient();
  client.setToken("test-jwt");

  globalThis.fetch = vi.fn().mockResolvedValue({
    ok: true,
    json: () => Promise.resolve({ status: "applied" }),
  });

  const result = await client.setScreencastConfig("job-1", {
    fps_level: "medium",
    viewport: "mobile",
  });
  expect(result.status).toBe("applied");

  expect(globalThis.fetch).toHaveBeenCalledWith(
    "/api/jobs/job-1/screencast",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ fps_level: "medium", viewport: "mobile" }),
    }),
  );
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: FAIL — `setScreencastConfig` is not a function on `ApiClient`

- [ ] **Step 3: Write minimal implementation**

In `frontend/src/api/types.ts`, add (using the stricter types from `screencast-types.ts`):

```typescript
import type { FpsLevel, ViewportMode } from "./screencast-types";

export interface ScreencastConfigRequest {
  fps_level: FpsLevel;
  viewport: ViewportMode;
}

export interface ScreencastConfigResponse {
  status: string;
}
```

In `frontend/src/api/client.ts`, add the import and method:

Add `ScreencastConfigRequest` and `ScreencastConfigResponse` to the import from `./types`.

Add the method to `ApiClient`:

```typescript
setScreencastConfig(
  jobId: string,
  config: ScreencastConfigRequest,
): Promise<ScreencastConfigResponse> {
  return this.request(`/api/jobs/${jobId}/screencast`, {
    method: "POST",
    body: JSON.stringify(config),
  });
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/client.ts frontend/src/api/types.ts frontend/src/__tests__/client.test.ts
git commit -m "feat(p4-m2): add setScreencastConfig API client method"
```

---

### Task 10: useScreencast hook

**Files:**
- Create: `frontend/src/hooks/useScreencast.ts`
- Create: `frontend/src/__tests__/useScreencast.test.ts`

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/useScreencast.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useScreencastStore } from "../stores/screencastStore";

vi.mock("../api/client", () => ({
  api: {
    setScreencastConfig: vi.fn().mockResolvedValue({ status: "applied" }),
  },
}));

describe("useScreencast", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
  });

  it("handleFrame pushes frame to screencast store", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { result } = renderHook(() => useScreencast());

    act(() => {
      result.current.handleFrame({
        event_id: "e1",
        seq: 1,
        type: "ScreencastFrame",
        parent_event_id: null,
        job_id: "job-1",
        flow_id: null,
        subagent: null,
        timestamp: 1000,
        level: "debug",
        schema_version: 1,
        event_version: 1,
        page_id: "page-1",
        jpeg_base64: "/9j/4AAQ",
        artifact_url: null,
        width: 1280,
        height: 720,
        timestamp_cdp: 1000,
      });
    });

    const state = useScreencastStore.getState();
    expect(state.latestFrame).not.toBeNull();
    expect(state.latestFrame?.width).toBe(1280);
    expect(state.isStreaming).toBe(true);
  });

  it("handleFrame ignores frames with null jpeg_base64", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { result } = renderHook(() => useScreencast());

    act(() => {
      result.current.handleFrame({
        event_id: "e1",
        seq: 1,
        type: "ScreencastFrame",
        parent_event_id: null,
        job_id: "job-1",
        flow_id: null,
        subagent: null,
        timestamp: 1000,
        level: "debug",
        schema_version: 1,
        event_version: 1,
        page_id: "page-1",
        jpeg_base64: null,
        artifact_url: "/some/path",
        width: 1280,
        height: 720,
        timestamp_cdp: 1000,
      });
    });

    const state = useScreencastStore.getState();
    expect(state.latestFrame).toBeNull();
  });

  it("changeViewport updates store and calls API", async () => {
    const { api } = await import("../api/client");
    const { useScreencast } = await import("../hooks/useScreencast");
    const { result } = renderHook(() => useScreencast("job-1"));

    await act(async () => {
      await result.current.changeViewport("mobile");
    });

    expect(useScreencastStore.getState().viewport).toBe("mobile");
    expect(api.setScreencastConfig).toHaveBeenCalledWith("job-1", {
      fps_level: "high",
      viewport: "mobile",
    });
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/useScreencast.test.ts`
Expected: FAIL — `../hooks/useScreencast` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/hooks/useScreencast.ts`:

```typescript
import { useCallback, useRef } from "react";
import { api } from "../api/client";
import type { TypedJobEvent, ScreencastFrameEvent } from "../api/events";
import { isScreencastFrame } from "../api/events";
import type { FrameEntry, ViewportMode } from "../api/screencast-types";
import { BandwidthMonitor } from "../lib/bandwidth-monitor";
import { useScreencastStore } from "../stores/screencastStore";

export function useScreencast(jobId?: string) {
  const pushFrame = useScreencastStore((s) => s.pushFrame);
  const setViewport = useScreencastStore((s) => s.setViewport);
  const setFpsLevel = useScreencastStore((s) => s.setFpsLevel);
  const setBytesPerSecond = useScreencastStore((s) => s.setBytesPerSecond);
  const fpsLevel = useScreencastStore((s) => s.fpsLevel);
  const viewport = useScreencastStore((s) => s.viewport);
  const monitorRef = useRef(new BandwidthMonitor());

  const handleFrame = useCallback(
    (event: TypedJobEvent) => {
      if (!isScreencastFrame(event)) return;
      const e = event as ScreencastFrameEvent;
      if (!e.jpeg_base64) return;

      // Track full base64 string length (actual WS bytes), not decoded size
      const byteSize = e.jpeg_base64.length;
      const entry: FrameEntry = {
        jpeg_base64: e.jpeg_base64,
        width: e.width,
        height: e.height,
        timestamp: Date.now(),
        byteSize,
      };
      pushFrame(entry);

      const monitor = monitorRef.current;
      monitor.recordBytes(byteSize);
      setBytesPerSecond(monitor.bytesPerSecond);

      if (monitor.shouldStepDown() && jobId) {
        const recommended = monitor.recommendedFps();
        monitor.applyRecommendation(recommended);
        setFpsLevel(recommended);
        api
          .setScreencastConfig(jobId, {
            fps_level: recommended,
            viewport: useScreencastStore.getState().viewport,
          })
          .catch(() => {});
      }
    },
    [jobId, pushFrame, setBytesPerSecond, setFpsLevel],
  );

  const changeViewport = useCallback(
    async (newViewport: ViewportMode) => {
      setViewport(newViewport);
      if (jobId) {
        await api.setScreencastConfig(jobId, {
          fps_level: useScreencastStore.getState().fpsLevel,
          viewport: newViewport,
        });
      }
    },
    [jobId, setViewport],
  );

  return { handleFrame, changeViewport, fpsLevel, viewport };
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/useScreencast.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/hooks/useScreencast.ts frontend/src/__tests__/useScreencast.test.ts
git commit -m "feat(p4-m2): useScreencast hook wiring frame handling and adaptive FPS control"
```

---

### Task 11: Wire useJobStream to screencast store

**Files:**
- Modify: `frontend/src/hooks/useJobStream.ts`
- Modify: `frontend/src/__tests__/useJobStream.test.ts`

- [ ] **Step 1: Write the failing test**

Add to `frontend/src/__tests__/useJobStream.test.ts`. This test verifies the screencast callback is wired correctly by spying on the `JobWebSocket.prototype.connect` method:

```typescript
it("passes an onScreencastFrame callback as 5th argument to JobWebSocket.connect", async () => {
  const { JobWebSocket } = await import("../api/ws");
  const connectSpy = vi.spyOn(JobWebSocket.prototype, "connect");

  const { useJobStream } = await import("../hooks/useJobStream");
  const { renderHook } = await import("@testing-library/react");

  renderHook(() => useJobStream("job-1"));

  // Wait for the async token fetch to resolve
  await vi.waitFor(() => {
    expect(connectSpy).toHaveBeenCalled();
  });

  // Verify 5th argument (onScreencastFrame callback) was passed
  const args = connectSpy.mock.calls[0];
  expect(args.length).toBeGreaterThanOrEqual(5);
  expect(typeof args[4]).toBe("function");

  connectSpy.mockRestore();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/useJobStream.test.ts`
Expected: FAIL — `connect` is called with only 4 args

- [ ] **Step 3: Write minimal implementation**

Modify `frontend/src/hooks/useJobStream.ts` to import `useScreencast` and pass the `handleFrame` callback:

```typescript
import { useEffect, useRef } from "react";
import { api } from "../api/client";
import { JobWebSocket } from "../api/ws";
import { useEventStore } from "../stores/eventStore";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "./useScreencast";

export function useJobStream(jobId: string | undefined): void {
  const addEvent = useEventStore((s) => s.addEvent);
  const setConnected = useEventStore((s) => s.setConnected);
  const clear = useEventStore((s) => s.clear);
  const clearScreencast = useScreencastStore((s) => s.clear);
  const { handleFrame } = useScreencast(jobId);
  const wsRef = useRef<JobWebSocket | null>(null);

  useEffect(() => {
    if (!jobId) return;

    clear();
    clearScreencast();
    let cancelled = false;
    const client = new JobWebSocket();
    wsRef.current = client;

    async function connect() {
      try {
        const { token } = await api.getWsToken(jobId!);
        if (cancelled) return;
        client.connect(
          jobId!,
          token,
          (event) => addEvent(event),
          (state) => setConnected(state === "connected"),
          (event) => handleFrame(event),
        );
      } catch {
        // Token fetch failed — stay disconnected
      }
    }

    connect();

    return () => {
      cancelled = true;
      client.disconnect();
      wsRef.current = null;
    };
  }, [jobId, addEvent, setConnected, clear, clearScreencast, handleFrame]);
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/useJobStream.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/hooks/useJobStream.ts frontend/src/__tests__/useJobStream.test.ts
git commit -m "feat(p4-m2): wire useJobStream to pass screencast frames to useScreencast"
```

---

### Task 12: LiveEditorPage integration

**Files:**
- Modify: `frontend/src/pages/LiveEditorPage.tsx`
- Modify: `frontend/src/__tests__/LiveEditorPage.test.tsx`

- [ ] **Step 1: Write the failing test**

Add to `frontend/src/__tests__/LiveEditorPage.test.tsx` inside the existing test suite (which already provides `MemoryRouter`, `QueryClientProvider`, and mock `api` context via the test setup used by other LiveEditorPage tests):

```typescript
it("renders ScreencastCanvas in the right panel instead of placeholder", async () => {
  // Use the same render wrapper from the existing LiveEditorPage tests
  // that provides: MemoryRouter with /jobs/:jobId/live, QueryClientProvider, mocked api
  render(
    <MemoryRouter initialEntries={["/jobs/job-1/live"]}>
      <QueryClientProvider client={queryClient}>
        <Routes>
          <Route path="/jobs/:jobId/live" element={<LiveEditorPage />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>
  );
  // The old placeholder text should be gone
  expect(screen.queryByText("CDP screencast — coming in P4-M2")).not.toBeInTheDocument();
  // The "No signal" placeholder from ScreencastCanvas should be visible
  await screen.findByText("No signal");
});

it("renders ViewportSwitcher with Desktop and Mobile buttons", async () => {
  render(
    <MemoryRouter initialEntries={["/jobs/job-1/live"]}>
      <QueryClientProvider client={queryClient}>
        <Routes>
          <Route path="/jobs/:jobId/live" element={<LiveEditorPage />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>
  );
  await screen.findByRole("button", { name: /desktop/i });
  expect(screen.getByRole("button", { name: /mobile/i })).toBeInTheDocument();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx`
Expected: FAIL — placeholder text still present, "No signal" not found

- [ ] **Step 3: Write minimal implementation**

In `frontend/src/pages/LiveEditorPage.tsx`, add imports and replace the placeholder:

Add imports at the top:

```typescript
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import { ViewportSwitcher } from "../components/ViewportSwitcher";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "../hooks/useScreencast";
```

Add store selectors and hook inside the component:

```typescript
const latestFrame = useScreencastStore((s) => s.latestFrame);
const setStreaming = useScreencastStore((s) => s.setStreaming);
const { changeViewport, fpsLevel, viewport } = useScreencast(jobId);
```

Add an effect to stop streaming when the job reaches a terminal state:

```typescript
useEffect(() => {
  const isTerminal = job?.status === "completed" || job?.status === "failed" || job?.status === "cancelled";
  if (isTerminal) {
    setStreaming(false);
  }
}, [job?.status, setStreaming]);
```

Replace the right panel placeholder div (lines 142-148):

```tsx
{/* Right: Screencast */}
<div className="flex w-1/2 flex-col">
  <ViewportSwitcher
    active={viewport}
    onChange={changeViewport}
    fpsLevel={fpsLevel}
  />
  <div className="min-h-0 flex-1">
    <ScreencastCanvas frame={latestFrame} />
  </div>
</div>
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/LiveEditorPage.tsx frontend/src/__tests__/LiveEditorPage.test.tsx
git commit -m "feat(p4-m2): replace screencast placeholder with ScreencastCanvas and ViewportSwitcher"
```

---

### Task 13: Backend — FrameBuffer dynamic FPS

**Files:**
- Modify: `e2e_agent/cdp/frames.py`
- Modify: `tests/test_cdp_frames.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_frames.py`:

```python
def test_set_max_fps_changes_throttle_interval(self):
    """set_max_fps updates the minimum interval between accepted frames."""
    buf = FrameBuffer(max_fps=2.0)
    assert buf._min_interval == pytest.approx(0.5)

    buf.set_max_fps(10.0)
    assert buf._min_interval == pytest.approx(0.1)

def test_set_max_fps_zero_disables_throttle(self):
    """set_max_fps(0) sets interval to 0, accepting all frames."""
    buf = FrameBuffer(max_fps=10.0)
    buf.set_max_fps(0)
    assert buf._min_interval == 0.0

def test_set_max_fps_affects_should_accept(self):
    """After set_max_fps, should_accept uses the new interval."""
    buf = FrameBuffer(max_fps=1.0)  # 1 FPS = 1.0s interval
    buf.accept("AAAA", now=0.0)

    # At 0.5s: too early for 1 FPS
    assert not buf.should_accept(now=0.5)

    # Change to 5 FPS = 0.2s interval
    buf.set_max_fps(5.0)

    # At 0.5s: now OK for 5 FPS (0.5 > 0.2)
    assert buf.should_accept(now=0.5)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cdp_frames.py -k "set_max_fps" -v`
Expected: FAIL — `FrameBuffer` has no attribute `set_max_fps`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/cdp/frames.py` in the `FrameBuffer` class:

```python
def set_max_fps(self, fps: float) -> None:
    self._min_interval = 1.0 / fps if fps > 0 else 0.0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cdp_frames.py -k "set_max_fps" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/frames.py tests/test_cdp_frames.py
git commit -m "feat(p4-m2): add set_max_fps to FrameBuffer for dynamic FPS adjustment"
```

---

### Task 14: Backend — ScreencastSession dynamic FPS

**Files:**
- Modify: `e2e_agent/cdp/session.py`
- Modify: `tests/test_cdp_session.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_session.py`:

```python
async def test_set_fps_delegates_to_frame_buffer(
    mock_cdp_client, bus
):
    """set_fps updates the underlying FrameBuffer's max FPS."""
    config = ScreencastConfig(max_fps=2.0)
    session = ScreencastSession(
        client=mock_cdp_client, config=config, bus=bus, page_id="p1"
    )
    await session.start()

    session.set_fps(10.0)

    # The FrameBuffer's min interval should now be 0.1s (10 FPS)
    assert session._buffer._min_interval == pytest.approx(0.1)

async def test_set_fps_on_inactive_session_still_works(
    mock_cdp_client, bus
):
    """set_fps can be called even before start — pre-configures the buffer."""
    config = ScreencastConfig(max_fps=2.0)
    session = ScreencastSession(
        client=mock_cdp_client, config=config, bus=bus, page_id="p1"
    )
    session.set_fps(5.0)
    assert session._buffer._min_interval == pytest.approx(0.2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cdp_session.py -k "set_fps" -v`
Expected: FAIL — `ScreencastSession` has no attribute `set_fps`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/cdp/session.py` in the `ScreencastSession` class:

```python
def set_fps(self, fps: float) -> None:
    self._buffer.set_max_fps(fps)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cdp_session.py -k "set_fps" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/session.py tests/test_cdp_session.py
git commit -m "feat(p4-m2): add set_fps to ScreencastSession for dynamic FPS control"
```

---

### Task 15: Backend — ScreencastFrame persistence filter

**Files:**
- Modify: `e2e_agent/service/workers/relay.py`
- Modify: `tests/test_relay.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_relay.py`:

```python
from e2e_agent.events import ScreencastFrame

async def test_screencast_frame_not_persisted_to_db(
    relay, session_factory, redis_mock
):
    """ScreencastFrame events are published to Redis but NOT persisted to DB."""
    frame = ScreencastFrame(
        event_id="sf-1",
        seq=1,
        parent_event_id=None,
        job_id="job-1",
        flow_id=None,
        subagent=None,
        timestamp=1000.0,
        level="debug",
        page_id="page-1",
        jpeg_base64="/9j/4AAQ",
        width=1280,
        height=720,
        timestamp_cdp=1000.0,
    )
    relay.handler(frame)
    await relay.stop()
    await relay.run()

    # Should be published to Redis
    assert redis_mock.publish_calls >= 1

    # Should NOT be persisted to DB
    async with session_factory() as session:
        from e2e_agent.service.models import EventRow
        from sqlalchemy import select
        result = await session.execute(
            select(EventRow).where(EventRow.event_id == "sf-1")
        )
        assert result.scalar_one_or_none() is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_relay.py -k "screencast_frame_not_persisted" -v`
Expected: FAIL — ScreencastFrame IS persisted to DB

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/service/workers/relay.py` — add import and skip persistence for ScreencastFrame:

Add import at top:

```python
from e2e_agent.events import Event, ScreencastFrame
```

Update the `run` method to skip DB persistence for ScreencastFrame:

```python
async def run(self) -> None:
    while True:
        event = await self._queue.get()
        if event is None:
            break
        try:
            await self._publish(event)
        except Exception:
            logger.exception("Failed to publish event %s", event.event_id)
        if not isinstance(event, ScreencastFrame):
            try:
                await self._persist(event)
            except Exception:
                logger.exception("Failed to persist event %s", event.event_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_relay.py -k "screencast_frame_not_persisted" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/workers/relay.py tests/test_relay.py
git commit -m "feat(p4-m2): skip DB persistence for ephemeral ScreencastFrame events"
```

---

### Task 16: Backend — Screencast control REST endpoint

**Files:**
- Create: `e2e_agent/service/routers/screencast.py`
- Create: `tests/test_screencast_endpoint.py`
- Modify: `e2e_agent/service/routers/__init__.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_screencast_endpoint.py`. Uses FastAPI dependency overrides (same pattern as existing endpoint tests) instead of function patching:

```python
import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

from e2e_agent.service.routers.screencast import screencast_router
from e2e_agent.service.auth.deps import require_active_user
from e2e_agent.service.deps import get_db, get_redis


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = "00000000-0000-0000-0000-000000000099"
    return user


@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.set = AsyncMock()
    return redis


@pytest.fixture
def app(mock_user, mock_redis):
    """FastAPI app with dependency overrides for isolated testing."""
    from e2e_agent.service.routers.deps import load_user_job

    app = FastAPI()
    app.include_router(screencast_router, prefix="/api")

    mock_job = MagicMock()
    mock_job.id = "00000000-0000-0000-0000-000000000001"

    async def override_user():
        return mock_user

    async def override_db():
        yield AsyncMock()

    async def override_redis():
        return mock_redis

    app.dependency_overrides[require_active_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis

    return app


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestScreencastEndpoint:
    async def test_set_config_writes_to_redis(self, client, mock_redis):
        """POST /api/jobs/{job_id}/screencast writes config to Redis."""
        resp = await client.post(
            "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
            json={"fps_level": "medium", "viewport": "mobile"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "applied"
        mock_redis.set.assert_called_once()
        key, value = mock_redis.set.call_args.args[:2]
        assert "00000000-0000-0000-0000-000000000001" in key
        parsed = json.loads(value)
        assert parsed["fps_level"] == "medium"
        assert parsed["viewport"] == "mobile"

    async def test_invalid_fps_level_returns_422(self, client):
        """Invalid fps_level values are rejected by pydantic Literal validation."""
        resp = await client.post(
            "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
            json={"fps_level": "invalid", "viewport": "desktop"},
        )
        assert resp.status_code == 422

    async def test_invalid_viewport_returns_422(self, client):
        """Invalid viewport values are rejected by pydantic Literal validation."""
        resp = await client.post(
            "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
            json={"fps_level": "high", "viewport": "tablet"},
        )
        assert resp.status_code == 422
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_screencast_endpoint.py -v`
Expected: FAIL — `e2e_agent.service.routers.screencast` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/service/routers/screencast.py`:

```python
"""Screencast control endpoint — FPS and viewport adjustment (spec §10.3)."""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.deps import get_db, get_config, get_redis
from e2e_agent.service.routers.deps import load_user_job
from sqlalchemy.ext.asyncio import AsyncSession
from e2e_agent.service.config import ServiceConfig
from redis.asyncio import Redis as AsyncRedis

screencast_router = APIRouter(tags=["screencast"])

SCREENCAST_CTRL_PREFIX = "screencast_ctrl:"


class ScreencastConfigRequest(BaseModel):
    fps_level: Literal["high", "medium", "low", "action-only"]
    viewport: Literal["desktop", "mobile"]


class ScreencastConfigResponse(BaseModel):
    status: str


DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]
RedisDep = Annotated[AsyncRedis, Depends(get_redis)]


@screencast_router.post("/jobs/{job_id}/screencast")
async def set_screencast_config(
    job_id: uuid.UUID,
    body: ScreencastConfigRequest,
    user: ActiveUserDep,
    db: DbDep,
    redis: RedisDep,
) -> ScreencastConfigResponse:
    """Update screencast FPS and viewport for a running job."""
    await load_user_job(job_id, user, db)
    key = f"{SCREENCAST_CTRL_PREFIX}{job_id}"
    await redis.set(key, json.dumps(body.model_dump()), ex=3600)
    return ScreencastConfigResponse(status="applied")
```

Register the router in two files:

1. In `e2e_agent/service/routers/__init__.py`, add the import alongside the other router imports:

```python
from e2e_agent.service.routers.screencast import screencast_router
```

And add `"screencast_router"` to the `__all__` list.

2. In `e2e_agent/service/app.py`, add alongside the other `include_router` calls:

```python
app.include_router(screencast_router, prefix="/api")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_screencast_endpoint.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/screencast.py e2e_agent/service/routers/__init__.py tests/test_screencast_endpoint.py
git commit -m "feat(p4-m2): screencast control REST endpoint for FPS and viewport adjustment"
```

---

### Task 17: Backend — Worker screencast control watcher

**Files:**
- Create: `e2e_agent/service/workers/screencast_ctrl.py`
- Create: `tests/test_screencast_ctrl.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_screencast_ctrl.py`:

```python
import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from e2e_agent.service.workers.screencast_ctrl import ScreencastControlWatcher


@pytest.fixture
def mock_session():
    session = MagicMock()
    session.set_fps = MagicMock()
    session.active = True
    return session


@pytest.fixture
def sessions_registry(mock_session):
    return {"page-1": mock_session}


class TestScreencastControlWatcher:
    async def test_applies_fps_from_redis(self, mock_session, sessions_registry):
        """Watcher reads FPS config from Redis and applies to active session."""
        redis = AsyncMock()
        redis.get = AsyncMock(
            return_value=json.dumps({"fps_level": "medium", "viewport": "desktop"})
        )

        watcher = ScreencastControlWatcher(
            redis=redis,
            job_id="job-1",
            sessions=sessions_registry,
        )
        await watcher.check_once()

        mock_session.set_fps.assert_called_once_with(5.0)

    async def test_maps_fps_levels_correctly(self, mock_session, sessions_registry):
        """All FPS levels map to correct numeric values."""
        redis = AsyncMock()

        for level, expected_fps in [
            ("high", 10.0),
            ("medium", 5.0),
            ("low", 2.0),
            ("action-only", 0.0),
        ]:
            redis.get = AsyncMock(
                return_value=json.dumps({"fps_level": level, "viewport": "desktop"})
            )
            mock_session.set_fps.reset_mock()

            watcher = ScreencastControlWatcher(
                redis=redis, job_id="job-1", sessions=sessions_registry
            )
            await watcher.check_once()
            mock_session.set_fps.assert_called_once_with(expected_fps)

    async def test_no_config_in_redis_is_noop(self, mock_session, sessions_registry):
        """When no config key exists in Redis, no changes are made."""
        redis = AsyncMock()
        redis.get = AsyncMock(return_value=None)

        watcher = ScreencastControlWatcher(
            redis=redis, job_id="job-1", sessions=sessions_registry
        )
        await watcher.check_once()

        mock_session.set_fps.assert_not_called()

    async def test_empty_sessions_is_noop(self):
        """When no screencast sessions are active, watcher does nothing."""
        redis = AsyncMock()
        redis.get = AsyncMock(
            return_value=json.dumps({"fps_level": "low", "viewport": "desktop"})
        )

        watcher = ScreencastControlWatcher(
            redis=redis, job_id="job-1", sessions={}
        )
        # Should not raise
        await watcher.check_once()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_screencast_ctrl.py -v`
Expected: FAIL — `e2e_agent.service.workers.screencast_ctrl` does not exist

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/service/workers/screencast_ctrl.py`:

```python
"""Screencast control watcher: polls Redis for FPS/viewport commands (spec §10.3)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from redis.asyncio import Redis as AsyncRedis

from e2e_agent.service.routers.screencast import SCREENCAST_CTRL_PREFIX

logger = logging.getLogger(__name__)

FPS_LEVEL_MAP: dict[str, float] = {
    "high": 10.0,
    "medium": 5.0,
    "low": 2.0,
    "action-only": 0.0,
}


class ScreencastControlWatcher:
    """Watches a Redis key for screencast config changes and applies them."""

    def __init__(
        self,
        redis: AsyncRedis,
        job_id: str,
        sessions: dict[str, Any],
        poll_interval: float = 1.0,
    ) -> None:
        self._redis = redis
        self._job_id = job_id
        self._sessions = sessions
        self._poll_interval = poll_interval
        self._running = False

    async def check_once(self) -> None:
        """Read current config from Redis and apply to all active sessions."""
        key = f"{SCREENCAST_CTRL_PREFIX}{self._job_id}"
        raw = await self._redis.get(key)
        if raw is None:
            return

        try:
            config = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return

        fps_level = config.get("fps_level", "high")
        fps = FPS_LEVEL_MAP.get(fps_level, 10.0)

        for session in self._sessions.values():
            session.set_fps(fps)

    async def run(self) -> None:
        """Poll loop — call cancel via stop()."""
        self._running = True
        while self._running:
            try:
                await self.check_once()
            except Exception:
                logger.exception("Screencast control check failed")
            await asyncio.sleep(self._poll_interval)

    def stop(self) -> None:
        self._running = False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_screencast_ctrl.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/workers/screencast_ctrl.py tests/test_screencast_ctrl.py
git commit -m "feat(p4-m2): ScreencastControlWatcher polls Redis for FPS/viewport commands"
```

---

### Task 18: Backend — Expose session registry from handlers

**Files:**
- Modify: `e2e_agent/cdp/handlers.py`
- Modify: `e2e_agent/cdp/__init__.py`
- Modify: `tests/test_cdp_handlers.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_handlers.py`:

```python
def test_get_sessions_returns_registry_dict(registry):
    """get_screencast_sessions returns the sessions dict used by handlers."""
    from e2e_agent.cdp.handlers import register_cdp_screencast_tools

    sessions = register_cdp_screencast_tools(registry)
    assert isinstance(sessions, dict)
    assert len(sessions) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cdp_handlers.py -k "get_sessions" -v`
Expected: FAIL — `register_cdp_screencast_tools` returns `None`

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/cdp/handlers.py` — change `register_cdp_screencast_tools` to return the `sessions` dict:

```python
def register_cdp_screencast_tools(registry: ToolRegistry) -> dict[str, ScreencastSession]:
    """Register CDP screencast tools (P2) into a ToolRegistry.

    Returns the sessions dict so external code (e.g. ScreencastControlWatcher)
    can access active sessions.
    """
    sessions: dict[str, ScreencastSession] = {}
    # ... existing tool definitions unchanged ...
    for fn in [screencast_start, screencast_stop, cdp_perf]:
        registry.register(fn._tool_def)
    return sessions
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cdp_handlers.py -k "get_sessions" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/handlers.py tests/test_cdp_handlers.py
git commit -m "feat(p4-m2): expose screencast session registry from register_cdp_screencast_tools"
```

---

### Task 19: End-to-end screencast flow test (frontend)

**Files:**
- Create: `frontend/src/__tests__/screencast-flow.test.ts`

- [ ] **Step 1: Write the test**

Create `frontend/src/__tests__/screencast-flow.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useScreencastStore } from "../stores/screencastStore";
import { useEventStore } from "../stores/eventStore";
import type { ScreencastFrameEvent } from "../api/events";

vi.mock("../api/client", () => ({
  api: {
    setScreencastConfig: vi.fn().mockResolvedValue({ status: "applied" }),
    getWsToken: vi.fn().mockResolvedValue({ token: "test-token" }),
  },
}));

function makeScreencastFrame(seq: number): ScreencastFrameEvent {
  return {
    event_id: `e-${seq}`,
    seq,
    type: "ScreencastFrame",
    parent_event_id: null,
    job_id: "job-1",
    flow_id: null,
    subagent: null,
    timestamp: Date.now(),
    level: "debug",
    schema_version: 1,
    event_version: 1,
    page_id: "page-1",
    jpeg_base64: "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABsSFBcUERsXFhceHBsgKEIrKCUlKFE6PTBCYFVlZF9V",
    artifact_url: null,
    width: 1280,
    height: 720,
    timestamp_cdp: 1000 + seq,
  };
}

describe("screencast end-to-end flow", () => {
  beforeEach(() => {
    useScreencastStore.getState().clear();
    useEventStore.getState().clear();
  });

  it("ScreencastFrame events end up in screencast store, not event store", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { renderHook, act } = await import("@testing-library/react");

    const { result } = renderHook(() => useScreencast("job-1"));

    act(() => {
      result.current.handleFrame(makeScreencastFrame(1));
      result.current.handleFrame(makeScreencastFrame(2));
      result.current.handleFrame(makeScreencastFrame(3));
    });

    // Frames go to screencast store
    expect(useScreencastStore.getState().frameCount).toBe(3);
    expect(useScreencastStore.getState().isStreaming).toBe(true);
    expect(useScreencastStore.getState().latestFrame?.width).toBe(1280);

    // Event store should be empty (no ScreencastFrame events there)
    expect(useEventStore.getState().events).toHaveLength(0);
  });

  it("viewport change persists in store and triggers API call", async () => {
    const { api } = await import("../api/client");
    const { useScreencast } = await import("../hooks/useScreencast");
    const { renderHook, act } = await import("@testing-library/react");

    const { result } = renderHook(() => useScreencast("job-1"));

    await act(async () => {
      await result.current.changeViewport("mobile");
    });

    expect(useScreencastStore.getState().viewport).toBe("mobile");
    expect(api.setScreencastConfig).toHaveBeenCalledWith("job-1", {
      fps_level: "high",
      viewport: "mobile",
    });
  });

  it("multiple rapid frames update latest correctly", async () => {
    const { useScreencast } = await import("../hooks/useScreencast");
    const { renderHook, act } = await import("@testing-library/react");

    const { result } = renderHook(() => useScreencast());

    act(() => {
      for (let i = 1; i <= 20; i++) {
        result.current.handleFrame(makeScreencastFrame(i));
      }
    });

    expect(useScreencastStore.getState().frameCount).toBe(20);
    expect(useScreencastStore.getState().latestFrame).not.toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/__tests__/screencast-flow.test.ts`
Expected: PASS (this is an integration test over already-implemented code)

- [ ] **Step 3: Commit**

```bash
git add frontend/src/__tests__/screencast-flow.test.ts
git commit -m "test(p4-m2): end-to-end screencast flow integration test"
```

---

### Task 20: Full test suite verification

**Files:** None — verification only.

- [ ] **Step 1: Run all frontend tests**

Run: `cd frontend && npx vitest run`
Expected: All tests pass, including the new screencast tests

- [ ] **Step 2: Run all backend tests**

Run: `pytest -q`
Expected: All tests pass

- [ ] **Step 3: Run linting**

Run: `cd frontend && npx tsc --noEmit && cd .. && ruff check . && ruff format --check .`
Expected: No errors

- [ ] **Step 4: Final commit if any fixes needed**

```bash
git add -A
git commit -m "fix(p4-m2): test suite and lint fixes"
```
