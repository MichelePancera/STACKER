"""agents/whole_files.py: a file being read doesn't stop it from being written."""

import threading
import time

import pytest

from agents import whole_files


def test_a_reader_only_delays_it(tmp_path):
    path, new = tmp_path / "state.json", tmp_path / "state.json.new"
    path.write_text("old"), new.write_text("new")
    reading = open(path)
    threading.Thread(target=lambda: (time.sleep(0.2), reading.close())).start()
    whole_files.replace_whole(str(new), str(path))
    assert path.read_text() == "new"


def test_a_file_held_for_good_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(whole_files, "PATIENCE", 0.1)
    monkeypatch.setattr(whole_files.os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError("held")))
    with pytest.raises(PermissionError):
        whole_files.replace_whole("a", "b")


def test_a_file_being_replaced_is_read_a_moment_later(tmp_path, monkeypatch):
    # Regression (2026-12-29): the analysis read its state as empty in that moment, and left out the AI's parts.
    path, tries, real = tmp_path / "s", [], open
    path.write_text("whole")

    def busy(*args, **kwargs):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("being replaced")
        return real(*args, **kwargs)
    monkeypatch.setattr("builtins.open", busy)
    assert whole_files.read_whole(str(path)) == "whole" and len(tries) == 3
