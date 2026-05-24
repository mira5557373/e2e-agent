import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

interface TemplateListProps {
  onApply: (templateId: string) => void;
}

export function TemplateList({ onApply }: TemplateListProps) {
  const queryClient = useQueryClient();
  const templatesQ = useQuery({
    queryKey: ["templates"],
    queryFn: () => api.getTemplates(),
  });

  const deleteM = useMutation({
    mutationFn: (id: string) => api.deleteTemplate(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["templates"] }),
  });

  if (templatesQ.isLoading) {
    return <p className="text-sm text-gray-500">Loading templates...</p>;
  }

  const templates = templatesQ.data?.templates ?? [];

  if (templates.length === 0) {
    return <p className="text-sm text-gray-500">No templates saved.</p>;
  }

  return (
    <ul className="divide-y rounded border">
      {templates.map((t) => (
        <li key={t.id} className="flex items-center justify-between px-3 py-2 text-sm">
          <div>
            <span className="font-medium">{t.name}</span>
            <span className="ml-2 text-xs text-gray-400">{t.runner_mode}</span>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => onApply(t.id)}
              className="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700 hover:bg-blue-200"
            >
              Use
            </button>
            <button
              onClick={() => deleteM.mutate(t.id)}
              disabled={deleteM.isPending}
              className="rounded bg-red-100 px-2 py-0.5 text-xs text-red-700 hover:bg-red-200"
            >
              Delete
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
