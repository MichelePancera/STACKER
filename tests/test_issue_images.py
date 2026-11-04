"""
agents/issue_images.py: images attached to a GitHub issue or its comments,
read into text once and kept (Michele, 2026-10-23). No network and no billed
call here: every test hands in its own fetcher and reader.
"""

import io

import pytest

from agents import issue_images
from agents.issue_images import (
    image_sources_in_html, images_in, kept_transcription, read_image, readable_image, with_images,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
ADDRESS = "https://github.com/user-attachments/assets/1b2c-photo"
SIGNED = "https://private-user-images.githubusercontent.com/7/42-1b2c.png?jwt=abc"


class Reader:
    """Stands in for the image reader (one billed call each in real life)."""

    def __init__(self, text="Find the gradient of the line through A(1, 2) and B(3, 8)."):
        self.text, self.calls = text, []

    def __call__(self, data, name):
        self.calls.append((data, name))
        return self.text


def test_finds_markdown_and_html_images_in_order():
    text = (f'Exercise:\n<img width="300" alt="ex3.png" src="{ADDRESS}" />\n'
            "and ![second](https://github.com/user-attachments/assets/ffff) here.")
    assert images_in(text) == [("ex3.png", ADDRESS), ("second", "https://github.com/user-attachments/assets/ffff")]
    assert images_in("No pictures, only a [link](https://example.org).") == []


def test_reads_the_signed_addresses_from_githubs_html():
    html = f'<p><a href="x"><img src="{SIGNED}" alt="ex3.png"></a> <img data-canonical-src="https://e.org/a.png" src="https://camo.githubusercontent.com/z"></p>'
    assert image_sources_in_html(html) == [SIGNED, "https://camo.githubusercontent.com/z"]


def test_a_text_without_images_is_untouched_and_github_is_not_asked():
    def no_html():
        raise AssertionError("the HTML is fetched only when there is an image")

    assert with_images(["Just words.", ""], no_html) == ["Just words.", ""]


def test_an_image_is_read_from_its_signed_address_and_kept():
    reader, fetched = Reader(), []

    def fetcher(address):
        fetched.append(address)
        return PNG

    texts = with_images([f"See ![ex3.png]({ADDRESS})", "a comment"], lambda: [f'<img src="{SIGNED}">', ""],
                        reader=reader, fetcher=fetcher)
    assert texts[0].startswith(f"See ![ex3.png]({ADDRESS})")
    assert '[Image "ex3.png", transcribed by AI]\nFind the gradient' in texts[0] and texts[0].endswith("[End of image]")
    assert texts[1] == "a comment"
    assert fetched == [SIGNED], "a private repo's image answers only at its signed address"
    assert kept_transcription(ADDRESS) == reader.text


def test_a_kept_image_costs_nothing_the_second_time():
    first = Reader()
    with_images([f"![ex3.png]({ADDRESS})"], lambda: [f'<img src="{SIGNED}">'], reader=first, fetcher=lambda a: PNG)

    def no_html():
        raise AssertionError("every image is kept: no need to ask GitHub")

    again = Reader("something else")
    texts = with_images([f"![ex3.png]({ADDRESS})"], no_html, reader=again, fetcher=lambda a: PNG)
    assert again.calls == [] and first.text in texts[0]


def test_an_image_that_cant_be_fetched_is_named_not_kept_and_the_text_goes_through():
    def fails(address):
        raise RuntimeError("GitHub answered 404")

    texts = with_images([f"Text first. ![ex3.png]({ADDRESS})"], lambda: [""], reader=Reader(), fetcher=fails)
    assert texts[0].startswith("Text first.")
    assert '[Image "ex3.png" on GitHub: it could not be read (GitHub answered 404)' in texts[0]
    assert kept_transcription(ADDRESS) is None, "the next read tries again"


def test_no_html_still_tries_each_image_at_its_own_address():
    fetched = []

    def no_html():
        raise RuntimeError("gh: not logged in")

    with_images([f"![a]({ADDRESS})"], no_html, reader=Reader(), fetcher=lambda a: fetched.append(a) or PNG)
    assert fetched == [ADDRESS]


def test_the_block_names_the_image_by_its_file_when_the_alt_text_says_nothing():
    block = read_image("image", "https://example.org/pics/graph.png", reader=Reader("y = 2x"), fetcher=lambda a: PNG)
    assert block.startswith('[Image "graph.png", transcribed by AI]')


def test_a_gif_is_converted_for_the_reader_and_an_svg_refused():
    Image = pytest.importorskip("PIL.Image")
    out = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(out, format="GIF")
    converted = readable_image(out.getvalue())
    assert converted.startswith(b"\xff\xd8\xff"), "a JPEG the reader takes"
    assert readable_image(PNG) == PNG, "a PNG goes as it is"
    with pytest.raises(issue_images.ImageRefused):
        readable_image(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")


def test_the_kept_transcriptions_live_in_the_test_folder(tmp_path):
    read_image("ex", ADDRESS, reader=Reader(), fetcher=lambda a: PNG)
    assert (tmp_path / "issue-images" / issue_images.CACHE_FILE).is_file()
