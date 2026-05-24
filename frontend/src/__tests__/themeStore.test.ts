import { describe, it, expect, beforeEach, vi } from "vitest";

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

describe("themeStore", () => {
  beforeEach(() => {
    vi.resetModules();
    localStorage.clear();
    document.documentElement.classList.remove("dark");
  });

  it("defaults to system theme", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    expect(useThemeStore.getState().theme).toBe("system");
  });

  it("resolves system to light when prefers-color-scheme is light", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    expect(useThemeStore.getState().effectiveTheme).toBe("light");
  });

  it("setTheme dark updates state and persists", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    useThemeStore.getState().setTheme("dark");
    expect(useThemeStore.getState().theme).toBe("dark");
    expect(useThemeStore.getState().effectiveTheme).toBe("dark");
    expect(localStorage.getItem("e2e_agent_theme")).toBe("dark");
  });

  it("setTheme dark adds dark class to documentElement", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    useThemeStore.getState().setTheme("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("setTheme light removes dark class", async () => {
    document.documentElement.classList.add("dark");
    const { useThemeStore } = await import("../stores/themeStore");
    useThemeStore.getState().setTheme("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("loads saved theme from localStorage on creation", async () => {
    localStorage.setItem("e2e_agent_theme", "dark");
    const { useThemeStore } = await import("../stores/themeStore");
    expect(useThemeStore.getState().theme).toBe("dark");
    expect(useThemeStore.getState().effectiveTheme).toBe("dark");
  });
});
