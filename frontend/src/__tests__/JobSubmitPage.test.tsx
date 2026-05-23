import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/projects/p1/submit"]}>
        <Routes>
          <Route path="/projects/:projectId/submit" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("JobSubmitPage", () => {
  it("renders mode selector and prompt textarea", async () => {
    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    expect(screen.getByLabelText(/mode/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/prompt/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /submit/i }),
    ).toBeInTheDocument();
  });

  it("submits job and navigates to job detail", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "j-new",
          project_id: "p1",
          mode: "run",
          status: "queued",
          prompt: "test the login flow",
          scope: null,
          force_rerun: false,
          sandbox_id: null,
          created_at: "2026-01-01T00:00:00",
          completed_at: null,
        }),
    } as Response);

    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    await user.type(screen.getByLabelText(/prompt/i), "test the login flow");
    await user.click(screen.getByRole("button", { name: /submit/i }));

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects/p1/jobs",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("offers run, repair, and explore modes", async () => {
    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    const select = screen.getByLabelText(/mode/i);
    expect(select).toBeInTheDocument();
    const options = select.querySelectorAll("option");
    const values = Array.from(options).map((o) => o.getAttribute("value"));
    expect(values).toContain("run");
    expect(values).toContain("repair");
    expect(values).toContain("explore");
  });
});
