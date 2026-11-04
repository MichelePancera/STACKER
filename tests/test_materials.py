"""
agents/materials.py: the person's own materials, shared in a bank's
materials/ folder or private on this computer (Michele, 2026-10-12), read by
the Planner and the Concierge as text. Shared ones run on the real throwaway
git bank (conftest's `bank`); private ones in conftest's sandboxed
MATERIALS_DIR. No model: an image's reader is a fake.
"""

import io
import json
import os
import subprocess
import zipfile

import pytest

from agents import materials
from agents.materials import (
    MAX_PAGES_PER_READ,
    PAGE_CHARS,
    MaterialRefused,
    add_material,
    clean_filename,
    docx_text,
    execute_material_tool,
    list_materials,
    pdf_pages,
    private_dir,
    remove_material,
    text_pages,
)


def make_pdf(pages: list) -> bytes:
    """A real PDF with one line of Helvetica text per page, built by hand (no PDF-writing library needed)."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        content_number = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_number} 0 R >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def make_docx(paragraphs: list) -> bytes:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def _fake_reader(data, name):
    return f"Esercizio letto da {name}: calcola la matrice inversa."


# --- Text out of each kind of file -------------------------------------------------------


def test_a_pdf_reads_page_by_page():
    assert pdf_pages(make_pdf(["Capitolo 3: matrici", "Esercizio 4: inversa"])) == ["Capitolo 3: matrici", "Esercizio 4: inversa"]


def test_a_broken_pdf_is_refused_in_plain_words():
    with pytest.raises(MaterialRefused, match="readable PDF"):
        pdf_pages(b"%PDF-1.4 this is not really a pdf")


def test_a_word_file_reads_a_line_per_paragraph():
    assert docx_text(make_docx(["Primo paragrafo", "Secondo"])) == "Primo paragrafo\nSecondo"
    with pytest.raises(MaterialRefused, match="Word document"):
        docx_text(b"not a zip")


def test_plain_text_is_cut_into_pages_at_line_breaks():
    line = "x" * 100
    pages = text_pages("\n".join([line] * 100))  # about 10,100 characters
    assert len(pages) == 3 and all(len(p) <= PAGE_CHARS for p in pages)
    assert "\n".join(pages).count(line) == 100  # nothing lost
    assert text_pages("") == [""]
    assert [len(p) for p in text_pages("y" * (PAGE_CHARS + 5))] == [PAGE_CHARS, 5]  # one huge line is cut


def test_a_file_name_keeps_letters_of_any_language_and_refuses_other_kinds():
    assert clean_filename("C:\\Users\\me\\Esercizi è più.pdf") == "Esercizi è più.pdf"
    assert clean_filename("../../evil name?.md") == "evil name_.md"
    with pytest.raises(MaterialRefused, match="PDF, Word"):
        clean_filename("virus.exe")


# --- Private materials -----------------------------------------------------------------


def test_private_materials_live_in_the_sandboxed_folder_and_show_in_every_bank(bank):
    add_material(b"Appunti sul determinante.", "appunti.md", "private", bank)

    assert os.path.isfile(os.path.join(private_dir(), "appunti.md"))
    assert [m.name for m in list_materials(bank)] == ["private/appunti.md"]
    assert [m.name for m in list_materials(None)] == ["private/appunti.md"]  # no bank at all: still there


def test_an_image_is_read_once_when_added_and_its_text_is_kept_beside_it(bank):
    calls = []

    def reader(data, name):
        calls.append(name)
        return _fake_reader(data, name)

    add_material(b"\xff\xd8\xff fake jpeg", "foto.jpg", "private", bank, transcribe=reader)

    assert calls == ["foto.jpg"]
    assert [m.name for m in list_materials(bank)] == ["private/foto.jpg"]  # the kept text isn't a material of its own
    out = execute_material_tool("read_material", {"name": "private/foto.jpg"}, bank)
    assert "calcola la matrice inversa" in out
    assert calls == ["foto.jpg"]  # reading again bills nothing


def test_an_image_the_reader_refuses_is_not_added(bank):
    from agents.attachments import ImageRefused

    def reader(data, name):
        raise ImageRefused("Only PNG and JPEG images can be read.")

    with pytest.raises(MaterialRefused, match="Only PNG and JPEG"):
        add_material(b"x", "foto.png", "private", bank, transcribe=reader)
    assert list_materials(bank) == []


def test_a_broken_pdf_or_an_empty_or_huge_file_is_refused_before_it_is_stored(bank, monkeypatch):
    with pytest.raises(MaterialRefused):
        add_material(b"%PDF nope", "libro.pdf", "private", bank)
    with pytest.raises(MaterialRefused, match="empty"):
        add_material(b"", "a.txt", "private", bank)
    monkeypatch.setattr(materials, "MAX_MATERIAL_BYTES", 10)
    with pytest.raises(MaterialRefused, match="too big"):
        add_material(b"x" * 11, "a.txt", "private", bank)
    assert list_materials(bank) == []


def test_removing_a_private_image_removes_its_kept_text_too(bank):
    add_material(b"img", "foto.png", "private", bank, transcribe=_fake_reader)
    remove_material("private/foto.png", bank)
    assert os.listdir(private_dir()) == []


# --- Shared materials: the bank's materials/ folder on main --------------------------------


def _origin_files(bank):
    return subprocess.run(["git", "ls-tree", "-r", "--name-only", "origin/main"], cwd=bank,
                          capture_output=True, text=True, check=True).stdout.split()


def test_a_shared_material_is_one_commit_on_main_by_the_person_and_readable_at_once(bank):
    add_material(make_pdf(["Capitolo 3", "Esercizio 4: trova l'inversa"]), "cap3.pdf", "shared", bank)

    assert "materials/cap3.pdf" in _origin_files(bank)
    author = subprocess.run(["git", "log", "-1", "--format=%an|%s", "origin/main"], cwd=bank,
                            capture_output=True, text=True, check=True).stdout.strip()
    assert author.endswith("|Add material cap3.pdf") and not author.startswith("Concierge|")
    assert [m.name for m in list_materials(bank)] == ["shared/cap3.pdf"]
    assert "Esercizio 4: trova l'inversa" in execute_material_tool("read_material", {"name": "shared/cap3.pdf", "pages": "2"}, bank)


def test_a_shared_image_commits_its_text_with_it_and_removing_it_removes_both(bank):
    add_material(b"img", "lavagna.png", "shared", bank, transcribe=_fake_reader)
    assert {"materials/lavagna.png", "materials/lavagna.png.txt"} <= set(_origin_files(bank))
    assert [m.name for m in list_materials(bank)] == ["shared/lavagna.png"]

    remove_material("shared/lavagna.png", bank)
    assert not [f for f in _origin_files(bank) if f.startswith("materials/")]


def test_shared_come_before_private_in_the_menu(bank):
    add_material(b"note", "zeta.txt", "private", bank)
    add_material(b"note", "alfa.txt", "shared", bank)
    assert [m.name for m in list_materials(bank)] == ["shared/alfa.txt", "private/zeta.txt"]


# --- The tools, as an agent sees them ------------------------------------------------------


def test_the_menu_lists_each_material_with_its_pages_and_says_when_there_are_none(bank):
    assert "no materials yet" in execute_material_tool("read_material", {"name": "menu"}, bank)
    add_material(make_pdf(["a", "b", "c"]), "libro.pdf", "private", bank)
    add_material(b"img", "foto.png", "private", bank, transcribe=_fake_reader)
    menu = execute_material_tool("read_material", {"name": "menu"}, bank)
    assert "- private/foto.png: 1 page (an image, as its text)" in menu
    assert "- private/libro.pdf: 3 pages" in menu


def test_a_scanned_pdf_is_flagged_in_the_menu(bank, monkeypatch):
    monkeypatch.setattr(materials, "pdf_pages", lambda data: ["", ""])
    path = os.path.join(private_dir(), "scansione.pdf")
    os.makedirs(private_dir(), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"%PDF")
    assert "scanned: no text to read" in execute_material_tool("read_material", {"name": "menu"}, bank)


def test_reading_pages_numbers_them_and_says_what_is_left(bank):
    add_material(make_pdf([f"Pagina {n}" for n in range(1, 15)]), "lungo.pdf", "private", bank)

    first = execute_material_tool("read_material", {"name": "private/lungo.pdf"}, bank)
    assert "--- Page 1 of 14 ---\nPagina 1" in first and f"Page {MAX_PAGES_PER_READ} of 14" in first
    assert "Page 11 of 14" not in first and "4 more page(s) after page 10" in first

    some = execute_material_tool("read_material", {"name": "private/lungo.pdf", "pages": "12-20"}, bank)
    assert "Pagina 12" in some and "Pagina 14" in some


@pytest.mark.parametrize("pages, words", [("0", "aren't in"), ("5-2", "aren't in"), ("abc", "isn't a page"), ("99", "has 3 pages")])
def test_a_bad_page_request_comes_back_as_an_error_the_agent_can_fix(bank, pages, words):
    add_material(make_pdf(["a", "b", "c"]), "breve.pdf", "private", bank)
    out = execute_material_tool("read_material", {"name": "private/breve.pdf", "pages": pages}, bank)
    assert out.startswith("Error:") and words in out


def test_an_unknown_name_points_to_the_menu(bank):
    out = execute_material_tool("read_material", {"name": "private/nope.pdf"}, bank)
    assert out.startswith("Error:") and "menu" in out


def test_a_bare_file_name_finds_the_one_material_with_it(bank):
    """Regression (round of 2026-10-12): the Planner asked for 'ESERCIZI_GeometriaAffine.pdf',
    was refused, and ran out of tool rounds before it read the PDF."""
    add_material(b"Esercizio 5: rette sghembe", "ESERCIZI.txt", "private", bank)
    add_material(b"uno", "doppio.txt", "private", bank)
    add_material(b"due", "doppio.txt", "shared", bank)

    assert "rette sghembe" in execute_material_tool("read_material", {"name": "ESERCIZI.txt"}, bank)
    both = execute_material_tool("read_material", {"name": "doppio.txt"}, bank)
    assert both.startswith("Error:") and "shared/doppio.txt" in both and "private/doppio.txt" in both


def test_search_ignores_case_and_accents_and_ranks_pages_with_more_of_the_words_first(bank):
    add_material(b"Il metodo di Gram-Schmidt.\n" + "riempitivo\n".encode() * 500 + "PERCHÉ la base è ortonormale".encode(),
                 "note.md", "private", bank)
    add_material(make_pdf(["Esercizio: applica Gram-Schmidt perche serve una base"]), "es.pdf", "shared", bank)

    out = execute_material_tool("search_materials", {"query": "Gram-Schmidt perché"}, bank)

    lines = [line for line in out.splitlines() if line.startswith("- ")]
    assert lines[0].startswith("- shared/es.pdf, page 1 (3 of 3 words)")
    assert any(line.startswith("- private/note.md, page 2") for line in lines)  # "PERCHÉ" found as "perche"
    assert "No page" in execute_material_tool("search_materials", {"query": "zzzz"}, bank)
    assert execute_material_tool("search_materials", {"query": " "}, bank).startswith("Error:")


def test_a_broken_material_is_an_error_line_not_a_crash(bank, monkeypatch):
    add_material(b"note", "a.txt", "private", bank)
    monkeypatch.setattr(materials, "text_pages", lambda text: 1 / 0)
    materials._PAGES_CACHE.clear()
    assert execute_material_tool("read_material", {"name": "private/a.txt"}, bank) == \
        "Error: the material couldn't be read (ZeroDivisionError)."


# --- The agents have them ------------------------------------------------------------------


def test_the_planner_reads_materials_of_its_own_bank(bank):
    from agents.planner import PLANNER_TOOLS, _planner_executor

    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)
    assert {"read_material", "search_materials"} <= {tool["name"] for tool in PLANNER_TOOLS}
    execute = _planner_executor(bank, signal_executor=None)
    assert "Teorema spettrale" in execute("read_material", {"name": "shared/teo.txt"})
    assert "shared/teo.txt" in execute("search_materials", {"query": "spettrale"})


def test_the_concierge_reads_materials_of_the_bank_it_names(bank):
    import agents.question_banks as question_banks
    from agents.concierge import build_concierge_tools, build_tool_executor

    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Algebra", "path": bank}], f)
    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)

    (tool,) = [t for t in build_concierge_tools() if t["name"] == "read_material"]
    assert tool["input_schema"]["required"] == ["bank_name", "name"]
    execute, _ = build_tool_executor()
    assert "shared/teo.txt: 1 page" in execute("read_material", {"bank_name": "Algebra", "name": "menu"})
    assert execute("read_material", {}).startswith("Error:")


# --- Every agent knows the materials are there, and can read them (Michele, 2026-10-23) ---------------


def test_the_names_line_names_every_material_and_nothing_when_there_is_none(bank):
    assert materials.names_line(bank) == "", "no materials: not a word in the agents' openings"
    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)
    add_material(b"appunti", "appunti.md", "private", bank)
    assert materials.names_line(bank) == \
        "The person's materials (read_material, search_materials): shared/teo.txt, private/appunti.md."


def test_a_missing_bank_folder_still_shows_the_private_materials(tmp_path):
    add_material(b"appunti", "appunti.md", "private", None)
    missing = str(tmp_path / "no-such-bank")
    assert "private/appunti.md" in execute_material_tool("read_material", {"name": "menu"}, missing)
    assert "private/appunti.md" in materials.names_line(missing)


def test_the_author_reads_materials_of_its_own_bank(bank):
    from agents import author

    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)
    assert {"read_material", "search_materials", "read_issue"} <= {tool["name"] for tool in author.AUTHOR_TOOLS}
    execute = author._tool_executor(bank)
    assert "Teorema spettrale" in execute("read_material", {"name": "shared/teo.txt"})
    assert "shared/teo.txt" in execute("search_materials", {"query": "spettrale"})


def test_the_concierge_searches_materials_of_the_bank_it_names(bank):
    import agents.question_banks as question_banks
    from agents.concierge import build_concierge_tools, build_tool_executor

    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Algebra", "path": bank}], f)
    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)
    (tool,) = [t for t in build_concierge_tools() if t["name"] == "search_materials"]
    assert tool["input_schema"]["required"] == ["bank_name", "query"]
    execute, _ = build_tool_executor()
    assert "shared/teo.txt" in execute("search_materials", {"bank_name": "Algebra", "query": "spettrale"})


def test_the_planner_and_the_author_are_told_the_materials_names_up_front(bank, monkeypatch):
    from agents import authoring_loop, planning_session

    add_material(b"Teorema spettrale", "teo.txt", "shared", bank)
    monkeypatch.setattr(planning_session, "fetch_issue_context_block", lambda ref, bank_root=None: "THE ISSUE")
    assert planning_session._issue_and_materials("#4", bank) == \
        "THE ISSUE\n\nThe person's materials (read_material, search_materials): shared/teo.txt."
    tail = authoring_loop._join_reference_sections("", "", materials.names_line(bank))
    assert tail == "The person's materials (read_material, search_materials): shared/teo.txt."
