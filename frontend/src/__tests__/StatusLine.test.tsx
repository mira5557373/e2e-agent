import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { StatusLine } from "../components/StatusLine";
import type { TypedJobEvent } from "../api/events";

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

describe("StatusLine", () => {
  it("shows waiting for job when no events", () => {
    render(<StatusLine events={[]} />);
    expect(screen.getByText(/waiting for job to start/i)).toBeInTheDocument();
  });

  it("shows indexing status from IndexReady", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "IndexReady" as const,
        framework: "nextjs",
        monorepo_layout: null,
        routes: 12,
        components: 5,
        endpoints: 3,
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/indexed.*nextjs.*12 routes/i)).toBeInTheDocument();
  });

  it("shows drafting status from DraftStarted", () => {
    const events: TypedJobEvent[] = [
      { ...BASE, type: "DraftStarted" as const, mode: "authoring" },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/drafting/i)).toBeInTheDocument();
  });

  it("shows test running from TestRunStarted", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "TestRunStarted" as const,
        spec_path: "tests/login.spec.ts",
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/running.*login\.spec\.ts/i)).toBeInTheDocument();
  });

  it("shows failure classification", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "FailureClassified" as const,
        top_kind: "selector_not_found",
        top_confidence: 92,
        total_classifications: 3,
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/selector_not_found/i)).toBeInTheDocument();
  });

  it("shows file patched status", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "FilePatched" as const,
        path: "tests/login.spec.ts",
        description: "Fix selector for login button",
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/fix selector/i)).toBeInTheDocument();
  });

  it("shows job completed", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "JobCompleted" as const,
        status: "success",
        result_count: 5,
        total_usd: 0.42,
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/completed.*5 tests/i)).toBeInTheDocument();
  });

  it("shows job failed", () => {
    const events: TypedJobEvent[] = [
      {
        ...BASE,
        type: "JobFailed" as const,
        reason: "Budget exceeded",
        error: "budget_exceeded",
      },
    ];
    render(<StatusLine events={events} />);
    expect(screen.getByText(/failed.*budget/i)).toBeInTheDocument();
  });

  it("derives status from latest event only", () => {
    const events: TypedJobEvent[] = [
      { ...BASE, type: "DraftStarted" as const, mode: "authoring" },
      {
        ...BASE,
        event_id: "e2",
        seq: 2,
        type: "TestRunStarted" as const,
        spec_path: "tests/login.spec.ts",
      },
    ];
    render(<StatusLine events={events} />);
    // Should show TestRunStarted (last), not DraftStarted
    expect(screen.getByText(/running.*login\.spec\.ts/i)).toBeInTheDocument();
    expect(screen.queryByText(/drafting/i)).not.toBeInTheDocument();
  });
});
