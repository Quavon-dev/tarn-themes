import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import store

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REPO = Path(__file__).resolve().parent.parent


def field(key, value):
    return lambda c, root: c["themes"][2].__setitem__(key, value)


def without(key):
    return lambda c, root: c["themes"][2].pop(key)


def theme_bytes(data):
    return lambda c, root: (root / "themes/moss/theme.css").write_bytes(data)


def symlink(c, root):
    path = root / "themes/moss/theme.css"
    shutil.copyfile(path, root / "moss.css")
    path.unlink()
    path.symlink_to(root / "moss.css")


def rewrite_moss(c, root, extra):
    path = root / "themes/moss/theme.css"
    data = path.read_bytes() + extra
    path.write_bytes(data)
    c["themes"][2].update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def missing(c, root):
    (root / "themes/moss/theme.css").unlink()


VALID_TEXT = ["Café", "Việt", "ที่", "Moss"]

def effect_field(key, value):
    return lambda c, root: c["effects"][0].__setitem__(key, value)


def rewrite_northern(c, root, data):
    (root / "effects/northern/effect.css").write_bytes(data)
    c["effects"][0].update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def effect_symlink(c, root):
    path = root / "effects/northern/effect.css"
    shutil.copyfile(path, root / "northern.css")
    path.unlink()
    path.symlink_to(root / "northern.css")


NORTHERN = (FIXTURES / "effects/northern/effect.css").read_bytes()
RELEASE = "https://github.com/Quavon-dev/tarn-themes/releases/download/"

INVALID_EFFECTS = {
    "effect kind outside the four": effect_field("kind", "fire"),
    "effect kind other than the file's": effect_field("kind", "glow"),
    "effect kind in capitals": effect_field("kind", "Aurora"),
    "effect without a kind": lambda c, root: c["effects"][0].pop("kind"),
    "effect without a description": lambda c, root: c["effects"][0].pop("description"),
    "effect id shared with a theme": lambda c, root: c["effects"][0].update(id="moss", url=f"{RELEASE}moss-1.2/effect.css"),
    "effect id twice": lambda c, root: c["effects"].append(copy.deepcopy(c["effects"][0])),
    "effect id with capitals": effect_field("id", "Northern"),
    "effect entry not an object": lambda c, root: c["effects"].append("northern"),
    "effects not a list": lambda c, root: c.__setitem__("effects", {"northern": {}}),
    "effect url named theme.css": effect_field("url", f"{RELEASE}northern-1.2/theme.css"),
    "effect url with another tag": effect_field("url", f"{RELEASE}northern-2/effect.css"),
    "effect url on another repository": effect_field("url", "https://github.com/someone/tarn-themes/releases/download/northern-1.2/effect.css"),
    "effect url of a theme release": lambda c, root: c["effects"][0].update(id="moss-2", version="1.0", url=f"{RELEASE}moss-2.1.0/theme.css"),
    "effect size above 16 KiB": effect_field("size", 16385),
    "effect size as a string": effect_field("size", "273"),
    "effect sha256 of another file": effect_field("sha256", "0" * 64),
    "effect file changed": lambda c, root: (root / "effects/northern/effect.css").write_bytes(NORTHERN + b"\n"),
    "effect file missing": lambda c, root: (root / "effects/northern/effect.css").unlink(),
    "effect file through a symlink": effect_symlink,
    "effect file larger than 16 KiB": lambda c, root: rewrite_northern(c, root, NORTHERN + b"/*" + b"x" * 16384 + b"*/"),
    "effect name other than the file's": effect_field("name", "Southern Lights"),
    "effect author other than the file's": effect_field("author", "Someone"),
    "effect version other than the file's": lambda c, root: c["effects"][0].update(version="2", url=f"{RELEASE}northern-2/effect.css"),
    "effect file without @tarn-effect": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"@tarn-effect", b"@tarn-theme")),
    "effect file with two @tarn-effect blocks": lambda c, root: rewrite_northern(c, root, NORTHERN + b'@tarn-effect { name: "B"; }\n'),
    "effect file that draws nothing": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: none;")),
    "effect file whose kind sits outside :root": lambda c, root: rewrite_northern(
        c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"") + b"body { --tarn-effect: aurora; }\n"
    ),
    "effect intensity above 100": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-intensity: 500;")),
    "effect speed below 0": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-speed: -3;")),
    "effect speed in percent": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-speed: 40%;")),
    "effect with four colours": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-colors: #111, #222, #333, #444;")),
    "effect colour as url()": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"#3DDC97,", b"url(https://example.com/x.png),")),
    "effect colour with a trailing dot": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"#3DDC97,", b"rgb(5. 2 3),")),
    "effect name with a leading space": lambda c, root: (rewrite_northern(c, root, NORTHERN.replace(b'name: "Northern Lights"', b'name: " Northern Lights"')), c["effects"][0].update(name=" Northern Lights")),
    "effect with empty colours": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-colors: ;")),
    "effect name with a bidi control": effect_field("name", "North\u202eern"),
    "effect description too long": effect_field("description", "d" * 301),
    "an effect folder without an entry": lambda c, root: (root / "effects/stray").mkdir(),
    "an effect kept under themes": lambda c, root: shutil.copytree(root / "effects/northern", root / "themes/northern"),
}

NIGHT_RAIN = (FIXTURES / "backdrops/night-rain/backdrop.css").read_bytes()
BLANK = (FIXTURES / "backdrops/blank/backdrop.css").read_bytes()
HARBOUR = (FIXTURES / "themes/harbour/theme.css").read_bytes()
SVG = (FIXTURES / "backdrops/night-rain/preview.svg").read_bytes()


def backdrop_field(key, value, n=0):
    return lambda c, root: c["backdrops"][n].__setitem__(key, value)


def rewrite(c, root, item, n, entry_id, data):
    (root / f"{item}s/{entry_id}/{item}.css").write_bytes(data)
    c[f"{item}s"][n].update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def night_rain(data):
    return lambda c, root: rewrite(c, root, "backdrop", 0, "night-rain", data)


def blank_with(text, layers=1, reacts=False):
    return lambda c, root: (rewrite(c, root, "backdrop", 1, "blank", BLANK + text.encode()), c["backdrops"][1].update(layers=layers, reacts=reacts))


def harbour_with(text):
    return lambda c, root: rewrite(c, root, "theme", 3, "harbour", HARBOUR + text.encode())


def svg(data):
    return lambda c, root: (root / "backdrops/night-rain/preview.svg").write_bytes(data)


def svg_symlink(c, root):
    path = root / "backdrops/night-rain/preview.svg"
    shutil.copyfile(path, root / "preview.svg")
    path.unlink()
    path.symlink_to(root / "preview.svg")


def frame(rows=1, cols=1, char="1"):
    return "frame: " + " ".join('"' + char * cols + '"' for _ in range(rows)) + ";"


def sprite(*extra, frames=1):
    return "sprite { " + " ".join([frame()] * frames + list(extra)) + " }"


INVALID_BACKDROPS = {
    "backdrop id shared with an effect": lambda c, root: c["backdrops"][0].update(id="northern", url=f"{RELEASE}northern-1.0/backdrop.css"),
    "backdrop id twice": lambda c, root: c["backdrops"].append(copy.deepcopy(c["backdrops"][0])),
    "backdrop entry not an object": lambda c, root: c["backdrops"].append("blank"),
    "backdrops not a list": lambda c, root: c.__setitem__("backdrops", {"blank": {}}),
    "backdrop without a sha256": lambda c, root: c["backdrops"][0].pop("sha256"),
    "backdrop url named effect.css": backdrop_field("url", f"{RELEASE}night-rain-1.0/effect.css"),
    "backdrop url with another tag": backdrop_field("url", f"{RELEASE}night-rain-2/backdrop.css"),
    "backdrop size above 256 KiB": backdrop_field("size", 262145),
    "backdrop sha256 of another file": backdrop_field("sha256", "0" * 64),
    "backdrop file changed": lambda c, root: (root / "backdrops/night-rain/backdrop.css").write_bytes(NIGHT_RAIN + b"\n"),
    "backdrop file missing": lambda c, root: (root / "backdrops/night-rain/backdrop.css").unlink(),
    "backdrop file larger than 256 KiB": night_rain(NIGHT_RAIN + b"/*" + b"x" * 262144 + b"*/"),
    "backdrop name other than the file's": backdrop_field("name", "Day Rain"),
    "backdrop layers other than the file's": backdrop_field("layers", 3),
    "backdrop reacts other than the file's": backdrop_field("reacts", False),
    "backdrop without layers": lambda c, root: c["backdrops"][0].pop("layers"),
    "backdrop without reacts": lambda c, root: c["backdrops"][0].pop("reacts"),
    "backdrop layers as true": backdrop_field("layers", True),
    "backdrop reacts as 1": backdrop_field("reacts", 1),
    "backdrop author other than the file's": backdrop_field("author", "Someone"),
    "backdrop version other than the file's": lambda c, root: c["backdrops"][0].update(version="2", url=f"{RELEASE}night-rain-2/backdrop.css"),
    "backdrop author too long": lambda c, root: (
        c["backdrops"][1].__setitem__("author", "a" * 65),
        rewrite(c, root, "backdrop", 1, "blank", BLANK.replace(b"Fixture Labs", b"a" * 65)),
    ),
    "backdrop file without @tarn-backdrop": night_rain(NIGHT_RAIN.replace(b"@tarn-backdrop", b"@tarn-effect")),
    "backdrop file with two @tarn-backdrop blocks": night_rain(NIGHT_RAIN + b'@tarn-backdrop { name: "B"; }\n'),
    "backdrop with five layers": night_rain(NIGHT_RAIN + b"@tarn-layer grid { spacing: 8; }\n"),
    "backdrop file with another rule": night_rain(NIGHT_RAIN + b"body { color: red; }\n"),
    "backdrop file with text outside blocks": night_rain(NIGHT_RAIN + b"--x: 1;\n"),
    "backdrop file with an unclosed layer": blank_with("@tarn-layer gradient { speed: 10;"),
    "backdrop meta block with url()": night_rain(NIGHT_RAIN.replace(b'version: "1.0";', b'version: "1.0"; icon: url(x);')),
    "a backdrop folder without an entry": lambda c, root: (root / "backdrops/stray").mkdir(),
    "a backdrop kept under effects": lambda c, root: shutil.copytree(root / "backdrops/blank", root / "effects/blank"),
    "theme with five layers": harbour_with("@tarn-layer grid { spacing: 8; }\n" * 3),
    "theme layer with a value Tarn ignores": harbour_with("@tarn-layer blobs { count: 9; }\n"),
    "theme layer with url()": harbour_with("@tarn-layer gradient { colors: url(https://example.com/x.png); }\n"),
    "theme layer of an unknown type": harbour_with("@tarn-layer video { speed: 1; }\n"),
    "preview larger than 200 KB": svg(SVG[:-7] + b"<g>" + b" " * 204800 + b"</g></svg>"),
    "preview with an XML declaration first": svg(b'<?xml version="1.0"?>' + SVG),
    "preview with a script": svg(SVG.replace(b"</svg>", b"<script>alert(1)</script></svg>")),
    "preview with a script in capitals": svg(SVG.replace(b"</svg>", b"<SCRIPT>alert(1)</SCRIPT></svg>")),
    "preview with an event handler": svg(SVG.replace(b"<rect ", b'<rect onload="alert(1)" ')),
    "preview with an external href": svg(SVG.replace(b"</svg>", b'<image href="https://example.com/a.png"/></svg>')),
    "preview with an external xlink:href": svg(SVG.replace(b"</svg>", b"<use xlink:href='https://example.com/a.svg#x'/></svg>")),
    "preview with an external url()": svg(SVG.replace(b'fill="url(#g0)"', b'fill="url(https://example.com/a.svg#g)"')),
    "preview with a doctype": svg(SVG.replace(b"<defs>", b"<!DOCTYPE svg><defs>")),
    "preview with a namespaced svg script": svg(SVG.replace(b"</svg>", b'<s:script xmlns:s="http://www.w3.org/2000/svg">alert(1)</s:script></svg>')),
    "preview with a namespaced xhtml script": svg(SVG.replace(b"</svg>", b'<h:script xmlns:h="http://www.w3.org/1999/xhtml">alert(1)</h:script></svg>')),
    "preview with a set to javascript:": svg(SVG.replace(b"</svg>", b'<set attributeName="href" to="javascript:alert(1)"/></svg>')),
    "preview with a CSS-escaped url( in style": svg(SVG.replace(b"<defs>", b"<style>rect { fill: u\\72 l(https://example.com/a.svg#g) }</style><defs>")),
    "preview with an xhtml iframe": svg(SVG.replace(b"</svg>", b'<h:iframe xmlns:h="http://www.w3.org/1999/xhtml" src="https://example.com/"/></svg>')),
    "preview with a foreignObject": svg(SVG.replace(b"</svg>", b"<foreignObject><div>x</div></foreignObject></svg>")),
    "preview with an onclick handler": svg(SVG.replace(b"<line ", b'<line onclick="alert(1)" ')),
    "preview with an entity": svg(b'<svg xmlns="http://www.w3.org/2000/svg"><!ENTITY a "b"><text>&a;</text></svg>'),
    "preview with a doctype and entity": svg(b'<!DOCTYPE svg [<!ENTITY a "javascript:x">]>' + SVG),
    "preview with a CDATA section": svg(SVG.replace(b"..&lt;", b"<![CDATA[<script>]]>")),
    "preview with a style attribute": svg(SVG.replace(b"<line ", b'<line style="fill: red" ')),
    "preview with a namespaced attribute": svg(SVG.replace(b"<line ", b'<line xmlns:x="http://www.w3.org/1999/xlink" x:href="#g0" ')),
    "preview with a local use": svg(SVG.replace(b"</svg>", b'<use href="#g0"/></svg>')),
    "preview with an element outside the svg namespace": svg(SVG.replace(b"<line ", b'<line xmlns="http://example.com/" ')),
    "preview with an undefined entity": svg(SVG.replace(b"..&lt;", b"&nbsp;")),
    "preview that is not well formed": svg(SVG.replace(b"</svg>", b"<rect>")),
    "preview through a symlink": svg_symlink,
    "preview not UTF-8": svg(b"<svg>\xff</svg>"),
}

REFUSED_LAYERS = {
    "an unknown layer type": "video { speed: 10; }",
    "a layer without a type": "{ speed: 10; }",
    "an unknown property": "gradient { blur: 10; }",
    "another type's property": 'gradient { glyph: "x"; }',
    "opacity above 100": "gradient { opacity: 101; }",
    "opacity in percent": "gradient { opacity: 50%; }",
    "speed below 0": "gradient { speed: -1; }",
    "reach above 100": "blobs { reach: 100.5; }",
    "strength as a word": "blobs { strength: high; }",
    "five colours": "gradient { colors: #111, #222, #333, #444, #555; }",
    "empty colours": "gradient { colors: ; }",
    "a colour as url()": "gradient { colors: url(https://example.com/a.png); }",
    "a colour as var()": "gradient { colors: var(--tarn-accent); }",
    "a number as var()": "gradient { speed: var(--x); }",
    "an important value": "gradient { speed: 10 !important; }",
    "react outside the four": "blobs { react: chase; }",
    "gradient kind outside the three": "gradient { kind: diamond; }",
    "angle above 360": "gradient { angle: 361; }",
    "particle count 0": "particles { count: 0; }",
    "particle count above 400": "particles { count: 401; }",
    "particle count with a fraction": "particles { count: 1.5; }",
    "particle size below 1": "particles { size: 0 3; }",
    "particle size above 32": "particles { size: 1 33; }",
    "particle size min above max": "particles { size: 4 2; }",
    "particle size of three numbers": "particles { size: 1 2 3; }",
    "particle size with a comma": "particles { size: 1, 3; }",
    "particle shape outside the five": "particles { shape: heart; }",
    "glyph of two characters": 'particles { glyph: "xy"; }',
    "glyph outside ASCII": 'particles { glyph: "é"; }',
    "glyph unquoted": "particles { glyph: x; }",
    "glyph a space": 'particles { glyph: " "; }',
    "react quoted": 'blobs { react: "follow"; }',
    "gradient kind quoted": "gradient { kind: 'radial'; }",
    "particle shape quoted": 'particles { shape: "dot"; }',
    "particle motion quoted": 'particles { motion: "fall"; }',
    "grid kind quoted": 'grid { kind: "flat"; }',
    "sprite style quoted": sprite('style: "tiles";'),
    "sprite motion quoted": sprite('motion: "walk";'),
    "position quoted": sprite('position: "top";'),
    "a colour name Tarn does not know": "gradient { colors: banana; }",
    "currentcolor": "gradient { colors: #111, currentcolor; }",
    "particle motion outside the five": "particles { motion: spiral; }",
    "wave count above 8": "waves { count: 9; }",
    "wave thickness 0": "waves { thickness: 0; }",
    "wave thickness above 32": "waves { thickness: 33; }",
    "amplitude above 100": "waves { amplitude: 101; }",
    "blob count above 8": "blobs { count: 9; }",
    "softness below 0": "blobs { softness: -5; }",
    "grid spacing below 4": "grid { spacing: 3; }",
    "grid spacing above 64": "grid { spacing: 65; }",
    "grid kind outside the two": "grid { kind: hex; }",
    "one glyph character": 'glyphs { chars: "."; }',
    "seventeen glyph characters": 'glyphs { chars: "' + "a" * 17 + '"; }',
    "glyph characters outside ASCII": 'glyphs { chars: ".:ä"; }',
    "glyph characters with a tab": 'glyphs { chars: ".:\t#"; }',
    "density above 100": "glyphs { density: 101; }",
    "a sprite without frames": "sprite { style: tiles; }",
    "a sprite with 33 frames": sprite(frames=33),
    "a frame 121 columns wide": "sprite { " + frame(cols=121) + " }",
    "a frame 61 rows tall": "sprite { " + frame(rows=61) + " }",
    "a frame outside ASCII": "sprite { " + frame(char="█") + " }",
    "a frame with a control character": "sprite { " + frame(char="\x07") + " }",
    "a frame row with an escape": 'sprite { frame: "a\\"b"; }',
    "a frame without rows": "sprite { frame: ; }",
    "a frame row unquoted": "sprite { frame: abc; }",
    "a frame on another layer": "particles { " + frame() + " }",
    "sprite style outside the two": sprite("style: pixel;"),
    "tile below 2": sprite("tile: 1;"),
    "tile above 24": sprite("tile: 25;"),
    "frame rate 0": sprite("frame-rate: 0;"),
    "frame rate above 24": sprite("frame-rate: 25;"),
    "sprite count above 12": sprite("count: 13;"),
    "depth 0": sprite("depth: 0;"),
    "depth above 3": sprite("depth: 4;"),
    "scale above 4": sprite("scale: 5;"),
    "scale below 1": sprite("scale: 0.5;"),
    "tile with a unit": sprite("tile: 6px;"),
    "sprite motion outside the six": sprite("motion: swim;"),
    "position outside the nine": sprite("motion: still;", "position: middle;"),
    "a nested block": "gradient { :hover { speed: 1; } }",
    "something that is not a property": "gradient { speed 10; }",
}

ACCEPTED_LAYERS = [
    "gradient { opacity: 0; speed: 0; reach: 0; strength: 0; angle: 0; }",
    "gradient { opacity: 100; speed: 100; reach: 100; strength: 100; angle: 360; kind: conic; }",
    "gradient { colors: #111, #222222, #33333380, rgb(1 2 3 / 50%); }",
    "gradient { kind: RADIAL; speed: 12.5; react: none; }",
    "gradient { colors: RebeccaPurple, transparent, white, lightgoldenrodyellow; }",
    "particles { size: 3; }",
    "particles { size: 1.5 2.5; react: FOLLOW; }",
    sprite("tile: 2.5;", "frame-rate: 7.5;", "scale: 1.5;"),
    'particles { count: 1; size: 1 1; shape: glyph; glyph: "*"; motion: orbit; }',
    "particles { count: 400; size: 1 32; glyph: '~'; }",
    "waves { count: 1; thickness: 1; amplitude: 0; }",
    "waves { count: 8; thickness: 32; amplitude: 100; }",
    "blobs { count: 1; softness: 0; size: 0; }",
    "blobs { count: 8; softness: 100; size: 100; react: scatter; }",
    "grid { spacing: 4; kind: flat; }",
    "grid { spacing: 64; kind: perspective; }",
    'glyphs { chars: " ."; density: 0; }',
    'glyphs { chars: " .,:;i+*?%S#@$&!"; density: 100; }',
    sprite(frames=32),
    "sprite { " + frame(rows=60, cols=120, char="~") + " }",
    sprite("tile: 2;", "frame-rate: 1;", "count: 1;", "depth: 1;", "scale: 1;", "style: ascii;", "motion: still;", "position: bottom-right;"),
    sprite("tile: 24;", "frame-rate: 24;", "count: 12;", "depth: 3;", "scale: 4;", "react: avoid;"),
    "sprite { frame: \"\" '..1..' \"{;}:\"; }",
]
HEADER = '@tarn-backdrop { name: "T"; author: "T"; version: "1"; }\n'
CREATURE = 'creature { seed: 2; --tail: "sin(t)"; @mode swim { duration: "rand(1, 2)"; next: swim; } @part spot eye { glyph: "o"; } }\n'
OFFICIAL_CREATURES = {"butterflies": 2, "koi": 2, "jellyfish": 3, "dragonflies": 2, "frogs": 2, "cranes": 2, "crabs": 2}
OFFICIAL_SKIES = {"stargazer": 4}

REFUSED_CREATURES = {
    "a character outside printable ASCII": ('creature { @part spot eye { glyph: "\u00e9"; } }', "only printable ASCII characters and whitespace"),
    "a control character": ('creature { aim: "t\u0007"; }', "only printable ASCII characters and whitespace"),
    "url()": ("creature { grid: url(https://example.com/x.png); }", "must not use url\\(\\), var\\(\\)"),
    "var() in a formula": ('creature { @mode swim { duration: "var(--x)"; } }', "must not use url\\(\\), var\\(\\)"),
    "a block three levels deep": ('creature { @mode swim { @part spot eye { glyph: "o"; } } }', "must not hold nested blocks"),
    "a nested block other than @part or @mode": ("creature { :hover { seed: 1; } }", "a nested block must be @part or @mode"),
    "a declaration running into a block": ("creature { seed: 2 @mode swim { } }", "a nested block must be @part or @mode"),
    "something that is not a property": ("creature { seed 2; }", "holds something that is not a property"),
}

INVALID = {
    "id with capitals": field("id", "Moss"),
    "id with a slash": field("id", "moss/../x"),
    "id too long": field("id", "m" * 65),
    "id as a number": field("id", 7),
    "id as a list": field("id", ["moss"]),
    "duplicate id": lambda c, root: c["themes"].append(copy.deepcopy(c["themes"][2])),
    "entry not an object": lambda c, root: c["themes"].append(["moss"]),
    "scheme outside dark and light": field("scheme", "sepia"),
    "scheme in capitals": field("scheme", "Dark"),
    "missing scheme": without("scheme"),
    "sha256 in capitals": field("sha256", "B681ABAFAB8B36C4294A16119E3D6279231EC571F3B420DE5E10B25E85DF7320"),
    "sha256 too short": field("sha256", "b681abafab8b36c4"),
    "sha256 of another file": field("sha256", "0" * 64),
    "size of another file": field("size", 479),
    "size above 256 KiB": field("size", 262145),
    "size zero": field("size", 0),
    "size as a string": field("size", "478"),
    "size as a boolean": field("size", True),
    "theme file changed": theme_bytes((FIXTURES / "themes/moss/theme.css").read_bytes() + b"\n"),
    "theme file missing": missing,
    "theme file through a symlink": symlink,
    "theme file not UTF-8": lambda c, root: (
        (root / "themes/moss/theme.css").write_bytes(b"\xff\xfe"),
        c["themes"][2].update(sha256=hashlib.sha256(b"\xff\xfe").hexdigest(), size=2),
    ),
    "url on another repository": field("url", "https://github.com/someone/tarn-themes/releases/download/moss-2.1.0/theme.css"),
    "url outside releases": field("url", "https://example.com/moss-2.1.0/theme.css"),
    "url with another tag": field("url", "https://github.com/Quavon-dev/tarn-themes/releases/download/moss-9/theme.css"),
    "url with another file name": field("url", "https://github.com/Quavon-dev/tarn-themes/releases/download/moss-2.1.0/moss.css"),
    "url over http": field("url", "http://github.com/Quavon-dev/tarn-themes/releases/download/moss-2.1.0/theme.css"),
    "version with a slash": lambda c, root: c["themes"][2].update(version="2/1", url="https://github.com/Quavon-dev/tarn-themes/releases/download/moss-2/1/theme.css"),
    "version with a space": lambda c, root: c["themes"][2].update(version="2 1", url="https://github.com/Quavon-dev/tarn-themes/releases/download/moss-2 1/theme.css"),
    "page_css as a string": field("page_css", "yes"),
    "hosts without page_css": field("page_css", False),
    "host with capitals": field("hosts", ["GitHub.com"]),
    "host with a path": field("hosts", ["github.com/x"]),
    "hosts as a string": field("hosts", "github.com"),
    "http homepage": field("homepage", "http://example.com/"),
    "javascript homepage": field("homepage", "javascript:alert(1)"),
    "homepage with a user": field("homepage", "https://a@b.example/"),
    "homepage with a port": field("homepage", "https://example.com:8443/"),
    "homepage with a Cyrillic host": field("homepage", "https://еxample.com/"),
    "homepage with a backslash": field("homepage", "https://evil.com\\.example.com/"),
    "homepage too long": field("homepage", "https://example.com/" + "a" * 281),
    "homepage as a number": field("homepage", 1),
    "bidi control in the name": field("name", "Mo‮ss"),
    "zero-width space in the name": field("name", "M​oss"),
    "Hangul filler as the name": field("name", "ㅤ"),
    "variation selector in the name": field("name", "Mo️ss"),
    "unassigned character in the name": field("name", "Mo͸ss"),
    "soft hyphen in the author": field("author", "Fix­ture"),
    "paragraph separator in the description": field("description", "One Two"),
    "name of combining marks only": field("name", "̀́"),
    "three combining marks on one letter": field("name", "Mossé̂̃"),
    "name too long": field("name", "n" * 65),
    "description too long": field("description", "d" * 301),
    "author too long": field("author", "a" * 65),
    "empty author": field("author", ""),
    "missing description": without("description"),
    "extensions in a theme catalog": lambda c, root: c.__setitem__("extensions", [{"id": "x"}]),
    "revoked entry not an object": lambda c, root: c.__setitem__("revoked", ["x"]),
    "revoked entry with a bad sha256": lambda c, root: c.__setitem__("revoked", [{"id": "x", "sha256": "z" * 64}]),
    "wrong kind": lambda c, root: c.__setitem__("kind", "tarn-extension-catalog"),
    "scheme other than the file's": field("scheme", "light"),
    "name other than the file's": field("name", "Fern"),
    "version other than the file's": lambda c, root: c["themes"][2].update(version="3", url="https://github.com/Quavon-dev/tarn-themes/releases/download/moss-3/theme.css"),
    "a website the entry does not list": field("hosts", ["gitlab.com"]),
    "website styles without page_css": lambda c, root: c["themes"][2].update(page_css=False, hosts=[]),
    "two entries on one release": lambda c, root: c["themes"].extend(
        {**c["themes"][2], "id": i, "version": v, "url": f"https://github.com/Quavon-dev/tarn-themes/releases/download/{i}-{v}/theme.css"}
        for i, v in (("fern-x", "1"), ("fern", "x-1"))
    ),
    "a theme folder without an entry": lambda c, root: (root / "themes/stray").mkdir(),
    "homepage on an IPv4 address": field("homepage", "https://192.168.1.25/admin"),
    "a website in capitals the entry does not list": lambda c, root: rewrite_moss(c, root, b"@TARN-SITE gitlab.com { body { color: #fff; } }\n"),
    "homepage on a hyphen-only label": field("homepage", "https://a.--/"),
}

REFUSED_PREVIEW_VALUES = [
    "url(https://example.com/a.png)",
    "url(#a)",
    "var(--tarn-text)",
    "calc(1px + 2px)",
    "expression(alert(1))",
    "rgb(1 2 3)",
    "red",
    "#12345",
    "#1234567",
    "#ggg",
    "#fff; background: url(x)",
    "#fff}body{background:red",
    "linear-gradient(160deg, #fff, #000, #111)",
    "linear-gradient(160deg, url(x), #000)",
    "linear-gradient(160deg, var(--x), #000)",
    "linear-gradient(to right, #fff, #000)",
    "linear-gradient(400deg, #fff, #000)",
    "linear-gradient(-10deg, #fff, #000)",
    "linear-gradient(1.5deg, #fff, #000)",
    "radial-gradient(#fff, #000)",
    "linear-gradient(160deg, #fff, #000) url(x)",
    "\"#fff\"",
    "",
]


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "root"
        shutil.copytree(FIXTURES, self.root)
        self.catalog = json.loads((FIXTURES / "catalog.json").read_text())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_fixtures_are_valid(self):
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["blank", "fireflies", "glacier", "harbour", "lantern", "moss", "night-rain", "northern"])

    def test_the_official_catalog_is_valid(self):
        catalog = json.loads((REPO / "catalog.json").read_text())
        checked = store.check(catalog, REPO)
        self.assertEqual(sorted(checked), sorted(["aurora", "ember", "flames", "glow", "graphite", "sparkle", *OFFICIAL_CREATURES, *OFFICIAL_SKIES]))
        self.assertEqual([x["kind"] for x in catalog["effects"]], [x["id"] for x in catalog["effects"]])
        self.assertEqual((checked["ember"]["effect"], checked["graphite"]["effect"]), ("flames", None))
        self.assertEqual({x["id"]: (x["layers"], x["reacts"]) for x in catalog["backdrops"]}, {**{i: (n, True) for i, n in OFFICIAL_CREATURES.items()}, **{i: (n, False) for i, n in OFFICIAL_SKIES.items()}})
        for entry_id in [*OFFICIAL_CREATURES, *OFFICIAL_SKIES]:
            with self.subTest(entry_id):
                self.assertEqual(checked[entry_id]["layers"][-1]["type"], "creature")
                self.assertIsNotNone(checked[entry_id]["svg"])

    def test_invalid_effects_are_refused(self):
        for name, mutate in INVALID_EFFECTS.items():
            with self.subTest(name):
                root = self.tmp / name.replace(" ", "-")
                shutil.copytree(FIXTURES, root)
                catalog = copy.deepcopy(self.catalog)
                mutate(catalog, root)
                with self.assertRaises(store.Invalid):
                    store.check(catalog, root)

    def test_effect_values_tarn_reads_are_accepted(self):
        for value in ["--tarn-effect-intensity: 0", "--tarn-effect-intensity: 100", "--tarn-effect-speed: 5e1", "--tarn-effect-speed: .5",
                      "--tarn-effect-speed: +50", "--tarn-effect-colors: rgb(10 20 30 / 50%)", "--tarn-effect-colors: transparent, rgb(1e2 0 0)"]:
            with self.subTest(value):
                store.unusable_effect_value(f":root {{ --tarn-effect: glow; {value} }}")

    def test_effect_refusals_name_their_reason(self):
        reasons = {
            "effect kind outside the four": "kind must be one of glow, flames, aurora, sparkle",
            "effect kind other than the file's": "kind must be as in the effect file's --tarn-effect",
            "effect id shared with a theme": "ids are unique across themes, effects and backdrops",
            "effect url named theme.css": "url must be https://github.com/Quavon-dev/tarn-themes/releases/download/northern-1.2/effect.css",
            "effect url of a theme release": "already another entry's release",
            "effect size above 16 KiB": "size must be 1 to 16384 bytes",
            "effect file changed": "effects/northern/effect.css does not match",
            "effect file through a symlink": "not a regular file",
            "effect name other than the file's": "name must be as in the effect file's @tarn-effect block",
            "effect file without @tarn-effect": "exactly one @tarn-effect block",
            "effect file that draws nothing": "kind must be as in the effect file's --tarn-effect \\(None\\)",
            "an effect folder without an entry": "effects/stray: no catalog entry",
            "an effect kept under themes": "themes/northern: no catalog entry",
        }
        for name, reason in reasons.items():
            with self.subTest(name):
                root = self.tmp / ("reason-" + name.replace(" ", "-"))
                shutil.copytree(FIXTURES, root)
                catalog = copy.deepcopy(self.catalog)
                INVALID_EFFECTS[name](catalog, root)
                with self.assertRaisesRegex(store.Invalid, reason):
                    store.check(catalog, root)

    def test_a_catalog_without_effects_is_valid(self):
        del self.catalog["effects"]
        shutil.rmtree(self.root / "effects")
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["blank", "glacier", "harbour", "lantern", "moss", "night-rain"])

    def test_a_catalog_without_backdrops_is_valid(self):
        del self.catalog["backdrops"]
        shutil.rmtree(self.root / "backdrops")
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["fireflies", "glacier", "harbour", "lantern", "moss", "northern"])

    def test_effect_tokens_read_only_strict_values(self):
        self.assertEqual(store.effect_tokens(NORTHERN.decode()), ("aurora", ["#3ddc97", "#4c6fff", "#fff"], 3))
        self.assertEqual(store.effect_tokens(":root { --tarn-search-effect: FLAMES; --tarn-search-color: #ff6a00cc }"), ("flames", ["#ff6a00"], 1))
        self.assertEqual(store.effect_tokens(":root { --tarn-effect: glow; --tarn-effect: fire }"), ("glow", [], 0), "an unusable value keeps the last good one")
        self.assertEqual(store.effect_tokens(":root { --tarn-effect: glow; --tarn-effect: none }"), (None, [], 0))
        self.assertEqual(store.effect_tokens("@tarn-site x.com { :root { --tarn-effect: glow } }"), (None, [], 0))
        for colours in ("url(x), #fff", "#fff, #000, #111, #222", "var(--x)", "#fff url(y)", "#fff, #000 !important", "#12345", "rgb(1 2)", '"red"', ""):
            with self.subTest(colours):
                self.assertEqual(store.effect_tokens(f":root {{ --tarn-effect: sparkle; --tarn-effect-colors: {colours} }}"), ("sparkle", [], 0))

    def test_effect_tokens_read_quoted_names(self):
        self.assertEqual(store.effect_tokens(':root { --tarn-effect: "glow" }'), ("glow", [], 0))
        self.assertEqual(store.effect_tokens(":root { --tarn-search-effect: 'Flames' }"), ("flames", [], 0))
        self.assertEqual(store.effect_tokens(':root { --tarn-effect: "glow; --tarn-effect: flames" }'), (None, [], 0))
        self.assertEqual(store.effect_tokens(':root { --x: "}"; --tarn-effect: aurora }'), ("aurora", [], 0))

    def test_named_effect_tokens_win_in_any_order(self):
        for css in (
            "--tarn-effect: glow; --tarn-search-effect: flames; --tarn-effect-colors: #111, #222; --tarn-search-color: #333",
            "--tarn-search-effect: flames; --tarn-effect: glow; --tarn-search-color: #333; --tarn-effect-colors: #111, #222",
        ):
            with self.subTest(css):
                self.assertEqual(store.effect_tokens(f":root {{ {css} }}"), ("glow", ["#111", "#222"], 2))
        self.assertEqual(store.effect_tokens(":root { --tarn-search-effect: flames } :root { --tarn-effect: glow }"), ("glow", [], 0))

    def test_effect_colours_count_every_colour_tarn_reads(self):
        for colours, shown, count in (
            ("red", [], 1),
            ("rgb(1 2 3)", [], 1),
            ("rgb(255, 0, 0), hsl(120deg 50% 50% / 0.5), #abcdef80", ["#abcdef"], 3),
            ("RebeccaPurple, #fff", ["#fff"], 2),
        ):
            with self.subTest(colours):
                self.assertEqual(store.effect_tokens(f":root {{ --tarn-effect: sparkle; --tarn-effect-colors: {colours} }}"), ("sparkle", shown, count))
        self.assertEqual(store.effect_tokens(":root { --tarn-effect: glow; --tarn-search-color: hsl(0 0% 100%) }"), ("glow", [], 1))

    def test_a_duplicate_id_reports_no_stray_folder(self):
        self.catalog["effects"][0].update(id="moss", url=f"{RELEASE}moss-1.2/effect.css")
        shutil.copytree(self.root / "effects/northern", self.root / "effects/moss")
        with self.assertRaises(store.Invalid) as raised:
            store.check(self.catalog, self.root)
        self.assertIn("ids are unique across themes, effects and backdrops", str(raised.exception))
        self.assertNotIn("effects/moss: no catalog entry", str(raised.exception))

    def test_themes_with_an_effect_are_marked(self):
        checked = store.check(self.catalog, self.root)
        self.assertEqual({k: v.get("effect") for k, v in checked.items() if "effect" in v}, {"glacier": None, "harbour": None, "lantern": "glow", "moss": None})

    def test_invalid_entries_are_refused(self):
        for name, mutate in INVALID.items():
            with self.subTest(name):
                root = self.tmp / name.replace(" ", "-")
                shutil.copytree(FIXTURES, root)
                catalog = copy.deepcopy(self.catalog)
                mutate(catalog, root)
                with self.assertRaises(store.Invalid):
                    store.check(catalog, root)

    def test_refusals_name_their_reason(self):
        reasons = {
            "theme file changed": "does not match the entry's sha256 and size",
            "sha256 of another file": "does not match",
            "url with another tag": "url must be",
            "scheme outside dark and light": "scheme must be",
            "hosts without page_css": "page_css",
            "three combining marks on one letter": "combining marks",
            "name of combining marks only": "visible",
            "theme file through a symlink": "not a regular file",
            "theme file not UTF-8": "not UTF-8",
            "scheme other than the file's": "scheme must be as in the theme file",
            "name other than the file's": "name must be as in the theme file",
            "version other than the file's": "version must be as in the theme file",
            "a website the entry does not list": "every @tarn-site host",
            "website styles without page_css": "page_css must be true",
            "two entries on one release": "already another entry's release",
            "a theme folder without an entry": "themes/stray: no catalog entry",
            "homepage on an IPv4 address": "homepage",
            "a website in capitals the entry does not list": "every @tarn-site host",
            "homepage on a hyphen-only label": "homepage",
        }
        for name, reason in reasons.items():
            with self.subTest(name):
                root = self.tmp / ("reason-" + name.replace(" ", "-"))
                shutil.copytree(FIXTURES, root)
                catalog = copy.deepcopy(self.catalog)
                INVALID[name](catalog, root)
                with self.assertRaisesRegex(store.Invalid, reason):
                    store.check(catalog, root)

    def test_homepage_is_optional(self):
        del self.catalog["themes"][0]["homepage"]
        store.check(self.catalog, self.root)

    def test_plain_text_with_combining_marks_is_accepted(self):
        for text in VALID_TEXT:
            with self.subTest(text):
                self.catalog["themes"][2]["description"] = text
                store.check(self.catalog, self.root)

    def test_cli_reports_a_hash_mismatch_as_an_error(self):
        self.catalog["themes"][2]["sha256"] = "0" * 64
        catalog = self.tmp / "catalog.json"
        catalog.write_text(json.dumps(self.catalog))
        script = Path(store.__file__)
        result = subprocess.run([sys.executable, "-I", str(script), "check", str(catalog), "--root", str(self.root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith("::error::moss: "), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_preview_accepts_hex_and_simple_gradients(self):
        self.assertEqual(store.preview_value("accent", "#ABCDEF"), "#abcdef")
        self.assertEqual(store.preview_value("text", "#fff"), "#fff")
        self.assertEqual(store.preview_value("muted", "#ffe2ccbf"), "#ffe2ccbf")
        self.assertEqual(store.preview_value("backdrop", "linear-gradient( 160deg ,#1D1D1F,  #161617 )"), "linear-gradient(160deg, #1d1d1f, #161617)")

    def test_preview_refuses_everything_else(self):
        for value in REFUSED_PREVIEW_VALUES:
            for token in ("backdrop", "accent"):
                with self.subTest(token=token, value=value):
                    with self.assertRaises(store.Invalid):
                        store.preview_value(token, value)
        with self.assertRaises(store.Invalid):
            store.preview_value("accent", "linear-gradient(160deg, #fff, #000)")

    def test_preview_reads_only_top_level_root_tokens(self):
        css = (self.root / "themes/moss/theme.css").read_text()
        tokens = store.preview(css)
        self.assertEqual(tokens["accent"], "#4f8a5b")
        self.assertEqual(tokens["text"], store.PREVIEW_DEFAULTS["text"])
        self.assertEqual(tokens["sidebar"], "linear-gradient(180deg, #1f2d23, #18231b)")
        self.assertEqual(set(tokens), set(store.PREVIEW_DEFAULTS))

    def test_unquoted_header_values_count(self):
        self.assertEqual(store.file_header("@TARN-THEME { name: Moss; version: 1; scheme: Dark; }"), {"name": "Moss", "scheme": "dark"})
        with self.assertRaisesRegex(store.Invalid, "exactly one @tarn-theme"):
            store.file_header('@tarn-theme { name: "A"; } @tarn-theme { name: "B"; }')

    def test_preview_ignores_braces_inside_strings(self):
        css = '@tarn-theme { name: "a{b"; scheme: dark; } :root { --tarn-accent: #ff0000; }'
        self.assertEqual(store.preview(css)["accent"], "#ff0000")

    def test_preview_drops_hostile_values(self):
        css = ":root { --tarn-accent: url(https://evil.example/x); --tarn-text: #fff;} body{} :root{--tarn-surface: var(--x)}"
        tokens = store.preview(css)
        self.assertEqual(tokens["accent"], store.PREVIEW_DEFAULTS["accent"])
        self.assertEqual(tokens["surface"], store.PREVIEW_DEFAULTS["surface"])
        self.assertEqual(tokens["text"], "#fff")

    def test_official_previews_match_their_themes(self):
        tokens = store.preview((REPO / "themes/ember/theme.css").read_text())
        self.assertEqual(tokens["accent"], "#c2410c")
        self.assertEqual(tokens["backdrop"], "linear-gradient(160deg, #1c110b, #120a06)")

    def test_catalog_must_be_an_object(self):
        with self.assertRaises(store.Invalid):
            store.check([], self.root)

    def test_build_refuses_a_theme_file_that_differs_from_the_index(self):
        index = self.tmp / "index.json"
        index.write_text(json.dumps(self.catalog))
        sig = self.tmp / "index.sig"
        sig.write_bytes(b"\x01" * 64)
        (self.root / "themes/glacier/theme.css").write_text(":root { --tarn-accent: #000000; }\n")
        with self.assertRaisesRegex(store.Invalid, "glacier"):
            store.build(index, sig, self.root, self.tmp / "site")

    def test_build_is_deterministic_escaped_and_keeps_the_index(self):
        self.catalog["revoked"] = [{"id": "lantern", "sha256": self.catalog["themes"][1]["sha256"]}]
        index = self.tmp / "index.json"
        index.write_text(json.dumps(self.catalog))
        sig = self.tmp / "index.sig"
        sig.write_bytes(b"\x01" * 64)
        outputs = []
        for n in range(2):
            out = self.tmp / f"site{n}"
            store.build(index, sig, self.root, out)
            outputs.append({p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()})
        self.assertEqual(outputs[0], outputs[1])
        site = outputs[0]
        self.assertEqual(site[Path("index.json")], index.read_bytes())
        self.assertEqual(site[Path("index.sig")], sig.read_bytes())
        self.assertEqual(site[Path("CNAME")], b"themes.tarnbrowser.com\n")
        self.assertNotIn(Path("theme/lantern/index.html"), site)
        page = site[Path("theme/moss/index.html")].decode()
        self.assertIn("Example &lt;Tools&gt; &amp; Co", page)
        self.assertNotIn("<Tools>", page)
        self.assertIn('<a class="pill solid" href="https://themes.tarnbrowser.com/install/moss">Install in Tarn', page)
        self.assertIn("Tarn asks before it installs anything and shows what the theme changes.", page)
        self.assertIn('data-preview="moss"', page)
        self.assertIn("On github.com", page)
        self.assertNotIn(Path("install/lantern/index.html"), site)
        for theme_id in ("glacier", "moss"):
            with self.subTest(theme_id):
                self.assertIn(f'href="https://themes.tarnbrowser.com/install/{theme_id}"', site[Path(f"theme/{theme_id}/index.html")].decode())
                fallback = site[Path(f"install/{theme_id}/index.html")].decode()
                self.assertIn(f"<code>https://themes.tarnbrowser.com/install/{theme_id}</code>", fallback)
                self.assertIn(f'href="../../theme/{theme_id}/"', fallback)
                self.assertIn(f'data-preview="{theme_id}"', fallback)
        fallback = site[Path("install/moss/index.html")].decode()
        name = store.e(self.catalog["themes"][2]["name"])
        self.assertIn(f"Open this link in Tarn to install {name}", fallback)
        self.assertIn(f"About {name}</a>", fallback)
        self.assertNotIn("style=", fallback)
        self.assertNotIn("<style", fallback)
        previews = site[Path("previews.css")].decode()
        self.assertIn('[data-preview="moss"]{--p-backdrop:linear-gradient(170deg, #17211a, #0f1611);', previews)
        self.assertNotIn("#ff0000", previews)
        self.assertNotIn("background-color", previews)
        self.assertNotIn("lantern", previews)
        search = json.loads(site[Path("search.json")])
        self.assertEqual([x["id"] for x in search], ["blank", "fireflies", "glacier", "harbour", "moss", "night-rain", "northern"])
        self.assertEqual(search[2], {k: self.catalog["themes"][0][k] for k in ("id", "name", "description", "author", "scheme")} | {"type": "theme"})
        self.assertEqual((search[1]["type"], search[1]["kind"]), ("effect", "sparkle"))
        pages = [p for p in site if p.suffix == ".html"]
        self.assertGreater(len(pages), 12)
        for path in pages:
            with self.subTest(str(path)):
                html = site[path].decode()
                self.assertNotIn("style=", html)
                self.assertNotIn("<style", html)
                self.assertIn('<a href="https://tarnbrowser.com/imprint">Imprint</a>', html)
                self.assertIn('<a href="https://tarnbrowser.com/privacy">Privacy</a>', html)


    def build_site(self):
        index = self.tmp / "index.json"
        index.write_text(json.dumps(self.catalog))
        sig = self.tmp / "index.sig"
        sig.write_bytes(b"\x01" * 64)
        out = self.tmp / "site"
        store.build(index, sig, self.root, out)
        return {str(p.relative_to(out)): p.read_text() for p in out.rglob("*") if p.suffix in (".html", ".css", ".json")}

    def test_build_has_effect_pages_and_category_listings(self):
        site = self.build_site()
        page = site["effect/fireflies/index.html"]
        self.assertIn("by &lt;Night&gt; &amp; Co", page)
        self.assertNotIn("<Night>", page)
        self.assertIn('<a class="pill solid" href="https://themes.tarnbrowser.com/install/fireflies">Install in Tarn', page)
        self.assertIn("shows what the effect changes", page)
        self.assertIn('<div class="preview fx fx-sparkle large" data-preview="fireflies"', page)
        self.assertIn("<dt>Colours</dt><dd>Your theme&#x27;s</dd>", page)
        self.assertIn("<dt>Colours</dt><dd>3 of its own</dd>", site["effect/northern/index.html"])
        fallback = site["install/northern/index.html"]
        self.assertIn("<code>https://themes.tarnbrowser.com/install/northern</code>", fallback)
        self.assertIn('href="../../effect/northern/"', fallback)
        self.assertIn('data-preview="northern"', fallback)
        self.assertNotIn("theme/northern/index.html", site)
        previews = site["previews.css"]
        self.assertIn('[data-preview="northern"]{', previews)
        self.assertIn("--p-fx-1:#3ddc97;--p-fx-2:#4c6fff;--p-fx-3:#fff}", previews)
        self.assertIn("--p-fx-1:#ffd166;--p-fx-2:#ffd166;--p-fx-3:#ffd166}", previews)
        self.assertNotIn("url(", previews)
        self.assertNotIn("#000000", previews)
        members = {
            "index.html": ["blank", "fireflies", "glacier", "harbour", "lantern", "moss", "night-rain", "northern"],
            "category/themes/index.html": ["glacier", "harbour", "lantern", "moss"],
            "category/effects/index.html": ["fireflies", "northern"],
            "category/backdrops/index.html": ["blank", "night-rain"],
            "category/with-effect/index.html": ["lantern"],
            "category/with-backdrop/index.html": ["harbour"],
            "scheme/dark/index.html": ["harbour", "lantern", "moss"],
            "scheme/light/index.html": ["glacier"],
        }
        for path, ids in members.items():
            with self.subTest(path):
                html = site[path]
                self.assertEqual(re.findall(r'<li class="card" data-id="([a-z0-9-]+)"', html), ids)
                for key in ("themes", "effects", "backdrops", "with-effect", "with-backdrop", "dark", "light"):
                    self.assertIn(f'data-filter="{key}"', html)
        self.assertIn('<input type="hidden" name="filter" value="with-effect">', site["category/with-effect/index.html"])
        self.assertIn('data-filters="themes dark with-effect"', site["index.html"])
        self.assertIn("Dark · with Glow · by Fixture Labs", site["index.html"])
        self.assertIn("Effect · Aurora · by Fixture Labs", site["index.html"])
        self.assertIn('<a href="../../category/with-effect/">With Glow</a>', site["theme/lantern/index.html"])
        self.assertIn("<dt>Search bar effect</dt><dd>None</dd>", site["theme/moss/index.html"])
        search = {x["id"]: x for x in json.loads(site["search.json"])}
        self.assertEqual(search["lantern"]["effect"], "glow")
        self.assertNotIn("effect", search["moss"])
        northern = self.catalog["effects"][0]
        self.assertEqual(search["northern"], {k: northern[k] for k in ("id", "name", "description", "author", "kind")} | {"type": "effect"})
        for path, html in site.items():
            if path.endswith(".html"):
                with self.subTest(path):
                    self.assertNotIn("style=", html)
                    self.assertNotIn("<style", html)
                    self.assertNotIn("<script>", html)

    def test_a_revoked_effect_leaves_the_site(self):
        self.catalog["revoked"] = [{"id": "northern", "sha256": self.catalog["effects"][0]["sha256"]}]
        site = self.build_site()
        self.assertNotIn("effect/northern/index.html", site)
        self.assertNotIn("install/northern/index.html", site)
        self.assertNotIn("northern", site["previews.css"])
        self.assertNotIn("northern", site["search.json"])

    def refused(self, mutate, name):
        root = self.tmp / ("x-" + str(abs(hash(name))))
        shutil.copytree(FIXTURES, root)
        catalog = copy.deepcopy(self.catalog)
        mutate(catalog, root)
        return lambda: store.check(catalog, root)

    def test_invalid_backdrops_are_refused(self):
        for name, mutate in INVALID_BACKDROPS.items():
            with self.subTest(name):
                with self.assertRaises(store.Invalid):
                    self.refused(mutate, name)()

    def test_layer_values_tarn_ignores_are_refused(self):
        for name, layer in REFUSED_LAYERS.items():
            with self.subTest(name):
                with self.assertRaises(store.Invalid):
                    self.refused(blank_with(f"@tarn-layer {layer}\n"), name)()
                with self.assertRaises(store.Invalid):
                    store.backdrop_layers(HARBOUR.decode() + f"@tarn-layer {layer}\n")

    def test_layer_values_at_their_limits_are_accepted(self):
        for layer in ACCEPTED_LAYERS:
            with self.subTest(layer[:60]):
                self.assertEqual(len(store.backdrop_layers(HEADER + f"@tarn-layer {layer}\n", whole_file=True)), 1)
        four = HEADER + "".join(f"@tarn-layer {layer}\n" for layer in ACCEPTED_LAYERS[:4])
        self.assertEqual(len(store.backdrop_layers(four, whole_file=True)), 4)
        self.assertEqual(store.backdrop_layers(HEADER, whole_file=True), [])
        self.refused(blank_with("".join(f"@tarn-layer {layer}\n" for layer in ACCEPTED_LAYERS[-4:]), 4, True), "four at limits")()

    def test_backdrop_refusals_name_their_reason(self):
        reasons = {
            "backdrop id shared with an effect": "ids are unique across themes, effects and backdrops",
            "backdrop url named effect.css": "url must be https://github.com/Quavon-dev/tarn-themes/releases/download/night-rain-1.0/backdrop.css",
            "backdrop size above 256 KiB": "size must be 1 to 262144 bytes",
            "backdrop file changed": "backdrops/night-rain/backdrop.css does not match",
            "backdrop name other than the file's": "name must be as in the backdrop file's @tarn-backdrop block",
            "backdrop layers other than the file's": "layers and reacts must be as in the backdrop file \\(4 and true\\)",
            "backdrop reacts other than the file's": "layers and reacts must be as in the backdrop file \\(4 and true\\)",
            "backdrop layers as true": "layers must be a whole number",
            "backdrop reacts as 1": "reacts must be true or false",
            "backdrop file without @tarn-backdrop": "exactly one @tarn-backdrop block",
            "backdrop with five layers": "at most 4 @tarn-layer blocks",
            "backdrop file with another rule": "only its @tarn-backdrop block and @tarn-layer blocks",
            "backdrop meta block with url()": "must not use url",
            "a backdrop folder without an entry": "backdrops/stray: no catalog entry",
            "theme with five layers": "^harbour: a backdrop has at most 4",
            "theme layer with a value Tarn ignores": "count must be a whole number from 1 to 8",
            "preview with a script": "preview.svg must start with <svg",
            "preview through a symlink": "preview.svg is not a regular file",
        }
        for name, reason in reasons.items():
            with self.subTest(name):
                with self.assertRaisesRegex(store.Invalid, reason):
                    self.refused(INVALID_BACKDROPS[name], name)()
        layer_reasons = {
            "an unknown layer type": "the layer type must be one of gradient, particles, waves, blobs, grid, glyphs, sprite",
            "another type's property": "glyph is not a property of a gradient layer",
            "opacity above 100": "opacity must be a number from 0 to 100",
            "a colour as var()": "must not use url\\(\\), var\\(\\)",
            "five colours": "colors must be one to 4 colours",
            "particle size min above max": "size must be one number or two numbers",
            "a sprite with 33 frames": "a sprite needs 1 to 32 frame declarations",
            "a frame 121 columns wide": "frame must be 1 to 60 quoted rows of at most 120 printable ASCII characters",
            "depth above 3": "depth must be a whole number from 1 to 3",
        }
        for name, reason in layer_reasons.items():
            with self.subTest(name):
                with self.assertRaisesRegex(store.Invalid, reason):
                    store.backdrop_layers(HEADER + f"@tarn-layer {REFUSED_LAYERS[name]}\n", whole_file=True)

    def test_backdrop_layers_are_read(self):
        checked = store.check(self.catalog, self.root)
        rain = checked["night-rain"]
        self.assertEqual([layer["type"] for layer in rain["layers"]], ["gradient", "blobs", "particles", "sprite"])
        self.assertEqual([layer["reacts"] for layer in rain["layers"]], [False, True, False, True])
        self.assertEqual(rain["preview"]["bd-1"], "#0b1022")
        self.assertEqual(rain["svg"], SVG)
        self.assertEqual((checked["blank"]["layers"], checked["blank"]["svg"]), ([], None))
        self.assertEqual([checked["blank"]["preview"][f"bd-{n}"] for n in range(1, 5)], store.BACKDROP_DEFAULTS)
        self.assertEqual([layer["type"] for layer in checked["harbour"]["layers"]], ["waves", "glyphs"])
        self.assertEqual({k: bool(v["layers"]) for k, v in checked.items() if "effect" in v}, {"glacier": False, "harbour": True, "lantern": False, "moss": False})

    def test_preview_svg_may_hold_what_tarn_writes(self):
        extras = (b'<circle cx="-3.50" cy="2.00" r="1.25" fill="url(#g0)" fill-opacity="0.500"/>', b'<linearGradient id="g12" x1="0.415" y1="0.007" x2="0.585" y2="0.993"/>', b"<text>conversion onward</text>")
        for extra in extras:
            with self.subTest(extra):
                (self.root / "backdrops/night-rain/preview.svg").write_bytes(SVG.replace(b"</svg>", extra + b"</svg>"))
                store.check(self.catalog, self.root)

    def test_backdrop_header_holds_only_tarns_fields(self):
        layer = "@tarn-layer waves { count: 2; }\n"
        for header in ('@tarn-backdrop { name: "T"; icon: "x"; }', '@tarn-backdrop { name: "T"; scheme: dark; }', '@tarn-backdrop { name: ""; }', "@tarn-backdrop { name: 1; }"):
            with self.subTest(header):
                with self.assertRaisesRegex(store.Invalid, "holds only name, author, version"):
                    store.backdrop_layers(header + layer, whole_file=True)
        for css in (HEADER + HEADER + layer, layer):
            with self.subTest(css):
                with self.assertRaisesRegex(store.Invalid, "exactly one @tarn-backdrop block"):
                    store.backdrop_layers(css, whole_file=True)
        self.assertEqual(len(store.backdrop_layers("@tarn-backdrop { name: Rain; author: 'A'; }\n" + layer, whole_file=True)), 1)

    def test_creature_layers_are_checked_structurally(self):
        self.assertEqual(store.backdrop_layers(HEADER + f"@tarn-layer {CREATURE}", whole_file=True), [{"type": "creature", "colours": [], "reacts": False}])
        for body, reacts in (("react: scatter;", True), ("react: NONE; click: food;", True), ("react: none; click: push;", False), ('@part spot eye { react: avoid; }', False)):
            with self.subTest(body):
                self.assertEqual(store.backdrop_layers(HEADER + f"@tarn-layer creature {{ {body} }}\n", whole_file=True)[0]["reacts"], reacts)
        for name, (layer, reason) in REFUSED_CREATURES.items():
            with self.subTest(name):
                with self.assertRaisesRegex(store.Invalid, reason):
                    store.backdrop_layers(HEADER + f"@tarn-layer {layer}\n", whole_file=True)
                with self.assertRaises(store.Invalid):
                    self.refused(blank_with(f"@tarn-layer {layer}\n"), name)()

    def test_a_backdrop_has_at_most_two_creature_layers(self):
        two = HEADER + f"@tarn-layer {CREATURE}" * 2 + "@tarn-layer grid { spacing: 8; }\n" * 2
        self.assertEqual([layer["type"] for layer in store.backdrop_layers(two, whole_file=True)], ["creature", "creature", "grid", "grid"])
        with self.assertRaisesRegex(store.Invalid, "at most 2 creature layers"):
            store.backdrop_layers(HEADER + f"@tarn-layer {CREATURE}" * 3, whole_file=True)
        with self.assertRaisesRegex(store.Invalid, "at most 4 @tarn-layer blocks"):
            store.backdrop_layers(two + "@tarn-layer grid { spacing: 8; }\n", whole_file=True)
        self.refused(blank_with(f"@tarn-layer {CREATURE}" * 2, 2), "two creatures")()

    def test_a_theme_may_carry_a_creature_layer(self):
        checked = self.refused(harbour_with(f"@tarn-layer {CREATURE}"), "theme creature")()
        self.assertEqual([layer["type"] for layer in checked["harbour"]["layers"]], ["waves", "glyphs", "creature"])
        for name, text in (("three", f"@tarn-layer {CREATURE}" * 3), ("five layers", f"@tarn-layer {CREATURE}" * 2 + "@tarn-layer grid { spacing: 8; }\n"), ("deep", f"@tarn-layer {REFUSED_CREATURES['a block three levels deep'][0]}\n")):
            with self.subTest(name):
                with self.assertRaisesRegex(store.Invalid, "^harbour: "):
                    self.refused(harbour_with(text), name)()

    def test_build_has_backdrop_pages(self):
        site = self.build_site()
        page = site["backdrop/night-rain/index.html"]
        self.assertIn("by &lt;Rain&gt; &amp; Co", page)
        self.assertNotIn("<Rain>", page)
        self.assertIn('<a class="pill solid" href="https://themes.tarnbrowser.com/install/night-rain">Install in Tarn', page)
        self.assertIn("shows what the backdrop changes", page)
        self.assertIn('<img src="../../backdrop/night-rain/preview.svg" alt="">', page)
        self.assertIn("<dt>Draws</dt><dd>4 layers (gradient, blobs, particles, sprite) behind the start page</dd>", page)
        self.assertIn("<dt>Reacts to your pointer</dt><dd>Yes, on the start page</dd>", page)
        blank = site["backdrop/blank/index.html"]
        self.assertIn('<div class="preview bd large" data-preview="blank" aria-hidden="true">\n<span class="bd-art"></span>', blank)
        self.assertIn("<dt>Draws</dt><dd>Nothing behind the start page</dd>", blank)
        self.assertIn("<dt>Reacts to your pointer</dt><dd>No</dd>", blank)
        self.assertIn('src="../../backdrop/night-rain/preview.svg"', site["install/night-rain/index.html"])
        self.assertIn('src="./backdrop/night-rain/preview.svg"', site["index.html"])
        self.assertIn("Backdrop · 4 layers · by &lt;Rain&gt; &amp; Co", site["index.html"])
        self.assertIn("Backdrop · Nothing · by Fixture Labs", site["index.html"])
        self.assertIn('data-filters="themes dark with-backdrop"', site["index.html"])
        self.assertIn("Dark · with a backdrop · by Fixture Labs", site["index.html"])
        harbour = site["theme/harbour/index.html"]
        self.assertIn('<a href="../../category/with-backdrop/">Includes a backdrop</a>', harbour)
        self.assertIn("<dt>Backdrop</dt><dd>2 layers</dd>", harbour)
        self.assertIn("<dt>Backdrop</dt><dd>None</dd>", site["theme/moss/index.html"])
        self.assertIn("--p-bd-1:#4c6fff;--p-bd-2:#8ab4ff;--p-bd-3:#c7d8ff;--p-bd-4:#ffffff}", site["previews.css"])
        search = {x["id"]: x for x in json.loads(site["search.json"])}
        self.assertEqual(search["night-rain"]["layers"], ["gradient", "blobs", "particles", "sprite"])
        self.assertEqual(search["blank"], {k: self.catalog["backdrops"][1][k] for k in ("id", "name", "description", "author")} | {"type": "backdrop"})
        self.assertEqual(search["harbour"]["layers"], ["waves", "glyphs"])
        self.assertNotIn("layers", search["moss"])
        out = self.tmp / "site"
        self.assertEqual((out / "backdrop/night-rain/preview.svg").read_bytes(), SVG)
        self.assertFalse((out / "backdrop/blank/preview.svg").exists())

    def test_a_revoked_backdrop_leaves_the_site(self):
        self.catalog["revoked"] = [{"id": "night-rain", "sha256": self.catalog["backdrops"][0]["sha256"]}]
        site = self.build_site()
        self.assertNotIn("backdrop/night-rain/index.html", site)
        self.assertNotIn("install/night-rain/index.html", site)
        self.assertNotIn("night-rain", site["previews.css"])
        self.assertNotIn("night-rain", site["search.json"])
        self.assertFalse((self.tmp / "site/backdrop/night-rain").exists())


if __name__ == "__main__":
    unittest.main()
