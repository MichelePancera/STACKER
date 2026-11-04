"""WCAG 2.1 contrast check for the web app's colour tokens, in both themes.

    python webapp/web/tools/contrast_check.py

The same pairs as the mockup's check (docs/webapp/mockup/tools/contrast_check.py:
text on its backgrounds needs 4.5:1, control edges and the focus ring 3:1), read
from the web app's own tokens (src/styles/tokens.css), minus the pairs of the
mockup's own bar, which the product doesn't have. Exit code 1 if any pair fails.
"""
import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKENS = HERE.parent / "src" / "styles" / "tokens.css"
MOCKUP_CHECK = HERE.parents[2] / "docs" / "webapp" / "mockup" / "tools" / "contrast_check.py"

spec = importlib.util.spec_from_file_location("mockup_contrast_check", MOCKUP_CHECK)
mockup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mockup)

# The mockup's bar is not part of the product.
PAIRS = [pair for pair in mockup.PAIRS if not pair[0].startswith("chrome") and not pair[1].startswith("chrome")]


def main() -> int:
    css = TOKENS.read_text(encoding="utf-8")
    light = mockup.tokens(re.search(r":root\s*\{(.*?)\}", css, re.S).group(1))
    dark = {**light, **mockup.tokens(re.search(r':root\[data-theme="dark"\]\s*\{(.*?)\}', css, re.S).group(1))}
    # The system-dark block must say the same as the forced one.
    system_dark = mockup.tokens(re.search(r":root:not\(\[data-theme=\"light\"\]\)\s*\{(.*?)\}", css, re.S).group(1))
    failures = 0
    if {**light, **system_dark} != dark:
        print("FAIL the dark theme's two blocks (system and forced) differ")
        failures += 1
    for theme, table in (("light", light), ("dark", dark)):
        print(f"\n{theme}")
        for fg, bg, minimum, what in PAIRS:
            r = mockup.ratio(table[fg], table[bg])
            ok = r >= minimum
            failures += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {r:5.2f} (need {minimum})  {fg} on {bg}: {what}")
    print(f"\n{failures} failing pair(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
