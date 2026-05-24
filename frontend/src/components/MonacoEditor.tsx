import { Suspense, lazy } from "react";

const MonacoEditorInner = lazy(() => import("./MonacoEditorInner"));

interface MonacoEditorProps {
  content: string;
  language: string;
  onChange?: (value: string) => void;
}

export function LazyMonacoEditor(props: MonacoEditorProps) {
  return (
    <Suspense
      fallback={
        <div className="flex h-full items-center justify-center bg-gray-900 text-gray-400">
          Loading editor...
        </div>
      }
    >
      <MonacoEditorInner {...props} />
    </Suspense>
  );
}
