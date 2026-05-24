import { useEffect, useMemo, useRef } from "react";
import type { TypedJobEvent } from "../api/events";
import { api } from "../api/client";
import { useHistoryStore } from "../stores/historyStore";

export function useHistoryPlayback(jobId: string | undefined, events: TypedJobEvent[]) {
  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const isPlaying = useHistoryStore((s) => s.isPlaying);
  const playbackSpeed = useHistoryStore((s) => s.playbackSpeed);
  const advanceTo = useHistoryStore((s) => s.advanceTo);
  const pause = useHistoryStore((s) => s.pause);
  const setFrozenFile = useHistoryStore((s) => s.setFrozenFile);
  const setFrozenFrame = useHistoryStore((s) => s.setFrozenFrame);

  const seqs = useMemo(() => events.map((e) => e.seq).sort((a, b) => a - b), [events]);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Fetch file state when frozenSeq changes
  useEffect(() => {
    if (!jobId || frozenSeq === null) return;
    let cancelled = false;
    api
      .getFileAt(jobId, frozenSeq)
      .then((res) => {
        if (cancelled) return;
        setFrozenFile(res.path, null);
        return api.getJobFile(jobId, res.path);
      })
      .then((fileRes) => {
        if (cancelled || !fileRes) return;
        setFrozenFile(fileRes.path, fileRes.content);
      })
      .catch(() => {
        if (!cancelled) setFrozenFile(null, null);
      });

    // Find nearest screencast frame at or before frozenSeq
    const nearestFrame = [...events]
      .filter(
        (e): e is Extract<TypedJobEvent, { type: "ScreencastFrame" }> =>
          e.type === "ScreencastFrame" && e.seq <= frozenSeq,
      )
      .sort((a, b) => b.seq - a.seq)[0];
    if (nearestFrame) {
      const url =
        (nearestFrame as any).artifact_url ??
        ((nearestFrame as any).jpeg_base64
          ? `data:image/jpeg;base64,${(nearestFrame as any).jpeg_base64}`
          : null);
      setFrozenFrame(url, nearestFrame.seq);
    } else {
      setFrozenFrame(null, null);
    }
    return () => {
      cancelled = true;
    };
  }, [jobId, frozenSeq, events, setFrozenFile, setFrozenFrame]);

  // Auto-advance when playing
  useEffect(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (!isPlaying || frozenSeq === null) return;

    const intervalMs = 1000 / playbackSpeed;
    intervalRef.current = setInterval(() => {
      const currentSeq = useHistoryStore.getState().frozenSeq;
      if (currentSeq === null) {
        pause();
        return;
      }
      const nextSeq = seqs.find((s) => s > currentSeq);
      if (nextSeq !== undefined) {
        advanceTo(nextSeq);
      } else {
        pause();
      }
    }, intervalMs);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [isPlaying, frozenSeq, playbackSpeed, seqs, advanceTo, pause]);
}
