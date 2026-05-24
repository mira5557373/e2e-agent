// ---------------------------------------------------------------------------
// Typed event interfaces, discriminated union, parser, and type guards
// for the e2e_agent WebSocket event stream.
// ---------------------------------------------------------------------------

/** Base fields present on every event from the backend. */
export interface BaseEvent {
  event_id: string;
  seq: number;
  type: string;
  parent_event_id: string | null;
  job_id: string;
  flow_id: string | null;
  subagent: "coordinator" | "explorer" | "author" | "debugger" | null;
  timestamp: number;
  level: "debug" | "info" | "warn" | "error";
  schema_version: number;
  event_version: number;
}

// --- Specific event interfaces (literal `type` discriminant) ---------------

export interface FilePatchedEvent extends BaseEvent {
  type: "FilePatched";
  path: string;
  description: string;
}

export interface DraftStartedEvent extends BaseEvent {
  type: "DraftStarted";
  mode: string;
}

export interface DraftCompletedEvent extends BaseEvent {
  type: "DraftCompleted";
  path: string;
  selectors_count: number;
  assertions_count: number;
}

export interface DraftFailedEvent extends BaseEvent {
  type: "DraftFailed";
  reason: string;
}

export interface JobStartedEvent extends BaseEvent {
  type: "JobStarted";
  mode: "run" | "repair" | "explore";
}

export interface JobCompletedEvent extends BaseEvent {
  type: "JobCompleted";
  status: "success" | "partial";
  result_count: number;
  total_usd: number;
}

export interface JobFailedEvent extends BaseEvent {
  type: "JobFailed";
  reason: string;
  error: string;
}

export interface FlowStartedEvent extends BaseEvent {
  type: "FlowStarted";
  flow_title: string;
  priority: string;
  mode: string;
}

export interface FlowCompletedEvent extends BaseEvent {
  type: "FlowCompleted";
  status: string;
  iterations: number;
  duration_ms: number;
}

export interface FlowAbandonedEvent extends BaseEvent {
  type: "FlowAbandoned";
  reason: string;
}

export interface TestRunStartedEvent extends BaseEvent {
  type: "TestRunStarted";
  spec_path: string;
}

export interface TestRunCompletedEvent extends BaseEvent {
  type: "TestRunCompleted";
  spec_path: string;
  status: string;
  duration_ms: number;
  exit_code: number;
}

export interface FailureClassifiedEvent extends BaseEvent {
  type: "FailureClassified";
  top_kind: string;
  top_confidence: number;
  total_classifications: number;
  screenshot_url?: string | null;
  fix_summary?: string | null;
  trace_url?: string | null;
}

export interface RepairStartedEvent extends BaseEvent {
  type: "RepairStarted";
  spec_path: string;
  target_count: number;
}

export interface IndexReadyEvent extends BaseEvent {
  type: "IndexReady";
  framework: string;
  monorepo_layout: string | null;
  routes: number;
  components: number;
  endpoints: number;
}

export interface BudgetWarningEvent extends BaseEvent {
  type: "BudgetWarning";
  tokens_used: number;
  tokens_limit: number;
  wall_seconds: number;
  wall_limit_s: number;
}

export interface BudgetExhaustedEvent extends BaseEvent {
  type: "BudgetExhausted";
  tokens_used: number;
  tokens_limit: number;
  wall_seconds: number;
  wall_limit_s: number;
  reason: string;
}

export interface ConfirmationRequiredEvent extends BaseEvent {
  type: "ConfirmationRequired";
  prompt: string;
  options: string[];
  default: string;
  timeout_ms: number;
}

export interface ScreencastFrameEvent extends BaseEvent {
  type: "ScreencastFrame";
  page_id: string;
  jpeg_base64: string | null;
  artifact_url: string | null;
  width: number;
  height: number;
  timestamp_cdp: number;
}

export interface CostUpdateEvent extends BaseEvent {
  type: "CostUpdate";
  total_usd: number;
  total_tokens: number;
  breakdown: Record<string, { usd: number; tokens: number }>;
}

export interface FileDiffEvent extends BaseEvent {
  type: "FileDiff";
  path: string;
  artifact_url: string;
}

/** Fallback for event types not yet known to the frontend. */
export interface GenericEvent extends BaseEvent {
  [key: string]: unknown;
}

// --- Discriminated union ----------------------------------------------------

export type TypedJobEvent =
  | FilePatchedEvent
  | DraftStartedEvent
  | DraftCompletedEvent
  | DraftFailedEvent
  | JobStartedEvent
  | JobCompletedEvent
  | JobFailedEvent
  | FlowStartedEvent
  | FlowCompletedEvent
  | FlowAbandonedEvent
  | TestRunStartedEvent
  | TestRunCompletedEvent
  | FailureClassifiedEvent
  | RepairStartedEvent
  | IndexReadyEvent
  | BudgetWarningEvent
  | BudgetExhaustedEvent
  | ConfirmationRequiredEvent
  | ScreencastFrameEvent
  | CostUpdateEvent
  | FileDiffEvent
  | GenericEvent;

// --- Parser -----------------------------------------------------------------

/** Parse a raw JSON string into a typed event. */
export function parseEvent(raw: string): TypedJobEvent {
  return JSON.parse(raw) as TypedJobEvent;
}

// --- Type guards ------------------------------------------------------------

export function isFilePatched(e: TypedJobEvent): e is FilePatchedEvent {
  return e.type === "FilePatched";
}

export function isDraftStarted(e: TypedJobEvent): e is DraftStartedEvent {
  return e.type === "DraftStarted";
}

export function isDraftCompleted(e: TypedJobEvent): e is DraftCompletedEvent {
  return e.type === "DraftCompleted";
}

export function isDraftFailed(e: TypedJobEvent): e is DraftFailedEvent {
  return e.type === "DraftFailed";
}

export function isJobStarted(e: TypedJobEvent): e is JobStartedEvent {
  return e.type === "JobStarted";
}

export function isJobCompleted(e: TypedJobEvent): e is JobCompletedEvent {
  return e.type === "JobCompleted";
}

export function isJobFailed(e: TypedJobEvent): e is JobFailedEvent {
  return e.type === "JobFailed";
}

export function isFlowStarted(e: TypedJobEvent): e is FlowStartedEvent {
  return e.type === "FlowStarted";
}

export function isFlowCompleted(e: TypedJobEvent): e is FlowCompletedEvent {
  return e.type === "FlowCompleted";
}

export function isFlowAbandoned(e: TypedJobEvent): e is FlowAbandonedEvent {
  return e.type === "FlowAbandoned";
}

export function isTestRunStarted(e: TypedJobEvent): e is TestRunStartedEvent {
  return e.type === "TestRunStarted";
}

export function isTestRunCompleted(e: TypedJobEvent): e is TestRunCompletedEvent {
  return e.type === "TestRunCompleted";
}

export function isFailureClassified(e: TypedJobEvent): e is FailureClassifiedEvent {
  return e.type === "FailureClassified";
}

export function isRepairStarted(e: TypedJobEvent): e is RepairStartedEvent {
  return e.type === "RepairStarted";
}

export function isIndexReady(e: TypedJobEvent): e is IndexReadyEvent {
  return e.type === "IndexReady";
}

export function isBudgetWarning(e: TypedJobEvent): e is BudgetWarningEvent {
  return e.type === "BudgetWarning";
}

export function isBudgetExhausted(e: TypedJobEvent): e is BudgetExhaustedEvent {
  return e.type === "BudgetExhausted";
}

export function isConfirmationRequired(e: TypedJobEvent): e is ConfirmationRequiredEvent {
  return e.type === "ConfirmationRequired";
}

export function isScreencastFrame(e: TypedJobEvent): e is ScreencastFrameEvent {
  return e.type === "ScreencastFrame";
}

export function isCostUpdate(e: TypedJobEvent): e is CostUpdateEvent {
  return e.type === "CostUpdate";
}

export function isFileDiff(e: TypedJobEvent): e is FileDiffEvent {
  return e.type === "FileDiff";
}
