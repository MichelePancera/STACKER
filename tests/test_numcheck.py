"""
The shared number/zero check (bank_tools/numcheck/numcheck.mac) has a second
copy in the Author's cheat-sheet CAS/Genuine_numbers_and_zero.md, because the
Author can only paste what its context holds. A fix made in one copy and not
the other would leave the pipeline writing the old, beaten version into new
questions (2026-10-06). The battery itself needs the STACK-API, so it is run by
hand: python bank_tools/numcheck/run_battery.py bank_tools/numcheck/numcheck.mac
"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_the_sheet_carries_the_block_unchanged():
    sheet = _read("reference", "stack-docs", "cheat-sheets", "CAS", "Genuine_numbers_and_zero.md")
    blocks = re.findall(r"```maxima\n(.*?)\n```", sheet, flags=re.S)
    assert blocks, "the sheet lost its ```maxima block"
    assert blocks[-1].strip() == _read("bank_tools", "numcheck", "numcheck.mac").strip()


def test_the_sheet_is_in_the_manifest():
    assert "`CAS/Genuine_numbers_and_zero.md`" in _read("reference", "stack-docs", "cheat-sheets", "MANIFEST.md")
