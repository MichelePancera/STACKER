"""
Every worked example under reference/examples/ written in the fields format
(`*.fields`) must still be a question the build accepts: it parses, and it
assembles into XML.

Why: the 15 linear-algebra examples were written in July/August 2026 and the
format moved on without them. By 2026-11-24, 13 of them were refused: branches
that end the tree with no TRUESCORE/FALSESCORE, a `HIDEANSWER:` key (today
`OPTIONS: hideanswer`), qtests on a variable-score PRT with no SCORE=, and
variable penalties a qtest can't derive. An example that the build refuses
teaches a format that no longer exists. This test makes the next change of
format fail here, not later in whoever reads them.

No API, no network: only the same two calls the build makes on what the
Author writes. The STACK-API check (rendering, question tests) is done by
hand when an example changes.
"""

import glob
import os

import pytest

from agents.author_fields import parse_author_fields
from agents.question_fields_bridge import apply_fields_to_xml

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = sorted(glob.glob(os.path.join(PROJECT_ROOT, "reference", "examples", "**", "*.fields"), recursive=True))


def _name(path: str) -> str:
    """The example's file name without the folder and extension: the test's id and the question's title."""
    return os.path.splitext(os.path.basename(path))[0]


def test_the_examples_are_found():
    """The glob finds the examples; if they move, this fails instead of the test below passing on nothing."""
    assert len(EXAMPLES) >= 15


@pytest.mark.parametrize("path", EXAMPLES, ids=[_name(p) for p in EXAMPLES])
def test_example_parses_and_assembles(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    fields = parse_author_fields(text)
    assert fields.inputs, "an example with no answer box teaches nothing about the format"
    xml = apply_fields_to_xml("", text, _name(path))
    assert '<question type="stack">' in xml
