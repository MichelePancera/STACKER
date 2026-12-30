/*
 * The four roads of + New question, one choice at the top of pages/NewQuestionPage.tsx: one, several, from a document, or
 * Write it myself, which is the form itself (pages/EditorPage.tsx, blank: until 2026-12-29 a page asked its name and
 * category first, and a judge of simplicity counted "two steps for what could be one"). The form has one link back.
 *
 * Each with its icon and a line on what it gives (Michele, 2026-12-30: "not very clear that creating a batch of questions
 * is even a thing or how"): cards here, the same three beside the Overview's box (WaysToStart), and in the menu by the
 * top bar's + New question (shell/AppShell.tsx). A violet icon: the AI does it; a teal one: you do.
 */
import { Link } from "react-router";
import { hrefFor } from "../shell/pages";
import { Icon } from "./ui";

export type RoadChoice = "ai" | "several" | "document" | "write";
/* The choices, in the order they are drawn. */
export const ROADS: { id: RoadChoice; name: string; icon: string; says: string }[] = [
  { id: "ai", name: "One question", icon: "bolt", says: "Say it in your own words" },
  { id: "several", name: "Several together", icon: "several", says: "A set or a quiz, written side by side" },
  { id: "document", name: "From a document", icon: "file", says: "Choose from a sheet's exercises" },
  { id: "write", name: "Write it myself", icon: "edit", says: "By hand, free, without AI" },
];
const tile = (id: RoadChoice) => (id === "write" ? "way__icon" : "way__icon way__icon--ai");
/* The road this browser picked last time on + New question: it is picked again on the next visit. */
export const LAST_ROAD = "stack-authoring.new-question-road";
export const rememberRoad = (choice: RoadChoice) => {
  try { localStorage.setItem(LAST_ROAD, choice === "write" ? choice : "ai"); } catch { /* storage blocked: not remembered */ }
};

export function NewRoads({ current, onPick }: { current: RoadChoice; onPick: (r: RoadChoice) => void }) {
  const pick = (choice: RoadChoice) => {
    if (choice === current) return;
    rememberRoad(choice);
    onPick(choice);
  };
  const step = (by: number) => pick(ROADS[(ROADS.findIndex((r) => r.id === current) + by + ROADS.length) % ROADS.length]!.id);
  return (
    <div className="roads" role="radiogroup" aria-label="What do you want to do?">
      {ROADS.map(({ id, name, icon, says }) => (
        <button key={id} type="button" className="way" data-explain={name} role="radio" aria-checked={id === current} tabIndex={id === current ? 0 : -1} onClick={() => pick(id)}
          onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) { e.preventDefault(); step(e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1); } }}>
          <span className={tile(id)}><Icon name={icon} /></span>
          <span className="way__words"><b>{name}</b><span className="small">{says}</span></span>
        </button>
      ))}
    </div>
  );
}

/* Beside the Overview's box, which is the road of one question said in words: the other three. */
export function WaysToStart({ bank }: { bank: string }) {
  return (
    <nav className="roads roads--three" aria-label="Other ways to make questions">
      {ROADS.filter((r) => r.id !== "ai").map(({ id, name, icon, says }) => (
        <Link key={id} className="way" data-explain={name} to={hrefFor("new_question", { bank }, { way: id })}>
          <span className={tile(id)}><Icon name={icon} /></span>
          <span className="way__words"><b>{name}</b><span className="small">{says}</span></span>
        </Link>
      ))}
    </nav>
  );
}
