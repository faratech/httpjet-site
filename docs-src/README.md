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

### What `site_build.py` adds on top of the page sources (since 2026-12-09)

- **Every docs page has a plain-language copy** in `site/docs/<slug>.html`, and nine long pages are
  split into a guide and a reference child (`site/docs/pages.json`). The copy is what ships.
  `site/check_rewrite.py` runs in every build and stops it if the page source in `pages/` gained
  an id, command, number or link the copy lacks: port the change to the copy, then rebuild.
  To draft a copy elsewhere first: `check_rewrite.py --dir DRAFTS slug+child`.
- **Marketing pages** are `site/pages/*.html` (home, product, migrate, compare, download, faq,
  showcase). `/changelog/` is rendered from `site/changelog.json`: add the new release at the top.
- **`/benchmarks/`** is re-shelled from `benchmarks/index.html` at build time (sections fold, the
  raw table moves to `/benchmarks/raw/`). If that file's layout changes, the build prints a warning
  and ships it unchanged.
- **Inline CSS is trimmed** for docs and performance pages: rules for classes that no such page or
  script uses are left out. A class that a script builds from pieces must keep its prefix as a
  quoted string ending in `-` (for example `'era-' + n`).
- `site/check_site.py OUT --old BUNDLE [--old BUNDLE ...]` checks that every URL and deep link of
  each earlier bundle still resolves.
- **Long pages open short.** `site/site.js` folds a docs page that is taller than about four screens:
  sections after the first two show only their heading (a release-results page folds at its `h3`
  headings), tall diagrams and code blocks are clipped, and long tables show their first rows. A
  deep link, an in-page link, find-in-page, a filter box or printing opens what it needs. Without
  JavaScript everything is open. A section that holds a widget or tabs is never folded.
- **Splitting a long plain-language page further** needs no rewriting: add a `pages.json` entry with
  `"from": "<page it is cut from>"` and `"sections": [h2 ids]`. The sections move to the new page at
  build time, the page they came from gets a short pointer, and old `#anchor` links are forwarded.
  Thirty-six pages are cut this way (for example `security-filtering`, `admin-api-write`,
  `lsapi-deploys`, `migration-cutover`); as loaded or with every section opened, no docs page is over
  5 screens at 1440x900.
- **`site/bench_notes.json`** holds the plain title and summary shown above each section of
  `/benchmarks/`, keyed by the start of the section's heading in `benchmarks/index.html`. A new
  section in that file shows without a summary until a key is added.
- **Release-results pages** show one group of tables and charts at a time (buttons above the group,
  built in `site.js` from the page's `h3` headings); tall charts and diagrams are clipped until opened.
- **`/benchmarks/original/`** carries the benchmark suite's own text; `/benchmarks/` shows the summaries
  from `bench_notes.json` and links to the matching section there.
- **`site/docs/meta.json`** holds the search-result description of each top-level docs page (50-160
  characters); it replaces the short menu blurb from `build.py` `NAV` in the meta description,
  the search index and the `.md` copy. Update it when a page's sections move.
- **`site/benchmarks/*.html`** are plain-language copies of the benchmark report's sections, shown on
  `/benchmarks/original/`. `manifest.json` records the sha1 of the suite text each was written from.
  When the suite text changes, or a copy lacks a table, figure, link, code token or number of it, the
  build prints a warning and ships the suite's own text for that section.
- The raw benchmark table is paged 50 rows at a time (the filter searches all rows); the flag
  tables open one group at a time.
