import { type FormEvent, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";

export function JobSubmitPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const [mode, setMode] = useState("run");
  const [prompt, setPrompt] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [scope, setScope] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      api.createJob(projectId!, {
        mode,
        prompt: prompt || undefined,
        scope: scope ? scope.split(",").map((s) => s.trim()).filter(Boolean) : undefined,
      }),
    onSuccess: (job) => navigate(`/jobs/${job.id}`),
    onError: (err) =>
      setError(err instanceof Error ? err.message : "Submit failed"),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    mutation.mutate();
  }

  return (
    <div className="mx-auto max-w-lg">
      <h1 className="mb-6 text-2xl font-bold">Submit new job</h1>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        )}
        <div>
          <label htmlFor="mode" className="block text-sm font-medium text-gray-700">
            Mode
          </label>
          <select
            id="mode"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          >
            <option value="run">Run</option>
            <option value="repair">Repair</option>
            <option value="explore">Explore</option>
          </select>
        </div>
        <div>
          <label htmlFor="prompt" className="block text-sm font-medium text-gray-700">
            Prompt
          </label>
          <textarea
            id="prompt"
            rows={4}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe the user flow to test..."
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          />
        </div>
        <div>
          <label htmlFor="scope" className="block text-sm font-medium text-gray-700">
            Scope (optional route globs, comma-separated)
          </label>
          <input
            id="scope"
            type="text"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            placeholder="/login, /dashboard/*, /checkout/**"
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          />
        </div>
        <button
          type="submit"
          disabled={mutation.isPending}
          className="w-full rounded bg-blue-600 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {mutation.isPending ? "Submitting..." : "Submit job"}
        </button>
      </form>
    </div>
  );
}
