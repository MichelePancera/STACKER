"""
agents/question_banks.py — the list of known question banks Concierge can
choose among, and resolving one by name. Deterministic file/dict handling,
no AI involved. See tests/conftest.py's no_real_question_banks_config for
why this is safe to run without touching Michele's real question_banks.json.
"""

import json

import pytest

from agents.question_banks import BankInfo, list_known_banks, resolve_bank, resolve_bank_path


def _write_config(monkeypatch, tmp_path, entries):
    path = tmp_path / "question_banks.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


@pytest.fixture
def config_path(monkeypatch, tmp_path):
    """The exact path no_real_question_banks_config already pointed the module at — writing here is what a real question_banks.json would be."""
    import agents.question_banks as question_banks
    return question_banks._config_path()


def test_lists_every_bank_in_the_config_file(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A", "path": "/a"}, {"name": "Bank B", "path": "/b"}], f)
    banks = list_known_banks()
    assert banks == [BankInfo(name="Bank A", path="/a"), BankInfo(name="Bank B", path="/b")]


def test_falls_back_to_a_single_bank_from_question_bank_root_when_no_config_file(monkeypatch):
    """README's original single-bank setup must keep working untouched — see this module's own docstring."""
    monkeypatch.setenv("QUESTION_BANK_ROOT", r"C:\Users\ACER\question-banks\test-stack-questions")
    banks = list_known_banks()
    assert banks == [BankInfo(name="test-stack-questions", path=r"C:\Users\ACER\question-banks\test-stack-questions")]


def test_raises_a_clear_error_when_nothing_is_configured_at_all(monkeypatch):
    """
    Deleting QUESTION_BANK_ROOT alone isn't enough to simulate "nothing
    configured" — the fallback calls load_dotenv() (matching
    agents/question_bank.py's own _resolve_bank_root(), whose existing
    override=False behavior is what lets no_real_question_bank's
    monkeypatch.setenv safely win in every OTHER test here) which would
    otherwise reload the real .env's own real QUESTION_BANK_ROOT value.
    Stubbing load_dotenv() is what makes the deletion actually stick.
    """
    import agents.question_banks as question_banks
    monkeypatch.setattr(question_banks, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("QUESTION_BANK_ROOT", raising=False)
    with pytest.raises(RuntimeError, match="question_banks.json"):
        list_known_banks()


def test_raises_on_malformed_json(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        f.write("not valid json {")
    with pytest.raises(RuntimeError, match="valid JSON"):
        list_known_banks()


def test_raises_on_an_empty_list(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([], f)
    with pytest.raises(RuntimeError, match="non-empty"):
        list_known_banks()


def test_raises_on_an_entry_missing_a_required_field(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A"}], f)  # no "path"
    with pytest.raises(RuntimeError, match="name.*path|path.*name"):
        list_known_banks()


def test_layout_defaults_to_native_when_not_specified(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A", "path": "/a"}], f)
    assert list_known_banks() == [BankInfo(name="Bank A", path="/a", layout="native")]


def test_layout_is_read_when_specified(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Gitsync Bank", "path": "/g", "layout": "gitsync"}], f)
    assert list_known_banks() == [BankInfo(name="Gitsync Bank", path="/g", layout="gitsync")]


def test_falls_back_bank_uses_native_layout(monkeypatch):
    monkeypatch.setenv("QUESTION_BANK_ROOT", r"C:\Users\ACER\question-banks\test-stack-questions")
    banks = list_known_banks()
    assert banks[0].layout == "native"


def test_raises_on_an_unknown_layout(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A", "path": "/a", "layout": "not-a-real-layout"}], f)
    with pytest.raises(RuntimeError, match="unknown"):
        list_known_banks()


def test_resolve_bank_path_finds_a_real_bank(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Linear Algebra STACK TEST", "path": "/la"}], f)
    assert resolve_bank_path("Linear Algebra STACK TEST") == "/la"


def test_resolve_bank_returns_the_whole_entry_including_layout(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Gitsync Bank", "path": "/g", "layout": "gitsync"}], f)
    assert resolve_bank("Gitsync Bank") == BankInfo(name="Gitsync Bank", path="/g", layout="gitsync")


def test_resolve_bank_raises_naming_every_real_option_when_not_found(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A", "path": "/a"}, {"name": "Bank B", "path": "/b"}], f)
    with pytest.raises(ValueError, match="Bank A.*Bank B|Bank B.*Bank A"):
        resolve_bank("Nonexistent Bank")


def test_resolve_bank_path_is_case_insensitive_and_trims_whitespace(config_path):
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Linear Algebra STACK TEST", "path": "/la"}], f)
    assert resolve_bank_path("  linear algebra stack test  ") == "/la"


def test_resolve_bank_path_raises_naming_every_real_option_when_not_found(config_path):
    """A malformed or hallucinated bank name must never reach a real git operation — same 'verify before acting' rule as a save path or resume branch (agents/planned_authoring.py)."""
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Bank A", "path": "/a"}, {"name": "Bank B", "path": "/b"}], f)
    with pytest.raises(ValueError, match="Bank A.*Bank B|Bank B.*Bank A"):
        resolve_bank_path("Nonexistent Bank")


def test_resolve_bank_refuses_a_bank_whose_layout_is_plainly_wrong(config_path, tmp_path):
    # A gitsync clone (top/, no questions/) tagged native used to show up
    # only as an empty list of questions (TODO 2026-09-15; fixed 2026-10-22).
    clone = tmp_path / "gitsync-clone"
    (clone / "top").mkdir(parents=True)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "Mislabelled", "path": str(clone)}], f)
    with pytest.raises(ValueError, match="is its layout 'gitsync'"):
        resolve_bank("Mislabelled")


def test_resolve_bank_leaves_a_new_bank_without_its_folder_alone(config_path, tmp_path):
    # An empty clone (no questions/ yet) or a path not there at all is not a mislabel.
    (tmp_path / "empty-clone").mkdir()
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump([{"name": "New", "path": str(tmp_path / "empty-clone")},
                   {"name": "Elsewhere", "path": str(tmp_path / "not-cloned")}], f)
    assert resolve_bank("New").name == "New"
    assert resolve_bank("Elsewhere").name == "Elsewhere"
