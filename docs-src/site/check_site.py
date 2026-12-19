#!/usr/bin/env python3
"""Launch gate for a built bundle: nothing that works on the live site may break.

  python3 docs-src/site/check_site.py .wrangler/site [--old BUNDLE ...] [--production]

1. Every URL in the old bundle's sitemap, and every page#heading in its search index, must
   still answer: as a file, through _redirects, or through the moved-section map in site.min.js.
2. Every internal href/src in every HTML page must resolve (pages, #fragments, images, data).
3. With --production: indexing allowed, canonicals on the live host, analytics present, one CSP.
Exit status 1 on any failure.
"""
import argparse, html, json, os, re, sys

ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('--old', action='append', default=[], help='an earlier bundle whose URLs and deep links must survive; repeatable'); ap.add_argument('--production', action='store_true')
a = ap.parse_args()
OUT, SITE, bad = os.path.abspath(a.out), 'https://httpjet.net', []
INSTALLER = 'https://github.com/faratech/httpjet/releases/latest/download/install.sh'
installer_rules = []
rd = {}
for line in open(os.path.join(OUT, '_redirects'), encoding='utf-8'):
    p = line.split()
    if p and p[0] == '/install.sh':
        installer_rules.append(p)
    if len(p) >= 2 and not p[0].startswith('#'):
        rd[p[0]] = p[1]
sm = open(os.path.join(OUT, 'site.min.js'), encoding='utf-8').read()
moved = json.loads(re.search(r'window\.__hjAnchors=(\{.*?\});\n', sm).group(1))


def resolve(path, hops=0):
    """-> file path of the page/asset a URL path serves, or None."""
    path = path.split('?')[0]
    if path in rd and hops < 5:
        return resolve(rd[path].split('#')[0], hops + 1)
    f = os.path.join(OUT, path.lstrip('/'))
    for c in (f, f + '.html', os.path.join(f, 'index.html')):
        if os.path.isfile(c):
            return c
    return None


_ids = {}
def ids(f):
    if f not in _ids:
        _ids[f] = set(re.findall(r'\sid="([^"]+)"', open(f, encoding='utf-8', errors='replace').read()))
    return _ids[f]


def has_anchor(path, frag):
    f = resolve(path)
    if f and frag in ids(f):
        return True
    key = path[:-5] if path.endswith('.html') else path
    for k in (key, rd.get(path, '').split('#')[0]):
        t = moved.get(k, {}).get(frag)
        if t and resolve(t) and frag in ids(resolve(t)):
            return True
    return False


for old in map(os.path.abspath, a.old):
    for u in re.findall(r'<loc>([^<]+)</loc>', open(os.path.join(old, 'sitemap.xml'), encoding='utf-8').read()):
        if not resolve(u.replace(SITE, '') or '/'):
            bad.append(f'old sitemap URL is gone: {u}')
    # the old index is a minified JS object literal, not JSON: let node read it
    import subprocess
    idx = json.loads(subprocess.run(['node', '-e', 'global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.DOCS_INDEX))',
                                     os.path.join(old, 'docs', 'assets', 'search-index.min.js')], check=True, capture_output=True, text=True).stdout)
    n = 0
    for pg in idx:
        path = pg['url'] if pg['url'].startswith('/') else '/docs/' + ('' if pg['url'] in ('./', 'index') else pg['url'])
        for h in pg.get('headings', []):
            n += 1
            if not has_anchor(path, h['id']):
                bad.append(f'old deep link is gone: {path}#{h["id"]}')
    print(f'old site: sitemap URLs and {n} deep links checked')

pages = links = 0
for root, _, files in os.walk(OUT):
    for fn in files:
        if not fn.endswith('.html'):
            continue
        f = os.path.join(root, fn)
        src = open(f, encoding='utf-8', errors='replace').read()
        rel = '/' + os.path.relpath(f, OUT).replace(os.sep, '/')
        url = re.sub(r'(?:/index)?\.html$', '', rel) + ('/' if rel.endswith('/index.html') else '')
        if os.path.dirname(rel) == '/docs' and fn == 'index.html':
            url = '/docs/'
        pages += 1
        body = re.sub(r'<(script|style)\b.*?</\1>', '', src, flags=re.S)
        for attr, v in re.findall(r'\s(href|src)="([^"]*)"', body):
            v = html.unescape(v)
            if re.match(r'(?:[a-z][a-z0-9+.-]*:|//)', v) or v == '':
                continue
            links += 1
            path, _, frag = v.partition('#')
            if not path:
                tgt = url
            elif path.startswith('/'):
                tgt = path
            else:
                tgt = os.path.normpath(os.path.join(os.path.dirname(url.rstrip('/') + ('/x' if url.endswith('/') else '')), path)).replace(os.sep, '/')
                if path.endswith('/') or path in ('.', './'):
                    tgt += '/' if not tgt.endswith('/') else ''
            if not resolve(tgt):
                bad.append(f'{url}: broken link {v}')
            elif frag and not has_anchor(tgt, frag) and not frag.startswith(':~'):
                bad.append(f'{url}: no #{frag} on {tgt}')
        if a.production and fn != '404.html' and '<main' in src:
            if re.search(r'<meta name="robots" content="[^"]*noindex', src):
                bad.append(f'{url}: noindex in a production build')
            m = re.search(r'<link rel="canonical" href="([^"]+)"', src)
            if not m or not m.group(1).startswith(SITE):
                bad.append(f'{url}: canonical missing or not on {SITE}')
            if 'googletagmanager.com/gtag' not in src:
                bad.append(f'{url}: analytics snippet missing')
print(f'{pages} pages, {links} internal links checked')

if a.production:
    # GitHub promotes the signed installer with each release. Keep the website
    # on that moving URL and never ship a second copy of the script.
    if installer_rules != [['/install.sh', INSTALLER, '302']]:
        bad.append('/install.sh must redirect once with 302 to ' + INSTALLER)
    if os.path.lexists(os.path.join(OUT, 'install.sh')):
        bad.append('remove the bundled install.sh and use the release redirect')
    hd = open(os.path.join(OUT, '_headers'), encoding='utf-8').read()
    csp_h = re.search(r'Content-Security-Policy:\s*(.+)', hd)
    metas = set(re.findall(r'http-equiv="Content-Security-Policy" content="([^"]+)"', ''.join(
        open(os.path.join(r, f), encoding='utf-8', errors='replace').read() for r, _, fs in os.walk(OUT) for f in fs if f.endswith('.html'))))
    # frame-ancestors cannot be set from <meta>; "x-src 'self'" only restates the default-src 'self' fallback
    norm = lambda c: sorted(d.strip() for d in html.unescape(c).split(';') if d.strip() and not d.strip().startswith('frame-ancestors')
                            and not re.fullmatch(r"(?!default-src)[a-z-]+-src 'self'", d.strip()))
    if len({tuple(norm(m)) for m in metas}) != 1:
        bad.append(f'{len(metas)} different CSP <meta> policies across pages')
    elif csp_h and norm(csp_h.group(1)) != norm(next(iter(metas))):
        bad.append('CSP in _headers differs from the page <meta>')
    smx = open(os.path.join(OUT, 'sitemap.xml'), encoding='utf-8').read()
    for u in re.findall(r'<loc>([^<]+)</loc>', smx):
        if not resolve(u.replace(SITE, '') or '/'):
            bad.append(f'sitemap lists a URL that does not exist: {u}')
    print('production settings checked;', smx.count('<loc>'), 'sitemap URLs')

for b in sorted(set(bad)):
    print('FAIL', b)
print('OK' if not bad else f'{len(set(bad))} failures')
sys.exit(1 if bad else 0)
