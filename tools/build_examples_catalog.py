"""
Builds the examples catalog the reference desk reads (agents/examples_catalog.py), from STACK's own
library in the clone STACK_SOURCE_DIR names in .env. Free: no model, no network. Run it again when
the clone is updated.

    python tools/build_examples_catalog.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.examples_catalog import CATALOG_PATH, examples_from_library, index_text, library_dir, save_catalog  # noqa: E402


def main() -> int:
    source = library_dir()
    if not source or not os.path.isdir(source):
        print("STACK_SOURCE_DIR in .env doesn't name a clone of STACK's source (github.com/maths/moodle-qtype_stack).")
        return 1
    examples, unreadable = examples_from_library(source)
    save_catalog(examples)
    tokens = len(index_text({e.id: e for e in examples})) // 4
    print(f"{len(examples)} examples ({unreadable} our reader couldn't parse, left out); the finder's index "
          f"is ~{tokens:,} tokens. Written to {CATALOG_PATH}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
