import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { api } from "../api/client";

const DiffEditor = lazy(() =>
  import("@monaco-editor/react").then((mod) => ({ default: mod.DiffEditor })),
);

interface DiffViewProps {
  jobId: string;
}

export function DiffView({ jobId }: DiffViewProps) {
  const diffQ = useQuery({
    queryKey: ["job-diff", jobId],
    queryFn: () => api.getJobDiff(jobId),
    retry: false,
  });

  if (diffQ.isLoading) {
    return <p className="p-4 text-sm text-gray-500">Loading diff...</p>;
  }

  if (diffQ.error) {
    return <p className="p-4 text-sm text-gray-500">No diff available for this job.</p>;
  }

  const diff = diffQ.data!;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center gap-2 border-b bg-gray-50 px-3 py-1.5 text-xs">
        <span className="font-mono font-medium">{diff.path}</span>
        {diff.is_repair && (
          <span className="rounded bg-orange-100 px-1.5 py-0.5 text-orange-700">
            repair
          </span>
        )}
      </div>
      <div className="min-h-0 flex-1">
        <Suspense fallback={<div className="p-4 text-gray-400">Loading editor...</div>}>
          <DiffEditor
            original={diff.original ?? ""}
            modified={diff.modified}
            language="typescript"
            options={{ readOnly: true, renderSideBySide: true }}
          />
        </Suspense>
      </div>
    </div>
  );
}
