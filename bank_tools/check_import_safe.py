"""Refuse compact STACK XML: report every question file that Moodle's importer would fill in itself.

A bank XML is IMPORT-SAFE when every PRT node states both branches' score mode + score + next node
and its quiet flag, every PRT states value/autosimplify/feedbackstyle, and every input states all
13 flags with mustverify=0 wherever showvalidation=0. Anything less is at the mercy of the
importer's version (STACK 4.11.1 turns a missing <falsescore> into 1: wrong answers score 1).

Usage:  python check_import_safe.py FILE.xml [FILE.xml ...]      (globs allowed)
        python check_import_safe.py                              (every question of the bank clone you run it from)
Exit code 1 if any file is compact (so it can gate a git pre-commit hook), 0 otherwise.
Fix a compact file with:  python expand_for_moodle.py "path/to/file.xml"
"""
import glob, io, os, re, sys

NODE_TAGS = ("quiet", "truescoremode", "truescore", "truenextnode", "falsescoremode", "falsescore", "falsenextnode")
PRT_TAGS = ("value", "autosimplify", "feedbackstyle")
INPUT_TAGS = ("boxsize", "strictsyntax", "insertstars", "syntaxhint", "syntaxattribute", "forbidwords", "allowwords",
              "forbidfloat", "requirelowestterms", "checkanswertype", "mustverify", "showvalidation", "options")


def get(block, tag):
    # A value may be wrapped in CDATA: STACK's own Free-text sample writes
    # <syntaxhint><![CDATA["Try a new proof"]]></syntaxhint>, which read as missing (2026-11-26).
    m = re.search(r"<%s>(<!\[CDATA\[.*?\]\]>|[^<]*)</%s>" % (tag, tag), block, re.S)
    return None if m is None else m.group(1)


def has(block, tag):
    return get(block, tag) is not None or ("<%s/>" % tag) in block


def problems(xml):
    out = []
    for inp in re.findall(r"<input>.*?</input>", xml, re.S):
        name = get(inp, "name")
        missing = [t for t in INPUT_TAGS if not has(inp, t)]
        if missing:
            out.append("input %s: missing %s" % (name, ", ".join(missing)))
        show = (get(inp, "showvalidation") or "1").strip()
        must = get(inp, "mustverify")
        if show == "0" and (must is None or must.strip() != "0"):
            out.append("input %s: showvalidation=0 without mustverify=0 (Moodle's editor refuses it)" % name)
    for prt in re.findall(r"<prt>.*?</prt>", xml, re.S):
        pname = get(prt, "name")
        missing = [t for t in PRT_TAGS if get(prt, t) is None]
        if missing:
            out.append("prt %s: missing %s" % (pname, ", ".join(missing)))
        for node in re.findall(r"<node>.*?</node>", prt, re.S):
            missing = [t for t in NODE_TAGS if get(node, t) is None]
            if missing:
                out.append("prt %s node %s: missing %s" % (pname, get(node, "name"), ", ".join(missing)))
    return out


def read_xml(path):
    """Read a file even when its full path is over Windows' 260-character limit. The pipeline commits from
    <bank>-worktrees/<name>/, and some legacy question names are long, so the pre-commit hook met such
    paths and crashed with FileNotFoundError (2026-09-25). The \\\\?\\ prefix lifts the limit."""
    full = os.path.abspath(path)
    if os.name == "nt" and not full.startswith("\\\\?\\"):
        full = "\\\\?\\" + full
    return io.open(full, encoding="utf-8", newline="").read()


def main(args):
    if args:
        paths = [p for a in args for p in (glob.glob(a) or [a])]
    else:
        # No files given: check the bank clone this is run from, either layout (questions/**/<q>.xml for a
        # native bank, nested in topic folders or not; top/**/*.xml for a gitsync one - gitsync's own
        # non-question XML is skipped below). This used to point at ../linear-algebra-stack-test, which
        # only existed on Michele's machine.
        paths = sorted(glob.glob(os.path.join("questions", "**", "*.xml"), recursive=True)
                       + glob.glob(os.path.join("top", "**", "*.xml"), recursive=True))
    bad = 0
    for path in paths:
        xml = read_xml(path)
        if '<question type="stack">' not in xml:
            continue
        probs = problems(xml)
        if probs:
            bad += 1
            print("NOT IMPORT-SAFE: %s" % path)
            for p in probs[:12]:
                print("    " + p)
            if len(probs) > 12:
                print("    ... and %d more" % (len(probs) - 12))
    if bad:
        print("\n%d compact file(s): a Moodle import would fill the gaps itself (STACK 4.11.1: wrong answers score 1)."
              "\nFix: python %s \"<file>\"" % (bad, os.path.join(os.path.dirname(os.path.abspath(__file__)), "expand_for_moodle.py")))
        return 1
    print("import-safe: %d file(s) checked" % len([p for p in paths]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
