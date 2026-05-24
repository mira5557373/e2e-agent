import { describe, it, expect } from "vitest";
import {
  parseEvent,
  isFilePatched,
  isDraftStarted,
  isDraftCompleted,
  isDraftFailed,
  isJobStarted,
  isJobCompleted,
  isJobFailed,
  isFlowStarted,
  isFlowCompleted,
  isFlowAbandoned,
  isTestRunStarted,
  isTestRunCompleted,
  isFailureClassified,
  isRepairStarted,
  isIndexReady,
  isBudgetWarning,
  isBudgetExhausted,
  isConfirmationRequired,
  isScreencastFrame,
  isCostUpdate,
  isFileDiff,
} from "../api/events";
import type { CostUpdateEvent, FileDiffEvent, FailureClassifiedEvent } from "../api/events";

/** Helper: builds a raw JSON event string with base fields + overrides. */
function makeRaw(overrides: Record<string, unknown>): string {
  return JSON.stringify({
    event_id: "01J0000000000000000000000A",
    seq: 1,
    type: "Unknown",
    parent_event_id: null,
    job_id: "job-1",
    flow_id: null,
    subagent: null,
    timestamp: 1716500000,
    level: "info",
    schema_version: 1,
    event_version: 1,
    ...overrides,
  });
}

describe("parseEvent", () => {
  it("parses FilePatched from JSON string, isFilePatched returns true, fields accessible", () => {
    const raw = makeRaw({
      type: "FilePatched",
      path: "tests/e2e/login.spec.ts",
      description: "Added wait for network idle",
    });
    const event = parseEvent(raw);
    expect(event.type).toBe("FilePatched");
    expect(isFilePatched(event)).toBe(true);

    // Type narrowing works — access event-specific fields
    if (isFilePatched(event)) {
      expect(event.path).toBe("tests/e2e/login.spec.ts");
      expect(event.description).toBe("Added wait for network idle");
    }
  });

  it("parses DraftCompleted, isDraftCompleted returns true", () => {
    const raw = makeRaw({
      type: "DraftCompleted",
      path: "tests/e2e/login.spec.ts",
      selectors_count: 5,
      assertions_count: 3,
    });
    const event = parseEvent(raw);
    expect(event.type).toBe("DraftCompleted");
    expect(isDraftCompleted(event)).toBe(true);

    if (isDraftCompleted(event)) {
      expect(event.path).toBe("tests/e2e/login.spec.ts");
      expect(event.selectors_count).toBe(5);
      expect(event.assertions_count).toBe(3);
    }
  });

  it("parses JobStarted, isJobStarted returns true", () => {
    const raw = makeRaw({
      type: "JobStarted",
      mode: "run",
    });
    const event = parseEvent(raw);
    expect(event.type).toBe("JobStarted");
    expect(isJobStarted(event)).toBe(true);

    if (isJobStarted(event)) {
      expect(event.mode).toBe("run");
    }
  });

  it("parses FailureClassified, isFailureClassified returns true", () => {
    const raw = makeRaw({
      type: "FailureClassified",
      top_kind: "TIMEOUT",
      top_confidence: 0.92,
      total_classifications: 3,
    });
    const event = parseEvent(raw);
    expect(event.type).toBe("FailureClassified");
    expect(isFailureClassified(event)).toBe(true);

    if (isFailureClassified(event)) {
      expect(event.top_kind).toBe("TIMEOUT");
      expect(event.top_confidence).toBe(0.92);
      expect(event.total_classifications).toBe(3);
    }
  });

  it("unknown event type falls back to GenericEvent, all type guards return false", () => {
    const raw = makeRaw({
      type: "SomeFutureEvent",
      custom_field: 42,
    });
    const event = parseEvent(raw);
    expect(event.type).toBe("SomeFutureEvent");

    // All specific type guards return false
    expect(isFilePatched(event)).toBe(false);
    expect(isDraftStarted(event)).toBe(false);
    expect(isDraftCompleted(event)).toBe(false);
    expect(isDraftFailed(event)).toBe(false);
    expect(isJobStarted(event)).toBe(false);
    expect(isJobCompleted(event)).toBe(false);
    expect(isJobFailed(event)).toBe(false);
    expect(isFlowStarted(event)).toBe(false);
    expect(isFlowCompleted(event)).toBe(false);
    expect(isFlowAbandoned(event)).toBe(false);
    expect(isTestRunStarted(event)).toBe(false);
    expect(isTestRunCompleted(event)).toBe(false);
    expect(isFailureClassified(event)).toBe(false);
    expect(isRepairStarted(event)).toBe(false);
    expect(isIndexReady(event)).toBe(false);
    expect(isBudgetWarning(event)).toBe(false);
    expect(isBudgetExhausted(event)).toBe(false);
    expect(isConfirmationRequired(event)).toBe(false);
    expect(isScreencastFrame(event)).toBe(false);

    // Extra fields still accessible via index signature
    expect((event as Record<string, unknown>)["custom_field"]).toBe(42);
  });

  it("all base fields preserved after parsing", () => {
    const raw = makeRaw({
      type: "JobStarted",
      mode: "explore",
      event_id: "01J0ABCDEF0123456789ABCDEF",
      seq: 42,
      parent_event_id: "01J0000000000000000000PARENT",
      job_id: "job-xyz",
      flow_id: "flow-1",
      subagent: "explorer",
      timestamp: 1716512345.678,
      level: "debug",
      schema_version: 2,
      event_version: 3,
    });
    const event = parseEvent(raw);

    expect(event.event_id).toBe("01J0ABCDEF0123456789ABCDEF");
    expect(event.seq).toBe(42);
    expect(event.type).toBe("JobStarted");
    expect(event.parent_event_id).toBe("01J0000000000000000000PARENT");
    expect(event.job_id).toBe("job-xyz");
    expect(event.flow_id).toBe("flow-1");
    expect(event.subagent).toBe("explorer");
    expect(event.timestamp).toBe(1716512345.678);
    expect(event.level).toBe("debug");
    expect(event.schema_version).toBe(2);
    expect(event.event_version).toBe(3);
  });

  it("type guards return false for wrong event types", () => {
    const raw = makeRaw({
      type: "JobCompleted",
      status: "success",
      result_count: 5,
      total_usd: 0.12,
    });
    const event = parseEvent(raw);

    // isJobCompleted should be true
    expect(isJobCompleted(event)).toBe(true);

    // All others should be false
    expect(isJobFailed(event)).toBe(false);
    expect(isJobStarted(event)).toBe(false);
    expect(isFilePatched(event)).toBe(false);
    expect(isDraftStarted(event)).toBe(false);
    expect(isDraftCompleted(event)).toBe(false);
    expect(isDraftFailed(event)).toBe(false);
    expect(isFlowStarted(event)).toBe(false);
    expect(isFlowCompleted(event)).toBe(false);
    expect(isFlowAbandoned(event)).toBe(false);
    expect(isTestRunStarted(event)).toBe(false);
    expect(isTestRunCompleted(event)).toBe(false);
    expect(isFailureClassified(event)).toBe(false);
    expect(isRepairStarted(event)).toBe(false);
    expect(isIndexReady(event)).toBe(false);
    expect(isBudgetWarning(event)).toBe(false);
    expect(isBudgetExhausted(event)).toBe(false);
    expect(isConfirmationRequired(event)).toBe(false);
    expect(isScreencastFrame(event)).toBe(false);

    // Verify the actual fields are accessible when narrowed
    if (isJobCompleted(event)) {
      expect(event.status).toBe("success");
      expect(event.result_count).toBe(5);
      expect(event.total_usd).toBe(0.12);
    }
  });
});

describe("parseEvent — all event types roundtrip", () => {
  it("DraftStarted", () => {
    const event = parseEvent(makeRaw({ type: "DraftStarted", mode: "generate" }));
    expect(isDraftStarted(event)).toBe(true);
    if (isDraftStarted(event)) expect(event.mode).toBe("generate");
  });

  it("DraftFailed", () => {
    const event = parseEvent(makeRaw({ type: "DraftFailed", reason: "compile error" }));
    expect(isDraftFailed(event)).toBe(true);
    if (isDraftFailed(event)) expect(event.reason).toBe("compile error");
  });

  it("JobFailed", () => {
    const event = parseEvent(
      makeRaw({ type: "JobFailed", reason: "budget", error: "token limit exceeded" }),
    );
    expect(isJobFailed(event)).toBe(true);
    if (isJobFailed(event)) {
      expect(event.reason).toBe("budget");
      expect(event.error).toBe("token limit exceeded");
    }
  });

  it("FlowStarted", () => {
    const event = parseEvent(
      makeRaw({ type: "FlowStarted", flow_title: "Login", priority: "high", mode: "run" }),
    );
    expect(isFlowStarted(event)).toBe(true);
    if (isFlowStarted(event)) {
      expect(event.flow_title).toBe("Login");
      expect(event.priority).toBe("high");
    }
  });

  it("FlowCompleted", () => {
    const event = parseEvent(
      makeRaw({ type: "FlowCompleted", status: "green", iterations: 2, duration_ms: 5000 }),
    );
    expect(isFlowCompleted(event)).toBe(true);
    if (isFlowCompleted(event)) {
      expect(event.iterations).toBe(2);
      expect(event.duration_ms).toBe(5000);
    }
  });

  it("FlowAbandoned", () => {
    const event = parseEvent(makeRaw({ type: "FlowAbandoned", reason: "max retries" }));
    expect(isFlowAbandoned(event)).toBe(true);
    if (isFlowAbandoned(event)) expect(event.reason).toBe("max retries");
  });

  it("TestRunStarted", () => {
    const event = parseEvent(makeRaw({ type: "TestRunStarted", spec_path: "login.spec.ts" }));
    expect(isTestRunStarted(event)).toBe(true);
    if (isTestRunStarted(event)) expect(event.spec_path).toBe("login.spec.ts");
  });

  it("TestRunCompleted", () => {
    const event = parseEvent(
      makeRaw({
        type: "TestRunCompleted",
        spec_path: "login.spec.ts",
        status: "passed",
        duration_ms: 1200,
        exit_code: 0,
      }),
    );
    expect(isTestRunCompleted(event)).toBe(true);
    if (isTestRunCompleted(event)) {
      expect(event.spec_path).toBe("login.spec.ts");
      expect(event.status).toBe("passed");
      expect(event.duration_ms).toBe(1200);
      expect(event.exit_code).toBe(0);
    }
  });

  it("RepairStarted", () => {
    const event = parseEvent(
      makeRaw({ type: "RepairStarted", spec_path: "login.spec.ts", target_count: 3 }),
    );
    expect(isRepairStarted(event)).toBe(true);
    if (isRepairStarted(event)) {
      expect(event.spec_path).toBe("login.spec.ts");
      expect(event.target_count).toBe(3);
    }
  });

  it("IndexReady", () => {
    const event = parseEvent(
      makeRaw({
        type: "IndexReady",
        framework: "nextjs",
        monorepo_layout: null,
        routes: 12,
        components: 30,
        endpoints: 8,
      }),
    );
    expect(isIndexReady(event)).toBe(true);
    if (isIndexReady(event)) {
      expect(event.framework).toBe("nextjs");
      expect(event.monorepo_layout).toBeNull();
      expect(event.routes).toBe(12);
      expect(event.components).toBe(30);
      expect(event.endpoints).toBe(8);
    }
  });

  it("BudgetWarning", () => {
    const event = parseEvent(
      makeRaw({
        type: "BudgetWarning",
        tokens_used: 80000,
        tokens_limit: 100000,
        wall_seconds: 240,
        wall_limit_s: 300,
      }),
    );
    expect(isBudgetWarning(event)).toBe(true);
    if (isBudgetWarning(event)) {
      expect(event.tokens_used).toBe(80000);
      expect(event.tokens_limit).toBe(100000);
    }
  });

  it("BudgetExhausted", () => {
    const event = parseEvent(
      makeRaw({
        type: "BudgetExhausted",
        tokens_used: 100000,
        tokens_limit: 100000,
        wall_seconds: 300,
        wall_limit_s: 300,
        reason: "token limit",
      }),
    );
    expect(isBudgetExhausted(event)).toBe(true);
    if (isBudgetExhausted(event)) {
      expect(event.reason).toBe("token limit");
    }
  });

  it("ConfirmationRequired", () => {
    const event = parseEvent(
      makeRaw({
        type: "ConfirmationRequired",
        prompt: "Continue with repair?",
        options: ["yes", "no", "skip"],
        default: "yes",
        timeout_ms: 30000,
      }),
    );
    expect(isConfirmationRequired(event)).toBe(true);
    if (isConfirmationRequired(event)) {
      expect(event.prompt).toBe("Continue with repair?");
      expect(event.options).toEqual(["yes", "no", "skip"]);
      expect(event.default).toBe("yes");
      expect(event.timeout_ms).toBe(30000);
    }
  });

  it("ScreencastFrame", () => {
    const event = parseEvent(
      makeRaw({
        type: "ScreencastFrame",
        page_id: "page-1",
        jpeg_base64: "/9j/4AAQSkZJRg==",
        artifact_url: null,
        width: 1280,
        height: 720,
        timestamp_cdp: 1716500001.5,
      }),
    );
    expect(isScreencastFrame(event)).toBe(true);
    if (isScreencastFrame(event)) {
      expect(event.page_id).toBe("page-1");
      expect(event.jpeg_base64).toBe("/9j/4AAQSkZJRg==");
      expect(event.artifact_url).toBeNull();
      expect(event.width).toBe(1280);
      expect(event.height).toBe(720);
      expect(event.timestamp_cdp).toBe(1716500001.5);
    }
  });
});

describe("CostUpdateEvent", () => {
  it("parses a CostUpdate event", () => {
    const raw = makeRaw({
      type: "CostUpdate",
      total_usd: 1.23,
      total_tokens: 4500,
      breakdown: { author: { usd: 0.8, tokens: 3000 } },
    });
    const ev = parseEvent(raw);
    expect(isCostUpdate(ev)).toBe(true);
    const cost = ev as CostUpdateEvent;
    expect(cost.total_usd).toBe(1.23);
    expect(cost.total_tokens).toBe(4500);
    expect(cost.breakdown.author.usd).toBe(0.8);
  });

  it("isCostUpdate returns false for other events", () => {
    const ev = parseEvent(makeRaw({ type: "JobStarted", mode: "run" }));
    expect(isCostUpdate(ev)).toBe(false);
  });
});

describe("FileDiffEvent", () => {
  it("parses a FileDiff event", () => {
    const raw = makeRaw({
      type: "FileDiff",
      path: "tests/login.spec.ts",
      artifact_url: "https://s3.example.com/diff.json",
    });
    const ev = parseEvent(raw);
    expect(isFileDiff(ev)).toBe(true);
    const diff = ev as FileDiffEvent;
    expect(diff.path).toBe("tests/login.spec.ts");
    expect(diff.artifact_url).toBe("https://s3.example.com/diff.json");
  });
});

describe("FailureClassifiedEvent enhanced fields", () => {
  it("includes screenshot_url, fix_summary, trace_url", () => {
    const raw = makeRaw({
      type: "FailureClassified",
      top_kind: "selector_not_found",
      top_confidence: 0.92,
      total_classifications: 3,
      screenshot_url: "https://s3.example.com/screenshot.png",
      fix_summary: "Changed selector from .btn to role=button",
      trace_url: "https://s3.example.com/trace.zip",
    });
    const ev = parseEvent(raw) as FailureClassifiedEvent;
    expect(ev.screenshot_url).toBe("https://s3.example.com/screenshot.png");
    expect(ev.fix_summary).toBe("Changed selector from .btn to role=button");
    expect(ev.trace_url).toBe("https://s3.example.com/trace.zip");
  });

  it("defaults optional fields to undefined when absent", () => {
    const raw = makeRaw({
      type: "FailureClassified",
      top_kind: "timing",
      top_confidence: 0.85,
      total_classifications: 1,
    });
    const ev = parseEvent(raw) as FailureClassifiedEvent;
    expect(ev.screenshot_url).toBeUndefined();
    expect(ev.fix_summary).toBeUndefined();
    expect(ev.trace_url).toBeUndefined();
  });
});
