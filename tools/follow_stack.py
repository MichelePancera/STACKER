"""
What is new in STACK since we last looked, and what of it our code doesn't know
(2026-12-29; Michele: "check the latest updates and features of stack itself ...
this will keep on happening, we need to have a skill"). The mechanical half of
the skill `.claude/skills/follow-stack/`: it finds and lists; the skill says
what to do with each line.

WHAT IT READS: a clone of github.com/maths/moodle-qtype_stack (STACK_SOURCE_DIR
in .env, or --clone). It runs `git fetch` there and reads files with `git show`
and `git archive`; it never commits there, switches branch or changes a file.
Three places of STACK matter, and each answers one question:
- the newest release tag (`v4.15.0`): what people's Moodles can do now, so the
  names STACK forbids and the lists of input types, answer tests, blocks and
  XML elements are read there;
- `master`: STACK publishes its documentation and its files for AI authors from
  it, corrected between releases, so our copies come from there;
- `dev`: the next release. STACK's own change log (`agents/changelog.json`) is
  complete only there.

WHAT IT COMPARES WITH: docs/stack_upstream/PIN.json, "reviewed" (the commits
somebody last went through) and "docs" (the commit our documentation copy is
from), docs/stack_upstream/changelog.json (STACK's change log as last read),
and our own code's lists.

    python tools/follow_stack.py                # fetch, then the report (exit 3 when something is new)
    python tools/follow_stack.py --images       # also: are the Docker images of the newest release published?
    python tools/follow_stack.py --sync-docs    # bring reference/stack-docs/on-demand/ to master
    python tools/follow_stack.py --reviewed     # everything in the report is dealt with: move the pin

Other options considered: reading GitHub's API instead of a clone (its limit
without a token is 60 calls an hour, and the documentation alone is 170 files);
reading STACK's release notes as prose (the change log has the same entries with
an id, a version and a workaround; the notes stop at 4.15.0 on purpose).
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
PIN_PATH = _ROOT / "docs" / "stack_upstream" / "PIN.json"
CHANGELOG_COPY = _ROOT / "docs" / "stack_upstream" / "changelog.json"
DOCS_COPY = _ROOT / "reference" / "stack-docs" / "on-demand"
COMPOSE = _ROOT / "stack-api" / "docker-compose.yml"
NEW_EXIT = 3
MASTER, DEV = "origin/master", "origin/dev"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Which of STACK's pages we keep a copy of: what somebody writing or testing a question reads. Left out: installing
# and developing STACK, the pages for students, and CAS/Library (generated lists of functions, ~20 index pages).
_DOC_FOLDERS = ("Authoring/", "CAS/", "Specialist_tools/", "Topics/")
_DOC_PAGES = {"Moodle/Import_Export.md", "STACK_question_admin/Testing.md", "STACK_question_admin/Authoring_workflow.md",
              "STACK_question_admin/Bulk_testing.md", "STACK_question_admin/Deploying.md",
              "STACK_question_admin/Deploying_matched_variants.md", "STACK_question_admin/Deploying_systematically.md",
              "STACK_question_admin/Fixing_broken_questions.md", "STACK_question_admin/Future_proof.md"}
_NOT_COPIED = ("CAS/Library/",)
# Kept under another name: the six Units tests have a family page like the other answer tests (2026-10-19), and
# agents/reference_rules.py finds a page's sheet by its path.
_KEPT_AT = {"Topics/Units.md": "Authoring/Answer_Tests/Units.md"}
# Ours, in the same folder: written by tools/answer_test_brief.py from STACK's test cases.
_GENERATED = "Authoring/Answer_Tests/Cases/"


# --- Reading the clone ---------------------------------------------------------------

def git(clone, *args, binary: bool = False):
    """What a git command in STACK's clone prints; RuntimeError with git's own words when it fails."""
    done = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, creationflags=_NO_WINDOW)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout if binary else done.stdout.decode("utf-8", "replace")


@contextlib.contextmanager
def files_at(clone, ref: str, paths: list):
    """A temporary folder with `paths` as they are at `ref`: the clone's own files aren't touched."""
    data = git(clone, "archive", "--format=tar", ref, *paths, binary=True)
    with tempfile.TemporaryDirectory(prefix="stack-") as folder:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(folder, filter="data")
        yield Path(folder)


def text_at(clone, ref: str, path: str) -> str:
    """One file at `ref`, "" when it isn't there."""
    try:
        return git(clone, "show", f"{ref}:{path}")
    except RuntimeError:
        return ""


def _version_key(tag: str) -> tuple:
    """'v4.15.0' -> (4, 15, 0); () for a tag that isn't a release."""
    return tuple(int(n) for n in tag[1:].split(".")) if re.fullmatch(r"v\d+\.\d+(\.\d+)*", tag) else ()


def newest_release(clone) -> str:
    """The newest release's tag, by its number and not by its date (v4.9 comes before v4.15)."""
    tags = [tag for tag in git(clone, "tag").split() if _version_key(tag)]
    return max(tags, key=_version_key)


def plugin_version(clone, ref: str) -> str:
    """STACK's own number at `ref` ("2026111800"), what a question's <stackversion> and the Docker tags use."""
    found = re.search(r"\$plugin->version\s*=\s*(\d+)", text_at(clone, ref, "version.php"))
    return found.group(1) if found else ""


# --- What STACK offers an author ------------------------------------------------------

def surface(root: Path) -> dict:
    """
    {what: set of names} read from STACK's source under `root`: the input types,
    their extra options, the answer tests, the CASText blocks, the XML elements a
    question's export writes, and the STACK-API's routes.
    """
    def read(path: str) -> str:
        file = root / path
        return file.read_text(encoding="utf-8", errors="replace") if file.exists() else ""

    inputs = sorted((root / "stack" / "input").glob("*/*.class.php"))
    options = set()
    for file in inputs:
        block = re.search(r"\$extraoptions = \[(.*?)\];", file.read_text(encoding="utf-8", errors="replace"), re.S)
        options |= set(re.findall(r"^\s*'(\w+)'\s*=>", block.group(1), re.M)) if block else set()
    tests = re.search(r"\$types = \[(.*?)\];", read("stack/answertest/controller.class.php"), re.S)
    export = re.search(r"function export_to_xml.*?\n    }", read("questiontype.php"), re.S)
    return {
        "input type": {file.parent.name for file in inputs},
        "input option": options,
        "answer test": set(re.findall(r"'(\w+)'\s*=>", tests.group(1))) if tests else set(),
        "question block": {f.name.split(".")[0] for f in (root / "stack/cas/castext2/blocks").glob("*.block.php")},
        "XML element": set(re.findall(r"<([a-z]\w*)[ >{]", export.group(0))) if export else set(),
        "STACK-API route": set(re.findall(r"\$app->(?:post|get)\('(/[\w-]+)'", read("api/public/index.php"))),
    }


_SURFACE_PATHS = ["stack/input", "stack/answertest", "stack/cas/castext2/blocks", "questiontype.php", "api/public"]


def surface_changes(before: dict, after: dict) -> list:
    """One line for each kind whose names changed."""
    lines = []
    for kind in after:
        for sign, names in (("new", after[kind] - before.get(kind, set())), ("gone", before.get(kind, set()) - after[kind])):
            if names:
                lines.append(f"{kind}, {sign}: {', '.join(sorted(names))}")
    return lines


def unknown_to_us(found: dict) -> list:
    """What STACK has and our own lists don't: the Edit page's input types, and the answer tests' table."""
    from agents.answer_tests import ANSWER_TEST_TABLE
    from agents.keyed_form import INPUT_CHOICES
    ours = {"input type": {value for value, _label in INPUT_CHOICES["TYPE"]}, "answer test": set(ANSWER_TEST_TABLE)}
    return [f"{kind} our code doesn't list: {', '.join(sorted(found[kind] - names))}"
            for kind, names in ours.items() if found[kind] - names]


# --- STACK's change log ----------------------------------------------------------------

def changelog_news(before: dict, after: dict) -> list:
    """The entries that are new, or whose version moved (a change on dev is released), since `before`."""
    seen = {entry["id"]: entry.get("version", "") for entry in before.get("changes", [])}
    return [entry for entry in after.get("changes", []) if seen.get(entry["id"], None) != entry.get("version", "")]


def entry_line(entry: dict) -> str:
    """`[feature, 2026111800] sqrtdenest-teacher: ...` with the first sentence of what it says."""
    first = re.split(r"(?<=[a-z`)\"])\.\s", " ".join(entry.get("description", "").split()), maxsplit=1)[0]
    return f"[{entry.get('type', '?')}, {entry.get('version') or 'not made yet'}] {entry['id']}: {first[:220]}"


# --- The copy of STACK's documentation ----------------------------------------------------

def is_copied(page: str) -> bool:
    """Whether we keep a copy of this page of doc/en/."""
    return page.endswith(".md") and not page.startswith(_NOT_COPIED) and (page.startswith(_DOC_FOLDERS) or page in _DOC_PAGES)


def our_docs(folder: Path = None) -> dict:
    """{page: text} of our copy, the pages we generate left out."""
    folder = folder or DOCS_COPY
    pages = {file.relative_to(folder).as_posix(): file for file in folder.rglob("*.md")}
    return {page: _plain(file.read_bytes()) for page, file in pages.items() if not page.startswith(_GENERATED)}


def their_docs(clone, ref: str = MASTER) -> dict:
    """{page: text} of the pages of doc/en/ we copy, at `ref`, under the name our copy has."""
    with files_at(clone, ref, ["doc/en"]) as root:
        pages = {file.relative_to(root / "doc" / "en").as_posix(): file for file in (root / "doc" / "en").rglob("*.md")}
        return {_KEPT_AT.get(page, page): _plain(file.read_bytes()) for page, file in pages.items() if is_copied(page)}


def _plain(data: bytes) -> str:
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def docs_changes(ours: dict, theirs: dict) -> dict:
    """{"changed", "added", "removed"}: the pages of each kind, sorted."""
    return {"changed": sorted(page for page in ours if page in theirs and ours[page] != theirs[page]),
            "added": sorted(set(theirs) - set(ours)), "removed": sorted(set(ours) - set(theirs))}


def sync_docs(clone, folder: Path = None) -> dict:
    """Bring our copy to master: what changed, as docs_changes says it."""
    folder = folder or DOCS_COPY
    theirs = their_docs(clone)
    changes = docs_changes(our_docs(folder), theirs)
    for page in changes["changed"] + changes["added"]:
        (folder / page).parent.mkdir(parents=True, exist_ok=True)
        (folder / page).write_text(theirs[page], encoding="utf-8", newline="\n")
    for page in changes["removed"]:
        (folder / page).unlink()
    return changes


# --- The pin ---------------------------------------------------------------------------------

def read_pin() -> dict:
    return json.loads(PIN_PATH.read_text(encoding="utf-8"))


def write_pin(**parts) -> None:
    """PIN.json with these parts replaced; the rest (tools/fetch_stack_ai_rules.py's) stays."""
    PIN_PATH.write_text(json.dumps({**read_pin(), **parts}, indent=2) + "\n", encoding="utf-8", newline="\n")


def mark_reviewed(clone) -> dict:
    """Everything up to now has been gone through: the pin and our copy of STACK's change log move here."""
    release = newest_release(clone)
    reviewed = {"release": release, "version": plugin_version(clone, release),
                "master": git(clone, "rev-parse", MASTER).strip(), "dev": git(clone, "rev-parse", DEV).strip(),
                "date": datetime.date.today().isoformat()}
    CHANGELOG_COPY.write_text(text_at(clone, DEV, "agents/changelog.json"), encoding="utf-8", newline="\n")
    write_pin(reviewed=reviewed)
    return reviewed


# --- The report ---------------------------------------------------------------------------------

def running_version(compose_text: str) -> str:
    """The STACK version stack-api/docker-compose.yml runs, "" when it can't be read."""
    found = re.search(r"STACK_API_IMAGE:\s*\S+:(\d{10})", compose_text)
    return found.group(1) if found else ""


def image_exists(repository: str, tag: str) -> bool:
    """Whether Docker Hub has this image."""
    request = urllib.request.Request(f"https://hub.docker.com/v2/repositories/{repository}/tags/{tag}",
                                     headers={"User-Agent": "follow-stack"})
    try:
        with urllib.request.urlopen(request, timeout=30):
            return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def _listed(pages: list, most: int = 25) -> str:
    more = f" and {len(pages) - most} more" if len(pages) > most else ""
    return ", ".join(pages[:most]) + more


def report(clone, images: bool = False) -> tuple:
    """(lines, whether anything is new): what the skill goes through, one section a question."""
    from agents.bank_settings import STACK_RELEASES
    from tools import fetch_stack_ai_rules, stack_forbidden_names

    pin = read_pin()
    reviewed = pin["reviewed"]
    release = newest_release(clone)
    version = plugin_version(clone, release)
    lines, new = [f"# STACK {release} ({version}); last gone through: {reviewed['release']}, {reviewed['date']}"], False

    def section(title: str, found: list, nothing: str) -> None:
        nonlocal new
        new = new or bool(found)
        lines.append(f"\n## {title}")
        lines.extend([f"- {line}" for line in found] or [nothing])

    found = []
    if release != reviewed["release"]:
        found.append(f"{release} is out: read its section of doc/en/Developer/Development_history.md.")
    if version not in dict(map(reversed, STACK_RELEASES)):
        found.append(f"agents/bank_settings.py's STACK_RELEASES misses (\"{release[1:]}\", \"{version}\").")
    section("Release", found, "The newest release is the one last gone through.")
    running = running_version(COMPOSE.read_text(encoding="utf-8"))
    if running and running != version:   # said each time, but not "new": moving the image is a decision
        lines.append(f"(Our STACK-API is {running}, an older one: see docs/stack_upstream/issues_to_file.md.)")
    if images:
        for repository in ("stackmaths/stackapi", "mathinstitut/goemaxima"):
            there = image_exists(repository, f"{version}-latest")
            lines.append(f"Docker Hub {'has' if there else 'does NOT have'} {repository}:{version}-latest.")

    before = json.loads(CHANGELOG_COPY.read_text(encoding="utf-8")) if CHANGELOG_COPY.exists() else {}
    after = json.loads(text_at(clone, DEV, "agents/changelog.json") or "{}")
    section("STACK's change log (\"master\" and \"dev\" are not released yet)",
            [entry_line(entry) for entry in changelog_news(before, after)], "Nothing new.")

    with files_at(clone, reviewed["release"], _SURFACE_PATHS) as root:
        old = surface(root)
    with files_at(clone, release, _SURFACE_PATHS) as root:
        now = surface(root)
    with files_at(clone, DEV, _SURFACE_PATHS) as root:
        coming = surface(root)
    section("What an author can use", surface_changes(old, now) + unknown_to_us(now), "Nothing our code doesn't know.")
    lines.extend(f"(Coming, on dev: {line}.)" for line in surface_changes(now, coming))

    with files_at(clone, release, ["version.php", "stack/cas/security-map.json", "stack/maxima"]) as root:
        differences = stack_forbidden_names.differences(root)
    section("Names STACK forbids, lets students type, or defines",
            [f"{len(differences)} differ from agents/stack_forbidden_names.py, such as: {differences[0]} "
             f"To take them: python tools/stack_forbidden_names.py --write --ref {release}"] if differences else [],
            "Our copy matches the release.")

    changes = docs_changes(our_docs(), their_docs(clone))
    section(f"Documentation (our copy is from {pin['docs']['commit'][:10]}, {pin['docs']['date']})",
            [f"{kind}, {len(pages)}: {_listed(pages)}" for kind, pages in changes.items() if pages]
            + (["To take them: python tools/follow_stack.py --sync-docs"] if any(changes.values()) else []),
            "Our copy matches master.")

    found = []
    for path, entry in pin["files"].items():
        data = text_at(clone, MASTER, path)
        if fetch_stack_ai_rules.sha256(data.encode("utf-8")) != entry["sha256"]:
            found.append(f"{path} changed" if data else f"{path} is gone")
    theirs = set(git(clone, "ls-tree", "--name-only", MASTER, "agents/").split())
    found += [f"{path} is new" for path in sorted(theirs - set(pin["files"]) - {"agents/changelog.json"})]
    if found:
        found.append("To take them: python tools/fetch_stack_ai_rules.py --ref master (a new file: name it in FILES there)")
    section("STACK's files for AI authors", found, "Our copies match master.")
    return lines, new


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="What is new in STACK since we last looked.")
    parser.add_argument("--clone", help="a clone of github.com/maths/moodle-qtype_stack (default: STACK_SOURCE_DIR)")
    parser.add_argument("--no-fetch", action="store_true", help="use the clone as it is, without asking GitHub")
    parser.add_argument("--images", action="store_true", help="also ask Docker Hub for the newest release's images")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--sync-docs", action="store_true", help="bring our copy of the documentation to master")
    action.add_argument("--reviewed", action="store_true", help="the report has been dealt with: move the pin")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    from dotenv import load_dotenv
    load_dotenv(_ROOT / ".env")
    clone = args.clone or os.environ.get("STACK_SOURCE_DIR")
    if not clone or not Path(clone).is_dir():
        sys.exit("Say where STACK's source is: --clone, or STACK_SOURCE_DIR in .env. To make a clone:\n"
                 "    git clone --filter=blob:none https://github.com/maths/moodle-qtype_stack.git")
    if not args.no_fetch:
        git(clone, "fetch", "--tags", "--quiet", "origin")
    if args.sync_docs:
        changes = sync_docs(clone)
        write_pin(docs={"ref": "master", "commit": git(clone, "rev-parse", MASTER).strip(),
                        "date": datetime.date.today().isoformat()})
        print("\n".join(f"{kind}, {len(pages)}: {_listed(pages, 60)}" for kind, pages in changes.items()))
        print("Read the diff: a page our sheets or code name may have moved (tests/test_reference_rules.py says).")
        return 0
    if args.reviewed:
        print(f"Gone through up to {mark_reviewed(clone)}. Commit docs/stack_upstream/.")
        return 0
    lines, new = report(clone, images=args.images)
    print("\n".join(lines))
    return NEW_EXIT if new else 0


if __name__ == "__main__":
    sys.path.insert(0, str(_ROOT))
    sys.exit(main())
