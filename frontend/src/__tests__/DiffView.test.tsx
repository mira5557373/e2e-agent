import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@monaco-editor/react", () => ({
  default: (props: { value?: string }) => (
    <div data-testid="mock-monaco">{props.value ?? ""}</div>
  ),
  DiffEditor: (props: { original?: string; modified?: string }) => (
    <div data-testid="mock-diff-editor">
      <span data-testid="diff-original">{props.original ?? ""}</span>
      <span data-testid="diff-modified">{props.modified ?? ""}</span>
    </div>
  ),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

let originalFetch: typeof globalThis.fetch;

beforeEach(() => {
  originalFetch = globalThis.fetch;
});

afterEach(() => {
  globalThis.fetch = originalFetch;
});

describe("DiffView", () => {
  it("renders loading state", async () => {
    globalThis.fetch = vi.fn().mockReturnValue(new Promise(() => {}));
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(screen.getByText(/loading diff/i)).toBeInTheDocument();
  });

  it("renders 'no diff' when fetch fails", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: () => Promise.resolve({ detail: "no diff available" }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText(/no diff available/i)).toBeInTheDocument();
  });

  it("renders Monaco DiffEditor with original and modified", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "old code",
          modified: "new code",
          is_repair: true,
        }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByTestId("mock-diff-editor")).toBeInTheDocument();
    expect(screen.getByTestId("diff-original").textContent).toBe("old code");
    expect(screen.getByTestId("diff-modified").textContent).toBe("new code");
  });

  it("renders file path header", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "",
          modified: "code",
          is_repair: false,
        }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText("tests/login.spec.ts")).toBeInTheDocument();
  });
});
