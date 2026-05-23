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

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/jobs/j1"]}>
        <Routes>
          <Route path="/jobs/:jobId" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const JOB = {
  id: "j1",
  project_id: "p1",
  mode: "run",
  status: "completed",
  prompt: "test login flow",
  scope: null,
  force_rerun: false,
  sandbox_id: "sb-1",
  created_at: "2026-01-02T00:00:00",
  completed_at: "2026-01-02T00:05:00",
};

const EVENTS = {
  events: [
    {
      event_id: "e1",
      seq: 1,
      type: "JobStarted",
      parent_event_id: null,
      payload: { job_id: "j1" },
      created_at: "2026-01-02T00:00:00",
    },
    {
      event_id: "e2",
      seq: 2,
      type: "FlowDiscovered",
      parent_event_id: null,
      payload: { route: "/login", intent: "login flow" },
      created_at: "2026-01-02T00:00:05",
    },
    {
      event_id: "e3",
      seq: 3,
      type: "JobCompleted",
      parent_event_id: null,
      payload: { status: "completed" },
      created_at: "2026-01-02T00:05:00",
    },
  ],
};

describe("JobDetailPage", () => {
  it("shows job status and prompt", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("completed")).toBeInTheDocument();
    expect(screen.getByText("test login flow")).toBeInTheDocument();
  });

  it("renders event timeline entries", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("JobStarted")).toBeInTheDocument();
    expect(screen.getByText("FlowDiscovered")).toBeInTheDocument();
    expect(screen.getByText("JobCompleted")).toBeInTheDocument();
  });

  it("shows event sequence numbers", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("#1")).toBeInTheDocument();
    expect(screen.getByText("#2")).toBeInTheDocument();
    expect(screen.getByText("#3")).toBeInTheDocument();
  });
});
