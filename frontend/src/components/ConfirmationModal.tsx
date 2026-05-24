interface ConfirmationModalProps {
  prompt: string;
  options: string[];
  onSelect: (option: string) => void;
  visible?: boolean;
}

export function ConfirmationModal({
  prompt,
  options,
  onSelect,
  visible = true,
}: ConfirmationModalProps) {
  if (!visible) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-label="Confirmation required"
    >
      <div className="mx-4 max-w-md rounded-lg bg-white p-6 shadow-xl dark:bg-gray-800">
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
