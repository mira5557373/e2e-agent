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
    const newest = this.frames[this.frames.length - 1];
    if (!newest) return;
    const cutoff = newest.timestamp - this.bufferMs;
    while (this.frames.length > 0 && this.frames[0].timestamp < cutoff) {
      this.frames.shift();
    }
    while (this.frames.length > this.maxFrames) {
      this.frames.shift();
    }
  }
}
