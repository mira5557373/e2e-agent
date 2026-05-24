import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";

const mockSetTheme = vi.fn();

vi.mock("../stores/themeStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    theme: "system" as "light" | "dark" | "system",
    effectiveTheme: "light" as "light" | "dark",
    setTheme: mockSetTheme,
  }));
  return { useThemeStore: store };
});

describe("ThemeToggle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders with current theme label", async () => {
    const { ThemeToggle } = await import("../components/ThemeToggle");
    render(<ThemeToggle />);
    expect(screen.getByRole("button", { name: /theme/i })).toBeInTheDocument();
    expect(screen.getByText("Auto")).toBeInTheDocument();
  });

  it("cycles from system to light on click", async () => {
    const user = userEvent.setup();
    const { ThemeToggle } = await import("../components/ThemeToggle");
    render(<ThemeToggle />);
    await user.click(screen.getByRole("button", { name: /theme/i }));
    expect(mockSetTheme).toHaveBeenCalledWith("light");
  });

  it("shows Light when theme is light", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    useThemeStore.setState({ theme: "light" });
    const { ThemeToggle } = await import("../components/ThemeToggle");
    render(<ThemeToggle />);
    expect(screen.getByText("Light")).toBeInTheDocument();
  });

  it("shows Dark when theme is dark", async () => {
    const { useThemeStore } = await import("../stores/themeStore");
    useThemeStore.setState({ theme: "dark" });
    const { ThemeToggle } = await import("../components/ThemeToggle");
    render(<ThemeToggle />);
    expect(screen.getByText("Dark")).toBeInTheDocument();
  });
});
