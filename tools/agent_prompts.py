"""
Check that moving the agents' instructions between parts lost nothing.

The split of each agent's instructions into parts (definitions/agents/<agent>/,
issue #13) is expected to change as we learn (Michele, 2026-10-15). Moving
text between files should change only where it sits, so: save every agent's
whole prompt before the move, save it again after, and compare the lines.

    python tools/agent_prompts.py save BEFORE_DIR
    (move the text)
    python tools/agent_prompts.py save AFTER_DIR
    python tools/agent_prompts.py compare BEFORE_DIR AFTER_DIR

The comparison ignores the order of lines, blank lines and headings (a
part's name is its heading, so renaming a file changes one). Every other
line that was lost or added is listed, per agent: after a pure move, none.
"""

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.definitions import agent_prompt, agent_names  # noqa: E402


def save(folder: str) -> None:
    """Each agent's prompt as the app ships it (no one's own copies, placeholders not filled in), one file per agent."""
    os.makedirs(folder, exist_ok=True)
    for agent in agent_names():
        with open(os.path.join(folder, f"{agent}.md"), "w", encoding="utf-8") as f:
            f.write(agent_prompt(agent, personal=False))
    print(f"Saved {len(agent_names())} prompts in {folder}")


def _lines(text: str) -> Counter:
    """The prompt's lines that carry instructions: not blank, not a heading."""
    return Counter(line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#"))


def compare(before: str, after: str) -> int:
    """Print what was lost or added for each agent; the number of lines that differ."""
    agents = sorted({name[:-3] for folder in (before, after) for name in os.listdir(folder) if name.endswith(".md")})
    differing = 0
    for agent in agents:
        texts = []
        for folder in (before, after):
            path = os.path.join(folder, f"{agent}.md")
            texts.append(open(path, encoding="utf-8").read() if os.path.exists(path) else "")
        old, new = _lines(texts[0]), _lines(texts[1])
        lost, added = old - new, new - old
        differing += sum(lost.values()) + sum(added.values())
        if not lost and not added:
            print(f"{agent}: same lines ({sum(old.values())})")
            continue
        print(f"{agent}: {sum(lost.values())} lines lost, {sum(added.values())} added")
        for line in sorted(lost.elements()):
            print(f"  - {line}")
        for line in sorted(added.elements()):
            print(f"  + {line}")
    return differing


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "save":
        save(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
