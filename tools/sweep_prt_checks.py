"""
Run a PRT check over every question in the configured banks, REPORT ONLY.

Written for issue #29 (no full marks for form alone): the check is new, so the
banks' existing questions were never held to it. This lists what it finds and
changes nothing; Michele's call (2026-11-11) is that each finding is fixed on
the question's next edit, with no PRs on the banks.

    python tools/sweep_prt_checks.py                 # form-only full marks
    python tools/sweep_prt_checks.py --check silent  # no hint on a lost mark
    python tools/sweep_prt_checks.py --out report.md

Reads question_banks.json through agents/question_banks.py, each bank's own
layout's folder (native: questions/, gitsync: top/), on the branch the clone
has checked out. Nothing is written to any bank.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.form_only_marks import form_only_mark_problems  # noqa: E402
from agents.question_bank import _layout_for as layout_for  # noqa: E402  (the bank's own folder and skipped files)
from agents.question_banks import list_known_banks  # noqa: E402
from agents.question_fields_bridge import render_fields_view  # noqa: E402
from agents.question_model import parse_question_xml  # noqa: E402
from agents.silent_marks import silent_mark_problems  # noqa: E402

CHECKS = {"form-only": form_only_mark_problems, "silent": silent_mark_problems}


def sweep(check) -> tuple:
    """(findings, counts): findings is [(bank, path, problems)], counts {bank: (read, unreadable)}."""
    findings, counts = [], {}
    for bank in list_known_banks():
        layout = layout_for(bank.layout)
        folder = os.path.join(bank.path, layout.root_folder)
        read = unreadable = 0
        for dirpath, dirnames, filenames in os.walk(folder):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in sorted(filenames):
                if not name.endswith(".xml") or name in layout.excluded_filenames:
                    continue
                path = os.path.join(dirpath, name)
                try:
                    with open(path, encoding="utf-8") as handle:
                        fields = render_fields_view(parse_question_xml(handle.read()))
                except (ValueError, OSError, UnicodeDecodeError):
                    unreadable += 1
                    continue
                read += 1
                problems = check(fields)
                if problems:
                    findings.append((bank.name, os.path.relpath(path, bank.path), problems))
        counts[bank.name] = (read, unreadable)
    return findings, counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--check", choices=sorted(CHECKS), default="form-only")
    parser.add_argument("--out", help="write the report to this Markdown file as well")
    args = parser.parse_args()
    findings, counts = sweep(CHECKS[args.check])
    lines = [f"# Sweep: {args.check}", ""]
    for bank, (read, unreadable) in counts.items():
        lines.append(f"- {bank}: {read} questions read, {unreadable} not readable as STACK questions")
    lines += ["", f"**{len(findings)} questions with a finding.**", ""]
    for bank, path, problems in findings:
        lines.append(f"## {bank}: `{path}`")
        lines += [f"- {p}" for p in problems] + [""]
    report = "\n".join(lines)
    print(report)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(report)


if __name__ == "__main__":
    main()
