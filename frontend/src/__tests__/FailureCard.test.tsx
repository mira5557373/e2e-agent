import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { FailureCard } from "../components/FailureCard";
import type { FailureClassifiedEvent } from "../api/events";

const BASE: Omit<FailureClassifiedEvent, "top_kind" | "top_confidence" | "total_classifications"> = {
  event_id: "e1",
  seq: 1,
  type: "FailureClassified",
  parent_event_id: null,
  job_id: "j1",
  flow_id: "f1",
  subagent: "debugger",
  timestamp: 1700000000,
  level: "warn",
  schema_version: 1,
  event_version: 1,
};

function failureEvent(overrides: Partial<FailureClassifiedEvent> = {}): FailureClassifiedEvent {
  return {
    ...BASE,
    top_kind: "selector_not_found",
    top_confidence: 0.92,
    total_classifications: 3,
    ...overrides,
  };
}

describe("FailureCard", () => {
  it("renders the failure kind badge", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.getByText("selector_not_found")).toBeInTheDocument();
  });

  it("renders confidence as percentage", () => {
    render(<FailureCard event={failureEvent({ top_confidence: 0.85 })} />);
    expect(screen.getByText("85%")).toBeInTheDocument();
  });

  it("renders screenshot thumbnail when screenshot_url present", () => {
    render(
      <FailureCard
        event={failureEvent({ screenshot_url: "https://s3.example.com/shot.png" })}
      />,
    );
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "https://s3.example.com/shot.png");
  });

  it("does not render screenshot when screenshot_url absent", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("renders fix summary when present", () => {
    render(
      <FailureCard
        event={failureEvent({ fix_summary: "Changed selector to role=button" })}
      />,
    );
    expect(screen.getByText("Changed selector to role=button")).toBeInTheDocument();
  });

  it("renders trace link when trace_url present", () => {
    render(
      <FailureCard
        event={failureEvent({ trace_url: "https://s3.example.com/trace.zip" })}
      />,
    );
    const link = screen.getByRole("link", { name: /trace/i });
    expect(link).toHaveAttribute("href", "https://s3.example.com/trace.zip");
  });

  it("does not render trace link when absent", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
