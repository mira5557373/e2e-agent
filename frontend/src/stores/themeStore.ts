import { create } from "zustand";

export type Theme = "light" | "dark" | "system";

interface ThemeStoreState {
  theme: Theme;
  effectiveTheme: "light" | "dark";
  setTheme: (theme: Theme) => void;
}

function resolveEffective(theme: Theme): "light" | "dark" {
  if (theme !== "system") return theme;
  if (typeof window === "undefined") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function applyToDOM(effective: "light" | "dark") {
  if (typeof document === "undefined") return;
  document.documentElement.classList.toggle("dark", effective === "dark");
}

function loadStoredTheme(): Theme {
  if (typeof window === "undefined") return "system";
  return (localStorage.getItem("e2e_agent_theme") as Theme) ?? "system";
}

export const useThemeStore = create<ThemeStoreState>((set) => {
  const stored = loadStoredTheme();
  const effective = resolveEffective(stored);
  applyToDOM(effective);

  return {
    theme: stored,
    effectiveTheme: effective,
    setTheme: (theme) => {
      const eff = resolveEffective(theme);
      localStorage.setItem("e2e_agent_theme", theme);
      applyToDOM(eff);
      set({ theme, effectiveTheme: eff });
    },
  };
});

if (typeof window !== "undefined") {
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => {
      const { theme } = useThemeStore.getState();
      if (theme === "system") {
        const eff = resolveEffective("system");
        applyToDOM(eff);
        useThemeStore.setState({ effectiveTheme: eff });
      }
    });
}
