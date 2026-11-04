"""
agents/turn_bridge.py — the file-based stand-in for input() used by
run_live_test.py so an outside process can play the human's role turn by
turn (see that module's own docstring for the full picture).

Covers the race found live on 2026-07-18: a writer can create
next_input.txt before its content is flushed, so a poll based on plain
os.path.exists() can read it as blank, delete it, and silently strand the
run waiting for a message nobody knows to resend. The fix moved the
guarantee onto the WRITER (atomic write-then-rename into place, see the
module docstring) rather than having the reader second-guess blank
content — a real blank reply is legitimate input at some prompts (see
planned_authoring.py's per-round pause) and must come back exactly as
promptly as a real one. A first attempt at fixing this made the reader
wait for non-blank content instead, which broke that exact case live on
2026-07-19 — see the second test below. See PROJECT_LOG.md for both.
"""

import os
import threading
import time

from agents import turn_bridge


def test_reads_content_once_the_file_is_fully_written(tmp_path):
    turn_bridge.install(str(tmp_path))
    next_input_file = tmp_path / "next_input.txt"
    awaiting_flag = tmp_path / "awaiting.flag"

    next_input_file.write_text("go ahead and create both", encoding="utf-8")

    result = input("You: ")

    assert result == "go ahead and create both"
    assert not next_input_file.exists()
    assert not awaiting_flag.exists()


def test_a_legitimate_blank_reply_is_read_promptly(tmp_path):
    """
    Some prompts in this pipeline discard input()'s return value and treat
    ANY reply — including a blank one, a real "just press enter" — as
    "proceed". The reader must not mistake a real blank answer for a
    not-yet-written file and wait on it forever.
    """
    turn_bridge.install(str(tmp_path))
    next_input_file = tmp_path / "next_input.txt"
    tmp_file = tmp_path / "next_input.txt.tmp"

    tmp_file.write_text("", encoding="utf-8")
    os.replace(tmp_file, next_input_file)

    result = input("Press Enter to continue: ")

    assert result == ""


def test_survives_a_concurrent_atomic_writer(tmp_path):
    """
    The safe pattern this module's docstring requires: write to a temp
    file, then atomically rename/replace it into place. A reader polling
    for mere existence of next_input_file must never observe a partial
    write when the writer follows this contract, regardless of timing.
    """
    turn_bridge.install(str(tmp_path))
    next_input_file = tmp_path / "next_input.txt"
    tmp_file = tmp_path / "next_input.txt.tmp"

    def atomic_writer():
        tmp_file.write_text("real answer", encoding="utf-8")
        time.sleep(0.6)  # hold the temp file around before the swap
        os.replace(tmp_file, next_input_file)

    writer = threading.Thread(target=atomic_writer)
    writer.start()

    result = input("You: ")
    writer.join()

    assert result == "real answer"


def test_leftover_files_from_a_previous_run_are_cleared_on_install(tmp_path):
    next_input_file = tmp_path / "next_input.txt"
    awaiting_flag = tmp_path / "awaiting.flag"
    next_input_file.write_text("stale message from a dead run", encoding="utf-8")
    awaiting_flag.write_text("waiting", encoding="utf-8")

    turn_bridge.install(str(tmp_path))

    assert not next_input_file.exists()
    assert not awaiting_flag.exists()
