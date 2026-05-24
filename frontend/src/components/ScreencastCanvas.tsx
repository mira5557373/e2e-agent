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
