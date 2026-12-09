# httpjet.net/docs — build tooling

The public docs under `../docs/` are assembled from this directory. It is
**not served** (`.htaccess` denies everything) and is not part of any git repo.

```
pages/<slug>.html   hand-authored body of each page (inner content of <main>, no pager/footer)
diagrams/<n>.mmd    mermaid sources; referenced from a page as  <!--diagram:<n>|caption html-->
rendered/<n>.svg    mermaid pre-rendered to SVG (dark theme matching docs.css) — generated
build.py            NAV (sidebar groups, page order, titles, descriptions), charts, page shell,
                    search-index.js + docs-head.js groups, esbuild minification
render.js           renders diagrams/*.mmd → rendered/*.svg with puppeteer + mermaid
serve-help.txt      `httpjet serve --help` snapshot the CLI page table was generated from
```

## Rebuild

```bash
cd docs-src                              # /web/httpjet/docs-src on the server, or any checkout
npm install                              # mermaid + esbuild (package.json)
node render.js [name-prefix]             # only when a .mmd changed (needs /usr/bin/google-chrome)
python3 build.py                         # writes ../docs/*.html, assets/search-index.js, docs-head.js, *.min.*
```

Paths: `build.py` writes into the checkout it lives in (override with
`HTTPJET_SITE_ROOT`); `render.js`/`check.js`/`shot.js` find puppeteer and Chrome via
`browser.js`: `PUPPETEER_PATH`, else normal Node resolution from `docs-src/`
(which reaches `/web/node_modules` when the checkout is `/web/httpjet`), else
`/web/node_modules/puppeteer`; `CHROME_PATH`, else `/usr/bin/google-chrome` if it
exists, else puppeteer's own Chrome. In a plain checkout without either,
`npm install --no-save puppeteer` (it is not in `package.json` so the server
keeps using the shared copy). `scripts/validate_sitemap.py` also reads the
checkout it lives in.

Bump `VERSION` in `build.py` (the `?v=` cache-buster) on every asset change, then
purge the Cloudflare cache for httpjet.net. Charts are defined in `CHARTS` inside
`build.py` and referenced as `<!--chart:<name>-->`; the categorical palette
(`#0891b2`, `#d97706`, `#a855f7`) was validated for CVD separation on the dark surface.

Mermaid gotchas: `;` inside a sequence-diagram message is a statement separator
(use `—`); prefer `("rounded")` over `(["stadium"])` (stadium nodes render as
multi-kilobyte paths); keep long flowcharts `TB` so they fit the 760 px column.

Facts on the pages come from `/usr/local/httpjet` (CLAUDE.md, ARCHITECTURE.md,
RESULTS.md, docs/*.md, `serve --help`) — that tree is the only authority.

## The redesigned site (`site_build.py`)

`site_build.py` builds the new marketing pages, the `/performance/` section and the docs in the
site's chrome from `docs-src/site/`, on top of the bundle `build.py` produces.

    python3 site_build.py                 # preview bundle -> .wrangler/preview (noindex, no analytics)
    python3 site_build.py --production    # release bundle -> .wrangler/site (runs build.py first)
    python3 site/check_site.py ../.wrangler/site --old ../.wrangler/dist --production   # launch gate

- `site/facts.json`: every number and command shown on the marketing pages.
- `site/pages/*.html`: marketing pages; `site/partials/`: header, footer, player.
- `site/docs/pages.json`: pages cut out of a long source page (`"from"` + `"sections"`), shown under
  their parent in the sidebar. `site/docs/<slug>.html` overrides `pages/<slug>.html`.
- The build prints every page's length and fails when a rewritten page is over its limit
  (900 words for a guide, 1,400 for an operator page).
