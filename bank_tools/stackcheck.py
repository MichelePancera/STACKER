"""Local STACK-API checker for hand-edited questions.

Usage:
  python stackcheck.py test  FILE.xml [N_SEEDS]          -> run the question's own qtests on seeds 1..N
  python stackcheck.py grade FILE.xml SEED key=val ...   -> grade raw student strings on one seed
  python stackcheck.py render FILE.xml SEED              -> render (shows runtime errors)

The local API skips qtests on [[lang]] questions, so only one language is kept
before posting, Italian when present (grading is language-independent).
"""
import json
import os
import re
import sys

import requests
from dotenv import load_dotenv

# Italian/maths question text is full of characters cp1252 cannot encode (the minus sign
# U+2212, curly quotes, the congruence sign), so on a Windows console `render` died with
# UnicodeEncodeError before printing anything -- which reads as "this question is broken"
# when in fact only the console was. deploy_seeds.py already carries this same line.
sys.stdout.reconfigure(encoding="utf-8")

# Same setting the pipeline uses (agents/stack_api_client.py): STACK_API_URL from this repo's .env,
# else the API's documented local default. Was hardcoded to localhost:3080 when this script lived only
# on Michele's machine.
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
API = (os.environ.get("STACK_API_URL") or "http://localhost:3080").rstrip("/")


# STACK runs a question's tests only when it carries a STACK version, and from 4.15.0 the API holds to that too.
# A file with none is tested as if it carried this one (agents/stack_api_client.py's CHECK_STAMP; the file isn't changed).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agents.stack_api_client import with_check_stamp  # noqa: E402

LANG_BLOCK = re.compile(r"\[\[\s*lang\s+code\s*=\s*(['\"])(.*?)\1\s*\]\](.*?)\[\[\s*/\s*lang\s*\]\]", re.S)


def strip_lang(xml: str) -> str:
    # Keep one language's blocks, unwrapped, and drop the rest: Italian if the question has it,
    # else the first language used. A block's code can be a list ('en,other'), which the old
    # 'en'/'it'-only version left in place, so the API still skipped the tests (2026-10-02).
    # The pipeline does the same in agents/stack_api_client.py's single_language_copy().
    blocks = [[c.strip() for c in m.group(2).split(",")] for m in LANG_BLOCK.finditer(xml)]
    if not blocks:
        return xml
    keep = "it" if any("it" in codes for codes in blocks) else blocks[0][0]
    return LANG_BLOCK.sub(lambda m: m.group(3) if keep in [c.strip() for c in m.group(2).split(",")] else "", xml)


def with_seed(xml: str, seed: int) -> str:
    xml = re.sub(r"<deployedseed>\d+</deployedseed>\s*", "", xml)
    return xml.replace("</question>", f"<deployedseed>{seed}</deployedseed>\n</question>")


def post(route, body):
    r = requests.post(f"{API}/{route}", json=body, timeout=120)
    try:
        return r.json()
    except ValueError:
        return {"raw": r.text, "status": r.status_code}


def import_safety_warning(path):
    """Loud warning when the file is COMPACT: the local API fills the gaps with stock defaults, Moodle's
    importer does not (STACK 4.11.1 turns a missing <falsescore> into 1 - wrong answers score 1, seen
    twice on 2026-08-26). Returns True when the file is not import-safe."""
    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from check_import_safe import problems
    probs = problems(open(path, encoding="utf-8").read())
    if probs:
        print("!!! NOT IMPORT-SAFE (%d gaps, e.g. %s) - run expand_for_moodle.py on it before anyone imports it !!!" % (len(probs), probs[0]))
    return bool(probs)


def penalty_mismatches(xml: str):
    """Qtests whose <expectedpenalty> is neither 0 nor the question's own <penalty>.

    When the MOOC bank moved to penalty 0 (2026-09-25) its qtests kept expecting 0.1, so every
    question's own tests failed on every seed and nobody could tell a real regression from the stale
    number (found in all 28 questions, 2026-10-06). A PRT node with its own penalty makes a different
    expected penalty legitimate (the Linear Algebra bank's lpen/ppen), so such a question is skipped.
    Returns [(testcase, expected), ...]."""
    m = re.search(r"<penalty>\s*([^<\s]+)\s*</penalty>", xml)
    if not m:
        return []
    if re.search(r"<(true|false)penalty>\s*[^<\s]+\s*</\1penalty>", xml):
        return []
    try:
        penalty = float(m.group(1))
    except ValueError:
        return []
    bad = []
    for tc in re.finditer(r"<qtest>(.*?)</qtest>", xml, flags=re.S):
        num = re.search(r"<testcase>\s*(\d+)\s*</testcase>", tc.group(1))
        for exp in re.findall(r"<expectedpenalty>\s*([^<\s]+)\s*</expectedpenalty>", tc.group(1)):
            try:
                # 0 is always legitimate: a fully correct answer carries no penalty
                if abs(float(exp)) > 1e-9 and abs(float(exp) - penalty) > 1e-9:
                    bad.append((num.group(1) if num else "?", exp))
            except ValueError:
                pass
    return bad


def cmd_test(path, nseeds):
    xml = with_check_stamp(strip_lang(open(path, encoding="utf-8").read()))
    allok = not import_safety_warning(path)
    stale = penalty_mismatches(xml)
    if stale:
        print("!!! %d qtest expectation(s) do not match the question's penalty (e.g. case %s expects %s):"
              " update <expectedpenalty> (AUTHORING_RULES.md 1.1) !!!" % (len(stale), stale[0][0], stale[0][1]))
    for seed in range(1, nseeds + 1):
        res = post("test", {"questionDefinition": with_seed(xml, seed)})
        if res.get("isupgradeerror") or res.get("isgeneralfeedback") is None and "results" not in res:
            print(f"seed {seed}: API problem: {json.dumps(res)[:800]}")
            allok = False
            continue
        results = res.get("results") or {}
        if isinstance(results, list):
            results = {}
        bad = []
        ran = 0
        for s, sres in results.items():
            outcomes = sres.get("outcomes") or {}
            if isinstance(outcomes, list):
                outcomes = {}
            for tc, o in outcomes.items():
                ran += 1
                if not o.get("passed"):
                    bad.append((tc, o))
        if bad:
            allok = False
            print(f"seed {seed}: {len(bad)} FAILED of {ran}")
            for tc, o in bad:
                print(f"  case {tc}:")
                for prt, pr in (o.get("outcomes") or {}).items():
                    if isinstance(pr, dict) and not pr.get("passed", True):
                        print(f"    {prt}: {json.dumps(pr)[:600]}")
                if not o.get("outcomes"):
                    print("   ", json.dumps(o)[:600])
        else:
            print(f"seed {seed}: all {ran} cases passed")
    print("ALL OK" if allok else "FAILURES")


def expand_matrix_answer(name, value):
    """/grade needs matrix inputs as one key per cell: ans1_sub_<row>_<col> (0-based).
    Sending 'ans1=matrix([2],[-1])' as a string makes the whole response isgradable:false with no
    message (found 2026-08-26), so 'matrix([...],[...])' values are expanded here automatically."""
    m = re.fullmatch(r"\s*matrix\((.*)\)\s*", value, flags=re.S)
    if not m:
        return {name: value}
    rows = re.findall(r"\[([^\[\]]*)\]", m.group(1))
    out = {}
    for i, row in enumerate(rows):
        # split on top-level commas only (entries may contain function calls)
        depth, cur, cells = 0, "", []
        for ch in row:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            if ch == "," and depth == 0:
                cells.append(cur)
                cur = ""
            else:
                cur += ch
        cells.append(cur)
        for j, cell in enumerate(cells):
            out[f"{name}_sub_{i}_{j}"] = cell.strip()
    return out


def cmd_grade(path, seed, pairs):
    """Grade raw student strings. Fill EVERY input (an unanswered input makes the question
    not gradable); matrix inputs can be given as matrix([..],[..]) and are expanded to cells."""
    xml = strip_lang(open(path, encoding="utf-8").read())
    answers = {}
    for p in pairs:
        k, v = p.split("=", 1)
        answers.update(expand_matrix_answer(k, v))
    res = post("grade", {"questionDefinition": with_seed(xml, seed), "seed": seed, "answers": answers})
    print(json.dumps({k: v for k, v in res.items() if k in ("isgradable", "score", "scores", "responsesummary")}, indent=1))
    for prt, fb in (res.get("prts") or {}).items():
        txt = re.sub(r"<[^>]+>", "", fb or "").strip()
        print(f"  {prt}: {txt[:400]}")
    if "message" in res:
        print("MESSAGE:", res["message"])


def cmd_render(path, seed):
    xml = strip_lang(open(path, encoding="utf-8").read())
    res = post("render", {"questionDefinition": with_seed(xml, seed), "seed": seed})
    if "message" in res:
        print("MESSAGE:", res["message"])
    else:
        qt = re.sub(r"<[^>]+>", " ", res.get("questionrender", ""))
        print(re.sub(r"\s+", " ", qt)[:3000])
        print("--- GF ---")
        gf = re.sub(r"<[^>]+>", " ", res.get("questionsamplesolutiontext", ""))
        print(re.sub(r"\s+", " ", gf)[:6000])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "test":
        cmd_test(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    elif cmd == "grade":
        cmd_grade(sys.argv[2], int(sys.argv[3]), sys.argv[4:])
    elif cmd == "render":
        cmd_render(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
