import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";

describe("ReconnectToast", () => {
  it("renders nothing when visible is false", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    const { container } = render(<ReconnectToast visible={false} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders reconnecting message when visible", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    render(<ReconnectToast visible={true} />);
    expect(screen.getByText(/reconnecting/i)).toBeInTheDocument();
  });

  it("has role=status for screen readers", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    render(<ReconnectToast visible={true} />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("has aria-live=polite", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    render(<ReconnectToast visible={true} />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
  });
});
