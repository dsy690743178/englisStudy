"""Restore the Iconify/Fluent Emoji picture system.

HISTORICAL TOOL (2026-12): this script performed the one-shot revert from
the E2 inline-sprite experiment back to the Iconify runtime lookup. It has
already been applied; keep it only as a record of that migration.

Replaces the sprite-based inline picture code with the original runtime Iconify
lookup and restores the net chip, footer attribution and boot call.

Usage: python tools/build/restore_iconify.py
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
ORIG = INDEX  # the backup we extracted from git

# The old THUMB block (from git HEAD) */
OLD_THUMB_BLOCK = """  /* Online-only decoration. Every emoji option tries to show a Fluent Emoji 3D picture
     from Iconify instead of the system glyph; the glyph is always rendered underneath, so
     a missing picture, a blocked host or an offline device simply keeps the emoji.
     Nothing here touches grading, the paper or the save. */
  var THUMB_DSL = "hat|womans-hat;shoe|running-shoe;sock|socks;shirt|t-shirt;pants|jeans;bed|bed;chair|chair;door|door;window|window;cup|cup-with-straw;spoon|spoon;fork|fork-and-knife;knife|kitchen-knife;plate|fork-and-knife-with-plate;egg|egg;rice|cooked-rice;soup|pot-of-food;candy|candy;chocolate|chocolate-bar;water|droplet;grass|herb;stone|rock;wind|wind-face;storm|cloud-with-lightning-and-rain;lightning|high-voltage;fog|fog;tornado|tornado;tent|tent;key|key;lock|locked;clock|one-oclock;watch|watch;phone|mobile-phone;camera|camera;lamp|light-bulb;candle|candle;mirror|mirror;broom|broom;basket|basket;bucket|bucket;deer|deer;zebra|zebra;giraffe|giraffe;kangaroo|kangaroo;panda|panda;koala|koala;penguin|penguin;seal|seal;bat|bat;spider|spider;ant|ant;snail|snail;worm|worm;crab|crab;shrimp|shrimp;octopus|octopus;jellyfish|jellyfish;shark|shark;crocodile|crocodile;lizard|lizard;noodle|steaming-bowl;dumpling|dumpling;sandwich|sandwich;taco|taco;popcorn|popcorn;honey|honey-pot;salt|salt;tea|teacup-without-handle;coffee|hot-beverage;juice|beverage-box;ice|ice;butter|butter;pear|pear;kiwi|kiwi-fruit;coconut|coconut;mango|mango;avocado|avocado;eggplant|eggplant;potato|potato;tomato|tomato;factory|factory;church|church;bank|bank;hotel|hotel;store|convenience-store;office|office-building;road|motorway;traffic light|vertical-traffic-light;ambulance|ambulance;fire engine|fire-engine;police car|police-car;taxi|taxi;truck|delivery-truck;tractor|tractor;helicopter|helicopter;boat|sailboat;anchor|anchor;compass|compass;map|world-map;ticket|ticket;coat|coat;dress|dress;scarf|scarf;necktie|necktie;jar|jar;teapot|teapot;ladder|ladder;soap|soap;toothbrush|toothbrush;bowl|bowl-with-spoon;sun|sun;cloud|cloud;rainbow|rainbow;snowflake|snowflake;tree|deciduous-tree;flower|white-flower;leaf|leaf-fluttering-in-wind;campfire|camping;backpack|backpack;flashlight|flashlight;rabbit|rabbit;fox|fox;bear|bear;lion|lion;tiger|tiger;monkey|monkey;elephant|elephant;owl|owl;bee|honeybee;butterfly|butterfly;apple|red-apple;banana|banana;orange|tangerine;strawberry|strawberry;watermelon|watermelon;lemon|lemon;peach|peach;carrot|carrot;onion|onion;broccoli|broccoli;school|school;hospital|hospital;cinema|cinema;station|station;bus|bus;train|train;bicycle|bicycle;rocket|rocket;fountain|fountain;flag|triangular-flag";
  var THUMB_API = "https://api.iconify.design/fluent-emoji/";
  var THUMB_HEIGHT = 128;
  var thumbIndex = {};
  var thumbFailed = {};

  function indexThumbs() {
    var entries = THUMB_DSL.split(";");
    for (var i = 0; i < entries.length; i++) {
      var entry = entries[i].trim();
      if (!entry) { continue; }
      var bar = entry.indexOf("|");
      if (bar < 1) { continue; }
      var word = entry.slice(0, bar).trim().toLowerCase();
      var name = entry.slice(bar + 1).trim();
      if (!word || !name) { continue; }
      thumbIndex[word] = name;
    }
  }

  function thumbName(word) {
    var key = String(word || "").trim().toLowerCase();
    if (!key) { return ""; }
    return Object.prototype.hasOwnProperty.call(thumbIndex, key) ? thumbIndex[key] : "";
  }

  function thumbUrl(name) {
    if (!/^[a-z0-9-]+$/.test(name)) { return ""; }
    return THUMB_API + name + ".svg?height=" + THUMB_HEIGHT;
  }

  /* Offline is decided by the browser, not by a failed request: a failed picture only
     falls back to the emoji, while an offline device never even tries. */
  function thumbsOnline() {
    return typeof navigator === "undefined" || navigator.onLine !== false;
  }

  function attachThumb(button) {
    if (!button || button.getAttribute("data-thumb") === "1") { return; }
    var word = button.getAttribute("data-word") || "";
    var name = thumbName(word);
    if (!name || thumbFailed[word] || !thumbsOnline()) { return; }
    var url = thumbUrl(name);
    if (!url) { return; }
    button.setAttribute("data-thumb", "1");
    var image = new Image();
    image.className = "option-photo";
    image.alt = "";
    image.setAttribute("aria-hidden", "true");
    image.onload = function () {
      /* The view may have moved on while the picture was loading. */
      if (!button.isConnected) { return; }
      button.appendChild(image);
      button.classList.add("has-photo");
    };
    image.onerror = function () { thumbFailed[word] = true; };
    image.src = url;
  }

  function hydrateThumbs() {
    updateNetChip();
    if (!thumbsOnline()) { return; }
    var buttons = document.querySelectorAll(".option[data-word]");
    for (var i = 0; i < buttons.length; i++) { attachThumb(buttons[i]); }
  }

  function updateNetChip() {
    var chip = document.getElementById("netChip");
    if (!chip) { return; }
    chip.hidden = thumbsOnline();
  }

  function bindNetworkWatch() {
    updateNetChip();
    if (typeof window === "undefined" || !window.addEventListener) { return; }
    window.addEventListener("online", function () { hydrateThumbs(); });
    window.addEventListener("offline", updateNetChip);
  }

  indexThumbs();
"""

NET_CHIP_CSS = """  .net-chip {
    display: inline-flex; align-items: center;
    padding: 6px 10px;
    border-radius: 999px;
    border: 1.5px dashed var(--border);
    color: var(--muted);
    font-size: 0.68rem;
    font-weight: 800;
    letter-spacing: 0.03em;
    white-space: nowrap;
  }
  .net-chip[hidden] { display: none; }
"""


def main():
    html = INDEX.read_text(encoding="utf-8")
    original_len = len(html)

    # 1. Replace sprite JS block with old THUMB block
    js_start_marker = "  /* ================= Picture lookup ================= */"
    js_end_marker = "  /* ================= Events ================= */"
    a = html.index(js_start_marker)
    b = html.index(js_end_marker)
    html = html[:a] + js_start_marker + "\n" + OLD_THUMB_BLOCK + "\n" + html[b:]
    print("  replaced picture JS block (%d chars -> %d chars)" % (
        b - a, len(OLD_THUMB_BLOCK)))

    # 2. Add .net-chip CSS after the .option-photo CSS block
    option_glyph = "  .option-glyph { line-height: 1; }"
    option_glyph_end = "  .option.has-photo .option-glyph { opacity: 0; }"
    a = html.index(option_glyph) + len(option_glyph)
    b = html.index(option_glyph_end) + len(option_glyph_end)
    region_end_plus_newline = b
    # Find the next line after option_glyph_end
    next_nl = html.index("\n", b) + 1
    html = html[:a] + "\n" + NET_CHIP_CSS + "\n" + html[a:next_nl] + html[next_nl:]
    # Actually, simpler: insert the net-chip CSS between option-glyph and option-photo comment
    # Let me redo this insertion more carefully
    # Insert after ".option-glyph { line-height: 1; }" and before "  /* The picture sits..."
    picture_comment = "  /* The picture sits on top of the glyph"
    a = html.index(option_glyph) + len(option_glyph)
    b = html.index(picture_comment)
    html = html[:a] + "\n" + NET_CHIP_CSS + "\n " + html[a:b].strip() + "\n" + html[b:]
    print("  inserted .net-chip CSS")

    # 3. Add back #netChip span in the header
    age_display_pattern = '<span class="age-pill" id="ageDisplay"'
    a = html.index(age_display_pattern)
    # Find the end of the ageDisplay span
    age_end = html.index("</span>", a) + len("</span>")
    html = html[:age_end] + '\n  <span class="net-chip" id="netChip" hidden>Offline · emoji only</span>' + html[age_end:]
    print("  restored #netChip element")

    # 4. Add back bindNetworkWatch() call at boot
    render_pattern = "applyTheme();\n    render();"
    assert render_pattern in html, "missing render boot line"
    html = html.replace(render_pattern, render_pattern + "\n  bindNetworkWatch();")
    print("  restored bindNetworkWatch() call")

    # 5. Restore footer attribution
    new_footer = "Pictures: AI-generated illustrations, inlined at build time"
    old_footer = "Pictures: Microsoft Fluent Emoji (MIT) via Iconify, shown while online · offline falls back to emoji"
    assert new_footer in html, "could not find AI attribution footer"
    html = html.replace(new_footer, old_footer)
    print("  restored footer attribution")

    INDEX.write_text(html, encoding="utf-8")
    print("wrote index.html (%d -> %d bytes, %+d)" % (
        original_len, len(html), len(html) - original_len))


if __name__ == "__main__":
    main()