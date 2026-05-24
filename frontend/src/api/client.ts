import type {
  ArtifactListResponse,
  AuthResponse,
  DiffContentResponse,
  EventListResponse,
  FileAtResponse,
  FileContentResponse,
  HintsResponse,
  Job,
  JobListResponse,
  Project,
  ProjectListResponse,
  ProjectTemplate,
  QuotaUsage,
  ScreencastConfigRequest,
  ScreencastConfigResponse,
  TemplateCreateRequest,
  TemplateListResponse,
  WsTokenResponse,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiClient {
  private token: string | null = null;

  setToken(token: string | null) {
    this.token = token;
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    const res = await fetch(path, { ...options, headers });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new ApiError(
        res.status,
        body.detail ?? body.error ?? "request failed",
      );
    }
    return res.json() as Promise<T>;
  }

  register(email: string, password: string): Promise<AuthResponse> {
    return this.request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  login(email: string, password: string): Promise<AuthResponse> {
    return this.request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  getProjects(): Promise<ProjectListResponse> {
    return this.request("/api/projects");
  }

  getProject(id: string): Promise<Project> {
    return this.request(`/api/projects/${id}`);
  }

  getProjectJobs(projectId: string): Promise<JobListResponse> {
    return this.request(`/api/projects/${projectId}/jobs`);
  }

  createProject(data: {
    git_url: string;
    pat: string;
    base_url: string;
    runner_mode?: string;
  }): Promise<Project> {
    return this.request("/api/projects", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  createJob(
    projectId: string,
    data: { mode: string; prompt?: string; scope?: string[]; force_rerun?: boolean },
  ): Promise<Job> {
    return this.request(`/api/projects/${projectId}/jobs`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  getJob(jobId: string): Promise<Job> {
    return this.request(`/api/jobs/${jobId}`);
  }

  getJobEvents(jobId: string, since = 0): Promise<EventListResponse> {
    return this.request(`/api/jobs/${jobId}/events?since=${since}`);
  }

  cancelJob(jobId: string): Promise<{ status: string }> {
    return this.request(`/api/jobs/${jobId}/cancel`, { method: "POST" });
  }

  getQuotas(): Promise<QuotaUsage> {
    return this.request("/api/me/quotas");
  }

  getWsToken(jobId: string): Promise<WsTokenResponse> {
    return this.request(`/api/jobs/${jobId}/ws-token`, { method: "POST" });
  }

  getJobFile(jobId: string, filePath: string): Promise<FileContentResponse> {
    return this.request(`/api/jobs/${jobId}/files/${filePath}`);
  }

  submitHints(jobId: string, hints: string[]): Promise<HintsResponse> {
    return this.request(`/api/jobs/${jobId}/hints`, {
      method: "POST",
      body: JSON.stringify({ hints }),
    });
  }

  setScreencastConfig(
    jobId: string,
    config: ScreencastConfigRequest,
  ): Promise<ScreencastConfigResponse> {
    return this.request(`/api/jobs/${jobId}/screencast`, {
      method: "POST",
      body: JSON.stringify(config),
    });
  }

  getJobArtifacts(jobId: string): Promise<ArtifactListResponse> {
    return this.request(`/api/jobs/${jobId}/artifacts`);
  }

  getJobDiff(jobId: string): Promise<DiffContentResponse> {
    return this.request(`/api/jobs/${jobId}/diff`);
  }

  restartJob(jobId: string): Promise<Job> {
    return this.request(`/api/jobs/${jobId}/restart`, { method: "POST" });
  }

  getFileAt(jobId: string, seq: number): Promise<FileAtResponse> {
    return this.request(`/api/jobs/${jobId}/file-at?seq=${seq}`);
  }

  getTemplates(): Promise<TemplateListResponse> {
    return this.request("/api/templates");
  }

  createTemplate(data: TemplateCreateRequest): Promise<ProjectTemplate> {
    return this.request("/api/templates", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  deleteTemplate(templateId: string): Promise<{ status: string }> {
    return this.request(`/api/templates/${templateId}`, { method: "DELETE" });
  }

  createProjectFromTemplate(templateId: string, pat: string): Promise<Project> {
    return this.request(`/api/templates/${templateId}/create-project`, {
      method: "POST",
      body: JSON.stringify({ pat }),
    });
  }
}

export const api = new ApiClient();
