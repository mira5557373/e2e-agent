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
