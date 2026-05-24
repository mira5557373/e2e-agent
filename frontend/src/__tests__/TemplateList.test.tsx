import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("TemplateList", () => {
  it("renders loading state", async () => {
    vi.spyOn(globalThis, "fetch").mockReturnValueOnce(new Promise(() => {}));
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(screen.getByText(/loading templates/i)).toBeInTheDocument();
  });

  it("renders empty state", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ templates: [], total: 0 }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(await screen.findByText(/no templates/i)).toBeInTheDocument();
  });

  it("renders template items", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "My Template",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(await screen.findByText("My Template")).toBeInTheDocument();
    expect(screen.getByText("managed")).toBeInTheDocument();
  });

  it("calls onApply when Use button clicked", async () => {
    const onApply = vi.fn();
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "Starter",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={onApply} />, { wrapper: Wrapper });
    const useBtn = await screen.findByRole("button", { name: /use/i });
    await user.click(useBtn);
    expect(onApply).toHaveBeenCalledWith("t1");
  });

  it("deletes a template", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce({
        ok: true,
        json: () =>
          Promise.resolve({
            templates: [
              {
                id: "t1",
                name: "ToDelete",
                git_url: "https://github.com/x/y",
                base_url: "http://localhost:3000",
                runner_mode: "managed",
                network_policy: null,
                redaction_policy: null,
                created_at: "2026-05-24T00:00:00Z",
              },
            ],
            total: 1,
          }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve({ status: "deleted" }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve({ templates: [], total: 0 }),
      } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    const deleteBtn = await screen.findByRole("button", { name: /delete/i });
    await user.click(deleteBtn);
    expect(globalThis.fetch).toHaveBeenCalledTimes(3);
  });
});
