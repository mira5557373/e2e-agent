export interface AuthUser {
  id: string;
  email: string;
}

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

export interface Project {
  id: string;
  git_url: string;
  base_url: string;
  runner_mode: string;
  created_at: string;
}

export interface ProjectListResponse {
  projects: Project[];
  total: number;
}

export interface Job {
  id: string;
  project_id: string;
  mode: string;
  status: string;
  prompt: string | null;
  scope: string[] | Record<string, unknown> | null;
  force_rerun: boolean;
  sandbox_id: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface JobListResponse {
  jobs: Job[];
  total: number;
}

export interface JobEvent {
  event_id: string;
  seq: number;
  type: string;
  parent_event_id: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface EventListResponse {
  events: JobEvent[];
}

export interface QuotaUsage {
  concurrent_jobs: number;
  concurrent_limit: number;
  monthly_jobs: number;
  monthly_limit: number;
  daily_walltime_s: number;
  daily_walltime_limit_s: number;
  artifact_storage_bytes: number;
  artifact_storage_limit_bytes: number;
}

export interface WsTokenResponse {
  token: string;
}

export interface FileContentResponse {
  path: string;
  content: string;
  language: string;
}

export interface HintsResponse {
  status: string;
}

import type { FpsLevel, ViewportMode } from "./screencast-types";

export interface ScreencastConfigRequest {
  fps_level: FpsLevel;
  viewport: ViewportMode;
}

export interface ScreencastConfigResponse {
  status: string;
}

export interface ArtifactItem {
  id: string;
  kind: string;
  size_bytes: number;
  content_type: string;
  url: string;
}

export interface ArtifactListResponse {
  artifacts: ArtifactItem[];
}

export interface DiffContentResponse {
  path: string;
  original: string | null;
  modified: string;
  is_repair: boolean;
}

export interface FileAtResponse {
  path: string;
  event_seq: number;
  event_type: string;
}

export interface ProjectTemplate {
  id: string;
  name: string;
  git_url: string;
  base_url: string;
  runner_mode: string;
  network_policy: Record<string, unknown> | null;
  redaction_policy: Record<string, unknown> | null;
  created_at: string;
}

export interface TemplateListResponse {
  templates: ProjectTemplate[];
  total: number;
}

export interface TemplateCreateRequest {
  name: string;
  git_url: string;
  base_url: string;
  runner_mode?: string;
  network_policy?: Record<string, unknown> | null;
  redaction_policy?: Record<string, unknown> | null;
}
