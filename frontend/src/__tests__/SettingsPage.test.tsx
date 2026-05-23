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

describe("SettingsPage", () => {
  it("displays user email", async () => {
    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(screen.getByText("test@test.com")).toBeInTheDocument();
  });

  it("shows quota usage when loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          concurrent_jobs: 1,
          concurrent_limit: 2,
          monthly_jobs: 10,
          monthly_limit: 50,
          daily_walltime_s: 3600,
          daily_walltime_limit_s: 14400,
          artifact_storage_bytes: 1073741824,
          artifact_storage_limit_bytes: 21474836480,
        }),
    } as Response);

    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(await screen.findByText(/10.*\/.*50/)).toBeInTheDocument();
  });

  it("has account section heading", async () => {
    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(
      screen.getByRole("heading", { name: /account/i }),
    ).toBeInTheDocument();
  });
});
