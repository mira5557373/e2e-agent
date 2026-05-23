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
      <MemoryRouter initialEntries={["/projects/p1"]}>
        <Routes>
          <Route path="/projects/:projectId" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const PROJECT = {
  id: "p1",
  git_url: "https://github.com/test/repo",
  base_url: "http://localhost:3000",
  runner_mode: "managed",
  created_at: "2026-01-01T00:00:00",
};

const JOBS = {
  jobs: [
    {
      id: "j1",
      project_id: "p1",
      mode: "run",
      status: "completed",
      prompt: "test login flow",
      scope: null,
      force_rerun: false,
      sandbox_id: null,
      created_at: "2026-01-02T00:00:00",
      completed_at: "2026-01-02T00:05:00",
    },
  ],
  total: 1,
};

describe("ProjectDetailPage", () => {
  it("shows project info and recent jobs", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [PROJECT, JOBS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { ProjectDetailPage } = await import("../pages/ProjectDetailPage");
    render(<ProjectDetailPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText("https://github.com/test/repo"),
    ).toBeInTheDocument();
    expect(screen.getByText("completed")).toBeInTheDocument();
  });

  it("has a link to submit a new job", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(PROJECT),
    } as Response);

    const { ProjectDetailPage } = await import("../pages/ProjectDetailPage");
    render(<ProjectDetailPage />, { wrapper: Wrapper });

    expect(
      await screen.findByRole("link", { name: /new job/i }),
    ).toBeInTheDocument();
  });
});
