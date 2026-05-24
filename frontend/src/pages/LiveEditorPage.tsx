import { useCallback, useEffect, useRef } from "react";
import { useParams } from "react-router";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import { useJobStream } from "../hooks/useJobStream";
import { useEventStore } from "../stores/eventStore";
import { extractHints } from "../lib/hints";
import { AgentBanner } from "../components/AgentBanner";
import { StatusLine } from "../components/StatusLine";
import { LazyMonacoEditor } from "../components/MonacoEditor";
import { ConfirmationModal } from "../components/ConfirmationModal";
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import { ViewportSwitcher } from "../components/ViewportSwitcher";
import { isConfirmationRequired } from "../api/events";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "../hooks/useScreencast";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

const TABS = [
  { id: "live", label: "Live", enabled: true },
  { id: "diff", label: "Diff", enabled: false },
  { id: "artifacts", label: "Artifacts", enabled: false },
  { id: "history", label: "History", enabled: false },
] as const;

export default function LiveEditorPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const hintTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastHintsRef = useRef<string[]>([]);

  useJobStream(jobId);

  const events = useEventStore((s) => s.events);
  const currentFilePath = useEventStore((s) => s.currentFilePath);
  const fileContent = useEventStore((s) => s.fileContent);
  const fileVersion = useEventStore((s) => s.fileVersion);
  const isConnected = useEventStore((s) => s.isConnected);
  const setFileContent = useEventStore((s) => s.setFileContent);
  const latestFrame = useScreencastStore((s) => s.latestFrame);
  const { changeViewport, fpsLevel, viewport } = useScreencast(jobId);

  const pendingConfirmation = events.findLast((e) => isConfirmationRequired(e));

  const jobQ = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "queued" ? 5000 : false;
    },
  });

  const cancelM = useMutation({
    mutationFn: () => api.cancelJob(jobId!),
    onSuccess: () => jobQ.refetch(),
  });

  useEffect(() => {
    if (!currentFilePath || !jobId) return;
    api
      .getJobFile(jobId, currentFilePath)
      .then((res) => setFileContent(res.content))
      .catch(() => {
        /* File not available yet */
      });
  }, [currentFilePath, fileVersion, jobId, setFileContent]);

  const handleEditorChange = useCallback(
    (value: string) => {
      setFileContent(value);
      if (hintTimerRef.current) clearTimeout(hintTimerRef.current);
      hintTimerRef.current = setTimeout(() => {
        if (!jobId) return;
        const hints = extractHints(value);
        const hintsStr = JSON.stringify(hints);
        if (
          hintsStr !== JSON.stringify(lastHintsRef.current) &&
          hints.length > 0
        ) {
          lastHintsRef.current = hints;
          api.submitHints(jobId, hints).catch(() => {});
        }
      }, 1000);
    },
    [jobId, setFileContent],
  );

  useEffect(() => {
    return () => {
      if (hintTimerRef.current) clearTimeout(hintTimerRef.current);
    };
  }, []);

  if (jobQ.isLoading) return <p className="p-4 text-gray-500">Loading...</p>;
  if (jobQ.error) return <p className="p-4 text-red-600">Job not found</p>;

  const job = jobQ.data!;
  const isActive = job.status === "running" || job.status === "queued";

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col">
      {/* Job header */}
      <div className="flex items-center justify-between border-b bg-white px-4 py-2">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-semibold">Job</h1>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[job.status] ?? "bg-gray-100"}`}
          >
            {job.status}
          </span>
          <span className="text-sm text-gray-500">{job.mode}</span>
        </div>
        <div className="flex items-center gap-2">
          {isActive && (
            <button
              className="rounded bg-red-100 px-3 py-1 text-sm text-red-700 hover:bg-red-200"
              onClick={() => cancelM.mutate()}
              disabled={cancelM.isPending}
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {/* Main editor + screencast split */}
      <div className="flex min-h-0 flex-1">
        {/* Left: Monaco */}
        <div className="flex w-1/2 flex-col border-r">
          <AgentBanner filePath={currentFilePath} connected={isConnected} />
          <div className="min-h-0 flex-1">
            <LazyMonacoEditor
              content={fileContent ?? ""}
              language="typescript"
              onChange={handleEditorChange}
            />
          </div>
        </div>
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
      </div>

      {/* Tab bar */}
      <div className="flex border-t bg-white" role="tablist">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={tab.id === "live"}
            disabled={!tab.enabled}
            className={`px-4 py-2 text-sm font-medium ${
              tab.id === "live"
                ? "border-b-2 border-blue-500 text-blue-600"
                : "text-gray-400"
            } ${!tab.enabled ? "cursor-not-allowed opacity-50" : ""}`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Status line */}
      <StatusLine events={events} />

      {/* Event timeline */}
      <div className="max-h-48 overflow-y-auto border-t bg-white">
        {events.length === 0 ? (
          <p className="p-3 text-sm text-gray-500">No events yet.</p>
        ) : (
          <ul className="divide-y text-xs">
            {events.map((ev) => (
              <li
                key={ev.event_id}
                className="flex items-center gap-2 px-3 py-1.5"
              >
                <span className="text-gray-400">#{ev.seq}</span>
                <span className="font-mono font-medium">{ev.type}</span>
                {ev.subagent && (
                  <span className="rounded bg-gray-100 px-1 text-gray-500">
                    {ev.subagent}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Confirmation modal */}
      {pendingConfirmation && (
        <ConfirmationModal
          prompt={pendingConfirmation.prompt}
          options={pendingConfirmation.options}
          onSelect={(option) => {
            api
              .submitHints(jobId!, [`__confirmation:${option}`])
              .catch(() => {});
          }}
        />
      )}
    </div>
  );
}
