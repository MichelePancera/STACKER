"""
Does a hand edit change only what the hand changed? Every question of a folder comes in as from Moodle, goes out again,
and is then changed by one word in each of its parts, as the editor does it; what differs that nobody touched is listed.
No AI, no STACK, nothing written to the folder; a minute or two for STACK's own library (2,599 questions).

    python tools/one_word_trip.py C:/path/to/stack/samplequestions [--every 10] [--json rows.json]

Run it after a change to agents/question_writer.py, question_fields_bridge.py, prt_qtest_format.py, bring_in.py or
moodle_export.py. What it found the first time: PROJECT_LOG.md 2026-12-29, "A hand edit touches what the hand touched".
"""

import argparse
import collections
import json
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
MARK = "ZZEDIT"


def leaves(question) -> dict:
    """{path: (text, attributes)} of every element; an input, tree, node or file is told by its name, not its place."""
    out = {}

    def walk(element, path):
        text = re.sub(r"\r\n?", "\n", element.text or "").strip()
        out[path] = (repr(float(text)) if re.fullmatch(r"-?\d*\.?\d+", text) else text, tuple(sorted(element.attrib.items())))
        seen = collections.Counter()
        for child in element:
            name = child.findtext("name") if child.find("name") is not None else child.get("name")
            key = f"{child.tag}[{name.strip()}]" if name and child.tag in ("input", "prt", "node", "file") else child.tag
            seen[key] += 1
            walk(child, f"{path}/{key}" + (f"#{seen[key]}" if seen[key] > 1 else ""))
    walk(question, "")
    return out


def differences(before: dict, after: dict) -> list:
    """(what, path, detail) of everything that isn't the same; an empty element left out says nothing."""
    return ([("gone", path, value[0][:80]) for path, value in before.items() if path not in after and any(value)]
            + [("changed", path, f"{value[0][:80]!r} -> {after[path][0][:80]!r}") for path, value in before.items()
               if path in after and after[path] != value]
            + [("new", path, "") for path in after if path not in before])


def stack_question(xml: str):
    return next(q for q in ET.fromstring(xml.encode("utf-8")).iter("question") if q.get("type") == "stack")


def one_word(label: str, body: str):
    """(the part with one word changed, the paths that word may change), or None for a part with nothing to try."""
    kind = label.split(" ")[0]
    if kind in ("QUESTIONTEXT", "GENERALFEEDBACK", "QUESTIONNOTE"):
        return f"{body}\n{MARK}", rf"/{kind.lower()}(/text)?"
    if kind == "QUESTIONVARIABLES":
        return f"{body}\n/* {MARK} */", r"/questionvariables(/text)?"
    if kind == "INPUT":
        return re.sub(r"^(TANS:.*)$", rf"\1+{MARK}", body, count=1, flags=re.M), r"/input.*/tans"
    if kind == "PENALTY":
        return "0.37", r"/penalty|/qtest.*/expectedpenalty"
    if kind == "QTEST":
        has = "DESCRIPTION:" in body
        return body.replace("DESCRIPTION:", f"DESCRIPTION: {MARK}", 1) if has else f"DESCRIPTION: {MARK}\n{body}", r"/qtest.*/description"
    if kind == "PRT":
        words = re.search(r"^\s*(?:TRUE|FALSE)FEEDBACK:", body, re.M)
        score = re.search(r"^\s*FALSESCORE:.*$", body, re.M)
        at = words or score
        if at:
            return f"{body[:at.end()]}{' ' if words else chr(10) + 'FALSEFEEDBACK: '}{MARK}{body[at.end():]}", r"/prt.*/node.*feedback(/text)?"
    return None


def trip(path: str) -> list:
    """Rows (question, part, what, path, detail) for one file; part "seen" once a question."""
    from agents import bring_in, human_edit
    from agents.moodle_export import bank_export
    from agents.moodle_import_defaults import make_import_safe
    try:
        found = [q for q in bring_in.found_in(Path(path).read_text(encoding="utf-8", errors="replace")) if not q.problem]
    except ValueError as problem:
        return [(path, "file", "not read", "", str(problem))]
    rows = []
    for question in found:
        name = f"{path}#{question.number}"
        rows.append((name, "seen", "", "", ""))
        try:
            bank = make_import_safe(question.xml)
            out = stack_question(bank_export("B", {"a/a.xml": bank}))
            rows += [(name, "in and out", *d) for d in differences(leaves(stack_question(question.xml)), leaves(out)) if d[0] != "new"]
            sections = human_edit.sections_from_xml(bank)
        except Exception as problem:   # any failure is a finding, whatever its kind
            rows.append((name, "opening", "refused", "", f"{type(problem).__name__}: {problem}"))
            continue
        before = leaves(stack_question(bank))
        for i, section in enumerate(sections):
            change = one_word(section.label, section.body)
            if not change or change[0] == section.body:
                continue
            body, expected = change
            part = section.label.split(" ")[0].lower()
            edited = [human_edit.EditableSection(s.label, body if j == i else s.body) for j, s in enumerate(sections)]
            try:
                xml = human_edit.xml_from_fields_text(bank, human_edit.fields_text_from_sections(edited), "a/a.xml")
                rows += [(name, part, *d) for d in differences(before, leaves(stack_question(make_import_safe(xml))))
                         if not re.fullmatch(expected, d[1])]
                if MARK in body and MARK not in xml:
                    rows.append((name, part, "lost", "", "the word itself"))
            except Exception as problem:
                rows.append((name, part, "refused", "", f"{type(problem).__name__}: {problem}"))
    return rows


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    options.add_argument("folder")
    options.add_argument("--every", type=int, default=1, help="one file in this many")
    options.add_argument("--json", help="write every row here")
    given = options.parse_args()
    files = sorted(str(f) for f in Path(given.folder).rglob("*.xml") if "gitsync_category" not in f.name)[::given.every]
    with ProcessPoolExecutor(4) as pool:
        rows = [row for found in pool.map(trip, files, chunksize=8) for row in found]
    if given.json:
        Path(given.json).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    seen = sum(row[1] == "seen" for row in rows)
    kinds = collections.defaultdict(list)
    for name, part, what, path, detail in rows:
        if part != "seen":
            kinds[part, what, re.sub(r"\[[^\]]*\]|#\d+", "", path) or detail[:90]].append((name, detail))
    for (part, what, where), found in sorted(kinds.items(), key=lambda kind: -len(kind[1])):
        print(f"{len(found):6}  {part}: {what} {where}\n        e.g. {found[0][0][-90:]}  {found[0][1][:200]}")
    print(f"{seen} questions in {len(files)} files, {sum(map(len, kinds.values()))} things nobody asked for")


if __name__ == "__main__":
    main()
