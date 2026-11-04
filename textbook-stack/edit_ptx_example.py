"""edit_ptx_example.py -- SRM-Textbook's own instance of the PTX-editing tool used to embed a
batch of STACK questions into a PreTeXt book (see the `stackify-textbook` command). This is a
WORKED EXAMPLE, not a shared library: the Q table below is specific to SRM-Textbook's own
chapters and exercise ids. For a new book, copy this whole file into that book clone's own
`stack-planning/` folder and rewrite Q for its exercises -- the reusable part is the mechanism
(exercise_xml/apply/write_csv/commit_msg/pr_title/pr_body), not this table's content.

Run from the root of the book clone:

    python stack-planning/edit_ptx.py apply <key>      edit the chapter's .ptx file
    python stack-planning/edit_ptx.py csv              write pretext/assets/stack/correspondence.csv
    python stack-planning/edit_ptx.py file <key>       print the .ptx file the key edits
    python stack-planning/edit_ptx.py chapter <key>    print the chapter's xml:id (for a subset build)
    python stack-planning/edit_ptx.py commit-msg <key> print the commit message
    python stack-planning/edit_ptx.py pr-title <key>   print the pull-request title
    python stack-planning/edit_ptx.py pr-body <key>    print the pull-request body
    python stack-planning/edit_ptx.py keys             list the keys in chapter order

A key is the STACK file's basename, e.g. ch03-quick-review (file stack/ch03-quick-review.xml,
label stk-ch03-quick-review). Everything the script knows about a question is in the table Q
below, so adding a question means adding one row there.
"""
import csv
import sys

# the PR body carries an emoji; the Windows console default (cp1252) cannot print it.
# newline="\n" stops Windows turning every printed line ending into CR LF, which would
# leave a stray CR on branch names and file names read back by the shell.
sys.stdout.reconfigure(encoding="utf-8", newline="\n")

SRC = "pretext/source"
STACK_DIR = "pretext/assets/stack"
NL = "\n"

# One row per STACK question.
#   file        the chapter's .ptx file
#   chapter_id  the chapter's xml:id, for a subset build
#   block       xml:id of the <reading-questions> whose content is replaced
#               (None = inline exercise replacing the LearningApps link, see LEARNINGAPPS)
#   ex_id       xml:id of the new <exercise> (kept from the original where it had one)
#   title       the exercise's title
#   intro       one sentence shown above the STACK question (may contain <xref/> to the bibliography)
#   items       what the question holds, for the correspondence file and the PR
#   replaces    what the original was, for the correspondence file
#   issue       the requester's GitHub issue number
Q = {
    "ch02-quick-review": dict(
        chapter=2, file="ch_02_rqs.ptx", chapter_id="ch-02-rqs", block="reading-questions-rqs",
        ex_id="rq-netball-poci", title="Quick review",
        intro="Eight true-or-false statements about one research question. Answer them all, then submit.",
        items="8 true/false statements", replaces="reading question rq-netball-poci", issue=8),
    "ch02-units": dict(
        chapter=2, file="ch_02_rqs.ptx", chapter_id="ch-02-rqs", block=None,
        ex_id="ex-units-obs-analysis", title="Units of observation and analysis",
        intro="Two questions about a study in primary schools. Choose one option for each, then submit.",
        items="2 multiple-choice questions",
        replaces="LearningApps activity https://learningapps.org/watch?v=pmy2wjmun22", issue=5),
    "ch03-quick-review": dict(
        chapter=3, file="ch_03_research_design_overview.ptx", chapter_id="ch-03-research-design-overview",
        block="reading-questions-ch03", ex_id="rq-bicycle-cargo", title="Quick review",
        intro='Seven true-or-false statements about the electric-bicycle study of <xref ref="martnes2023physical"/>. Answer them all, then submit.',
        items="7 true/false statements", replaces="reading question rq-bicycle-cargo", issue=10),
    "ch04-quick-review": dict(
        chapter=4, file="ch_04_research_design_types.ptx", chapter_id="sec-research-design",
        block="reading-questions-ch04", ex_id="rq-research-design-types", title="Quick review",
        intro='Five true-or-false statements about types of research study, the first about <xref ref="fraboni2018red"/>. Answer them all, then submit.',
        items="5 true/false statements", replaces="reading question rq-research-design-types", issue=13),
    "ch05-quick-review": dict(
        chapter=5, file="ch_05_research_design_ethics.ptx", chapter_id="ch-05-research-design-ethics",
        block="reading-questions-ch05", ex_id="rq-ethics", title="Quick review",
        intro="Seven true-or-false statements about research ethics. Answer them all, then submit.",
        items="7 true/false statements", replaces="reading question rq-ethics", issue=14),
    "ch06-quick-review": dict(
        chapter=6, file="ch_06_research_design_sampling.ptx", chapter_id="ch-06-research-design-sampling",
        block="reading-questions-ch06", ex_id="rq-sampling", title="Quick review",
        intro="Three true-or-false statements about sampling. Answer them all, then submit.",
        items="3 true/false statements", replaces="reading question rq-sampling", issue=17),
    "ch07-quick-review": dict(
        chapter=7, file="ch_07_research_design_internal.ptx", chapter_id="ch-07-research-design-internal",
        block="sec-chap7-quick-review", ex_id="rq-apple-bruising", title="Quick review",
        intro='Nine true-or-false statements about the apple-bruising study of <xref ref="doosti2016development"/>. Answer them all, then submit.',
        items="9 true/false statements", replaces="reading question without xml:id (apple bruising)", issue=20),
    "ch08-quick-review": dict(
        chapter=8, file="ch_08_research_design_limitations.ptx", chapter_id="ch-08-research-design-limitations",
        block="sec-chap9-quick-review", ex_id="rq-limitations", title="Quick review",
        intro="Four true-or-false statements about the limitations of studies. Answer them all, then submit.",
        items="4 true/false statements", replaces="reading question without xml:id (validity)", issue=21),
    "ch09-quick-review": dict(
        chapter=9, file="ch_09_collect.ptx", chapter_id="ch-09-collect",
        block="sec-chap10-quick-review", ex_id="rq-collecting-data", title="Quick review",
        intro="Three multiple-choice questions about questionnaire wording and two true-or-false statements. Answer them all, then submit.",
        items="3 multiple-choice questions and 2 true/false statements",
        replaces="five reading questions without xml:id (3 MCQ, 2 true/false)", issue=22),
    "ch10-quick-review": dict(
        chapter=10, file="ch_10_describing_variables.ptx", chapter_id="ch-10-describing-variables",
        block="sec-chap11-quick-review", ex_id="ch10-rq", title="Quick review",
        intro='Five true-or-false statements about the variables recorded by <xref ref="benetou2020diet"/>. Answer them all, then submit.',
        items="5 true/false statements", replaces="reading question ch10-rq", issue=24),
    "ch11-quick-review": dict(
        chapter=11, file="ch_11_summary_quant.ptx", chapter_id="sec-summarise-quant-data",
        block="sec-summarise-quant-quick-review", ex_id="ch11-rq", title="Quick review",
        intro="Eleven true-or-false statements about summarising quantitative data. Answer them all, then submit.",
        items="11 true/false statements", replaces="reading question ch11-rq", issue=29),
}

LEARNINGAPPS = "learningapps.org/watch?v=pmy2wjmun22"

# Things worth telling the reviewer that only apply to one question.
NOTES = {
    "ch07-quick-review": 'The static version had the answers leaking into the statement text ("[True]", "[False; extraneous]"); the STACK version has none of that, and the exercise now has an xml:id.',
    "ch08-quick-review": 'The static version had the answers leaking into the statement text ("[True]", "[False]"); the STACK version has none of that, and the exercise now has an xml:id.',
    "ch09-quick-review": "The five separate reading questions (three multiple choice, two true/false) become one STACK question with five parts, so the block keeps one exercise and gains an xml:id.",
    "ch11-quick-review": 'Statement 6 read "Another name for the median is Q_2 - Q_3" in the .ptx (a conversion slip); the STACK question uses the book\'s original wording, "Another name for the median is Q_2".',
    "ch02-units": "This is an inline exercise at the end of the section, in the place of the LearningApps link; the two questions and the correct answers are those given in the issue.",
}


def exercise_xml(key, q, nl):
    """The <exercise> that replaces the static block: title, one-line introduction, the STACK element."""
    lines = [
        f'    <exercise xml:id="{q["ex_id"]}">',
        f'      <title>{q["title"]}</title>',
        "      <introduction>",
        f'        <p>{q["intro"]}</p>',
        "      </introduction>",
        f'      <stack label="stk-{key}" source="stack/{key}.xml"/>',
        "    </exercise>",
    ]
    return nl.join(lines)


def apply(key):
    q = Q[key]
    path = f"{SRC}/{q['file']}"
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    # the .ptx files use Windows line endings; keep whatever the file already uses
    NL = "\r\n" if "\r\n" in text else "\n"
    new = exercise_xml(key, q, NL)
    if q["block"] is None:
        # inline: replace the <p>...</p> holding the LearningApps link
        at = text.index(LEARNINGAPPS)
        start = text.rindex("<p>", 0, at)
        end = text.index("</p>", at) + len("</p>")
        # the <p> already sits at 4-space indent, so drop our own leading indent on the first line
        text = text[:start] + new.lstrip() + text[end:]
    else:
        # replace everything between the block's <title> line and </reading-questions>
        open_tag = f'<reading-questions xml:id="{q["block"]}">'
        b = text.index(open_tag)
        t = text.index("</title>", b) + len("</title>")
        e = text.index("</reading-questions>", t)
        text = text[:t] + NL + NL + new + NL + NL + "  " + text[e:]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print(f"edited {path}: exercise {q['ex_id']} -> stack/{key}.xml")


def write_csv():
    """The correspondence file: one row per STACK question, in chapter order.
    Identical in every branch, so the branches merge cleanly in any order."""
    path = f"{STACK_DIR}/correspondence.csv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator=NL)
        w.writerow(["stack_file", "stack_label", "chapter", "ptx_file", "exercise_xml_id",
                    "replaces", "content", "github_issue"])
        for key, q in Q.items():
            w.writerow([f"{key}.xml", f"stk-{key}", q["chapter"], q["file"], q["ex_id"],
                        q["replaces"], q["items"], q["issue"]])
    print(f"wrote {path} ({len(Q)} rows)")


def subject(key):
    q = Q[key]
    if key == "ch02-units":
        return "Chapter 2 units of observation and analysis"
    return f"Chapter {q['chapter']} quick review"


def commit_msg(key):
    q = Q[key]
    what = "the LearningApps link" if key == "ch02-units" else "the static quick-review block"
    return NL.join([
        f"{subject(key)}: replace {what} with a STACK question",
        "",
        f"Adds pretext/assets/stack/{key}.xml ({q['items']}, one mark each, feedback on",
        f"every item, worked summary after submission) and points the {q['ex_id']} exercise",
        f"in {q['file']} at it. Adds the correspondence file that maps every original",
        "exercise to its STACK file.",
        "",
        f"Closes #{q['issue']}",
        "",
        "Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>",
    ])


def pr_title(key):
    return f"{subject(key)} as a STACK question"


def pr_body(key):
    q = Q[key]
    what = ("the LearningApps link at the end of the units section" if key == "ch02-units"
            else f"the static quick-review block of Chapter {q['chapter']}")
    stack_el = f'<stack label="stk-{key}" source="stack/{key}.xml"/>'
    lines = [
        f"Replaces {what} with a STACK question, as asked in #{q['issue']}.",
        "",
        f"- `pretext/assets/stack/{key}.xml`: the question ({q['items']}, one mark each). "
        "Every item gives feedback that states the right answer and the reason; a worked summary "
        "in the chapter's own words appears after submission. It renders and passes all of its own "
        "test cases on a local STACK-API and is import-safe for Moodle as well.",
        f"- `pretext/source/{q['file']}`: the `{q['ex_id']}` exercise now holds `{stack_el}` "
        "with a one-line introduction, in place of the static content.",
        "- `pretext/assets/stack/correspondence.csv`: maps every original exercise to its STACK file. "
        "It is the same file in all eleven STACK pull requests, so they merge cleanly in any order.",
        "",
        "The statements and answers come from the book's R Markdown source and agree with the issue.",
    ]
    if key in NOTES:
        lines += ["", NOTES[key]]
    lines += [
        "",
        "To see it: build the HTML (the publication file already points at the Edinburgh test STACK "
        "server) and open the chapter; the question renders in place and grades in the browser.",
        "",
        f"Closes #{q['issue']}",
        "",
        "🤖 Generated with [Claude Code](https://claude.com/claude-code)",
    ]
    return NL.join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "keys":
        print(NL.join(Q))
    elif cmd == "csv":
        write_csv()
    else:
        key = sys.argv[2]
        if cmd == "apply":
            apply(key)
        elif cmd == "file":
            print(Q[key]["file"])
        elif cmd == "chapter":
            print(Q[key]["chapter_id"])
        elif cmd == "commit-msg":
            print(commit_msg(key))
        elif cmd == "pr-title":
            print(pr_title(key))
        elif cmd == "pr-body":
            print(pr_body(key))
        else:
            sys.exit(f"unknown command {cmd}")
