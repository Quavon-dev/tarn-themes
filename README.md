# Tarn themes

The official catalog of [Tarn](https://github.com/Quavon-dev/tarn-browser) themes, search bar
effects and backdrops. Tarn labels them **Official**; install them from
[themes.tarnbrowser.com](https://themes.tarnbrowser.com).

A Tarn theme is one CSS file that restyles the browser chrome and, if it says so, the pages you
visit. It looks the same in every Tarn client (macOS, Windows, Linux, iOS, Android). The format is
described in Tarn's [`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md).

## How the catalog works

- `catalog.json` lists the themes, the effects and the backdrops. The **Sign catalog** workflow adds `version` and `created`,
  signs the result with the catalog's ed25519 key and publishes `index.json` and `index.sig` to the
  `catalog` release. Tarn downloads both from
  `https://github.com/Quavon-dev/tarn-themes/releases/download/catalog/`.
- Tarn accepts an index only if its signature checks out against the public key built into the
  app, its `version` is not older than the last one it saw, and it is at most 30 days old. The
  workflow signs again every week so the index stays fresh.
- Every theme is mirrored as a release asset of this repository and kept in `themes/<id>/theme.css`,
  every effect in `effects/<id>/effect.css`, every backdrop in `backdrops/<id>/backdrop.css`; Tarn never fetches a catalog file from anywhere else,
  and checks its SHA-256 at install.
- `revoked` lists themes, effects and backdrops (`id` and `sha256`) Tarn must withdraw. Entries are
  never removed from it. Ids are unique across themes, effects and backdrops.

Public key (base64): `ZY31RyyKhQLZSKAptdcJyJq+O0Tz/dHAnjw31bKOhCg=`

The private key is the `CATALOG_SIGNING_KEY` secret of the `catalog-signing` environment, which
only `main` may use; the maintainer keeps an offline copy.

## Adding or updating a theme

1. Review the theme against the rules below; Tarn refuses a file that breaks them.
2. Create a release in this repository tagged `<id>-<version>` and attach the file as `theme.css`.
3. Add the same file as `themes/<id>/theme.css`, byte for byte.
4. Add or update its entry in `catalog.json`:

   ```json
   {
     "id": "example",
     "name": "Example",
     "description": "What it looks like, in one sentence.",
     "author": "Example Author",
     "version": "1.0",
     "scheme": "dark",
     "url": "https://github.com/Quavon-dev/tarn-themes/releases/download/example-1.0/theme.css",
     "sha256": "<sha-256 of theme.css, lowercase hex>",
     "size": 1234,
     "page_css": false,
     "hosts": [],
     "homepage": "https://example.com/"
   }
   ```

   | Field | Rule |
   |---|---|
   | `id` | Lowercase letters, digits and `-` (at most 64) |
   | `name`, `author`, `version` | As in the file's `@tarn-theme` block; `version` uses letters, digits, `.`, `_`, `+` and `-`, since it is part of the tag |
   | `scheme` | `dark` or `light`, as in the file |
   | `url` | Exactly `https://github.com/Quavon-dev/tarn-themes/releases/download/<id>-<version>/theme.css` |
   | `sha256`, `size` | Of `theme.css`; at most 262144 bytes |
   | `page_css` | `true` if the file has `@tarn-site` blocks |
   | `hosts` | The hosts its `@tarn-site` blocks name; empty unless `page_css` is `true` |
   | `description` | For the store website only; Tarn ignores it |
   | `homepage` | Optional, store website only: an `https` URL with a lowercase ASCII host (punycode for other scripts) and no user, password or port |

   `name` (at most 64 characters), `description` (300), `author` (64), `version` (64) and `homepage`
   (300) are one line of visible text without control or invisible characters and with at most two
   combining marks on a character; Tarn rejects an index above 256 KiB.

5. Open a pull request. The **Check** workflow validates every entry, checks that
   `themes/<id>/theme.css` and the release asset match it, and signs the result with a throwaway key.
   Once it is merged into `main`, the workflow signs and publishes the new index and rebuilds the
   store website.

### Theme rules

In short, from [`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md):

- One UTF-8 file of at most 256 KiB, starting with
  `@tarn-theme { name: "…"; author: "…"; version: "…"; scheme: dark; }`.
- `:root` custom properties (`--tarn-accent`, `--tarn-surface`, `--tarn-text` and the others in the
  token table) style the browser; a missing or invalid token keeps Tarn's default.
- `@tarn-site <hosts> { … }` blocks style web pages: no `url()` or any function that loads or reads
  something, text colours at least 60 % opaque, at most 64 KiB in total. Public suffixes and IP
  addresses are refused as hosts.
- A theme cannot run code, reach the network, or restyle security UI (origin chip, "Not Secure",
  Shield, prompts and warnings), and cannot make the window see-through.

## Search bar effects

An effect is what Tarn draws around the search field: a glow, flames, an aurora or sparks. It is
one CSS file of at most 16 KiB that only sets the effect, so a user can pick it under
Settings › Appearance › Search bar effect whatever theme they use:

```css
@tarn-effect { name: "Northern Lights"; author: "Example Author"; version: "1"; }

:root {
  --tarn-effect: aurora;
  --tarn-effect-colors: #3ddc97, #4c6fff;
  --tarn-effect-intensity: 70;
  --tarn-effect-speed: 40;
}
```

`--tarn-effect` is required and is `glow`, `flames`, `aurora` or `sparkle`. `--tarn-effect-colors`
takes one to three colours (without them the effect uses the active theme's colours),
`--tarn-effect-intensity` and `--tarn-effect-speed` take 0 to 100 (defaults 100 and 50). Tarn
ignores everything else in the file, and refuses a file without a usable `--tarn-effect`. This
catalog also refuses an intensity or speed outside 0 to 100 and a colour list that does not hold
one to three colours. The
format is described in Tarn's [`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md).

A theme can carry an effect too, by setting the same tokens (or the older `--tarn-search-effect`)
in its `:root`; the store lists it under **Themes with an effect**. Ember is such a theme.

### Adding or updating an effect

As for a theme: create a release tagged `<id>-<version>` with the file attached as `effect.css`,
add the same file as `effects/<id>/effect.css`, byte for byte, and add its entry to the `effects`
list of `catalog.json`:

```json
{
  "id": "northern-lights",
  "name": "Northern Lights",
  "description": "What it looks like, in one sentence.",
  "author": "Example Author",
  "version": "1",
  "kind": "aurora",
  "url": "https://github.com/Quavon-dev/tarn-themes/releases/download/northern-lights-1/effect.css",
  "sha256": "<sha-256 of effect.css, lowercase hex>",
  "size": 180
}
```

`id`, `name`, `author`, `version`, `description`, `sha256` and the text limits follow the theme
rules above, with `name`, `author` and `version` as in the file's `@tarn-effect` block. `kind` is
the file's `--tarn-effect`, `url` is exactly
`https://github.com/Quavon-dev/tarn-themes/releases/download/<id>-<version>/effect.css`, and `size`
is at most 16384 bytes. The **Check** workflow checks effects like themes, release asset included.

## Backdrops

A backdrop is what Tarn draws behind the start card, where the fog sits by default: up to four
layers that Tarn's own renderer draws from a declarative file, with no code, images or network. A
user picks one under Settings › Appearance › Backdrop whatever theme they use; it reacts to the
pointer on the start page only, and stays still when the user reduces motion. One UTF-8 file of at
most 256 KiB:

```css
@tarn-backdrop { name: "Night Rain"; author: "Example Author"; version: "1"; }
@tarn-layer gradient  { kind: radial; colors: #0b1022, #1b2a55; speed: 10; }
@tarn-layer particles { shape: line; count: 300; motion: fall; angle: 100; size: 1 3; colors: #8ab4ff80; speed: 70; }
@tarn-layer sprite {
  style: tiles; tile: 6; motion: flutter; count: 12; depth: 3; frame-rate: 6;
  colors: #8ab4ff; react: avoid; reach: 30; strength: 60;
  frame: "..33..33.." ".3443.3443" "..4442444." "...3.1.3.." "..3...3...";
  frame: "....33...." "...3443..." "..4442444." "...3.1.3.." "..3...3...";
}
```

Exactly one `@tarn-backdrop` block (`name`, `author`, `version`, as for effects), then zero to four
`@tarn-layer <type>` blocks, drawn first to last; zero layers draws nothing. Every layer takes
`opacity`, `speed`, `reach` and `strength` (0 to 100), `colors` (one to four hex, `rgb()`, `hsl()`,
CSS named colours or `transparent`, alpha allowed) and `react` (`none`, `avoid`, `follow` or `scatter`). The types and their own properties (numbers
0 to 100 unless a range is given; keywords are written without quotes):

| Type | Properties |
|---|---|
| `gradient` | `kind` (`linear`, `radial`, `conic`), `angle` 0–360 |
| `particles` | `shape` (`dot`, `star`, `square`, `line`, `glyph`), `glyph` (one printable ASCII character other than a space, in quotes), `count` 1–400, `size` `<size>` or `<min> <max>` 1–32 px, `motion` (`fall`, `rise`, `drift`, `twinkle`, `orbit`), `angle` 0–360 |
| `waves` | `count` 1–8, `amplitude`, `thickness` 1–32 |
| `blobs` | `count` 1–8, `softness`, `size` |
| `grid` | `kind` (`flat`, `perspective`), `spacing` 4–64 px |
| `glyphs` | `chars` (2 to 16 printable ASCII characters in quotes, dark to bright), `density` |
| `sprite` | `frame` (repeated once per frame, 1 to 32 frames of quoted rows, at most 120 columns × 60 rows of printable ASCII), `style` (`ascii`, `tiles`), `tile` 2–24 px, `frame-rate` 1–24, `motion` (`walk`, `float`, `bounce`, `orbit`, `flutter`, `still`), `position` (`center`, `top`, `bottom`, `left`, `right`, `top-left`, `top-right`, `bottom-left`, `bottom-right`), `count` 1–12, `depth` 1–3, `scale` 1–4 |
| `creature` | see [Creatures](#creatures) |

In a `tiles` sprite the digits `1` to `4` are tile shades, `.` and space are empty, and any other
character is an accent on a faint tile. Counts and `depth` are whole
numbers. The format is described in Tarn's
[`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md).

Tarn ignores an unknown property or a value out of range and keeps the default; this catalog
refuses both, and also a quoted keyword, a header field other than `name`, `author` and `version`, a
second `@tarn-backdrop` block, a file with anything besides those blocks, more than four layers, a sprite
without frames, a frame row with a quote or backslash, and `url()`, `var()` or any other function
that loads or reads something. A theme can carry a backdrop by holding the same `@tarn-layer`
blocks, checked the same way; the store lists it under **Includes a backdrop**.

`tools/png-to-frame.py` (Python 3, standard library only) turns small 8-bit greyscale, RGB or RGBA
PNGs (non-interlaced, at most 120×60 pixels) into `frame:` lines for a `tiles` sprite, one per
image: brightness becomes the digits `1` to `4`, transparent pixels and pixels darker than
`--threshold` (default 32) stay `.`:

```sh
python3 -I tools/png-to-frame.py --threshold 40 wings-open.png wings-closed.png
```

### Creatures

A `creature` layer draws animals that move, react and change pose, described by formulas, `@mode`
and `@part` blocks; the grammar is in the
[Creatures](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md#creatures) section of
Tarn's `docs/themes.md`. This catalog checks a creature layer only structurally: printable ASCII
and whitespace only, no `url()`, `var()` or other loading function, nested blocks only `@part` or
`@mode` and no deeper, at most two creature layers in a file and still at most four layers in all.
Tarn's own parser checks the rest in full: it refuses a file it cannot read and ignores an invalid
property, formula or part with a warning, so a creature backdrop should parse without warnings
before it is listed. Themes may carry creature layers under the same rules.

Seven of the official creature backdrops are ported from
[ascii-animals](https://github.com/DesignerStephen1/ascii-animals) (MIT, Copyright (c) 2026 drewdi
and Stephen Zhang); each file carries the licence notice: Blue Morpho (`butterflies`), Koi Pond
(`koi`), Jellyfish (`jellyfish`), Dragonflies (`dragonflies`), Leopard Frogs (`frogs`),
Red-crowned Cranes (`cranes`) and Shore Crabs (`crabs`).

Stargazer (`stargazer`), a night sky with twinkling and shooting stars, is Tarn's own and carries
Tarn's licence header.

### Adding or updating a backdrop

As for an effect: a release tagged `<id>-<version>` with the file attached as `backdrop.css`, the
same file as `backdrops/<id>/backdrop.css`, and an entry in the `backdrops` list of `catalog.json`
with the effect fields except `kind`, plus `layers`, the number of `@tarn-layer` blocks in the file
(0 to 4), and `reacts`, `true` when any layer has a `react` other than `none` or a creature layer
has `click: food`, else `false`. Tarn
refuses a downloaded file whose layers or reactions differ from them, and so does this catalog's
check. `url` is exactly
`https://github.com/Quavon-dev/tarn-themes/releases/download/<id>-<version>/backdrop.css`, and
`size` is at most 262144 bytes. An optional `backdrops/<id>/preview.svg` (at most 200 KB, starting
with `<svg`, holding only the elements and attributes Tarn's preview writer emits, without a doctype,
entities, comments or processing instructions) replaces the
store's sketch preview; Tarn never reads it.

## Store website

[themes.tarnbrowser.com](https://themes.tarnbrowser.com) lists the catalog with search, the filters
**Themes**, **Effects**, **Backdrops**, **Themes with an effect**, **Includes a backdrop**, **Dark** and
**Light**, and a page per theme, effect or backdrop with a preview drawn from its own colours. Each page has an **Install in Tarn** button, which
links to `https://themes.tarnbrowser.com/install/<id>` for themes, effects and backdrops alike. Tarn recognises
that link when you click it and opens its own confirmation from its verified catalog copy; the
website has no other channel into the browser. Settings › Appearance in
Tarn keeps Browse Themes and Check for Updates.

After every signing run, the **Sign catalog** workflow builds the site from the index it just
signed and deploys it to GitHub Pages. `site/store.py` (Python 3, standard library only) checks the
store fields and that each `themes/<id>/theme.css`, `effects/<id>/effect.css` and
`backdrops/<id>/backdrop.css` matches its signed entry, and writes plain HTML, the stylesheet and a small search script; `/index.json` and
`/index.sig` are the signed files, byte for byte, and `/search.json` lists id, type (`theme`,
`effect` or `backdrop`), name, description, author, and the scheme and any effect of a theme, the
kind of an effect and the layer types of a backdrop or a theme with one. Theme previews use only six tokens (`--tarn-backdrop`, `--tarn-sidebar`, `--tarn-surface`,
`--tarn-accent`, `--tarn-text`, `--tarn-muted`) from the file's top-level `:root`, and only when
they are hex colours or `linear-gradient(<n>deg, <hex>, <hex>)`; anything else shows Tarn's
default. Effect previews are a CSS animation (still when the visitor reduces motion) in the
effect's `--tarn-effect-colors`, only when they are all hex colours. Backdrop previews are the
checked `preview.svg` shown as an image, or a CSS sketch in the hex colours of its layers. No other
CSS of a theme, an effect or a backdrop reaches the site. The pages load nothing from other sites: the Inter font files
are served from `site/static/fonts/` under the SIL Open Font License, whose text sits next to them.

GitHub Pages cannot send response headers, so each page sets its Content Security Policy in a
`<meta>` tag. Browsers ignore `frame-ancestors` there, so another site can frame the store; that
gives it nothing: Tarn acts only on an install link the user opens themselves, never on one a
frame loads by itself (on Linux the user's own click inside a frame also counts, a WebKitGTK
limit), and the confirmation shows only Tarn's verified catalog entry.

Build it locally from a signed index:

```sh
python3 -I -m unittest discover -s site
python3 -I -m unittest discover -s tools
python3 -I site/store.py check catalog.json --root .
python3 -I site/store.py build --index index.json --sig index.sig --root . --out _site
python3 -m http.server --bind 127.0.0.1 --directory _site
```

`site/fixtures/` holds a catalog of fictional themes, effects and backdrops that the **Check** workflow signs with a
throwaway key and builds as a preview (the `fixture-site` artifact). It is never published.

## Trademarks

"Tarn" and the Tarn logo (`site/static/mark.svg`) are trademarks of Quavon UG
(haftungsbeschränkt) that this repository's licence does not cover; see [`TRADEMARKS.md`](TRADEMARKS.md).
