import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import { TemplateSaveModal } from "../components/TemplateSaveModal";
import { TemplateList } from "../components/TemplateList";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();

  const projectQ = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.getProject(projectId!),
    enabled: !!projectId,
  });

  const jobsQ = useQuery({
    queryKey: ["project-jobs", projectId],
    queryFn: () => api.getProjectJobs(projectId!),
    enabled: !!projectId,
  });

  const navigate = useNavigate();
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [applyTemplateId, setApplyTemplateId] = useState<string | null>(null);
  const [applyPat, setApplyPat] = useState("");

  if (projectQ.isLoading) return <p className="text-gray-500">Loading...</p>;
  if (projectQ.error) return <p className="text-red-600">Project not found</p>;

  const project = projectQ.data!;
  const jobs = jobsQ.data?.jobs ?? [];

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">{project.git_url}</h1>
          <p className="mt-1 text-sm text-gray-500">{project.base_url}</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setShowSaveModal(true)}
            className="rounded border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
          >
            Save as template
          </button>
          <Link
            to={`/projects/${projectId}/submit`}
            className="rounded bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
          >
            New job
          </Link>
        </div>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Configuration</h2>
        <dl className="grid grid-cols-2 gap-2 rounded border bg-white p-4">
          <dt className="text-sm font-medium text-gray-500">Runner mode</dt>
          <dd className="text-sm">{project.runner_mode}</dd>
          <dt className="text-sm font-medium text-gray-500">Created</dt>
          <dd className="text-sm">
            {new Date(project.created_at).toLocaleDateString()}
          </dd>
        </dl>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Recent jobs</h2>
        {jobsQ.isLoading && <p className="text-gray-500">Loading jobs...</p>}
        {jobs.length === 0 && !jobsQ.isLoading && (
          <p className="text-gray-500">No jobs yet.</p>
        )}
        <div className="space-y-2">
          {jobs.map((j) => (
            <Link
              key={j.id}
              to={`/jobs/${j.id}`}
              className="flex items-center justify-between rounded border bg-white p-3 hover:shadow-sm"
            >
              <div>
                <span className="text-sm font-medium">{j.mode}</span>
                {j.prompt && (
                  <span className="ml-2 text-sm text-gray-500">
                    {j.prompt.length > 60
                      ? j.prompt.slice(0, 60) + "..."
                      : j.prompt}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[j.status] ?? "bg-gray-100 text-gray-800"}`}
                >
                  {j.status}
                </span>
                <span className="text-xs text-gray-400">
                  {new Date(j.created_at).toLocaleString()}
                </span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Templates</h2>
        <TemplateList onApply={(tid) => setApplyTemplateId(tid)} />
      </section>

      {showSaveModal && (
        <TemplateSaveModal
          project={project}
          onClose={() => setShowSaveModal(false)}
        />
      )}
      {applyTemplateId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="w-full max-w-sm rounded-lg bg-white p-6 shadow-xl">
            <h2 className="mb-3 text-lg font-semibold">Create Project from Template</h2>
            <label htmlFor="apply-pat" className="block text-sm font-medium text-gray-700">
              PAT (Personal Access Token)
            </label>
            <input
              id="apply-pat"
              type="password"
              value={applyPat}
              onChange={(e) => setApplyPat(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-1.5 text-sm"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => { setApplyTemplateId(null); setApplyPat(""); }}
                className="rounded px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
              >
                Cancel
              </button>
              <button
                disabled={!applyPat.trim()}
                onClick={() => {
                  api
                    .createProjectFromTemplate(applyTemplateId, applyPat)
                    .then((p) => navigate(`/projects/${p.id}`))
                    .catch(() => {})
                    .finally(() => { setApplyTemplateId(null); setApplyPat(""); });
                }}
                className="rounded bg-blue-600 px-3 py-1.5 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
              >
                Create
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
