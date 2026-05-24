// ---------------------------------------------------------------------------
// WebSocket client for the e2e_agent job event stream.
// Connects with token auth, parses events, and auto-reconnects on drops.
// ---------------------------------------------------------------------------

import { parseEvent, type TypedJobEvent } from "./events";

const MAX_BACKOFF_MS = 30_000;
const BASE_DELAY_MS = 1_000;

export type ConnectionState =
  | "connecting"
  | "connected"
  | "disconnected"
  | "reconnecting";

export class JobWebSocket {
  private ws: WebSocket | null = null;
  private jobId = "";
  private token = "";
  private onEvent: ((event: TypedJobEvent) => void) | null = null;
  private onStateChange: ((state: ConnectionState) => void) | null = null;
  private onScreencastFrame: ((event: TypedJobEvent) => void) | null = null;
  private onStreamReset: ((snapshotUrl: string) => void) | null = null;
  private retryCount = 0;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private intentionalClose = false;
  lastReceivedSeq = 0;

  /** True when the underlying socket is in the OPEN state. */
  get connected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  /**
   * Open a WebSocket connection for the given job.
   * Any existing connection is closed first.
   */
  connect(
    jobId: string,
    token: string,
    onEvent: (event: TypedJobEvent) => void,
    onStateChange?: (state: ConnectionState) => void,
    onScreencastFrame?: (event: TypedJobEvent) => void,
    onStreamReset?: (snapshotUrl: string) => void,
  ): void {
    this.disconnect();
    this.jobId = jobId;
    this.token = token;
    this.onEvent = onEvent;
    this.onStateChange = onStateChange ?? null;
    this.onScreencastFrame = onScreencastFrame ?? null;
    this.onStreamReset = onStreamReset ?? null;
    this.intentionalClose = false;
    this.retryCount = 0;
    this.openSocket();
  }

  /** Intentionally close the connection. No reconnect will be attempted. */
  disconnect(): void {
    this.intentionalClose = true;
    if (this.retryTimer) {
      clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.onStateChange?.("disconnected");
  }

  // -----------------------------------------------------------------------
  // Private
  // -----------------------------------------------------------------------

  private openSocket(): void {
    const protocol =
      window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/api/jobs/${this.jobId}/stream?token=${encodeURIComponent(this.token)}`;

    this.onStateChange?.(
      this.retryCount === 0 ? "connecting" : "reconnecting",
    );
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.retryCount = 0;
      this.ws?.send(
        JSON.stringify({ type: "Hello", last_seq: this.lastReceivedSeq }),
      );
      this.onStateChange?.("connected");
    };

    this.ws.onmessage = (ev: MessageEvent) => {
      try {
        const raw = JSON.parse(ev.data);

        if (raw.type === "EventBatch" && Array.isArray(raw.events)) {
          for (const item of raw.events) {
            const event = parseEvent(JSON.stringify(item));
            this.trackSeq(event);
            this.routeEvent(event);
          }
          return;
        }

        if (raw.type === "EventStreamReset" && raw.snapshot_url) {
          this.onStreamReset?.(raw.snapshot_url);
          return;
        }

        const event = parseEvent(ev.data);
        this.trackSeq(event);
        this.routeEvent(event);
      } catch {
        /* skip malformed messages */
      }
    };

    this.ws.onclose = () => {
      this.ws = null;
      if (!this.intentionalClose) {
        this.scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      /* onclose fires after onerror — handled there */
    };
  }

  private trackSeq(event: TypedJobEvent): void {
    if (event.seq > this.lastReceivedSeq) {
      this.lastReceivedSeq = event.seq;
    }
  }

  private routeEvent(event: TypedJobEvent): void {
    if (event.type === "ScreencastFrame" && this.onScreencastFrame) {
      this.onScreencastFrame(event);
    } else {
      this.onEvent?.(event);
    }
  }

  private scheduleReconnect(): void {
    const delay = Math.min(
      BASE_DELAY_MS * 2 ** this.retryCount,
      MAX_BACKOFF_MS,
    );
    const jitter = delay * (0.5 + Math.random() * 0.5);
    this.retryCount += 1;
    this.onStateChange?.("reconnecting");
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      if (!this.intentionalClose) {
        this.openSocket();
      }
    }, jitter);
  }
}
