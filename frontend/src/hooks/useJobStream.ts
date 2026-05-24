import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { JobWebSocket } from "../api/ws";
import { useEventStore } from "../stores/eventStore";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "./useScreencast";

export function useJobStream(jobId: string | undefined): { isReconnecting: boolean } {
  const addEvent = useEventStore((s) => s.addEvent);
  const setConnected = useEventStore((s) => s.setConnected);
  const clear = useEventStore((s) => s.clear);
  const clearScreencast = useScreencastStore((s) => s.clear);
  const { handleFrame } = useScreencast(jobId);
  const wsRef = useRef<JobWebSocket | null>(null);
  const [isReconnecting, setIsReconnecting] = useState(false);

  useEffect(() => {
    if (!jobId) return;

    clear();
    clearScreencast();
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
          (state) => {
            setConnected(state === "connected");
            setIsReconnecting(state === "reconnecting");
          },
          (event) => handleFrame(event),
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
  }, [jobId, addEvent, setConnected, clear, clearScreencast, handleFrame]);

  return { isReconnecting };
}
