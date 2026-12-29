/*
 * Download for Moodle on the Questions page's head: a menu of what to download, "All questions"
 * first, then each category with its count (its subcategories included, as the server's file
 * includes them), then the way to the person's own import page. It took the place of the Moodle
 * page's download card when the Moodle tab went (Michele, 2026-11-09: getting questions out
 * belongs to Questions, the setup to Settings › Moodle).
 *
 * The app never connects to Moodle (CLAUDE.md, "No Moodle connection, by design"): choosing an
 * entry downloads one file, and the dialog after it says how to import it (MoodleDownload.tsx).
 * With several Moodles (Settings › Moodle, since 2026-11-09) the menu ends with each one's import page.
 * A bank Moodle's gitsync plugin manages gets its questions into the course by gitsync's own
 * tool, so the menu says a download is for another course.
 */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { type MoodleView, type QuestionItem } from "../api";
import { verbLabel } from "../components/nextActions";
import { Button, MenuButton, type MenuEntry } from "../components/ui";
import { hrefFor } from "../shell/pages";
import { moodlesOf, openImportPage, readMoodleView, useMoodleDownload } from "./MoodleDownload";

/*
 * The bank's categories, each with how many questions it holds, its subcategories included.
 * A category that holds only subcategories is listed too ("calculus" above "calculus / derivatives").
 */
export function categoryCounts(questions: QuestionItem[]): { name: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const q of questions) {
    const parts = (q.category || "").split("/").map((part) => part.trim()).filter(Boolean);
    for (let depth = 1; depth <= parts.length; depth += 1) {
      const name = parts.slice(0, depth).join(" / ");
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => a.name.localeCompare(b.name));
}

export function BankDownloadMenu({ bank, questions, gitsync }: { bank: string; questions: QuestionItem[]; gitsync: boolean }) {
  const navigate = useNavigate();
  const { start, busy, shown } = useMoodleDownload();
  const [view, setView] = useState<MoodleView | null>(null);
  useEffect(() => { let live = true; readMoodleView().then((v) => { if (live) setView(v); }); return () => { live = false; }; }, []);
  const categories = useMemo(() => categoryCounts(questions), [questions]);

  const moodles = moodlesOf(view);
  const items: MenuEntry[] = [
    ...(gitsync ? [{ note: "This bank is linked to Moodle: gitsync's own tool brings its questions to your course. A download is for another course." }] : []),
    { label: "Which questions" },
    { text: "All questions", hint: String(questions.length), explain: "Download all", icon: "download", onSelect: () => start({ kind: "questions", bank, category: "" }) },
    ...categories.map((c) => ({ text: c.name, hint: String(c.count), explain: "Download a category", onSelect: () => start({ kind: "questions", bank, category: c.name }) })),
    { note: "To download only some, tick them in the list." },
    // One Moodle: "Open your import page ↗". Several: each by name, under one heading (Michele, 2026-11-09).
    ...(moodles.length === 1 ? ["sep" as const, { text: verbLabel("open_import_page"), onSelect: () => openImportPage(moodles[0].import_url) }]
      : moodles.length > 1 ? ["sep" as const, { label: "Import pages" },
        ...moodles.map((m) => ({ text: `${m.name} ↗`, onSelect: () => openImportPage(m.import_url) }))]
      : view?.can_set ? ["sep" as const, { text: verbLabel("set_import_page"), onSelect: () => navigate(hrefFor("settings", { section: "moodle" })) }]
      : []),
  ];
  return (
    <span className="moodle-download">
      <MenuButton id="bank-download" right items={items} button={(open, toggle) => (
        <Button size="sm" kind="quiet" icon="download" onClick={toggle} loading={busy} loadingLabel="Making the file…"
          haspopup="menu" expanded={open}>{verbLabel("download_for_moodle")}</Button>
      )} />
      {shown}
    </span>
  );
}
