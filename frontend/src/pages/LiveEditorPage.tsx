import { useCallback, useEffect, useMemo, useRef } from "react";
import { useParams } from "react-router";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import { useJobStream } from "../hooks/useJobStream";
import { useEventStore } from "../stores/eventStore";
import { useTimelineStore, type ActiveTab } from "../stores/timelineStore";
import { buildTimelineTree, collectAllParentIds } from "../lib/timeline-tree";
import { extractHints } from "../lib/hints";
import { AgentBanner } from "../components/AgentBanner";
import { StatusLine } from "../components/StatusLine";
import { LazyMonacoEditor } from "../components/MonacoEditor";
import { ConfirmationModal } from "../components/ConfirmationModal";
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import { ViewportSwitcher } from "../components/ViewportSwitcher";
import { CostTicker } from "../components/CostTicker";
import { EventTimeline } from "../components/EventTimeline";
import { TimelineFilters } from "../components/TimelineFilters";
import { DiffView } from "../components/DiffView";
import { ArtifactsPanel } from "../components/ArtifactsPanel";
import { isConfirmationRequired } from "../api/events";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "../hooks/useScreencast";
import { useHistoryStore } from "../stores/historyStore";
import { useHistoryPlayback } from "../hooks/useHistoryPlayback";
import { HistoryScrubber } from "../components/HistoryScrubber";
import { RestartButton } from "../components/RestartButton";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { ReconnectToast } from "../components/ReconnectToast";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

const TABS: { id: ActiveTab; label: string }[] = [
  { id: "live", label: "Live" },
  { id: "diff", label: "Diff" },
  { id: "artifacts", label: "Artifacts" },
  { id: "history", label: "History" },
];

export default function LiveEditorPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const hintTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastHintsRef = useRef<string[]>([]);

  const { isReconnecting } = useJobStream(jobId);

  const events = useEventStore((s) => s.events);
  const currentFilePath = useEventStore((s) => s.currentFilePath);
  const fileContent = useEventStore((s) => s.fileContent);
  const fileVersion = useEventStore((s) => s.fileVersion);
  const isConnected = useEventStore((s) => s.isConnected);
  const setFileContent = useEventStore((s) => s.setFileContent);
  const latestFrame = useScreencastStore((s) => s.latestFrame);
  const { changeViewport, fpsLevel, viewport } = useScreencast(jobId);
  const activeTab = useTimelineStore((s) => s.activeTab);
  const setActiveTab = useTimelineStore((s) => s.setActiveTab);

  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const frozenFileContent = useHistoryStore((s) => s.frozenFileContent);
  const frozenFrameUrl = useHistoryStore((s) => s.frozenFrameUrl);
  const exitHistory = useHistoryStore((s) => s.exitHistory);

  useHistoryPlayback(jobId, events);

  const parentEventIds = useMemo(() => {
    const tree = buildTimelineTree(events);
    return collectAllParentIds(tree);
  }, [events]);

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

  const handleTabChange = useCallback(
    (tab: ActiveTab) => {
      if (activeTab === "history" && tab !== "history") {
        exitHistory();
      }
      setActiveTab(tab);
    },
    [activeTab, exitHistory, setActiveTab],
  );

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

  const effectiveContent = frozenSeq !== null ? (frozenFileContent ?? "") : (fileContent ?? "");
  const isReadOnly = frozenSeq !== null;

  if (jobQ.isLoading) return <p className="p-4 text-gray-500 dark:text-gray-400">Loading...</p>;
  if (jobQ.error) return <p className="p-4 text-red-600 dark:text-red-400">Job not found</p>;

  const job = jobQ.data!;
  const isActive = job.status === "running" || job.status === "queued";

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col bg-white dark:bg-gray-900">
      {/* Job header */}
      <div className="flex items-center justify-between border-b bg-white px-4 py-2 dark:border-gray-700 dark:bg-gray-800">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-semibold">Job</h1>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[job.status] ?? "bg-gray-100"}`}
          >
            {job.status}
          </span>
          <span className="text-sm text-gray-500">{job.mode}</span>
          <CostTicker events={events} />
        </div>
        <div className="flex items-center gap-2">
          <RestartButton jobId={jobId!} jobStatus={job.status} />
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
        <div className="flex w-1/2 flex-col border-r dark:border-gray-700">
          <AgentBanner filePath={currentFilePath} connected={isConnected} />
          <div className="min-h-0 flex-1">
            <ErrorBoundary
              fallback={
                <div className="flex h-full items-center justify-center text-sm text-gray-500 dark:text-gray-400">
                  Editor failed to load. Refresh the page.
                </div>
              }
            >
              <LazyMonacoEditor
                content={effectiveContent}
                language="typescript"
                onChange={isReadOnly ? undefined : handleEditorChange}
              />
            </ErrorBoundary>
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
            <ErrorBoundary>
              {frozenFrameUrl ? (
                <div className="flex h-full w-full items-center justify-center bg-gray-900">
                  <img
                    src={frozenFrameUrl}
                    alt="Frozen screencast frame"
                    className="max-h-full max-w-full object-contain"
                  />
                </div>
              ) : (
                <ScreencastCanvas frame={latestFrame} />
              )}
            </ErrorBoundary>
          </div>
        </div>
      </div>

      {/* Tab bar */}
      <div className="flex border-t bg-white dark:border-gray-700 dark:bg-gray-800" role="tablist">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => handleTabChange(tab.id)}
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === tab.id
                ? "border-b-2 border-blue-500 text-blue-600"
                : "text-gray-400 dark:text-gray-500"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Status line */}
      <StatusLine events={events} />

      {activeTab === "live" && (
        <>
          <TimelineFilters parentEventIds={parentEventIds} />
          <EventTimeline events={events} />
        </>
      )}
      {activeTab === "diff" && jobId && <DiffView jobId={jobId} />}
      {activeTab === "artifacts" && jobId && <ArtifactsPanel jobId={jobId} />}
      {activeTab === "history" && <HistoryScrubber events={events} />}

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
      <ReconnectToast visible={isReconnecting} />
    </div>
  );
}
