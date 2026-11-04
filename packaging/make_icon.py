"""
Make the desktop app's Windows icon from the bridge logo the pages use
(docs/desktop_plan.md, step 6; Michele's answer 5):

    python packaging/make_icon.py    # webapp/web/public/favicon.svg -> desktop/installer/icon.ico

Run it again only when the logo changes; the .ico is kept in git, so a
build doesn't need this script. Chromium (Playwright) draws the SVG afresh at
each size, which keeps the small sizes sharper than shrinking one big
picture; it uses the installed Google Chrome, so no browser download is
needed. Sizes up to 64 px are stored as plain bitmaps, the 256 px one as
PNG: the layout every Windows tool reads, the installer's NSIS included.
"""

import base64
import os
import struct

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOURCE = os.path.join(ROOT, "webapp", "web", "public", "favicon.svg")
TARGET = os.path.join(ROOT, "desktop", "installer", "icon.ico")

# What Windows asks for: the taskbar, Start, Explorer's views, the installer.
SIZES = [16, 20, 24, 32, 40, 48, 64, 256]

# Draws the SVG on a canvas of one size; answers its pixels (RGBA) and the same picture as PNG.
DRAW = """async ([svg, size]) => {
  const image = new Image();
  image.src = "data:image/svg+xml;base64," + btoa(svg);
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d");
  context.drawImage(image, 0, 0, size, size);
  const rgba = context.getImageData(0, 0, size, size).data;
  let binary = "";
  for (let i = 0; i < rgba.length; i++) binary += String.fromCharCode(rgba[i]);
  return { rgba: btoa(binary), png: canvas.toDataURL("image/png").split(",")[1] };
}"""


def _bitmap_entry(size: int, rgba: bytes) -> bytes:
    """One icon image as a 32-bit bitmap: header, pixels bottom row first (BGRA), an empty mask."""
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    rows = []
    for y in range(size - 1, -1, -1):
        row = bytearray()
        for x in range(size):
            r, g, b, a = rgba[(y * size + x) * 4:(y * size + x) * 4 + 4]
            row += bytes((b, g, r, a))
        rows.append(bytes(row))
    mask_row = ((size + 31) // 32) * 4   # transparency comes from the alpha; the mask is all zeros
    return header + b"".join(rows) + bytes(mask_row * size)


def main() -> None:
    with open(SOURCE, encoding="utf-8") as handle:
        svg = handle.read()
    images = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()
        for size in SIZES:
            drawn = page.evaluate(DRAW, [svg, size])
            if size >= 256:
                images.append((size, base64.b64decode(drawn["png"])))
            else:
                images.append((size, _bitmap_entry(size, base64.b64decode(drawn["rgba"]))))
        browser.close()

    # The .ico layout: a header, one directory entry per image, then the images.
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in images:
        side = 0 if size >= 256 else size   # 0 means 256 in an icon directory
        out += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    out += b"".join(data for _, data in images)
    os.makedirs(os.path.dirname(TARGET), exist_ok=True)
    with open(TARGET, "wb") as handle:
        handle.write(out)
    print(f"{TARGET}: {len(out) // 1024} KB, sizes {SIZES}")


if __name__ == "__main__":
    main()
