"""What a control says when the pointer rests on it (webapp/web/src/shell/control_hints.json, read by shell/explain.ts): the
file's shape. That every control on screen has a line is the browser test's last check."""
import json
from pathlib import Path

SHELL = Path(__file__).resolve().parents[1] / "webapp" / "web" / "src" / "shell"


def _hints():
    def once(pairs):
        names = [name.lower() for name, _ in pairs]
        twice = {n for n in names if names.count(n) > 1}
        assert not twice, f"written twice, the second would win unseen: {twice}"
        return dict(pairs)
    return json.loads((SHELL / "control_hints.json").read_text(encoding="utf-8"), object_pairs_hook=once)


def test_every_section_is_a_page():
    pages = {p["id"] for p in json.loads((SHELL / "pages.json").read_text(encoding="utf-8"))["pages"]}
    hints = _hints()
    assert set(hints) - {"_about", "everywhere", "links"} <= pages
    # A link to a page always has something to say; "home" only sends on to the bank.
    assert pages - {"home"} <= set(hints["links"])


def test_each_line_is_short_and_ends():
    for section, lines in _hints().items():
        if section == "_about":
            continue
        for name, says in lines.items():
            assert says.strip() == says and says[-1] in ".:?”", f"{section} / {name}: {says!r}"
            assert len(says) <= 160, f"{section} / {name}: {len(says)} characters is a paragraph, not a line"
