import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import type { FrameEntry } from "../api/screencast-types";

describe("ScreencastCanvas", () => {
  it("renders 'No signal' placeholder when frame is null", () => {
    render(<ScreencastCanvas frame={null} />);
    expect(screen.getByText("No signal")).toBeInTheDocument();
  });

  it("renders a canvas element when frame is provided", () => {
    const frame: FrameEntry = {
      jpeg_base64: "/9j/4AAQSkZJRg==",
      width: 1280,
      height: 720,
      timestamp: Date.now(),
      byteSize: 14,
    };
    const { container } = render(<ScreencastCanvas frame={frame} />);
    const canvas = container.querySelector("canvas");
    expect(canvas).toBeInTheDocument();
  });

  it("applies correct CSS classes for layout", () => {
    const { container } = render(<ScreencastCanvas frame={null} />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("bg-gray-900");
  });

  it("canvas has data-testid for e2e targeting", () => {
    const frame: FrameEntry = {
      jpeg_base64: "/9j/4AAQSkZJRg==",
      width: 1280,
      height: 720,
      timestamp: Date.now(),
      byteSize: 14,
    };
    render(<ScreencastCanvas frame={frame} />);
    expect(screen.getByTestId("screencast-canvas")).toBeInTheDocument();
  });
});
