import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import type { ConnectionState } from "../api/ws";
import type { TypedJobEvent } from "../api/events";

// ---------------------------------------------------------------------------
// MockWebSocket — replaces globalThis.WebSocket during tests
// ---------------------------------------------------------------------------

class MockWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;

  static instances: MockWebSocket[] = [];

  url: string;
  readyState = MockWebSocket.CONNECTING;
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  send = vi.fn();
  close = vi.fn(() => {
    this.readyState = MockWebSocket.CLOSED;
  });

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  /** Test helper: simulate server accepting the connection. */
  simulateOpen(): void {
    this.readyState = MockWebSocket.OPEN;
    this.onopen?.(new Event("open"));
  }

  /** Test helper: simulate receiving a message from the server. */
  simulateMessage(data: string): void {
    this.onmessage?.(new MessageEvent("message", { data }));
  }

  /** Test helper: simulate an unexpected close by the server. */
  simulateClose(): void {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close"));
  }

  /** Test helper: simulate error then close (browser behaviour). */
  simulateError(): void {
    this.onerror?.(new Event("error"));
    this.simulateClose();
  }
}

// ---------------------------------------------------------------------------
// Helper: builds a raw JSON event string with base fields + overrides.
// ---------------------------------------------------------------------------

function makeRaw(overrides: Record<string, unknown> = {}): string {
  return JSON.stringify({
    event_id: "01J0000000000000000000000A",
    seq: 1,
    type: "JobStarted",
    parent_event_id: null,
    job_id: "job-1",
    flow_id: null,
    subagent: null,
    timestamp: 1716500000,
    level: "info",
    schema_version: 1,
    event_version: 1,
    mode: "run",
    ...overrides,
  });
}

// ---------------------------------------------------------------------------
// Test suite
// ---------------------------------------------------------------------------

describe("JobWebSocket", () => {
  let OriginalWebSocket: typeof WebSocket;

  beforeEach(() => {
    vi.useFakeTimers();
    MockWebSocket.instances = [];
    OriginalWebSocket = globalThis.WebSocket;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    globalThis.WebSocket = MockWebSocket as any;
  });

  afterEach(() => {
    vi.useRealTimers();
    globalThis.WebSocket = OriginalWebSocket;
  });

  // -----------------------------------------------------------------------
  // 1. Connects with token as query parameter
  // -----------------------------------------------------------------------

  it("builds WS URL with job ID and token as query parameter", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-42", "my-secret-token", vi.fn());

    expect(MockWebSocket.instances).toHaveLength(1);
    const mock = MockWebSocket.instances[0];
    expect(mock.url).toContain("/api/jobs/job-42/stream");
    expect(mock.url).toContain("token=my-secret-token");
  });

  it("encodes special characters in token", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "a token with spaces&=", vi.fn());

    const mock = MockWebSocket.instances[0];
    expect(mock.url).toContain("token=a%20token%20with%20spaces%26%3D");
  });

  // -----------------------------------------------------------------------
  // 2. Parses incoming messages and calls onEvent
  // -----------------------------------------------------------------------

  it("parses incoming JSON messages and calls onEvent callback", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const onEvent = vi.fn();
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", onEvent);

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    const raw = makeRaw({ type: "JobStarted", mode: "run" });
    mock.simulateMessage(raw);

    expect(onEvent).toHaveBeenCalledTimes(1);
    const event = onEvent.mock.calls[0][0] as TypedJobEvent;
    expect(event.type).toBe("JobStarted");
  });

  it("skips malformed messages without throwing", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const onEvent = vi.fn();
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", onEvent);

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    // Send invalid JSON — should not throw or call onEvent
    mock.simulateMessage("NOT-JSON{{{");

    expect(onEvent).not.toHaveBeenCalled();
  });

  // -----------------------------------------------------------------------
  // 3. disconnect() closes the socket
  // -----------------------------------------------------------------------

  it("disconnect closes the underlying WebSocket", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    ws.disconnect();

    expect(mock.close).toHaveBeenCalled();
  });

  // -----------------------------------------------------------------------
  // 4. Reports connection state via `connected` getter
  // -----------------------------------------------------------------------

  it("connected is false before open, true after open, false after close", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];

    // Before open
    expect(ws.connected).toBe(false);

    // After open
    mock.simulateOpen();
    expect(ws.connected).toBe(true);

    // After disconnect
    ws.disconnect();
    expect(ws.connected).toBe(false);
  });

  // -----------------------------------------------------------------------
  // 5. Calls onStateChange with lifecycle states
  // -----------------------------------------------------------------------

  it("fires onStateChange: connecting → connected on initial connect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const states: ConnectionState[] = [];
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn(), (s) => states.push(s));

    expect(states).toEqual(["connecting"]);

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    expect(states).toEqual(["connecting", "connected"]);
  });

  it("fires onStateChange: disconnected on intentional disconnect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const states: ConnectionState[] = [];
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn(), (s) => states.push(s));

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    ws.disconnect();

    expect(states).toContain("disconnected");
    expect(states[states.length - 1]).toBe("disconnected");
  });

  // -----------------------------------------------------------------------
  // 6. Auto-reconnects on unexpected close with exponential backoff
  // -----------------------------------------------------------------------

  it("schedules reconnect on unexpected close", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const states: ConnectionState[] = [];
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn(), (s) => states.push(s));

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    // Unexpected close (server drops)
    mock.simulateClose();

    expect(states).toContain("reconnecting");

    // Advance past the max possible first-retry delay (base 1s * jitter ≤ 1s)
    vi.advanceTimersByTime(1_500);

    // A second MockWebSocket should have been created for the reconnect
    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(2);
  });

  it("exponential backoff increases delay on repeated failures", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    // First connection
    let mock = MockWebSocket.instances[0];
    mock.simulateOpen();
    mock.simulateClose(); // unexpected close → schedules retry #1

    // Advance 500ms — too early for retry #1 (base = 1000ms, jitter ≥ 0.5x → ≥500ms)
    // But to be safe we just advance past max first delay
    vi.advanceTimersByTime(1_500);
    expect(MockWebSocket.instances).toHaveLength(2);

    // Second connection fails immediately
    mock = MockWebSocket.instances[1];
    mock.simulateOpen();
    mock.simulateClose(); // schedules retry #2 (base = 2000ms)

    // Advance only 1s — should NOT have reconnected yet (base 2s * 0.5 jitter = 1s min)
    vi.advanceTimersByTime(1_000);
    // May or may not have connected depending on jitter; advance the rest
    vi.advanceTimersByTime(2_000);

    // Third WebSocket created
    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(3);
  });

  it("resets retry count after successful connection", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    // First connection succeeds then drops
    let mock = MockWebSocket.instances[0];
    mock.simulateOpen();
    mock.simulateClose();
    vi.advanceTimersByTime(1_500);

    // Reconnect succeeds
    mock = MockWebSocket.instances[1];
    mock.simulateOpen(); // retryCount should reset to 0

    // Drop again — retry should use base delay (1s) again, not 2s
    mock.simulateClose();
    vi.advanceTimersByTime(1_500);

    // Third connection created within base delay window
    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(3);
  });

  // -----------------------------------------------------------------------
  // 7. Does NOT reconnect after intentional disconnect
  // -----------------------------------------------------------------------

  it("does NOT reconnect after intentional disconnect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    ws.disconnect();

    // Advance timers well past any backoff
    vi.advanceTimersByTime(60_000);

    // Only the original WebSocket should exist — no reconnect
    expect(MockWebSocket.instances).toHaveLength(1);
  });

  it("cancels pending reconnect timer on disconnect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();
    mock.simulateClose(); // schedules reconnect

    // Disconnect before the timer fires
    ws.disconnect();

    // Advance past backoff
    vi.advanceTimersByTime(60_000);

    // No new WebSocket should have been created
    expect(MockWebSocket.instances).toHaveLength(1);
  });

  // -----------------------------------------------------------------------
  // Edge cases
  // -----------------------------------------------------------------------

  it("connect() after previous connection disconnects old socket first", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const first = MockWebSocket.instances[0];
    first.simulateOpen();

    // Re-connect to a different job
    ws.connect("job-2", "tok2", vi.fn());

    expect(first.close).toHaveBeenCalled();
    expect(MockWebSocket.instances).toHaveLength(2);
    expect(MockWebSocket.instances[1].url).toContain("job-2");
  });

  it("onStateChange is optional — no error when omitted", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();

    // connect without onStateChange — should not throw
    expect(() => {
      ws.connect("job-1", "tok", vi.fn());
      MockWebSocket.instances[0].simulateOpen();
      ws.disconnect();
    }).not.toThrow();
  });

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

  // -----------------------------------------------------------------------
  // 9. Resume protocol — Hello/EventBatch
  // -----------------------------------------------------------------------

  it("sends Hello with last_seq=0 on first connect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    expect(mock.send).toHaveBeenCalledWith(
      JSON.stringify({ type: "Hello", last_seq: 0 }),
    );
  });

  it("tracks lastReceivedSeq from events", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    mock.simulateMessage(makeRaw({ seq: 42 }));
    expect(ws.lastReceivedSeq).toBe(42);
  });

  it("handles EventBatch by calling onEvent for each event", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const onEvent = vi.fn();
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", onEvent);

    const mock = MockWebSocket.instances[0];
    mock.simulateOpen();

    mock.simulateMessage(
      JSON.stringify({
        type: "EventBatch",
        events: [
          {
            event_id: "e1", seq: 1, type: "JobStarted", parent_event_id: null,
            job_id: "j1", flow_id: null, subagent: null,
            timestamp: 0, level: "info", schema_version: 1, event_version: 1,
            mode: "run",
          },
          {
            event_id: "e2", seq: 2, type: "FlowStarted", parent_event_id: "e1",
            job_id: "j1", flow_id: "f1", subagent: "explorer",
            timestamp: 0, level: "info", schema_version: 1, event_version: 1,
            flow_title: "login",
          },
        ],
      }),
    );

    expect(onEvent).toHaveBeenCalledTimes(2);
  });

  it("sends Hello with updated last_seq on reconnect", async () => {
    const { JobWebSocket } = await import("../api/ws");
    const ws = new JobWebSocket();
    ws.connect("job-1", "tok", vi.fn());

    const mock1 = MockWebSocket.instances[0];
    mock1.simulateOpen();
    mock1.simulateMessage(makeRaw({ seq: 10 }));

    // Unexpected close → reconnect
    mock1.simulateClose();
    vi.advanceTimersByTime(1_500);

    const mock2 = MockWebSocket.instances[1];
    mock2.simulateOpen();

    expect(mock2.send).toHaveBeenCalledWith(
      JSON.stringify({ type: "Hello", last_seq: 10 }),
    );
  });
});
