"""Build src/samples.js: the mockup's real question content, measured on STACK.

Every question the mockup shows comes from reference/examples/. This script:
  1. reads each file verbatim and splits it into the editor's sections with
     the project's own parsers (agents/human_edit.py, agents/prt_qtest_format.py);
  2. renders one variant on the STACK-API (local, free, no AI) and keeps STACK's
     own HTML, worked solution, question note and teacher's answers;
  3. grades a short list of answers on that variant and keeps STACK's marks
     and feedback, so every mark the mockup shows was measured;
  4. runs the question's own tests.

    python docs/webapp/mockup/tools/extract_samples.py   (needs the STACK-API up, README step 4)

House rules (penalty 0, follow-through full marks) are applied by the mockup
when it displays a question, not here: this file keeps what the sources say.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import requests  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from agents.human_edit import fields_text_from_xml, sections_from_fields_text, xml_from_fields_text  # noqa: E402
from agents.prt_qtest_format import parse_prt_spec, parse_qtest_spec  # noqa: E402

load_dotenv(ROOT / ".env")
API = (os.environ.get("STACK_API_URL") or "http://localhost:3080").rstrip("/")
EXAMPLES = ROOT / "reference" / "examples"
OUT = Path(__file__).resolve().parent.parent / "src" / "samples.js"
MINIMAL = (EXAMPLES / "on-demand" / "minimal_valid_question.xml").read_text(encoding="utf-8")
LANG_BLOCK = re.compile(r"\[\[\s*lang\s+code\s*=\s*(['\"])(.*?)\1\s*\]\](.*?)\[\[\s*/\s*lang\s*\]\]", re.S)


def keep_lang(xml: str, keep: str) -> str:
    """One language's [[lang]] blocks, unwrapped; the others dropped (the API skips tests otherwise)."""
    return LANG_BLOCK.sub(lambda m: m.group(3) if keep in [c.strip() for c in m.group(2).split(",")] else "", xml)


def with_seed(xml: str, seed: int) -> str:
    xml = re.sub(r"<deployedseed>\d+</deployedseed>\s*", "", xml)
    return xml.replace("</question>", f"<deployedseed>{seed}</deployedseed>\n</question>")


def post(route: str, body: dict) -> dict:
    reply = requests.post(f"{API}/{route}", json=body, timeout=120, headers={"Accept-Language": "en"})
    try:
        return reply.json()
    except ValueError:
        return {"message": f"HTTP {reply.status_code}: {reply.text[:300]}"}


def body(xml: str, seed: int, answers=None) -> dict:
    return {"questionDefinition": xml, "seed": seed, "answers": answers or {}, "renderInputs": "", "readOnly": False}


def verdict_and_feedback(prt_html: str) -> dict:
    """STACK's PRT feedback split into its verdict class, verdict words and the teacher's feedback."""
    match = re.match(r'\s*<div class="(\w+)">(.*?)</div>(.*)', prt_html, re.S)
    if not match:
        return {"verdict": "", "verdictText": "", "feedback": prt_html.strip()}
    verdict_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
    return {"verdict": match.group(1), "verdictText": verdict_text, "feedback": match.group(3).strip()}


def editor_sections(fields_text: str) -> list:
    """The fields view as the editor's sections, PRTs and tests parsed into their parts."""
    out = []
    for section in sections_from_fields_text(fields_text):
        label, text = section.label, section.body.strip("\n")
        item = {"label": label, "body": text}
        if label.startswith("PRT "):
            spec = parse_prt_spec(label[4:].strip(), text)
            item["prt"] = {
                "name": spec.name, "feedbackvariables": spec.feedbackvariables, "value": spec.value,
                "autosimplify": spec.autosimplify, "feedbackstyle": spec.feedbackstyle,
                "nodes": [vars(node) for node in spec.nodes],
            }
        elif label.startswith("QTEST"):
            case = parse_qtest_spec(text)
            item["qtest"] = {"description": case.description, "inputs": case.inputs, "expects": [vars(e) for e in case.expects]}
        elif label.startswith("INPUT "):
            item["keys"] = [line.split(":", 1) for line in text.splitlines() if ":" in line]
            item["keys"] = [[k.strip(), v.strip()] for k, v in item["keys"]]
        out.append(item)
    return out


def measure(name: str, source: str, seed: int, langs=("en",), answers=(), xml_override=None) -> dict:
    path = EXAMPLES / source
    raw = path.read_text(encoding="utf-8")
    xml = xml_override or (xml_from_fields_text(MINIMAL, raw, path.stem) if source.endswith(".fields") else raw)
    sample = {"source": f"reference/examples/{source}", "seed": seed, "fields": editor_sections(fields_text_from_xml(xml))}
    # A .fields file has no name of its own (the XML template lends "1+1?"), so its title is the file
    # name after "U07.02 - ", as the bank shows it; an XML file keeps its <name>.
    title = re.search(r"<name>\s*<text>(.*?)</text>", xml, re.S)
    if source.endswith(".fields"):
        sample["unit"], _, sample["title"] = path.stem.partition(" - ")
    else:
        sample["title"] = title.group(1).strip() if title else path.stem
    penalty = re.search(r"<penalty>(.*?)</penalty>", xml)
    sample["sourcePenalty"] = penalty.group(1) if penalty else "not stated (STACK's default, 0.1)"
    sample["render"] = {}
    for lang in langs:
        reply = post("render", body(with_seed(keep_lang(xml, lang), seed), seed))
        if "message" in reply:
            sample["render"][lang] = {"error": reply["message"]}
            continue
        inputs = {}
        for input_name, data in (reply.get("questioninputs") or {}).items():
            config = data.get("configuration") or {}
            inputs[input_name] = {"sample": data.get("samplesolution"), "options": config.get("options") or None}
        sample["render"][lang] = {
            "html": reply.get("questionrender", "").strip(),
            "solution": reply.get("questionsamplesolutiontext", "").strip(),
            "note": reply.get("questionnote", ""),
            "inputs": inputs,
            "variants": reply.get("questionvariants") or [],
        }
    graded = []
    english = with_seed(keep_lang(xml, "en"), seed)
    for answer_set in answers:
        reply = post("grade", body(english, seed, answer_set))
        graded.append({
            "answers": answer_set, "gradable": reply.get("isgradable"), "scores": reply.get("scores"),
            "prts": {prt: verdict_and_feedback(html) for prt, html in (reply.get("prts") or {}).items()},
        })
    sample["grades"] = graded
    test = post("test", {"questionDefinition": with_seed(keep_lang(xml, "en"), seed)})
    cases = []
    for seed_key, result in (test.get("results") or {}).items():
        for case, outcome in (result.get("outcomes") or {}).items():
            cases.append({
                "case": case, "passed": outcome.get("passed"),
                "prts": {prt: {"score": o.get("score"), "expected": o.get("expectedscore"), "note": o.get("answernote")}
                         for prt, o in (outcome.get("outcomes") or {}).items()},
            })
    sample["tests"] = {"seed": seed, "cases": cases, "message": test.get("messages") or test.get("message") or ""}
    print(f"{name}: {sample['title']} | seed {seed} | {len(graded)} graded | tests {sum(c['passed'] for c in cases)}/{len(cases)}")
    return name, sample


def matrix_cells(name: str, rows) -> dict:
    """A matrix answer as the API's one-key-per-cell form."""
    return {f"{name}_sub_{r}_{c}": value for r, row in enumerate(rows) for c, value in enumerate(row)}


def main() -> None:
    samples = {}
    half = ["1/2", "-1/2", "-1/2"], ["1/2", "1/2", "-1/2"], ["1/2", "1/2", "1/2"], ["1/2", "-1/2", "1/2"]
    double = [[v.replace("1/2", "1") for v in row] for row in half]
    quad = (EXAMPLES / "on-demand" / "quadratic_factoring.xml").read_text(encoding="utf-8")
    facform = quad.replace("<answertest>AlgEquiv</answertest>", "<answertest>FacForm</answertest>\n        <testoptions>x</testoptions>")
    quad_answers = [{"ans1": a} for a in ["(x-3)*(x+5)", "x^2+2*x-15", "(x+5)*(x-3)", "(x+3)*(x-5)"]]
    for args in [
        ("u0702", "linear-algebra/U07.02 - Determine a cartesian equation of the plane.fields", 4, ("en", "it"),
         [{"ans1": "z-2*y-3*x+7=0", "ans_cc": "4"}, {"ans1": "2*z-4*y-6*x+14=0", "ans_cc": "2"},
          {"ans1": "z-2*y-3*x+8=0", "ans_cc": "3"}, {"ans1": "3*x+2*y-z=7", "ans_cc": "1"}]),
        ("u0908", "linear-algebra/U09.08 - Bilinearity Orthonormal basis.fields", 2, ("en", "it"),
         [matrix_cells("ans1", half), matrix_cells("ans1", double)]),
        ("u0613", "linear-algebra/U06.13 - Determine parameter for invertible matrix.fields", 2, ("en",),
         [{"ans1": "-lambda^2+lambda+2", "ans2": "{-1,2}", "ans_choices_4": "4",
           **matrix_cells("ans4", [["lambda", "-lambda-1"], ["2-lambda", "0"]])}]),
        ("u0308", "linear-algebra/U3.08 - Ax=0 admits non trivial solutions.fields", 1, ("en",), []),
        ("venn", "on-demand/venn_diagram_randomised_inline_svg.xml", 1, ("en",), [{"ans1": "7"}, {"ans1": "18"}]),
        ("quad", "on-demand/quadratic_factoring.xml", 6, ("en",), quad_answers),
    ]:
        key, sample = measure(*args)
        samples[key] = sample
    key, sample = measure("quad2", "on-demand/quadratic_factoring.xml", 6, ("en",), quad_answers, xml_override=facform)
    sample["note_on_source"] = "Draft 2 of the mockup's AI story: the reference question with its one node's answer test changed from AlgEquiv to FacForm (test option x). Made for the mockup, rendered and graded on STACK."
    samples[key] = sample

    # Real STACK errors for the mockup's error states.
    broken = quad.replace("beta: rand_with_prohib(-5, 5, [0, alpha]);", "beta: rand_with_prohib(-5, 5, [0, alpha];")
    reply = post("render", body(with_seed(broken, 6), 6))
    u0908_raw = (EXAMPLES / "linear-algebra" / "U09.08 - Bilinearity Orthonormal basis.fields").read_text(encoding="utf-8")
    u0908_broken = u0908_raw.replace("q1: ev(u1/sqrt(u1 . u1), simp);", "q1: ev(u1/sqrt(u1 . u1), simp;")
    reply2 = post("render", body(with_seed(keep_lang(xml_from_fields_text(MINIMAL, u0908_broken, "U09.08"), "en"), 2), 2))
    samples["errors"] = {
        "quadAttempt1": {"change": "one closing bracket missing in the question variables (line beta)", "message": reply.get("message")},
        "u0908Edit": {"change": "one closing bracket missing in the question variables (line q1)", "message": reply2.get("message")},
    }
    print("errors:", json.dumps(samples["errors"], ensure_ascii=False))

    header = ("/* GENERATED by tools/extract_samples.py from reference/examples/ and the local STACK-API.\n"
              "   Do not edit by hand: re-run the script. Every render, mark and test result below was measured. */\n")
    OUT.write_text(header + "MK.samples = " + json.dumps(samples, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
