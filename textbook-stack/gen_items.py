"""
gen_items.py -- build one fixed (non-randomised) STACK question made of short items:
true/false statements and single-choice questions, the shape of a book's "quick review" /
reading-question blocks. Book-agnostic (built for SRM-Textbook, but nothing here is SRM-
specific) -- copy this file as-is into a new book clone's own `stack-planning/` folder and
write fresh JSON specs for that book's own content; no other edits should be needed unless
the new book's questions need an item kind this doesn't have yet (e.g. fill-in-the-blank).
Reads a small JSON spec, writes import-safe Moodle XML, and checks it against the local
STACK-API (render + every qtest).

    python gen_items.py specs/ch02_quick_review.json

Spec shape (see specs/ for real ones):
{
  "id": "ch02-quick-review",            -> file name  out/<id>.xml
  "title": "Chapter 2 quick review",     -> the question's <name>
  "intro": "<p>...</p>",                 -> HTML shown before the items (scenario, citation)
  "prompt": "<p>Are the following statements <em>true</em> or <em>false</em>?</p>",
  "items": [
    {"kind": "tf",  "text": "...", "answer": true,  "why": "one or two sentences"},
    {"kind": "mcq", "text": "...", "options": ["..", ".."], "answer": 2, "why": "..."}
  ],
  "general_feedback": "<p>...</p>",     -> the worked solution shown after submission
  "note": "..."                          -> question note (fixed question, so a plain sentence)
}

Every item is its own input + its own PRT (1 mark each), so a student sees per-item
feedback and the total is the number of items. Feedback names the reason, never just
"incorrect". Boolean and radio inputs have validation display switched off, since it
only echoes the internal value back (rule from the July chapter-10 batch).
"""
import json
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, "C:/Users/ACER/stack-agents-michele")
from agents.moodle_import_defaults import make_import_safe   # noqa: E402
from agents.question_assembler import check_well_formed       # noqa: E402
from agents.stack_api_client import StackApiClient            # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)


def cdata(s: str) -> str:
    return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def maxima_string(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def tf_word(b: bool) -> str:
    return "TRUE" if b else "FALSE"


def build(spec: dict) -> str:
    items = spec["items"]
    # ---- question text ----------------------------------------------------
    lis = []
    for n, it in enumerate(items, 1):
        if it["kind"] == "tf":
            lis.append(f'<li><p>{it["text"]} [[input:ans{n}]] [[validation:ans{n}]]</p></li>')
        else:
            lis.append(f'<li><p>{it["text"]}</p><p>[[input:ans{n}]] [[validation:ans{n}]]</p></li>')
    qtext = spec.get("intro", "") + spec.get("prompt", "") + "<ol>" + "".join(lis) + "</ol>"

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<quiz>",
        '<question type="stack">',
        f"<name>\n<text>{escape(spec['title'])}</text>\n</name>",
        f'<questiontext format="html">\n<text>{cdata(qtext)}</text>\n</questiontext>',
        "<questionvariables>\n<text></text>\n</questionvariables>",
        f'<generalfeedback format="html">\n<text>{cdata(spec.get("general_feedback", ""))}</text>\n</generalfeedback>',
        # One [[feedback:prt_ansN]] slot per PRT. Without this block the STACK-API falls back to
        # [[feedback:prt1]], a PRT no question here has, and PreTeXt's page script then throws
        # every item's feedback away (found 2026-09-08 on the Ghana book).
        '<specificfeedback format="html">\n<text>'
        + cdata("".join(f"<p>[[feedback:prt_ans{n}]]</p>" for n in range(1, len(items) + 1)))
        + "</text>\n</specificfeedback>",
        f'<questionnote format="moodle_auto_format">\n<text>{cdata(spec.get("note", "Fixed question, no random variants."))}</text>\n</questionnote>',
    ]

    # ---- inputs -------------------------------------------------------------
    for n, it in enumerate(items, 1):
        if it["kind"] == "tf":
            tans = "true" if it["answer"] else "false"
            parts.append(
                f"<input>\n<name>ans{n}</name>\n<type>boolean</type>\n<tans>{tans}</tans>\n"
                f"<showvalidation>0</showvalidation>\n</input>"
            )
        else:
            opts = ",".join(
                f"[{k},{'true' if k == it['answer'] else 'false'},{maxima_string(label)}]"
                for k, label in enumerate(it["options"], 1)
            )
            parts.append(
                f"<input>\n<name>ans{n}</name>\n<type>radio</type>\n<tans>[{opts}]</tans>\n"
                f"<showvalidation>0</showvalidation>\n</input>"
            )

    # ---- one PRT per item ---------------------------------------------------
    for n, it in enumerate(items, 1):
        if it["kind"] == "tf":
            tans = "true" if it["answer"] else "false"
            ok = f"<p>Correct &mdash; {tf_word(it['answer'])}. {it['why']}</p>"
            bad = f"<p>Not quite &mdash; this statement is {tf_word(it['answer'])}. {it['why']}</p>"
        else:
            tans = str(it["answer"])
            right = it["options"][it["answer"] - 1]
            # an option that is a full sentence already ends in a stop: don't add a second one
            stop = "" if right.rstrip().endswith((".", "!", "?")) else "."
            ok = f"<p>Correct &mdash; &lsquo;{right}&rsquo;{stop} {it['why']}</p>"
            bad = f"<p>Not quite &mdash; the answer is &lsquo;{right}&rsquo;{stop} {it['why']}</p>"
        parts.append(
            f"<prt>\n<name>prt_ans{n}</name>\n<node>\n<name>0</name>\n<answertest>AlgEquiv</answertest>\n"
            f"<sans>ans{n}</sans>\n<tans>{tans}</tans>\n"
            f"<trueanswernote>prt_ans{n}-1-T</trueanswernote>\n"
            f'<truefeedback format="html">\n<text>{cdata(ok)}</text>\n</truefeedback>\n'
            f"<falseanswernote>prt_ans{n}-1-F</falseanswernote>\n"
            f'<falsefeedback format="html">\n<text>{cdata(bad)}</text>\n</falsefeedback>\n'
            f"</node>\n</prt>"
        )

    # ---- qtests: for each item, a correct case and a wrong case -------------
    def correct_value(it):
        return ("true" if it["answer"] else "false") if it["kind"] == "tf" else str(it["answer"])

    def wrong_value(it):
        if it["kind"] == "tf":
            return "false" if it["answer"] else "true"
        return str(1 if it["answer"] != 1 else 2)

    case = 0
    for n, it in enumerate(items, 1):
        for label, value, score, penalty, note in (
            ("correct", correct_value(it), "1.0000000", "0.0000000", f"prt_ans{n}-1-T"),
            ("wrong", wrong_value(it), "0.0000000", "0.1000000", f"prt_ans{n}-1-F"),
        ):
            case += 1
            inputs = "".join(
                f"<testinput>\n<name>ans{m}</name>\n<value>{value if m == n else correct_value(jt)}</value>\n</testinput>\n"
                for m, jt in enumerate(items, 1)
            )
            parts.append(
                f"<qtest>\n<testcase>{case}</testcase>\n<description>ans{n}: {label} ({value})</description>\n"
                f"{inputs}<expected>\n<name>prt_ans{n}</name>\n<expectedscore>{score}</expectedscore>\n"
                f"<expectedpenalty>{penalty}</expectedpenalty>\n<expectedanswernote>{note}</expectedanswernote>\n</expected>\n</qtest>"
            )

    parts += ["</question>", "</quiz>"]
    return "\n".join(parts)


def main(path: str) -> int:
    spec = json.load(open(path, encoding="utf-8"))
    xml = make_import_safe(build(spec))
    problem = check_well_formed(xml)
    if problem:
        print("NOT WELL-FORMED:", problem)
        return 1
    out = os.path.join(OUT, spec["id"] + ".xml")
    open(out, "w", encoding="utf-8").write(xml)
    print(f"wrote {out} ({len(xml)} bytes, {len(spec['items'])} items)")
    result = StackApiClient(timeout_seconds=120).check_question(xml)
    if result.connection_error:
        print("STACK-API not reachable:", result.connection_error)
        return 2
    print("STACK-API check:", "PASSED" if result.passed else "FAILED")
    for m in result.messages:
        print("  -", m)
    for o in result.observations:
        print("  observation:", o.describe())
    return 0 if result.passed else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
