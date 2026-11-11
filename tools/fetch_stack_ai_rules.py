"""
STACK's own rules for AI authors, copied from STACK's repo at a pinned version
(issue #49; Michele, 2026-11-11: "directly fetch from the stack GitHub file and
use whatever is there ... at least once per release").

WHAT STACK PUBLISHES. maths/moodle-qtype_stack, folder agents/ (merged into
STACK's dev branch on 2026-11-09, upstream issue #1925):
- stack_essentials.md: what every question must have, and how to test it;
- stack_question_review.md: a review of the maths, the feedback and what the
  student sees;
- stack_api.md: running the STACK-API and reading its replies.

WHERE THE COPIES GO.
- The first two on the cheat-sheets' shelf, reference/stack-docs/cheat-sheets/
  AI_authors/, each with its row in that shelf's MANIFEST.md (ours, not
  STACK's). There the docs desk finds them for the Author (agents/docs_reader.py:
  the finder reads the manifest, a reader quotes one part of one page, cut at
  its headings), the Planner sees them among the sheet names, and a person can
  change or switch them off like any page (agents/reference_files.py).
  Read in parts when needed, not pasted into every call: stack_essentials.md
  is ~38 KB, and most of it is how to write the XML, which our build writes
  from the Author's fields.
- stack_api.md in docs/stack_upstream/, for us: our code calls the STACK-API,
  the agents don't.
- docs/stack_upstream/PIN.json: the version copied (the tag, or a dev commit
  while no release holds the files), the commit, the date, each file's SHA-256.
  tests/test_stack_ai_rules.py fails when a copy no longer matches its pin, so
  a copy is changed only by running this script.

USE.
    python tools/fetch_stack_ai_rules.py --ref v4.15.0     # copy that version, update the pin
    python tools/fetch_stack_ai_rules.py --check           # newer than the pin? (exit 3 if so)

--check looks at the newest release tag holding the files, or at dev while
none does, and says which files changed. The weekly job on the GitHub mirror
(.github/workflows/stack-ai-rules.yml) runs it and opens an issue there when
something changed. Updating stays a person's step: run --ref, read the diff,
commit, and see whether any new rule belongs in code (CLAUDE.md: "a rule the
code can check goes in the code").

No token needed: the repo is public. GITHUB_TOKEN, when set, is sent to raise
GitHub's rate limit.
"""

import argparse
import datetime
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

REPO = "maths/moodle-qtype_stack"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_DIR = os.path.join(_ROOT, "reference", "stack-docs", "cheat-sheets", "AI_authors")
OUR_DIR = os.path.join(_ROOT, "docs", "stack_upstream")
PIN_PATH = os.path.join(OUR_DIR, "PIN.json")
# Each upstream file, and where its copy lives.
FILES = {
    "agents/stack_essentials.md": os.path.join(AGENT_DIR, "stack_essentials.md"),
    "agents/stack_question_review.md": os.path.join(AGENT_DIR, "stack_question_review.md"),
    "agents/stack_api.md": os.path.join(OUR_DIR, "stack_api.md"),
}
CHANGED_EXIT = 3


def _get(url: str, raw: bool = False):
    headers = {"User-Agent": "stack-ai-rules-fetch", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        body = response.read()
    return body if raw else json.loads(body)


def commit_of(ref: str) -> str:
    """The full commit a tag, branch or short commit names."""
    return _get(f"https://api.github.com/repos/{REPO}/commits/{ref}")["sha"]


def fetch(commit: str) -> dict:
    """{upstream path: bytes} at that commit; raises when a file is missing there."""
    return {path: _get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}", raw=True) for path in FILES}


def sha256(data: bytes) -> str:
    """The file's hash, line endings ignored: git on Windows may check a copy out with CRLF."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def read_pin() -> dict:
    with open(PIN_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _version(tag: str) -> tuple:
    """'v4.15.0' -> (4, 15, 0); () for a tag that isn't a release number."""
    parts = tag.lstrip("v").split(".")
    return tuple(int(part) for part in parts) if all(part.isdigit() for part in parts) and len(parts) >= 2 else ()


def newest_target() -> tuple:
    """(ref, commit) to compare with: the newest release tag holding the files, else dev."""
    # Newest first by version number, not by the order GitHub lists them in (v4.9 must not come before v4.15).
    tags = [t for t in _get(f"https://api.github.com/repos/{REPO}/tags?per_page=100") if _version(t["name"])]
    for tag in sorted(tags, key=lambda t: _version(t["name"]), reverse=True)[:10]:
        try:
            _get(f"https://api.github.com/repos/{REPO}/contents/agents/stack_essentials.md?ref={tag['name']}")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise
        return tag["name"], tag["commit"]["sha"]
    return "dev", commit_of("dev")


def write_copies(ref: str) -> dict:
    commit = commit_of(ref)
    files = fetch(commit)
    for path, data in files.items():
        os.makedirs(os.path.dirname(FILES[path]), exist_ok=True)
        with open(FILES[path], "wb") as handle:
            handle.write(data)
    pin = {
        "repo": REPO,
        "ref": ref,
        "commit": commit,
        "fetched": datetime.date.today().isoformat(),
        "files": {path: {"copy": os.path.relpath(FILES[path], _ROOT).replace(os.sep, "/"), "sha256": sha256(data)}
                  for path, data in files.items()},
    }
    with open(PIN_PATH, "w", encoding="utf-8") as handle:
        json.dump(pin, handle, indent=2)
        handle.write("\n")
    return pin


def check() -> int:
    pin = read_pin()
    ref, commit = newest_target()
    if commit == pin["commit"]:
        print(f"Up to date: the pin is {pin['ref']} ({commit[:8]}), the newest is {ref}.")
        return 0
    changed = [path for path, data in fetch(commit).items() if sha256(data) != pin["files"][path]["sha256"]]
    if not changed:
        print(f"The newest is {ref} ({commit[:8]}); the files are the same as the pin's ({pin['ref']}).")
        return 0
    print(f"STACK's rules for AI authors changed: the pin is {pin['ref']} ({pin['commit'][:8]}), "
          f"the newest is {ref} ({commit[:8]}).")
    for path in changed:
        print(f"- {path}: https://github.com/{REPO}/compare/{pin['commit'][:12]}...{commit[:12]}")
    print(f"To take it: python tools/fetch_stack_ai_rules.py --ref {ref if ref != 'dev' else commit[:12]}")
    return CHANGED_EXIT


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy STACK's rules for AI authors at a pinned version.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ref", help="a tag (v4.15.0), a branch or a commit to copy")
    group.add_argument("--check", action="store_true", help=f"compare the pin with STACK's newest (exit {CHANGED_EXIT} if changed)")
    args = parser.parse_args()
    if args.check:
        sys.exit(check())
    pin = write_copies(args.ref)
    print(f"Copied {len(pin['files'])} files at {pin['ref']} ({pin['commit'][:8]}). Read the diff before committing.")


if __name__ == "__main__":
    main()
