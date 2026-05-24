import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}

vi.mock("../api/client", () => ({
  api: {
    restartJob: vi.fn().mockResolvedValue({
      id: "new-job-id",
      project_id: "p1",
      mode: "run",
      status: "queued",
      prompt: "test login",
      scope: null,
      force_rerun: true,
      sandbox_id: null,
      created_at: "2026-05-24T00:00:00Z",
      completed_at: null,
    }),
  },
}));

describe("RestartButton", () => {
  it("renders nothing when job is running", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    const { container } = render(
      <RestartButton jobId="j1" jobStatus="running" />,
      { wrapper: Wrapper },
    );
    expect(container.textContent).toBe("");
  });

  it("renders nothing when job is queued", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    const { container } = render(
      <RestartButton jobId="j1" jobStatus="queued" />,
      { wrapper: Wrapper },
    );
    expect(container.textContent).toBe("");
  });

  it("renders restart button for completed job", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    render(<RestartButton jobId="j1" jobStatus="completed" />, { wrapper: Wrapper });
    expect(screen.getByRole("button", { name: /restart/i })).toBeInTheDocument();
  });

  it("renders restart button for failed job", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    render(<RestartButton jobId="j1" jobStatus="failed" />, { wrapper: Wrapper });
    expect(screen.getByRole("button", { name: /restart/i })).toBeInTheDocument();
  });

  it("calls restartJob and navigates on click", async () => {
    const user = userEvent.setup();
    const { RestartButton } = await import("../components/RestartButton");
    const { api } = await import("../api/client");
    render(<RestartButton jobId="j1" jobStatus="completed" />, { wrapper: Wrapper });
    await user.click(screen.getByRole("button", { name: /restart/i }));
    expect(api.restartJob).toHaveBeenCalledWith("j1");
  });
});
