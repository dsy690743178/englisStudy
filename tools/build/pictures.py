"""Cut the generated pictures into one sprite sheet.

DEPRECATED (2026-12): the app reverted to Iconify Fluent Emoji runtime
pictures, so this sprite pipeline no longer feeds anything in index.html.
Kept for reference only; do not run against the shipped file.

The pictures are made once, offline, and inlined into `index.html`, so the app
never asks a picture service for anything. Each picture becomes one cell of a
single sheet: the app shows a cell with a background position, which is one
image in the page instead of a hundred and fifty.

The source pictures are AI generated, one file per word, in
`vibe_images/`. They are drawn on a plain white background, so the white
becomes transparent and the object is cropped to what it actually covers.

    python tools/build/pictures.py            # collect, cut, measure
    python tools/build/pictures.py --emit     # also write the sheet + base64
    python tools/build/pictures.py --split <sheet.png> w1 w2 w3 w4
"""

import base64
import io
import pathlib
import shutil
import sys

from PIL import Image, ImageChops, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE = pathlib.Path(__file__).resolve().parent / "cache" / "pictures"
SOURCES = ROOT / "vibe_images"
CURATED = pathlib.Path(__file__).resolve().parent / "curated" / "pictures.txt"

# The generators stamp a mark in a corner of the picture. The corners are
# always empty - the drawing is centred - so they are painted white before the
# white background becomes transparent.
MARK_WIDE = 0.14
MARK_TALL = 0.09

# A picture is shown inside a button of about 90 CSS pixels, so a cell of 96
# pixels is enough on a normal screen and still sharp on a retina one.
CELL = 96
FILL = 0.88
COLUMNS = 12


def slug(word):
    """The file name a word gets."""
    return word.strip().lower().replace(" ", "-")


def read_curated():
    """The words and the order the sheet is built in."""
    words = []
    for line in CURATED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words.append(line.split("|", 1)[0].strip())
    return words


def collect(words=None):
    """Copy the newest generated picture of every word into the cache.

    The generator writes `picture-<slug>_<stamp>_<hash>.png`, so a word can
    have several files; the newest one wins.
    """
    words = words or read_curated()
    CACHE.mkdir(parents=True, exist_ok=True)
    missing = []
    for word in words:
        name = slug(word)
        found = sorted(SOURCES.glob("picture-%s_*.png" % name))
        if not found:
            if not (CACHE / ("%s.png" % name)).exists():
                missing.append(word)
            continue
        newest = max(found, key=lambda path: path.stat().st_mtime)
        shutil.copyfile(newest, CACHE / ("%s.png" % name))
    return missing


def load_source(path):
    """Read one generated picture and wipe the generator's marks."""
    image = Image.open(path).convert("RGBA")
    width, height = image.size
    wide = int(width * MARK_WIDE)
    tall = int(height * MARK_TALL)
    draw = ImageDraw.Draw(image)
    for box in ((0, 0, wide, tall),
                (width - wide, 0, width, tall),
                (0, height - tall, wide, height),
                (width - wide, height - tall, width, height)):
        draw.rectangle(box, fill=(255, 255, 255, 255))
    return image


def split_grid(path, words):
    """Cut a 2x2 generated sheet into the four pictures it holds.

    `words` are read left to right, top row first. Each quadrant is saved like
    a single generated picture, so the rest of the pipeline never knows the
    difference.
    """
    if not 1 <= len(words) <= 4:
        raise SystemExit("a grid needs 1-4 words, got %d" % len(words))
    image = Image.open(path).convert("RGBA")
    half_w, half_h = image.width // 2, image.height // 2
    boxes = ((0, 0, half_w, half_h), (half_w, 0, image.width, half_h),
             (0, half_h, half_w, image.height), (half_w, half_h, image.width, image.height))
    CACHE.mkdir(parents=True, exist_ok=True)
    for word, box in zip(words, boxes):
        target = CACHE / ("%s.png" % slug(word))
        image.crop(box).save(target)
        print("split %s -> %s" % (word, target.name))


def make_transparent(image):
    """Turn the white background into nothing, with a soft edge."""
    red, green, blue, alpha = image.split()
    level = ImageChops.darker(ImageChops.darker(red, green), blue)
    alpha = level.point(
        lambda value: 0 if value >= 250 else (
            int((250 - value) / 15 * 255) if value >= 235 else 255))
    image.putalpha(alpha)
    return image


def content_box(image):
    """The box the drawing actually fills."""
    box = image.getbbox()
    return box if box else (0, 0, image.width, image.height)


def to_cell(image, size=CELL):
    """Scale the drawing into one square cell, keeping its shape."""
    left, top, right, bottom = content_box(image)
    piece = image.crop((left, top, right, bottom))
    limit = int(size * FILL)
    scale = min(limit / piece.width, limit / piece.height)
    width = max(1, int(round(piece.width * scale)))
    height = max(1, int(round(piece.height * scale)))
    piece = piece.resize((width, height), Image.LANCZOS)
    cell = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cell.paste(piece, ((size - width) // 2, (size - height) // 2), piece)
    return cell


def sheet(words, columns=COLUMNS):
    """Put every picture into one sheet and return the image."""
    rows = (len(words) + columns - 1) // columns
    canvas = Image.new("RGBA", (columns * CELL, rows * CELL), (0, 0, 0, 0))
    for index, word in enumerate(words):
        path = CACHE / ("%s.png" % slug(word))
        if not path.exists():
            raise SystemExit("missing picture: %s" % path.name)
        cell = to_cell(make_transparent(load_source(path)))
        canvas.paste(cell, ((index % columns) * CELL, (index // columns) * CELL), cell)
    return canvas


def encode(canvas, quality=78, lossless=False):
    """The sheet as a webp, which is what the browser gets."""
    buffer = io.BytesIO()
    canvas.save(buffer, format="WEBP", quality=quality, lossless=lossless, method=6)
    return buffer.getvalue()


def main():
    if "--split" in sys.argv:
        at = sys.argv.index("--split")
        split_grid(pathlib.Path(sys.argv[at + 1]), sys.argv[at + 2:])
        return 0
    words = read_curated()
    missing = collect(words)
    if missing:
        print("missing pictures (%d): %s" % (len(missing), ", ".join(missing)))
    ready = [word for word in words if (CACHE / ("%s.png" % slug(word))).exists()]
    print("collected %d of %d pictures" % (len(ready), len(words)))
    if not ready:
        return 1
    canvas = sheet(ready)
    print("sheet: %dx%d for %d tiles" % (canvas.width, canvas.height, len(ready)))
    for quality in (60, 70, 78, 86):
        data = encode(canvas, quality=quality)
        print("  webp q%d: %6.1f KB  (base64 %6.1f KB)"
              % (quality, len(data) / 1024, len(base64.b64encode(data)) / 1024))
    if "--emit" in sys.argv:
        data = encode(canvas)
        (CACHE / "sheet.webp").write_bytes(data)
        (CACHE / "sheet.b64.txt").write_text(
            "data:image/webp;base64," + base64.b64encode(data).decode("ascii"),
            encoding="ascii")
        preview = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
        preview.alpha_composite(canvas)
        preview.convert("RGB").save(CACHE / "preview.png")
        print("wrote %s" % (CACHE / "sheet.webp"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
