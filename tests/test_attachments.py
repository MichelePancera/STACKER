"""
agents/attachments.py and the `images` argument it uses on the backends
(plan decision 41, 2026-10-12: an attached image becomes text once, every
agent stays text-only). No network: the reader's backend is a fake, and the
router's concrete backends are swapped out.
"""

import base64
from dataclasses import dataclass

import anthropic
import pytest

from agents import attachments
from agents.attachments import (
    ANTHROPIC_READER,
    JPEG,
    MAX_IMAGE_BYTES,
    PNG,
    READER_INSTRUCTIONS,
    XAI_READER,
    ImageRefused,
    display_name,
    image_block,
    media_type_of,
    reader_model,
    transcribe_image,
    with_images,
)
from agents.backend import ImageInput, _anthropic_user_content
from agents.backend_router import RoutingBackend
from agents.openai_backend import _build_messages

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"rest of a png"
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"rest of a jpeg"


# --- Which images are sent ---------------------------------------------------


def test_png_and_jpeg_are_told_from_their_first_bytes():
    assert media_type_of(PNG_BYTES) == PNG
    assert media_type_of(JPEG_BYTES) == JPEG


@pytest.mark.parametrize("data, words", [
    (b"", "empty"),
    (b"GIF89a....", "Only PNG and JPEG"),
    (b"%PDF-1.7", "Only PNG and JPEG"),
    (JPEG_BYTES + b"x" * MAX_IMAGE_BYTES, "too big"),
], ids=["empty", "gif", "pdf", "too-big"])
def test_an_image_the_reader_cant_send_is_refused_in_plain_words(data, words):
    with pytest.raises(ImageRefused, match=words):
        media_type_of(data)


# --- Which model reads it ----------------------------------------------------


def test_sonnet_reads_with_an_anthropic_key_even_when_there_is_an_xai_key_too():
    assert reader_model({"ANTHROPIC_API_KEY": "a", "XAI_API_KEY": "x"}) == ANTHROPIC_READER == "claude-sonnet-5"


def test_grok_reads_with_only_an_xai_key():
    assert reader_model({"XAI_API_KEY": "x"}) == XAI_READER == "grok-4.6"


def test_no_key_is_refused_before_any_call():
    with pytest.raises(ImageRefused, match="Anthropic or an xAI key"):
        reader_model({})


def test_both_reader_models_are_ones_the_registry_says_read_images():
    from agents import model_registry

    assert model_registry.reads_images(ANTHROPIC_READER)
    assert model_registry.reads_images(XAI_READER)
    assert not model_registry.reads_images("gpt-oss-120b")
    assert model_registry.reads_images("kimi-k3.1-pro")  # OpenRouter lists image input


# --- The call ----------------------------------------------------------------


@dataclass
class _Reply:
    text: str


class _FakeBackend:
    def __init__(self, text="Esercizio 1. Calcola \\(\\int_0^1 x\\,dx\\)."):
        self.text = text
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return _Reply(self.text)


def test_the_reader_gets_the_agreed_instructions_and_the_image_and_is_not_a_chat_turn():
    backend = _FakeBackend()

    text = transcribe_image(JPEG_BYTES, "C:/photos/es1.jpg", backend=backend)

    assert text == "Esercizio 1. Calcola \\(\\int_0^1 x\\,dx\\)."
    (call,) = backend.calls
    assert call["system_prompt"] == READER_INSTRUCTIONS
    assert call["images"] == [ImageInput(data=JPEG_BYTES, media_type=JPEG)]
    assert call["agent_label"] == "reader"
    assert call["emit_event"] != "message"  # never shown as a chat bubble
    assert "es1.jpg" in call["user_message"] and "photos" not in call["user_message"]


def test_the_agreed_instructions_keep_their_latex_delimiters():
    # Written with Michele; a lost backslash would tell the reader "( )".
    assert "\\( \\) or \\[ \\]" in READER_INSTRUCTIONS
    assert "Do not solve, correct or comment on the exercise." in READER_INSTRUCTIONS


def test_a_refused_image_bills_nothing():
    backend = _FakeBackend()
    with pytest.raises(ImageRefused):
        transcribe_image(b"GIF89a", "x.gif", backend=backend)
    assert backend.calls == []


def test_an_empty_transcription_is_an_error_not_an_empty_block():
    with pytest.raises(ImageRefused, match="no text"):
        transcribe_image(PNG_BYTES, "x.png", backend=_FakeBackend(text="  \n"))


# --- What the agent sees -----------------------------------------------------


def test_the_block_marks_where_the_transcription_starts_and_ends_and_who_wrote_it():
    assert image_block("C:\\Users\\me\\es 1.jpg", " Testo \n") == (
        '[Image "es 1.jpg", transcribed by AI]\nTesto\n[End of image]'
    )


def test_a_file_name_cant_break_the_block_s_first_line():
    assert display_name('a"b\nc.png') == "a'b c.png"
    assert display_name("") == "image"


def test_the_message_is_the_typed_text_then_each_block():
    assert with_images("Make a STACK question from this.", ["[Image A]", "[Image B]"]) == (
        "Make a STACK question from this.\n\n[Image A]\n\n[Image B]"
    )
    assert with_images("  ", ["[Image A]"]) == "[Image A]"


def test_the_command_line_prints_only_the_block_on_stdout(monkeypatch, tmp_path, capsys):
    path = tmp_path / "es.png"
    path.write_bytes(PNG_BYTES)

    def fake_transcribe(data, filename):
        print("streamed reply")  # what the real backend prints while streaming
        return "Testo"

    monkeypatch.setattr(attachments, "transcribe_image", fake_transcribe)

    assert attachments.main([str(path)]) == 0
    out, err = capsys.readouterr()
    assert out.strip() == '[Image "es.png", transcribed by AI]\nTesto\n[End of image]'
    assert "streamed reply" in err


# --- The backends' `images` argument -------------------------------------------


def test_anthropic_content_puts_the_images_before_the_text():
    content = _anthropic_user_content("read it", [ImageInput(PNG_BYTES, PNG)])
    assert content == [
        {"type": "image", "source": {"type": "base64", "media_type": PNG,
                                     "data": base64.b64encode(PNG_BYTES).decode("ascii")}},
        {"type": "text", "text": "read it"},
    ]
    assert _anthropic_user_content("just text", None) == "just text"


def test_openai_compatible_content_sends_images_as_data_urls():
    messages = _build_messages("SYS", None, None, "read it", [ImageInput(JPEG_BYTES, JPEG)])
    assert messages[-1] == {"role": "user", "content": [
        {"type": "text", "text": "read it"},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(JPEG_BYTES).decode("ascii")}},
    ]}
    assert _build_messages("SYS", None, None, "plain")[-1] == {"role": "user", "content": "plain"}


class _Delegate:
    def __init__(self):
        self.kwargs = None

    def generate(self, **kwargs):
        self.kwargs = kwargs
        raise RuntimeError("stop here")  # the router's forwarding is all this checks


def test_the_router_refuses_an_image_for_a_text_only_model_before_any_call(monkeypatch):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    router = RoutingBackend(model="gpt-oss-120b")
    delegate = _Delegate()
    monkeypatch.setattr(router, "_select_backend", lambda: delegate)

    with pytest.raises(ValueError, match="can't read images"):
        router.generate(system_prompt="s", user_message="u", images=[ImageInput(PNG_BYTES, PNG)])
    assert delegate.kwargs is None


def test_the_router_passes_images_on_only_when_there_are_some(monkeypatch):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    router = RoutingBackend(model="claude-sonnet-5")
    delegate = _Delegate()
    monkeypatch.setattr(router, "_select_backend", lambda: delegate)

    with pytest.raises(RuntimeError):
        router.generate(system_prompt="s", user_message="u", images=[ImageInput(PNG_BYTES, PNG)])
    assert delegate.kwargs["images"] == [ImageInput(PNG_BYTES, PNG)]

    with pytest.raises(RuntimeError):
        router.generate(system_prompt="s", user_message="u")
    assert "images" not in delegate.kwargs  # a backend written before images never sees it
