"""Build src/book.js: one real PreTeXt book, for the mockup's textbook screens (plan 6.1).

The book is PreTeXtBooks/SRM-Textbook (Peter K. Dunn, Scientific Research and
Methodology), read from its local clone; its question bank is the SRM bank in
question_banks.json. For every chapter: its title as the source has it, its quick
review, and every exercise with its text, the 3 Sep evaluation's tier and topic, and
the bank question it maps to. Plus the questions already in (or waiting for) the
book, the answers appendix, and the checks a book needs on each mapped question.

    python docs/webapp/mockup/tools/extract_book.py --book PATH/TO/SRM-Textbook [--ref origin/main]

Reads local files only: no network, no model, no STACK-API. Changes nothing in the
clones. The book's text is read from the git ref (default origin/main, the book as
last fetched) with `git show`, so a feature branch checked out in the clone doesn't
leak into it; the planning files (stack-planning/, correspondence.csv) are read from
the working tree, where they live.
"""
import argparse
import csv
import html
import io
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from agents.question_banks import list_known_banks  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "src" / "book.js"
BANKS_JS = HERE / "src" / "banks.js"
BOOK_REPO = "PreTeXtBooks/SRM-Textbook"
BANK_REPO = "IDEMSInternational/srm-STACK-question-bank"

# Plain words for the evaluation's 26 families (written for the mockup; the families
# and their long descriptions are stack-planning/evaluation_summary.md's).
TOPICS = {
    "F01": "The parts of a research question", "F02": "Types of study", "F03": "Validity and confounding",
    "F04": "Sampling", "F06": "Discussion and writing", "F07": "Classifying variables",
    "F08": "Summarising data", "F09": "Questionnaire design", "F09b": "Two-way tables",
    "F10": "Scatterplots and correlation", "F11": "Choosing and reading graphs", "F12": "Probability",
    "F13": "Standard error and sampling variation", "F14": "The normal distribution",
    "F15": "Confidence interval for one proportion", "F16": "Confidence interval for one mean",
    "F17": "Interpreting a confidence interval", "F18": "Hypothesis test for one proportion",
    "F19": "Hypothesis test for one mean", "F20": "P-values and conclusions", "F21": "Paired differences",
    "F22": "Comparing two means", "F23": "Two proportions and odds ratios", "F24": "Sample size",
    "F25": "Correlation and regression", "F26": "Choosing an analysis",
}

# The book's STACK pull requests, checked by hand with `gh pr list` on 2026-10-06:
# #30 merged on 3 Sep; #31 to #40 open since 3 Sep. Branch stack/<file stem> -> PR.
PULLS = {
    "ch02-quick-review": (30, "merged"), "ch02-units": (31, "open"), "ch03-quick-review": (32, "open"),
    "ch04-quick-review": (33, "open"), "ch05-quick-review": (34, "open"), "ch06-quick-review": (35, "open"),
    "ch07-quick-review": (36, "open"), "ch08-quick-review": (37, "open"), "ch09-quick-review": (38, "open"),
    "ch10-quick-review": (39, "open"), "ch11-quick-review": (40, "open"),
}

# Where a question and the book's method differ: a judgement, not a check code can make (by hand).
FIT = {"exercise-one-mean-ci-bears": "The book teaches estimate ± 2 × standard error; this question uses z* = 1.96."}

REPORT = []  # things the script met and didn't guess


def git_show(repo: Path, ref: str, path: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, encoding="utf-8")
    if out.returncode:
        raise SystemExit(f"git show {ref}:{path} failed: {out.stderr.strip()}")
    return out.stdout


def git_remote(repo: Path) -> str:
    out = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"], capture_output=True, encoding="utf-8").stdout.strip()
    return out.removesuffix(".git").split("github.com/")[-1]


# ---------- Citations: "Bartareau (2017)", from the book's own bibliography ----------
def load_citations(book: Path, ref: str) -> dict:
    """bibtex key (':' and '-' both accepted) -> 'Surname (year)' / 'A and B (year)' / 'A et al. (year)'."""
    cites = {}
    bib = (book / "ReferenceList.bib").read_text(encoding="utf-8", errors="replace")
    for entry in re.split(r"\n@", bib):
        m = re.match(r"@?\w+\{([^,]+),(.*)", entry, re.S)
        if not m:
            continue
        key, body = m.group(1).strip(), m.group(2)
        author = re.search(r"author\s*=\s*\{(.*?)\},?\s*\n", body, re.S)
        year = re.search(r"year\s*=\s*\{?(\d{4})", body)
        if not author or not year:
            continue
        raw = author.group(1).replace("~", " ")
        if re.search(r"\{\([^)]*\)\}\s*$", raw):  # a body, not people: "Centers for Disease Control and Prevention (CDC)"
            cites[key.replace(":", "-")] = f"{re.sub(r'[{}]', '', raw).strip()} ({year.group(1)})"
            continue
        names = [a.strip().replace("{", "").replace("}", "") for a in re.split(r"\s+and\s+", raw)]
        surnames = [n.split(",")[0].strip() if "," in n else n.split()[-1] for n in names if n]
        if not surnames:
            continue
        who = surnames[0] if len(surnames) == 1 else f"{surnames[0]} and {surnames[1]}" if len(surnames) == 2 else f"{surnames[0]} et al."
        cites[key.replace(":", "-")] = f"{who} ({year.group(1)})"
    return cites


def cite(key: str, cites: dict) -> str:
    if key in cites:
        return cites[key]
    m = re.fullmatch(r"(?:data-)?([A-Za-z]+?)(\d{4}).*", key)
    if m:
        return f"{m.group(1).capitalize()} ({m.group(2)})"
    return ""  # a key we can't name: dropped, never guessed


# Words after which a citation reads as part of the sentence: "by Smith (2017)", "see Smith (2017)".
NARRATIVE_BEFORE = {"by", "in", "on", "see", "from", "of", "and", "to", "with", "as", "cf", "following", "after", "e.g", "i.e"}


def cite_in_place(key: str, before: str, cites: dict) -> str:
    """A citation as the sentence around it needs it. The book's source doesn't say whether a
    citation is narrative ("Smith (2017) found") or parenthetical ("the nhanes study (CDC, 2024)"),
    so it is read from the word before: after any other lowercase word it becomes "(Who, year)";
    inside brackets "Who, year"; otherwise, as before, "Who (year)"."""
    c = cite(key, cites)
    m = re.fullmatch(r"(.*) \((\d{4})\)", c)
    if not m:
        return c
    who, year = m.groups()
    # The source before it, tags dropped (so two citations side by side read the same words before them).
    tail = re.sub(r"<[^>]+>", "", before[-300:]).rstrip()
    if tail.endswith(("(", ";")):
        return f"{who}, {year}"
    if re.search(r"[.!?:]$", tail):  # a sentence starts with it: "Houben et al. (2016) examined"
        return c
    word = re.search(r"([A-Za-z]+)$", tail)
    if word and word.group(1)[0].islower() and word.group(1) not in NARRATIVE_BEFORE:
        return f"({who}, {year})"
    return c


def dashes(text: str) -> str:
    """LaTeX's dashes in running text: '--' an en dash (Grades 6–8), '---' an em dash. Never inside maths."""
    parts = re.split(r"(\\\(.*?\\\)|\\\[.*?\\\])", text, flags=re.S)
    return "".join(p if i % 2 else re.sub(r"(?<![-!<])--(?![->])", "–", p.replace("---", "—")) for i, p in enumerate(parts))


# ---------- PreTeXt -> the small HTML the mockup shows ----------
def load_macros(book: Path, ref: str) -> dict:
    doc = git_show(book, ref, "pretext/source/meta_docinfo.ptx")
    return {name: body for name, body in re.findall(r"\\newcommand\{\\(\w+)\}\{(.*?)\}\s*$", doc, re.M)}


def fix_maths(tex: str, macros: dict) -> str:
    def swap(m):
        name = m.group(1)
        if name in macros:
            return macros[name]
        if re.fullmatch(r"[a-zA-Z]+s", name) and name not in KNOWN_TEX:
            REPORT.append(f"unknown macro \\{name}")
        return m.group(0)
    return re.sub(r"\\([a-zA-Z]+)(?![a-zA-Z])", swap, tex)


KNOWN_TEX = {"vdots", "times", "pm", "mus", "sigmas", "les", "ges", "dots", "ldots", "cdots", "bars", "hats", "abs", "texts", "ss"}


# "Table <xref/>", "Fig. <xref/>", "Tables <xref/> and <xref/>": the book names the thing
# before the reference. Its number would point at nothing the reader sees here (figures
# become a placeholder), so the word and the reference together become "the table".
_REF = r'<xref ref="(?:fig|tab|sec)[-:][^"]*"[^>]*/>'
NAMED_REF = re.compile(rf"\b(Tables?|Figures?|Figs?\.?|Sections?|Sects?\.?|Appendix|Appendices)\s*({_REF}(?:\s*(?:,|and|,\s*and)\s*{_REF})*)", re.I)
REF_NOUN = {"tab": "table", "fig": "figure", "sec": "section"}


def named_ref(m) -> str:
    word, refs = m.group(1), m.group(2)
    kind = re.search(r'ref="(fig|tab|sec)', refs).group(1)
    many = refs.count("<xref") > 1 or re.search(r"s\.?$", word, re.I) is not None
    if word.lower().startswith("append"):  # "Appendices <xref/> and <xref/>": the book's appendices
        phrase = "the appendices" if many else "the appendix"
    else:
        noun = REF_NOUN[kind] + ("s" if many else "")
        phrase = ("those " if many else "that ") + noun if kind == "sec" else "the " + noun
    # At the start of a sentence or a paragraph: "The table gives the data…".
    before = m.string[:m.start()]
    if not before.strip() or re.search(r"([.!?]|<(p|li|statement|task|introduction)\b[^>]*>)\s*$", before):
        phrase = phrase[0].upper() + phrase[1:]
    return phrase


def ptx_to_html(xml: str, ctx: dict) -> str:
    s = re.sub(r"<!--.*?-->", "", xml, flags=re.S)
    s = re.sub(r"<(solution|answer|hint|idx|fn)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(r"<(figure|image)\b.*?</\1>|<image\b[^>]*/>", '<p class="book-fig">(A figure in the book.)</p>', s, flags=re.S)
    s = re.sub(r"<m>(.*?)</m>", lambda m: "\\(" + fix_maths(m.group(1), ctx["macros"]) + "\\)", s, flags=re.S)
    s = re.sub(r"<me>(.*?)</me>", lambda m: "\\[" + fix_maths(m.group(1), ctx["macros"]) + "\\]", s, flags=re.S)
    s = re.sub(r"<md>(.*?)</md>", lambda m: "\\[\\begin{aligned}" + fix_maths(re.sub(r"</?mrow>", "", m.group(1)).replace("</mrow>", "\\\\"), ctx["macros"]) + "\\end{aligned}\\]", s, flags=re.S)

    def xref(m):
        key = m.group(1)
        before = m.string[:m.start()]
        if key.startswith("exercise-") and key in ctx["exercise_no"]:
            ch, n = ctx["exercise_no"][key]
            # "(Exercise <xref/>)" in the source: the word is there already.
            word = "" if re.search(r"Exercise\s*$", before) else "Exercise "
            return f"{word}{n}" if ch == ctx["chapter"] else f"{word}{n} of Chapter {ch}"
        for prefix, word in (("fig", "the figure"), ("tab", "the table"), ("sec", "that section"), ("exercise", "that exercise")):
            if key.startswith(prefix + "-") or key.startswith(prefix + ":"):
                return word
        return cite_in_place(key, before, ctx["cites"])
    s = re.sub(NAMED_REF, named_ref, s)
    s = re.sub(r'<xref ref="([^"]+)"[^>]*/>', xref, s)
    # "(Dunn, 1999)(Steele, 1997)" -> "(Dunn, 1999; Steele, 1997)", however many follow.
    while True:
        merged = re.sub(r"(\(\D[^()]*?, \d{4})\)\((\D[^()]*?, \d{4}\))", r"\1; \2", s)
        if merged == s:
            break
        s = merged
    s = re.sub(r"<title>(.*?)</title>", r'<p class="book-cap">\1</p>', s, flags=re.S)
    s = re.sub(r"<caption>(.*?)</caption>", r'<p class="book-cap">\1</p>', s, flags=re.S)
    for tag, (a, b) in {"q": ("“", "”"), "sq": ("‘", "’")}.items():
        s = re.sub(rf"<{tag}>(.*?)</{tag}>", rf"{a}\1{b}", s, flags=re.S)
    s = re.sub(r"<(alert|em|term)>", "<em>", s)
    s = re.sub(r"</(alert|em|term)>", "</em>", s)
    s = re.sub(r"<c>(.*?)</c>", r"<code>\1</code>", s, flags=re.S)
    s = re.sub(r"<fillin\b[^>]*/>", "____", s.replace("<ndash/>", "–").replace("<mdash/>", "—").replace("<ellipsis/>", "…"))
    s = re.sub(r'<url href="([^"]+)"[^>]*/>', r"\1", s)
    s = re.sub(r'<url href="[^"]+"[^>]*>(.*?)</url>', r"\1", s, flags=re.S)
    s = re.sub(r"<tabular\b[^>]*>", '<table class="book-table">', s).replace("</tabular>", "</table>")
    s = re.sub(r"<row\b[^>]*>", "<tr>", s).replace("</row>", "</tr>")
    s = re.sub(r"<cell\b[^>]*>", "<td>", s).replace("</cell>", "</td>")
    s = re.sub(r"<cell\b[^>]*/>", "<td></td>", s)
    s = re.sub(r"<col\b[^>]*/>", "", s)
    # Wrappers: keep what they hold.
    s = re.sub(r"</?(statement|task|introduction|conclusion|sidebyside|table|sc|acro|span|h|stack)\b[^>]*>", "", s)
    s = re.sub(r"<(p|ol|ul|li|blockquote)\b[^>]*>", r"<\1>", s)
    kept = {"p", "ol", "ul", "li", "blockquote", "em", "code", "table", "tr", "td", "sub", "sup"}
    for t in set(re.findall(r"</?([a-z]+)\b", s)) - kept:
        REPORT.append(f"tag <{t}> dropped")
    s = re.sub(r"<(/?)([a-z]+)\b([^>]*)>", lambda m: m.group(0) if m.group(2) in kept else "", s)
    # The mockup's rule: a "[Dataset: X]" line belongs to the book's software, not to a question.
    s = re.sub(r"\[\s*<em>\s*Dataset\s*</em>\s*:\s*<code>[^<]*</code>\s*\]\s*", "", s)
    s = re.sub(r"[ \t]*\n[ \t]*", " ", s)
    s = re.sub(r"\s{2,}", " ", s)
    s = re.sub(r"<p>\s*</p>", "", s)
    s = re.sub(r"\(\s*\)", "", s)  # a citation dropped from "(key)"
    return dashes(s).strip()


def plain(html_text: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html_text)
    return re.sub(r"\s+", " ", html.unescape(t)).replace(" ,", ",").replace(" .", ".").strip()


def cut(text: str, limit: int = 160) -> str:
    """Cut on a word boundary near `limit`, never inside \\( \\) maths, ending in an ellipsis."""
    if len(text) <= limit:
        return text
    out, n = [], 0
    for w in text.split(" "):
        so_far = " ".join(out)
        in_math = so_far.count("\\(") > so_far.count("\\)")
        if n + len(w) > limit and not in_math:
            break
        out.append(w)
        n += len(w) + 1
    return " ".join(out).rstrip(",;:") + "…"


# ---------- Answers: the Rmd appendix (the PreTeXt one is still an empty stub) ----------
def load_answers(book: Path, ref: str, rmd_to_xml: dict, macros: dict) -> dict:
    text = git_show(book, ref, "56-App-Answers.Rmd")
    answers, hidden = {}, False
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if 'includeEvenAnswers) "<!--"' in line:
            hidden = True
        elif 'includeEvenAnswers) "-->"' in line:
            hidden = False
        m = re.match(r"\*\*Ex\.\\ \\@ref\(exr:([^)]+)\)\.\*\*\s*(.*)", line)
        if m:
            body = [m.group(2)] if m.group(2).strip() else []
            i += 1
            while i < len(lines) and not lines[i].startswith(":::"):
                body.append(lines[i])
                i += 1
            xml_id = rmd_to_xml.get(m.group(1))
            if xml_id:
                answers[xml_id] = {"html": rmd_to_html("\n".join(body), macros), "printed": not hidden}
        i += 1
    return answers


def rmd_to_html(md: str, macros: dict) -> str:
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    md = re.sub(r"`r [^`]*`", "", md)
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    parts = re.split(r"(\$[^$]+\$)", md)
    out = []
    for p in parts:
        if p.startswith("$") and p.endswith("$") and len(p) > 1:
            out.append("\\(" + html.escape(fix_maths(p[1:-1], macros), quote=False) + "\\)")
        else:
            t = p.replace("\\ ", " ")
            for stray in re.findall(r"\\[a-zA-Z]+", t):
                REPORT.append(f"answer text: stray {stray} dropped")
            t = re.sub(r"\\[a-zA-Z]+", "", t)
            t = html.escape(t, quote=False)
            t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
            t = re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
            t = re.sub(r"\^(\w+)\^", r"<sup>\1</sup>", t)  # Rmd superscript: ^o^C
            out.append(dashes(t))
    lines = [l.strip() for l in "".join(out).splitlines() if l.strip()]
    return "<br>".join(lines)


# ---------- The book ----------
def chapter_files(main_ptx: str) -> list:
    return re.findall(r'<xi:include href="\./(ch_\d+_[^"]+\.ptx)"', main_ptx)


def exercises_block(src: str) -> str:
    """The chapter's <exercises> division, or (chapter 20) its section titled Exercises."""
    m = re.search(r"<exercises\b.*?</exercises>", src, re.S)
    if m:
        return m.group(0)
    m = re.search(r'<section xml:id="[^"]*exercises[^"]*">.*?</section>', src, re.S)
    return m.group(0) if m else ""


def top_exercises(block: str) -> list:
    """(xml:id, inner xml) for each exercise directly in the block, in order."""
    out = []
    for m in re.finditer(r'<exercise xml:id="([^"]+)"[^>]*>(.*?)</exercise>', block, re.S):
        out.append((m.group(1), m.group(2)))
    return out


def quick_items(block: str) -> dict:
    """How many things a quick review asks, and of what kind. An exercise that lists
    statements to call true or false counts each statement; any other counts once."""
    k, all_tf = 0, True
    for ex in re.findall(r"<exercise\b.*?</exercise>", block, re.S):
        body = re.sub(r"<(solution|answer)\b.*?</\1>", "", ex, flags=re.S)
        said = " ".join(re.findall(r"<(?:solution|answer)\b.*?</(?:solution|answer)>", ex, re.S))
        lst = re.search(r"<ol\b.*?</ol>", body, re.S)
        if lst and re.search(r"true.{0,30}false", plain(body), re.I | re.S):
            k += len(re.findall(r"<li\b", lst.group(0)))
        else:
            k += 1
            all_tf = all_tf and bool(re.search(r"<p>\s*(true|false)\b", said, re.I))
    return {"k": k, "kind": "true/false statements" if all_tf else "questions"}


def bank_question_checks(bank_root: Path, rel_path: str) -> dict:
    xml = (bank_root / rel_path).read_text(encoding="utf-8")
    qv = re.search(r"<questionvariables>\s*<text>(.*?)</text>", xml, re.S)
    qt = re.search(r"<questiontext[^>]*>\s*<text>(.*?)</text>", xml, re.S)
    sf = re.search(r"<specificfeedback[^>]*>\s*<text>(.*?)</text>", xml, re.S)
    sf_text = re.sub(r"<!\[CDATA\[|\]\]>", "", sf.group(1)).strip() if sf else ""
    return {
        "varies": bool(qv and "rand(" in qv.group(1)),
        "seeds": len(re.findall(r"<deployedseed>", xml)),
        "specific": bool(sf_text),
        "feedbackInText": bool(qt and "[[feedback:" in qt.group(1)),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", required=True, help="the book's local clone (e.g. SRM-Textbook)")
    ap.add_argument("--ref", default="origin/main")
    args = ap.parse_args()
    book = Path(args.book)
    ref = args.ref

    main_ptx = git_show(book, ref, "pretext/source/main.ptx")
    title = re.search(r"<book\b[^>]*>\s*<title>(.*?)</title>", main_ptx, re.S).group(1).strip()
    front = git_show(book, ref, "pretext/source/meta_frontmatter.ptx")
    author = re.search(r"<personname>(.*?)</personname>", front).group(1).strip()
    publication = git_show(book, ref, "pretext/publication/publication.ptx")
    server = re.search(r'<stack server="https?://([^"/]+)', publication).group(1)

    planning = book / "stack-planning"
    evaluation = {r["xml_id"]: r for r in csv.DictReader(io.open(planning / "evaluation.csv", encoding="utf-8"))}
    rmd_to_xml = {r["rmd_id"]: x for x, r in evaluation.items() if r["rmd_id"]}

    # The SRM bank: its mockup ids come from banks.js (found by repo, never by position),
    # its files from the local clone in question_banks.json.
    banks_js = BANKS_JS.read_text(encoding="utf-8")
    real_banks = json.loads(banks_js[banks_js.index("["):banks_js.rstrip().rindex(";")])
    srm = next((b for b in real_banks if b["repo"] == BANK_REPO), None)
    bank_root = next((Path(b.path) for b in list_known_banks() if Path(b.path).is_dir() and git_remote(Path(b.path)) == BANK_REPO), None)
    if not srm or not bank_root:
        raise SystemExit(f"{BANK_REPO} isn't in banks.js or question_banks.json: run extract_banks.py first.")
    by_path = {q["path"]: q for q in srm["questions"]}

    ctx = {"macros": load_macros(book, ref), "cites": load_citations(book, ref), "exercise_no": {}}
    files = chapter_files(main_ptx)
    sources = {f: git_show(book, ref, f"pretext/source/{f}") for f in files}
    # First pass: every exercise's number, so "Exercise [ref]" reads "Exercise 10".
    for f in files:
        n = int(re.match(r"ch_(\d+)", f).group(1))
        for k, (xml_id, _) in enumerate(top_exercises(exercises_block(sources[f])), 1):
            ctx["exercise_no"][xml_id] = (n, k)

    chapters, checks, unmapped = [], {}, []
    for f in files:
        src = sources[f]
        n = int(re.match(r"ch_(\d+)", f).group(1))
        ctx["chapter"] = n
        head = re.search(r'<chapter xml:id="([^"]+)"[^>]*>\s*<title>(.*?)</title>', src, re.S)
        quick = None
        rq = re.search(r"<reading-questions\b.*?</reading-questions>", src, re.S)
        if rq:
            quick = quick_items(rq.group(0))
            rq_id = re.match(r'<reading-questions xml:id="([^"]+)"', rq.group(0))
            quick["id"] = rq_id.group(1) if rq_id else f"quick-{n}"
            inner = re.sub(r"^<reading-questions\b[^>]*>\s*(<title>.*?</title>)?|</reading-questions>$", "", rq.group(0), flags=re.S)
            quick["full"] = ptx_to_html(re.sub(r"</?exercise\b[^>]*>", "", inner), ctx)
        exercises = []
        for k, (xml_id, inner) in enumerate(top_exercises(exercises_block(src)), 1):
            ev = evaluation.get(xml_id)
            if not ev:
                unmapped.append(xml_id)
                continue
            ex_title = re.match(r"\s*<title>(.*?)</title>", inner, re.S)
            body = inner[ex_title.end():] if ex_title else inner
            full = ptx_to_html(body, ctx)
            q = None
            if ev["existing_stack_question"]:
                path = f"questions/{ev['existing_stack_question']}/{ev['existing_stack_question'].split('/')[-1]}.xml"
                bq = by_path.get(path)
                if bq:
                    q = bq["id"]
                    checks[q] = bank_question_checks(bank_root, path)
                else:
                    REPORT.append(f"{xml_id}: bank question {path} not in banks.js")
            ex = {"n": k, "id": xml_id, "tier": ev["tier"], "topic": ev["family"], "text": cut(plain(full)), "full": full, "q": q}
            if ex_title:
                ex["title"] = plain(ptx_to_html(ex_title.group(1), ctx))
            # What a STACK exercise can't hold (PreTeXt allows only title, introduction, stack,
            # conclusion): putting a question in its place removes these, so the change says so.
            drops = [t for t in ("hint", "answer", "solution") if re.search(rf"<{t}\b", inner)]
            if drops:
                ex["drops"] = drops
            exercises.append(ex)
        # bookdown's part marker, left in some chapter titles by the conversion: "(PART) Collecting data".
        ch_title = re.sub(r"^\(PART\)\s*", "", plain(ptx_to_html(head.group(2), ctx)))
        chapters.append({"n": n, "id": head.group(1), "title": ch_title, "file": f, "quick": quick, "exercises": exercises})

    in_book = []
    for r in csv.DictReader(io.open(book / "pretext/assets/stack/correspondence.csv", encoding="utf-8")):
        stem = r["stack_file"].removesuffix(".xml")
        pr, state = PULLS.get(stem, (None, "none"))
        in_book.append({"file": r["stack_file"], "label": r["stack_label"], "chapter": int(r["chapter"]), "xmlId": r["exercise_xml_id"],
                        "content": r["content"], "issue": int(r["github_issue"]) if r["github_issue"] else None, "pr": pr, "state": state})

    answers = load_answers(book, ref, rmd_to_xml, ctx["macros"])
    data = {
        "repo": BOOK_REPO, "title": title, "author": author, "bankRepo": BANK_REPO, "stackServer": server,
        "assessed": "3 Sep", "read": "6 Oct", "ref": ref,
        "chapters": chapters, "topics": TOPICS, "inBook": in_book, "answers": answers, "checks": checks, "fit": FIT,
    }
    n_ex = sum(len(c["exercises"]) for c in chapters)
    tiers = {t: sum(1 for c in chapters for e in c["exercises"] if e["tier"] == t) for t in "ABCD"}
    print(f"{title} by {author}: {len(chapters)} chapters, {n_ex} exercises {tiers}, {sum(1 for c in chapters if c['quick'])} quick reviews, "
          f"{len(answers)} answers, {len(checks)} mapped bank questions, {len(in_book)} questions in or waiting for the book")
    if unmapped:
        print(f"not in the evaluation, left out: {unmapped}")
    for line in sorted(set(REPORT)):
        print("report:", line)
    header = ("/* GENERATED by tools/extract_book.py from the local clone of PreTeXtBooks/SRM-Textbook (its fetched main, its\n"
              "   stack-planning/ files) and the SRM bank's clone. Do not edit by hand: re-run the script. Real: the book, its\n"
              "   chapters, exercises, tiers, answers and checks; the pull-request states are as checked by hand on 6 Oct. */\n")
    OUT.write_text(header + "MK.book = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
