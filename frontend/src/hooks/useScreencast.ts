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
  const monitorRef = useRef(new BandwidthMonitor());

  const handleFrame = useCallback(
    (event: TypedJobEvent) => {
      if (!isScreencastFrame(event)) return;
      const e = event as ScreencastFrameEvent;
      if (!e.jpeg_base64) return;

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

  const fpsLevel = useScreencastStore((s) => s.fpsLevel);
  const viewport = useScreencastStore((s) => s.viewport);

  return { handleFrame, changeViewport, fpsLevel, viewport };
}
