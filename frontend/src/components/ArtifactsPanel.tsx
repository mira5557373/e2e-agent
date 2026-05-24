import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

interface ArtifactsPanelProps {
  jobId: string;
}

export function ArtifactsPanel({ jobId }: ArtifactsPanelProps) {
  const artQ = useQuery({
    queryKey: ["job-artifacts", jobId],
    queryFn: () => api.getJobArtifacts(jobId),
  });

  if (artQ.isLoading) {
    return <p className="p-4 text-sm text-gray-500">Loading artifacts...</p>;
  }

  if (artQ.error) {
    return <p className="p-4 text-sm text-red-500">Failed to load artifacts.</p>;
  }

  const artifacts = artQ.data!.artifacts;

  if (artifacts.length === 0) {
    return <p className="p-4 text-sm text-gray-500">No artifacts for this job.</p>;
  }

  return (
    <div className="p-3">
      <ul className="divide-y rounded border">
        {artifacts.map((art) => (
          <li key={art.id} className="flex items-center justify-between px-3 py-2 text-sm">
            <div className="flex items-center gap-2">
              <span className="font-medium">{art.kind}</span>
              <span className="text-gray-400">{formatBytes(art.size_bytes)}</span>
            </div>
            <a
              href={art.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 underline"
            >
              Download
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
