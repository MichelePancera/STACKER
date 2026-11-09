"""
Builds the examples catalog the reference desk reads (agents/examples_catalog.py), from STACK's own
library in the clone STACK_SOURCE_DIR names in .env. Free: no model, no network. Run it again when
the clone is updated. It prints how many examples each collection gave, the questions our reader
couldn't parse (left out), the file's size and how long it took.

    python tools/build_examples_catalog.py
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.examples_catalog import (  # noqa: E402
    CATALOG_PATH, LIBRARY_SOURCES, examples_from_library, library_dir, save_catalog,
)


def main() -> int:
    source = library_dir()
    if not source or not os.path.isdir(source):
        print("STACK_SOURCE_DIR in .env doesn't name a clone of STACK's source (github.com/maths/moodle-qtype_stack).")
        return 1
    started = time.perf_counter()
    examples, unreadable = examples_from_library(source)
    save_catalog(examples)
    seconds = time.perf_counter() - started

    print(f"{len(examples)} examples from STACK's library in {seconds:.1f} s:")
    for folder, level, licence in LIBRARY_SOURCES:
        mine = [e for e in examples if e.id.startswith(folder + "/")]
        tested = sum(1 for e in mine if e.qtests)
        seeded = sum(1 for e in mine if e.seeds)
        skipped = sum(1 for key in unreadable if key.startswith(folder + "/"))
        print(f"  {folder:<26} {len(mine):>5}  ({tested} with tests, {seeded} with fixed variants; "
              f"{skipped} unreadable; {licence})")
    if unreadable:
        print(f"{len(unreadable)} questions our reader couldn't parse, left out:")
        for key in unreadable:
            print(f"  {key}")
    print(f"Written to {CATALOG_PATH} ({os.path.getsize(CATALOG_PATH) / 1e6:.1f} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
