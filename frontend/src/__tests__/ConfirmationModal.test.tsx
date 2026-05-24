import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { ConfirmationModal } from "../components/ConfirmationModal";

describe("ConfirmationModal", () => {
  it("renders prompt text", () => {
    render(
      <ConfirmationModal
        prompt="Budget soft cap reached. Continue?"
        options={["stop", "continue"]}
        onSelect={vi.fn()}
      />,
    );
    expect(
      screen.getByText(/budget soft cap reached/i),
    ).toBeInTheDocument();
  });

  it("renders option buttons", () => {
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["stop", "continue"]}
        onSelect={vi.fn()}
      />,
    );
    expect(
      screen.getByRole("button", { name: /stop/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /continue/i }),
    ).toBeInTheDocument();
  });

  it("calls onSelect with chosen option", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["stop", "continue"]}
        onSelect={onSelect}
      />,
    );
    await user.click(screen.getByRole("button", { name: /continue/i }));
    expect(onSelect).toHaveBeenCalledWith("continue");
  });

  it("does not render when not visible", () => {
    const { container } = render(
      <ConfirmationModal
        prompt="Continue?"
        options={["stop", "continue"]}
        onSelect={vi.fn()}
        visible={false}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("is accessible with role=dialog", () => {
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["stop", "continue"]}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("traps focus within modal — Tab cycles through buttons", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["continue", "cancel"]}
        onSelect={onSelect}
      />,
    );
    const buttons = screen.getAllByRole("button");
    expect(buttons[0]).toHaveFocus();
    await user.tab();
    expect(buttons[1]).toHaveFocus();
    await user.tab();
    expect(buttons[0]).toHaveFocus();
  });

  it("closes on Escape key", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["continue", "cancel"]}
        onSelect={onSelect}
        onDismiss={() => onSelect("__dismiss")}
      />,
    );
    await user.keyboard("{Escape}");
    expect(onSelect).toHaveBeenCalledWith("__dismiss");
  });

  it("auto-focuses the first button on mount", async () => {
    render(
      <ConfirmationModal
        prompt="Continue?"
        options={["continue", "cancel"]}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getAllByRole("button")[0]).toHaveFocus();
  });
});
