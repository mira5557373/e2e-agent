import { useEffect, useRef } from "react";
import { api } from "../api/client";
import { JobWebSocket } from "../api/ws";
import { useEventStore } from "../stores/eventStore";

export function useJobStream(jobId: string | undefined): void {
  const addEvent = useEventStore((s) => s.addEvent);
  const setConnected = useEventStore((s) => s.setConnected);
  const clear = useEventStore((s) => s.clear);
  const wsRef = useRef<JobWebSocket | null>(null);

  useEffect(() => {
    if (!jobId) return;

    clear();
    let cancelled = false;
    const client = new JobWebSocket();
    wsRef.current = client;

    async function connect() {
      try {
        const { token } = await api.getWsToken(jobId!);
        if (cancelled) return;
        client.connect(
          jobId!,
          token,
          (event) => addEvent(event),
          (state) => setConnected(state === "connected"),
        );
      } catch {
        // Token fetch failed — stay disconnected
      }
    }

    connect();

    return () => {
      cancelled = true;
      client.disconnect();
      wsRef.current = null;
    };
  }, [jobId, addEvent, setConnected, clear]);
}
