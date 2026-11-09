/*
 * When a list was read, and the button that reads it again: "read 3 min ago ⟳". While a read
 * is out it says "reading…"; when the last one failed it says so, and the list on screen is
 * the one read before (Michele, 2026-11-09: lists are remembered and refreshed on request).
 * Used by Questions (the bank's list) and To do's In progress and Issues (GitHub's lists).
 */
import { useEffect, useState } from "react";
import { IconButton } from "./ui";

/* "just now", "3 min ago", "2 h ago", "yesterday", "4 days ago". */
export function agoWords(at: number, now: number): string {
  const minutes = Math.floor((now - at) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export function Freshness({ at, refreshing, failed, onRefresh, label, title }: {
  /* When the list on screen was read; null while nothing is shown yet. */
  at: number | null;
  /* A read is out (the list on screen stays until it answers). */
  refreshing: boolean;
  /* Why the last read failed, when the list on screen is an older one. */
  failed?: string | null;
  onRefresh: () => void;
  /* The button's name, e.g. "Read the bank again". */
  label: string;
  /* What the line is about, for its tooltip. */
  title?: string;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => { setNow(Date.now()); }, [at]);
  return (
    <span className="toolbar__fresh muted small" title={title}>
      {refreshing
        ? <span className="row-s" role="status"><span className="spinner" aria-hidden="true" />reading…</span>
        : failed
          ? <span role="status">couldn't read the latest: {failed}{at ? ` (showing what was read ${agoWords(at, now)})` : ""}</span>
          : at ? <span>read {agoWords(at, now)}</span> : null}
      {refreshing ? null : <IconButton icon="refresh" label={label} onClick={onRefresh} />}
    </span>
  );
}
