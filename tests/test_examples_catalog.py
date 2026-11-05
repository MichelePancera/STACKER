"""
The examples catalog (agents/examples_catalog.py, 2026-11-04): one entry per example question, its
features read by code from its own fields, its fields kept for the docs reader, and the finder's index
holding the tags and never the fields.
"""

import os

from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.examples_catalog import (
    LIBRARY_FOLDER, description_of, examples_from_library, index_text, load_catalog, save_catalog, tags_of,
)
from agents.question_assembler import assemble_xml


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
    from agents.examples_catalog import Example, buildable
    examples = {name: Example(name, name, "level", tags) for name, tags in (
        ("reveal", ["input:algebraic", "input:boolean", "block:reveal"]),   # one box it builds is enough
        ("graph", ["input:algebraic", "block:jsxgraph"]),                   # a block it can't write isn't
        ("parsons", ["input:parsons", "block:parsons"]),
        ("strings", []),                                                    # no box: how a text is shown
    )}
    assert sorted(buildable(examples, ["algebraic", "radio"], {"if", "reveal"})) == ["reveal", "strings"]


def test_a_library_becomes_a_catalog_and_its_index_names_the_tags_only(tmp_path):
    xml = assemble_xml(parse_author_fields(FIELDS_FORMAT_EXAMPLE), "Differentiate a quadratic").replace(
        "<text>Differentiate a quadratic</text>", "<text><![CDATA[Differentiate a quadratic]]></text>", 1)
    folder = tmp_path / LIBRARY_FOLDER / "Doc-Examples" / "Calculus"
    os.makedirs(folder)
    (folder / "derivative.xml").write_text(xml, encoding="utf-8")
    (folder / "other.xml").write_text('<quiz><question type="multichoice"><name><text>x</text></name></question></quiz>',
                                      encoding="utf-8")

    examples, unreadable = examples_from_library(str(tmp_path))
    assert [e.id for e in examples] == ["Doc-Examples/Calculus/derivative"] and unreadable == 0, \
        "only STACK questions are examples"
    example = examples[0]
    assert example.level == "STACK's documentation example" and "input:algebraic" in example.tags
    assert example.title == "Differentiate a quadratic", "a title in CDATA is read without its wrapper"
    assert "QUESTIONVARIABLES:" in example.fields

    path = str(tmp_path / "catalog.json")
    save_catalog(examples, path)
    catalog = load_catalog(path)
    index = index_text(catalog)
    assert "`Doc-Examples/Calculus/derivative`" in index and "input:algebraic" in index
    assert "QUESTIONVARIABLES" not in index, "the finder sees the tags, never the fields"
    assert load_catalog(str(tmp_path / "none.json")) == {}, "no catalog built: no examples, no error"
