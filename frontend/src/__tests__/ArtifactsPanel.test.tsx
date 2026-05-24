import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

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

describe("ArtifactsPanel", () => {
  it("renders loading state", async () => {
    globalThis.fetch = vi.fn().mockReturnValue(new Promise(() => {}));
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(screen.getByText(/loading artifacts/i)).toBeInTheDocument();
  });

  it("renders empty state when no artifacts", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ artifacts: [] }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText(/no artifacts/i)).toBeInTheDocument();
  });

  it("renders artifact items with kind and size", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 2048, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
            { id: "a2", kind: "screenshot", size_bytes: 51200, content_type: "image/png", url: "https://s3.example.com/shot.png" },
          ],
        }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText("trace")).toBeInTheDocument();
    expect(screen.getByText("screenshot")).toBeInTheDocument();
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();
    expect(screen.getByText("50.0 KB")).toBeInTheDocument();
  });

  it("renders download links", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 1024, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
          ],
        }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    const link = await screen.findByRole("link", { name: /download/i });
    expect(link).toHaveAttribute("href", "https://s3.example.com/trace.zip");
  });
});
