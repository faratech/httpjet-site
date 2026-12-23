#!/usr/bin/env python3
"""Build the new httpjet.net (marketing pages, docs in the site chrome, /performance/) into a preview bundle.

Sources (all under docs-src/site/ unless noted):
  facts.json        single source of truth for versions, numbers, commands, nav
  site.css/site.js  shared stylesheet (minified + inlined) and behaviour (minified, external)
  partials/*.html   header, footer, flybys, player
  pages/*.html      marketing page bodies; the first line is <!--meta {json}-->
  docs/<slug>.html  rewritten docs page bodies (override docs-src/pages/<slug>.html while the
                    rewrite is in progress; a page with no override uses the current source)
  docs-src/pages/performance.html   the full benchmark record, shown on /performance/ (not copied)

It does NOT touch the production tree. It copies the already-built Cloudflare Pages bundle
(.wrangler/dist, made by build.py) to an output directory (default .wrangler/preview) and
overlays the new pages. Deploy that directory to a Pages preview branch:

  python3 docs-src/build.py            # only if the docs or benchmarks changed
  python3 docs-src/site_build.py       # -> .wrangler/preview (noindex, no analytics)
  npx wrangler pages deploy .wrangler/preview --project-name httpjet-site --branch preview

The release build is one command; it runs build.py itself and writes .wrangler/site:

  python3 docs-src/site_build.py --production
  python3 docs-src/site/check_site.py .wrangler/site --old .wrangler/dist --production   # launch gate

Template syntax inside pages and partials:
  {{facts.a.b}}   value from facts.json (HTML-escaped)
  {{name}}        a generated fragment (see frags in main())
"""
import argparse, datetime, hashlib, html, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'site')
ROOT = os.path.abspath(os.environ.get('HTTPJET_SITE_ROOT') or os.path.dirname(HERE))
sys.path.insert(0, HERE)
from release_archive import include_release_rows  # noqa: E402
import build  # noqa: E402  (build.py only runs main() as __main__)
from build import CSP, GA, ESBUILD, SITE, VERSION, NAV, unesc, headings, html_to_md  # noqa: E402

E = html.escape
OLD_PAGES = os.path.join(HERE, 'pages')
NEW_DOCS = os.path.join(SRC, 'docs')

# Docs navigation = build.py NAV without the benchmark page (now on the main site), plus the
# pages listed in site/docs/pages.json: pages split out of a long one, shown under their parent.
_pj = os.path.join(NEW_DOCS, 'pages.json')
EXTRA = json.load(open(_pj, encoding='utf-8')) if os.path.exists(_pj) else {}
# site/docs/meta.json: fuller descriptions than the menu blurbs in build.py NAV
_mj = os.path.join(NEW_DOCS, 'meta.json')
DOC_DESC = {k: v for k, v in (json.load(open(_mj, encoding='utf-8')) if os.path.exists(_mj) else {}).items() if not k.startswith('_')}
DOCS_NAV = []
for _g, _es in NAV:
    _out = []
    for _e in _es:
        if _e[0] == 'performance':
            continue
        _out.append((_e[0], _e[1], _e[2], html.escape(DOC_DESC.get(_e[0], html.unescape(_e[3]))), None))
        _out += [(k, html.escape(m['title']), m['title'], m['desc'], _e[0]) for k, m in EXTRA.items() if m['parent'] == _e[0]]
    DOCS_NAV.append((_g, _out))
DOCS_ORDER = [e for _, es in DOCS_NAV for e in es]          # (slug, nav title, suffix, desc, parent)
DOCS_GROUP = {e[0]: g for g, es in DOCS_NAV for e in es}
FAMILY = {e[0]: (e[4] or e[0]) for e in DOCS_ORDER}
GUIDE_WORDS, REFERENCE_WORDS = 900, 1400                    # prose-word limits for rewritten docs pages


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def minify(path):
    return subprocess.run([ESBUILD, path, '--minify', '--log-level=warning'],
                          check=True, capture_output=True, text=True).stdout.strip()


def lookup(facts, dotted):
    v = facts
    for k in dotted.split('.'):
        v = v[k]
    return v


def pre(cmd):
    """Shell commands -> <pre> body with non-copyable '$ ' prompts."""
    return '\n'.join(f'<span class="p">$ </span>{E(line)}' for line in cmd.split('\n'))


def nav_links(facts, active):
    out = []
    for key, label, href in facts['nav']:
        cur = ' aria-current="page"' if key == active else ''
        out.append(f'<a href="{E(href)}"{cur}>{E(label)}</a>')
    return ''.join(out)


# (label, hint, httpjet, OpenLiteSpeed, nginx, Apache); cell = (mark, text[, source URL]); y = yes, p = partly, n = no.
# httpjet cells come from the httpjet capability matrix. Every other cell links to the page of that
# project's own documentation it was checked against (December 2026); a claim with no such page
# is not in the table.
_OLS, _NGX, _APA = 'https://docs.openlitespeed.org/', 'https://nginx.org/en/', 'https://httpd.apache.org/docs/current/'
COMPARE = [
    ('.htaccess files', 'Per-folder rewrites and access rules',
     ('p', 'Common rules'), ('p', 'Rewrite rules only', _OLS + 'config/rewriterules/'),
     ('n', 'No', 'https://blog.nginx.org/blog/converting-apache-to-nginx-rewrite-rules'), ('y', 'Yes, off by default', _APA + 'howto/htaccess.html')),
    ('HTTP/3', 'Faster on phones and weak networks',
     ('y', 'Built in'), ('y', 'Yes', _OLS + 'config/reverseproxy/lscache/'),
     ('p', 'Experimental, optional build', _NGX + 'docs/http/ngx_http_v3_module.html'), ('n', 'No module in 2.4', _APA + 'mod/')),
    ('How PHP connects', 'LSAPI is LiteSpeed’s PHP connection; FastCGI is the common standard',
     ('y', 'LSAPI, built in'), ('y', 'LSAPI', _OLS + 'config/php/'),
     ('y', 'FastCGI', _NGX + 'docs/http/ngx_http_fastcgi_module.html'), ('y', 'FastCGI', _APA + 'mod/mod_proxy_fcgi.html')),
    ('Runs on', '',
     ('p', 'Linux only'), ('p', 'Linux', _OLS),
     ('y', 'Linux, BSD, macOS, Windows', _NGX), ('y', 'Unix, Linux, Windows', _APA + 'platform/')),
    ('License', '',
     ('y', 'GPL-3.0'), ('y', 'GPL-3.0', 'https://openlitespeed.org/'),
     ('y', 'BSD-2-Clause', 'https://nginx.org/LICENSE'), ('y', 'Apache-2.0', _APA + 'license.html')),
]


def compare_rows():
    rows = []
    for label, hint, *cells in COMPARE:
        small = f'<small>{E(hint)}</small>' if hint else ''
        tds = ''
        for i, (k, t, *src) in enumerate(cells):
            if i and not src:
                sys.exit(f'compare table: "{label}" column {i} has no source link')
            inner = f'<a href="{E(src[0])}" rel="noopener">{E(t)}</a>' if src else E(t)
            tds += f'<td class="{k}{" us" if i == 0 else ""}">{inner}</td>'
        rows.append(f'          <tr><th scope="row">{E(label)}{small}</th>{tds}</tr>')
    return '\n'.join(rows)


def render(text, facts, frags):
    def sub(m):
        key = m.group(1).strip()
        if key.startswith('facts.'):
            return E(str(lookup(facts, key[6:])))
        if key in frags:
            return frags[key]
        sys.exit(f'unknown template key {{{{{key}}}}}')
    return re.sub(r'\{\{\s*([\w.]+)\s*\}\}', sub, text)


# ---------- links ----------

def docs_links(h):
    """For pages served under /docs/: canonical extensionless links; benchmark links go to /performance/."""
    h = build.canon_links(h)
    return re.sub(r'((?:xlink:)?href=)"(?:/docs/)?performance(?:\.html)?(#[^"]*)?"',
                  lambda m: f'{m.group(1)}"/performance/{m.group(2) or ""}"', h)


def perf_links(h):
    """The benchmark record moved from /docs/performance to /performance/: make its relative links absolute."""
    h = build.canon_links(h)
    h = re.sub(r'href="(?:/docs/)?performance(?:\.html)?(#[^"]*)"', r'href="\1"', h)

    def absol(m):
        attr, url = m.group(1), m.group(2)
        if re.match(r'^(?:[a-z]+:|/|#)', url):
            return m.group(0)
        return f'{attr}="/docs/{"" if url == "./" else url}"'
    return re.sub(r'((?:xlink:)?href|src)="([^"]*)"', absol, h)


def process_body(raw):
    body = re.sub(r'<!--diagram:(.*?)-->', build.diagram, raw, flags=re.S)
    return re.sub(r'<!--chart:([a-z0-9-]+)-->', build.chart, body)


# ---------- page shells ----------

GTAG = """<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', '%s');
  (function(){var loaded=false;function load(){if(loaded)return;loaded=true;var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id=%s';document.head.appendChild(s);}
  ['pointerdown','keydown','touchstart','mousemove','wheel'].forEach(function(ev){window.addEventListener(ev,load,{once:true,passive:true});});})();
</script>
""" % (GA, GA)


def json_ld(facts, path):
    if path not in ('/', '/download/'):
        return ''
    sw = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "httpjet",
          "softwareVersion": facts['version'], "applicationCategory": "DeveloperApplication", "operatingSystem": "Linux",
          "license": "https://spdx.org/licenses/GPL-3.0-only.html", "url": SITE + '/',
          "downloadUrl": facts['releases'] + '/latest', "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}
    return '<script type="application/ld+json">' + json.dumps(sw, ensure_ascii=False) + '</script>\n'


class Ctx:
    """Everything every page needs: facts, css, asset versions, build options."""

    def __init__(self, facts, css, assets, analytics, noindex):
        self.facts, self.css, self.assets, self.analytics, self.noindex = facts, css, assets, analytics, noindex

    def partials(self, active):
        frags = self.frags(active)
        return {k: render(read(os.path.join(SRC, 'partials', k + '.html')), self.facts, frags)
                for k in ('header', 'footer', 'flybys', 'player')}

    def frags(self, active):
        f = self.facts
        return {
            'nav_links': nav_links(f, active),
            'install_pre': pre(f['install_cmd']), 'docker_pre': pre(f['docker_cmd']),
            'source_pre': pre(f['source_cmd']), 'verify_pre': pre(f['verify_cmd']),
            'sites': ''.join(f'<span class="site">{E(s)}</span>' for s in f['sites']),
            'compare_rows': compare_rows(),
        }

    def head(self, path, title, desc, docs_css=False):
        url = SITE + path
        t, d = E(title), E(desc)
        robots = 'noindex, nofollow' if self.noindex else 'index, follow, max-snippet:-1, max-image-preview:large'
        # inlined like the old docs pages: an external stylesheet costs a render-blocking round trip
        extra = ('<style id="hj-docs-css">' + read(os.path.join(ROOT, 'docs', 'assets', 'docs.min.css')).strip() + '</style>\n') if docs_css else ''
        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<meta name="theme-color" content="#05060a">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="httpjet">
<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/og.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/docs/assets/favicon.svg" type="image/svg+xml">
<link rel="manifest" href="/site.webmanifest">
<style id="hj-landing-style">{self.css}</style>
{extra}{json_ld(self.facts, path)}{GTAG if self.analytics else ''}</head>
"""

    def scripts(self, engine):
        # site.min.js must come first: it disables the legacy soft router before the engine loads.
        src = (f'/docs/assets/docs.min.js?v={self.assets["docs.min.js"]}' if engine == 'docs'
               else f'/index.min.js?v={self.assets["index.min.js"]}')
        # docs.min.js only enables its keyboard shortcuts (/, Ctrl+K, arrows in search, Esc, [ ])
        # when it finds the old header.hdr; give it an empty, never-shown one.
        marker = '<header class="hdr" style="display:none" aria-hidden="true"></header>\n' if engine == 'docs' else ''
        return (marker +f'<script defer src="/site.min.js?v={self.assets["site.min.js"]}"></script>\n'
                f'<script defer src="{src}"></script>\n</body>\n</html>\n')


def finish(doc, name):
    leftover = re.findall(r'\{\{.*?\}\}', doc)
    if leftover:
        sys.exit(f'{name}: unrendered {leftover[:3]}')
    return doc


def marketing_page(ctx, meta, body):
    path = '/' + (meta['slug'] + '/' if meta['slug'] else '')
    p = ctx.partials(meta.get('active'))
    fx = '<canvas id="fx" aria-hidden="true"></canvas>\n<div class="glow"></div>\n' if meta.get('fx') else ''
    fly = p['flybys'] if meta.get('flybys') else ''
    doc = (ctx.head(path, meta['title'], meta['desc']) + '<body>\n<a class="skip" href="#main">Skip to content</a>\n'
           + fx + fly + p['header'] + '<main id="main" class="page mk">\n' + render(body, ctx.facts, ctx.frags(meta.get('active')))
           + '\n</main>\n' + p['footer'] + p['player'] + ctx.scripts('landing'))
    return path, finish(doc, meta['slug'] or 'home')


# ---------- search: match every word, not the exact phrase ----------
# docs.js matches the query as one substring, so "page cache redis" finds nothing. The fix is applied
# to a copy at build time (docs.js itself is shared with the old site); if the function changes the
# build stops here instead of shipping a silently unpatched search.
SEARCH_OLD_START = '      index.forEach(function (pg) {\n        if (pg.title.toLowerCase().indexOf(q) > -1'
SEARCH_OLD_END = '    out = out.slice(0, 24);'
SEARCH_NEW = """      var words = q.split(/\\s+/);
      var all = function (hay) { hay = hay.toLowerCase(); return words.every(function (w) { return hay.indexOf(w) > -1; }); };
      var any = function (hay) { hay = hay.toLowerCase(); return words.some(function (w) { return hay.indexOf(w) > -1; }); };
      index.forEach(function (pg) {
        if (all(pg.title + " " + (pg.blurb || "")))
          out.push({ url: pg.url, page: pg.section, title: pg.title, x: pg.blurb || "", s: all(pg.title) ? 100 : 60 });
        (pg.headings || []).forEach(function (h) {
          var own = h.t + " " + (h.kw || "");
          if (!any(own) || !all(pg.title + " " + own)) return;
          var inTitle = all(pg.title + " " + h.t), snip = "";
          if (!inTitle && h.kw) {
            var tok = h.kw.split(" ").filter(any).slice(0, 4).join(" · ");
            snip = tok ? "matches: " + tok : "";
          }
          out.push({ url: pg.url + "#" + h.id, page: pg.title, title: h.t, x: snip, s: all(h.t) ? 80 : inTitle && any(h.t) ? 50 : inTitle ? 30 : 10 });
        });
      });
      out = out.map(function (r, i) { r.i = i; return r; }).sort(function (a, b) { return b.s - a.s || a.i - b.i; });
    }
"""


def patched_docs_js(out):
    src = read(os.path.join(ROOT, 'docs', 'assets', 'docs.js'))
    a, b = src.find(SEARCH_OLD_START), src.find(SEARCH_OLD_END)
    if a < 0 or b < a or src.count(SEARCH_OLD_START) != 1:
        sys.exit('docs.js: renderSearch() changed; update SEARCH_OLD_* in site_build.py')
    tmp = os.path.join(out, 'docs', 'assets', '_docs.patched.js')
    src = src[:a] + SEARCH_NEW + src[b:]
    # the index is fetched on first search and cached for a year: version it by its own content
    lazy = '"/docs/assets/search-index.min.js?v=" + DOCS_ASSET_VER'
    if src.count(lazy) != 1:
        sys.exit('docs.js: ensureSearchIndex() changed; update patched_docs_js() in site_build.py')
    write(tmp, src.replace(lazy, '"/docs/assets/search-index.min.js?v=" + (window.__hjIndexVer || DOCS_ASSET_VER)'))
    js = minify(tmp)
    os.remove(tmp)
    write(os.path.join(out, 'docs', 'assets', 'docs.min.js'), js)


STOP = set('about above after again also another because been before being below between both cannot could does doing down during each either every from further have having here into itself just more most much must need only other over same should since some such than that their them then there these they this those through under until very want were what when where which while will with within without would your yours'.split())


def with_prose(body, hs, cap=40):
    """The stock index holds headings and code tokens only, so plain words ("purge", "stale",
    "docker") found nothing. Add each section's distinct prose words to its keyword list."""
    marks = [(m.group(1), m.end()) for m in re.finditer(r'<h[23] id="([^"]+)">.*?</h[23]>', body, flags=re.S)]
    ends = {i: (marks[n + 1][1] if n + 1 < len(marks) else len(body)) for n, (i, _) in enumerate(marks)}
    start = dict(marks)
    for h in hs:
        if h['id'] not in start:
            continue
        chunk = re.sub(r'<(pre|svg|script|style)\b.*?</\1>', ' ', body[start[h['id']]:ends[h['id']]], flags=re.S)
        have = set((h.get('kw', '') + ' ' + h['t']).lower().split())
        words = []
        for w in re.findall(r'[a-z][a-z0-9-]{3,}', html.unescape(re.sub(r'<[^>]+>', ' ', chunk)).lower()):
            if w not in STOP and w not in have:
                have.add(w)
                words.append(w)
        if words:
            h['kw'] = (h.get('kw', '') + ' ' + ' '.join(words[:cap])).strip()
    return hs


# ---------- /benchmarks/: the machine-written raw-data report, in the site chrome ----------
# benchmarks/index.html is generated by the benchmark suite in the server repository and synced
# here (scripts/sync-benchmarks.sh); it is one page about 100 screens long, 480 KB of it a single
# table. The bundle copy is re-shelled: sections fold, the raw table gets its own page with a
# filter. The source file is not touched. If its layout changes, the page ships as it is.

BENCH_INTRO = """<section class="phero">
  <div class="container">
    <div class="eyebrow">Benchmarks</div>
    <h1 class="title">Raw benchmark archive</h1>
    <p class="lede">Download the measured rounds for each server, or filter the table by release, protocol and workload. The <a href="/performance/">performance overview</a> explains the results.</p>
    <p class="legend"><a href="{{facts.release_anchor}}">v{{facts.version}} lab measurements</a> · <a href="/performance/comparisons/">Three servers</a></p>
  </div>
</section>
<section class="section" style="padding-bottom:96px">
  <div class="container bm">
@@BODY@@
  </div>
</section>"""


def build_benchmarks(ctx, out):
    f = os.path.join(out, 'benchmarks', 'index.html')
    if not os.path.exists(f):
        return []
    t = read(f)
    m = re.search(r'<body>.*?</header>\s*<div class="wrap">(.*)</div></body>', t, flags=re.S)
    parts = re.split(r'(?=<h2>)', m.group(1)) if m else []
    secs = [(re.match(r'<h2>(.*?)</h2>', p, flags=re.S), p) for p in parts[1:]]
    if not m or not secs or any(not h for h, _ in secs) or not any(h.group(1).startswith('Raw data') for h, _ in secs):
        print('WARNING: benchmarks/index.html has a layout site_build.py does not know; shipped unchanged')
        return []
    fix = lambda h: re.sub(r'\b(href|src)="(?![a-z]+:|/|#)', r'\1="/benchmarks/', h).replace(
        'class="card note"', 'class="bm-box bm-note"').replace('class="card"', 'class="bm-box"').replace(
        "class='grid'", 'class="bm-grid"').replace('class="grid"', 'class="bm-grid"').replace('<img ', '<img loading="lazy" ')
    # the report mixes current data with write-ups from early development; say which is which
    OLD_WRITEUPS = ('Origin full-page cache', 'Codegen tier', 'Concurrency fix', 'CPU profiles', 'Key findings',
                    'Recent optimizations', 'Optimization opportunities', 'LiteSpeed comparison')
    cur, hist, raw, nrows, files = [], [], '', 0, []
    # site/bench_notes.json: a plain title and a two-line summary per section, shown above the suite's own output
    npath = os.path.join(SRC, 'bench_notes.json')
    notes = json.loads(read(npath)) if os.path.exists(npath) else {'sections': {}}

    originals = []          # (anchor, title, html): the suite's own text, shown whole on /benchmarks/original/
    # site/benchmarks/<anchor>.html: the same section with its prose in plain language. It is used only
    # while the suite's text is unchanged (manifest.json sha1) and no table, figure, link, code token
    # or number of that text is missing from it; otherwise the suite's own text ships, with a warning.
    bdir = os.path.join(SRC, 'benchmarks')
    manifest = json.loads(read(os.path.join(bdir, 'manifest.json'))) if os.path.exists(os.path.join(bdir, 'manifest.json')) else {}
    plain_used = []

    def plain(anchor, raw_html):
        f2 = os.path.join(bdir, anchor + '.html')
        if not os.path.exists(f2):
            return raw_html
        if manifest.get(anchor, {}).get('sha1') != hashlib.sha1(raw_html.encode()).hexdigest():
            print(f'WARNING: benchmarks section {anchor} changed in the suite output; its plain-language copy is not used')
            return raw_html
        new = read(f2).strip()
        text = lambda h: html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<table.*?</table>', ' ', h, flags=re.S)))
        need = (re.findall(r'<table.*?</table>|<figure.*?</figure>|<img [^>]*>|<code>.*?</code>', raw_html, flags=re.S)
                + re.findall(r'(?:href|src)="[^"]*"', raw_html))
        nums = {n.rstrip('.,') for n in re.findall(r'\d[\d.,]*', text(raw_html))}
        have = {n.rstrip('.,') for n in re.findall(r'\d[\d.,]*', text(new))}
        lost = [x[:60] for x in need if x not in new] + sorted(nums - have)
        if lost:
            print(f'WARNING: plain-language copy of benchmarks section {anchor} lacks {lost[:5]}; the suite text is used')
            return raw_html
        plain_used.append(anchor)
        return new

    def block(title, raw_html, is_open):
        n = next((v for k, v in notes.get('sections', {}).items() if title.startswith(k)), None)
        anchor = 's' + str(len(originals) + 1)
        originals.append((anchor, title, fix(plain(anchor, raw_html))))
        if not n:
            return f'<a class="card bm-raw" href="/benchmarks/original/#{anchor}"><h3>{title}</h3><div class="go">Read this section →</div></a>'
        return (f'<div class="bm-sum"><h3>{E(n["title"])}</h3><p>{E(n["summary"])}</p>'
                f'<p class="bm-orig"><a href="/benchmarks/original/#{anchor}">Full section: {title} →</a></p></div>')

    for h, p in secs:
        title, raw_sec = h.group(1), p[h.end():].strip()
        inner = fix(raw_sec)
        if title.startswith('Raw data'):
            raw, nrows = inner, inner.count('<tr>') - 1
        elif title.startswith('Download'):
            files = re.findall(r'<a href="(/benchmarks/data/([^"]+))">', inner)
        elif title.startswith(OLD_WRITEUPS) or re.search(r'2026-0[1-8]-\d\d', title):
            hist.append(block(title, raw_sec, False))
        else:
            cur.append(block(title, raw_sec, False))
    raw = include_release_rows(out, raw, files, ctx.facts['benchmark_run'])
    nrows = raw.count('<tr>') - 1
    day = lambda name: (re.findall(r'(20\d{6})', name) or ['0'])[-1]
    files.sort(key=lambda f: (day(f[1]), f[1]), reverse=True)
    newest = day(files[0][1]) if files else '0'
    nice = lambda d: datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).strftime('%B %-d, %Y') if len(d) == 8 else 'undated'
    li = lambda fs: ''.join(f'<li><a href="{u}">{E(n)}</a></li>' for u, n in fs)
    latest = [f for f in files if day(f[1]) == newest]
    tiles = (f'<div class="bm-tiles"><div><b>{nice(newest)}</b><span>newest run in this archive</span></div>'
             f'<div><b>{nrows:,}</b><span>measured rows</span></div><div><b>{len(files)}</b><span>CSV files to download</span></div></div>')
    body = [tiles, '<h2 class="h2big bm-h">Current data</h2>',
            f'<a class="card bm-raw" href="/benchmarks/raw/"><h3>Every measured cell</h3><p>{nrows:,} rows: every server, protocol, file size and concurrency that was measured, in one table with a filter box.</p><div class="go">Open the table →</div></a>',
            f'<details class="bm-sec" open><summary><h3>Files from the newest run ({nice(newest)})</h3></summary><div><ul class="bm-files">{li(latest)}</ul></div></details>',
            f'<details class="bm-sec"><summary><h3>All {len(files)} CSV files, newest first</h3></summary><div><ul class="bm-files">{li(files)}</ul></div></details>',
            '\n'.join(cur),
            ('<div class="bm-sum"><h3>' + E(notes['method']['title']) + '</h3><p>' + E(notes['method']['summary']) + '</p><p class="bm-orig"><a href="/benchmarks/original/#method">Full method note →</a></p></div>')
            if notes.get('method') else '<details class="bm-sec"><summary><h3>How these runs are made</h3></summary><div>' + fix(parts[0]) + '</div></details>']
    if hist:
        body += ['<h2 class="h2big bm-h">Write-ups from early development</h2>',
                 '<p class="bm-old">These sections were written in mid-2026, while httpjet was being built, and are kept for the record. '
                 'Their numbers describe builds from that time, not the current release. Current results: <a href="/performance/">Performance</a>.</p>',
                 '<div class="bm-2col">' + '\n'.join(hist) + '</div>']
    p = ctx.partials('performance')

    def page(path, title, desc, main):
        doc = (ctx.head(path, title, desc) + '<body>\n<a class="skip" href="#main">Skip to content</a>\n' + p['header']
               + '<main id="main" class="page mk">\n' + main + '\n</main>\n' + p['footer'] + p['player'] + ctx.scripts('landing'))
        write(os.path.join(out, path.strip('/'), 'index.html'), finish(doc, path.strip('/').replace('/', '-')))

    rawpage = ('<section class="phero"><div class="container"><div class="eyebrow"><a href="/benchmarks/">Benchmarks</a> / Raw data</div>'
               '<h1 class="title">Every measured cell</h1><p class="lede">Each release row is one round. Lab rows compare release builds. Controls repeat the same build. Loopback rows compare servers. A dash means the client did not measure that value. '
               'Filter by <code>0.3.5 h2 64k</code>, <code>controls</code> or <code>nginx</code>.</p>'
               '<div class="filterbar bm-filter"><input type="search" data-rowfilter placeholder="filter rows… (e.g. httpjet h3)" aria-label="Filter rows"><span class="count"></span></div>'
               '</div></section>\n<section class="section" style="padding-top:0;padding-bottom:96px"><div class="container bm">' + raw + '</div></section>')
    # the suite's own text, in two parts so that neither is a wall of charts
    half = (len(originals) + 1) // 2
    parts2 = [originals[:half], originals[half:]]
    where = {a: ('/benchmarks/original/' if n == 0 else '/benchmarks/original/2/') for n, grp in enumerate(parts2) for a, _, _ in grp}
    for n, grp in enumerate(parts2):
        if not grp:
            continue
        other = (f'<a href="/benchmarks/original/2/">Part 2 →</a>' if n == 0 else '<a href="/benchmarks/original/">← Part 1</a>') if parts2[1] else ''
        orig = ('<section class="phero"><div class="container"><div class="eyebrow"><a href="/benchmarks/">Benchmarks</a> / Full report' + (f' / Part {n + 1}' if parts2[1] else '') + '</div>'
                '<h1 class="title">The benchmark report in full</h1><p class="lede">Every section of the benchmark suite\'s report. The wording is in plain language; the tables, charts and numbers are the suite\'s own, unchanged. '
                'Most of it was written in mid-2026 and describes builds from that time. For a short summary of each section, see <a href="/benchmarks/">Benchmarks</a>; for current results, <a href="/performance/">Performance</a>.</p>'
                '</div></section>\n<section class="section" style="padding-top:0;padding-bottom:96px"><div class="container bm">'
                + ('<details class="bm-sec" id="method"><summary><h2>Method</h2></summary><div>' + fix(plain('method', parts[0].strip())) + '</div></details>' if n == 0 else '')
                + ''.join(f'<details class="bm-sec" id="{a}"><summary><h2>{t}</h2></summary><div>{h}</div></details>' for a, t, h in grp)
                + f'<p class="bm-orig">{other}</p></div></section>')
        page('/benchmarks/original/' + ('2/' if n else ''), 'httpjet benchmarks: the report in full' + (', part 2' if n else ''),
             'The httpjet benchmark suite report in full: method, charts, CPU profiles and findings from mid-2026 builds.' + (' Part 2.' if n else ''), orig)
    main_body = '\n'.join(body)
    for a, url in where.items():
        main_body = main_body.replace(f'href="/benchmarks/original/#{a}"', f'href="{url}#{a}"')
    intro = render(BENCH_INTRO, ctx.facts, {})
    page('/benchmarks/', 'httpjet raw benchmark archive: charts, profiles and CSV data',
         'Machine-written output of the httpjet loopback benchmark suite: charts, CPU flamegraphs and downloadable CSV data for every run.',
         intro.replace('@@BODY@@', main_body))
    page('/benchmarks/raw/', 'httpjet benchmarks: every measured cell', 'Every measured cell of the httpjet loopback benchmark suite in one filterable table.', rawpage)
    return ['/benchmarks/raw/', '/benchmarks/original/'] + (['/benchmarks/original/2/'] if parts2[1] else [])


# ---------- /changelog/ (site/changelog.json: GitHub release tags + summaries of the commit messages) ----------

def changelog_body(out_perf):
    d = json.loads(read(os.path.join(SRC, 'changelog.json')))
    items = []
    for r in d['releases']:
        v, when = r['version'], datetime.date.fromisoformat(r['date'])
        page = v.split('-')[0]
        perf = f'/performance/v{page}/' if page in out_perf else ''
        ch = ''.join(f'<li>{E(c)}</li>' for c in r['changes'])
        if not ch:
            ch = '<li class="cl-none">No change notes were published with this release' + ('; its results page shows what it changed' if perf else '') + '.</li>'
        links = (f'<a href="{perf}">Measured results →</a>' if perf else '') + f'<a href="{{{{facts.repo}}}}/releases/tag/{E(r["tag"])}">Downloads on GitHub ↗</a>'
        items.append(f'<article class="cl-item" id="v{v}"><div class="cl-head"><h2>v{v}</h2><time datetime="{r["date"]}">{when.strftime("%B")} {when.day}, {when.year}</time></div>'
                     f'<ul>{ch}</ul><p class="cl-links">{links}</p></article>')
    return ('<section class="phero">\n  <div class="container">\n    <div class="eyebrow">Changelog</div>\n    <h1 class="title">Every httpjet release</h1>\n'
            '    <p class="lede">Each published release, newest first, with what its commit messages say changed. Speed changes are measured separately: see <a href="/performance/releases/">results by release</a>.</p>\n'
            '  </div>\n</section>\n<section class="section" style="padding-top:24px;padding-bottom:96px">\n  <div class="container cl">\n' + '\n'.join(items[:8])
            + (f'\n<details class="cl-more"><summary>Earlier releases ({len(items) - 8})</summary>\n<div class="cl-grid">\n' + '\n'.join(items[8:]) + '\n</div>\n</details>' if len(items) > 8 else '')
            + '\n    <p class="legend">Dates are release dates. Each entry covers its rebuilds (tags such as v0.3.3-2) as well.</p>\n  </div>\n</section>')


# ---------- unused CSS ----------
# Docs and /performance/ pages inline two stylesheets (site.css and the docs stylesheet). Much of
# each styles things those pages never show (the home page hero, the old docs header). Rules whose
# selectors need a class that no such page has, and no script could add, are left out of them.

def css_rules(css):
    """Top-level blocks of a minified stylesheet: [(prelude, body)]."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = css.find('{', i)
        if j < 0:
            break
        depth, k = 1, j + 1
        while depth and k < n:
            depth += {'{': 1, '}': -1}.get(css[k], 0)
            k += 1
        out.append((css[i:j], css[j + 1:k - 1]))
        i = k
    return out


def prune_css(css, known, prefixes=()):
    keep = []
    ok = lambda c: c in known or c.startswith(prefixes)
    for pre, body in css_rules(css):
        p = pre.strip()
        if p.startswith('@media') or p.startswith('@supports'):
            inner = prune_css(body, known, prefixes)
            if inner:
                keep.append(p + '{' + inner + '}')
        elif p.startswith('@'):
            keep.append(p + '{' + body + '}')
        else:
            sels = [x for x in re.split(r',(?![^(]*\))', p) if all(ok(c) for c in re.findall(r'\.(-?[A-Za-z_][\w-]*)', x))]
            if sels:
                keep.append(','.join(sels) + '{' + body + '}')
    return ''.join(keep)


def prune_inline_css(out, site_css):
    files, known = [], set()
    for root, _, fs in os.walk(out):
        for fn in fs:
            if fn.endswith('.html'):
                t = read(os.path.join(root, fn))
                if 'id="hj-docs-css"' in t:
                    files.append(os.path.join(root, fn))
                    for c in re.findall(r'\sclass="([^"]*)"', re.sub(r'<style\b.*?</style>', '', t, flags=re.S)):
                        known.update(c.split())
    # anything a script could add: every word in the scripts these pages load
    # (and every class a script builds by joining strings, such as "era-" + n)
    prefixes = set()
    for js in ('site.min.js', os.path.join('docs', 'assets', 'docs.min.js')):
        src = read(os.path.join(out, js))
        known.update(re.findall(r'[A-Za-z_][\w-]*', src))
        prefixes.update(re.findall(r'''([A-Za-z_][\w-]*[-_])["'`]''', src))
    prefixes = tuple(prefixes)
    docs_css = read(os.path.join(ROOT, 'docs', 'assets', 'docs.min.css')).strip()
    a, b = prune_css(site_css, known, prefixes), prune_css(docs_css, known, prefixes)
    for f in files:
        t = read(f)
        if site_css not in t or docs_css not in t:
            sys.exit(f'{f}: inline stylesheets not found for pruning')
        write(f, t.replace(site_css, a, 1).replace(docs_css, b, 1))
    return len(site_css) + len(docs_css), len(a) + len(b)


# ---------- lengths ----------

def prose_words(raw):
    """Words a reader has to read: code blocks, tables, charts and markup are not counted."""
    t = re.sub(r'<(pre|table|svg|script|style)\b.*?</\1>', ' ', raw, flags=re.S)
    t = re.sub(r'<!--.*?-->', ' ', t, flags=re.S)
    return len(html.unescape(re.sub(r'<[^>]+>', ' ', t)).split())


def report_lengths(lengths):
    """lengths: [(path, words, limit or None)]. A page over its limit fails the build."""
    over = [(p, w, l) for p, w, l in lengths if l and w > l]
    print('page lengths (prose words; * = no limit yet, still to be rewritten):')
    for p, w, l in sorted(lengths, key=lambda x: -x[1]):
        print(f'  {w:5d} {"/" + str(l) if l else "*":>6}  {p}')
    if over:
        sys.exit('too long: ' + ', '.join(f'{p} ({w} > {l})' for p, w, l in over))


# ---------- /performance/ section (cut from docs-src/pages/performance.html at its <h2 id>s) ----------

PERF_TABS = [('/performance/', 'Overview'), ('/performance/releases/', 'Releases'),
             ('/performance/explorer/', 'Explore builds'), ('/performance/comparisons/', 'Comparisons'), ('/performance/method/', 'Method'),
             ('/performance/ledger/', 'All builds')]
# Which page each non-release <h2 id> goes to, in display order. A release heading
# (id="release-X-Y-Z") gets its own page automatically. Any other new heading must be added here.
PERF_GROUPS = {
    'hub': ['timeline'],
    'comparisons': ['loopback', 'cache-result'],
    'method': ['framing', 'attribution', 'instruction-floor', 'egress', 'codegen', 'knobs'],
    'ledger': ['build-ledger'],
}
PERF_ALIAS = {'v029-http3': (0, 2, 9)}                       # extra sections that belong to a release page
PERF_HEAD = {
    'comparisons': ('httpjet next to other servers', 'Cross-server and cache measurements, each with its setup and date.',
                    'The same workloads run against httpjet, nginx and OpenLiteSpeed, and a cached page against PHP building it. Each result names its setup; none is a promise for your site.'),
    'method': ('How httpjet is measured', 'How the benchmarks are run, how to read them, and what moves the numbers.',
               'How the tests are run, how to read a result, and which settings change the numbers in production.'),
    'ledger': ('Every build and its receipts', 'The complete list of measured builds with links to raw results.',
               'Every measured build, with its headline result and a link to the raw files. Use the filter to narrow it down.'),
}
PERF_LIMIT = 1200


def slice_h2(body):
    parts = re.split(r'(?=<h2 id=")', re.sub(r'</?section>', '', body))
    return parts[0].strip(), [(re.match(r'<h2 id="([^"]+)"', p).group(1), p.strip()) for p in parts[1:]]


def anchor_ids(chunk):
    return re.findall(r'<(?:h[2-4]|div|table|p|section|span)\b[^>]*\sid="([^"]+)"', chunk)


def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', s)).split())


def top_changes(chunk, n=3):
    """The n largest entries of the 'Change' columns of a release's tables, as (label, '+12.3%')."""
    found = {}
    for table in re.findall(r'<table.*?</table>', chunk, flags=re.S):
        heads = [plain(h) for h in re.findall(r'<th[^>]*>(.*?)</th>', table.split('</thead>')[0], flags=re.S)]
        cols = [i for i, h in enumerate(heads) if h == 'Change' or ' vs ' in h]
        if not cols:
            continue
        for row in re.findall(r'<tr>(.*?)</tr>', table.split('</thead>')[-1], flags=re.S):
            cells = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row, flags=re.S)
            if len(cells) <= cols[0]:
                continue
            m = re.search(r'([+−-])\s?(\d+(?:\.\d+)?)%', plain(cells[cols[0]]))
            if m:
                label = plain(cells[0])
                val = float(m.group(2))
                if label not in found or val > found[label][0]:
                    found[label] = (val, ('+' if m.group(1) == '+' else '−') + m.group(2) + '%')
    return [(k, v[1]) for k, v in sorted(found.items(), key=lambda kv: -kv[1][0])[:n]]


def relink_perf(h, cur, anchors):
    """Point #id links at the page that now holds id."""
    def sub(m):
        tgt = anchors.get(m.group(2))
        if not tgt or (cur is None and not m.group(1)):   # cur=None: a docs page, only /performance/#id links
            return m.group(0)
        return f'href="{"" if tgt == cur else tgt}#{m.group(2)}"'
    return re.sub(r'href="(/performance/)?#([^"]+)"', sub, h)


def perf_shell(ctx, path, title, desc, inner, toc=True, before='', after=''):
    p = ctx.partials('performance')
    tabs = ''.join(
        f'<a href="{h}"' + (' aria-current="page"' if (h == path or (h.endswith('releases/') and path.startswith('/performance/v'))) else '') + f'>{l}</a>'
        for h, l in PERF_TABS)
    mk = lambda x: ('<div class="mk">\n' + x + '\n</div>\n') if x.strip() else ''
    shell = (f'<div class="shell {"nosb" if toc else "solo"}">\n<div class="content" id="main-content">\n' + inner + '\n</div>\n'
             + (build.TOC_HTML if toc else '') + '\n</div>\n') if inner.strip() else ''
    doc = (ctx.head(path, title, desc, docs_css=True)
           + '<body class="docs perf">\n<a class="skip" href="#main">Skip to content</a>\n' + p['header']
           + f'<div class="docbar"><nav class="docbar-in subnav" aria-label="Performance">{tabs}</nav></div>\n'
           + '<main id="main" class="page">\n' + mk(before) + shell + mk(after) + '</main>\n'
           + p['footer'] + p['player'] + ctx.scripts('docs'))
    return finish(doc, path)


# Releases whose published build is a package revision: shown with it, addressed without it.
RELEASE_NAMES = {(0, 3, 7): '0.3.7-5'}


def release_name(v):
    return RELEASE_NAMES.get(v) or '.'.join(map(str, v))


def build_perf(ctx, out, meta, tpl, raw):
    """Returns (paths, anchors {id: path}, search entries, lengths)."""
    raw = re.sub(r'^\s*<h1>.*?</h1>\s*<p class="lede">.*?</p>\s*', '', raw, count=1, flags=re.S)
    stats, chunks = slice_h2(perf_links(process_body(raw)))
    group_of = {i: g for g, ids in PERF_GROUPS.items() for i in ids}
    releases, groups, anchors = {}, {g: {} for g in PERF_GROUPS}, {}
    for hid, c in chunks:
        m = re.match(r'release-(\d+)-(\d+)-(\d+)$', hid)
        v = tuple(map(int, m.groups())) if m else PERF_ALIAS.get(hid)
        if v:
            releases.setdefault(v, []).append(c)
            path = f'/performance/v{".".join(map(str, v))}/'
        elif hid in group_of:
            groups[group_of[hid]][hid] = c
            path = '/performance/' if group_of[hid] == 'hub' else f'/performance/{group_of[hid]}/'
        else:
            sys.exit(f'performance.html: new section id="{hid}" is not assigned to a page; add it to PERF_GROUPS in site_build.py')
        for i in anchor_ids(c):
            anchors[i] = path
    pages, entries, lengths = [], [], []

    def emit(path, title, desc, inner, limit=PERF_LIMIT, **kw):
        inner = relink_perf(inner, path, anchors)
        kw = {k: (relink_perf(render(v, ctx.facts, ctx.frags('performance')), path, anchors) if k in ('before', 'after') else v) for k, v in kw.items()}
        write(os.path.join(out, path.strip('/'), 'index.html'), perf_shell(ctx, path, title, desc, inner, **kw))
        pages.append(path)
        entries.append({'url': path, 'section': 'PERFORMANCE', 'title': title.split(' — ')[0], 'blurb': desc, 'headings': with_prose(inner, headings(inner))})
        lengths.append((path, prose_words(inner + kw.get('before', '') + kw.get('after', '')), limit))

    # one page per release
    vers = sorted(releases, reverse=True)
    rows, chips = [], []
    for n, v in enumerate(vers):
        vs = '.'.join(map(str, v))
        name = release_name(v)
        body = '\n\n'.join(f'<section>\n{c}\n</section>' for c in releases[v])
        heading = plain(re.search(r'<h2[^>]*>(.*?)</h2>', releases[v][0], flags=re.S).group(1))
        dm = re.search(r'\(([A-Z][a-z]+ \d{1,2}, \d{4})\)', heading)
        date = dm.group(1) if dm else ''
        ch = top_changes(body)
        summary = ('Largest measured changes against the build it was compared with: '
                   + '; '.join(f'<strong>{E(l)} {t}</strong>' for l, t in ch) + '. ') if ch else ''
        if name == ctx.facts['version'] and ch:
            summary = ctx.facts.get('release_summary') or (
                'The largest throughput changes were '
                + ', '.join(f'<strong>{E(l)} {t}</strong>' for l, t in ch) + '. ')
        newer = f'<a class="prev" href="/performance/v{".".join(map(str, vers[n-1]))}/"><div class="dir">← Newer</div><div class="ttl">v{release_name(vers[n-1])}</div></a>' if n else ''
        older = (f'<a class="next" href="/performance/v{".".join(map(str, vers[n+1]))}/"{"" if n else " style=\"margin-left:auto\""}><div class="dir">Older →</div><div class="ttl">v{release_name(vers[n+1])}</div></a>'
                 if n + 1 < len(vers) else '')
        inner = (f'<p class="crumbs"><a href="/performance/">Performance</a><span>/</span><a href="/performance/releases/">Releases</a><span>/</span>v{name}</p>\n'
                 f'<h1>v{name} benchmarks</h1>\n<p class="lede">{(date + ". ") if date else ""}{summary}Tables, charts and raw files follow.</p>\n'
                 + body + f'\n<nav class="pager" aria-label="Releases">{newer}{older}</nav>')
        emit(f'/performance/v{vs}/', f'v{name} benchmarks — httpjet performance', f'Measured results for httpjet v{name}{", " + date if date else ""}: throughput and latency tables, charts and the raw data files.', inner)
        rows.append(f'<tr><th scope="row"><a href="/performance/v{vs}/">v{name}</a></th><td>{E(date) or "—"}</td><td>{E(heading)}</td>'
                    f'<td>{"; ".join(E(l) + " " + t for l, t in ch[:1]) or "—"}</td></tr>')
        chips.append(f'<a class="chip" href="/performance/v{vs}/"><b>v{name}</b>{" · " + E(date) if date else ""}</a>')

    # releases index
    emit('/performance/releases/', 'Every measured release — httpjet performance', 'One page of results per httpjet release, newest first.',
         '<p class="crumbs"><a href="/performance/">Performance</a><span>/</span>Releases</p>\n<h1>Every measured release</h1>\n'
         '<p class="lede">Each release has its own page of tables, charts and raw files. Newest first.</p>\n'
         '<div class="tablewrap"><table class="keep"><thead><tr><th>Release</th><th>Date</th><th>What was measured</th><th>Largest change</th></tr></thead><tbody>\n'
         + '\n'.join(rows) + '\n</tbody></table></div>\n<h2 id="headline-numbers">Headline numbers</h2>\n' + stats, toc=False)

    # method, comparisons, ledger
    for g in ('comparisons', 'method', 'ledger'):
        title, desc, lede = PERF_HEAD[g]
        body = '\n\n'.join(f'<section>\n{groups[g][i]}\n</section>' for i in PERF_GROUPS[g] if i in groups[g])
        if g == 'comparisons':
            # lead with the newest cross-server table a release carries, so this page cannot go
            # on showing only older runs after a release measures the other servers again
            for v in vers:
                m = re.search(r'<h3(?: id="[^"]+")?>([^<]*comparison.*?)</h3>\s*(<div class="tablewrap">.*?</div>)', '\n'.join(releases[v]), flags=re.S | re.I)
                if m:
                    vs = '.'.join(map(str, v))
                    comparison_note = ''
                    if re.search(r'threeway-v' + re.escape(vs) + r'(?:-\d+)+-olsrules\.json', '\n'.join(releases[v])):
                        comparison_note = (
                            '<p>&dagger; Only httpjet evaluated the heavy rewrite rules in the main run. OpenLiteSpeed also had access logging disabled. '
                            f'The <a href="/performance/v{vs}/#release-{vs.replace(".", "-")}-servers">extra run with both enabled</a> shows the effect.</p>\n'
                        )
                    body = (f'<section>\n<h2 id="latest">Newest run: v{release_name(v)}</h2>\n<p>{m.group(1)}. Where another server is ahead, the table shows it. '
                            f'<a href="/performance/v{vs}/">All v{release_name(v)} results</a></p>\n{m.group(2)}\n'
                            f'{comparison_note}'
                            f'<p>The sections below are earlier runs on other machines and builds. Numbers from different setups cannot be compared with each other.</p>\n</section>\n\n') + body
                    break
        emit(f'/performance/{g}/', f'{title} — httpjet performance', desc,
             f'<p class="crumbs"><a href="/performance/">Performance</a><span>/</span>{E(title)}</p>\n<h1>{E(title)}</h1>\n<p class="lede">{E(lede)}</p>\n' + body,
             toc=(g != 'ledger'), limit=None if g == 'ledger' else PERF_LIMIT)

    # the build slide deck is tall: it gets its own page, the hub keeps only the speed curve
    hub = '\n'.join(groups['hub'].values())
    k = hub.find('<div class="bexp" id="build-explorer"')
    if k > -1:
        deck, hub = hub[k:], hub[:k]
        anchors['build-explorer'] = '/performance/explorer/'
        emit('/performance/explorer/', 'Explore builds — httpjet performance', 'Interactive slides, workload trajectories and a build-against-build comparison.',
             '<p class="crumbs"><a href="/performance/">Performance</a><span>/</span>Explore builds</p>\n<h1>Explore builds</h1>\n'
             '<p class="lede">Step through each build, follow one workload across builds, or compare any two builds side by side.</p>\n' + deck, toc=False)
        # docs.js draws the speed curve from inside its build-explorer setup, so it needs that mount to exist
        hub += '<div id="build-explorer" hidden><div class="bexp__interactive"></div></div>\n'
        hub += '<p><a href="/performance/explorer/">Explore builds: slides, trajectories and build-against-build comparison →</a></p>'
    hub = re.sub(r'(<h2 id="timeline">).*?(</h2>)', r'\1Speed across every release\2', hub, count=1, flags=re.S)
    # hub: plain-language template around the interactive speed curve
    ctx_frags = ctx.frags
    ctx.frags = lambda active: {**ctx_frags(active), 'perf_release_chips': ''.join(chips[:8])}
    before, _, after = tpl.partition('<!--timeline-->')
    emit('/performance/', meta['title'], meta['desc'], f'<section>\n{hub}\n</section>',
         toc=False, before=before, after=after, limit=700)
    ctx.frags = ctx_frags
    return pages, anchors, entries, lengths


def sidebar(active):
    parts = ['<nav class="sidebar" aria-label="Documentation sections">']
    for eyebrow, links in DOCS_NAV:
        parts.append(f'<div class="nav-group"><span class="nav-eyebrow">{eyebrow}</span>')
        for slug, label, _, _, parent in links:
            if parent and FAMILY[active] != parent:
                continue                                  # child pages show only inside their family
            href = './' if slug == 'index' else slug
            act = (' active' if slug == active else '') + (' child' if parent else '')
            parts.append(f'<a class="nav-link{act}" href="{href}">{label}</a><div class="nav-sub"></div>')
        parts.append('</div>')
    parts.append('<div class="nav-group"><span class="nav-eyebrow">ON THE MAIN SITE</span>'
                 '<a class="nav-link" href="/performance/">Performance &amp; benchmarks ↗</a>'
                 '<a class="nav-link" href="/download/">Download ↗</a>'
                 '<a class="nav-link" href="/compare/">Compare ↗</a>'
                 '<a class="nav-link" href="https://github.com/faratech/httpjet">GitHub ↗</a></div>')
    parts.append('</nav>')
    return ''.join(parts)


def pager(i):
    prev = DOCS_ORDER[i - 1] if i > 0 else None
    nxt = DOCS_ORDER[i + 1] if i + 1 < len(DOCS_ORDER) else None
    out = '<nav class="pager" aria-label="Pagination">'
    if prev:
        out += f'<a class="prev" href="{"./" if prev[0] == "index" else prev[0]}"><div class="dir">← Previous</div><div class="ttl">{prev[1]}</div></a>'
    if nxt:
        style = ' style="margin-left:auto"' if not prev else ''
        out += f'<a class="next" href="{nxt[0]}"{style}><div class="dir">Next →</div><div class="ttl">{nxt[1]}</div></a>'
    return out + '</nav>'


def docs_page(ctx, i, entry, body):
    slug, nav_title, suffix, desc, parent = entry
    path = '/docs/' + ('' if slug == 'index' else slug)
    title = 'httpjet documentation' if slug == 'index' else f'{unesc(nav_title)} — httpjet docs'
    p = ctx.partials('docs')
    group = DOCS_GROUP[slug]
    crumbs = (f'<p class="crumbs"><a href="/">httpjet</a><span>/</span><a href="./">Docs</a>'
              + ('' if slug == 'index' else f'<span>/</span>{nav_title}') + '</p>')
    eyebrow = '' if slug == 'index' else f'<p class="eyebrow">{group}</p>'
    page_bar = (f'<div class="page-bar"><div class="page-bar__left">{crumbs}{eyebrow}</div><div class="page-tools">'
                f'<button type="button" class="mdcopy" data-md="{slug}.md" title="Copy this page as Markdown">Copy Markdown</button>'
                f'<a class="mdraw" href="{slug}.md" target="_blank" rel="noopener">Raw .md</a></div></div>\n')
    f = ctx.facts
    docbar = ('<div class="docbar"><div class="docbar-in">'
              '<button class="menubtn" type="button" aria-label="Docs sections" aria-expanded="false">☰ Sections</button>'
              '<a class="docbar-title" href="./">Documentation</a>'
              f'<span class="docbar-ver mono">v{E(f["version"])}</span><div class="spacer"></div>'
              '<button class="searchbtn" type="button" aria-label="Search docs"><span class="sl">Search the docs</span><span class="ss">Search</span> <kbd>/</kbd></button>'
              '</div></div>\n')
    foot = (f'<p class="docfoot">Something wrong or unclear? <a href="{E(f["repo"])}/issues">Open an issue</a>. '
            f'Speed figures live on <a href="/performance/">Performance</a>.</p>')
    doc = (ctx.head(path, title, unesc(desc), docs_css=True)
           + '<body class="docs">\n<a class="skip" href="#main-content">Skip to content</a>\n' + p['header'] + docbar
           + '<div class="shell">\n' + sidebar(slug) + '\n<main class="content" id="main-content">\n' + page_bar
           + body.strip() + '\n\n' + pager(i) + '\n' + foot + '\n</main>\n' + build.TOC_HTML + '\n</div>\n'
           + '<div class="scrim" aria-hidden="true"></div>\n' + build.SEARCH_OV_HTML + '\n'
           + p['footer'] + p['player'] + ctx.scripts('docs'))
    return path, finish(doc, slug)


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--base', default=os.path.join(ROOT, '.wrangler', 'dist'), help='built Pages bundle to start from')
    ap.add_argument('--out', default=os.path.join(ROOT, '.wrangler', 'preview'))
    ap.add_argument('--analytics', action='store_true', help='include the GA snippet (production only)')
    ap.add_argument('--index', action='store_true', help='allow search indexing (production only)')
    ap.add_argument('--production', action='store_true',
                    help='the release build: run build.py, then write .wrangler/site with analytics and indexing on')
    ap.add_argument('--no-prune', action='store_true', help='keep the full inline CSS (to compare against the trimmed pages)')
    a = ap.parse_args()
    kept = {}
    if a.production:
        a.analytics = a.index = True
        if a.out == os.path.join(ROOT, '.wrangler', 'preview'):
            a.out = os.path.join(ROOT, '.wrangler', 'site')
        # build.py drops IndexNow receipts for URLs it does not build itself; carry ours across it
        build.load_state()
        kept = dict(build.STATE)
        subprocess.run([sys.executable, os.path.join(HERE, 'build.py')], check=True)
        build.load_state()
    if os.path.abspath(a.out) in (ROOT, os.path.abspath(a.base)):
        sys.exit('refusing to write over the site root or the production bundle')
    if not os.path.isfile(os.path.join(a.base, 'index.min.js')):
        sys.exit(f'{a.base} is not a built bundle; run docs-src/build.py first')

    facts = json.loads(read(os.path.join(SRC, 'facts.json')))
    css = minify(os.path.join(SRC, 'site.css'))
    js = minify(os.path.join(SRC, 'site.js'))
    vers = lambda s: hashlib.sha1(s.encode()).hexdigest()[:10]
    ctx = Ctx(facts, css, {'site.min.js': '@@SITEJS@@', 'index.min.js': vers(read(os.path.join(a.base, 'index.min.js'))),
               'docs.min.js': vers(read(os.path.join(ROOT, 'docs', 'assets', 'docs.js')) + SEARCH_NEW)},
              a.analytics, not a.index)

    if os.path.exists(a.out):
        shutil.rmtree(a.out)
    shutil.copytree(a.base, a.out)

    patched_docs_js(a.out)
    # a rewritten page must still carry every id, command, number and link of the source it replaces
    if subprocess.run([sys.executable, os.path.join(SRC, 'check_rewrite.py')], stdout=subprocess.DEVNULL).returncode:
        sys.exit('a rewritten docs page lost content from its source: run docs-src/site/check_rewrite.py')

    built = []
    perf_meta, perf_top = None, None
    for fn in sorted(os.listdir(os.path.join(SRC, 'pages'))):
        if not fn.endswith('.html'):
            continue
        raw = read(os.path.join(SRC, 'pages', fn))
        m = re.match(r'<!--meta (\{.*?\})-->\n', raw)
        if not m:
            sys.exit(f'{fn}: first line must be <!--meta {{...}}-->')
        meta, body = json.loads(m.group(1)), raw[m.end():]
        if meta.get('layout') == 'perf':
            perf_meta, perf_top = meta, body
            continue
        path, doc = marketing_page(ctx, meta, body)
        if meta.get('file'):        # a fixed file such as 404.html: never indexed, not in the sitemap
            doc = re.sub(r'(<meta name="robots" content=")[^"]*', r'\1noindex', doc, count=1)
            doc = re.sub(r'<link rel="canonical"[^>]*>\n?', '', doc, count=1)
            write(os.path.join(a.out, meta['file']), doc)
            continue
        write(os.path.join(a.out, path.strip('/'), 'index.html'), doc)
        built.append(path)

    lengths = []
    # /performance/*: plain-language hub + one page per release, cut from docs-src/pages/performance.html
    perf_anchors, perf_entries = {}, []
    if perf_meta:
        paths, perf_anchors, perf_entries, pl = build_perf(ctx, a.out, perf_meta, perf_top, read(os.path.join(OLD_PAGES, 'performance.html')))
        built += paths
        lengths += pl
    built += build_benchmarks(ctx, a.out)
    if os.path.exists(os.path.join(SRC, 'changelog.json')):
        have = {p.strip('/').split('/v')[-1] for p in built if re.fullmatch(r'/performance/v[\d.]+/', p)}
        path, doc = marketing_page(ctx, {'slug': 'changelog', 'title': 'httpjet changelog: every release and what changed',
                                         'desc': 'Every published httpjet release with its date, what changed, and links to its measured results and downloads.'},
                                   changelog_body(have))
        write(os.path.join(a.out, 'changelog', 'index.html'), doc)
        built.append(path)
    for stale in ('performance.html', 'performance.md'):
        if os.path.exists(os.path.join(a.out, 'docs', stale)):
            os.remove(os.path.join(a.out, 'docs', stale))

    # /docs/*: every page in the site chrome; rewritten pages (site/docs/) override the current source
    sources, rewritten = {}, []
    for slug, *_ in DOCS_ORDER:
        if 'from' in EXTRA.get(slug, {}):
            continue
        src = os.path.join(NEW_DOCS, slug + '.html')
        if os.path.exists(src):
            rewritten.append(slug)
        else:
            src = os.path.join(OLD_PAGES, slug + '.html')
        sources[slug] = read(src)
    # pages cut automatically out of a long source (pages.json: "from" + "sections"): the source file
    # stays whole for whoever maintains it, the reader gets short pages
    for child, m in EXTRA.items():
        if 'from' not in m:
            continue
        par, cut, links = m['from'], [], []
        for sid in m['sections']:
            mm = re.search(r'[ \t]*<section>\s*<h2 id="%s">(.*?)</h2>.*?</section>\n?' % re.escape(sid), sources[par], flags=re.S)
            if not mm:
                sys.exit(f'pages.json: {child}: no <section> with <h2 id="{sid}"> in {par}.html')
            cut.append(mm.group(0))
            links.append(f'<li><a href="{child}#{sid}">{re.sub(r"<span class=.badge.*?</span>", "", mm.group(1)).strip()}</a></li>')
            stub = ''
            if not links[1:]:
                more = f'<ul>{"".join(["@@"])}</ul>' if len(m['sections']) > 1 else ''
                stub = (f'    <section>\n      <h2 id="{child}">{E(m["title"])}</h2>\n      <p>{m.get("stub", E(m["desc"]))}</p>\n      {more}\n'
                        f'      <p><a href="{child}"><strong>{E(m["title"])} →</strong></a></p>\n    </section>\n')
            sources[par] = sources[par].replace(mm.group(0), stub, 1)
        sources[par] = sources[par].replace('@@', ''.join(links))
        if len(cut) == 1:      # one section = the page: its heading would repeat the title
            cut[0] = cut[0].replace('<section>', '<section class="solo">', 1)
        if m.get('parent_title'):   # the parent is no longer "the reference": retitle what is left of it
            sources[par] = re.sub(r'<h1>.*?</h1>', f'<h1>{E(m["parent_title"])}</h1>', sources[par], count=1, flags=re.S)
        bar = ('    <div class="filterbar pagefilter"><input type="search" placeholder="' + E(m['filter']) + '" aria-label="' + E(m['filter'])
               + '"><span class="count"></span></div>\n') if m.get('filter') else ''
        sources[child] = f'    <h1>{E(m["title"])}</h1>\n    <p class="lede">{m.get("lede", E(m["desc"]))}</p>\n{bar}\n' + ''.join(cut)
        rewritten += [x for x in (child, par) if x not in rewritten]
    # where each section id of a split page lives now: {family: {id: slug}}
    doc_anch = {}
    for slug, raw in sources.items():
        for i in anchor_ids(raw):
            doc_anch.setdefault(FAMILY[slug], {})[i] = slug

    def relink_docs(h, cur):
        def sub(m):
            slug = m.group(1) or cur
            tgt = doc_anch.get(FAMILY.get(slug, slug), {}).get(m.group(2))
            if not tgt or slug not in FAMILY:
                return m.group(0)
            return f'href="{"" if tgt == cur else ("./" if tgt == "index" else tgt)}#{m.group(2)}"'
        return re.sub(r'href="([a-z0-9-]+)?#([^"]+)"', sub, h)

    index = []
    for i, entry in enumerate(DOCS_ORDER):
        slug, nav_title, _, desc, parent = entry
        raw = sources[slug]
        body = relink_perf(relink_docs(docs_links(process_body(raw)), slug), None, perf_anchors)
        path, doc = docs_page(ctx, i, entry, body)
        write(os.path.join(a.out, 'docs', slug + '.html'), doc)
        write(os.path.join(a.out, 'docs', slug + '.md'),
              f'# {unesc(nav_title)} — httpjet documentation\n\n> {unesc(desc)}\n\n- **URL:** {SITE}{path}\n\n---\n\n' + html_to_md(raw) + '\n')
        index.append({'url': './' if slug == 'index' else slug, 'section': unesc(DOCS_GROUP[slug]),
                      'title': unesc(nav_title), 'blurb': unesc(desc), 'headings': with_prose(body, headings(body))})
        limit = None
        if slug in rewritten:
            limit = {'reference': REFERENCE_WORDS, 'table': None}.get(EXTRA.get(slug, {}).get('kind'), GUIDE_WORDS)
        lengths.append((path, prose_words(raw), limit))
    index += perf_entries
    write(os.path.join(a.out, 'docs', 'assets', 'search-index.min.js'),
          'window.DOCS_INDEX=' + json.dumps(index, ensure_ascii=False, separators=(',', ':')) + ';\n')

    # old deep links (/performance/#release-0-3-4, /docs/page-cache#tiers) -> the page that holds the section now
    client_map = {'/performance/': {i: p for i, p in perf_anchors.items() if p != '/performance/'}}
    for fam, ids in doc_anch.items():
        # every page of the family, not only its first: a section can move out of a child page too
        for page in {fam} | set(ids.values()):
            moved = {i: '/docs/' + s for i, s in ids.items() if s != page}
            if moved:
                client_map['/docs/' + ('' if page == 'index' else page)] = moved

    idx_js = read(os.path.join(a.out, 'docs', 'assets', 'search-index.min.js'))
    site_js = (f'window.__hjIndexVer="{vers(idx_js)}";window.__hjAnchors=' + json.dumps(client_map, separators=(',', ':')) + ';\n' + js + '\n')
    write(os.path.join(a.out, 'site.min.js'), site_js)
    for root, _, files in os.walk(a.out):
        for fn in files:
            if fn.endswith('.html'):
                f = os.path.join(root, fn)
                t = read(f)
                if '@@SITEJS@@' in t:
                    write(f, t.replace('@@SITEJS@@', vers(site_js)))

    # older evidence pages copied as they are (/benchmarks/, release sweeps) still link to the old
    # benchmark page: point them straight at the section's new page instead of through a redirect
    for root, _, files in os.walk(a.out):
        for fn in files:
            if fn.endswith('.html'):
                f = os.path.join(root, fn)
                t = read(f)
                if 'href="/docs/performance' in t:
                    write(f, re.sub(r'href="/docs/performance(?:\.html)?(?:#([^"]*))?"',
                                    lambda m: f'href="{perf_anchors.get(m.group(1), "/performance/")}{"#" + m.group(1) if m.group(1) else ""}"', t))

    # redirects: the benchmark page moved to the main site (fragments survive a 301)
    rd = os.path.join(a.out, '_redirects')
    with open(rd, 'a', encoding='utf-8') as f:
        f.write('/docs/performance /performance/ 301\n/docs/performance.html /performance/ 301\n')

    # sitemap + llms.txt copies in the output only
    sm_path = os.path.join(a.out, 'sitemap.xml')
    if os.path.exists(sm_path):
        sm = re.sub(r'\s*<url>\s*<loc>' + re.escape(SITE) + r'/docs/performance</loc>.*?</url>', '', read(sm_path), flags=re.S)
        add = ''
        for u in built + ['/docs/' + e[0] for e in DOCS_ORDER if e[0] != 'index']:
            if f'<loc>{SITE}{u}</loc>' in sm:
                continue
            f = os.path.join(a.out, u.strip('/'), 'index.html') if u.endswith('/') else os.path.join(a.out, u.strip('/') + '.html')
            # lastmod moves only when the page's own content does (asset cache-busters are not content)
            content = re.sub(r'\?v=[0-9a-f]+', '', read(f))
            if a.production:
                if SITE + u not in build.STATE and SITE + u in kept:
                    build.STATE[SITE + u] = kept[SITE + u]
                lastmod = build.touch(SITE + u, content)
            else:
                lastmod = datetime.date.today().isoformat()
            add += f'  <url>\n    <loc>{SITE}{u}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>\n'
        write(sm_path, sm.replace('</urlset>', add + '</urlset>'))
        if a.production:
            with open(build.STATE_PATH, 'w', encoding='utf-8') as f:
                json.dump(build.STATE, f, indent=1, sort_keys=True)
    for fn in ('llms.txt', 'llms-full.txt'):
        p = os.path.join(a.out, fn)
        if os.path.exists(p):
            write(p, re.sub(r'httpjet\.net/docs/performance(#|\b)', r'httpjet.net/performance/\1', read(p)))

    before, after = (0, 0) if a.no_prune else prune_inline_css(a.out, css)
    report_lengths(lengths)
    print(f'docs/performance pages: inline CSS {before} -> {after} B')
    print('built', len(built), 'site pages', f'+ {len(DOCS_ORDER)} docs pages ({len(rewritten)} rewritten: {", ".join(rewritten) or "none"})',
          '->', a.out, f'(css {len(css)} B inline, site.min.js {len(js)} B)')


if __name__ == '__main__':
    main()
