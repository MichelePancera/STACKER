"""
The examples catalog (agents/examples_catalog.py, 2026-11-04): one entry per example question, its
features read by code from its own fields, its fields kept for the docs reader, and the finder's index
holding the tags and never the fields. Since 2026-11-05 it reads STACK's whole library minus its
documentation examples, says where each example sits (topic), under which licence and from which file,
keeps its fields compact, and can show its variables as the Small-steps Maxima author writes them.
"""

import json
import os

from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.examples_catalog import (
    BY_NC, BY_SA, LIBRARY_FOLDER, LIBRARY_SOURCES, Example, compact_fields, description_of, examples_from_library,
    fields_as_steps, folder_label, index_text, load_catalog, save_catalog, tags_of, topic_of,
)
from agents.moodle_import_defaults import make_import_safe
from agents.question_assembler import assemble_xml
from agents.small_steps_format import variable_rows


def test_the_features_are_read_by_code_from_the_fields():
    fields = ("QUESTIONTEXT:\n<p>Pick one: [[input:ans1]]</p>\n[[reveal input=\"ans1\" value=\"1\"]]x[[/reveal]]\n"
              "[[if test=\"b\"]]y[[/if]]\n\nQUESTIONVARIABLES:\na: rand_with_step(1,9,2);\nb: rand(3);\n"
              "p: plot(x^2,[x,-1,1]);\n\nINPUT ans1:\nTYPE: radio\nTANS: ta1\n\n"
              "PRT prt1:\nNODE 0:\nTEST: NumRelative\nSANS: ans1\n")
    assert tags_of(fields) == ["input:radio", "test:NumRelative", "block:if", "block:reveal",
                               "rand:rand", "rand:rand_with_step", "plot", "boxes:1"]
    assert description_of(fields) == "Pick one: x y"


def test_a_maxima_list_is_no_block_and_a_node_without_a_test_is_algequiv():
    """The catalog of 2026-11-04: Radio tagged `block:diff`, and 63 of 92 examples without a test tag."""
    fields = ("QUESTIONTEXT:\n<p>[[input:ans1]]</p>\n\nQUESTIONVARIABLES:\nta: [[diff(p,x),true],[p,false]];\n\n"
              "INPUT ans1:\nTYPE: radio\nTANS: ta\n\n"
              "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: diff(p,x)\nNODE 1:\nTEST: FacForm\nSANS: ans1\n")
    assert tags_of(fields) == ["input:radio", "test:AlgEquiv", "test:FacForm", "boxes:1"]


def test_a_pipeline_s_index_holds_the_examples_it_could_learn_from():
    examples = {name: Example(name, name, "level", tags) for name, tags in (
        ("reveal", ["input:algebraic", "input:boolean", "block:reveal"]),   # one box it builds is enough
        ("graph", ["input:algebraic", "block:jsxgraph"]),                   # a block it can't write isn't
        ("parsons", ["input:parsons", "block:parsons"]),
        ("strings", []),                                                    # no box: how a text is shown
    )}
    from agents.examples_catalog import buildable
    assert sorted(buildable(examples, ["algebraic", "radio"], {"if", "reveal"})) == ["reveal", "strings"]


# --- The sources: STACK's whole library, minus what isn't meant as an example ------------------------

def test_the_library_s_collections_are_sources_and_its_documentation_examples_are_not():
    folders = {folder: licence for folder, _level, licence in LIBRARY_SOURCES}
    assert set(folders) == {"Features", "Templates", "Topics", "Algebra-Refresher", "Calculus-Refresher",
                            "Introductory-Mathematics", "HELM"}
    assert "Doc-Examples" not in folders and "Syntax_practice" not in folders, \
        "STACK's docs: Doc-Examples 'are not intended as exemplar questions'"
    assert folders["HELM"] == BY_NC == "CC BY-NC 4.0", "HELM is non-commercial (STACK's License.md)"
    assert {licence for folder, licence in folders.items() if folder != "HELM"} == {BY_SA}


def test_a_catalog_built_before_helm_was_left_out_reads_without_it(tmp_path):
    """Issue #52 (Michele, 2026-11-05): HELM left out; the catalog on disk was built with it, on 2026-11-05."""
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps([{"id": "HELM/q", "title": "h", "level": "l", "licence": BY_NC},
                                {"id": "Topics/q", "title": "t", "level": "l", "licence": BY_SA}]), encoding="utf-8")
    assert list(load_catalog(str(path))) == ["Topics/q"]


def _library_question(title: str, seeds: int = 0) -> str:
    """A STACK question file as the library stores it: every input setting written out, as Moodle exports."""
    xml = make_import_safe(assemble_xml(parse_author_fields(FIELDS_FORMAT_EXAMPLE), title)).replace(
        f"<text>{title}</text>", f"<text><![CDATA[{title}]]></text>", 1)
    return xml.replace("</question>", "<deployedseed>12</deployedseed>\n" * seeds + "</question>", 1)


def test_a_library_becomes_a_catalog_with_topic_licence_source_and_quality(tmp_path):
    library = tmp_path / LIBRARY_FOLDER
    files = {
        "Topics/LinearAlgebra/Matrix-Calculations/derivative.xml": _library_question("Differentiate", seeds=3),
        "HELM/Course_quiz_22_1-basic-concepts-of-eigenvalues-and-eigenvectors/top/Default-for-22-1/q.xml":
            _library_question("HELM 22.1"),
        "Calculus-Refresher/CR_Diff_01/basic.xml": _library_question("Basic"),
        "Doc-Examples/Calculus/left-out.xml": _library_question("Left out"),
        "Topics/Algebra/other.xml": '<quiz><question type="multichoice"><name><text>x</text></name></question></quiz>',
    }
    for relative, text in files.items():
        os.makedirs(library / os.path.dirname(relative), exist_ok=True)
        (library / relative).write_text(text, encoding="utf-8")
    (library / "Calculus-Refresher/CR_Diff_01/gitsync_category.xml").write_text(
        '<quiz><question type="category"><category><text>top/x</text></category>'
        '<info format="moodle_auto_format"><text>Derivatives of basic functions</text></info></question></quiz>',
        encoding="utf-8")

    examples, unreadable = examples_from_library(str(tmp_path))
    by_id = {e.id: e for e in examples}
    assert unreadable == []
    assert sorted(by_id) == [
        "Calculus-Refresher/CR_Diff_01/basic",
        "Topics/LinearAlgebra/Matrix-Calculations/derivative",
    ], "only STACK questions, none from Doc-Examples, and none from HELM (non-commercial, issue #52)"

    topics = by_id["Topics/LinearAlgebra/Matrix-Calculations/derivative"]
    assert topics.topic == "Topics › Linear algebra › Matrix calculations"
    assert topics.licence == "CC BY-SA 4.0" and topics.level == "STACK library collection"
    assert topics.source == "Topics/LinearAlgebra/Matrix-Calculations/derivative.xml", "the file, for attribution"
    assert topics.title == "Differentiate", "a title in CDATA is read without its wrapper"
    assert (topics.qtests, topics.seeds) == (2, 3)
    assert topics.fingerprint == ["test:AlgEquiv"], "rand and rand_with_prohib are plumbing"
    assert "input:algebraic" in topics.tags and "QUESTIONVARIABLES:" in topics.fields

    assert topic_of("HELM/Course_quiz_22_1-basic-concepts-of-eigenvalues-and-eigenvectors/top/Default-for-22-1"
                    .split("/"), {}) == "HELM › 22.1 Basic concepts of eigenvalues and eigenvectors",         "HELM's sections are still named, for the day it may come back"
    assert by_id["Calculus-Refresher/CR_Diff_01/basic"].topic == "Calculus refresher › Derivatives of basic functions", \
        "a folder named by a code takes its category's description"

    # Compact: the box shows what its author chose (FORBIDWORDS: diff, INSERTSTARS: 1), not STACK's defaults.
    box = topics.fields.split("INPUT ans1:\n", 1)[1].split("\n\n", 1)[0]
    assert box.splitlines() == ["TYPE: algebraic", "TANS: ta1", "ANSWERTEST: AlgEquiv", "FORBIDWORDS: diff",
                                "INSERTSTARS: 1"]

    path = str(tmp_path / "catalog.json")
    save_catalog(examples, path)
    catalog = load_catalog(path)
    assert catalog[topics.id] == topics, "every new field survives the round trip"
    index = index_text(catalog)
    assert "`Topics/LinearAlgebra/Matrix-Calculations/derivative`" in index and "input:algebraic" in index
    assert "QUESTIONVARIABLES" not in index, "the finder sees the tags, never the fields"
    assert load_catalog(str(tmp_path / "none.json")) == {}, "no catalog built: no examples, no error"


def test_a_question_whose_tests_alone_cant_be_shown_is_kept_without_them():
    """12 library questions (three of them Topics' eigenvalue questions) were lost on 2026-11-05 to a test's answer note."""
    from agents.examples_catalog import _fields_view
    from agents.question_model import QuestionModel

    def render(model):
        if model.qtests:
            raise ValueError("Qtest 1 can't be represented as an editable spec (a non-conventional answer note)")
        return "QUESTIONTEXT:\nx\n"

    assert _fields_view(QuestionModel(raw_xml="", qtests=["a test"]), render) == "QUESTIONTEXT:\nx\n"


def test_a_catalog_written_before_the_new_fields_still_reads(tmp_path):
    path = tmp_path / "old.json"
    path.write_text(json.dumps([{"id": "Doc-Examples/Reveal", "title": "Reveal", "level": "STACK's documentation example",
                                 "tags": ["block:reveal"], "description": "d", "fields": "f",
                                 "a_key_from_a_newer_build": 1}]), encoding="utf-8")
    example = load_catalog(str(path))["Doc-Examples/Reveal"]
    assert (example.topic, example.licence, example.source, example.fingerprint, example.qtests, example.seeds) == \
        ("", "", "", [], 0, 0)
    assert example.tags == ["block:reveal"]


# --- Topic labels --------------------------------------------------------------------------------------

def test_a_topic_is_the_readable_path_of_the_folders_with_the_technical_ones_dropped():
    assert topic_of(["Topics", "LinearAlgebra", "Matrix-Calculations"]) == "Topics › Linear algebra › Matrix calculations"
    assert topic_of(["Algebra-Refresher", "15-Quadratic-equations"]) == "Algebra refresher › 15 Quadratic equations"
    assert topic_of(["HELM", "Course_quiz_22_1-basic-concepts-of-eigenvalues-and-eigenvectors", "top",
                     "Default-for-22-1"]) == "HELM › 22.1 Basic concepts of eigenvalues and eigenvectors"
    assert topic_of(["HELM", "Course_quiz_17-2-polar-coordinates", "top", "Default-for-17-2"]) == "HELM › 17.2 Polar coordinates"
    assert topic_of(["HELM", "Course", "top", "30-33-Questions-not-in-quizzes", "30-1-Rounding-error-and-conditioning"]) == \
        "HELM › 30.1 Rounding error and conditioning"
    assert topic_of(["Introductory-Mathematics", "Week-01---Quadratic-functions-and-their-graphs"]) == \
        "Introductory mathematics › Week 01 Quadratic functions and their graphs"
    assert topic_of(["Calculus-Refresher", "CR_Int_14"], {"Calculus-Refresher/CR_Int_14": "Integration by substitution"}) == \
        "Calculus refresher › Integration by substitution"
    assert folder_label("First-Order-ODE") == "First order ODE", "an acronym stays as it is"
    assert folder_label("EigenVectVal") == "Eigenvalues and eigenvectors"
    assert folder_label("CR_Diff_01") == "CR diff 01", "a code without its description is still shown"


# --- Compact fields ------------------------------------------------------------------------------------

def test_compact_fields_drop_the_box_settings_at_stack_s_default_and_the_empty_ones():
    fields = ("QUESTIONTEXT:\nx\n\nINPUT ans1:\nTYPE: parsons\nTANS: ta\nANSWERTEST: AlgEquiv\nBOXSIZE: 15\n"
              "STRICTSYNTAX: 1\nSYNTAXHINT: \nFORBIDWORDS: \nMUSTVERIFY: 0\nSHOWVALIDATION: 0\nOPTIONS: \n\n"
              "PRT prt1:\nNODE 0:\nTANS: 0\nTRUESCORE: 1\n\nQTEST 1:\nINPUT ans1: ta\nEXPECT prt1: NODE0-T\n")
    assert compact_fields(fields) == (
        "QUESTIONTEXT:\nx\n\nINPUT ans1:\nTYPE: parsons\nTANS: ta\nANSWERTEST: AlgEquiv\nMUSTVERIFY: 0\n"
        "SHOWVALIDATION: 0\n\nPRT prt1:\nNODE 0:\nTANS: 0\nTRUESCORE: 1\n\nQTEST 1:\nINPUT ans1: ta\nEXPECT prt1: NODE0-T\n"), \
        "only the box's settings change; the PRT and the tests are left as they are"
    parsed = parse_author_fields("QUESTIONVARIABLES:\na: 1;\n\n" + compact_fields(fields))
    assert parsed.inputs[0].options == {"mustverify": "0", "showvalidation": "0"}, "compact fields still parse"


# --- Variables as the Small-steps Maxima author writes them --------------------------------------------

def test_fields_as_steps_writes_one_row_per_variable_with_its_comment_as_what_it_is():
    fields = ("QUESTIONTEXT:\n<p>{@p@}; a | b</p>\n\n"
              "QUESTIONVARIABLES:\n"
              "/* Randomisation */\n"
              "a: rand(5)+1; /* the leading coefficient */\n"
              "b:rand_with_prohib(-5,5,[0]);\n"
              "p: expand(\n  a*(x-b)^2\n);\n"
              "s: \"one; two | three\";\n"
              "f(x) := a*x^2;\n"
              "[c, d]: [1, 2];\n"
              "stack_include_contrib(\"x.mac\");\n"
              "q: /* the vertex */ [b, 0]; r: 2;\n"
              "e: |x|>0;\n"
              "\n"
              "GENERALFEEDBACK:\nkeep: this; as it is;\n\n"
              "PRT prt1:\nFEEDBACKVARIABLES:\nsa: ratsimp(ans1-p);\nNODE 0:\nTANS: p\n")
    assert fields_as_steps(fields) == (
        "QUESTIONTEXT:\n<p>{@p@}; a | b</p>\n\n"
        "QUESTIONVARIABLES:\n"
        "/* Randomisation */\n"
        "a | rand(5)+1 | the leading coefficient\n"
        "b | rand_with_prohib(-5,5,[0]) |\n"
        "p | expand( a*(x-b)^2 ) |\n"
        "s | \"one; two | three\" |\n"
        "f(x) := a*x^2;\n"
        "[c, d]: [1, 2];\n"
        "stack_include_contrib(\"x.mac\");\n"
        "q | [b, 0] | the vertex\n"
        "r | 2 |\n"
        "e | abs(x)>0 |\n"
        "\n"
        "GENERALFEEDBACK:\nkeep: this; as it is;\n\n"
        "PRT prt1:\nFEEDBACKVARIABLES:\nsa | ratsimp(ans1-p) |\nNODE 0:\nTANS: p\n")


def test_the_rows_read_back_as_the_same_maxima():
    """What fields_as_steps writes is what the Small-steps Maxima author writes: variable_rows reads it back."""
    rows = fields_as_steps("QUESTIONVARIABLES:\na: rand(5)+1; /* the coefficient */\nf(x) := a*x;\n"
                           "m: matrix([1,2],\n  [3,4]);\n\nGENERALFEEDBACK:\n").split("\n\n")[0].split("\n", 1)[1]
    code, meanings = variable_rows(rows)
    assert code == "a: rand(5)+1;\nf(x) := a*x;\nm: matrix([1,2], [3,4]);"
    assert meanings == {"a": "the coefficient"}


def _read_back(block: str) -> str:
    """A variables block through fields_as_steps and back through variable_rows, as the Maxima it gives."""
    rows = fields_as_steps(f"QUESTIONVARIABLES:\n{block}\n\nGENERALFEEDBACK:\n").split("\n\n")[0].split("\n", 1)[1]
    return variable_rows(rows)[0]


def test_every_statement_reads_back_whole_even_the_ones_a_row_cannot_hold():
    """
    Review, 2026-11-05: 11 of the real catalog's 2,814 variables blocks lost part of their Maxima when read
    back: a `%name` row variable_rows could not read (HELM 3.3), a string over several lines spread over
    several rows (Features' Free-text_input), and STACK's `|x|` cut at its bars (HELM 2.7, 3.5, Topics).
    """
    # A `%name` is not a name a row may start with: the statement stays as written, and reads back whole.
    assert _read_back("%eqn: (x+cc)*(x+bb);\neqn: %eqn=0;") == "%eqn: (x+cc)*(x+bb);\neqn: %eqn=0;"
    # A string holding a line break stays as written, over its lines, and the next statement is a row again.
    assert _read_back('ta1: "line one;\nline two";\nb: 1;') == 'ta1: "line one;\nline two";\nb: 1;'
    # STACK reads `|x|` as abs(x): the row says abs, nested and side by side.
    assert _read_back("cfn1:|var-2|;\nexp5:|var|>0;\nr: c*ln(|v+n1|)-d;\nw: ||a|-|b||;\nx: |a|*|b|;") == (
        "cfn1: abs(var-2);\nexp5: abs(var)>0;\nr: c*ln(abs(v+n1))-d;\nw: abs(abs(a)-abs(b));\nx: abs(a)*abs(b);")
    assert fields_as_steps("QUESTIONVARIABLES:\nf(x) := |x|; /* the size */\n") == (
        "QUESTIONVARIABLES:\nf(x) := abs(x); /* the size */\n"), "a function definition gets abs too, comment kept"
    # A `|` inside a string is text: the row keeps it, and it reads back.
    assert _read_back('s: "a | b";') == 's: "a | b";'
    # Bars that don't pair up can't be read as abs: the statement is left as STACK has it.
    assert fields_as_steps("QUESTIONVARIABLES:\ne: |x;\n") == "QUESTIONVARIABLES:\ne: |x;\n"


def test_fields_as_steps_leaves_fields_without_variables_untouched():
    fields = "QUESTIONTEXT:\nx\n\nQUESTIONVARIABLES:\n\nGENERALFEEDBACK:\ny\n"
    assert fields_as_steps(fields) == fields
    assert fields_as_steps("") == ""


def test_fields_as_steps_ends_a_statement_at_a_line_break_as_stack_does():
    """
    401 of the library's questions write one variable a line with no `;`, which STACK reads; cut only at
    `;`, HELM's whole block became one row (2026-11-05). A line that ends with an operator, a comma or an
    open bracket, or whose next line starts with an operator, goes on.
    """
    fields = ("QUESTIONTEXT:\nx\n\nQUESTIONVARIABLES:\np: 0.991 + 0.001*rand(7)\nn: 5 + rand(4) /* the sample */\n"
              "s: p +\n  n\nL: [1,\n 2]\nt: n\n - 1\n\nGENERALFEEDBACK:\ny\n")
    block = fields_as_steps(fields).split("QUESTIONVARIABLES:\n", 1)[1].split("\n\nGENERALFEEDBACK:", 1)[0]
    rows = [line for line in block.splitlines() if line.strip()]
    assert rows[0] == "p | 0.991 + 0.001*rand(7) |"
    assert rows[1] == "n | 5 + rand(4) | the sample"
    assert rows[2].startswith("s | p + n") and rows[3].startswith("L | [1, 2]") and rows[4].startswith("t | n - 1")
    assert len(rows) == 5
    variables = variable_rows(block)[0]
    assert all(name in variables for name in ("p:", "n:", "s:", "L:", "t:"))
