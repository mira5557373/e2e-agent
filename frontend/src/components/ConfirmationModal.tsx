import { useEffect, useRef, useCallback } from "react";

interface ConfirmationModalProps {
  prompt: string;
  options: string[];
  onSelect: (option: string) => void;
  onDismiss?: () => void;
  visible?: boolean;
}

export function ConfirmationModal({
  prompt,
  options,
  onSelect,
  onDismiss,
  visible = true,
}: ConfirmationModalProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!visible) return;
    const firstButton = containerRef.current?.querySelector("button");
    firstButton?.focus();
  }, [visible]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Escape") {
        onDismiss?.();
        return;
      }

      if (e.key === "Tab") {
        const focusable = containerRef.current?.querySelectorAll("button");
        if (!focusable || focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === first) {
            e.preventDefault();
            last.focus();
          }
        } else {
          if (document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        }
      }
    },
    [onDismiss],
  );

  if (!visible) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-label="Confirmation required"
      onKeyDown={handleKeyDown}
    >
      <div
        ref={containerRef}
        className="mx-4 max-w-md rounded-lg bg-white p-6 shadow-xl dark:bg-gray-800"
      >
        <p className="mb-4 text-sm text-gray-700 dark:text-gray-300">{prompt}</p>
        <div className="flex gap-2 justify-end">
          {options.map((option) => (
            <button
              key={option}
              onClick={() => onSelect(option)}
              className={`rounded px-4 py-2 text-sm font-medium ${
                option === "continue"
                  ? "bg-blue-600 text-white hover:bg-blue-700"
                  : "bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
              }`}
            >
              {option}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
