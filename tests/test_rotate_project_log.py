"""
Tests for tools/rotate_project_log.py, which keeps PROJECT_LOG.md to the
current month and moves earlier months into log/ (cleanup review E3,
2026-10-02).

What matters most is that no entry is ever lost, changed or duplicated:
the log is the project's only record of WHY things were decided. So each
test checks entries byte for byte, not just counts.
"""

import os

import pytest

from tools import rotate_project_log as rot
from tools.rotate_project_log import ENTRIES_MARKER, INDEX_END, INDEX_START, build_index, rotate

HEAD = "# Project log\n\nHow to use it.\n\n## Standing principles\n\nBe model-agnostic.\n\n---\n\n"

OCT_2 = "## 2026-10-02 — Newest\n\nOctober text.\n\n---\n\n"
OCT_1 = "## 2026-10-01 — Older October\n\nMore October.\n\n### A sub-heading\n\nStays inside.\n\n---\n\n"
# Out of date order on purpose: the real log has entries like this, and
# the order as written must survive the move.
SEP_29 = "## 2026-09-29 — Late September\n\nSeptember text.\n\n---\n\n"
SEP_30 = "## 2026-09-30 (afternoon) — Written after the 29th\n\nAlso September.\n\n---\n\n"
AUG_26 = "## 2026-08-26 — August\n\nAugust text.\n\n---\n\n"


def _write_log(path, entries):
    path.write_text(HEAD + ENTRIES_MARKER + "\n\n" + "".join(entries)
                    + INDEX_START + "\n" + INDEX_END + "\n", encoding="utf-8")


def _setup(tmp_path, entries):
    log_file = tmp_path / "PROJECT_LOG.md"
    _write_log(log_file, entries)
    return log_file, tmp_path / "log"


def _body(entry):
    """An entry without its trailing blank lines, as it must appear after the move."""
    return entry.rstrip("\n")


def test_moves_earlier_months_and_keeps_the_current_one(tmp_path):
    log_file, log_dir = _setup(tmp_path, [OCT_2, OCT_1, SEP_29, SEP_30, AUG_26])

    moved = rotate(str(log_file), str(log_dir), "2026-10")

    assert moved == {"2026-09": 2, "2026-08": 1}
    main = log_file.read_text(encoding="utf-8")
    sep = (log_dir / "2026-09.md").read_text(encoding="utf-8")
    aug = (log_dir / "2026-08.md").read_text(encoding="utf-8")
    # The text above the marker is never touched.
    assert main.startswith(HEAD + ENTRIES_MARKER)
    # Every entry is in exactly one file, byte for byte.
    for entry, home in [(OCT_2, main), (OCT_1, main), (SEP_29, sep), (SEP_30, sep), (AUG_26, aug)]:
        assert _body(entry) in home
        assert sum(t.count(_body(entry)) for t in (main, sep, aug)) == 1
    # The order as written survives, even when it isn't date order.
    assert sep.index("2026-09-29") < sep.index("2026-09-30")
    assert main.index("2026-10-02") < main.index("2026-10-01")


def test_a_sub_heading_stays_inside_its_entry(tmp_path):
    """Only '## YYYY-MM-DD' starts an entry; a '###' inside one moves with it."""
    log_file, log_dir = _setup(tmp_path, [OCT_2, OCT_1])

    rotate(str(log_file), str(log_dir), "2026-11")

    oct_file = (log_dir / "2026-10.md").read_text(encoding="utf-8")
    assert "### A sub-heading\n\nStays inside." in oct_file
    assert oct_file.index("2026-10-01") < oct_file.index("### A sub-heading")


def test_adds_above_what_a_month_file_already_holds(tmp_path):
    """A late September entry written in October goes on top of log/2026-09.md, never replacing it."""
    log_file, log_dir = _setup(tmp_path, [SEP_29])
    rotate(str(log_file), str(log_dir), "2026-10")
    _write_log(log_file, [OCT_2, SEP_30])

    rotate(str(log_file), str(log_dir), "2026-10")

    sep = (log_dir / "2026-09.md").read_text(encoding="utf-8")
    assert _body(SEP_30) in sep and _body(SEP_29) in sep
    assert sep.index("2026-09-30") < sep.index("2026-09-29")
    assert sep.count(ENTRIES_MARKER) == 1


def test_a_second_run_changes_nothing(tmp_path):
    log_file, log_dir = _setup(tmp_path, [OCT_2, OCT_1, SEP_29, AUG_26])
    rotate(str(log_file), str(log_dir), "2026-10")
    snapshot = {p: p.read_text(encoding="utf-8") for p in [log_file, *log_dir.iterdir()]}

    assert rotate(str(log_file), str(log_dir), "2026-10") == {}

    assert {p: p.read_text(encoding="utf-8") for p in [log_file, *log_dir.iterdir()]} == snapshot


def test_the_index_lists_every_moved_heading_newest_month_first(tmp_path):
    log_file, log_dir = _setup(tmp_path, [OCT_2, SEP_29, SEP_30, AUG_26])

    rotate(str(log_file), str(log_dir), "2026-10")

    index = log_file.read_text(encoding="utf-8").split(INDEX_START)[1]
    assert index.index("September 2026") < index.index("August 2026")
    assert "[log/2026-09.md](log/2026-09.md), 2 entries" in index
    for heading in ["2026-09-29 — Late September",
                    "2026-09-30 (afternoon) — Written after the 29th",
                    "2026-08-26 — August"]:
        assert f"- {heading}\n" in index
    # The current month's entries are in the file itself, not the index.
    assert "Newest" not in index


def test_dry_run_changes_nothing(tmp_path):
    log_file, log_dir = _setup(tmp_path, [OCT_2, SEP_29])
    before = log_file.read_text(encoding="utf-8")

    assert rotate(str(log_file), str(log_dir), "2026-10", dry_run=True) == {"2026-09": 1}

    assert log_file.read_text(encoding="utf-8") == before
    assert not log_dir.exists()


@pytest.mark.parametrize("missing", [ENTRIES_MARKER, INDEX_START, INDEX_END])
def test_refuses_when_a_marker_is_missing(tmp_path, missing):
    """Without its markers the tool can't tell entries from the head; it must stop, not guess."""
    log_file, log_dir = _setup(tmp_path, [OCT_2, SEP_29])
    damaged = log_file.read_text(encoding="utf-8").replace(missing, "")
    log_file.write_text(damaged, encoding="utf-8")

    with pytest.raises(ValueError):
        rotate(str(log_file), str(log_dir), "2026-10")

    assert log_file.read_text(encoding="utf-8") == damaged


def test_the_real_index_is_up_to_date():
    """
    PROJECT_LOG.md's index must match the month files in log/. If this
    fails, someone edited a heading in log/ (or added a month file) without
    re-running the tool: run `python tools/rotate_project_log.py`.
    """
    with open(rot.LOG_FILE, encoding="utf-8") as f:
        text = f.read()
    current = text[text.index(INDEX_START):text.index(INDEX_END) + len(INDEX_END)] + "\n"
    assert current == build_index(rot.LOG_DIR)
    assert os.path.isdir(rot.LOG_DIR)
