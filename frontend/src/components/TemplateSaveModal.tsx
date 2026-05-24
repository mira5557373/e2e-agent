import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Project } from "../api/types";

interface TemplateSaveModalProps {
  project: Project;
  onClose: () => void;
}

export function TemplateSaveModal({ project, onClose }: TemplateSaveModalProps) {
  const [name, setName] = useState("");
  const queryClient = useQueryClient();

  const saveM = useMutation({
    mutationFn: () =>
      api.createTemplate({
        name,
        git_url: project.git_url,
        base_url: project.base_url,
        runner_mode: project.runner_mode,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["templates"] });
      onClose();
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl">
        <h2 className="mb-4 text-lg font-semibold">Save as Template</h2>
        <div className="space-y-3">
          <div>
            <label htmlFor="template-name" className="block text-sm font-medium text-gray-700">
              Name
            </label>
            <input
              id="template-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-1.5 text-sm"
              placeholder="e.g., Next.js Commerce"
            />
          </div>
          <dl className="grid grid-cols-2 gap-1 text-sm">
            <dt className="text-gray-500">Git URL</dt>
            <dd>{project.git_url}</dd>
            <dt className="text-gray-500">Base URL</dt>
            <dd>{project.base_url}</dd>
            <dt className="text-gray-500">Runner</dt>
            <dd>{project.runner_mode}</dd>
          </dl>
        </div>
        <div className="mt-6 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded px-4 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
          >
            Cancel
          </button>
          <button
            onClick={() => saveM.mutate()}
            disabled={!name.trim() || saveM.isPending}
            className="rounded bg-blue-600 px-4 py-1.5 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {saveM.isPending ? "Saving..." : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}
