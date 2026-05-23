import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import type { ReactNode } from "react";

describe("useAuth", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
    localStorage.clear();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("starts unauthenticated with no stored token", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });
    expect(result.current.user).toBeNull();
    expect(result.current.isAuthenticated).toBe(false);
  });

  it("login stores token and user", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          token: "jwt-abc",
          user: { id: "u1", email: "test@test.com" },
        }),
    });

    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    await act(async () => {
      await result.current.login("test@test.com", "password123");
    });

    expect(result.current.user?.email).toBe("test@test.com");
    expect(result.current.isAuthenticated).toBe(true);
    expect(localStorage.getItem("e2e_agent_token")).toBe("jwt-abc");
  });

  it("logout clears token and user", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    localStorage.setItem("e2e_agent_token", "old-token");
    localStorage.setItem(
      "e2e_agent_user",
      JSON.stringify({ id: "u1", email: "old@test.com" }),
    );

    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    act(() => {
      result.current.logout();
    });

    expect(result.current.user).toBeNull();
    expect(result.current.isAuthenticated).toBe(false);
    expect(localStorage.getItem("e2e_agent_token")).toBeNull();
  });

  it("restores session from localStorage on mount", async () => {
    localStorage.setItem("e2e_agent_token", "stored-jwt");
    localStorage.setItem(
      "e2e_agent_user",
      JSON.stringify({ id: "u2", email: "stored@test.com" }),
    );

    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.user?.email).toBe("stored@test.com");
    expect(result.current.isAuthenticated).toBe(true);
  });
});
