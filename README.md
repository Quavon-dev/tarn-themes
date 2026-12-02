# Tarn themes

The official catalog of [Tarn](https://github.com/Quavon-dev/tarn-browser) themes. Tarn labels them
**Official**; install them from [themes.tarnbrowser.com](https://themes.tarnbrowser.com).

A Tarn theme is one CSS file that restyles the browser chrome and, if it says so, the pages you
visit. It looks the same in every Tarn client (macOS, Windows, Linux, iOS, Android). The format is
described in Tarn's [`docs/themes.md`](https://github.com/Quavon-dev/tarn-browser/blob/main/docs/themes.md).

## How the catalog works

- `catalog.json` lists the themes. The **Sign catalog** workflow adds `version` and `created`,
  signs the result with the catalog's ed25519 key and publishes `index.json` and `index.sig` to the
  `catalog` release. Tarn downloads both from
  `https://github.com/Quavon-dev/tarn-themes/releases/download/catalog/`.
- Tarn accepts an index only if its signature checks out against the public key built into the
  app, its `version` is not older than the last one it saw, and it is at most 30 days old. The
  workflow signs again every week so the index stays fresh.
- Every theme is mirrored as a release asset of this repository and kept in `themes/<id>/theme.css`;
  Tarn never fetches a catalog theme from anywhere else, and checks its SHA-256 at install.
- `revoked` lists themes (`id` and `sha256`) Tarn must withdraw. Entries are never removed from it.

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

   `name` (at most 64 characters), `description` (300), `author` (80), `version` (64) and `homepage`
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

## Store website

[themes.tarnbrowser.com](https://themes.tarnbrowser.com) lists the catalog with search, a Dark and
Light filter, and a page per theme with a preview drawn from the theme's own colours. Each theme
page has an **Install in Tarn** button, which links to `https://themes.tarnbrowser.com/install/<id>`.
Tarn recognises that link when you click it and opens its own confirmation for the theme from its
verified catalog copy; the website has no other channel into the browser. Settings › Appearance in
Tarn keeps Browse Themes and Check for Updates.

After every signing run, the **Sign catalog** workflow builds the site from the index it just
signed and deploys it to GitHub Pages. `site/store.py` (Python 3, standard library only) checks the
store fields and that each `themes/<id>/theme.css` matches its signed entry, and writes plain HTML,
the stylesheet and a small search script; `/index.json` and `/index.sig` are the signed files, byte
for byte, and `/search.json` lists id, name, description, author and scheme. The previews use only
six tokens (`--tarn-backdrop`, `--tarn-sidebar`, `--tarn-surface`, `--tarn-accent`, `--tarn-text`,
`--tarn-muted`) from the file's top-level `:root`, and only when they are hex colours or
`linear-gradient(<n>deg, <hex>, <hex>)`; anything else shows Tarn's default, and no other CSS of a
theme reaches the site. The pages load nothing from other sites: the Geist and Funnel Display fonts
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

`site/fixtures/` holds a catalog of fictional themes that the **Check** workflow signs with a
throwaway key and builds as a preview (the `fixture-site` artifact). It is never published.

## Trademarks

"Tarn" and the Tarn logo (`site/static/mark.svg`) are trademarks of Quavon UG
(haftungsbeschränkt) that this repository's licence does not cover; see [`TRADEMARKS.md`](TRADEMARKS.md).
