import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

SITE = "https://themes.tarnbrowser.com"
DOMAIN = "themes.tarnbrowser.com"
KIND = "tarn-theme-catalog"
RELEASES = "https://github.com/Quavon-dev/tarn-themes/releases/download/"
STATIC = Path(__file__).resolve().parent / "static"
LANDING = "https://tarnbrowser.com/"
GET_TARN = LANDING + "#get-tarn"
PRIVACY = LANDING + "privacy"
IMPRINT = LANDING + "imprint"
ARROW = '<span class="arrow" aria-hidden="true"><svg viewBox="0 0 16 16" width="14" height="14"><path d="M3 8h10M9 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></span>'

SCHEMES = {"dark": "Dark", "light": "Light"}
EFFECTS = {"glow": "Glow", "flames": "Flames", "aurora": "Aurora", "sparkle": "Sparkle"}
CATEGORIES = {"themes": "Themes", "effects": "Effects", "with-effect": "Themes with an effect"}
FILTERS = {**CATEGORIES, **SCHEMES}

ID = re.compile(r"[a-z0-9-]{1,64}")
VERSION = re.compile(r"[A-Za-z0-9._+-]{1,64}")
SHA256 = re.compile(r"[0-9a-f]{64}")
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HOST = re.compile(rf"(?:{LABEL}\.)+(?=[a-z0-9-]*[a-z])(?:{LABEL})")
SITE_HOST = re.compile(r"[a-z0-9.*-]{1,253}")
INVISIBLE = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}
FILLERS = {0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0, *range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}
MARKS = {"Mn", "Me"}
MAX_MARKS = 2
LIMITS = {"name": 64, "description": 300, "author": 64, "version": 64}
HOMEPAGE_LIMIT = 300
MAX_THEME_BYTES = 256 * 1024
MAX_EFFECT_BYTES = 16 * 1024
FIELDS = {"id": str, "name": str, "description": str, "author": str, "version": str, "scheme": str, "url": str, "sha256": str, "size": int}
EFFECT_FIELDS = {**{k: v for k, v in FIELDS.items() if k != "scheme"}, "kind": str}

HEX = r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})"
COLOUR = re.compile(HEX)
GRADIENT = re.compile(rf"linear-gradient\(\s*([0-9]{{1,3}})deg\s*,\s*({HEX})\s*,\s*({HEX})\s*\)")
COMMENT = re.compile(r"/\*.*?(?:\*/|$)", re.S)
STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
META = {block: re.compile(rf"@tarn-{block}\s*\{{([^}}]*)\}}", re.I) for block in ("theme", "effect")}
META_FIELD = re.compile(r'\s*([a-z]+)\s*:\s*(?:"([^"]*)"|(-?[A-Za-z_][\w-]*))\s*;?', re.I)
SITE_RULE = re.compile(r"@tarn-site\s+([^{]+)\{", re.I)
PREVIEW_DEFAULTS = {
    "backdrop": "linear-gradient(160deg, #10243a, #0c1d31)",
    "sidebar": "linear-gradient(180deg, #173a5a, #112d48)",
    "surface": "#173350",
    "accent": "#1f75b0",
    "text": "#f4f9fd",
    "muted": "#d9ecfabf",
}
GRADIENT_TOKENS = {"backdrop", "sidebar"}
EFFECT_DEFAULTS = {"glow": "#4c9fff", "flames": "#ff6a00", "aurora": "#3ddc97", "sparkle": "#ffd166"}
MAX_EFFECT_COLOURS = 3
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?:%|deg)?"
COLOUR_ITEM = re.compile(rf"{HEX}|(?:rgba?|hsla?)\(\s*{NUMBER}(?:\s*[,/]?\s*{NUMBER}){{2,3}}\s*\)|[a-z]+", re.I)
PERCENT = re.compile(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")
TOP_COMMA = re.compile(r",(?![^()]*\))")
TEXT = re.compile(r'"([^"\\\n]*)"|\'([^\'\\\n]*)\'|(-?[A-Za-z_][\w-]*)')

CSP = "default-src 'self'; img-src 'self'; script-src 'self'; style-src 'self'; base-uri 'none'; form-action 'self'"


class Invalid(Exception):
    pass


def hidden(c):
    return ord(c) in FILLERS or unicodedata.category(c) in INVISIBLE


def clean(value, key, limit):
    if not value.strip() or len(value) > limit or any(hidden(c) for c in value):
        raise Invalid(f"{key} must be one line of at most {limit} characters without control or invisible characters")
    text = unicodedata.normalize("NFD", value)
    if all(c.isspace() or unicodedata.category(c) in MARKS for c in text):
        raise Invalid(f"{key} must contain visible characters")
    marks = 0
    for c in text:
        marks = marks + 1 if unicodedata.category(c) in MARKS else 0
        if marks > MAX_MARKS:
            raise Invalid(f"{key} may have at most {MAX_MARKS} combining marks on one character")
    return value


def homepage_host(url):
    parts = urlsplit(url) if url.isascii() and "\\" not in url and not any(c.isspace() for c in url) else None
    host = parts and parts.hostname
    if not host or parts.scheme != "https" or host != parts.netloc or not HOST.fullmatch(host):
        raise Invalid("homepage must be an https URL with a plain ASCII host (punycode for others), no user, password or port")
    return host


def typed(entry, fields):
    for key, kind in fields.items():
        value = entry.get(key)
        if not isinstance(value, kind) or isinstance(value, bool):
            raise Invalid(f"{key} must be {'text' if kind is str else 'a whole number'}")


def types(entry):
    typed(entry, FIELDS)
    if not isinstance(entry.get("page_css", False), bool):
        raise Invalid("page_css must be true or false")
    hosts = entry.get("hosts", [])
    if not isinstance(hosts, list) or not all(isinstance(h, str) for h in hosts):
        raise Invalid("hosts must be a list of strings")
    if "homepage" in entry and not isinstance(entry["homepage"], str):
        raise Invalid("homepage must be text")


def item_file(root, entry, item="theme"):
    rel = f"{item}s/{entry['id']}/{item}.css"
    path = root / rel
    if path.is_symlink() or not path.is_file() or root.resolve() not in path.resolve().parents:
        raise Invalid(f"{rel} is missing or not a regular file")
    data = path.read_bytes()
    if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise Invalid(f"{rel} does not match the entry's sha256 and size")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as err:
        raise Invalid(f"{rel} is not UTF-8") from err


def file_header(css, item="theme"):
    blocks = META[item].findall(COMMENT.sub(" ", css))
    if len(blocks) != 1:
        raise Invalid(f"the {item} file must have exactly one @tarn-{item} block")
    header = {m[1].lower(): m[2] if m[2] is not None else m[3] for m in META_FIELD.finditer(blocks[0])}
    if "scheme" in header:
        header["scheme"] = header["scheme"].lower()
    return header


def file_hosts(css):
    text = COMMENT.sub(" ", css)
    return {h.strip().strip('"') for rule in SITE_RULE.findall(text) for h in rule.split(",") if h.strip()}


def matches_file(entry, css):
    header = file_header(css)
    for key in ("name", "author", "version", "scheme"):
        if header.get(key) != entry[key]:
            raise Invalid(f"{key} must be as in the theme file's @tarn-theme block ({header.get(key)!r})")
    hosts = file_hosts(css)
    if hosts and not entry.get("page_css", False):
        raise Invalid("page_css must be true: the theme file styles websites")
    if not hosts <= set(entry.get("hosts", [])):
        raise Invalid(f"hosts must list every @tarn-site host of the theme file: {', '.join(sorted(hosts))}")


def release_fields(entry, item, limit):
    for key, most in LIMITS.items():
        clean(entry[key], key, most)
    if not VERSION.fullmatch(entry["version"]):
        raise Invalid("version must be letters, digits, '.', '_', '+' and '-' (it is part of the release tag)")
    url = f"{RELEASES}{entry['id']}-{entry['version']}/{item}.css"
    if entry["url"] != url:
        raise Invalid(f"url must be {url}")
    if not SHA256.fullmatch(entry["sha256"]):
        raise Invalid("sha256 must be 64 lowercase hex digits")
    if not 0 < entry["size"] <= limit:
        raise Invalid(f"size must be 1 to {limit} bytes")


def store_fields(entry, root):
    types(entry)
    if entry["scheme"] not in SCHEMES:
        raise Invalid(f"scheme must be one of {', '.join(SCHEMES)}")
    release_fields(entry, "theme", MAX_THEME_BYTES)
    hosts = entry.get("hosts", [])
    if not all(SITE_HOST.fullmatch(h) for h in hosts):
        raise Invalid("hosts must be host names of lowercase letters, digits, '.', '-' and '*'")
    if hosts and not entry.get("page_css", False):
        raise Invalid("hosts must be empty unless page_css is true")
    host = None
    if "homepage" in entry:
        clean(entry["homepage"], "homepage", HOMEPAGE_LIMIT)
        host = homepage_host(entry["homepage"])
    css = item_file(root, entry)
    matches_file(entry, css)
    unusable_effect_value(css)
    return {"host": host, "preview": preview(css), "effect": effect_tokens(css)[0]}


def effect_fields(entry, root):
    typed(entry, EFFECT_FIELDS)
    if entry["kind"] not in EFFECTS:
        raise Invalid(f"kind must be one of {', '.join(EFFECTS)}")
    release_fields(entry, "effect", MAX_EFFECT_BYTES)
    css = item_file(root, entry, "effect")
    header = file_header(css, "effect")
    for key in ("name", "author", "version"):
        if header.get(key) != entry[key]:
            raise Invalid(f"{key} must be as in the effect file's @tarn-effect block ({header.get(key)!r})")
    unusable_effect_value(css)
    kind, colours, count = effect_tokens(css)
    if kind != entry["kind"]:
        raise Invalid(f"kind must be as in the effect file's --tarn-effect ({kind!r})")
    shown = colours or [EFFECT_DEFAULTS[kind]]
    fx = {f"fx-{n + 1}": shown[n % len(shown)] for n in range(MAX_EFFECT_COLOURS)}
    return {"host": None, "preview": {**PREVIEW_DEFAULTS, **fx}, "colours": count}


def entry_label(n, entry):
    entry_id = entry.get("id") if isinstance(entry, dict) else None
    valid_id = isinstance(entry_id, str) and ID.fullmatch(entry_id)
    return entry_id if valid_id else None, entry_id if valid_id else f"entry #{n + 1}"


def strays(root, item, seen):
    folder = root / f"{item}s"
    names = sorted(p.name for p in folder.iterdir() if p.name not in seen) if folder.is_dir() else []
    return [f"{item}s/{name}: no catalog entry; remove it" for name in names]


def check(catalog, root):
    if not isinstance(catalog, dict) or catalog.get("kind") != KIND or not isinstance(catalog.get("themes"), list):
        raise Invalid(f"kind must be {KIND} with a themes list")
    if not isinstance(catalog.get("effects", []), list):
        raise Invalid("effects must be a list")
    if catalog.get("extensions", []) != []:
        raise Invalid("a theme catalog lists no extensions")
    revoked = catalog.get("revoked", [])
    if not isinstance(revoked, list) or not all(
        isinstance(r, dict) and isinstance(r.get("id"), str) and ID.fullmatch(r["id"]) and isinstance(r.get("sha256"), str) and SHA256.fullmatch(r["sha256"])
        for r in revoked
    ):
        raise Invalid("revoked must list objects with a valid id and sha256")
    seen, urls, errors, checked = set(), set(), [], {}
    for item, fields in (("theme", store_fields), ("effect", effect_fields)):
        listed = set()
        for n, entry in enumerate(catalog.get(f"{item}s", [])):
            entry_id, label = entry_label(n, entry)
            try:
                if not isinstance(entry, dict):
                    raise Invalid("an entry must be an object")
                if not entry_id:
                    raise Invalid("id must be lowercase letters, digits and - (at most 64)")
                listed.add(entry_id)
                if entry_id in seen:
                    raise Invalid("duplicate id: ids are unique across themes and effects")
                seen.add(entry_id)
                if isinstance(entry.get("url"), str) and entry["url"] in urls:
                    raise Invalid("url is already another entry's release")
                urls.add(entry.get("url"))
                checked[entry_id] = fields(entry, root)
            except (Invalid, ValueError) as err:
                errors.append(f"{item} {label}: {err}" if item == "effect" else f"{label}: {err}")
        errors += strays(root, item, listed)
    if errors:
        raise Invalid("\n".join(errors))
    return checked


def preview_value(token, raw):
    value = raw.strip()
    if COLOUR.fullmatch(value):
        return value.lower()
    match = GRADIENT.fullmatch(value) if token in GRADIENT_TOKENS else None
    if match and int(match[1]) <= 360:
        return f"linear-gradient({int(match[1])}deg, {match[2].lower()}, {match[3].lower()})"
    raise Invalid(f"--tarn-{token} is not a hex colour" + (" or linear-gradient(<n>deg, <hex>, <hex>)" if token in GRADIENT_TOKENS else ""))


def root_blocks(css):
    real = COMMENT.sub(" ", css)
    text, depth, start, prelude = STRING.sub(lambda m: " " * len(m[0]), real), 0, 0, ""
    for i, c in enumerate(text):
        if c == "{":
            if depth == 0:
                prelude, start = text[start:i], i + 1
            depth += 1
        elif c == "}" and depth:
            depth -= 1
            if depth == 0:
                body = text[start:i]
                if prelude.strip().lower() == ":root" and "{" not in body:
                    yield body, real[start:i]
                start = i + 1


def block_tokens(blank, real):
    start = 0
    for end in [*(m.start() for m in re.finditer(";", blank)), len(blank)]:
        colon = blank.find(":", start, end)
        name = real[start:colon].strip().lower() if colon >= 0 else ""
        if name.startswith("--tarn-"):
            yield name.removeprefix("--tarn-"), real[colon + 1 : end].strip()
        start = end + 1


def root_tokens(css):
    for blank, real in root_blocks(css):
        yield from block_tokens(blank, real)


def preview(css):
    found = {}
    for token, value in root_tokens(css):
        if token in PREVIEW_DEFAULTS:
            try:
                found[token] = preview_value(token, value)
            except Invalid:
                found.pop(token, None)
    return {**PREVIEW_DEFAULTS, **found}


def opaque(colour):
    return colour[:4] if len(colour) == 5 else colour[:7]


def text_value(value):
    match = TEXT.fullmatch(value)
    return next(g for g in match.groups() if g is not None).strip() if match else ""


def unusable_effect_value(css):
    for token, value in root_tokens(css):
        if token in ("effect-intensity", "effect-speed") and not (PERCENT.fullmatch(value) and 0 <= float(value) <= 100):
            raise Invalid(f"--tarn-{token} must be a number from 0 to 100")
        if token == "effect-colors":
            parts = [p.strip() for p in TOP_COMMA.split(value)]
            if len(parts) > MAX_EFFECT_COLOURS or not all(COLOUR_ITEM.fullmatch(p) for p in parts):
                raise Invalid(f"--tarn-effect-colors must hold one to {MAX_EFFECT_COLOURS} colours")


def effect_tokens(css):
    kind, colours = None, []
    for blank, real in root_blocks(css):
        named_effect = named_colours = False
        for token, value in block_tokens(blank, real):
            word = text_value(value).lower()
            if token in ("effect", "search-effect") and (word in EFFECTS or word == "none"):
                if token == "effect" or not named_effect:
                    kind = word
                named_effect = named_effect or token == "effect"
            elif token == "search-color" and COLOUR_ITEM.fullmatch(value) and not named_colours:
                colours = [value.lower(), *colours[1:]]
            elif token == "effect-colors":
                parts = [p.strip().lower() for p in TOP_COMMA.split(value)]
                if len(parts) <= MAX_EFFECT_COLOURS and all(COLOUR_ITEM.fullmatch(p) for p in parts):
                    colours, named_colours = parts, True
    shown = [opaque(c) for c in colours if COLOUR.fullmatch(c)]
    return (kind if kind in EFFECTS else None), shown, len(colours)


def e(value):
    return html.escape(str(value), quote=True)


def page(root, title, body, description=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{e(CSP)}">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<meta name="description" content="{e(description or 'Themes and search bar effects for Tarn, reviewed and signed by the Tarn maintainers.')}">
<title>{e(title)}</title>
<link rel="stylesheet" href="{root}style.css">
<link rel="stylesheet" href="{root}previews.css">
<script src="{root}search.js" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap bar">
<a class="brand" href="{root}"><img src="{root}mark.svg" alt="" width="30" height="30">Tarn <span>Themes</span></a>
<a class="pill outline" href="{GET_TARN}">Get Tarn</a>
</div></header>
<main id="main" class="wrap">
{body}
</main>
<footer class="bottom"><div class="wrap">
<div class="columns">
<div class="about">
<p class="brand"><img src="{root}mark.svg" alt="" width="28" height="28">Tarn <span>Themes</span></p>
<p>Every theme and effect here is reviewed by the Tarn maintainers and listed in the signed catalog.</p>
</div>
<nav aria-label="Store"><h2>Store</h2><ul>
<li><a href="{root}">All themes and effects</a></li>
<li><a href="{root}category/effects/">Search bar effects</a></li>
<li><a href="{root}index.json">Signed catalog</a></li>
<li><a href="{root}index.sig">Signature</a></li>
<li><a href="https://github.com/Quavon-dev/tarn-themes">Source and submissions</a></li>
</ul></nav>
<nav aria-label="Tarn"><h2>Tarn</h2><ul>
<li><a href="{LANDING}">tarnbrowser.com</a></li>
<li><a href="{GET_TARN}">Download</a></li>
<li><a href="{PRIVACY}">Privacy</a></li>
<li><a href="{IMPRINT}">Imprint</a></li>
</ul></nav>
</div>
<p class="fine"><a href="https://quavon.de">Made by Quavon</a><span>No cookies. No analytics.</span></p>
</div></footer>
</body>
</html>
"""


def mockup(entry, size):
    i = entry["id"]
    if entry["type"] == "effect":
        return f"""<div class="preview fx fx-{entry['kind']} {size}" data-preview="{i}" aria-hidden="true">
<div class="fx-stage"><span class="fx-halo"></span><span class="fx-field"><span class="p-line p-muted"></span></span><span class="fx-dots"></span></div>
</div>"""
    tabs = "".join(f'<span class="p-tab{" p-active" if n == 0 else ""}"><span class="p-line"></span></span>' for n in range(3))
    return f"""<div class="preview {size}" data-preview="{i}" aria-hidden="true">
<div class="p-sidebar">{tabs}</div>
<div class="p-page"><div class="p-card"><span class="p-line p-title"></span><span class="p-line p-muted"></span><span class="p-line p-muted p-short"></span><span class="p-button"></span></div></div>
</div>"""


def previews_css(checked):
    rules = []
    for entry_id, data in sorted(checked.items()):
        tokens = ";".join(f"--p-{k}:{v}" for k, v in data["preview"].items())
        rules.append(f'[data-preview="{entry_id}"]{{{tokens}}}')
    return "\n".join(rules) + "\n"


def filter_path(key):
    return f"scheme/{key}/" if key in SCHEMES else f"category/{key}/"


def filters(entry, checked):
    if entry["type"] == "effect":
        return ["effects"]
    return ["themes", entry["scheme"]] + (["with-effect"] if checked[entry["id"]]["effect"] else [])


def search_form(root, current=None):
    fixed = f'<input type="hidden" name="filter" value="{e(current)}">' if current else ""
    return f"""<form class="search" role="search" action="{root}" method="get">
<label class="visually-hidden" for="q">Search themes and effects</label>
<input id="q" name="q" type="search" placeholder="Search themes and effects" autocomplete="off" spellcheck="false">{fixed}
<button class="pill solid" type="submit">Search</button>
</form>"""


def chips(root, current):
    items = [f'<li><a class="chip" href="{root}"{" aria-current=page" if current is None else ""}>All</a></li>']
    for key, label in FILTERS.items():
        mark = " aria-current=page" if key == current else ""
        items.append(f'<li><a class="chip" data-filter="{key}" href="{root}{filter_path(key)}"{mark}>{e(label)}</a></li>')
    return f'<nav aria-label="Filter"><ul class="chips">{"".join(items)}</ul></nav>'


def category_line(entry, checked):
    if entry["type"] == "effect":
        return f"Effect · {EFFECTS[entry['kind']]}"
    effect = checked[entry["id"]]["effect"]
    return SCHEMES[entry["scheme"]] + (f" · with {EFFECTS[effect]}" if effect else "")


def card(root, entry, checked):
    i = entry["id"]
    return f"""<li class="card" data-id="{i}" data-filters="{' '.join(filters(entry, checked))}">
<a href="{root}{entry['type']}/{i}/">
{mockup(entry, "small")}
<span class="card-text"><strong>{e(entry['name'])}</strong>
<span class="desc">{e(entry['description'])}</span>
<span class="cat">{e(category_line(entry, checked))} · by {e(entry['author'])}</span></span>
</a>
</li>"""


def listing(root, entries, checked, current=None):
    cards = "".join(card(root, x, checked) for x in entries)
    empty = "" if entries else '<p class="empty">Nothing here yet.</p>'
    return f"""{search_form(root, current)}
{chips(root, current)}
<p class="status" id="status" role="status" aria-live="polite"></p>
<ul class="grid" id="results">{cards}</ul>{empty}"""


def install_section(i, what):
    return f"""<section><h2>How to install</h2><p>Tarn asks before it installs anything and shows what the {what} changes.</p>
<p class="actions"><a class="pill solid" href="{SITE}/install/{i}">Install in Tarn{ARROW}</a><a class="pill outline" href="{GET_TARN}">Get Tarn</a></p></section>"""


def detail(entry, checked):
    i, name = entry["id"], entry["name"]
    if entry.get("page_css"):
        hosts = entry.get("hosts", [])
        styles = "On " + ", ".join(hosts) if hosts else "Yes"
    else:
        styles = "None"
    effect = checked["effect"]
    effect_link = f' · <a href="../../category/with-effect/">With {e(EFFECTS[effect])}</a>' if effect else ""
    homepage = f'<dt>Homepage</dt><dd><a href="{e(entry["homepage"])}" rel="noopener noreferrer">{e(checked["host"])}</a></dd>' if checked["host"] else ""
    body = f"""<article class="detail">
<div class="hero">
<div>
<h1>{e(name)}</h1>
<p class="byline">by {e(entry['author'])} · <a href="../../scheme/{entry['scheme']}/">{e(SCHEMES[entry['scheme']])}</a>{effect_link}</p>
</div>
</div>
{mockup(entry, "large")}
<p class="lead">{e(entry['description'])}</p>
<div class="facts">
{install_section(i, "theme")}
<section><h2>Details</h2><dl>
<dt>Version</dt><dd>{e(entry['version'])}</dd>
<dt>Scheme</dt><dd>{e(SCHEMES[entry['scheme']])}</dd>
<dt>Search bar effect</dt><dd>{e(EFFECTS[effect]) if effect else "None"}</dd>
<dt>Size</dt><dd>{entry['size'] / 1024:.1f} KB</dd>
<dt>Website styles</dt><dd>{e(styles)}</dd>
{homepage}
<dt>File</dt><dd><a href="{e(entry['url'])}" rel="noopener noreferrer">theme.css</a></dd>
</dl><p class="note">The preview is drawn from the theme's colours.</p></section>
</div>
</article>"""
    return page("../../", f"{name} · Tarn Themes", body, entry["description"])


def effect_detail(entry, checked):
    i, name, kind = entry["id"], entry["name"], EFFECTS[entry["kind"]]
    n = checked["colours"]
    colours = f"{n} of its own" if n else "Your theme's"
    body = f"""<article class="detail">
<div class="hero">
<div>
<h1>{e(name)}</h1>
<p class="byline">by {e(entry['author'])} · <a href="../../category/effects/">Search bar effect</a></p>
</div>
</div>
{mockup(entry, "large")}
<p class="lead">{e(entry['description'])}</p>
<div class="facts">
{install_section(i, "effect")}
<section><h2>Details</h2><dl>
<dt>Version</dt><dd>{e(entry['version'])}</dd>
<dt>Draws</dt><dd>{e(kind)} around the search field</dd>
<dt>Colours</dt><dd>{e(colours)}</dd>
<dt>Size</dt><dd>{entry['size'] / 1024:.1f} KB</dd>
<dt>File</dt><dd><a href="{e(entry['url'])}" rel="noopener noreferrer">effect.css</a></dd>
</dl><p class="note">The preview is a sketch of the effect; Tarn draws it around the search field and shows one still frame when you reduce motion.</p></section>
</div>
</article>"""
    return page("../../", f"{name} · Tarn Themes", body, entry["description"])


def install(entry):
    i, name, item = entry["id"], entry["name"], entry["type"]
    body = f"""<article class="install-page">
{mockup(entry, "large")}
<h1>Open this link in Tarn to install {e(name)}</h1>
<p>Tarn asks before it installs anything and shows what the {item} changes. This page offers no download.</p>
<p class="url"><code>{SITE}/install/{i}</code></p>
<p class="actions"><a class="pill solid" href="{GET_TARN}">Get Tarn{ARROW}</a><a class="pill outline" href="../../{item}/{i}/">About {e(name)}</a></p>
</article>"""
    return page("../../", f"Install {name} · Tarn Themes", body)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def search_entry(entry, checked):
    if entry["type"] == "effect":
        return {k: entry[k] for k in ("id", "type", "name", "description", "author", "kind")}
    effect = checked[entry["id"]]["effect"]
    return {**{k: entry[k] for k in ("id", "type", "name", "description", "author", "scheme")}, **({"effect": effect} if effect else {})}


def build(index_path, sig_path, root, out):
    raw = index_path.read_bytes()
    index = json.loads(raw)
    checked = check(index, root)
    revoked = {(r["id"], r["sha256"]) for r in index.get("revoked", [])}
    listed = [{**x, "type": item} for item in ("theme", "effect") for x in index.get(f"{item}s", [])]
    entries = sorted((x for x in listed if (x["id"], x["sha256"]) not in revoked), key=lambda x: (x["name"].casefold(), x["id"]))
    if out.exists() and any(out.iterdir()):
        raise Invalid(f"{out} must be empty")
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.json").write_bytes(raw)
    (out / "index.sig").write_bytes(sig_path.read_bytes())
    (out / "CNAME").write_text(DOMAIN + "\n")
    shutil.copytree(STATIC, out, dirs_exist_ok=True)
    write(out / "previews.css", previews_css({x["id"]: checked[x["id"]] for x in entries}))
    write(out / "search.json", json.dumps([search_entry(x, checked) for x in entries], ensure_ascii=False, indent=1) + "\n")
    intro = '<h1>Themes <span class="lake">for Tarn.</span></h1><p class="lead">Themes and search bar effects, reviewed and signed by the Tarn maintainers. Open one and press Install in Tarn.</p>'
    write(out / "index.html", page("./", "Tarn Themes", intro + listing("./", entries, checked)))
    for key, label in FILTERS.items():
        members = [x for x in entries if key in filters(x, checked)]
        write(out / filter_path(key) / "index.html", page("../../", f"{label} · Tarn Themes", f"<h1>{e(label)}</h1>" + listing("../../", members, checked, key)))
    for x in entries:
        render = effect_detail if x["type"] == "effect" else detail
        write(out / x["type"] / x["id"] / "index.html", render(x, checked[x["id"]]))
        write(out / "install" / x["id"] / "index.html", install(x))
    write(out / "404.html", page("/", "Not found · Tarn Themes", '<h1>Not found</h1><p>This page does not exist. <a href="/">All themes and effects</a></p>'))
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description="Check the catalog's store fields and build the store website.")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("catalog", type=Path)
    c.add_argument("--root", type=Path, default=Path("."))
    b = sub.add_parser("build")
    b.add_argument("--index", type=Path, required=True)
    b.add_argument("--sig", type=Path, required=True)
    b.add_argument("--root", type=Path, default=Path("."))
    b.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "check":
            n = len(check(json.loads(args.catalog.read_text(encoding="utf-8")), args.root))
            print(f"{n} entries ok")
        else:
            print(f"built {build(args.index, args.sig, args.root, args.out)} themes and effects into {args.out}")
    except (Invalid, ValueError, KeyError, OSError) as err:
        print(f"::error::{err}".replace("\n", "%0A"), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
