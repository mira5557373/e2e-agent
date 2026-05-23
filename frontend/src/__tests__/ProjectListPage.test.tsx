import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router";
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
      <BrowserRouter>{children}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("ProjectListPage", () => {
  it("shows loading state initially", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      () => new Promise(() => {}),
    );

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(screen.getByText(/loading/i)).toBeInTheDocument();
  });

  it("renders project cards when data loads", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          projects: [
            {
              id: "p1",
              git_url: "https://github.com/test/repo",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              created_at: "2026-01-01T00:00:00",
            },
          ],
          total: 1,
        }),
    } as Response);

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText("https://github.com/test/repo"),
    ).toBeInTheDocument();
  });

  it("shows empty state when no projects", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    } as Response);

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(await screen.findByText(/no projects/i)).toBeInTheDocument();
  });
});
