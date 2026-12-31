"""
Make a question's XML safe to import into Moodle, by writing out explicitly
every element whose ABSENCE Moodle's STACK importer would fill in with a
value of its own choosing.

Why this exists (found live, 2026-08-26, importing the reviewed Unit 7 of
the linear-algebra bank into Michele's Moodle):

The bank's compact XML format leaves out whatever sits at STACK's own stock
default — a PRT node's `<falsescore>` when it is 0, an input's
`<mustverify>` when it is 1, a PRT's `<value>` when it is 1, and so on. That
is fine for the STACK-API this project validates against (it fills the
gaps from a fixed table of stock defaults, `api/questiondefaults.yml`), and
it keeps git diffs small. It is NOT fine for Moodle's importer, which fills
the same gaps itself, and not always with the stock value:

- STACK 4.11.1 (`questiontype.php`, the version Michele's Moodle runs —
  `stackversion 2026010500` in its exports) reads a missing `<falsescore>`
  as **1**. STACK 4.12 reads it as 0. Seven compact questions imported with
  full marks on every wrong branch.
- STACK 4.12 reads missing input flags (`mustverify`, `showvalidation`,
  `forbidfloat`, `insertstars`, `forbidwords`, `requirelowestterms`,
  `checkanswertype`, `boxsize`) and the question-level display options from
  the SITE's own STACK settings (`get_config('qtype_stack', ...)`), so the
  same compact file can import differently on two Moodles.
- A dropdown/radio input carrying `<showvalidation>0</showvalidation>` but no
  `<mustverify>` gets mustverify=1 — exactly the combination Moodle's
  question editor refuses ("You cannot choose to require two step validation
  but not show the results of validation to the student after the first
  step"). The STACK-API never checks that combination, so local tests pass.

So: before a file is handed to Moodle, every such element is written out
with the value the STACK-API used when the question was validated — the
stock default — which makes the imported question identical to the tested
one whatever the importer's version or the site's settings. `mustverify` is
the one exception: it is forced to 0 wherever `showvalidation` is 0, because
the alternative is a question Moodle will not let anyone edit.

A missing `<specificfeedback>` is written out too, blank unless a real
`prt1` relies on the default: both importers otherwise insert
`[[feedback:prt1]]`, a tag pointing at no PRT in this project (see
explicit_specificfeedback, 2026-10-02).

An empty question note on a question with random numbers is filled (its drawn names and values): Moodle's
importer refuses the whole file for one such question, and the STACK-API says nothing (explicit_note, 2026-12-30).

A tree whose `[[feedback:...]]` tag is nowhere gets it next to its box: Moodle keeps only the trees it finds a tag for and
drops the others without a word, and their marks with them, while the STACK-API runs them all (explicit_tags, 2026-12-30).

What is deliberately left alone: node penalties (an absent penalty imports
as "empty" on every version seen, which STACK's engine reads as "use the
question's default penalty" — the behaviour the question tests were written
against), and anything already present, whatever its value — an explicit
"+"/"-" score mode (used by additive PRTs, e.g. U07.11) is never rewritten.

This is applied automatically by `agents/moodle_export.py`. For a file taken
straight from a bank folder by hand, the same function is exposed as a
script: `python -m agents.moodle_import_defaults FILE [FILE ...]` rewrites
each file in place.
"""
import re
import sys

# STACK's stock defaults — the values `api/questiondefaults.yml` gives the
# STACK-API when an element is absent, i.e. what every local test ran with.
INPUT_DEFAULTS = [  # in the order STACK's own export writes them, after <tans>
    ("boxsize", "15"), ("strictsyntax", "1"), ("insertstars", "0"), ("syntaxhint", ""),
    ("syntaxattribute", "0"), ("forbidwords", ""), ("allowwords", ""), ("forbidfloat", "1"),
    ("requirelowestterms", "0"), ("checkanswertype", "0"), ("mustverify", "1"),
    ("showvalidation", "1"), ("options", ""),
]
PRT_DEFAULTS = [("value", "1"), ("autosimplify", "1"), ("feedbackstyle", "1")]
NODE_SCORE_TAGS = ("quiet", "truescoremode", "truescore", "truenextnode",
                   "falsescoremode", "falsescore", "falsenextnode")


def _get(block: str, tag: str):
    """The text of `<tag>…</tag>` in `block`, or None when the element is absent."""
    m = re.search(rf"<{tag}>([^<]*)</{tag}>", block)
    return None if m is None else m.group(1)


def _has(block: str, tag: str) -> bool:
    return re.search(rf"<{tag}\b", block) is not None


def _explicit_input(block: str) -> str:
    """One `<input>…</input>` block with every option flag present."""
    missing = [(tag, default) for tag, default in INPUT_DEFAULTS if not _has(block, tag)]
    show = (_get(block, "showvalidation") or "1").strip()
    must = _get(block, "mustverify")
    if show == "0":
        if must is None:
            missing = [(tag, "0" if tag == "mustverify" else default) for tag, default in missing]
        elif must.strip() != "0":
            block = re.sub(r"<mustverify>[^<]*</mustverify>", "<mustverify>0</mustverify>", block)
    if not missing:
        return block
    # Match the block's own indentation (bank files indent, the assembler doesn't).
    m = re.search(r"\n([ \t]*)<name>", block)
    indent = m.group(1) if m else ""
    added = "\n".join(f"{indent}<{tag}>{default}</{tag}>" for tag, default in missing)
    closing_indent = indent[:-2] if len(indent) >= 2 else ""
    return block.replace("</input>", f"{added}\n{closing_indent}</input>")


def _explicit_prt_header(block: str) -> str:
    """One `<prt>…</prt>` block with value/autosimplify/feedbackstyle present (nodes untouched here)."""
    missing = [(tag, default) for tag, default in PRT_DEFAULTS if _get(block, tag) is None]
    if not missing:
        return block
    # STACK's export order is name, value, autosimplify, feedbackstyle, …:
    # insert after <value> when it is there, else right after the PRT's <name>.
    # The line break after it is optional: requiring one made a PRT written on
    # a single line come back silently unexpanded (2026-09-25, caught when the
    # new pre-commit hook refused a question this function had just "fixed").
    m = re.search(r"([ \t]*)<value>[^<]*</value>\n?", block) or re.search(r"([ \t]*)<name>[^<]*</name>\n?", block)
    if m is None:
        return block
    indent = m.group(1)
    added = "".join(f"{indent}<{tag}>{default}</{tag}>\n" for tag, default in missing)
    return block[:m.end()] + added + block[m.end():]


def _explicit_node(block: str) -> str:
    """One `<node>…</node>` block with both branches' mode, score and next-node present."""
    def insert_before(anchor_tag: str, text: str) -> None:
        nonlocal block
        m = re.search(rf"([ \t]*)<{anchor_tag}\b", block)
        if m is None:
            return
        block = block[:m.start()] + m.group(1) + text + "\n" + block[m.start():]

    if not _has(block, "truescore"):
        insert_before("trueanswernote", "<truescoremode>=</truescoremode>\n    <truescore>1</truescore>")
    elif not _has(block, "truescoremode"):
        insert_before("truescore", "<truescoremode>=</truescoremode>")
    if not _has(block, "truenextnode"):
        insert_before("trueanswernote", "<truenextnode>-1</truenextnode>")
    if not _has(block, "falsescore"):
        insert_before("falseanswernote", "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>")
    elif not _has(block, "falsescoremode"):
        insert_before("falsescore", "<falsescoremode>=</falsescoremode>")
    if not _has(block, "falsenextnode"):
        insert_before("falseanswernote", "<falsenextnode>-1</falsenextnode>")
    if not _has(block, "quiet"):
        insert_before("truescoremode", "<quiet>0</quiet>")
    return block


_STACK_QUESTION = re.compile(r'<question type="stack">.*?</question>', re.DOTALL)
_QUESTIONTEXT = re.compile(r"<questiontext\b.*?</questiontext>", re.DOTALL)
_PRT1 = re.compile(r"<prt>\s*<name>\s*prt1\s*</name>")
_PRT1_TAG = re.compile(r"\[\[feedback:\s*prt1\s*\]\]")


def _explicit_specificfeedback_in(question: str) -> str:
    if "<specificfeedback" in question:
        return question
    questiontext = _QUESTIONTEXT.search(question)
    questiontext = questiontext.group(0) if questiontext else ""
    # The one case where the importers' default means something: a real
    # prt1 whose tag is not already in the question text.
    keep_default = ("[[input:ans1]]" in questiontext and _PRT1.search(question)
                    and not _PRT1_TAG.search(questiontext))
    text = "[[feedback:prt1]]" if keep_default else ""
    # Just before <questionnote>, where Moodle's own export puts it; else last.
    note = re.search(r"([ \t]*)<questionnote\b", question)
    if note:
        anchor, lead, child = note, "", note.group(1)
    else:
        anchor = re.search(r"([ \t]*)</question>", question)
        lead, child = "  ", anchor.group(1) + "  "
    at = anchor.start() + len(anchor.group(1))
    element = (f'{lead}<specificfeedback format="html">\n{child}  <text>{text}</text>\n'
               f'{child}</specificfeedback>\n{anchor.group(1)}')
    return question[:at] + element + question[at:]


def explicit_specificfeedback(xml: str) -> str:
    """
    Give every STACK question in `xml` that has no `<specificfeedback>` an
    explicit one: blank, or `[[feedback:prt1]]` when the question has a real
    `prt1` relying on the default. Questions that have one are unchanged.

    Both of STACK's readers fill a missing `<specificfeedback>` with
    `[[feedback:prt1]]` whenever the question text holds `[[input:ans1]]`:
    Moodle's importer (questiontype.php, import_from_xml) and the STACK-API's
    loader (api/util/StackQuestionLoader.php). This project names PRTs
    `prt_ans1`, so that tag pointed at no PRT. In Moodle it is a dangling tag;
    in the STACK-API it counts as untranslated text, and on a question with
    [[lang]] blocks the language warning makes /test skip every test (the
    2026-10-02 UI run; also the real cause behind the 2026-07-26 finding).
    A blank element supplied in the XML is kept blank by both readers.
    """
    return _STACK_QUESTION.sub(lambda m: _explicit_specificfeedback_in(m.group(0)), xml)


# STACK's own test of a question that needs a note (question.php, random_variants_check).
_RANDOM = r"\b(?:rand|multiselqn|stack_seed)"
_VARIABLES = re.compile(r"<questionvariables\b[^>]*>(.*?)</questionvariables>", re.DOTALL)
_NOTE = re.compile(r"<questionnote\b[^>]*/>|<questionnote\b[^>]*>(.*?)</questionnote>", re.DOTALL)
_NOTE_NAMES = 6   # a note is a line


def _bare(element: str) -> str:
    """An element's text without its <text> and CDATA wrapping, or its comments."""
    return re.sub(r"<!\[CDATA\[|\]\]>|</?text\s*/?>|/\*.*?\*/", "", element or "", flags=re.DOTALL).strip()


def _explicit_note_in(question: str) -> str:
    variables = _VARIABLES.search(question)
    drawn = _bare(variables.group(1)) if variables else ""
    note = _NOTE.search(question)
    if not variables or (note and _bare(note.group(1))):
        return question
    if not re.search(_RANDOM, variables.group(1)):
        if note:
            return question
        # Both readers would put {@ta1@} there: written out, so that it comes back from Moodle as it went.
        said = "{@ta1@}" if re.search(r"\bta1\s*:", drawn) else ""
        return question.replace(variables.group(0), variables.group(0) + f'\n    <questionnote format="html"><text>{said}</text></questionnote>', 1)
    names = list(dict.fromkeys(re.findall(rf"(?:^|[;$\n])\s*([A-Za-z]\w*)\s*:[^;$]*?{_RANDOM}", drawn)))
    if not names:   # drawn some other way: the right answers tell the variants apart
        answers = re.findall(r"<input>.*?<tans>\s*([^<]*?)\s*</tans>.*?</input>", question, re.DOTALL)
        said = ", ".join(f"\\({{@{answer}@}}\\)" for answer in answers[:_NOTE_NAMES] if answer)
    else:
        said = ", ".join(f"\\({name} = {{@{name}@}}\\)" for name in names[:_NOTE_NAMES])
    if not said:
        return question
    element = f'<questionnote format="html"><text><![CDATA[{said}]]></text></questionnote>'
    if note:
        return question[:note.start()] + element + question[note.end():]
    return question.replace(variables.group(0), variables.group(0) + "\n    " + element, 1)


def explicit_note(xml: str) -> str:
    """
    Every STACK question in `xml` that draws random numbers has a question note: one with an empty note gets the
    names and values of what is drawn. A teacher sees it, never a student. Moodle's importer marks such a question
    broken and, unless told not to stop on errors, imports none of the file (found on a real Moodle, 2026-12-30).
    """
    return _STACK_QUESTION.sub(lambda m: _explicit_note_in(m.group(0)), xml)


_TAGGED = re.compile(r"\[\[\s*feedback:\s*(\w+)\s*\]\]")
_SPECIFIC = re.compile(r"<specificfeedback\b.*?</specificfeedback>", re.DOTALL)


def _one_tag_each_in(question: str) -> str:
    if "[[lang" in question:   # each language has its own
        return question
    seen = set()

    def once(tag):
        if tag.group(1) in seen:
            return ""
        seen.add(tag.group(1))
        return tag.group(0)
    for part in (_QUESTIONTEXT, _SPECIFIC):   # beside its box first: that is where the student looks
        question = part.sub(lambda m: _TAGGED.sub(once, m.group(0)), question, count=1)
    return question


def one_tag_each(xml: str) -> str:
    """
    Each tree's [[feedback:...]] once, the first kept: in the question text, then in the specific feedback. An author who
    puts it beside the box can't see the one the question had below, so it was told of a fault it couldn't mend, three
    times, and Improve ended with nothing (tester T58, 2026-12-31).
    """
    return _STACK_QUESTION.sub(lambda m: _one_tag_each_in(m.group(0)), xml)


def _explicit_tags_in(question: str) -> str:
    found = _QUESTIONTEXT.search(question)
    if not found:
        return question
    text, specific = found.group(0), _SPECIFIC.search(question)
    tagged = set(_TAGGED.findall(text + (specific.group(0) if specific else "")))
    for box in re.findall(r"<prt>\s*<name>\s*prt_(\w+)\s*</name>", question):
        if f"prt_{box}" not in tagged:
            text = text.replace(f"[[validation:{box}]]", f"[[validation:{box}]] [[feedback:prt_{box}]]")
    return question[:found.start()] + text + question[found.end():]


def explicit_tags(xml: str) -> str:
    """
    Every STACK question in `xml` with the tag of each box's own tree (`prt_ans1` for `ans1`, this project's names) after the
    box's validation, where no text had it. A question made here had two boxes and one tag: on a real Moodle its first
    box gave no marks (2026-12-30). A tree of another name may be left out on purpose: said (agents/moodle_refuses.py), not changed.
    """
    return _STACK_QUESTION.sub(lambda m: _explicit_tags_in(m.group(0)), xml)


def explicit_penalty(xml: str) -> str:
    """Every STACK question in `xml` with its penalty: both readers put 0.1 where there is none."""
    def one(found: "re.Match") -> str:
        question = found.group(0)
        if re.search(r"<penalty\b", question):
            return question
        return re.sub(r"</questiontext>", "</questiontext>\n    <penalty>0.1</penalty>", question, count=1)
    return _STACK_QUESTION.sub(one, xml)


def make_import_safe(xml: str) -> str:
    """
    Return `xml` with every importer-filled element written out explicitly
    (see the module docstring), `<specificfeedback>` included. Idempotent: a
    file that is already explicit comes back unchanged, line endings included.
    """
    crlf = "\r\n" in xml
    text = xml.replace("\r\n", "\n")
    text = re.sub(r"<input>.*?</input>", lambda m: _explicit_input(m.group(0)), text, flags=re.DOTALL)
    text = re.sub(r"<prt>.*?</prt>", lambda m: _explicit_prt_header(m.group(0)), text, flags=re.DOTALL)
    text = re.sub(r"<node>.*?</node>", lambda m: _explicit_node(m.group(0)), text, flags=re.DOTALL)
    text = explicit_penalty(explicit_note(explicit_tags(explicit_specificfeedback(text))))
    return text.replace("\n", "\r\n") if crlf else text


def main(paths) -> int:
    """Rewrite each file in place; print what changed. Returns a shell exit code."""
    if not paths:
        print("usage: python -m agents.moodle_import_defaults FILE.xml [FILE.xml ...]")
        return 2
    for path in paths:
        with open(path, encoding="utf-8", newline="") as f:
            before = f.read()
        after = make_import_safe(before)
        if after != before:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(after)
        print(f"{'made explicit' if after != before else 'already explicit'}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
