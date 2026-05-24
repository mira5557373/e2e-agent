// ---------------------------------------------------------------------------
// Integration tests — Live Editor event flow
// Exercises real hooks and stores through the LiveEditorPage, with minimal
// mocking of browser APIs and heavy-weight externals (Monaco, WebSocket).
// ---------------------------------------------------------------------------

import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

// === MOCKS (must come before component imports) ===========================

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

vi.mock("@monaco-editor/react", () => ({
  default: (props: { value?: string }) => (
    <div data-testid="monaco">{props.value ?? ""}</div>
  ),
}));

vi.mock("../hooks/useJobStream", () => ({
  useJobStream: vi.fn(() => ({ isReconnecting: false })),
}));

// Real-ish zustand store for eventStore — we set state directly in tests
vi.mock("../stores/eventStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    events: [] as any[],
    currentFilePath: null as string | null,
    fileContent: null as string | null,
    fileVersion: 0,
    isConnected: true,
    addEvent: vi.fn(),
    addEvents: vi.fn(),
    setFileContent: vi.fn(),
    setConnected: vi.fn(),
    clear: vi.fn(),
  }));
  return { useEventStore: store };
});

vi.mock("../hooks/useScreencast", () => ({
  useScreencast: () => ({
    handleFrame: vi.fn(),
    changeViewport: vi.fn(),
    fpsLevel: "high" as const,
    viewport: "desktop" as const,
  }),
}));

vi.mock("../stores/screencastStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    latestFrame: null,
    viewport: "desktop",
    fpsLevel: "high",
    isStreaming: false,
    bytesPerSecond: 0,
    frameCount: 0,
    pushFrame: vi.fn(),
    setViewport: vi.fn(),
    setFpsLevel: vi.fn(),
    setStreaming: vi.fn(),
    setBytesPerSecond: vi.fn(),
    clear: vi.fn(),
  }));
  return { useScreencastStore: store };
});

vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    activeTab: "live" as string,
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    setActiveTab: vi.fn(),
    toggleSubagent: vi.fn(),
    toggleLevel: vi.fn(),
    toggleType: vi.fn(),
    toggleExpanded: vi.fn(),
    expandAll: vi.fn(),
    collapseAll: vi.fn(),
    clear: vi.fn(),
  }));
  return { useTimelineStore: store };
});

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    seekTo: vi.fn(),
    advanceTo: vi.fn(),
    play: vi.fn(),
    pause: vi.fn(),
    setSpeed: vi.fn(),
    setFrozenFile: vi.fn(),
    setFrozenFrame: vi.fn(),
    exitHistory: vi.fn(),
  }));
  return { useHistoryStore: store };
});

vi.mock("../hooks/useHistoryPlayback", () => ({
  useHistoryPlayback: vi.fn(),
}));

vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: ({ count }: { count: number }) => ({
    getVirtualItems: () =>
      Array.from({ length: count }, (_, i) => ({
        index: i,
        start: i * 36,
        size: 36,
        key: i,
      })),
    getTotalSize: () => count * 36,
    measureElement: () => {},
  }),
}));

// === JOB FIXTURE ==========================================================

const JOB = {
  id: "j1",
  project_id: "p1",
  mode: "run",
  status: "running",
  prompt: "test login flow",
  scope: null,
  force_rerun: false,
  sandbox_id: "sb-1",
  created_at: "2026-01-02T00:00:00",
  completed_at: null,
};

// Global fetch mock — returns the running job for any request
const fetchSpy = vi
  .spyOn(globalThis, "fetch")
  .mockResolvedValue({
    ok: true,
    json: () => Promise.resolve(JOB),
  } as Response);

// === HELPERS ==============================================================

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/jobs/j1/live"]}>
        <Routes>
          <Route path="/jobs/:jobId/live" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

// === TESTS ================================================================

describe("Integration: Live Editor Event Flow", () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    fetchSpy.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(JOB),
    } as Response);
    // Reset eventStore between tests
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.setState({
      events: [],
      currentFilePath: null,
      fileContent: null,
      fileVersion: 0,
      isConnected: true,
    });
  });

  // ---------- Test 1: Status badge for running job ----------
  it("displays job status badge for running job", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    await waitFor(() => {
      expect(screen.getByText("running")).toBeInTheDocument();
    });
  });

  // ---------- Test 2: Events rendered in timeline ----------
  it("renders WebSocket events in the timeline", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.setState({
      events: [
        {
          event_id: "evt-1",
          seq: 1,
          type: "JobStarted",
          parent_event_id: null,
          job_id: "j1",
          flow_id: null,
          subagent: "coordinator",
          timestamp: 1700000000,
          level: "info",
          schema_version: 1,
          event_version: 1,
          mode: "run",
        },
      ],
    });

    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    // EventTimeline renders ev.type verbatim
    await waitFor(() => {
      expect(screen.getByText("JobStarted")).toBeInTheDocument();
    });
    // Subagent badge appears in both TimelineFilters and EventTimeline row
    const coordinatorElements = screen.getAllByText("coordinator");
    expect(coordinatorElements.length).toBeGreaterThanOrEqual(1);
  });

  // ---------- Test 3: Hello message on WS open ----------
  it("sends Hello with last_seq on WebSocket open", async () => {
    // Test the JobWebSocket class directly rather than through the full page
    const { JobWebSocket } = await import("../api/ws");

    const instances: any[] = [];
    const MockWS = vi.fn().mockImplementation(function (this: any) {
      this.readyState = 1; // OPEN
      this.close = vi.fn();
      this.send = vi.fn();
      instances.push(this);
      // Fire onopen asynchronously, like a real WebSocket
      setTimeout(() => this.onopen?.(), 0);
      return this;
    });
    vi.stubGlobal("WebSocket", MockWS);

    const client = new JobWebSocket();
    client.connect("j1", "tok", vi.fn(), vi.fn(), vi.fn());

    await waitFor(() => {
      expect(instances.length).toBeGreaterThan(0);
      expect(instances[0].send).toHaveBeenCalledWith(
        JSON.stringify({ type: "Hello", last_seq: 0 }),
      );
    });

    client.disconnect();
    vi.unstubAllGlobals();
  });

  // ---------- Test 4: EventBatch from resume ----------
  it("processes EventBatch from resume into the timeline", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    const { useTimelineStore } = await import("../stores/timelineStore");

    // Expand the parent node so child events are visible in the tree
    useTimelineStore.setState({
      expandedNodes: new Set(["batch-1"]),
    });

    // Simulate receiving a batch of events (as would happen on reconnect)
    useEventStore.setState({
      events: [
        {
          event_id: "batch-1",
          seq: 1,
          type: "JobStarted",
          parent_event_id: null,
          job_id: "j1",
          flow_id: null,
          subagent: "coordinator",
          timestamp: 1700000000,
          level: "info",
          schema_version: 1,
          event_version: 1,
          mode: "run",
        },
        {
          event_id: "batch-2",
          seq: 2,
          type: "FlowStarted",
          parent_event_id: "batch-1",
          job_id: "j1",
          flow_id: "f1",
          subagent: "explorer",
          timestamp: 1700000001,
          level: "info",
          schema_version: 1,
          event_version: 1,
          flow_title: "Login flow",
          priority: "high",
          mode: "run",
        },
      ],
    });

    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    // Both events from the batch should be rendered in the timeline
    await waitFor(() => {
      expect(screen.getByText("JobStarted")).toBeInTheDocument();
    });
    // FlowStarted is visible because the parent node is expanded
    expect(screen.getByText("FlowStarted")).toBeInTheDocument();
    // Sequence numbers
    expect(screen.getByText("#1")).toBeInTheDocument();
    expect(screen.getByText("#2")).toBeInTheDocument();
  });

  // ---------- Test 5: Cancel button ----------
  it("shows cancel button for running job and calls cancelJob on click", async () => {
    const user = userEvent.setup();
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    const cancelBtn = await screen.findByRole("button", { name: /cancel/i });
    expect(cancelBtn).toBeInTheDocument();

    await user.click(cancelBtn);

    // cancelJob calls fetch with the cancel endpoint
    await waitFor(() => {
      const calls = fetchSpy.mock.calls.map((c) => c[0]);
      expect(calls).toContainEqual(
        expect.stringContaining("/api/jobs/j1/cancel"),
      );
    });
  });

  // ---------- Test 6: CostTicker ----------
  it("renders CostTicker when CostUpdate event arrives", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.setState({
      events: [
        {
          event_id: "cost-1",
          seq: 3,
          type: "CostUpdate",
          parent_event_id: null,
          job_id: "j1",
          flow_id: null,
          subagent: null,
          timestamp: 1700000010,
          level: "info",
          schema_version: 1,
          event_version: 1,
          total_usd: 1.23,
          total_tokens: 5000,
          breakdown: { author: { tokens: 5000, usd: 1.23 } },
        },
      ],
    });

    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    await waitFor(() => {
      expect(screen.getByText("$1.23")).toBeInTheDocument();
    });
  });
});
