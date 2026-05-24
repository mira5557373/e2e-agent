import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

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
    <div data-testid="mock-monaco">{props.value ?? ""}</div>
  ),
}));

vi.mock("../hooks/useJobStream", () => ({
  useJobStream: vi.fn(() => ({ isReconnecting: false })),
}));

vi.mock("../stores/eventStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    events: [],
    currentFilePath: null,
    fileContent: null,
    fileVersion: 0,
    isConnected: true,
    addEvent: vi.fn(),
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

const mockExitHistory = vi.fn();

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
    exitHistory: mockExitHistory,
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

vi.spyOn(globalThis, "fetch").mockResolvedValue({
  ok: true,
  json: () => Promise.resolve(JOB),
} as Response);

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

describe("LiveEditorPage", () => {
  it("renders the page layout with job header", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(await screen.findByText(/running/i)).toBeInTheDocument();
    expect(screen.getByText("run")).toBeInTheDocument();
  });

  it("renders the Monaco editor area", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(await screen.findByTestId("mock-monaco")).toBeInTheDocument();
  });

  it("renders the agent banner", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText(/waiting for agent/i),
    ).toBeInTheDocument();
  });

  it("renders the status line", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText(/waiting for job/i),
    ).toBeInTheDocument();
  });

  it("renders ScreencastCanvas in the right panel instead of placeholder", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(screen.queryByText("CDP screencast — coming in P4-M2")).not.toBeInTheDocument();
    expect(await screen.findByText("No signal")).toBeInTheDocument();
  });

  it("renders ViewportSwitcher with Desktop and Mobile buttons", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    await screen.findByRole("button", { name: /desktop/i });
    expect(screen.getByRole("button", { name: /mobile/i })).toBeInTheDocument();
  });

  it("renders tab bar with Live tab active", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    const liveTab = await screen.findByRole("tab", { name: /live/i });
    expect(liveTab).toBeInTheDocument();
    expect(liveTab).toHaveAttribute("aria-selected", "true");
  });

  it("renders cancel button for running job", async () => {
    const { default: LiveEditorPage } = await import(
      "../pages/LiveEditorPage"
    );
    render(<LiveEditorPage />, { wrapper: Wrapper });

    expect(
      await screen.findByRole("button", { name: /cancel/i }),
    ).toBeInTheDocument();
  });

  it("renders CostTicker in the job header", async () => {
    const { useEventStore } = await import("../stores/eventStore");
    useEventStore.setState({
      events: [
        {
          event_id: "e1",
          seq: 1,
          parent_event_id: null,
          job_id: "j1",
          flow_id: null,
          subagent: null,
          timestamp: 1700000000,
          level: "info",
          schema_version: 1,
          event_version: 1,
          type: "CostUpdate",
          total_usd: 0.42,
          total_tokens: 1500,
          breakdown: {},
        },
      ],
    });
    const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
    render(<LiveEditorPage />, { wrapper: Wrapper });
    expect(await screen.findByText("$0.42")).toBeInTheDocument();
  });

  it("renders Diff tab as enabled", async () => {
    const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
    render(<LiveEditorPage />, { wrapper: Wrapper });
    const diffTab = await screen.findByRole("tab", { name: /diff/i });
    expect(diffTab).not.toBeDisabled();
  });

  it("renders Artifacts tab as enabled", async () => {
    const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
    render(<LiveEditorPage />, { wrapper: Wrapper });
    const artTab = await screen.findByRole("tab", { name: /artifacts/i });
    expect(artTab).not.toBeDisabled();
  });

  it("renders History tab as enabled", async () => {
    const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
    render(<LiveEditorPage />, { wrapper: Wrapper });
    const histTab = await screen.findByRole("tab", { name: /history/i });
    expect(histTab).not.toBeDisabled();
  });

  it("shows HistoryScrubber when History tab is active", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    const { useEventStore } = await import("../stores/eventStore");
    useTimelineStore.setState({ activeTab: "history" });
    useEventStore.setState({
      events: [
        { event_id: "e1", seq: 1, type: "JobStarted", parent_event_id: null, job_id: "j1", flow_id: null, subagent: null, timestamp: 1700000000, level: "info", schema_version: 1, event_version: 1 },
        { event_id: "e2", seq: 10, type: "JobCompleted", parent_event_id: null, job_id: "j1", flow_id: null, subagent: null, timestamp: 1700000001, level: "info", schema_version: 1, event_version: 1 },
      ] as any,
    });
    const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
    render(<LiveEditorPage />, { wrapper: Wrapper });
    expect(await screen.findByRole("slider")).toBeInTheDocument();
  });
});
