"""Make a compact bank XML fully explicit for Moodle import.

Why: the bank's compact format omits every element that sits at STACK's stock default. Moodle's
importer fills the gaps with ITS OWN defaults, which are not always the stock ones:
  - STACK 4.11.1 (Michele's Moodle, stackversion 2026010500) defaults a missing <falsescore>
    to 1 (4.12 defaults it to 0) -> every wrong branch scored full marks on import (2026-08-26);
  - STACK 4.12 fills missing input flags (mustverify, showvalidation, forbidfloat, insertstars,
    ...) from the SITE settings, not from stock defaults;
  - a dropdown/radio with <showvalidation>0</showvalidation> and no <mustverify> gets
    mustverify=1, the combination Moodle's editor refuses ("impossible position").
Values written are the stock defaults (= the STACK-API's questiondefaults.yml, i.e. exactly
what the local tests ran against), except mustverify, forced to 0 whenever showvalidation is 0.
Penalties are left as they are: an absent penalty imports as "empty" on every version seen,
which the engine reads as the question's default penalty.

Usage: python expand_for_moodle.py [glob]   (default: xml/*.xml, edited in place)
"""
import re, sys, io, glob

INPUT_DEFAULTS = [  # STACK export order after <tans>; (tag, stock default)
    ("boxsize", "15"), ("strictsyntax", "1"), ("insertstars", "0"), ("syntaxhint", ""),
    ("syntaxattribute", "0"), ("forbidwords", ""), ("allowwords", ""), ("forbidfloat", "1"),
    ("requirelowestterms", "0"), ("checkanswertype", "0"), ("mustverify", "1"),
    ("showvalidation", "1"), ("options", ""),
]
PRT_DEFAULTS = [("value", "1"), ("autosimplify", "1"), ("feedbackstyle", "1")]
fixed_mustverify = []


def get(block, tag):
    m = re.search(r"<%s>([^<]*)</%s>" % (tag, tag), block)
    return None if m is None else m.group(1)


def expand_input(inp, qname):
    name = get(inp, "name")
    missing = [(t, d) for t, d in INPUT_DEFAULTS if get(inp, t) is None and ("<%s/>" % t) not in inp]
    show = get(inp, "showvalidation") or "1"
    must = get(inp, "mustverify")
    if show.strip() == "0" and (must is None or must.strip() != "0"):
        fixed_mustverify.append("%s: input %s (%s)" % (qname, name, get(inp, "type")))
        if must is None:
            missing = [(t, ("0" if t == "mustverify" else d)) for t, d in missing]
        else:
            inp = re.sub(r"<mustverify>[^<]*</mustverify>", "<mustverify>0</mustverify>", inp)
    if missing:
        m = re.search(r"\n([ \t]*)<name>", inp)
        ind = m.group(1) if m else ""
        add = "\n".join("%s<%s>%s</%s>" % (ind, t, d, t) for t, d in missing)
        close_ind = ind[:-2] if len(ind) >= 2 else ""
        inp = inp.replace("</input>", add + "\n" + close_ind + "</input>")
    return inp


def expand_prt(prt):
    # STACK export order: name, value, autosimplify, feedbackstyle, feedbackvariables, nodes.
    # The compact format omits <value> when it is 1 (the stock default), so fall back to <name>.
    missing = [(t, d) for t, d in PRT_DEFAULTS if get(prt, t) is None]
    if missing:
        m = re.search(r"([ \t]*)<value>[^<]*</value>\n", prt) or re.search(r"([ \t]*)<name>[^<]*</name>\n", prt)
        assert m, "PRT without <name>"
        ind = m.group(1)
        add = "".join("%s<%s>%s</%s>\n" % (ind, t, d, t) for t, d in missing)
        prt = prt[:m.end()] + add + prt[m.end():]
    return prt


def expand_node(node):
    def has(tag):
        return re.search(r"<%s>" % tag, node) is not None

    def insert_before(anchor_tag, text):
        nonlocal node
        m = re.search(r"([ \t]*)<%s\b" % anchor_tag, node)
        assert m, anchor_tag
        node = node[:m.start()] + m.group(1) + text + "\n" + node[m.start():]

    if not has("truescore"):
        insert_before("trueanswernote", "<truescoremode>=</truescoremode>\n    <truescore>1</truescore>")
    elif not has("truescoremode"):
        insert_before("truescore", "<truescoremode>=</truescoremode>")
    if not has("truenextnode"):
        insert_before("trueanswernote", "<truenextnode>-1</truenextnode>")
    if not has("falsescore"):
        insert_before("falseanswernote", "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>")
    elif not has("falsescoremode"):
        insert_before("falsescore", "<falsescoremode>=</falsescoremode>")
    if not has("falsenextnode"):
        insert_before("falseanswernote", "<falsenextnode>-1</falsenextnode>")
    if not has("quiet"):
        insert_before("truescoremode", "<quiet>0</quiet>")
    return node


def explicit_specificfeedback(s):
    # Twin of agents/moodle_import_defaults.py's explicit_specificfeedback() (2026-10-02): with no
    # <specificfeedback>, Moodle's importer and the STACK-API both insert [[feedback:prt1]] when the
    # question text has [[input:ans1]], a tag pointing at no PRT once PRTs are named prt_ans1.
    # Write it out blank, or as that tag when a real prt1 relies on it.
    def one(q):
        if "<specificfeedback" in q:
            return q
        qt = re.search(r"<questiontext\b.*?</questiontext>", q, re.S)
        qt = qt.group(0) if qt else ""
        keep = ("[[input:ans1]]" in qt and re.search(r"<prt>\s*<name>\s*prt1\s*</name>", q)
                and not re.search(r"\[\[feedback:\s*prt1\s*\]\]", qt))
        text = "[[feedback:prt1]]" if keep else ""
        note = re.search(r"([ \t]*)<questionnote\b", q)
        if note:
            anchor, lead, child = note, "", note.group(1)
        else:
            anchor = re.search(r"([ \t]*)</question>", q)
            lead, child = "  ", anchor.group(1) + "  "
        at = anchor.start() + len(anchor.group(1))
        return (q[:at] + '%s<specificfeedback format="html">\n%s  <text>%s</text>\n%s</specificfeedback>\n%s'
                % (lead, child, text, child, anchor.group(1)) + q[at:])
    return re.sub(r'<question type="stack">.*?</question>', lambda m: one(m.group(0)), s, flags=re.S)


for path in sorted(glob.glob(sys.argv[1] if len(sys.argv) > 1 else "xml/*.xml")):
    raw = io.open(path, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    s = raw.replace("\r\n", "\n")
    qname = path.replace("\\", "/").split("/")[-1][:5]
    s = re.sub(r"<input>.*?</input>", lambda m: expand_input(m.group(0), qname), s, flags=re.DOTALL)
    s = re.sub(r"<prt>.*?</prt>", lambda m: expand_prt(m.group(0)), s, flags=re.DOTALL)
    s = re.sub(r"<node>.*?</node>", lambda m: expand_node(m.group(0)), s, flags=re.DOTALL)
    s = explicit_specificfeedback(s)
    ninp, nprt, nnode = s.count("<input>"), s.count("<prt>"), s.count("<node>")
    for tag, _ in INPUT_DEFAULTS:
        assert s.count("<%s>" % tag) + s.count("<%s/>" % tag) == ninp, (path, tag)
    prt_text = "".join(re.findall(r"<prt>.*?</prt>", s, re.S))  # qtests carry <value> too
    for tag, _ in PRT_DEFAULTS:
        assert prt_text.count("<%s>" % tag) == nprt, (path, tag)
    for tag in ("truescore", "falsescore", "truescoremode", "falsescoremode", "truenextnode", "falsenextnode", "quiet"):
        assert s.count("<%s>" % tag) == nnode, (path, tag)
    bad = [i for i in re.findall(r"<input>.*?</input>", s, re.S)
           if get(i, "showvalidation").strip() == "0" and get(i, "mustverify").strip() != "0"]
    assert not bad, path
    io.open(path, "w", encoding="utf-8", newline="").write(s.replace("\n", nl))
    print("%-64s inputs=%d prts=%d nodes=%d  OK" % (path[:64], ninp, nprt, nnode))

print("\nInputs that had showvalidation=0 WITHOUT mustverify=0 (the Moodle editor error):")
for x in fixed_mustverify:
    print("  ", x)
