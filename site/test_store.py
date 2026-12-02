import copy
import hashlib
import json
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
    "author too long": field("author", "a" * 81),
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
        self.assertEqual(sorted(store.check(self.catalog, self.root)), ["glacier", "lantern", "moss"])

    def test_the_official_catalog_is_valid(self):
        catalog = json.loads((REPO / "catalog.json").read_text())
        self.assertEqual(sorted(store.check(catalog, REPO)), ["ember", "graphite"])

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
        self.assertEqual([x["id"] for x in search], ["glacier", "moss"])
        self.assertEqual(search[0]["scheme"], "light")
        pages = [p for p in site if p.suffix == ".html"]
        self.assertGreater(len(pages), 4)
        for path in pages:
            with self.subTest(str(path)):
                html = site[path].decode()
                self.assertNotIn("style=", html)
                self.assertNotIn("<style", html)
                self.assertIn('<a href="https://tarnbrowser.com/imprint">Imprint</a>', html)
                self.assertIn('<a href="https://tarnbrowser.com/privacy">Privacy</a>', html)


if __name__ == "__main__":
    unittest.main()
