import { useCallback, useMemo } from "react";
import type { TypedJobEvent } from "../api/events";
import { useHistoryStore } from "../stores/historyStore";

const SPEEDS = [1, 2, 4] as const;

interface HistoryScrubberProps {
  events: TypedJobEvent[];
}

export function HistoryScrubber({ events }: HistoryScrubberProps) {
  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const isPlaying = useHistoryStore((s) => s.isPlaying);
  const playbackSpeed = useHistoryStore((s) => s.playbackSpeed);
  const seekTo = useHistoryStore((s) => s.seekTo);
  const play = useHistoryStore((s) => s.play);
  const pause = useHistoryStore((s) => s.pause);
  const setSpeed = useHistoryStore((s) => s.setSpeed);

  const seqs = useMemo(() => events.map((e) => e.seq).sort((a, b) => a - b), [events]);
  const minSeq = seqs[0] ?? 0;
  const maxSeq = seqs[seqs.length - 1] ?? 0;

  const stepForward = useCallback(() => {
    const current = frozenSeq ?? minSeq;
    const next = seqs.find((s) => s > current);
    if (next !== undefined) seekTo(next);
  }, [frozenSeq, minSeq, seqs, seekTo]);

  const stepBackward = useCallback(() => {
    const current = frozenSeq ?? maxSeq;
    const prev = [...seqs].reverse().find((s) => s < current);
    if (prev !== undefined) seekTo(prev);
  }, [frozenSeq, maxSeq, seqs, seekTo]);

  const handleSliderChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      seekTo(Number(e.target.value));
    },
    [seekTo],
  );

  const cycleSpeed = useCallback(() => {
    const idx = SPEEDS.indexOf(playbackSpeed as (typeof SPEEDS)[number]);
    const next = SPEEDS[(idx + 1) % SPEEDS.length];
    setSpeed(next);
  }, [playbackSpeed, setSpeed]);

  if (events.length === 0) {
    return <p className="p-3 text-sm text-gray-500">No events to scrub.</p>;
  }

  return (
    <div className="flex flex-col gap-2 border-b bg-gray-50 px-3 py-2 dark:border-gray-700 dark:bg-gray-800">
      <div className="flex items-center gap-2">
        <button
          onClick={stepBackward}
          aria-label="step backward"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
        >
          &#x23EE;
        </button>
        <button
          onClick={isPlaying ? pause : play}
          aria-label={isPlaying ? "pause" : "play"}
          className="rounded bg-blue-500 px-2 py-1 text-xs text-white hover:bg-blue-600"
        >
          {isPlaying ? "⏸" : "▶"}
        </button>
        <button
          onClick={stepForward}
          aria-label="step forward"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
        >
          &#x23ED;
        </button>
        <input
          type="range"
          role="slider"
          aria-label="Timeline position"
          aria-valuemin={minSeq}
          aria-valuemax={maxSeq}
          aria-valuenow={frozenSeq ?? minSeq}
          aria-valuetext={`Event #${frozenSeq ?? minSeq}`}
          min={minSeq}
          max={maxSeq}
          value={frozenSeq ?? minSeq}
          onChange={handleSliderChange}
          className="flex-1"
        />
        <span className="min-w-[3rem] text-center text-xs font-mono text-gray-600 dark:text-gray-400">
          {frozenSeq !== null ? `#${frozenSeq}` : `#${minSeq}`}
        </span>
        <button
          onClick={cycleSpeed}
          aria-label="change speed"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
        >
          {playbackSpeed}x
        </button>
      </div>
    </div>
  );
}
