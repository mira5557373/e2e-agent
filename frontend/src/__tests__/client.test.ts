import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

describe("ApiClient", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("sends Authorization header when token is set", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-jwt-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    });

    await client.getProjects();

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer test-jwt-token",
        }),
      }),
    );
  });

  it("omits Authorization header when no token", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    });

    await client.getProjects();

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects",
      expect.anything(),
    );
    const callHeaders = (globalThis.fetch as ReturnType<typeof vi.fn>).mock
      .calls[0][1].headers;
    expect(callHeaders.Authorization).toBeUndefined();
  });

  it("throws ApiError on non-ok response", async () => {
    const { ApiClient, ApiError } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: () => Promise.resolve({ detail: "invalid token" }),
    });

    await expect(client.getProjects()).rejects.toThrow(ApiError);
  });

  it("includes body for POST requests", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ token: "t", user: { id: "1", email: "a@b.com" } }),
    });

    await client.login("a@b.com", "password123");

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/auth/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ email: "a@b.com", password: "password123" }),
      }),
    );
  });
});

describe("editor API methods", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("getWsToken posts to ws-token endpoint", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ token: "ws-jwt-token" }),
    } as Response);

    const result = await client.getWsToken("job-1");
    expect(result.token).toBe("ws-jwt-token");
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/job-1/ws-token",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("getJobFile fetches file content", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          content: "test('login', async () => {});",
          language: "typescript",
        }),
    } as Response);

    const result = await client.getJobFile("job-1", "tests/login.spec.ts");
    expect(result.path).toBe("tests/login.spec.ts");
    expect(result.content).toBe("test('login', async () => {});");
    expect(result.language).toBe("typescript");
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/job-1/files/tests/login.spec.ts",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer test-token",
        }),
      }),
    );
    const callOptions = (globalThis.fetch as ReturnType<typeof vi.fn>).mock
      .calls[0][1];
    expect(callOptions.method).toBeUndefined();
  });

  it("submitHints posts hints array", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ status: "accepted" }),
    } as Response);

    const result = await client.submitHints("job-1", ["use data-testid"]);
    expect(result.status).toBe("accepted");
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/job-1/hints",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ hints: ["use data-testid"] }),
      }),
    );
  });

  it("setScreencastConfig sends POST with fps_level and viewport", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-jwt");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ status: "applied" }),
    });

    const result = await client.setScreencastConfig("job-1", {
      fps_level: "medium",
      viewport: "mobile",
    });
    expect(result.status).toBe("applied");

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/job-1/screencast",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ fps_level: "medium", viewport: "mobile" }),
      }),
    );
  });
});

describe("artifacts and diff API methods", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("getJobArtifacts fetches artifact list", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 1024, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
          ],
        }),
    } as Response);

    const result = await client.getJobArtifacts("j1");
    expect(result.artifacts).toHaveLength(1);
    expect(result.artifacts[0].kind).toBe("trace");
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/j1/artifacts",
      expect.anything(),
    );
  });

  it("getJobDiff fetches diff content", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "old content",
          modified: "new content",
          is_repair: true,
        }),
    } as Response);

    const result = await client.getJobDiff("j1");
    expect(result.path).toBe("tests/login.spec.ts");
    expect(result.original).toBe("old content");
    expect(result.modified).toBe("new content");
    expect(result.is_repair).toBe(true);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/jobs/j1/diff",
      expect.anything(),
    );
  });
});

describe("restartJob", () => {
  let originalFetch: typeof globalThis.fetch;
  beforeEach(() => { originalFetch = globalThis.fetch; });
  afterEach(() => { globalThis.fetch = originalFetch; });

  it("posts to restart endpoint", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "new-job-id",
          project_id: "p1",
          mode: "run",
          status: "queued",
          prompt: "test login",
          scope: null,
          force_rerun: true,
          sandbox_id: null,
          created_at: "2026-05-24T00:00:00Z",
          completed_at: null,
        }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.restartJob("j1");
    expect(result.id).toBe("new-job-id");
    expect(result.status).toBe("queued");
    expect(result.force_rerun).toBe(true);
  });
});

describe("getFileAt", () => {
  let originalFetch: typeof globalThis.fetch;
  beforeEach(() => { originalFetch = globalThis.fetch; });
  afterEach(() => { globalThis.fetch = originalFetch; });

  it("fetches file state at seq", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          event_seq: 10,
          event_type: "FilePatched",
        }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.getFileAt("j1", 12);
    expect(result.path).toBe("tests/login.spec.ts");
    expect(result.event_seq).toBe(10);
    expect(result.event_type).toBe("FilePatched");
  });
});

describe("templates", () => {
  let originalFetch: typeof globalThis.fetch;
  beforeEach(() => { originalFetch = globalThis.fetch; });
  afterEach(() => { globalThis.fetch = originalFetch; });

  it("lists templates", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "Starter",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.getTemplates();
    expect(result.templates).toHaveLength(1);
    expect(result.templates[0].name).toBe("Starter");
  });

  it("creates a template", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "t1",
          name: "New",
          git_url: "https://github.com/x/y",
          base_url: "http://localhost:3000",
          runner_mode: "managed",
          network_policy: null,
          redaction_policy: null,
          created_at: "2026-05-24T00:00:00Z",
        }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.createTemplate({
      name: "New",
      git_url: "https://github.com/x/y",
      base_url: "http://localhost:3000",
    });
    expect(result.id).toBe("t1");
  });

  it("deletes a template", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ status: "deleted" }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.deleteTemplate("t1");
    expect(result.status).toBe("deleted");
  });

  it("creates a project from a template", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "p1",
          git_url: "https://github.com/x/y",
          base_url: "http://localhost:3000",
          runner_mode: "managed",
          created_at: "2026-05-24T00:00:00Z",
        }),
    } as Response);

    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    const result = await client.createProjectFromTemplate("t1", "ghp_test");
    expect(result.id).toBe("p1");
    expect(result.git_url).toBe("https://github.com/x/y");
  });
});
