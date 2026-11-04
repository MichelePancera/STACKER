/*
 * An area's tabs (docs/ui_restructure.md sections 2.4 and 5): To do (In progress, Issues)
 * and the Pipeline (Pipeline, Instructions, Reference pages, Rules). The shell draws them at
 * the top of the page whenever the page is one of an area's tabs, so no page draws them and a
 * new tab is one entry in shell/pages.json ("areas"), not one more button in the bar.
 *
 * Each tab is its own address (a link), so the current one is aria-current. A tab inside a
 * bank (Rules) uses the bank on screen, else the last one opened. Moving between an area's
 * tabs is one page for the back link (backTrail.ts).
 */
import { Link } from "react-router";
import { useDrafts, useRequests } from "../work/workData";
import { areaOf, hrefFor, needsBank, pageById, type AreaEntry } from "./pages";

export function AreaTabs({ area, current, bank, counts = {} }:
  { area: AreaEntry; current: string; bank: string | null; counts?: Record<string, number | undefined> }) {
  const tabs = area.tabs.filter((id) => !needsBank(id) || !!bank);
  return (
    <nav className="area-tabs" aria-label={area.label}>
      <div className="tabs">
        {tabs.map((id) => {
          const count = counts[id];
          return (
            <Link key={id} className="tab" to={hrefFor(id, needsBank(id) ? { bank } : {})} aria-current={id === current ? "page" : undefined}>
              {pageById(id).label}
              {count !== undefined ? <span className="tab__count"><span className="sr-only">, </span>{count}</span> : null}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

/* To do's tabs with their counts: what each list holds, as last read (both are read when To do is shown). */
function TodoTabs({ area, current, bank }: { area: AreaEntry; current: string; bank: string }) {
  const drafts = useDrafts(bank);
  const requests = useRequests(bank);
  return <AreaTabs area={area} current={current} bank={bank}
    counts={{ drafts: drafts.data?.drafts.length, requests: requests.data?.requests.length }} />;
}

/* The shell's tabs for the page on screen, or nothing when it isn't an area's tab. */
export function ShellAreaTabs({ page, bank }: { page: string | null; bank: string | null }) {
  const area = page ? areaOf(page) : null;
  if (!area || !page) return null;
  if (area.id === "todo" && bank) return <TodoTabs area={area} current={page} bank={bank} />;
  return <AreaTabs area={area} current={page} bank={bank} />;
}
