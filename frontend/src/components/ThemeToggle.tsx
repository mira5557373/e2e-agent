import { useThemeStore, type Theme } from "../stores/themeStore";

const THEMES: Theme[] = ["system", "light", "dark"];
const LABELS: Record<Theme, string> = {
  system: "Auto",
  light: "Light",
  dark: "Dark",
};

export function ThemeToggle() {
  const theme = useThemeStore((s) => s.theme);
  const setTheme = useThemeStore((s) => s.setTheme);

  const cycle = () => {
    const idx = THEMES.indexOf(theme);
    setTheme(THEMES[(idx + 1) % THEMES.length]);
  };

  return (
    <button
      onClick={cycle}
      aria-label={`Theme: ${LABELS[theme]}. Click to change.`}
      className="rounded px-2 py-1 text-sm text-gray-600 hover:bg-gray-100 dark:text-gray-400 dark:hover:bg-gray-700"
    >
      {LABELS[theme]}
    </button>
  );
}
