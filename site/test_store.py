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
    "effect with empty colours": lambda c, root: rewrite_northern(c, root, NORTHERN.replace(b"--tarn-effect: aurora;", b"--tarn-effect: aurora; --tarn-effect-colors: ;")),
    "effect name with a bidi control": effect_field("name", "North\u202eern"),
    "effect description too long": effect_field("description", "d" * 301),
    "an effect folder without an entry": lambda c, root: (root / "effects/stray").mkdir(),
    "an effect kept under themes": lambda c, root: shutil.copytree(root / "effects/northern", root / "themes/northern"),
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
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["fireflies", "glacier", "lantern", "moss", "northern"])

    def test_the_official_catalog_is_valid(self):
        catalog = json.loads((REPO / "catalog.json").read_text())
        checked = store.check(catalog, REPO)
        self.assertEqual(sorted(checked), ["aurora", "ember", "flames", "glow", "graphite", "sparkle"])
        self.assertEqual([x["kind"] for x in catalog["effects"]], [x["id"] for x in catalog["effects"]])
        self.assertEqual((checked["ember"]["effect"], checked["graphite"]["effect"]), ("flames", None))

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
            "effect id shared with a theme": "ids are unique across themes and effects",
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
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["glacier", "lantern", "moss"])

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
        self.assertIn("ids are unique across themes and effects", str(raised.exception))
        self.assertNotIn("effects/moss: no catalog entry", str(raised.exception))

    def test_themes_with_an_effect_are_marked(self):
        checked = store.check(self.catalog, self.root)
        self.assertEqual({k: v.get("effect") for k, v in checked.items() if "effect" in v}, {"glacier": None, "lantern": "glow", "moss": None})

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
        self.assertEqual([x["id"] for x in search], ["fireflies", "glacier", "moss", "northern"])
        self.assertEqual(search[1], {k: self.catalog["themes"][0][k] for k in ("id", "name", "description", "author", "scheme")} | {"type": "theme"})
        self.assertEqual((search[0]["type"], search[0]["kind"]), ("effect", "sparkle"))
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
            "index.html": ["fireflies", "glacier", "lantern", "moss", "northern"],
            "category/themes/index.html": ["glacier", "lantern", "moss"],
            "category/effects/index.html": ["fireflies", "northern"],
            "category/with-effect/index.html": ["lantern"],
            "scheme/dark/index.html": ["lantern", "moss"],
            "scheme/light/index.html": ["glacier"],
        }
        for path, ids in members.items():
            with self.subTest(path):
                html = site[path]
                self.assertEqual(re.findall(r'<li class="card" data-id="([a-z0-9-]+)"', html), ids)
                for key in ("themes", "effects", "with-effect", "dark", "light"):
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


if __name__ == "__main__":
    unittest.main()
