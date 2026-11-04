"""Build src/banks.js: the real banks from question_banks.json, for the mockup's bank switcher.

For every configured bank (agents/question_banks.py), every question's title,
idnumber, tags, category, languages and version history (git log of its folder),
and one variant rendered on the STACK-API (local, free, no AI) so its preview
is STACK's own. Nothing is marked: these questions have no measured grades.

    python docs/webapp/mockup/tools/extract_banks.py   (needs the STACK-API up)

Reads the banks' local clones only; changes nothing in them.
"""
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

from agents.question_banks import list_known_banks  # noqa: E402
from extract_samples import API, keep_lang, post, with_seed  # noqa: E402
import requests  # noqa: E402



def question_description(xml):
    """The question's <questiondescription> as plain text ("" when it has none or it is empty)."""
    m = re.search(r"<questiondescription[^>]*>\s*<text>(.*?)</text>", xml, re.S)
    if not m:
        return ""
    text = re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()

def inline_plots(text: str, assets: dict) -> str:
    """STACK's plots live on its server (/plots/<file>); embed each one so the page needs no server."""
    for name, file in (assets or {}).items():
        data = requests.get(f"{API}/plots/{file}", timeout=60).content
        mime = "image/svg+xml" if file.endswith(".svg") else "image/png"
        text = text.replace(name, f"data:{mime};base64,{base64.b64encode(data).decode()}")
    return text

OUT = Path(__file__).resolve().parent.parent / "src" / "banks.js"
LANG = re.compile(r"\[\[\s*lang\s+code\s*=\s*['\"]([^'\"]+)['\"]")


def git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8").stdout.strip()


def question_files(root: Path) -> list:
    """Native layout: questions/<category...>/<name>/<name>.xml."""
    base = root / "questions"
    return sorted(p for p in base.rglob("*.xml") if p.stem == p.parent.name)


def main() -> None:
    banks = []
    for b_index, bank in enumerate(list_known_banks()):
        root = Path(bank.path)
        if bank.layout != "native" or not (root / "questions").is_dir():
            print(f"skip {bank.name}: layout {bank.layout}")
            continue
        remote = git(root, "remote", "get-url", "origin").removesuffix(".git").split("github.com/")[-1]
        entry = {"id": f"b{b_index}", "name": bank.name, "repo": remote, "questions": []}
        for q_index, path in enumerate(question_files(root)):
            xml = path.read_text(encoding="utf-8")
            title = re.search(r"<name>\s*<text>(.*?)</text>", xml, re.S)
            idn = re.search(r"<idnumber>(.*?)</idnumber>", xml)
            tags = [t.strip() for t in re.findall(r"<tag>\s*<text>(.*?)</text>", xml, re.S) if t.strip()]
            seeds = re.findall(r"<deployedseed>(\d+)</deployedseed>", xml)
            langs = []
            for codes in LANG.findall(xml):
                for c in codes.split(","):
                    c = c.strip()
                    if c and c != "other" and c not in langs:
                        langs.append(c)
            rel = path.parent.relative_to(root / "questions")
            category = " / ".join(rel.parts[:-1]) or "(no category)"
            log = git(root, "log", "--format=%ad", "--date=format:%d %b", "--", str(path.parent.relative_to(root))).splitlines()
            seed = int(seeds[0]) if seeds else 1
            lang = "en" if "en" in langs or not langs else langs[0]
            reply = post("render", {"questionDefinition": with_seed(keep_lang(xml, lang), seed), "seed": seed, "answers": {}, "renderInputs": "", "readOnly": False})
            q = {
                "id": f"b{b_index}q{q_index}", "title": (title.group(1).strip() if title else path.stem), "idn": idn.group(1).strip() if idn else "",
                "tags": tags, "cat": category, "langs": " · ".join(langs) or "en", "v": len(log) or 1, "date": log[0] if log else "", "seed": seed,
                "path": str(path.relative_to(root)).replace("\\", "/"),
                "penalty": (re.search(r"<penalty>(.*?)</penalty>", xml) or [None, "not stated (0.1)"])[1],
                # STACK's teacher-only "Question description" (plan §3.5's description), as plain text.
                "description": question_description(xml),
            }
            if "message" in reply:
                q["error"] = reply["message"]
            else:
                assets = reply.get("questionassets") or {}
                if assets:  # swap every plot name for the plot itself, in the text and in the options
                    for key in ("questionrender", "questionsamplesolutiontext"):
                        reply[key] = inline_plots(reply.get(key, ""), assets)
                    for d in (reply.get("questioninputs") or {}).values():
                        opts = (d.get("configuration") or {}).get("options")
                        if isinstance(opts, dict):
                            d["configuration"]["options"] = {k: inline_plots(v, assets) for k, v in opts.items()}
                q["render"] = {lang: {"html": reply.get("questionrender", "").strip(), "solution": reply.get("questionsamplesolutiontext", "").strip(),
                                      "note": reply.get("questionnote", ""),
                                      "inputs": {n: {"sample": d.get("samplesolution"), "options": (d.get("configuration") or {}).get("options") or None}
                                                 for n, d in (reply.get("questioninputs") or {}).items()}}}
            entry["questions"].append(q)
        bad = [q["title"] for q in entry["questions"] if "error" in q]
        print(f"{bank.name}: {len(entry['questions'])} questions, {len(bad)} don't render{': ' + '; '.join(bad[:5]) if bad else ''}")
        banks.append(entry)
    header = ("/* GENERATED by tools/extract_banks.py from the banks in question_banks.json and the local STACK-API.\n"
              "   Do not edit by hand: re-run the script. Titles, categories, versions and renders are real; nothing is marked. */\n")
    OUT.write_text(header + "MK.realBanks = " + json.dumps(banks, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
