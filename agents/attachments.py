"""
An image attached to a chat message (a photo of a paper exercise, a
screenshot), turned into text ONCE, when it is attached.

WHY TEXT, NOT THE IMAGE ITSELF (plan decision 41, Michele, 2026-10-12):
not every model in agents/model_registry.py reads images (gpt-oss-120b, for
one, is text-only), and the project stays model-agnostic. So one model that
does read images writes the exercise out as text and LaTeX, the person can
read and correct that text before sending, and every agent after that sees
only text: any model can run them. The other option, sending the image to
agents whose model reads images, would be better for diagrams but would make
the behaviour depend on the model.

WHICH MODEL READS IT: Claude Sonnet 5 when there is an Anthropic key
(Michele, 2026-10-12: better at handwriting and maths notation than Haiku,
about 1-2 cents an image), otherwise Grok 4.6 with an xAI key.

THE SHAPE AN AGENT SEES: the person's message, then one block per image:

    [Image "photo.jpg", transcribed by AI]
    ...the transcription...
    [End of image]

Used by the web app's /api/transcribe route (the paperclip, paste and drop
in the chat) and, for live tests, from the command line:

    python -m agents.attachments PHOTO.jpg [MORE.png ...]

which prints each block, ready to paste into a message. Each image is one
billed call.
"""

import contextlib
import os
import re
import sys
from typing import Optional

from agents.backend import ImageInput
from agents.session import current_session

# What the reader is told. Written with Michele (2026-10-12): approved as
# drafted, change it only together with him.
READER_INSTRUCTIONS = """Transcribe this image of a mathematics exercise into plain text,
with every formula in LaTeX between \\( \\) or \\[ \\].
Keep the original language, numbering and parts (a), (b), ...
Describe any figure, graph or table in words as [Figure: ...],
giving every value it shows.
Mark anything you cannot read as [illegible].
Do not solve, correct or comment on the exercise."""

# PNG and JPEG only: the two types both Anthropic and xAI take (xAI takes no
# others). The web page re-encodes anything else, and shrinks big photos,
# before sending (webapp/web/src/chat/attachments.ts).
PNG, JPEG = "image/png", "image/jpeg"

# Anthropic's limit is 5 MB per image as sent, i.e. base64, which is 4/3 of
# the file's bytes; xAI's is higher. A phone photo shrunk by the page to
# 2000 px is well under this.
MAX_IMAGE_BYTES = 3_750_000

# The models that read images, by provider (Michele, 2026-10-12).
ANTHROPIC_READER = "claude-sonnet-5"
XAI_READER = "grok-4.6"


class ImageRefused(ValueError):
    """An image the reader won't send, with the reason in plain words for the person."""


def media_type_of(data: bytes) -> str:
    """PNG or JPEG, told from the file's first bytes (a name or a browser's label can be wrong); ImageRefused otherwise."""
    if not data:
        raise ImageRefused("The image is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageRefused(
            f"The image is too big ({len(data) / 1_000_000:.1f} MB; at most {MAX_IMAGE_BYTES / 1_000_000:.2f} MB). "
            f"Send a smaller copy."
        )
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    raise ImageRefused("Only PNG and JPEG images can be read. Save it as one of those and attach it again.")


def reader_model(environ=None) -> str:
    """
    The model that reads images for whoever is working now: Claude Sonnet 5
    with an Anthropic key (the session's own, or the environment's), Grok
    4.6 with only an xAI key. ImageRefused with neither.
    """
    environ = os.environ if environ is None else environ
    if current_session().api_key or environ.get("ANTHROPIC_API_KEY"):
        return ANTHROPIC_READER
    if environ.get("XAI_API_KEY"):
        return XAI_READER
    raise ImageRefused("Reading an image needs an Anthropic or an xAI key. Add one in Settings.")


def transcribe_image(data: bytes, filename: str = "image", backend=None) -> str:
    """
    The image's text, as the reader wrote it (one billed call). `backend`
    is for tests; the real one is built for the reader model at low effort
    (copying text out of a picture needs no long thinking). The call is
    journaled with the other calls (agents/backend_router.py), under the
    label "reader".
    """
    media_type = media_type_of(data)
    if backend is None:
        # Imported here so that importing this module (the web server does
        # at start) doesn't load the AI SDKs before they're needed.
        from agents.backend_router import build_backend

        backend = build_backend(model=reader_model(), effort="low")
    response = backend.generate(
        system_prompt=READER_INSTRUCTIONS,
        user_message=f"The image: {display_name(filename)}",
        images=[ImageInput(data=data, media_type=media_type)],
        agent_label="reader",
        # Not "message": this text is not a chat turn. The reader runs in a
        # session of its own (webapp/server/app.py), so nothing shows anyway.
        emit_event="image_transcription",
        strip_code_fence=False,
    )
    text = (response.text or "").strip()
    if not text:
        raise ImageRefused("The image came back with no text. Try a sharper photo, or type the exercise in.")
    return text


def display_name(filename: str) -> str:
    """The file's own name, without any folder, quotes or line breaks (it goes inside the block's first line)."""
    name = os.path.basename((filename or "").replace("\\", "/")) or "image"
    return " ".join(name.replace('"', "'").split())[:120] or "image"


def image_block(filename: str, transcription: str) -> str:
    """One image as an agent sees it: a marked block, so it is clear where the transcription starts and ends, and that AI wrote it."""
    return f'[Image "{display_name(filename)}", transcribed by AI]\n{transcription.strip()}\n[End of image]'


# An image block above, or agents/materials.py's material_pointer line.
_SOURCE = re.compile(
    r'\[Image "[^"\n]*", transcribed by AI\]\n.*?\n\[End of image\]'
    r'|\[Material "[^"\n]*": read it with read_material\]',
    re.S,
)


def sources_in(message: str) -> list:
    """The image blocks and material pointers a message carries, in order: what the person attached."""
    return _SOURCE.findall(message or "")


def with_images(text: str, blocks: list) -> str:
    """The message the agent gets: what the person typed, then each image's block."""
    parts = [text.strip()] if text.strip() else []
    return "\n\n".join(parts + [block.strip() for block in blocks if block.strip()])


def main(argv: Optional[list] = None) -> int:
    """Print each image's block, for pasting into a live test's message. Billed: one call per image."""
    paths = sys.argv[1:] if argv is None else argv
    if not paths:
        print("Usage: python -m agents.attachments IMAGE [IMAGE ...]  (one billed call each)", file=sys.stderr)
        return 2
    for path in paths:
        with open(path, "rb") as handle:
            data = handle.read()
        try:
            # The backend streams the reply as it comes (agents/backend.py):
            # that goes to stderr, so stdout holds only the finished block.
            with contextlib.redirect_stdout(sys.stderr):
                transcription = transcribe_image(data, path)
            print(image_block(path, transcription))
        except ImageRefused as refusal:
            print(f"{path}: {refusal}", file=sys.stderr)
            return 1
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
