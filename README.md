# Tarn themes

The official catalog of [Tarn](https://github.com/Quavon-dev/tarn-browser) themes and search bar
effects. Tarn labels them **Official**; install them from
[themes.tarnbrowser.com](https://themes.tarnbrowser.com).

A Tarn theme is one CSS file that restyles the browser chrome and, if it says so, the pages you
visit. It looks the same in every Tarn client (macOS, Windows, Linux, iOS, Android). The format is
described in Tarn's [`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md).

## How the catalog works

- `catalog.json` lists the themes and the effects. The **Sign catalog** workflow adds `version` and `created`,
  signs the result with the catalog's ed25519 key and publishes `index.json` and `index.sig` to the
  `catalog` release. Tarn downloads both from
  `https://github.com/Quavon-dev/tarn-themes/releases/download/catalog/`.
- Tarn accepts an index only if its signature checks out against the public key built into the
  app, its `version` is not older than the last one it saw, and it is at most 30 days old. The
  workflow signs again every week so the index stays fresh.
- Every theme is mirrored as a release asset of this repository and kept in `themes/<id>/theme.css`,
  every effect in `effects/<id>/effect.css`; Tarn never fetches a catalog file from anywhere else,
  and checks its SHA-256 at install.
- `revoked` lists themes and effects (`id` and `sha256`) Tarn must withdraw. Entries are never
  removed from it. Ids are unique across themes and effects.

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

## Store website

[themes.tarnbrowser.com](https://themes.tarnbrowser.com) lists the catalog with search, the filters
**Themes**, **Effects**, **Themes with an effect**, **Dark** and **Light**, and a page per theme or
effect with a preview drawn from its own colours. Each page has an **Install in Tarn** button, which
links to `https://themes.tarnbrowser.com/install/<id>` for themes and effects alike. Tarn recognises
that link when you click it and opens its own confirmation from its verified catalog copy; the
website has no other channel into the browser. Settings › Appearance in
Tarn keeps Browse Themes and Check for Updates.

After every signing run, the **Sign catalog** workflow builds the site from the index it just
signed and deploys it to GitHub Pages. `site/store.py` (Python 3, standard library only) checks the
store fields and that each `themes/<id>/theme.css` and `effects/<id>/effect.css` matches its signed
entry, and writes plain HTML, the stylesheet and a small search script; `/index.json` and
`/index.sig` are the signed files, byte for byte, and `/search.json` lists id, type (`theme` or
`effect`), name, description, author, and the scheme and any effect of a theme or the kind of an
effect. Theme previews use only six tokens (`--tarn-backdrop`, `--tarn-sidebar`, `--tarn-surface`,
`--tarn-accent`, `--tarn-text`, `--tarn-muted`) from the file's top-level `:root`, and only when
they are hex colours or `linear-gradient(<n>deg, <hex>, <hex>)`; anything else shows Tarn's
default. Effect previews are a CSS animation (still when the visitor reduces motion) in the
effect's `--tarn-effect-colors`, only when they are all hex colours. No other CSS of a theme or an
effect reaches the site. The pages load nothing from other sites: the Geist and Funnel Display fonts
are served from `site/static/fonts/` under the SIL Open Font License, whose text sits next to them.

GitHub Pages cannot send response headers, so each page sets its Content Security Policy in a
`<meta>` tag. Browsers ignore `frame-ancestors` there, so another site can frame the store; that
gives it nothing: Tarn acts only on an install link the user opens themselves, never on one a
frame loads by itself (on Linux the user's own click inside a frame also counts, a WebKitGTK
limit), and the confirmation shows only Tarn's verified catalog entry.

Build it locally from a signed index:

```sh
python3 -I -m unittest discover -s site
python3 -I site/store.py check catalog.json --root .
python3 -I site/store.py build --index index.json --sig index.sig --root . --out _site
python3 -m http.server --bind 127.0.0.1 --directory _site
```

`site/fixtures/` holds a catalog of fictional themes and effects that the **Check** workflow signs with a
throwaway key and builds as a preview (the `fixture-site` artifact). It is never published.

## Trademarks

"Tarn" and the Tarn logo (`site/static/mark.svg`) are trademarks of Quavon UG
(haftungsbeschränkt) that this repository's licence does not cover; see [`TRADEMARKS.md`](TRADEMARKS.md).
