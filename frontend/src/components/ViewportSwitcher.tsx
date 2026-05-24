import type { FpsLevel, ViewportMode } from "../api/screencast-types";
import { fpsLevelToNumber } from "../api/screencast-types";

interface ViewportSwitcherProps {
  active: ViewportMode;
  onChange: (viewport: ViewportMode) => void;
  fpsLevel?: FpsLevel;
}

const VIEWPORTS: { mode: ViewportMode; label: string }[] = [
  { mode: "desktop", label: "Desktop" },
  { mode: "mobile", label: "Mobile" },
];

export function ViewportSwitcher({
  active,
  onChange,
  fpsLevel,
}: ViewportSwitcherProps) {
  return (
    <div className="flex items-center gap-2 border-b bg-gray-800 px-3 py-1.5">
      <div className="flex rounded bg-gray-700" role="group" aria-label="Viewport mode">
        {VIEWPORTS.map(({ mode, label }) => (
          <button
            key={mode}
            onClick={() => onChange(mode)}
            aria-pressed={active === mode}
            className={`px-3 py-1 text-xs font-medium transition-colors ${
              active === mode
                ? "bg-blue-600 text-white"
                : "text-gray-400 hover:text-gray-200"
            } ${mode === "desktop" ? "rounded-l" : "rounded-r"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {fpsLevel && (
        <span className="ml-auto text-xs text-gray-500">
          {fpsLevelToNumber(fpsLevel) > 0
            ? `${fpsLevelToNumber(fpsLevel)} FPS`
            : "Action only"}
        </span>
      )}
    </div>
  );
}
