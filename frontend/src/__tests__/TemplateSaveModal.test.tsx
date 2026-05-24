import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

vi.mock("../api/client", () => ({
  api: {
    createTemplate: vi.fn().mockResolvedValue({
      id: "t1",
      name: "My Template",
      git_url: "https://github.com/x/y",
      base_url: "http://localhost:3000",
      runner_mode: "managed",
      network_policy: null,
      redaction_policy: null,
      created_at: "2026-05-24T00:00:00Z",
    }),
  },
}));

const PROJECT = {
  id: "p1",
  git_url: "https://github.com/x/y",
  base_url: "http://localhost:3000",
  runner_mode: "managed",
  created_at: "2026-05-24T00:00:00Z",
};

describe("TemplateSaveModal", () => {
  it("renders form with project fields pre-filled", async () => {
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={vi.fn()} />,
      { wrapper: Wrapper },
    );
    expect(screen.getByLabelText(/name/i)).toBeInTheDocument();
    expect(screen.getByText(PROJECT.git_url)).toBeInTheDocument();
    expect(screen.getByText(PROJECT.base_url)).toBeInTheDocument();
  });

  it("calls createTemplate on submit", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    const { api } = await import("../api/client");
    render(
      <TemplateSaveModal project={PROJECT} onClose={onClose} />,
      { wrapper: Wrapper },
    );
    const nameInput = screen.getByLabelText(/name/i);
    await user.clear(nameInput);
    await user.type(nameInput, "My Template");
    await user.click(screen.getByRole("button", { name: /save/i }));
    expect(api.createTemplate).toHaveBeenCalledWith({
      name: "My Template",
      git_url: PROJECT.git_url,
      base_url: PROJECT.base_url,
      runner_mode: PROJECT.runner_mode,
    });
  });

  it("calls onClose when cancel clicked", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={onClose} />,
      { wrapper: Wrapper },
    );
    await user.click(screen.getByRole("button", { name: /cancel/i }));
    expect(onClose).toHaveBeenCalled();
  });

  it("disables save when name is empty", async () => {
    const user = userEvent.setup();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={vi.fn()} />,
      { wrapper: Wrapper },
    );
    const nameInput = screen.getByLabelText(/name/i);
    const saveBtn = screen.getByRole("button", { name: /save/i });
    await user.clear(nameInput);
    expect(saveBtn).toBeDisabled();
  });
});
