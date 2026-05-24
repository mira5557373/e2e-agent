import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { api } from "../api/client";
import type { JobEvent } from "../api/types";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

function EventRow({ event }: { event: JobEvent }) {
  return (
    <li className="flex items-start gap-3 border-b py-2 last:border-b-0">
      <span className="mt-0.5 shrink-0 text-xs text-gray-400">#{event.seq}</span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium">{event.type}</span>
          <span className="text-xs text-gray-400">
            {new Date(event.created_at).toLocaleTimeString()}
          </span>
        </div>
        {event.payload && Object.keys(event.payload).length > 0 && (
          <pre className="mt-1 overflow-x-auto rounded bg-gray-50 p-2 text-xs text-gray-600">
            {JSON.stringify(event.payload, null, 2)}
          </pre>
        )}
      </div>
    </li>
  );
}

export function JobDetailPage() {
  const { jobId } = useParams<{ jobId: string }>();

  const jobQ = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "queued" ? 3000 : false;
    },
  });

  const isActive =
    jobQ.data?.status === "running" || jobQ.data?.status === "queued";

  const eventsQ = useQuery({
    queryKey: ["job-events", jobId],
    queryFn: () => api.getJobEvents(jobId!),
    enabled: !!jobId,
    refetchInterval: isActive ? 3000 : false,
  });

  if (jobQ.isLoading) return <p className="text-gray-500">Loading...</p>;
  if (jobQ.error) return <p className="text-red-600">Job not found</p>;

  const job = jobQ.data!;
  const events = eventsQ.data?.events ?? [];

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold">Job</h1>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[job.status] ?? "bg-gray-100"}`}
          >
            {job.status}
          </span>
          <span className="text-sm text-gray-500">{job.mode}</span>
        </div>
        {job.prompt && <p className="mt-2 text-gray-700">{job.prompt}</p>}
        <p className="mt-1 text-xs text-gray-400">
          Started {new Date(job.created_at).toLocaleString()}
          {job.completed_at &&
            ` • Completed ${new Date(job.completed_at).toLocaleString()}`}
        </p>
        {(job.status === "running" || job.status === "queued") && (
          <Link
            to={`/jobs/${jobId}/live`}
            className="mt-2 inline-block rounded bg-blue-100 px-3 py-1 text-sm text-blue-700 hover:bg-blue-200"
          >
            Open Live Editor
          </Link>
        )}
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Event timeline</h2>
        {eventsQ.isLoading && (
          <p className="text-gray-500">Loading events...</p>
        )}
        {events.length === 0 && !eventsQ.isLoading && (
          <p className="text-gray-500">No events yet.</p>
        )}
        <ul className="rounded border bg-white divide-y">
          {events.map((ev) => (
            <EventRow key={ev.event_id} event={ev} />
          ))}
        </ul>
      </section>
    </div>
  );
}
