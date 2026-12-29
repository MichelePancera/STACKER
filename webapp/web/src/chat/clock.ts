/* The clocks a running piece of work shows: the time now, and how far the server's is from it. */
import { useEffect, useState } from "react";
import type { SittingState } from "../api";

/* The time now, ticking once a second while `running`. */
export function useNow(running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [running]);
  return now;
}

/* How far the server's clock is from this browser's (the records carry the server's times). */
export function useServerOffset(state: SittingState | null): number {
  const [offset, setOffset] = useState(0);
  const serverTime = state?.server_time;
  useEffect(() => {
    if (!serverTime) return;
    const t = Date.parse(serverTime);
    if (Number.isFinite(t)) setOffset(t - Date.now());
  }, [serverTime]);
  return offset;
}
