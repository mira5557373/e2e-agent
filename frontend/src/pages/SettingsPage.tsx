import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthContext";
import { api } from "../api/client";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1073741824) return `${(bytes / 1048576).toFixed(1)} MB`;
  return `${(bytes / 1073741824).toFixed(1)} GB`;
}

function formatTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${mins}m`;
}

export function SettingsPage() {
  const { user } = useAuth();

  const quotaQ = useQuery({
    queryKey: ["quotas"],
    queryFn: () => api.getQuotas(),
  });

  const quota = quotaQ.data;

  return (
    <div className="space-y-8">
      <section>
        <h2 className="mb-4 text-xl font-bold">Account</h2>
        <dl className="grid grid-cols-2 gap-2 rounded border bg-white p-4">
          <dt className="text-sm font-medium text-gray-500">Email</dt>
          <dd className="text-sm">{user?.email}</dd>
          <dt className="text-sm font-medium text-gray-500">User ID</dt>
          <dd className="font-mono text-sm text-gray-600">{user?.id}</dd>
        </dl>
      </section>

      <section>
        <h2 className="mb-4 text-xl font-bold">Usage &amp; Quotas</h2>
        {quotaQ.isLoading && <p className="text-gray-500">Loading quotas...</p>}
        {quotaQ.error && <p className="text-red-600">Failed to load quotas</p>}
        {quota && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Concurrent jobs</p>
              <p className="text-lg">
                {quota.concurrent_jobs} / {quota.concurrent_limit}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Monthly jobs</p>
              <p className="text-lg">
                {quota.monthly_jobs} / {quota.monthly_limit}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Daily walltime</p>
              <p className="text-lg">
                {formatTime(quota.daily_walltime_s)} /{" "}
                {formatTime(quota.daily_walltime_limit_s)}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Artifact storage</p>
              <p className="text-lg">
                {formatBytes(quota.artifact_storage_bytes)} /{" "}
                {formatBytes(quota.artifact_storage_limit_bytes)}
              </p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
