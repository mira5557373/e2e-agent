import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ViewportSwitcher } from "../components/ViewportSwitcher";

describe("ViewportSwitcher", () => {
  it("renders Desktop and Mobile buttons", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} />,
    );
    expect(screen.getByRole("button", { name: /desktop/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /mobile/i })).toBeInTheDocument();
  });

  it("highlights the active viewport", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} />,
    );
    const desktop = screen.getByRole("button", { name: /desktop/i });
    expect(desktop.className).toContain("bg-blue-600");
  });

  it("calls onChange with 'mobile' when Mobile is clicked", () => {
    const onChange = vi.fn();
    render(
      <ViewportSwitcher active="desktop" onChange={onChange} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /mobile/i }));
    expect(onChange).toHaveBeenCalledWith("mobile");
  });

  it("calls onChange with 'desktop' when Desktop is clicked", () => {
    const onChange = vi.fn();
    render(
      <ViewportSwitcher active="mobile" onChange={onChange} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /desktop/i }));
    expect(onChange).toHaveBeenCalledWith("desktop");
  });

  it("active viewport button has aria-pressed=true", () => {
    render(<ViewportSwitcher active="desktop" onChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: /desktop/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /mobile/i })).toHaveAttribute("aria-pressed", "false");
  });

  it("displays FPS level badge when provided", () => {
    render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="medium" />,
    );
    expect(screen.getByText("5 FPS")).toBeInTheDocument();
  });

  it("displays FPS badge for all levels", () => {
    const { rerender } = render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="high" />,
    );
    expect(screen.getByText("10 FPS")).toBeInTheDocument();

    rerender(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="low" />,
    );
    expect(screen.getByText("2 FPS")).toBeInTheDocument();
  });
});
