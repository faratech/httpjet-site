#!/usr/bin/env python3
"""Compare a rewritten docs page with its current source so nothing technical is lost.

  python3 docs-src/site/check_rewrite.py quickstart [page-cache ...]

For each page it lists anything present in docs-src/pages/<slug>.html but missing from
docs-src/site/docs/<slug>.html: heading ids (inbound links and search depend on them),
inline-code tokens (flags, paths, directives), numbers, link targets, widget ids, diagram
and chart markers. A missing item is a defect unless it was dropped on purpose; additions
are listed for review. Exit status 1 if anything is missing.
"""
import html, json, re, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, '..', 'pages')
NEW = os.path.join(HERE, 'docs')


def text(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s))


def facts(src):
    ids = set(re.findall(r'\sid="([^"]+)"', src))
    codes = set()
    for c in re.findall(r'<code>(.*?)</code>', src, flags=re.S):
        codes.add(' '.join(text(c).split()))
    # inside multi-line code blocks, take each non-comment line as a token
    for block in re.findall(r'<pre><code>(.*?)</code></pre>', src, flags=re.S):
        for line in text(block).splitlines():
            line = line.split('#')[0].strip() if not line.strip().startswith('curl') else line.strip()
            if line:
                codes.add(' '.join(line.split()))
    plain = text(re.sub(r'<pre>.*?</pre>', ' ', src, flags=re.S))
    nums = set(re.findall(r'(?<![\w.])\d[\d,.]*(?:\s?(?:%|ms|s|KiB|MiB|GiB|B|k|×))?', plain))
    nums = {n.rstrip('.,') for n in nums}
    links = set(re.findall(r'href="([^"]+)"', src))
    marks = set(re.findall(r'<!--(?:diagram|chart):([^|>]+)', src))
    return {'ids': ids, 'code': codes, 'numbers': nums, 'links': links, 'markers': marks}


def main(slugs):
    pj = os.path.join(NEW, 'pages.json')
    extra = json.load(open(pj, encoding='utf-8')) if os.path.exists(pj) else {}
    bad = 0
    for slug in slugs:
        parts = [slug] + [k for k, m in extra.items() if m['parent'] == slug]
        old = open(os.path.join(OLD, slug + '.html'), encoding='utf-8').read()
        new = '\n'.join(open(os.path.join(NEW, p + '.html'), encoding='utf-8').read() for p in parts)
        a, b = facts(old), facts(new)
        # links between the split pages are the same section links as before
        norm = lambda ls: {re.sub(r'^(?:' + '|'.join(parts) + r')(?:\.html)?(?=#)', '', l) for l in ls}
        a['links'], b['links'] = norm(a['links']), norm(b['links'])
        print(f'== {slug}' + (f' (now {", ".join(parts)})' if len(parts) > 1 else ''))
        for k in a:
            missing = sorted(a[k] - b[k])
            added = sorted(b[k] - a[k])
            if missing:
                bad += len(missing)
                print(f'  MISSING {k} ({len(missing)}):')
                for m in missing:
                    print('    -', m[:140])
            if added and k in ('ids', 'links', 'numbers'):
                print(f'  added {k}: {", ".join(x[:60] for x in added)}')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    pj = os.path.join(NEW, 'pages.json')
    children = set(json.load(open(pj, encoding='utf-8'))) if os.path.exists(pj) else set()
    main(sys.argv[1:] or [f[:-5] for f in sorted(os.listdir(NEW)) if f.endswith('.html') and f[:-5] not in children])
