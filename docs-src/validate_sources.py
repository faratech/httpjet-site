"""Check documentation inputs before rendering the public site."""
import csv
import html
import math
from pathlib import Path
import re
from statistics import median


def validate_pages(source, slugs, charts):
    pages = source / "pages"
    if {p.stem for p in pages.glob("*.html")} != set(slugs):
        raise ValueError("Documentation pages and navigation are out of sync")
    diagrams = set()
    for slug in slugs:
        markup = (pages / f"{slug}.html").read_text()
        names = re.findall(r"<!--diagram:([\w-]+)\|[^\n]+?-->", markup)
        if len(names) != markup.count("<!--diagram:") or len(names) != len(set(names)):
            raise ValueError(f"Malformed or duplicated diagram reference in {slug}")
        diagrams.update(names)
        for name in re.findall(r"<!--chart:([\w-]+)-->", markup):
            if name not in charts:
                raise ValueError(f"Unknown chart {name} in {slug}")
    for directory, suffix in (("diagrams", "mmd"), ("rendered", "svg")):
        files = {p.stem for p in (source / directory).glob(f"*.{suffix}")}
        if files != diagrams:
            raise ValueError(f"{directory}: unreferenced {files - diagrams}, missing {diagrams - files}")


def validate_cli(source):
    serve_help = (source / "serve-help.txt").read_text()
    documented = {}
    for group, flag, default in re.findall(
        r'<tr data-group="([^"]+)"><th class="wrap">(--[\w-]+).*?</th><td class="def">(.*?)</td>',
        (source / "pages/cli.html").read_text(),
    ):
        if flag in documented:
            raise ValueError(f"Duplicate CLI row: {flag}")
        documented[flag] = (group, html.unescape(re.sub(r"<[^>]+>", "", default)).strip())
    options = re.split(r"^      (--[\w-]+)(?=[\s,])", serve_help, flags=re.M)
    shipped = dict(zip(options[1::2], options[2::2], strict=True))
    extra = {f for f, (g, _) in documented.items() if f not in shipped and g not in {"acme", "ocsp"}}
    if missing := set(shipped) - set(documented) - {"--help"}:
        raise ValueError(f"Missing CLI rows: {sorted(missing)}")
    if extra:
        raise ValueError(f"Unexpected CLI rows: {sorted(extra)}")
    for flag in set(shipped) & set(documented):
        match = re.search(r"\[default: ([^\]]*)\]", shipped[flag])
        if match:
            expected = "(empty)" if match[1] == '""' else match[1]
            if documented[flag][1] != expected:
                raise ValueError(f"{flag}: expected {expected!r}, found {documented[flag][1]!r}")


WORKLOADS = {
    "H2 empty body": "empty-h2",
    "H2 static 1 KiB": "static-h2",
    "H2 static 64 KiB": "big-h2",
    "H2 heavy .htaccess": "heavy-h2",
    "H2 page-cache hit": "cache-h2",
    "H2 cookied cache": "cache-cookie-h2",
    "H1 static 1 KiB": "static-h1",
    "H1 heavy .htaccess": "heavy-h1",
    "H1 PHP/LSAPI": "php-h1",
    "H2 PHP/LSAPI": "php-h2",
    "H1 static 1 KiB (wrk)": "wrk-h1",
    "H3 empty body": "empty-h3",
    "H3 static 1 KiB": "static-h3",
    "H3 heavy .htaccess": "heavy-h3",
    "H3 page-cache hit": "cache-h3",
    "H3 cookied cache": "cache-cookie-h3",
    "H3 PHP/LSAPI": "php-h3",
    "H3 static 64 KiB": "big-h3",
}


def release_samples(assets, protocol, stamp, versions):
    """Require complete, successful rounds and recompute the published medians."""
    def read(name):
        with (assets / name).open(newline="") as handle:
            return list(csv.DictReader(handle, delimiter="\t"))

    rounds = read(f"release-matched-{protocol}-rounds-{stamp}.tsv")
    summary = read(f"release-matched-{protocol}-{stamp}.tsv")
    suffixes = ("-h1", "-h2") if protocol == "h12" else ("-h3",)
    expected = {(version, case) for version in versions for case in WORKLOADS.values()
                if case.endswith(suffixes) and case != "wrk-h1"}
    entries = {(r["version"], r["workload"]): r for r in summary}
    if set(entries) != expected or len(summary) != len(expected):
        raise ValueError(f"{stamp} {protocol} has missing or duplicate summaries")
    samples = {key: {} for key in entries}
    for row in rounds:
        key = row["version"], row["workload"]
        turn = int(row["round"])
        if key not in samples or turn in samples[key] or not 1 <= turn <= 10:
            raise ValueError(f"{stamp} unexpected trial {key} in round {turn}")
        if int(row["failed"]) or int(row["successful_requests"]) != int(entries[key]["requests_per_round"]):
            raise ValueError(f"{stamp} incomplete trial {key} in round {turn}")
        values = [float(row[m]) for m in ("rps", "p50_ms", "p99_ms")]
        if not all(math.isfinite(v) and v > 0 for v in values) or values[1] > values[2]:
            raise ValueError(f"{stamp} invalid timings for {key}")
        samples[key][turn] = values
    for key, trials in samples.items():
        entry = entries[key]
        if len(trials) != int(entry["rounds"]) or len(trials) != 10 or int(entry["requests_per_round"]) <= 0:
            raise ValueError(f"{stamp} missing rounds for {key}")
        for i, metric in enumerate(("median_rps", "median_p50_ms", "median_p99_ms")):
            observed = median(values[i] for values in trials.values())
            if not math.isclose(observed, float(entry[metric]), rel_tol=0, abs_tol=0.000001):
                raise ValueError(f"{stamp} {key} disagrees with the rounds for {metric}")
    return samples


def validate_benchmarks(assets, charts):
    sweeps = {}
    extended = {}
    for day in (21, 22, 23):
        with (assets / f"release-sweep-2026-11-{day}.tsv").open(newline="") as f:
            sweeps[day] = list(csv.DictReader(f, delimiter="\t"))
        filename = "lab-threeway" if day == 21 else "lab-extended"
        with (assets / f"{filename}-2026-11-{day}.tsv").open(newline="") as f:
            extended[day] = list(csv.DictReader(f, delimiter="\t"))
    with (assets / "release-matched-2026-11-26.tsv").open(newline="") as f:
        matched_26 = list(csv.DictReader(f, delimiter="\t"))
    with (assets / "release-matched-2026-11-27.tsv").open(newline="") as f:
        matched_27 = list(csv.DictReader(f, delimiter="\t"))
    with (assets / "release-matched-h3-2026-11-27.tsv").open(newline="") as f:
        matched_27_h3 = list(csv.DictReader(f, delimiter="\t"))
    chart_checks = [
        ("v025", ("throughput", "p99", "static-servers")),
        ("v026", ("throughput", "p99", "static-servers")),
        ("v027", ("throughput", "p99", "static-servers")),
        ("v028", ("throughput", "p99", "h3-throughput")),
    ]
    for version, metrics in chart_checks:
        for metric in metrics:
            name = f"{version}-{metric}"
            _, _, unit, series, rows, _ = charts[name]
            expected_unit = "ms" if metric == "p99" else "k req/s"
            if unit != expected_unit:
                raise ValueError(f"{name}: expected unit {expected_unit}")
            for label, values in rows:
                for entry, value in zip(series, values, strict=True):
                    workload = WORKLOADS[label]
                    if entry.endswith(" · Nov 27 Matched"):
                        server = "v" + entry.split(" · ")[0]
                        field, divisor = ("median_p99_ms", 1) if metric == "p99" else ("median_rps", 1000)
                        samples = [float(r[field]) / divisor for r in matched_27
                                   if r["version"] == server and r["workload"] == workload]
                        expected_count = 1
                    elif entry.endswith(" · H3 Matched"):
                        server = "v" + entry.split(" · ")[0]
                        field, divisor = ("median_p99_ms", 1) if metric == "p99" else ("median_rps", 1000)
                        samples = [float(r[field]) / divisor for r in matched_27_h3
                                   if r["version"] == server and r["workload"] == workload]
                        expected_count = 1
                    elif entry.endswith(" · Matched"):
                        server = "v" + entry.split(" · ")[0]
                        field, divisor = ("median_p99_ms", 1) if metric == "p99" else ("median_rps", 1000)
                        samples = [float(r[field]) / divisor for r in matched_26
                                   if r["version"] == server and r["workload"] == workload]
                        expected_count = 1
                    else:
                        server, date = entry.split(" · Nov ")
                        day = int(date)
                        server = server if server == "nginx" else "v" + server
                        if metric == "static-servers":
                            samples = [float(r["median_rps"]) / 1000 for r in extended[day]
                                       if r["server"] == server and r["workload"] == workload]
                            expected_count = 1
                        else:
                            field, divisor = ("p99_ms", 1) if metric == "p99" else ("rps", 1000)
                            samples = [float(r[field]) / divisor for r in sweeps[day]
                                       if r["version"] == server and r["workload"] == workload]
                            expected_count = 3
                    tolerance = 0.00051 if metric == "p99" else 0.0501
                    if len(samples) != expected_count or abs(median(samples) - value) > tolerance:
                        raise ValueError(f"{name}: {entry} / {label} = {value}; receipts: {samples}")

    # The interactive view uses the same receipts, grouped by release
    # and workload. Require every series point so deleting data also fails.
    curve_workloads = {
        "c-rewrite": {"h1": "heavy-h1", "h2": "heavy-h2"},
        "c-static": {"h1": "static-h1", "h2": "static-h2"},
        "c-php": {"php": "php-h1", "cache": "cache-h2"},
    }
    samples_by_run = {}
    for run in sweeps.values():
        for row in run:
            key = (row["version"], row["workload"])
            samples_by_run.setdefault(key, []).append(float(row["rps"]) / 1000)
    for row in matched_26:
        if row["version"] == "v0.2.7":
            key = (row["version"], row["workload"])
            samples_by_run[key] = [float(row["median_rps"]) / 1000] * 3
    # 0.2.9 is a separate reconstructed run. Its uncookied cache value
    # comes from the eight non-calibration paired measurements.
    with (assets / "release-matched-h12-2026-11-30.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "v0.2.9":
                samples_by_run[(row["version"], row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    with (assets / "release-029-cache-h2-2026-11-30.tsv").open(newline="") as f:
        cache = list(csv.DictReader(f, delimiter="\t"))
    if len(cache) != 8 or any(r["version"] != "v0.2.9" or r["workload"] != "cache-h2" for r in cache):
        raise ValueError("0.2.9 cache-curve receipt is incomplete")
    samples_by_run[("v0.2.9", "cache-h2")] = [median(float(r["rps"]) for r in cache) / 1000] * 3
    with (assets / "release-matched-h12-2026-12-02.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "v0.3.0":
                samples_by_run[(row["version"], row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    with (assets / "release-matched-h12-2026-12-02-031.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "v0.3.1-2":
                samples_by_run[(row["version"], row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    with (assets / "release-matched-h12-2026-12-03-032.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "v0.3.2":
                samples_by_run[(row["version"], row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    with (assets / "release-matched-h12-2026-12-07-b03a6b33.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "b03a6b33":
                samples_by_run[("v0.3.3", row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    with (assets / "release-matched-h12-2026-12-08-v0.3.4.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["version"] == "0.3.4":
                samples_by_run[("v0.3.4", row["workload"])] = [float(row["median_rps"]) / 1000] * 3
    for protocol in ("h12", "h3"):
        series = release_samples(assets, protocol, "2026-12-13-v0.3.5", ("0.3.4", "0.3.5"))
        for (version, workload), rounds in series.items():
            if version == "0.3.5":
                samples_by_run[("v" + version, workload)] = [v[0] / 1000 for v in rounds.values()]
    for protocol in ("h12", "h3"):
        series = release_samples(assets, protocol, "2026-12-19-v0.3.6", ("0.3.5", "0.3.6"))
        for (version, workload), rounds in series.items():
            if version == "0.3.6":
                samples_by_run[("v" + version, workload)] = [v[0] / 1000 for v in rounds.values()]
    for protocol in ("h12", "h3"):
        series = release_samples(assets, protocol, "2026-12-23-v0.3.7-5", ("0.3.6", "0.3.7-5"))
        for (version, workload), rounds in series.items():
            if version == "0.3.7-5":
                samples_by_run[("v" + version, workload)] = [v[0] / 1000 for v in rounds.values()]
    script = (assets / "docs.js").read_text()
    start = script.index("var CURVES = [")
    end = script.index("var curCurve =", start)
    curves = dict(re.findall(r'id: "(c-[\w-]+)".*?pts: \[(.*?)\]', script[start:end], re.S))
    if curves.keys() != curve_workloads.keys():
        raise ValueError("Release curve inventory differs from the receipt mapping")
    for name, workloads in curve_workloads.items():
        seen = set()
        for point in re.findall(r"\{([^{}]+)\}", curves[name]):
            version = re.search(r'"?tag"?\s*:\s*"([^"]+)"', point)[1]
            if version in seen:
                raise ValueError(f"{name}: duplicate point for {version}")
            seen.add(version)
            for key, workload in workloads.items():
                value = float(re.search(rf'"?{key}"?\s*:\s*([\d.]+)', point)[1])
                samples = samples_by_run.get((version, workload), [])
                if len(samples) != (10 if version in ("v0.3.5", "v0.3.6", "v0.3.7-5") else 3) or abs(median(samples) - value) > 0.0501:
                    raise ValueError(f"{name}: {version} / {workload} = {value}; receipts: {samples}")
        expected = {version for version, workload in samples_by_run if workload in workloads.values()}
        if seen != expected:
            raise ValueError(f"{name}: unexpected releases {seen - expected}, missing {expected - seen}")


# Row of a three-way receipt (protocol, vhost, file) behind each bar of a
# `vXYZ-loopback-servers` chart. docs-src/update_threeway.py writes the chart from these.
THREEWAY_ROWS = {
    "Heavy .htaccess H2 (c=100)": ("h2", "windowsforum.com", "robots.txt"),
    "Static 1 KiB H2 (c=50)": ("h2", "mcp.windowsforum.com", "1k.bin"),
    "Static 1 KiB H1 (c=50)": ("h1", "mcp.windowsforum.com", "1k.bin"),
    "Static 64 KiB H2 (c=50)": ("h2", "mcp.windowsforum.com", "64k.bin"),
    "Static 64 KiB H1 (c=50)": ("h1", "mcp.windowsforum.com", "64k.bin"),
}
THREEWAY_SERVERS = ("httpjet", "nginx", "openlitespeed")


def validate_threeway(assets, charts):
    """A three-server chart must equal a receipt: the sprint medians of a
    threeway-v<version>-*.json written by scripts/bench-official.sh in the server
    repository. A chart for a version with no receipt predates them and is skipped."""
    import json

    for name, chart in charts.items():
        match = re.fullmatch(r"v(\d)(\d)(\d+)-loopback-servers", name)
        if not match:
            continue
        version = ".".join(match.groups())
        receipts = sorted(assets.glob(f"threeway-v{version}-*.json"))
        if not receipts:
            continue
        _, _, unit, series, rows, _ = chart
        if unit != "k req/s" or len(series) != len(THREEWAY_SERVERS):
            raise ValueError(f"{name}: expected httpjet, nginx and OpenLiteSpeed in k req/s")
        problems = []
        for receipt in receipts:
            summary = json.loads(receipt.read_text())
            medians = {}
            for row in summary["rows"]:
                if row["shape"] != "sprint" or row["keepalive"] == "0":
                    continue
                key = (row["protocol"], row["vhost"], row["path"].rsplit("/", 1)[-1])
                medians[key] = {
                    server: measured.get("rps_median") for server, measured in row["servers"].items()
                }
            problem = None
            for label, values in rows:
                expected = medians.get(THREEWAY_ROWS.get(label))
                if expected is None:
                    problem = f"{label}: no such row in {receipt.name}"
                    break
                for server, value in zip(THREEWAY_SERVERS, values, strict=True):
                    want = expected.get(server)
                    if (value is None) != (want is None) or (
                        value is not None and abs(want / 1000 - value) > 0.0501
                    ):
                        problem = f"{label} / {server} = {value}; {receipt.name} has {want}"
                        break
                if problem:
                    break
            if problem is None:
                break
            problems.append(problem)
        else:
            raise ValueError(f"{name} matches no receipt: " + "; ".join(problems))

