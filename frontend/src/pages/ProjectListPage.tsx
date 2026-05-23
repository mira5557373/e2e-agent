import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";

export function ProjectListPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api.getProjects(),
  });

  if (isLoading) return <p className="text-gray-500">Loading projects...</p>;
  if (error)
    return <p className="text-red-600">Failed to load projects</p>;

  const projects = data?.projects ?? [];

  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Projects</h1>
      </div>
      {projects.length === 0 ? (
        <p className="text-gray-500">
          No projects yet. Create one to get started.
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <Link
              key={p.id}
              to={`/projects/${p.id}`}
              className="block rounded-lg border bg-white p-4 shadow-sm hover:shadow-md"
            >
              <p className="truncate font-medium text-gray-900">{p.git_url}</p>
              <p className="mt-1 text-sm text-gray-500">{p.base_url}</p>
              <div className="mt-2 flex items-center gap-2">
                <span className="inline-block rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                  {p.runner_mode}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
