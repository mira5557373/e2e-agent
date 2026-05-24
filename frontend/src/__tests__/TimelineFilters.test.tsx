import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";

const mockToggleSubagent = vi.fn();
const mockToggleLevel = vi.fn();
const mockCollapseAll = vi.fn();
const mockExpandAll = vi.fn();

vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    toggleSubagent: mockToggleSubagent,
    toggleLevel: mockToggleLevel,
    collapseAll: mockCollapseAll,
    expandAll: mockExpandAll,
  }));
  return { useTimelineStore: store };
});

describe("TimelineFilters", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders subagent filter buttons", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    expect(screen.getByRole("button", { name: /coordinator/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /explorer/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /author/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /debugger/i })).toBeInTheDocument();
  });

  it("calls toggleSubagent when subagent chip clicked", async () => {
    const user = userEvent.setup();
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    await user.click(screen.getByRole("button", { name: /^author$/i }));
    expect(mockToggleSubagent).toHaveBeenCalledWith("author");
  });

  it("renders level filter buttons", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    expect(screen.getByRole("button", { name: /^error$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^warn$/i })).toBeInTheDocument();
  });

  it("subagent buttons have aria-pressed", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    const coordBtn = screen.getByRole("button", { name: /coordinator/i });
    expect(coordBtn).toHaveAttribute("aria-pressed", "false");
  });

  it("active subagent button has aria-pressed=true", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.setState({ subagentFilters: new Set(["coordinator"]) });
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    const coordBtn = screen.getByRole("button", { name: /coordinator/i });
    expect(coordBtn).toHaveAttribute("aria-pressed", "true");
  });

  it("renders expand/collapse buttons", async () => {
    const user = userEvent.setup();
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={["e1", "e2"]} />);
    await user.click(screen.getByRole("button", { name: /expand all/i }));
    expect(mockExpandAll).toHaveBeenCalledWith(["e1", "e2"]);
    await user.click(screen.getByRole("button", { name: /collapse all/i }));
    expect(mockCollapseAll).toHaveBeenCalled();
  });
});
