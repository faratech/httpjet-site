#!/usr/bin/env python3
"""Regenerate the three-server comparison on the site from an official benchmark run.

    python3 docs-src/update_threeway.py /usr/local/httpjet/scripts/bench-results/official-<name>.json
                                        [--ols-rules official-<name>-olsrules.json] [--release X.Y.Z-N]
                                        [--note "..."]

The input is written by scripts/bench-official.sh in the server repository (medians of rotated
rounds; see that script). This rewrites, for the httpjet version the run measured:

  * docs/assets/threeway-<name>*.{json,tsv}        the raw files the pages link to
  * docs-src/pages/performance.html                the block between <!--threeway:X.Y.Z:start-->
                                                   and <!--threeway:X.Y.Z:end--> in that release's
                                                   section (appended to the section when absent)
  * docs-src/build.py CHARTS['vXYZ-loopback-servers']
  * docs-src/site/pages/performance.html           the card between <!--threeway-card:start--> and
                                                   <!--threeway-card:end-->

Nothing here is typed by hand: a number on these three surfaces that is not in the JSON is a
bug. The bold cell in a row is whichever server led it. --ols-rules adds the run made with
OpenLiteSpeed applying the site's .htaccess rules (OLS_ROOT pointing at a copy of the bench
install with rewrite on), which the heavy-vhost rows are otherwise missing. --release names the
package revision the binary was built from, which the binary's own version leaves out.
Then: python3 docs-src/site_build.py, look at /performance/, and scripts/deploy.sh.
"""
import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_sources import THREEWAY_ROWS  # noqa: E402

SITE = Path(__file__).resolve().parent.parent
SERVERS = ("httpjet", "nginx", "openlitespeed")
LIGHT, HEAVY = "mcp.windowsforum.com", "windowsforum.com"

# (protocol, vhost, path suffix, keepalive is cold) -> label, in table order
ROWS = [
    (("h2", LIGHT, "1k.bin", False), "Static 1 KiB H2 (<code>c=50</code>)"),
    (("h1", LIGHT, "1k.bin", False), "Static 1 KiB H1 (<code>c=50</code>)"),
    (("h3", LIGHT, "1k.bin", False), "Static 1 KiB H3 (<code>c=50</code>)"),
    (("h2", LIGHT, "64k.bin", False), "Static 64 KiB H2 (<code>c=50</code>)"),
    (("h1", LIGHT, "64k.bin", False), "Static 64 KiB H1 (<code>c=50</code>)"),
    (("h3", LIGHT, "64k.bin", False), "Static 64 KiB H3 (<code>c=50</code>)"),
    (("h2", LIGHT, "robots.txt", False), "Light site <code>/robots.txt</code> H2 (<code>c=100, m=10</code>)"),
    (("h1", LIGHT, "robots.txt", False), "Light site <code>/robots.txt</code> H1 (<code>c=100</code>)"),
    (("h2", HEAVY, "robots.txt", False), "Heavy <code>.htaccess</code> H2 (<code>c=100, m=10</code>)"),
    (("h1", HEAVY, "robots.txt", False), "Heavy <code>.htaccess</code> H1 (<code>c=100</code>)"),
    (("h1", LIGHT, "1k.bin", True), "New TLS connection per request, 1 KiB H1 (<code>c=50</code>)"),
]
SHAPES = (("sprint", "sprint"), ("steady", "warmed"))


def row_key(row):
    return (row["protocol"], row["vhost"], row["path"].rsplit("/", 1)[-1], row["keepalive"] == "0")


def index(summary):
    return {(row["shape"], row_key(row)): row["servers"] for row in summary["rows"]}


def rate(server):
    return server["rps_median"] if server and "rps_median" in server else None


def k(value):
    return f"{value / 1000:.1f}k"


def whole(value):
    return f"{round(value, -2):,.0f}"


def cell(server, lead):
    if not server:
        return "&mdash;"
    if "rps_median" not in server:
        return "not measured" if server.get("status") == "SKIPPED" else "run rejected"
    text = f"{k(server['rps_median'])} req/s"
    if lead:
        text = f"<strong>{text}</strong>"
    digits = 0 if server["rps_median"] >= 10000 else 1
    spread = f"{server['rps_min'] / 1000:.{digits}f}&ndash;{server['rps_max'] / 1000:.{digits}f}k"
    p50 = server.get("p50_ms")
    p50 = "" if p50 is None else f", {p50:.0f} ms p50" if p50 >= 10 else f", {p50:.3f} ms p50"
    return f'{text} <span class="mini">({spread}{p50})</span>'


def versions(summary):
    nginx = re.search(r"[\d.]+", summary["nginx"]).group(0)
    return summary["httpjet"]["version"], nginx


def shown(summary):
    """The release as readers know it: the binary's version, or the package revision given with --release."""
    return summary["httpjet"].get("release") or summary["httpjet"]["version"]


def ticket_note(summary):
    """httpjet's default changed from two TLS 1.3 tickets per handshake to one in 0.3.6."""
    version = tuple(map(int, summary["httpjet"]["version"].split(".")))
    return "one TLS ticket" if version >= (0, 3, 6) else "two TLS tickets"


def agreement(summary, repeat):
    """Largest difference between two runs' medians, per server, over the rows both measured."""
    first, second = index(summary), index(repeat)
    worst, rows = {}, 0
    for key in first:
        if key not in second:
            continue
        rows += 1
        for name in SERVERS:
            a, b = rate(first[key].get(name)), rate(second[key].get(name))
            if a and b:
                worst[name] = max(worst.get(name, 0), abs(b / a - 1))
    return rows, worst


def release_block(summary, rules, assets, date, repeat=None, remarks=()):
    version, nginx = versions(summary)
    table = index(summary)
    rounds = {shape: next((s["rounds"] for (sh, _), servers in table.items() if sh == shape
                           for name, s in servers.items() if name == "httpjet" and s.get("rounds")), 0)
              for shape, _ in SHAPES}
    body = []
    for key, label in ROWS:
        for shape, shape_label in SHAPES:
            servers = table.get((shape, key))
            if not servers:
                continue
            rates = {name: rate(servers.get(name)) for name in SERVERS}
            best = max((value for value in rates.values() if value), default=None)
            mark = "&dagger;" if key[1] == HEAVY else ""
            cells = "".join(
                f"<td>{cell(servers.get(name), rates[name] is not None and rates[name] == best)}"
                f"{mark if name != 'httpjet' and rates[name] else ''}</td>"
                for name in SERVERS
            )
            body.append(f'<tr><th scope="row">{label}</th><td>{shape_label}</td>{cells}</tr>')
    notes = [
        f"The servers rotated order over {rounds['sprint']} short rounds and {rounds['steady']} warmed rounds. "
        "Short runs use fresh TLS 1.3 connections and a fresh httpjet process. Warmed runs measure ten seconds "
        "after two seconds of warm-up. Each cell gives the median, range and median p50. Bold marks the highest rate.",
        "&dagger; On the heavy rows only httpjet reads the <code>.htaccess</code> rules. "
        "nginx serves a plain file and OpenLiteSpeed has rewriting disabled in this run.",
    ]
    if rules:
        with_rules = index(rules)
        parts = []
        for proto in ("h2", "h1"):
            for shape, shape_label in SHAPES:
                servers = with_rules.get((shape, (proto, HEAVY, "robots.txt", False)), {})
                ols, ours = rate(servers.get("openlitespeed")), rate(servers.get("httpjet"))
                if ols and ours:
                    parts.append(f"{proto.upper()} {shape_label} rates were {k(ols)} for OpenLiteSpeed and {k(ours)} for httpjet")
        if parts:
            notes.append(
                "We repeated the heavy test with OpenLiteSpeed rewriting and access logs enabled. "
                + ". ".join(parts) + "."
            )
    if repeat:
        rows, worst = agreement(summary, repeat)
        if rows and worst.get("httpjet") is not None:
            notes.append(
                f"A second run of the sprint rows the same day gave medians within {worst['httpjet']:.0%} for httpjet"
                + (f" and {worst['openlitespeed']:.0%} for OpenLiteSpeed" if "openlitespeed" in worst else "")
                + f" on all {rows} rows; single rounds differ far more."
            )
    notes += [
        "In the main run httpjet and nginx log requests. OpenLiteSpeed does not. "
        f"httpjet issues {ticket_note(summary)} per connection. The others issue none.",
        "The HTTP/3 client uses libcurl. Skipped OpenLiteSpeed measurements have no rate. "
        "The load generator and servers shared one host, so the results depend on local load.",
        *remarks,
    ]
    links = " &middot; ".join(f'<a href="assets/{name}">{label}</a>' for name, label in assets)
    slug = "v" + version.replace(".", "")
    return (
        f'<h3 id="release-{version.replace(".", "-")}-servers">Production-host loopback comparison (<code>v{shown(summary)}</code>, 8 workers, PGO, {date})</h3>\n'
        '<div class="tablewrap"><table><thead><tr><th>Workload</th><th>Shape</th>'
        f"<th>httpjet {shown(summary)}</th><th>nginx {nginx}</th><th>OpenLiteSpeed</th></tr></thead><tbody>\n"
        + "\n".join(body)
        + "\n</tbody></table></div>\n"
        + f"<!--chart:{slug}-loopback-servers-->\n"
        + "".join(f'<p class="mini">{note}</p>\n' for note in notes)
        + f'<p class="mini">{links}</p>'
    )


def chart_entry(summary, date):
    version, nginx = versions(summary)
    table = index(summary)
    # The build checks every bar against the receipt through the same map (validate_threeway).
    picks = [((*key, False), label) for label, key in THREEWAY_ROWS.items()]
    rows, ratios = [], []
    for key, label in picks:
        servers = table.get(("sprint", key), {})
        values = [rate(servers.get(name)) for name in SERVERS]
        if values[0] is None:
            continue
        rows.append((label, [None if value is None else round(value / 1000, 1) for value in values]))
        if values[2]:
            ratios.append(f"{values[0] / values[2]:.2f}x OpenLiteSpeed on {label}")
    rounds = next(s["rounds"] for (shape, _), servers in table.items() if shape == "sprint"
                  for name, s in servers.items() if name == "httpjet" and s.get("rounds"))
    return (
        f"('httpjet {shown(summary)}, nginx and OpenLiteSpeed on one host', "
        f"'{date} · sprint rows · median of {rounds} rotated rounds · 8 workers · PGO · k req/s', 'k req/s',\n"
        f"   ['httpjet {shown(summary)}', 'nginx {nginx}', 'OpenLiteSpeed'],\n"
        f"   {rows!r},\n"
        f"   {('httpjet ' + shown(summary) + ' reached ' + ', '.join(ratios) + '. On the heavy row only httpjet applies the .htaccess rules. Raw files on the release page.')!r})"
    )


def card(summary, rules, date):
    version, nginx = versions(summary)
    table = index(summary)
    key = ("h2", LIGHT, "1k.bin", False)
    sprint, steady = table[("sprint", key)], table.get(("steady", key), {})
    rates = {name: rate(sprint.get(name)) for name in SERVERS}
    names = {"httpjet": f"httpjet {shown(summary)}", "nginx": f"nginx {nginx}", "openlitespeed": "OpenLiteSpeed"}
    order = sorted((name for name in SERVERS if rates[name]), key=lambda name: -rates[name])
    top = rates[order[0]]
    bars = "\n".join(
        '        <div class="bar-row"><div class="lbl">'
        + (f"<b>{names[name]}</b>" if name == "httpjet" else f"<span>{names[name]}</span>")
        + f'<span class="num">{whole(rates[name])} / s</span></div><div class="bar-track"><div class="fill'
        + (" us" if name == "httpjet" else "")
        + f'" style="width:{round(100 * rates[name] / top)}%"></div></div></div>'
        for name in order
    )
    ours = rates["httpjet"]

    def short(name):
        return names[name].split()[0]

    def versus(other):
        ratio = ours / rates[other]
        if ratio >= 1.95:
            return f"about {ratio:.1f} times as many as {short(other)}"
        if ratio >= 1:
            return f"about {round((ratio - 1) * 100)}% more than {short(other)}"
        return f"about {round((1 - ratio) * 100)}% fewer than {short(other)}"

    # A lead smaller than the spread between rounds is not a ranking: say the two are close.
    first, second = order[0], order[1]
    gap = rates[first] / rates[second]
    if gap < 1.10:
        overlap = sprint[first]["rps_min"] < sprint[second]["rps_max"]
        lead = (
            f"{short(first)} and {short(second)} were close. {short(first)} served about "
            f"{round((gap - 1) * 100)}% more" + (" and the ranges overlapped" if overlap else "") + "."
        )
        rest = [name for name in order[2:] if name != "httpjet"]
        if "httpjet" in (first, second) and rest:
            lead += " httpjet served " + " and ".join(versus(other) for other in rest) + "."
    else:
        claims = [versus(other) for other in ("openlitespeed", "nginx") if rates.get(other)]
        lead = f"{short(first)} led this test. httpjet served {' and '.join(claims)}."
    rounds = sprint["httpjet"]["rounds"]
    note = f"Middle result of {rounds} runs of 20,000 requests, servers taking turns."
    warmed = {name: rate(steady.get(name)) for name in SERVERS}
    if all(warmed.values()):
        note += (
            f" Over ten seconds, httpjet served {whole(warmed['httpjet'])} requests/s, "
            f"OpenLiteSpeed {whole(warmed['openlitespeed'])}, nginx {whole(warmed['nginx'])}."
        )
    heavy = table.get(("sprint", ("h2", HEAVY, "robots.txt", False)), {})
    heavy_rates = {name: rate(heavy.get(name)) for name in SERVERS}
    if all(heavy_rates.values()):
        note += (
            f" With heavy <code>.htaccess</code> rules httpjet served {whole(heavy_rates['httpjet'])} requests/s. "
            f"OpenLiteSpeed ({whole(heavy_rates['openlitespeed'])}) and nginx ({whole(heavy_rates['nginx'])}) "
            "skipped those rules here"
        )
        ols = None
        if rules:
            servers = index(rules).get(("sprint", ("h2", HEAVY, "robots.txt", False)), {})
            ols = rate(servers.get("openlitespeed"))
        note += f", and OpenLiteSpeed served {whole(ols)} with them on." if ols else "."
    anchor = "release-" + version.replace(".", "-") + "-servers"
    return (
        '    <div class="pf-card">\n'
        "      <h2>Same small file, three servers</h2>\n"
        "      <p>Each server hands out the same 1 KiB file over HTTP/2 to 50 connections at once. More is better. "
        f"{lead}</p>\n"
        '      <div class="bars">\n' + bars + "\n      </div>\n"
        f'      <p class="pf-note">{note} Shared host, loopback, {date}. '
        f'<a href="#{anchor}">Full table</a> · <a href="/performance/comparisons/">More comparisons</a></p>\n'
        "    </div>"
    )


def replace_between(text, start, end, block, where):
    if start in text and end in text:
        head, rest = text.split(start, 1)
        _, tail = rest.split(end, 1)
        return head + start + "\n" + block + "\n" + end + tail
    sys.exit(f"{where}: markers {start} ... {end} not found")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("official")
    parser.add_argument("--ols-rules")
    parser.add_argument("--repeat", help="a second official run of the same build (the A/A check)")
    parser.add_argument("--date", help="as shown on the page (default: from the run's start time)")
    parser.add_argument("--release", help="package revision to show instead of the binary's version, such as 0.3.7-5")
    parser.add_argument("--note", action="append", default=[], help="a sentence about this run (HTML) to add under the table; repeatable")
    args = parser.parse_args()
    official = Path(args.official)
    summary = json.loads(official.read_text())
    rules = json.loads(Path(args.ols_rules).read_text()) if args.ols_rules else None
    repeat = json.loads(Path(args.repeat).read_text()) if args.repeat else None
    version = summary["httpjet"]["version"]
    if args.release and args.release.split("-")[0] != version:
        sys.exit(f"--release {args.release}: the measured binary says {version}")
    if args.release:
        summary["httpjet"]["release"] = args.release
    if args.date:
        date = args.date
    else:
        import datetime
        started = datetime.datetime.strptime(summary["started_utc"], "%Y-%m-%dT%H:%M:%SZ")
        date = f"{started:%B} {started.day}, {started.year}"

    # raw files
    assets_dir = SITE / "docs" / "assets"
    assets = []
    for source, label in (
        [(official, "summary (JSON)")]
        + ([(Path(args.ols_rules), "OpenLiteSpeed with rules on (JSON)")] if rules else [])
        + ([(Path(args.repeat), "repeat run (JSON)")] if repeat else [])
    ):
        name = "threeway-" + source.name.removeprefix("official-")
        # The published copy says what was measured, not where it sat on the build host.
        public = json.loads(source.read_text())
        public["httpjet"].pop("binary", None)
        if args.release:
            public["httpjet"]["release"] = args.release
        public["openlitespeed_setup"] = (
            "bench install as configured"
            if public.pop("openlitespeed_root", "/opt/ols-bench") == "/opt/ols-bench"
            else "copy of the bench install with rewrite, .htaccess loading and access logs on"
        )
        (assets_dir / name).write_text(json.dumps(public, indent=1) + "\n")
        assets.append((name, label))
    for data, suffix, path in (
        (summary, "", official),
        (rules, " (rules on)", args.ols_rules),
        (repeat, " (repeat run)", args.repeat),
    ):
        if not data:
            continue
        source_dir = Path(path).parent
        for rounds_file in sorted({row["rounds_file"] for row in data["rows"]}):
            name = "threeway-" + rounds_file.removeprefix("compare-")
            shutil.copyfile(source_dir / rounds_file, assets_dir / name)
            mode = rounds_file.removeprefix("compare-").split("-" + data["name"].split("-")[0])[0]
            label = ("/robots.txt rows" if mode.startswith("rewrite") else "static rows") + (
                ", warmed" if "-steady" in mode else ", sprint"
            )
            assets.append((name, f"{html.escape(label)}{suffix} (TSV)"))

    # release section of the docs page
    page = SITE / "docs-src" / "pages" / "performance.html"
    text = page.read_text()
    start, end = f"<!--threeway:{version}:start-->", f"<!--threeway:{version}:end-->"
    block = release_block(summary, rules, assets, date, repeat, args.note)
    if start not in text:
        anchor = f'<h2 id="release-{version.replace(".", "-")}"'
        at = text.find(anchor)
        if at < 0:
            sys.exit(f"{page}: no section {anchor}> for this version; add the release section first")
        close = text.index("</section>", at)
        text = text[:close] + start + "\n" + end + "\n    " + text[close:]
    page.write_text(replace_between(text, start, end, block, page))

    # chart
    build = SITE / "docs-src" / "build.py"
    source = build.read_text()
    chart = f"'v{version.replace('.', '')}-loopback-servers': "
    entry = chart + chart_entry(summary, date) + ","
    at = source.find(chart)
    if at >= 0:
        depth, stop = 0, None
        for offset in range(at + len(chart), len(source)):
            depth += source[offset] == "("
            depth -= source[offset] == ")"
            if depth == 0 and source[offset] == ")":
                stop = offset + 1
                break
        if stop is None or source[stop] != ",":
            sys.exit(f"{build}: could not find the end of {chart}")
        source = source[:at] + entry + source[stop + 1:]
    else:
        marker = "CHARTS = {"
        if marker not in source:
            sys.exit(f"{build}: no CHARTS map")
        source = source.replace(marker, marker + "\n " + entry, 1)
    build.write_text(source)

    # overview card
    overview = SITE / "docs-src" / "site" / "pages" / "performance.html"
    overview.write_text(
        replace_between(
            overview.read_text(), "<!--threeway-card:start-->", "<!--threeway-card:end-->",
            card(summary, rules, date), overview,
        )
    )
    print(f"three-way for httpjet {version} ({summary['name']}) written to {page.name}, build.py and the overview card")
    return 0


if __name__ == "__main__":
    sys.exit(main())
