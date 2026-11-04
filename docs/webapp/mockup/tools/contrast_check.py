"""WCAG 2.1 contrast check for the mockup's colour tokens.

Reads the light and dark token blocks out of src/styles.css and prints the
contrast ratio of every pair the design relies on: text on its backgrounds
(needs 4.5:1), control edges and the focus ring (needs 3:1). Exit code 1 if
any pair fails, so it can be re-run after any colour change:

    python docs/webapp/mockup/tools/contrast_check.py
"""
import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "src" / "styles.css"


def tokens(block: str) -> dict:
    return {name: value.lower() for name, value in re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", block)}


def luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (foreground token, background token, minimum ratio, what it is)
TEXT = 4.5
EDGE = 3.0
PAIRS = [
    ("ink", "bg", TEXT, "body text on the page"),
    ("ink", "surface", TEXT, "body text on cards"),
    ("ink", "sunken", TEXT, "text in code fields and table heads"),
    ("muted", "bg", TEXT, "hints on the page"),
    ("muted", "surface", TEXT, "hints on cards"),
    ("muted", "sunken", TEXT, "hints in sunken areas"),
    ("muted", "surface", TEXT, "placeholder text in boxes (::placeholder; the browser's own grey failed in dark)"),
    ("accent", "accent-soft", EDGE, "the chosen segment's ring, against its fill"),
    ("accent", "surface", EDGE, "the chosen segment's ring, against the next segment"),
    ("accent-ink", "bg", TEXT, "links on the page"),
    ("accent-ink", "surface", TEXT, "links on cards"),
    ("accent-ink", "accent-soft", TEXT, "selected item text"),
    ("on-accent", "accent", TEXT, "primary button label"),
    ("on-accent", "accent-hover", TEXT, "primary button label, hover"),
    ("border-strong", "surface", EDGE, "control edges on cards"),
    ("border-strong", "bg", EDGE, "control edges on the page"),
    ("focus", "surface", EDGE, "focus ring on cards"),
    ("focus", "bg", EDGE, "focus ring on the page"),
    ("success", "surface", TEXT, "success words"),
    ("success", "success-soft", TEXT, "success badge"),
    ("warning", "surface", TEXT, "warning words"),
    ("warning", "warning-soft", TEXT, "warning badge"),
    ("warning", "accent-soft", TEXT, "a node with no description, in the open node's row"),
    ("danger", "surface", TEXT, "danger words, Stop"),
    ("danger", "danger-soft", TEXT, "danger badge"),
    ("draft", "surface", TEXT, "draft words"),
    ("draft", "draft-soft", TEXT, "draft badge"),
    ("unsaved", "surface", TEXT, "unsaved words"),
    ("unsaved", "unsaved-soft", TEXT, "unsaved badge"),
    ("on-danger", "danger-solid", TEXT, "danger button label"),
    ("muted", "accent-soft", TEXT, "hints on selected rows"),
    ("muted", "warning-soft", TEXT, "hints on the 'working on it' strip"),
    ("ink", "warning-soft", TEXT, "text on the 'working on it' strip"),
    ("ink", "draft-soft", TEXT, "mockup notes"),
    ("accent-ink", "sunken", TEXT, "links in sunken bars"),
    ("bg", "ink", TEXT, "toast text"),
    ("code-block", "sunken", TEXT, "[[blocks]] in code fields"),
    ("code-cas", "sunken", TEXT, "{@CAS@} in code fields"),
    ("code-tex", "sunken", TEXT, "\\( maths \\) in code fields"),
    ("code-html", "sunken", TEXT, "<html> in code fields"),
    ("code-comment", "sunken", TEXT, "/* comments */ in code fields"),
    ("chrome-ink", "chrome", TEXT, "mockup bar text"),
    ("chrome-muted", "chrome", TEXT, "mockup bar hints"),
]


def main() -> int:
    css = CSS.read_text(encoding="utf-8")
    light = tokens(re.search(r":root\s*\{(.*?)\}", css, re.S).group(1))
    dark_block = re.search(r':root\[data-theme="dark"\]\s*\{(.*?)\}', css, re.S).group(1)
    dark = {**light, **tokens(dark_block)}
    failures = 0
    for theme, table in (("light", light), ("dark", dark)):
        print(f"\n{theme}")
        for fg, bg, minimum, what in PAIRS:
            r = ratio(table[fg], table[bg])
            ok = r >= minimum
            failures += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {r:5.2f} (need {minimum})  {fg} on {bg}: {what}")
    print(f"\n{failures} failing pair(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
