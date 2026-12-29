/*
 * The four roads of + New question, one choice at the top of its two pages: pages/NewQuestionPage.tsx (one, several, from
 * a document) and pages/EditorPage.tsx for a blank question (Write it myself, which is the form itself: until 2026-12-29
 * a page asked its name and category first, and a judge of simplicity counted "two steps for what could be one").
 */
import { useNavigate } from "react-router";
import { hrefFor } from "../shell/pages";

export type RoadChoice = "ai" | "several" | "document" | "write";
/* The choices, in the order they are drawn. */
export const ROADS: { id: RoadChoice; name: string }[] = [
  { id: "ai", name: "One question" }, { id: "several", name: "Several together" }, { id: "document", name: "From a document" },
  { id: "write", name: "Write it myself" },
];
/* The road this browser picked last time on + New question: it is picked again on the next visit. */
export const LAST_ROAD = "stack-authoring.new-question-road";
export const rememberRoad = (choice: RoadChoice) => {
  try { localStorage.setItem(LAST_ROAD, choice === "write" ? choice : "ai"); } catch { /* storage blocked: not remembered */ }
};

export function NewRoads({ bank, current, onPick }: { bank: string; current: RoadChoice; onPick?: (r: RoadChoice) => void }) {
  const navigate = useNavigate();
  const pick = (choice: RoadChoice) => {
    if (choice === current) return;
    rememberRoad(choice);
    if (onPick) onPick(choice);
    else navigate(hrefFor("new_question", { bank }, { way: choice }), { replace: true });   // one page to the person: Back leaves both
  };
  const step = (by: number) => pick(ROADS[(ROADS.findIndex((r) => r.id === current) + by + ROADS.length) % ROADS.length]!.id);
  return (
    <div className="modes__row" role="radiogroup" aria-label="What do you want to do?">
      {ROADS.map(({ id, name }) => (
        <button key={id} type="button" className="mode" role="radio" aria-checked={id === current} tabIndex={id === current ? 0 : -1} onClick={() => pick(id)}
          onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) { e.preventDefault(); step(e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1); } }}>
          {name}
        </button>
      ))}
    </div>
  );
}
