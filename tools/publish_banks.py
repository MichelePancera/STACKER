"""
How the public copies of STACKER's banks on GitHub were made, from Forgejo's main (2026-12-01, PROJECT_LOG.md of
that day), with the written fault reports and two questions carrying scanned textbook pictures held back.

    python tools/publish_banks.py prepare [repo ...]   clone, trim, check, one fresh commit (in OUT)
    python tools/publish_banks.py push [repo ...]      create the repo (private) and push: a NEW repo only

A bank already on GitHub is never pushed over: its home is there now, people's questions arrive there, and every
installed copy updates by fast-forward only. Change it with ordinary commits on GitHub. Making a new one public is
done by hand, after looking at it.
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys

OUT = os.path.join(os.path.expanduser("~"), "stacker-publish")
OWNER = "IDEMSInternational"
FORGEJO = "https://git.idems.international/IDEMSInternational/"
BANKS = ["stats-gold", "stats-probability", "complex-numbers", "linear-algebra", "advanced-mathematics",
         "basic-maths", "calculus", "applied-mathematics"]
REPOS = ["STACKER-open-bank"] + [f"STACKER-bank-{b}" for b in BANKS]
# Questions left out of the public copy: they carry pictures scanned from textbooks. By repo, the question's path
# as its index has it.
HELD_BACK = {
    "STACKER-bank-applied-mathematics": [
        "STACK-for-Applied-Mathematics/Computing-the-integrate-of-the-faces-of-a-cube"],
    "STACKER-open-bank": [
        "Introductory-Mathematics/Week-10---Calculus-Concepts/PT-10-8-_Given-enclosed-area_-find-coeff-_quadratic"],
}
NOTES = re.compile(r"(?ms)^[#* ]*IMPLEMENTATION NOTES\b.*?(?=^[#* ]*KEYWORDS\b|\Z)")
QUALITY_PROSE = re.compile(r"(?m)^(QUALITY *[:|] *\d)\b.*$")


def long(path):
    return "\\\\?\\" + os.path.abspath(path)


def run(*args, cwd=None, check=True):
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL)
    if check and done.returncode:
        raise SystemExit(f"{' '.join(args)}\n{done.stdout}\n{done.stderr}")
    return done.stdout.strip()


def read(path):
    with open(long(path), encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with open(long(path), "w", encoding="utf-8", newline="") as f:
        f.write(text)


def remove_tree(path):
    def writable(function, p, _e):
        os.chmod(p, stat.S_IWRITE)
        function(p)
    if os.path.isdir(path):
        shutil.rmtree(long(path), onexc=writable)


def rows(path):
    return [json.loads(l) for l in read(path).splitlines() if l.strip()] if os.path.isfile(path) else []


def norm(text):
    return re.sub(r"\W+", " ", text.lower()).strip()


def trim_plan(text, community):
    if community:
        text = NOTES.sub("", text)
    return QUALITY_PROSE.sub(r"\1", text)


def readme(name, old):
    if name == "STACKER-open-bank":
        text = old.replace("Internal testing for now.", "").rstrip()
        return text + """

## Licence

CC BY-SA 4.0: each question's log (`<name>_logs.md`) names its source.

## Adding a question

In STACKER, make a question of your own bank a **community question**. STACKER sends it here as a pull request,
from a fork under your own GitHub account; it joins the bank when a maintainer accepts it. By sending a question
you agree to share it under CC BY-SA 4.0.

## Scores

`quality/review.jsonl` holds a rough score (1 to 5) made by an AI, which orders search results. It is not a review
of the question by a person.
"""
    text = old.replace("shared by its community", "from its community")
    start = text.find("- `quality/`")
    end = text.find("- `index/`")
    if start < 0 or end < 0:
        raise SystemExit(f"{name}: the README isn't the shape expected")
    text = text[:start] + ("- `quality/`: for each question a rough score (1 to 5, made by an AI) and whether the "
                           "automatic check passed,\n  which order search results. They are not a person's review.\n") + text[end:]
    return text.rstrip() + """

## Licence and credit

The questions come with **no stated licence**: their authors keep their rights, and nothing here grants permission to
reuse or redistribute them beyond what those authors allow. If you wrote one of these questions and want it removed,
credited differently or given a licence, open an issue on this repository.
"""


def prepare(name):
    folder = os.path.join(OUT, name)
    remove_tree(folder)
    run("git", "-c", "core.longpaths=true", "-c", "core.autocrlf=false", "clone", "--quiet", "--depth", "1", FORGEJO + name + ".git", folder)
    community = name != "STACKER-open-bank"
    quality = os.path.join(folder, "quality")
    reviews = rows(os.path.join(quality, "review.jsonl"))
    problems = [p for r in reviews for p in r.get("problems") or []]
    write(os.path.join(quality, "review.jsonl"), "".join(
        json.dumps({k: r[k] for k in ("path", "score", "by", "date") if k in r}, ensure_ascii=False) + "\n"
        for r in reviews))
    results = os.path.join(quality, "results.jsonl")
    if os.path.isfile(results):
        write(results, "".join(json.dumps({"path": r.get("path"), "failed": bool(r.get("failed"))},
                                          ensure_ascii=False) + "\n" for r in rows(results)))
    for entry in os.listdir(quality):
        if entry not in ("review.jsonl", "results.jsonl"):
            os.remove(os.path.join(quality, entry))
    tracked = run("git", "-c", "core.longpaths=true", "ls-files", "-z", cwd=folder).split("\0")
    for relative in tracked:
        if relative.endswith("_description.md"):
            path = os.path.join(folder, relative)
            old = read(path)
            new = trim_plan(old, community)
            if new != old:
                write(path, new.rstrip() + "\n")
    index = os.path.join(folder, "index", "plan_library.json")
    entries = json.loads(read(index))
    for e in entries:
        if e.get("plan"):
            e["plan"] = trim_plan(e["plan"], community).strip()
    write(index, json.dumps(entries, ensure_ascii=False, indent=1))
    readme_path = os.path.join(folder, "README.md")
    write(readme_path, readme(name, read(readme_path).replace("\r\n", "\n")))

    for held in HELD_BACK.get(name, []):
        if community:
            run("git", "-c", "core.longpaths=true", "rm", "-q", "-r", "--", f"top/{held}.xml", f"stacker/{held}",
                cwd=folder)
        else:
            run("git", "-c", "core.longpaths=true", "rm", "-q", "-r", "-f", "--", f"questions/{held}", cwd=folder)
        for file in ("index/plan_library.json", "index/examples_catalog.json"):
            path = os.path.join(folder, file)
            kept = [e for e in json.loads(read(path))
                    if e.get("path") != held and not str(e.get("id", "")).endswith(held)]
            write(path, json.dumps(kept, ensure_ascii=False, indent=1))
        for file in ("review.jsonl", "results.jsonl"):
            path = os.path.join(quality, file)
            if os.path.isfile(path):
                write(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows(path)
                                    if r.get("path") != held))

    # Check what is left.
    blobs, secrets = [], []
    for relative in tracked:
        path = os.path.join(folder, relative)
        if relative and os.path.isfile(long(path)):
            with open(long(path), encoding="utf-8", errors="replace") as f:
                text = f.read()
            blobs.append(norm(text))
            if re.search(r"ghp_[A-Za-z0-9]{30}|github_pat_\w{40}|sk-ant-\w|sk-or-v1-\w{20}|xai-[A-Za-z0-9]{40}", text):
                secrets.append(relative)
    everything = " | ".join(blobs)
    left = [p for p in problems if len(norm(p)) > 25 and norm(p) in everything]
    print(f"{name}: {len(entries)} questions, {len(reviews)} scores, fault reports {len(problems)}, "
          f"of them still findable word for word {len(left)}, secrets {secrets or 'none'}")
    for p in left[:4]:
        print("     left:", p[:150])

    remove_tree(os.path.join(folder, ".git"))
    login = run("gh", "api", "user", "--jq", '"\\(.id)+\\(.login)@users.noreply.github.com \\(.login)"').split()
    run("git", "init", "--quiet", "-b", "main", cwd=folder)
    for key, value in (("core.longpaths", "true"), ("core.autocrlf", "false"), ("user.email", login[0]),
                       ("user.name", login[1])):
        run("git", "config", key, value, cwd=folder)
    run("git", "add", "-A", cwd=folder)
    run("git", "commit", "--quiet", "-m", "The bank as STACKER reads it", cwd=folder)
    count = len(run("git", "ls-files", cwd=folder).splitlines())
    print(f"     committed {count} files (Forgejo had {len([t for t in tracked if t])})")


def push(name):
    folder = os.path.join(OUT, name)
    about = ("STACKER's open question bank: STACK questions with their plans (CC BY-SA 4.0)"
             if name == "STACKER-open-bank" else "A STACK question bank STACKER reads (licence not stated)")
    if not subprocess.run(["gh", "repo", "view", f"{OWNER}/{name}"], capture_output=True).returncode:
        raise SystemExit(f"{OWNER}/{name} is on GitHub already: its home is there, so nothing is pushed over it.")
    run("gh", "repo", "create", f"{OWNER}/{name}", "--private", "--description", about)
    run("git", "push", "--quiet", f"https://github.com/{OWNER}/{name}.git", "main", cwd=folder)
    print(name, "pushed", run("gh", "repo", "view", f"{OWNER}/{name}", "--json", "visibility", "--jq", ".visibility"))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    step = sys.argv[1]
    for repo in sys.argv[2:] or REPOS:
        (prepare if step == "prepare" else push)(repo)
        sys.stdout.flush()
