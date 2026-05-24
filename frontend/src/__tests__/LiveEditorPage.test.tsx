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
  useJobStream: vi.fn(),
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
});
