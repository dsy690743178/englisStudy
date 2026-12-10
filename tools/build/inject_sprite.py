"""Rebuild the inline picture sprite inside index.html.

DEPRECATED (2026-12): the sprite blocks were replaced by the Iconify
runtime lookup (see restore_iconify.py). Running this against the current
index.html would fail to find its markers. Kept for reference only.

Reads the curated word list and the base64 sheet, then rewrites the sprite CSS
window and the sprite JS block in place. Idempotent: running it twice only
rewrites the same block with the same sheet bytes.

Usage: python tools/build/inject_sprite.py
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / "tools" / "build"
INDEX = ROOT / "index.html"
CURATED = BUILD / "curated" / "pictures.txt"
B64_FILE = BUILD / "cache" / "pictures" / "sheet.b64.txt"

COLUMNS = 12

CSS_START = "  /* The picture is a square window onto the inline sprite sheet"
CSS_END = "  .option.has-photo .option-glyph { opacity: 0; }"
JS_START = "  /* The picture sprite is inlined at build time."
JS_END = "  /* ================= Events ================= */"


def read_words():
    words = []
    for line in CURATED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words.append(line.split("|", 1)[0].strip())
    return words


def build_sprite_map(words):
    mapping = {}
    for i, word in enumerate(words):
        key = word.lower()
        if key not in mapping:
            mapping[key] = i
    return mapping


def main():
    words = read_words()
    sprite_map = build_sprite_map(words)
    b64 = B64_FILE.read_text(encoding="ascii").strip()
    rows = (len(words) + COLUMNS - 1) // COLUMNS
    print("Words: %d, Rows: %d, Map entries: %d" % (len(words), rows, len(sprite_map)))

    html = INDEX.read_text(encoding="utf-8")
    original_len = len(html)

    new_css = """  /* The picture is a square window onto the inline sprite sheet, layered over
     the glyph, which stays in the DOM as the accessible name. Percentage
     positioning picks exactly one cell of the %dx%d sheet at any window size. */
  .option-photo {
    position: absolute;
    top: 7px; bottom: 7px;
    left: 50%%;
    transform: translateX(-50%%);
    aspect-ratio: 1 / 1;
    background-image: var(--sprite-bg);
    background-size: %d%% %d%%;
    background-repeat: no-repeat;
    background-position: var(--sprite-x) var(--sprite-y);
    pointer-events: none;
  }
""" % (COLUMNS, rows, COLUMNS * 100, rows * 100)

    map_entries = ", ".join('"%s":%d' % (k, v) for k, v in sorted(sprite_map.items()))
    new_js = """  /* The picture sprite is inlined at build time. Every emoji option tries to
     show its picture from the sprite sheet; the glyph is always rendered
     underneath, so a word not in the sheet simply keeps the system emoji.
     Nothing here touches grading, the paper or the save. */
  var SPRITE_SRC = "%s";
  var SPRITE_MAP = {%s};
  var SPRITE_COLS = %d;
  var SPRITE_ROWS = %d;

  /* Percentage offsets: with background-size %d%% %d%% one cell fills the
     window, so col/(cols-1) and row/(rows-1) land on exactly that cell. */
  function spritePosition(word) {
    var key = String(word || "").trim().toLowerCase();
    if (!key || !Object.prototype.hasOwnProperty.call(SPRITE_MAP, key)) { return null; }
    var index = SPRITE_MAP[key];
    var col = index %% SPRITE_COLS;
    var row = Math.floor(index / SPRITE_COLS);
    return [(col * 100 / (SPRITE_COLS - 1)) + "%%", (row * 100 / (SPRITE_ROWS - 1)) + "%%"];
  }

  function hydrateThumbs() {
    var buttons = document.querySelectorAll(".option[data-word]");
    for (var i = 0; i < buttons.length; i++) {
      var button = buttons[i];
      if (button.getAttribute("data-thumb") === "1") { continue; }
      var word = button.getAttribute("data-word") || "";
      var pos = spritePosition(word);
      if (!pos) { continue; }
      button.setAttribute("data-thumb", "1");
      var photo = document.createElement("span");
      photo.className = "option-photo";
      photo.setAttribute("aria-hidden", "true");
      photo.style.setProperty("--sprite-bg", "url(" + SPRITE_SRC + ")");
      photo.style.setProperty("--sprite-x", pos[0]);
      photo.style.setProperty("--sprite-y", pos[1]);
      button.appendChild(photo);
      button.classList.add("has-photo");
    }
  }

""" % (b64, map_entries, COLUMNS, rows, COLUMNS * 100, rows * 100)

    a = html.index(CSS_START)
    b = html.index(CSS_END)
    html = html[:a] + new_css + html[b:]
    print("  rewrote sprite CSS window")

    a = html.index(JS_START)
    b = html.index(JS_END)
    html = html[:a] + new_js + html[b:]
    print("  rewrote sprite JS block")

    INDEX.write_text(html, encoding="utf-8")
    print("wrote index.html (%d -> %d bytes)" % (original_len, len(html)))


if __name__ == "__main__":
    main()
