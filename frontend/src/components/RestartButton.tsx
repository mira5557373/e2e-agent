import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "../api/client";

const TERMINAL_STATUSES = new Set(["completed", "failed", "cancelled"]);

interface RestartButtonProps {
  jobId: string;
  jobStatus: string;
}

export function RestartButton({ jobId, jobStatus }: RestartButtonProps) {
  const navigate = useNavigate();
  const restartM = useMutation({
    mutationFn: () => api.restartJob(jobId),
    onSuccess: (newJob) => {
      navigate(`/jobs/${newJob.id}/live`);
    },
  });

  if (!TERMINAL_STATUSES.has(jobStatus)) return null;

  return (
    <button
      className="rounded bg-blue-100 px-3 py-1 text-sm text-blue-700 hover:bg-blue-200"
      onClick={() => restartM.mutate()}
      disabled={restartM.isPending}
    >
      {restartM.isPending ? "Restarting..." : "Restart"}
    </button>
  );
}
