import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect } from "vitest";
import { CostTicker } from "../components/CostTicker";
import type { TypedJobEvent, CostUpdateEvent } from "../api/events";

const BASE = {
  event_id: "e1",
  seq: 1,
  parent_event_id: null,
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function costEvent(usd: number, tokens: number, breakdown: CostUpdateEvent["breakdown"] = {}): CostUpdateEvent {
  return {
    ...BASE,
    type: "CostUpdate",
    total_usd: usd,
    total_tokens: tokens,
    breakdown,
  };
}

describe("CostTicker", () => {
  it("renders nothing when no CostUpdate events", () => {
    const events: TypedJobEvent[] = [{ ...BASE, type: "JobStarted", mode: "run" } as TypedJobEvent];
    const { container } = render(<CostTicker events={events} />);
    expect(container.textContent).toBe("");
  });

  it("renders total USD from latest CostUpdate", () => {
    const events: TypedJobEvent[] = [
      costEvent(0.10, 1000),
      costEvent(0.25, 2500),
    ];
    render(<CostTicker events={events} />);
    expect(screen.getByText("$0.25")).toBeInTheDocument();
  });

  it("formats zero cost as $0.00", () => {
    render(<CostTicker events={[costEvent(0, 0)]} />);
    expect(screen.getByText("$0.00")).toBeInTheDocument();
  });

  it("shows per-subagent breakdown on hover", async () => {
    const user = userEvent.setup();
    const events: TypedJobEvent[] = [
      costEvent(1.50, 5000, {
        author: { usd: 0.80, tokens: 3000 },
        debugger: { usd: 0.70, tokens: 2000 },
      }),
    ];
    render(<CostTicker events={events} />);
    const ticker = screen.getByText("$1.50");
    await user.hover(ticker);
    expect(screen.getByText(/author/i)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.80/)).toBeInTheDocument();
    expect(screen.getByText(/debugger/i)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.70/)).toBeInTheDocument();
  });
});
