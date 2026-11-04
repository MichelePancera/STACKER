"""
Freeze the only labelled retrieval data this project has, before it disappears.

WHY THIS EXISTS
---------------
Every pipeline run appends to a question's `<name>_logs.md` file inside its
question bank. Buried in those entries is something we never designed but
badly need: for each real question, the list of reference documents an agent
actually ASKED FOR while working on it. That is a labelled dataset —
(question, documents that turned out to be wanted) — and it is the only
ground truth we have for answering "did a change to retrieval make things
better or worse?".

It is also about to vanish. The `_logs.md` mechanism is on the way out (the
web-app direction stops relying on per-question log files), and the data
cannot be reconstructed afterwards: it is a record of what agents chose in
runs that already happened and would cost real money to repeat. So this
script copies it out of the banks and into this repo, where it is versioned
and safe.

WHAT IT COLLECTS
----------------
Not just the checked-out files. A bank keeps a branch per authoring session,
and some sessions were never merged to `main` — surveyed on 2026-07-29, the
working trees held 34 log files while the branches together held 42, and two
questions had a LONGER (more complete) log on a side branch than on `main`.
So for every log file seen anywhere in a bank, this takes the largest version
across all local branches, and records which branch it came from.

Each question contributes two things, and both are needed:
  - the log      -> what was fetched (the label)
  - the .xml     -> what the question actually is (the input)
A fetch list with no question attached is unusable for evaluation.

WHAT IT WRITES  (all under archive/evaluation/retrieval/snapshot/)
----------------------------------------------------------
  logs/<bank>/<question>_logs.md   verbatim copies, nothing parsed away
  questions/<bank>/<question>.xml  the question each log belongs to
  fetches.csv                      one row per fetch event, for analysis
  index.csv                        one row per question: where it came from

The raw copies matter as much as the parsed CSV: a CSV only answers the
questions we thought to ask today, while the raw logs still answer the ones
we think of next month.

This script only reads from the banks. It never writes to them.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_DEFAULT_BANKS_FILE = os.path.join(_PROJECT_ROOT, "question_banks.json")
_DEFAULT_OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshot")


# ---------------------------------------------------------------- git helpers

def _git(repo_path: str, *args: str) -> str:
    """Run a read-only git command in `repo_path` and return its stdout."""
    result = subprocess.run(
        ["git", "-C", repo_path, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo_path}:\n{result.stderr}")
    return result.stdout


def _local_branches(repo_path: str) -> list[str]:
    return [b for b in _git(repo_path, "for-each-ref", "--format=%(refname:short)", "refs/heads").split("\n") if b]


def _read_blob(repo_path: str, branch: str, file_path: str) -> str | None:
    """Read one file's content as it exists on `branch`, or None if absent there."""
    try:
        return _git(repo_path, "show", f"{branch}:{file_path}")
    except RuntimeError:
        return None


def _richest_log_versions(repo_path: str) -> dict[str, tuple[str, int]]:
    """
    Find every `*_logs.md` anywhere in the repo's local branches, and for each
    one pick the branch holding the LARGEST version.

    Largest = most complete: these files are append-only within a run, so a
    bigger file is a longer history, never a different one. Returns
    {file path in repo: (branch to take it from, size in bytes)}.
    """
    best: dict[str, tuple[str, int]] = {}
    for branch in _local_branches(repo_path):
        # `-l` adds the blob size to each line: "<mode> blob <sha> <size>\t<path>"
        for line in _git(repo_path, "ls-tree", "-r", "-l", branch).split("\n"):
            if "_logs.md" not in line:
                continue
            meta, _tab, path = line.partition("\t")
            path = path.strip()
            if not path.endswith("_logs.md"):
                continue
            size = int(meta.split()[3])
            if path not in best or size > best[path][1]:
                best[path] = (branch, size)
    return best


# ------------------------------------------------------------- log parsing

# An entry header looks like:  "## Entry 4 — reviewer-self-fix · attempt 1/3 (2026-07-17T16:01:21)"
_ENTRY_HEADER = re.compile(r"^##\s+Entry\s+(\d+)\s+[—-]\s+(.*?)\s*\((\d{4}-\d\d-\d\dT[\d:]+)\)\s*$")

# The two list headings we care about inside an entry.
_FETCHED_HEADING = "**Reference files fetched:**"
_RECOMMENDED_HEADING = "**Reference files recommended by Planner:**"

_BULLET = re.compile(r"^-\s+(.*?)\s*$")


def _parse_entries(log_text: str) -> list[dict]:
    """
    Pull the structured part out of one `_logs.md`: for each entry, who wrote
    it, when, which reference files they FETCHED (an agent actively asked for
    it) and which Planner merely RECOMMENDED (a guess, nobody opened it).

    Those two lists are deliberately kept apart. A fetch is evidence of a real
    need; a recommendation is evidence of what a model predicted the need
    would be. Mixing them would quietly contaminate the ground truth with
    model output.

    Everything else in the entry (the free-text body) is left alone — the
    verbatim copy of the file keeps it.
    """
    entries: list[dict] = []
    current: dict | None = None
    collecting: str | None = None  # "fetched", "recommended", or None

    for raw_line in log_text.split("\n"):
        line = raw_line.strip()

        header = _ENTRY_HEADER.match(line)
        if header:
            number, role, timestamp = header.groups()
            # "author · attempt 2/3" -> role "author", detail "attempt 2/3"
            role_name, _sep, detail = role.partition("·")
            current = {
                "entry": int(number),
                "role": role_name.strip(),
                "detail": detail.strip(),
                "timestamp": timestamp,
                "fetched": [],
                "recommended": [],
            }
            entries.append(current)
            collecting = None
            continue

        if current is None:
            continue

        if line == _FETCHED_HEADING:
            collecting = "fetched"
            continue
        if line == _RECOMMENDED_HEADING:
            collecting = "recommended"
            continue

        if collecting:
            bullet = _BULLET.match(line)
            if bullet:
                value = bullet.group(1)
                if value != "(none)":
                    current[collecting].append(value)
                continue
            if line:
                # Any other non-empty line ends the list (e.g. the ```text body).
                collecting = None

    return entries


# --------------------------------------------------------------- collection

def _slug(text: str) -> str:
    """Make a name safe to use as a folder/file name on any platform."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")


# Longest question_id we will write to disk. WHY A LIMIT: the Linear Algebra
# bank came from a Moodle export, so its questions live in folders with names
# like "questions-STACK TEST -- ALGEBRA LINEARE-Ax=0 admits non trivial
# solutions-20260720-0940-U3.08" — and the file inside repeats that same name.
# Concatenated, that blows past Windows' 260-character path limit. So we
# shorten and append a hash of the FULL original path, which keeps every id
# unique and still traceable: index.csv records the untouched source_path.
_MAX_ID_LENGTH = 70


def _question_id(log_path: str) -> str:
    """
    Turn a log's path inside a bank into a short, unique, filename-safe id.

    The question's identity is its containing folder ("questions/algebra/
    absolute_value_equation/absolute_value_equation_logs.md" -> the question
    is "algebra/absolute_value_equation"), so that is what we name it after.
    """
    relative = log_path[len("questions/"):] if log_path.startswith("questions/") else log_path
    folder = os.path.dirname(relative) or relative[: -len("_logs.md")]
    identifier = _slug(folder)
    if len(identifier) > _MAX_ID_LENGTH:
        digest = hashlib.sha1(log_path.encode("utf-8")).hexdigest()[:8]
        identifier = f"{identifier[:_MAX_ID_LENGTH]}_{digest}"
    return identifier


def collect(banks_file: str, output_dir: str) -> dict:
    with open(banks_file, "r", encoding="utf-8") as f:
        banks = json.load(f)

    os.makedirs(output_dir, exist_ok=True)
    fetch_rows: list[dict] = []
    index_rows: list[dict] = []
    missing_xml: list[str] = []

    for bank in banks:
        bank_name, bank_path = bank["name"], bank["path"]
        if not os.path.isdir(os.path.join(bank_path, ".git")):
            print(f"  ! skipping '{bank_name}': not a git repo at {bank_path}")
            continue
        bank_slug = _slug(bank_name)
        print(f"  {bank_name}")

        for log_path, (branch, size) in sorted(_richest_log_versions(bank_path).items()):
            log_text = _read_blob(bank_path, branch, log_path)
            if log_text is None:
                continue

            # The question's XML sits next to its log: ".../foo/foo_logs.md" -> ".../foo/foo.xml"
            xml_path = log_path[: -len("_logs.md")] + ".xml"
            xml_text = _read_blob(bank_path, branch, xml_path)
            if xml_text is None:
                missing_xml.append(f"{bank_name}:{log_path}")

            question_id = _question_id(log_path)

            for folder, name, text in (
                ("logs", question_id + "_logs.md", log_text),
                ("questions", question_id + ".xml", xml_text),
            ):
                if text is None:
                    continue
                destination = os.path.join(output_dir, folder, bank_slug)
                os.makedirs(destination, exist_ok=True)
                with open(os.path.join(destination, name), "w", encoding="utf-8", newline="") as f:
                    f.write(text)

            entries = _parse_entries(log_text)
            fetch_count = 0
            for entry in entries:
                for kind in ("fetched", "recommended"):
                    for reference_path in entry[kind]:
                        fetch_rows.append({
                            "bank": bank_name,
                            "question_id": question_id,
                            "entry": entry["entry"],
                            "role": entry["role"],
                            "detail": entry["detail"],
                            "timestamp": entry["timestamp"],
                            "kind": kind,
                            "reference_path": reference_path,
                        })
                        if kind == "fetched":
                            fetch_count += 1

            index_rows.append({
                "bank": bank_name,
                "question_id": question_id,
                "source_branch": branch,
                "source_path": log_path,
                "log_bytes": size,
                "has_xml": "yes" if xml_text is not None else "NO",
                "entries": len(entries),
                "fetches": fetch_count,
            })

    def _write_csv(name: str, rows: list[dict], columns: list[str]) -> None:
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    _write_csv("index.csv", index_rows,
               ["bank", "question_id", "source_branch", "source_path", "log_bytes", "has_xml", "entries", "fetches"])
    _write_csv("fetches.csv", fetch_rows,
               ["bank", "question_id", "entry", "role", "detail", "timestamp", "kind", "reference_path"])

    return {
        "questions": len(index_rows),
        "questions_without_xml": missing_xml,
        "entries": sum(r["entries"] for r in index_rows),
        "fetch_events": sum(1 for r in fetch_rows if r["kind"] == "fetched"),
        "recommend_events": sum(1 for r in fetch_rows if r["kind"] == "recommended"),
        "distinct_pages_fetched": len({r["reference_path"] for r in fetch_rows if r["kind"] == "fetched"}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--banks-file", default=_DEFAULT_BANKS_FILE)
    parser.add_argument("--output", default=_DEFAULT_OUTPUT)
    args = parser.parse_args()

    print(f"Reading banks listed in {args.banks_file}")
    summary = collect(args.banks_file, args.output)
    print(f"\nWrote snapshot to {args.output}")
    print(f"  questions          {summary['questions']}")
    print(f"  log entries        {summary['entries']}")
    print(f"  fetch events       {summary['fetch_events']}  ({summary['distinct_pages_fetched']} distinct pages)")
    print(f"  planner-recommends {summary['recommend_events']}")
    if summary["questions_without_xml"]:
        print(f"  ! {len(summary['questions_without_xml'])} log(s) with no .xml alongside:")
        for item in summary["questions_without_xml"]:
            print(f"      {item}")


if __name__ == "__main__":
    main()
