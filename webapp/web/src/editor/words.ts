/*
 * The hand editor's words about the question, worked out on the page (docs/ui_restructure.md 8.7):
 *   - formWords: a message from the server or STACK, with each part named as the form names it
 *     ("Node 1 of potential response tree prt1", not "PRT prt1 NODE 0");
 *   - hasQuestionText: whether the question says anything to the student, so Add to bank is off,
 *     with its reason, before the server would refuse it;
 *   - undefinedAnswers: a model answer named ta1 (the blank form's) that Question variables
 *     doesn't define yet.
 * The server still decides: these only let the page say it first, in the form's words.
 */

/* The input lines the form shows by these names (agents/keyed_form.py's labels). */
const INPUT_KEYS: Record<string, string> = { TYPE: "Input type", TANS: "Model answer", ANSWERTEST: "Answer test" };

/*
 * The section format counts a tree's nodes from 0 ("NODE 0") where the form, like Moodle,
 * counts from 1 ("Node 1"); and it names sections in capitals ("PRT prt1", "INPUT ans1",
 * "QTEST 2"). Each rule below turns one of those into the form's words, most specific first.
 */
const RULES: [RegExp, (...m: string[]) => string][] = [
  // The editor's own lead-in: the page says "Doesn't build yet" itself.
  [/^Can't build this edit:\s*/, () => ""],
  [/PRT (\w+) NODE (\d+) is missing TANS/g, (_, prt, n) => `Node ${Number(n) + 1} of potential response tree ${prt} has no TAns`],
  [/'INPUT (\w+)' is missing required field\(s\): ([A-Z, ]+)\./g,
    (_, name, keys) => `Input ${name} needs its ${keys.split(/,\s*/).map((k) => INPUT_KEYS[k] ?? k).join(" and ")}.`],
  [/this PRT has no node (\d+) \(its nodes are ([\d, ]+)\)/g,
    (_, n, all) => `this tree has no node ${Number(n) + 1} (its nodes are ${all.split(/,\s*/).map((k) => Number(k) + 1).join(", ")})`],
  [/PRT (\w+) NODE (\d+)/g, (_, prt, n) => `node ${Number(n) + 1} of potential response tree ${prt}`],
  [/\bNODE(\d+)-([TF])\b/g, (_, n, b) => `node ${Number(n) + 1}, ${b === "T" ? "true" : "false"}`],
  [/'NODE (\d+):'/g, (_, n) => `node ${Number(n) + 1}`],
  [/\bNODE (\d+)\b/g, (_, n) => `node ${Number(n) + 1}`],
  [/\bPRT (\w+)/g, (_, prt) => `potential response tree ${prt}`],
  [/'INPUT (\w+)'/g, (_, name) => `input ${name}`],
  [/\bINPUT (\w+)/g, (_, name) => `input ${name}`],
  [/\bQTEST (\d+)/g, (_, n) => `question test ${n}`],
];

/* A message with each part named as the form names it, starting with a capital. */
export function formWords(message: string): string {
  const said = RULES.reduce((text, [rule, words]) => text.replace(rule, words as (...m: string[]) => string), message.trim());
  return said.charAt(0).toUpperCase() + said.slice(1);
}

// What counts as words for the student, as the server counts it (agents/new_question.py,
// has_question_text): anything left once the [[input:…]]-style tags, the HTML tags and the
// spaces are taken out, or a picture of some kind.
const STACK_TAG = /\[\[[^\]]*\]\]/g;
const HTML_TAG = /<[^>]+>/g;
const PICTURE = /<(img|svg|iframe|object|video|audio|canvas)\b/i;

/* "&nbsp;" and the like as the characters they stand for (a textarea's text never runs anything). */
function unescapeHtml(text: string): string {
  const box = document.createElement("textarea");
  box.innerHTML = text;
  return box.value;
}

/* Whether the question text says anything to the student, beyond its answer boxes and feedback tags. */
export function hasQuestionText(text: string): boolean {
  if (PICTURE.test(text)) return true;
  return unescapeHtml(text.replace(STACK_TAG, " ").replace(HTML_TAG, " ")).trim() !== "";
}

/*
 * The right answer of one answer box, where it is kept: `value`, and `with(new)`, the section to write it in. It is the
 * box's TANS, or the one line of Question variables that defines it. null when it can't be changed in one place and be
 * right: a list of choices, a name defined twice or worked out in steps, or a marking that compares with something else.
 */
export interface RightAnswer { value: string; with: (value: string) => { label: string; body: string } }
export function rightAnswer(variables: string, input: { label: string; body: string }, trees: string[]): RightAnswer | null {
  if (!/^TYPE:\s*(algebraic|numerical|units|equiv|singlechar|string)\s*$/m.test(input.body)) return null;
  const name = input.body.match(/^TANS:[ \t]*([A-Za-z]\w*)[ \t]*$/m)?.[1];
  if (!name || !trees.some((tree) => new RegExp(`\\b${name}\\b`).test(tree))) return null;
  const starts = [...variables.matchAll(new RegExp(`(?:^|[;$\\n])[ \\t]*${name}[ \\t]*:(?!=)[ \\t]*`, "g"))];
  if (starts.length !== 1) return null;
  const from = starts[0].index + starts[0][0].length;
  const length = variables.slice(from).search(/[;$]|$/);
  const value = variables.slice(from, from + length).trimEnd();
  if (!value || /["\[\n]|\/\*/.test(value)) return null;   // over several lines, it is a calculation
  return { value, with: (now) => ({ label: "QUESTIONVARIABLES", body: variables.slice(0, from) + now.trim().replace(/[;$\s]+$/, "") + variables.slice(from + value.length) }) };
}

// A model answer given as a teacher's-answer name (ta1, ta2: STACK's habit, and the blank
// form's ta1), on an input's or a node's TANS line.
const TEACHER_ANSWER = /^\s*TANS:\s*(ta\d+)\s*$/gm;

/*
 * The teacher's-answer names (ta1...) an input or a node uses as its answer that nothing
 * defines: until something does, answers are compared with the bare name. `definitions`: the
 * text that may define them (Question variables, and each tree's text, whose feedback
 * variables a node may use); `bodies`: the INPUT and PRT sections' text.
 */
export function undefinedAnswers(definitions: string, bodies: string[]): string[] {
  const used = new Set<string>();
  for (const body of bodies) for (const m of body.matchAll(TEACHER_ANSWER)) used.add(m[1]);
  // Defined: "ta1: …" (or "ta1 := …") at the start of a line or after a ";" or "$".
  return [...used].filter((name) => !new RegExp(`(^|[;$\\n])\\s*${name}\\s*:`).test(definitions));
}
