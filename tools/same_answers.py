"""
Do two STACKs answer alike? The same questions of STACK's own library, drawn and tested on each, compared word for word.

WHY (Michele, 2026-12-31: "Mac users must be as satisfied as Windows ones"). STACK runs on Windows in a small Linux and on a
Mac as a Mac's own program; the marks a student gets may depend on neither. A version goes out only when each gives
the answers of the STACK in Docker we test everything with, kept in tests/stack_answers_expected.json.gz.

    python tools/same_answers.py ask http://localhost:3080 QUESTIONS_FOLDER out.json.gz
    python tools/same_answers.py compare expected.json.gz out.json.gz      # exit 1 when they differ, or it is much slower

QUESTIONS_FOLDER: samplequestions/stacklibrary of STACK's repo, at the same version.
"""
import gzip
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

HOW_MANY = 60
WITH_PICTURES = 8   # more questions, whose pictures are asked for too: none of the 60 draws one (the first Mac answered 60 of 60 and had no pictures)
WIDGET_FILES = ("stackjsiframe.min.js", "stackjsxgraph.min.js", "stackgeogebra.js", "styles.css")   # what a question with JSXGraph or GeoGebra loads from STACK
SLOWER = 3   # this many times slower than the expected one: said, and refused


def choose(folder: str, how_many: int = HOW_MANY, drawing: bool = False) -> list:
    """`how_many` questions (`drawing`: with a plot) spread evenly over the library's files, in the order of their names: the same on every computer."""
    def is_question(path: str) -> bool:   # the library's folders hold their categories as files too: 18 of the first 60 chosen
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        return '<question type="stack">' in text and (not drawing or "{@plot(" in text)
    files = sorted(os.path.join(root, name) for root, _, names in os.walk(folder) for name in names if name.endswith(".xml"))
    found = [os.path.relpath(path, folder).replace(os.sep, "/") for path in files if is_question(path)]
    step = max(1, len(found) // how_many)
    return found[step // 2::step][:how_many]


def tidy(answer):
    """Without what changes at each request: names of pictures, times, and the numbers a page gives its boxes."""
    if isinstance(answer, dict):
        return {k: tidy(v) for k, v in answer.items() if k not in ("questionassets", "iframes", "timing")}
    if isinstance(answer, list):
        return [tidy(v) for v in answer]
    if isinstance(answer, str):
        text = re.sub(r"[\w.-]*stackplot[\w.-]*\.(svg|png)", "PICTURE", answer)
        text = re.sub(r"\b[0-9a-f]{16,}\b", "ID", text)
        return re.sub(r"https?://(localhost|127\.0\.0\.1)(:\d+)?", "HERE", text)
    return answer


def one(address: str, xml: str, pictures: bool = False) -> dict:
    seeds = re.findall(r"<deployedseed>\s*(\d+)", xml)
    if seeds:
        xml = re.sub(r"\s*<deployedseed>.*?</deployedseed>", "", xml, flags=re.S).replace("</question>", f"<deployedseed>{seeds[0]}</deployedseed></question>", 1)
    said = {}
    for route in ("render", "test"):
        reply = requests.post(f"{address}/{route}", json={"questionDefinition": xml}, timeout=120)
        try:
            said[route] = tidy(reply.json())
        except ValueError:
            said[route] = {"not json": reply.text[:300]}
            continue
        if pictures and route == "render":
            drawn = reply.json().get("questionassets") or {}
            said["pictures"] = [picture(address, name) for name in (drawn.values() if isinstance(drawn, dict) else drawn)]
    return said


def picture(address: str, name: str) -> dict:
    """A picture as the app asks for it: the words in it, and how many lines are drawn, not its bytes (another gnuplot writes them otherwise)."""
    reply = requests.get(f"{address}/plot.php/{name}", timeout=60)
    return {"status": reply.status_code, "type": reply.headers.get("Content-Type", "").split(";")[0],
            "words": re.findall(r"<text[^>]*>(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?</text>", re.sub(r"</?tspan[^>]*>", "", reply.text), re.S)[:60],
            "drawn": len(re.findall(r"<(?:path|polyline|polygon)\b", reply.text))}


def widget(address: str, name: str) -> dict:
    reply = requests.get(f"{address}/cors.php", params={"name": name}, timeout=60)
    return {"status": reply.status_code, "sha256": hashlib.sha256(reply.content.replace(b"\r\n", b"\n")).hexdigest()}


def ask(address: str, folder: str, out: str) -> None:
    paths = choose(folder)

    def read(path: str) -> str:
        with open(os.path.join(folder, path), encoding="utf-8") as f:
            return f.read()
    one(address, read(paths[0]))   # its first answer of all isn't timed
    started = time.time()
    with ThreadPoolExecutor(4) as pool:
        answers = dict(zip(paths, pool.map(lambda p: one(address, read(p)), paths)))
    seconds = round(time.time() - started, 1)
    for path in choose(folder, WITH_PICTURES, drawing=True):
        answers[f"with pictures: {path}"] = one(address, read(path), pictures=True)
    answers["widgets"] = {name: widget(address, name) for name in WIDGET_FILES}
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump({"seconds": seconds, "answers": answers}, f, ensure_ascii=False, sort_keys=True)
    print(f"{len(paths)} questions in {seconds} s, and {WITH_PICTURES} with pictures")


def differences(expected, given, where: str = "") -> list:
    if isinstance(expected, dict) and isinstance(given, dict):
        return [d for k in sorted({*expected, *given}, key=str) for d in differences(expected.get(k), given.get(k), f"{where}/{k}")]
    if isinstance(expected, list) and isinstance(given, list) and len(expected) == len(given):
        return [d for i, (a, b) in enumerate(zip(expected, given)) for d in differences(a, b, f"{where}/{i}")]
    if expected == given:
        return []
    a, b = str(expected), str(given)
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return [f"{where}: ...{a[max(0, at - 40):at + 80]!r} is ...{b[max(0, at - 40):at + 80]!r}"]


def compare(expected: str, given: str) -> int:
    with gzip.open(expected, "rt", encoding="utf-8") as f, gzip.open(given, "rt", encoding="utf-8") as g:
        a, b = json.load(f), json.load(g)
    other = {path: found for path in a["answers"] if (found := differences(a["answers"][path], b["answers"].get(path)))}
    for path, found in other.items():
        print(f"\n{path}: {len(found)} differences\n  " + "\n  ".join(found[:4]))
    print(f"\n{len(a['answers']) - len(other)} of {len(a['answers'])} alike. {b['seconds']} s; the expected one took {a['seconds']} s.")
    return 1 if other or b["seconds"] > SLOWER * a["seconds"] else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["ask"] and len(sys.argv) == 5:
        ask(*sys.argv[2:])
    elif sys.argv[1:2] == ["compare"] and len(sys.argv) == 4:
        sys.exit(compare(*sys.argv[2:]))
    else:
        sys.exit(__doc__)
