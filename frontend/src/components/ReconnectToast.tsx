interface ReconnectToastProps {
  visible: boolean;
}

export function ReconnectToast({ visible }: ReconnectToastProps) {
  if (!visible) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 rounded-lg border border-yellow-200 bg-yellow-50 px-4 py-3 shadow-lg dark:border-yellow-700 dark:bg-yellow-900/80"
    >
      <div className="flex items-center gap-2">
        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-yellow-500" />
        <span className="text-sm font-medium text-yellow-800 dark:text-yellow-200">
          Reconnecting...
        </span>
      </div>
    </div>
  );
}
