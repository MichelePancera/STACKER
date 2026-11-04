"""
Images attached to a GitHub issue or its comments (a photo of an exercise, a
screenshot dropped into the issue on github.com), read into text the first
time an agent reads that issue, so every agent sees what the image shows
(Michele, 2026-10-23: "it has to be fixed somehow"). Until then an agent
saw only a link.

THE SAME READER AS THE CHAT (agents/attachments.py, plan decision 41): one
model that reads images writes the image out as text and LaTeX, and the
agents read only text, so any model can run them. The image's block looks
exactly like a chat image's:

    [Image "photo.png", transcribed by AI]
    ...the transcription...
    [End of image]

ONE BILLED CALL PER IMAGE, ONCE: a transcription is kept on this computer
(ISSUE_IMAGES_DIR, experiments/issue_images by default; the desktop app's
data folder), keyed by the image's address in the issue's text, which stays
the same as long as the image does. Reading the issue again costs nothing.
An image that couldn't be read is not kept, so the next read tries again.

HOW THE IMAGE IS FETCHED: an image uploaded to a private repo's issue has
an address (github.com/user-attachments/assets/...) that answers only to a
signed-in browser. GitHub's API gives the issue also as HTML, where every
image has a signed address valid for a few minutes. So, only when the text
has an image: the HTML of the issue and its comments (`gh api`, the
person's own login), and each image downloaded from its signed address.

A PNG or JPEG under the reader's limit goes as it is; any other image (GIF,
WebP, a big photo) is converted or shrunk with Pillow first, as the web page
does for chat images (webapp/web/src/chat/attachments.ts). An image that
still can't be read becomes a line saying so, never a crash: the issue's
text matters more than its pictures.
"""

import html
import io
import json
import os
import re
import threading
from typing import Callable, Optional

from agents.attachments import MAX_IMAGE_BYTES, ImageRefused, image_block, media_type_of, transcribe_image

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISSUE_IMAGES_DIR_ENV = "ISSUE_IMAGES_DIR"
DEFAULT_ISSUE_IMAGES_DIR = os.path.join(_PROJECT_ROOT, "experiments", "issue_images")
CACHE_FILE = "transcriptions.json"

# The longest side a converted image keeps: what the web page shrinks a chat photo to.
MAX_SIDE = 2000
DOWNLOAD_TIMEOUT_SECONDS = 30
# More than this is not an exercise's picture; the download stops there.
MAX_DOWNLOAD_BYTES = 30_000_000

# An image in an issue's Markdown: ![alt](address) or <img ... src="address" ...>.
_MARKDOWN_IMAGE = re.compile(r'!\[([^\]\n]*)\]\(\s*<?(https?://[^\s)>]+)>?(?:\s+"[^"]*")?\s*\)')
_HTML_IMAGE = re.compile(r"<img\b[^>]*>", re.I)
_ATTRIBUTE = re.compile(r'(\w[\w-]*)\s*=\s*("([^"]*)"|\'([^\']*)\')')

_LOCK = threading.Lock()


# --- Finding the images ----------------------------------------------------------------------


def _attributes(tag: str) -> dict:
    return {m.group(1).lower(): html.unescape(m.group(3) if m.group(3) is not None else m.group(4) or "")
            for m in _ATTRIBUTE.finditer(tag)}


def images_in(text: str) -> list:
    """(alt text, address) of every image in an issue's Markdown, in the order they appear."""
    found = []
    for match in _MARKDOWN_IMAGE.finditer(text or ""):
        found.append((match.start(), match.group(1).strip(), match.group(2)))
    for match in _HTML_IMAGE.finditer(text or ""):
        attributes = _attributes(match.group(0))
        if attributes.get("src", "").startswith(("http://", "https://")):
            found.append((match.start(), attributes.get("alt", "").strip(), attributes["src"]))
    return [(alt, address) for _, alt, address in sorted(found)]


def image_sources_in_html(text_html: str) -> list:
    """The address GitHub serves each image from, in order, in the HTML of an issue or comment."""
    sources = []
    for match in _HTML_IMAGE.finditer(text_html or ""):
        attributes = _attributes(match.group(0))
        # A proxied outside image keeps its own address as data-canonical-src.
        source = attributes.get("src") or attributes.get("data-canonical-src") or ""
        if source.startswith(("http://", "https://")):
            sources.append(source)
    return sources


# --- The kept transcriptions -----------------------------------------------------------------


def _cache_path() -> str:
    folder = os.environ.get(ISSUE_IMAGES_DIR_ENV) or DEFAULT_ISSUE_IMAGES_DIR
    return os.path.join(folder, CACHE_FILE)


def _load_cache() -> dict:
    try:
        with open(_cache_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(address: str, transcription: str) -> None:
    path = _cache_path()
    with _LOCK:
        cache = _load_cache()
        cache[address] = transcription
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temporary = path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(cache, handle, ensure_ascii=False, indent=1)
        os.replace(temporary, path)


def kept_transcription(address: str) -> Optional[str]:
    """The transcription kept for the image at `address`, None when it was never read."""
    return _load_cache().get(_key(address))


def _key(address: str) -> str:
    # A signed address changes at every read; without its query it names the same file.
    return address.split("?", 1)[0] if "private-user-images.githubusercontent.com" in address else address


# --- Downloading and reading -----------------------------------------------------------------


def download(address: str) -> bytes:
    """The image's bytes. RuntimeError when it can't be fetched."""
    import requests

    try:
        with requests.get(address, timeout=DOWNLOAD_TIMEOUT_SECONDS, stream=True) as response:
            if response.status_code != 200:
                raise RuntimeError(f"GitHub answered {response.status_code}")
            data = bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data) > MAX_DOWNLOAD_BYTES:
                    raise RuntimeError("the file is too big")
            return bytes(data)
    except requests.RequestException as problem:
        raise RuntimeError(type(problem).__name__) from problem


def readable_image(data: bytes) -> bytes:
    """
    PNG or JPEG bytes the reader takes: as they are when they already
    qualify, otherwise converted (and shrunk to MAX_SIDE) with Pillow.
    ImageRefused when that isn't possible.
    """
    try:
        media_type_of(data)
        return data
    except ImageRefused as refusal:
        first_refusal = refusal
    try:
        from PIL import Image
    except ImportError:
        raise first_refusal
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.seek(0)  # an animated GIF: its first frame
            image = image.convert("RGB")
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=85)
    except Exception:  # Pillow raises many kinds for a file it can't open (an SVG, a broken file)
        raise ImageRefused("It is in a format the reader can't take (only pictures such as PNG, JPEG, GIF, WebP).")
    converted = out.getvalue()
    if len(converted) > MAX_IMAGE_BYTES:
        raise ImageRefused("It is too big to read, even shrunk.")
    return converted


def _name(alt: str, address: str) -> str:
    """What the block calls the image: its alt text (GitHub fills it with the uploaded file's name), else its address's last part."""
    if alt and alt.lower() not in ("image", "img", "screenshot"):
        return alt
    return address.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1] or "image"


def unreadable_line(name: str, why: str) -> str:
    """What an agent reads in place of an image that couldn't be read."""
    return f'[Image "{name}" on GitHub: it could not be read ({why}), so what it shows is unknown. Open the issue to see it.]'


def read_image(alt: str, address: str, fetch_from: str = "", reader: Optional[Callable] = None,
               fetcher: Optional[Callable] = None) -> str:
    """
    The block an agent reads for one image: its kept transcription, or a new
    one (downloaded from `fetch_from`, the signed address, or `address`; one
    billed call), or a line saying why it couldn't be read. `reader` and
    `fetcher` are for tests.
    """
    name = _name(alt, address)
    kept = kept_transcription(address)
    if kept is not None:
        return image_block(name, kept)
    try:
        data = readable_image((fetcher or download)(fetch_from or address))
        transcription = (reader or transcribe_image)(data, name)
    except ImageRefused as refusal:
        return unreadable_line(name, str(refusal).rstrip("."))
    except Exception as problem:  # a network or reader failure: the issue's text still goes through
        return unreadable_line(name, str(problem) or type(problem).__name__)
    _keep(_key(address), transcription)
    return image_block(name, transcription)


def with_images(texts: list, html_texts: Callable[[], list], reader: Optional[Callable] = None,
                fetcher: Optional[Callable] = None) -> list:
    """
    Each text (an issue's body, then its comments) followed by its images'
    blocks. `html_texts()` gives the same texts as GitHub's HTML, in the same
    order; it is called only when some image isn't kept yet. A text with no
    image comes back unchanged.
    """
    found = [images_in(text) for text in texts]
    if not any(found):
        return list(texts)
    needs_fetching = any(kept_transcription(address) is None for images in found for _, address in images)
    sources = []
    if needs_fetching:
        try:
            sources = [image_sources_in_html(text_html) for text_html in html_texts()]
        except Exception:  # no HTML: each image is fetched from its own address (works on a public repo)
            sources = []
    result = []
    for position, (text, images) in enumerate(zip(texts, found)):
        if not images:
            result.append(text)
            continue
        signed = sources[position] if position < len(sources) else []
        blocks = [read_image(alt, address, signed[i] if i < len(signed) and len(signed) == len(images) else "",
                             reader=reader, fetcher=fetcher)
                  for i, (alt, address) in enumerate(images)]
        result.append("\n\n".join([(text or "").rstrip()] + blocks))
    return result


def issue_html_texts(number: int, bank_root: Optional[str]) -> list:
    """The issue's body, then each comment, as GitHub's HTML (`gh api`, the person's own login)."""
    from agents.question_bank import _resolve_bank_root, _run

    root = _resolve_bank_root(bank_root)
    accept = "Accept: application/vnd.github.full+json"
    issue = json.loads(_run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}", "-H", accept], cwd=root))
    # 100 is GitHub's page size limit, and far more comments than a request has.
    comments = json.loads(_run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100",
                                "-H", accept], cwd=root) or "[]")
    return [issue.get("body_html") or ""] + [c.get("body_html") or "" for c in comments]
