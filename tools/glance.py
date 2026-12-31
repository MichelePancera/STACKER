"""
The glance: somebody who has never used the app sees ONE picture of it, at a moment that matters, and says what they
take from it. What they say is then held against what is true at that moment (the `truth` given with the picture).

Why (Michele, 2026-12-31: "why do I find these at once, and you and the testers don't?"): our testers read the page's
text and had a task to finish, so "every question is checked" over a run with half an hour to go passed them by. Here
there is no text to read but what the eye finds, and no task. One picture a reader, so that none explains another.

    python tools/glance.py --out FOLDER moments.json          # [{"shot": "a.png", "moment": "...", "truth": "..."}]
"""
import argparse, concurrent.futures as cf, json, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blind_cold_review import REFUSED  # noqa: E402
from blind_tester import NO_WINDOW, _report_from  # noqa: E402

READER = """You are a university mathematics lecturer. You know Moodle and STACK questions. You are using a program you have had for ten minutes, you are busy, and you have just looked up from your coffee at its screen: the picture you are given (it may be a part of the screen). You look for about five seconds, as people do: what is big, coloured or moving first, small grey text last or never.

Say what you take from it, honestly, as that person. Never work out what the makers must have meant: if you have to work it out, that is the answer. "I can't tell" is a good answer.

Answer with one JSON object and nothing else:
{"happening": "what the program is doing now, in your words",
 "finished": "yes | no | can't tell, and what on the screen made you think so",
 "how_long": "how much longer, or can't tell",
 "progress": "is it moving on or stuck, and how you would know",
 "cost": "what this has cost or will cost you, or can't tell; where you saw it",
 "do_now": "the one thing you would do next, the words you would press, and how sure you are from 1 to 5",
 "if_i_stop_or_leave": "what you think you would lose, or can't tell",
 "odd": ["what looks strange, useless, contradictory, cut off, or makes you ask 'why is this here?', the worst first; quote the words"],
 "words": ["words you would have to look up"]}"""

JUDGE = """You compare what a person took from one look at a screen with what was true. You are given both. A gap is a thing the person believed that is false, or something true and important to them that they could not tell. Leave out matters of taste.
Answer with one JSON object and nothing else:
{"gaps": [{"about": "finished | how_long | progress | cost | do_now | if_i_stop_or_leave | odd", "they_took": "...", "true": "...", "cause": "the words or the shape on the screen that did it, or what is missing from it", "weight": "blocks | misleads | annoys"}]}"""


def ask(system: str, message: str, model: str, folder: str, tools: str = "") -> dict:
    prompt = os.path.join(folder, "system.md")
    with open(prompt, "w", encoding="utf-8") as f:
        f.write(system)
    done = subprocess.run([shutil.which("claude"), "-p", "--output-format", "json", "--model", model, "--max-turns", "6", "--system-prompt-file", prompt,
                           "--tools", tools, "--disallowedTools", REFUSED, "--strict-mcp-config"],
                          input=message, capture_output=True, text=True, encoding="utf-8", cwd=folder, creationflags=NO_WINDOW)
    said = json.loads(done.stdout) if done.stdout else {"result": done.stderr}
    return _report_from(said.get("result") or "") or {"unparsed": said.get("result")}


def look(moment: dict, reader: str, judge: str) -> dict:
    folder = tempfile.mkdtemp(prefix="glance-")
    try:
        shutil.copy(moment["shot"], os.path.join(folder, "screen.png"))
        took = ask(READER, "The picture is screen.png, in this folder. Look at it once, then answer.", reader, folder, "Read")
        gaps = ask(JUDGE, f"WHAT WAS TRUE\n{moment['truth']}\n\nWHAT THE PERSON TOOK FROM IT\n{json.dumps(took, ensure_ascii=False)}", judge, folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {**moment, "reader": reader, "took": took, "gaps": gaps.get("gaps", gaps)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("moments"); ap.add_argument("--out", required=True)
    ap.add_argument("--reader", default="sonnet"); ap.add_argument("--judge", default="sonnet")
    a = ap.parse_args()
    with open(a.moments, encoding="utf-8") as f:
        moments = json.load(f)
    with cf.ThreadPoolExecutor(5) as pool:
        seen = list(pool.map(lambda m: look(m, a.reader, a.judge), moments))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, f"glance-{a.reader}.json"), "w", encoding="utf-8") as f:
        json.dump(seen, f, indent=1, ensure_ascii=False)
    for m in seen:
        print(f"\n== {m['moment']}")
        for g in m["gaps"] if isinstance(m["gaps"], list) else [m["gaps"]]:
            print("  -", g.get("weight"), "|", g.get("about"), "|", g.get("they_took"), "| cause:", g.get("cause"))
        print("  odd:", m["took"].get("odd"))
        print("  do:", m["took"].get("do_now"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
