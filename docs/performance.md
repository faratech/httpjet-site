# Performance — httpjet Documentation

> Measured speed and how it was measured.

- **Canonical URL:** https://httpjet.net/docs/performance
- **Source Repository:** https://github.com/faratech/httpjet

---

# Performance

httpjet is fast — and these docs are strict about *where* the time goes. Every figure names its regime, because a **loopback benchmark** (synthetic, on-box, PGO build) is not the same thing as **production telemetry** (real CDN-fronted traffic). The historical production samples describe one site and traffic mix; they are not a prediction for every deployment.

        1.95M  req/s   0.3.7-5 HTTP/2 empty response, p99 0.192 ms
        548.4k  req/s   0.3.7-5 HTTP/3 empty response, p99 0.867 ms
        1.49M  req/s   0.3.7-5 HTTP/2 cached page with a guest cookie, p99 0.617 ms
        81.3k  req/s   0.3.7-5 HTTP/1.1 PHP over LSAPI, p99 0.775 ms
        40 ×   cache hit vs the same page through PHP
        0.2 %   httpjet's request phases, June 2026 production telemetry
        1.55 IPC   h2 hit path at saturation, June 2026 (hardware counters)
        0.0002 flt   v0.1.5 h2 static minor page faults/req

## Read the regime, not just the number

           loopback benchmark · synthetic, on-box, PGO
           production telemetry · real CF-fronted traffic
           hardware counters · perf at saturation

Loopback removes the external network and CDN, but a test may still include TLS handshakes. It isolates a particular workload for comparison. **No loopback figure here is a production capacity number.** Origin telemetry describes the sampled requests at the server; it does not measure the complete browser-to-edge journey.

## Performance across builds — interactive presentation

The **Release Speed Curve** shows the November 21 sweep and the separate 0.2.5 through 0.3.7-5 runs on November 22–December 23. Dashed segments mark the boundary between runs.

Each run used a dedicated `c4-highmem-8` VM, loopback traffic, four vCPUs per side, the same workloads, and interleaved rounds. Raw medians come from each dated run. The normalized view chains changes measured on the same VM. Select a point to open its build in the explorer.

## Where the time actually goes

> [Benchmark Chart: attribution — Where a production request spends its time (live sample · 2026-08-30 · mean request 9.99 ms)]

        ⎁   Measured
In the historical production samples, LSAPI response time accounted for **86.5–98.8% of measured request wall time**. That interval includes waiting for the backend and is not a measure of PHP CPU time. In the June 2026 telemetry httpjet's own request phases were about **0.2%** — roughly **138 µs per request** (rewrite, cache lookup, compression); a synthetic cache hit costs ~38 µs of CPU including TLS, HTTP/2, rewrite, cache lookup and access logging. The 2026-08-30 sample: mean request 9.99 ms, 8.96 ms of it LSAPI TTFB, rewrite 5.4 µs, cache lookup 3.2 µs; pool acquire p99.9  production telemetry · --telemetry-file + --php-slow-log

These observations point to backend response time and cacheability as useful areas to investigate for that workload. CPU time, elapsed latency, and cache-hit performance are different measurements; one cannot be converted directly into another.

**At the instruction floor.** Saturated h2 hits show **IPC 1.55**, **0.31% branch-miss**, **1.6 L1d misses per 100 instructions**. Instructions per request bottleneck, not locality. Futex (~85% of syscall time) was idle parking, not contention. Box sat ~50% idle at ceiling.

Responses: global **mimalloc**, **on-core fast path** plus memo. October 2026 campaign (`0.0.9`–`0.1.5`): skip double lookup for 404/PHP GETs (−14.5% cookied CPU); memoize `.htaccess` matches (`access_decision_for_request` 13% → 2.7%); `--trusted-proxy-idle-secs 1800` (handshakes −30% x86, −78% ARM); `--page-cache-dict-level` (ARM encode ~50% → 11%); pool buffers via `hj_core::recycle::BODY_BUFS` under `MIMALLOC_PURGE_DELAY=0`.

## Loopback throughput

August 2026 **three-way** (httpjet/OpenLiteSpeed/nginx): dedicated client, 2026-08-27, two interleaved pairs per cell, busy host. Heavy-`.htaccess`: loopback PGO, 2026-08-28. June PGO stays PHP-path reference (commercial-LiteSpeed baseline).

> [Benchmark Chart: h2-static — HTTP/2 static throughput by concurrency (dedicated load-generator client · 2026-08-27 · empty bodies · mean of 2 interleaved pairs · req/s)]

One h2 connection hits ~58k req/s at c=1 alone. Throughput keeps rising with concurrency. It never collapses here. The June collapse past c=50 reflected that build only. HTTP/1.1 empty bodies reach ~202k at c=1000. OpenLiteSpeed reaches ~183k there.

> [Benchmark Chart: heavy-rewrite — Heavy .htaccess static (806-line chain, /robots.txt) (PGO three-way · 2026-08-28 · c=100 · req/s)]

> [Benchmark Chart: memo-ab — Fast-path memo, same binary A/B (forum chain · /robots.txt · c=100 · req/s)]

> [Benchmark Chart: php-h1 — PHP over LSAPI, HTTP/1.1 (loopback · PGO build · 2026-06 · req/s)]

## Release 0.1.10: controlled A/B against 0.1.5

The `0.1.10` release (October 26, 2026) closed the five-round review. It found **23 issues, fixed 22, and closed 1 by decision**. The full workspace suite (3,068 tests) stayed green. Both builds ran back to back here. Each used its production flags. The run covered **16 workloads, 5 blocks, in both run orders**. The report classified **0 of 80 metric rows as worse beyond the test’s noise thresholds**. Some point estimates moved in the unfavorable direction, as shown below. Every figure is a relative A/B change.

| Workload | Throughput | p50 | p99 | CPU / request | RSS |

| Page-cache miss → store | **+16%** | −8% | −9% | **−61%** | −10% |

| Warmer burst (fresh TLS connections) | +1% | −2% | −4% | **−38%** | −8% |

| Open-loop realistic mix (fixed offered rate) | fixed rate | +2% | **−29%** | −17% | – |

| Uncached PHP | +6% | −5% | −6% | −6% | −8% |

| Cookied page-cache serve | +1% | −1% | −3% | −6% | −8% |

| Beacon POST to PHP | +3% | −5% | +4% | −5% | −8% |

| h2 cache hits | +2% | +1% | +20% (noisy metric) | −3% | −8% |

| Static 1 KiB / 64 KiB, heavy `.htaccess`, h1 and h2 | −4% to +1% | −2% to +1% | −2% to +11% | +0.8% to +1.8% (within noise) | −8% to −9% |

| New TLS 1.2 / 1.3 connections | same | same | same | same | −9% |

        ⎁   Honest caveats
Static-file CPU per request is up 1–2%, which is within the measurement noise. The h2 cache-hit p99 row (+20%) is a high-variance metric on a loop that finishes in a couple of milliseconds. The largest page-cache miss and warmer gains come mostly from the egress-at-rest work that shipped in `0.1.7`, which `0.1.5` predates.

Vs `0.1.9` alone, CPU/request: PHP **−4.7%**, beacon **−4.3%**, cookied serves **−4.2%**, h2 hits **−1.8%**. HPACK encode **4.73 µs → 1.34 µs** (Huffman + memo). Cookie `SetEnvIf` **29 µs → 1 µs** (linear lookahead).

Also fixes sandbox 404s: `RestrictSUIDSGID=yes` makes `openat2` return `ENOSYS`. No-follow walk now resolves docroots. Transient unit: `0.1.9` 404, `0.1.10` 200.

## Release 0.1.11: two defaults flipped on

`0.1.11` (November 7, 2026) defaults two optimizations on: `coop` ring (`--uring-ring coop`; `legacy`/`defer` selectable) and response memo for public hits (off: `--no-page-cache-response-memo`; old opt-in still parses). ARM already ran both. x86 ran neither.

Alt-port ABBA, x86, one build, flags on/off, both orders, dominant production shape:

| Workload | Throughput | p50 | p99 | CPU / request | RSS |

| Cookieless H2 page-cache hits | **+27.6%** | **−36%** | **−32%** | **−26.7%** | +~2 MB |

| Cookied page-cache hits | – | – | – | −4.4% | – |

| Static 1 KiB | neutral (within noise) |

        ⎁   Honest caveats
~908k h2 static figure unchanged. aarch64 `coop` alone neutral vs `legacy`. Memo retains cookieless public GETs only, exact freshness/Age/purge fences. Gates pre-flip: 40 memo tests, purge-revocation test, 24 H1/H2 + 4 H3 real-hit arms.

Also removes Beeper/eBPF experiment code. Adopts ARM canary for voidrune. Clears H1/H3 panic-ratchet sites. Packaging fixes (musl, H3 stack, Gentoo `DIGESTS`) change no serving behavior.

Memo alone, instructions/request, frozen non-PGO binary, SINGULARITY loopback, 1 KiB hits, 500k/arm, off/on/on/off:

| Protocol | Memo off (instr/req) | Memo on (instr/req) | Change |

| H1 plaintext | 60,337 | 30,811 | **−48.9%** |

| H1 TLS | 72,720 | 40,561 | **−44.2%** |

| H2 plaintext | 65,975 | 36,621 | **−44.5%** |

| H2 TLS | 72,742 | 41,532 | **−42.9%** |

| H3 | 98,293 | 68,024 | **−30.8%** |

Instructions show less native cache-hit work here. They count user-mode PMU over warmup plus measurement. They show no whole-machine CPU saving. Throughput and tails mixed under compiler load. The shipped claim therefore rests on the x86 ABBA. Source: `docs/pagecache-response-memo-experiment.md` in the source tree.

## 0.3.7-5 (bb621ef3) · HTTP/1.1, HTTP/2 and HTTP/3 (December 23, 2026)

HTTPJet `0.3.7-5` (commit `bb621ef3`) is the first public release of 0.3.7. It closes a security gap: `httpjet.toml` logins and rate limits now also apply to pages reached through an `.htaccess` rewrite. It also gives the serving threads a shorter scheduler slice so that they wait less behind busy PHP workers, and fixes HTTP/2 and HTTP/3 delivery, certificate renewal and `httpjet.toml` checks. These tests did not run PHP beside the other workloads, so they do not measure the slice change on a busy server.

We trained v0.3.6 (`d328e0a0`) and v0.3.7-5 (`bb621ef3`) separately with 84,000 requests each on one `c4-highmem-8` Spot VM (`rustc 1.100.1`). Four vCPUs ran the server and four ran the clients over loopback TLS. We alternated the order of the builds in ten pairs per workload. The 17 workloads completed **53,200,000 requests without errors**. Medians exclude the four same-build control pairs (21,280,000 requests).

Rates are medians across rounds. Arrows show 0.3.6 → 0.3.7-5. Lower latency and CPU time are better. CPU excludes PHP and the client. We call a change clear when it points the same way in at least nine of the ten pairs and is larger than the usual difference between two runs of the same build. This VM was slower than the one from December 19: the same 0.3.6 source reached 1.98M empty HTTP/2 responses per second here and 2.14M there. Compare versions only within one run.

### HTTP/1.1 and HTTP/2 on the Spot VM

Throughput was level with 0.3.6: none of the ten changes is clear. The largest, 64 KiB H2 at +8.55% with p99 down 21.27%, won only 8 of 10 pairs. Tail latency fell clearly on three H2 workloads: empty responses (p99 **−14.89%**), rewrite rules (**−9.32%**) and static 1 KiB files (**−4.44%**), each in 10 of 10 pairs. Server CPU per request rose clearly on six workloads: H1 static +1.04%, H1 rewrite rules +1.23%, H1 PHP +1.40%, H2 static 1 KiB +2.21%, H2 cached page with cookie +2.41% and H2 PHP +2.74%. Median latency rose by about 1 µs for empty and static 1 KiB H2 responses.

| Workload | 0.3.6 req/s | 0.3.7-5 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H2 empty body | 1,982,379 | 1,953,101 | −1.48% | 0.077 → 0.078 | 0.225 → 0.192 | 0.96 → 0.97 |

| H2 static 1 KiB | 1,700,845 | 1,707,182 | +0.37% | 0.089 → 0.090 | 0.248 → 0.237 | 1.18 → 1.20 |

| H2 static 64 KiB | 160,112 | 173,794 | +8.55% | 0.951 → 0.886 | 2.210 → 1.740 | 16.22 → 16.33 |

| H2 rewrite rules | 1,297,711 | 1,299,730 | +0.16% | 0.120 → 0.120 | 0.199 → 0.180 | 0.97 → 0.98 |

| H2 cached page | 1,514,502 | 1,505,292 | −0.61% | 0.288 → 0.285 | 0.587 → 0.622 | 0.68 → 0.69 |

| H2 cached page with cookie | 1,496,438 | 1,493,484 | −0.20% | 0.289 → 0.288 | 0.576 → 0.617 | 0.68 → 0.69 |

| H1 static 1 KiB | 446,733 | 447,300 | +0.13% | 0.208 → 0.208 | 0.395 → 0.364 | 6.19 → 6.26 |

| H1 rewrite rules | 414,569 | 412,993 | −0.38% | 0.225 → 0.225 | 0.360 → 0.380 | 6.28 → 6.36 |

| H1 PHP | 81,687 | 81,308 | −0.46% | 0.457 → 0.466 | 0.773 → 0.775 | 19.64 → 19.92 |

| H2 PHP | 80,666 | 79,597 | −1.33% | 1.540 → 1.565 | 1.910 → 1.945 | 18.55 → 19.05 |

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v037-h12-throughput — H1/H2 median throughput, 0.3.6 vs 0.3.7-5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v037-h12-p99 — H1/H2 median p99 latency, 0.3.6 vs 0.3.7-5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### HTTP/3 on the Spot VM

We used the same Rust Quinn / Hyperium `h3` client as for 0.3.6 (4 threads, 96 connections, 4 streams each, one untimed warm-up request per connection, every body checked). Server CPU per request fell clearly for 64 KiB files (**−3.83%**), empty responses (**−2.56%**) and static 1 KiB files (**−2.32%**), each in 10 of 10 pairs. H3 PHP is the only workload with a clear throughput change: **+1.31%** (9 of 10 pairs) with p50 down 1.99%, but it used 2.33% more CPU. The other H3 changes are not clear.

| Workload | 0.3.6 req/s | 0.3.7-5 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H3 empty body | 541,249 | 548,361 | +1.31% | 0.672 → 0.675 | 0.870 → 0.867 | 4.28 → 4.17 |

| H3 static 1 KiB | 442,801 | 450,550 | +1.75% | 0.814 → 0.811 | 1.102 → 1.088 | 5.94 → 5.80 |

| H3 rewrite rules | 219,836 | 221,246 | +0.64% | 1.699 → 1.700 | 2.122 → 2.043 | 6.38 → 6.27 |

| H3 cached page | 200,325 | 199,213 | −0.56% | 1.874 → 1.881 | 2.247 → 2.269 | 6.83 → 6.74 |

| H3 cached page with cookie | 196,188 | 195,810 | −0.19% | 1.904 → 1.905 | 2.298 → 2.294 | 6.85 → 6.72 |

| H3 PHP | 50,369 | 51,029 | +1.31% | 7.587 → 7.436 | 9.310 → 9.344 | 46.46 → 47.54 |

| H3 static 64 KiB | 47,873 | 47,132 | −1.55% | 7.005 → 6.986 | 15.615 → 15.410 | 80.31 → 77.23 |

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v037-h3-throughput — H3 median throughput, 0.3.6 vs 0.3.7-5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v037-h3-p99 — H3 median p99 latency, 0.3.6 vs 0.3.7-5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### Method and receipts

Each server ran alone with four workers, 16 PHP children, and a RAM page cache. Every timed load followed two seconds of low server CPU (

### Production-host loopback comparison (v0.3.7-5, 8 workers, PGO, December 23, 2026)

| Workload | Shape | httpjet 0.3.7-5 | nginx 1.30.4 | OpenLiteSpeed |

| Static 1 KiB H2 (`c=50`) | sprint | **500.5k req/s** (482–593k, 0.265 ms p50) | 171.3k req/s (154–206k, 2.256 ms p50) | 435.6k req/s (362–474k, 0.471 ms p50) |

| Static 1 KiB H2 (`c=50`) | warmed | **898.7k req/s** (491–929k, 0.269 ms p50) | 304.1k req/s (283–305k, 1.335 ms p50) | 549.1k req/s (512–570k, 0.588 ms p50) |

| Static 1 KiB H1 (`c=50`) | sprint | **228.8k req/s** (197–245k, 0.120 ms p50) | 137.1k req/s (129–163k, 0.265 ms p50) | 216.5k req/s (191–225k, 0.171 ms p50) |

| Static 1 KiB H1 (`c=50`) | warmed | **290.2k req/s** (283–293k, 0.148 ms p50) | 237.9k req/s (202–240k, 0.200 ms p50) | 223.1k req/s (219–234k, 0.181 ms p50) |

| Static 1 KiB H3 (`c=50`) | sprint | **86.9k req/s** (70–96k, 1.773 ms p50) | 76.5k req/s (72–87k, 2.072 ms p50) | not measured |

| Static 64 KiB H2 (`c=50`) | sprint | **104.4k req/s** (93–113k, 1.894 ms p50) | 31.7k req/s (27–35k, 14 ms p50) | 70.1k req/s (63–73k, 4.170 ms p50) |

| Static 64 KiB H2 (`c=50`) | warmed | **131.8k req/s** (132–134k, 1.939 ms p50) | 60.1k req/s (56–71k, 6.118 ms p50) | 79.1k req/s (78–81k, 4.106 ms p50) |

| Static 64 KiB H1 (`c=50`) | sprint | **84.7k req/s** (76–93k, 0.451 ms p50) | 32.2k req/s (27–40k, 1.412 ms p50) | 71.2k req/s (63–74k, 0.568 ms p50) |

| Static 64 KiB H1 (`c=50`) | warmed | **95.2k req/s** (92–97k, 0.460 ms p50) | 63.7k req/s (56–67k, 0.596 ms p50) | 74.7k req/s (73–75k, 0.589 ms p50) |

| Static 64 KiB H3 (`c=50`) | sprint | **22.8k req/s** (21–23k, 7.809 ms p50) | 13.9k req/s (14–14k, 19 ms p50) | not measured |

| Light site `/robots.txt` H2 (`c=100, m=10`) | sprint | **405.2k req/s** (349–487k, 0.531 ms p50) | 157.3k req/s (131–173k, 4.309 ms p50) | 347.1k req/s (315–381k, 0.711 ms p50) |

| Light site `/robots.txt` H2 (`c=100, m=10`) | warmed | **738.9k req/s** (472–905k, 0.622 ms p50) | 287.7k req/s (283–295k, 3.139 ms p50) | 562.7k req/s (562–592k, 1.130 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | sprint | **199.2k req/s** (186–222k, 0.270 ms p50) | 128.7k req/s (112–143k, 0.530 ms p50) | 182.6k req/s (158–197k, 0.353 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | warmed | **260.2k req/s** (257–263k, 0.305 ms p50) | 198.8k req/s (195–258k, 0.383 ms p50) | 220.0k req/s (199–227k, 0.373 ms p50) |

| Heavy `.htaccess` H2 (`c=100, m=10`) | sprint | 343.1k req/s (293–379k, 0.670 ms p50) | 149.2k req/s (137–194k, 4.601 ms p50) † | **347.8k req/s** (285–403k, 0.751 ms p50) † |

| Heavy `.htaccess` H2 (`c=100, m=10`) | warmed | **669.4k req/s** (544–781k, 0.676 ms p50) | 340.6k req/s (289–359k, 2.052 ms p50) † | 535.5k req/s (460–537k, 1.241 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | sprint | **220.0k req/s** (164–232k, 0.310 ms p50) | 117.0k req/s (106–135k, 0.569 ms p50) † | 208.5k req/s (177–231k, 0.285 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | warmed | **249.8k req/s** (203–260k, 0.320 ms p50) | 241.6k req/s (219–257k, 0.420 ms p50) † | 221.3k req/s (218–247k, 0.318 ms p50) † |

| New TLS connection per request, 1 KiB H1 (`c=50`) | sprint | **1.6k req/s** (1.5–1.6k, 31 ms p50) | 1.5k req/s (1.5–1.6k, 32 ms p50) | 1.1k req/s (1.0–1.1k, 47 ms p50) |

> [Benchmark Chart: v037-loopback-servers — httpjet 0.3.7-5, nginx and OpenLiteSpeed on one host (December 23, 2026 · sprint rows · median of 9 rotated rounds · 8 workers · PGO · k req/s)]

The servers rotated order over 9 short rounds and 3 warmed rounds. Short runs use fresh TLS 1.3 connections and a fresh httpjet process. Warmed runs measure ten seconds after two seconds of warm-up. Each cell gives the median, range and median p50. Bold marks the highest rate.

† On the heavy rows only httpjet reads the `.htaccess` rules. nginx serves a plain file and OpenLiteSpeed has rewriting disabled in this run.

We repeated the heavy test with OpenLiteSpeed rewriting and access logs enabled. H2 sprint rates were 176.3k for OpenLiteSpeed and 306.4k for httpjet. H2 warmed rates were 286.6k for OpenLiteSpeed and 750.9k for httpjet. H1 sprint rates were 125.6k for OpenLiteSpeed and 167.6k for httpjet. H1 warmed rates were 170.8k for OpenLiteSpeed and 284.9k for httpjet.

In the main run httpjet and nginx log requests. OpenLiteSpeed does not. httpjet issues one TLS ticket per connection. The others issue none.

The HTTP/3 client uses libcurl. Skipped OpenLiteSpeed measurements have no rate. The load generator and servers shared one host, so the results depend on local load.

Two earlier runs the same day were set aside because of a fault in our test setup: a file watcher on the test host slowed the load generator’s own log. In a controlled test the same httpjet build served 417k and 433k small HTTP/2 files per second with the fault, and 687k and 950k without it. The set-aside results are run 1 (JSON) and run 2 (JSON) .

Do not compare these rates with the 0.3.6 three-server table. That run probably had the same fault, and it used Linux 7.3.9 instead of 7.4.0.

summary (JSON) · OpenLiteSpeed with rules on (JSON) · static rows, warmed (TSV) · static rows, sprint (TSV) · /robots.txt rows, warmed (TSV) · /robots.txt rows, sprint (TSV) · /robots.txt rows, sprint (rules on) (TSV) · /robots.txt rows, warmed (rules on) (TSV)

## 0.3.6 (d328e0a0) · HTTP/1.1, HTTP/2 and HTTP/3 (December 19, 2026)

HTTPJet `0.3.6` (commit `d328e0a0`) ships the 2026-12-13 security review remediation, all 19 Wave 7 bug fixes (`B1`–`B19`), Waves 8–10 transport/H2/H3/cache/LSAPI/proxy optimizations, the on-core LSAPI concurrency fix, and Round-3 performance improvements: vendored `quinn-proto 0.11.19` with an O(1) `SentPacketQueue` and pooled `Send` streams, 64-way sharded on-core H3 response state with lazy expiry tracking, TLS 1.3 `NewSessionTicket` and `close_notify` coalescing with turn-1 `sendmsg`, linear `memcmp` HPACK lookup, single-pass cookie joining with `PublicPageHit` shared H2 headers, and a routed `.htaccess` prefix memo.

We trained v0.3.5 (`f4f9ab8c`) and `0.3.6` (`d328e0a0`) separately with 84,000 requests each on one `c4-highmem-8` Spot VM (`rustc 1.100.1`). Four vCPUs ran the server and four ran the clients over loopback TLS. We alternated the order of the builds in ten pairs per workload. The 17 workloads completed **53,200,000 requests without errors**. Medians exclude the four same-build control pairs (21,280,000 requests).

Rates are medians across rounds. Arrows show 0.3.5 → 0.3.6. Lower latency and CPU time are better. CPU excludes PHP and the client.

### HTTP/1.1 and HTTP/2 on the Spot VM

HTTP/1.1 and HTTP/2 throughput stayed within ~1–2% of `v0.3.5` while tail latencies tightened across cookied cache H2 (**−12.04%** p99, 0.652 → 0.574 ms), 64 KiB H2 (**−7.73%** p99, −4.47% p50, +0.99% RPS), cached page H2 (**−5.04%** p99), and H1 static/rewrite (−3.73% and −3.11% p99). Rewrite-heavy H2 gained +0.98% RPS (7/10 pairs). PHP H1 (−2.24%), cookied cache H2 (−1.26%), and PHP H2 (−1.21%) were slightly slower on throughput.

| Workload | 0.3.5 req/s | 0.3.6 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H2 empty body | 2,133,602 | 2,137,314 | +0.17% | 0.070 → 0.070 | 0.220 → 0.222 | 0.90 → 0.92 |

| H2 static 1 KiB | 1,833,417 | 1,819,908 | −0.74% | 0.083 → 0.084 | 0.246 → 0.248 | 1.17 → 1.19 |

| H2 static 64 KiB | 169,968 | 171,659 | +0.99% | 0.952 → 0.909 | 2.070 → 1.910 | 16.90 → 16.75 |

| H2 rewrite rules | 1,385,412 | 1,399,034 | +0.98% | 0.113 → 0.112 | 0.198 → 0.195 | 0.97 → 0.97 |

| H2 cached page | 1,582,245 | 1,584,621 | +0.15% | 0.268 → 0.266 | 0.625 → 0.593 | 0.70 → 0.70 |

| H2 cached page with cookie | 1,589,910 | 1,569,898 | −1.26% | 0.269 → 0.269 | 0.652 → 0.574 | 0.69 → 0.70 |

| H1 static 1 KiB | 478,573 | 475,541 | −0.63% | 0.192 → 0.193 | 0.375 → 0.361 | 6.03 → 5.99 |

| H1 rewrite rules | 441,828 | 439,453 | −0.54% | 0.209 → 0.210 | 0.370 → 0.358 | 6.22 → 6.13 |

| H1 PHP | 81,023 | 79,208 | −2.24% | 0.464 → 0.471 | 0.818 → 0.820 | 19.96 → 20.50 |

| H2 PHP | 78,683 | 77,731 | −1.21% | 1.580 → 1.600 | 1.940 → 1.985 | 19.55 → 19.66 |

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v036-h12-throughput — H1/H2 median throughput, 0.3.5 vs 0.3.6 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v036-h12-p99 — H1/H2 median p99 latency, 0.3.5 vs 0.3.6 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### HTTP/3 on the Spot VM

Measured with the canonical 4-thread, 96-socket Rust Quinn / Hyperium `h3` client (96 connections, 4 streams each, one warm-up per connection excluded from the timer, all bodies verified). All four core HTTP/3 serving workloads won **10 out of 10** paired rounds with **+5.57% to +11.97%** higher throughput and **−13.70% to −15.25%** lower server CPU per request: static 1 KiB H3 jumped 418,746 → 468,860 req/s (**+11.97%**, p50 −12.40%, p99 −11.27%), rewrite-heavy H3 rose +7.09% (−14.98% CPU), cached page H3 rose +7.03% (−15.25% CPU), and cookied cache H3 rose +5.57% (−14.18% CPU). 64 KiB H3 gained +4.80% RPS with p99 down −14.30%, empty H3 rose +0.94%, and PHP H3 was −1.68%.

| Workload | 0.3.5 req/s | 0.3.6 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H3 empty body | 574,456 | 579,846 | +0.94% | 0.635 → 0.634 | 0.850 → 0.847 | 4.20 → 4.20 |

| H3 static 1 KiB | 418,746 | 468,860 | +11.97% | 0.880 → 0.771 | 1.219 → 1.082 | 6.83 → 5.89 |

| H3 rewrite rules | 213,504 | 228,650 | +7.09% | 1.760 → 1.635 | 2.158 → 2.023 | 7.47 → 6.35 |

| H3 cached page | 194,087 | 207,737 | +7.03% | 1.925 → 1.797 | 2.391 → 2.239 | 7.93 → 6.72 |

| H3 cached page with cookie | 192,290 | 203,010 | +5.57% | 1.956 → 1.832 | 2.427 → 2.300 | 7.92 → 6.79 |

| H3 PHP | 48,869 | 48,046 | −1.68% | 7.815 → 7.938 | 9.520 → 9.697 | 48.66 → 49.47 |

| H3 static 64 KiB | 49,264 | 51,628 | +4.80% | 6.082 → 6.576 | 17.487 → 14.985 | 77.39 → 74.86 |

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v036-h3-throughput — H3 median throughput, 0.3.5 vs 0.3.6 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v036-h3-p99 — H3 median p99 latency, 0.3.5 vs 0.3.6 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### Method and receipts

Each server ran alone with four workers, 16 PHP children, and a RAM page cache. Every timed load followed two seconds of low server CPU (

### Production-host loopback comparison (v0.3.6, 8 workers, PGO, December 19, 2026)

| Workload | Shape | httpjet 0.3.6 | nginx 1.30.4 | OpenLiteSpeed |

| Static 1 KiB H2 (`c=50`) | sprint | **440.0k req/s** (403–519k, 0.352 ms p50) | 148.3k req/s (132–195k, 2.609 ms p50) | 385.4k req/s (368–421k, 0.493 ms p50) |

| Static 1 KiB H2 (`c=50`) | warmed | **581.6k req/s** (567–617k, 0.391 ms p50) | 235.7k req/s (198–278k, 1.567 ms p50) | 429.4k req/s (390–441k, 0.675 ms p50) |

| Static 1 KiB H1 (`c=50`) | sprint | **211.5k req/s** (181–223k, 0.124 ms p50) | 142.3k req/s (122–167k, 0.263 ms p50) | 198.4k req/s (170–207k, 0.190 ms p50) |

| Static 1 KiB H1 (`c=50`) | warmed | **233.1k req/s** (223–238k, 0.149 ms p50) | 176.1k req/s (120–213k, 0.235 ms p50) | 204.7k req/s (132–209k, 0.199 ms p50) |

| Static 1 KiB H3 (`c=50`) | sprint | **86.5k req/s** (79–98k, 1.796 ms p50) | 74.7k req/s (73–88k, 2.038 ms p50) | not measured |

| Static 64 KiB H2 (`c=50`) | sprint | **92.9k req/s** (92–99k, 2.244 ms p50) | 31.6k req/s (25–35k, 15 ms p50) | 65.7k req/s (32–69k, 4.115 ms p50) |

| Static 64 KiB H2 (`c=50`) | warmed | **113.4k req/s** (112–115k, 2.358 ms p50) | 55.3k req/s (51–70k, 6.877 ms p50) | 74.7k req/s (73–76k, 4.158 ms p50) |

| Static 64 KiB H1 (`c=50`) | sprint | **79.3k req/s** (77–88k, 0.437 ms p50) | 29.1k req/s (25–42k, 1.587 ms p50) | 68.7k req/s (57–72k, 0.581 ms p50) |

| Static 64 KiB H1 (`c=50`) | warmed | **86.1k req/s** (82–86k, 0.435 ms p50) | 60.3k req/s (45–62k, 0.623 ms p50) | 72.4k req/s (71–73k, 0.615 ms p50) |

| Static 64 KiB H3 (`c=50`) | sprint | **21.3k req/s** (21–23k, 8.304 ms p50) | 13.5k req/s (13–14k, 19 ms p50) | not measured |

| Light site `/robots.txt` H2 (`c=100, m=10`) | sprint | **352.6k req/s** (292–397k, 0.745 ms p50) | 140.1k req/s (121–169k, 4.603 ms p50) | 311.9k req/s (260–344k, 0.872 ms p50) |

| Light site `/robots.txt` H2 (`c=100, m=10`) | warmed | **620.2k req/s** (556–630k, 0.781 ms p50) | 288.8k req/s (280–307k, 1.955 ms p50) | 456.9k req/s (381–501k, 1.281 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | sprint | 174.6k req/s (160–211k, 0.248 ms p50) | 107.8k req/s (98–133k, 0.672 ms p50) | **176.2k req/s** (164–193k, 0.379 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | warmed | **245.0k req/s** (188–245k, 0.316 ms p50) | 222.8k req/s (108–229k, 0.387 ms p50) | 187.6k req/s (178–203k, 0.416 ms p50) |

| Heavy `.htaccess` H2 (`c=100, m=10`) | sprint | 306.8k req/s (274–335k, 0.887 ms p50) | 148.0k req/s (128–171k, 4.529 ms p50) † | **320.5k req/s** (279–346k, 0.858 ms p50) † |

| Heavy `.htaccess` H2 (`c=100, m=10`) | warmed | **511.0k req/s** (496–573k, 0.950 ms p50) | 279.9k req/s (260–299k, 2.681 ms p50) † | 474.4k req/s (366–533k, 1.146 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | sprint | 167.9k req/s (162–193k, 0.321 ms p50) | 109.2k req/s (100–128k, 0.683 ms p50) † | **193.1k req/s** (163–205k, 0.323 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | warmed | **235.4k req/s** (206–236k, 0.332 ms p50) | 229.4k req/s (224–230k, 0.368 ms p50) † | 208.3k req/s (164–224k, 0.354 ms p50) † |

| New TLS connection per request, 1 KiB H1 (`c=50`) | sprint | 1.5k req/s (1.5–1.5k, 33 ms p50) | **1.5k req/s** (1.4–1.6k, 31 ms p50) | 1.1k req/s (1.0–1.1k, 47 ms p50) |

> [Benchmark Chart: v036-loopback-servers — httpjet 0.3.6, nginx and OpenLiteSpeed on one host (December 19, 2026 · sprint rows · median of 9 rotated rounds · 8 workers · PGO · k req/s)]

The servers rotated order over 9 short rounds and 3 warmed rounds. Short runs use fresh TLS 1.3 connections and a fresh httpjet process. Warmed runs measure ten seconds after two seconds of warm-up. Each cell gives the median, range and median p50. Bold marks the highest rate.

† On the heavy rows only httpjet reads the `.htaccess` rules. nginx serves a plain file and OpenLiteSpeed has rewriting disabled in this run.

We repeated the heavy test with OpenLiteSpeed rewriting and access logs enabled. H2 sprint rates were 205.0k for OpenLiteSpeed and 301.8k for httpjet. H2 warmed rates were 274.5k for OpenLiteSpeed and 567.0k for httpjet. H1 sprint rates were 138.7k for OpenLiteSpeed and 168.0k for httpjet. H1 warmed rates were 172.1k for OpenLiteSpeed and 232.5k for httpjet.

In the main run httpjet and nginx log requests. OpenLiteSpeed does not. httpjet issues one TLS ticket per connection. The others issue none.

The HTTP/3 client uses libcurl. Skipped OpenLiteSpeed measurements have no rate. The load generator and servers shared one host, so the results depend on local load.

Added December 23: a file watcher on the test host probably slowed the load generator in this run, so the rates for small files may be too low for every server.

summary (JSON) · OpenLiteSpeed with rules on (JSON) · static rows, warmed (TSV) · static rows, sprint (TSV) · /robots.txt rows, warmed (TSV) · /robots.txt rows, sprint (TSV) · /robots.txt rows, sprint (rules on) (TSV) · /robots.txt rows, warmed (rules on) (TSV)

## 0.3.5 (f4f9ab8) · HTTP/1.1, HTTP/2 and HTTP/3 (December 13, 2026)

For 64 KiB HTTP/3 responses, p50 fell 5.08% while p99 rose 38.84%. A longer repeat narrowed the p99 increase to 5.11%. The file-backed tests below show how the workload mix affects throughput.

We trained v0.3.4 and v0.3.5 separately with 84,000 requests each on one `c4-highmem-8` Spot VM. Four vCPUs ran the server and four ran the clients over loopback TLS. The portable packages use different compiler settings.

We alternated the order of the builds in ten pairs per workload. The 17 workloads completed **53,200,000 requests without errors**. Medians exclude the four same-build control pairs (21,280,000 requests).

Rates are medians across rounds. Arrows show v0.3.4 → v0.3.5. Lower latency and CPU time are better. p50 is the median. At p99, 99% of requests have finished. CPU excludes PHP and the client.

### HTTP/1.1 and HTTP/2 on the Spot VM

HTTP/2 served 2.20 million empty responses per second, up 1.72%. With a 1 KiB file, HTTP/2 throughput fell 1.63% and p99 fell 4.89%. For a 64 KiB file the median HTTP/2 p99 fell 13.48%, but only five of ten pairs improved. The same-build controls varied by a similar amount.

| Workload | 0.3.4 req/s | 0.3.5 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H2 empty body | 2,160,597 | 2,197,697 | +1.72% | 0.069 → 0.069 | 0.230 → 0.226 | 0.90 → 0.89 |

| H2 static 1 KiB | 1,860,375 | 1,830,095 | −1.63% | 0.082 → 0.082 | 0.245 → 0.234 | 1.15 → 1.12 |

| H2 static 64 KiB | 175,603 | 178,195 | +1.48% | 0.918 → 0.837 | 1.855 → 1.605 | 16.37 → 16.22 |

| H2 rewrite rules | 1,394,434 | 1,402,312 | +0.56% | 0.111 → 0.111 | 0.196 → 0.192 | 0.93 → 0.92 |

| H2 cached page | 1,599,937 | 1,618,036 | +1.13% | 0.265 → 0.267 | 0.584 → 0.594 | 0.67 → 0.66 |

| H2 cached page with cookie | 1,595,490 | 1,612,145 | +1.04% | 0.267 → 0.268 | 0.583 → 0.589 | 0.66 → 0.66 |

| H1 static 1 KiB | 491,724 | 489,204 | −0.51% | 0.188 → 0.189 | 0.361 → 0.379 | 5.93 → 5.94 |

| H1 rewrite rules | 449,495 | 452,351 | +0.64% | 0.205 → 0.205 | 0.369 → 0.348 | 6.11 → 6.05 |

| H1 PHP | 82,312 | 82,733 | +0.51% | 0.449 → 0.455 | 0.828 → 0.797 | 19.49 → 19.59 |

| H2 PHP | 79,876 | 80,664 | +0.99% | 1.565 → 1.550 | 1.905 → 1.900 | 18.95 → 18.94 |

We used `h2load` on fresh connections and checked status counts and byte totals. Separate probes verified bodies and cache hits. The 37 KB cached page was public, including requests with a guest cookie.

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v035-h12-throughput — H1/H2 median throughput, 0.3.4 vs 0.3.5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v035-h12-p99 — H1/H2 median p99 latency, 0.3.4 vs 0.3.5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### HTTP/3 on the Spot VM

The p99 for 64 KiB files rose in eight of ten pairs. PHP p99 rose in all ten. The 1 KiB test changed little.

| Workload | 0.3.4 req/s | 0.3.5 req/s | Change | p50 (ms) | p99 (ms) | CPU ( µs /req) |

| H3 empty body | 591,111 | 594,773 | +0.62% | 0.625 → 0.626 | 0.837 → 0.841 | 4.10 → 4.11 |

| H3 static 1 KiB | 429,676 | 428,279 | −0.33% | 0.863 → 0.864 | 1.135 → 1.124 | 6.57 → 6.59 |

| H3 rewrite rules | 218,634 | 218,859 | +0.10% | 1.722 → 1.725 | 2.115 → 2.117 | 7.18 → 7.21 |

| H3 cached page | 198,989 | 198,217 | −0.39% | 1.886 → 1.892 | 2.309 → 2.332 | 7.66 → 7.69 |

| H3 cached page with cookie | 196,551 | 195,095 | −0.74% | 1.920 → 1.921 | 2.375 → 2.381 | 7.68 → 7.68 |

| H3 PHP | 50,927 | 50,451 | −0.93% | 7.486 → 7.598 | 8.565 → 9.214 | 47.22 → 47.00 |

| H3 static 64 KiB | 51,024 | 51,413 | +0.76% | 6.633 → 6.296 | 11.453 → 15.901 | 75.56 → 76.12 |

Both tags used the same rebuilt Quinn and Hyperium h3 client. The timer started after one warm-up on each of 96 connections with four streams apiece. We verified every response body. CPU includes warm-up and connection handling.

**Longer 64 KiB test.** Increasing the measured requests per build per round from 8,000 to 80,000 reduced the p99 difference from +38.84% to +5.11% (10.195 → 10.716 ms). Eight of ten pairs still had a higher p99. The median absolute difference between identical builds was 7.12%. All 28 repeat measurements (TSV)

Medians (TSV) · All ten pairs (TSV)

> [Benchmark Chart: v035-h3-throughput — H3 median throughput, 0.3.4 vs 0.3.5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

> [Benchmark Chart: v035-h3-p99 — H3 median p99 latency, 0.3.4 vs 0.3.5 (Dedicated c4-highmem-8 Spot VM · 10 interleaved pairs · 4 server and 4 client vCPUs · PGO)]

### Native x86-64 and ARM64 builds

Two origin hosts ran each version on private loopback listeners using one worker, private PHP pools and file-backed caches. Thirteen workloads ran over all three protocols with one or eight requests in flight. The hosts continued serving normal traffic.

| Scope | Requests per build | Throughput | Typical p50 | Typical p99 | CPU/request |

| Both hosts | 2,808,000 | +30.59% | −16.91% | −16.34% | −35.07% |

| x86-64 | 1,404,000 | +23.52% | −17.53% | −18.10% | −35.03% |

| ARM64 | 1,404,000 | +33.45% | −15.82% | −15.01% | −35.08% |

| HTTP/1.1 | 936,000 | +32.99% | −17.53% | −17.03% | −35.84% |

| HTTP/2 | 936,000 | +26.34% | −12.30% | −14.72% | −29.88% |

| HTTP/3 | 936,000 | +32.16% | −20.76% | −19.01% | −37.89% |

Each configuration ran ten pairs of 1,800 requests. Throughput uses summed time. Each latency delta is the median of the paired changes per configuration, then the median across configurations. Resampling whole rounds 5,000 times gave a 95% interval of +29.78% to +31.39% for combined throughput.

Throughput rose 94.4% for a rewritten static file and 88.3% for a 16 KiB range. A small file at a fixed URL gained just 0.5%. The lab above used a RAM cache and more concurrency.

Totals and intervals (TSV) · Native measurements and controls (TSV)

### How to read the differences

The largest rate changes were +1.72% for empty HTTP/2 responses and −1.63% for 1 KiB HTTP/2 files. Median absolute differences between identical builds were 2.64% and 1.99% respectively. Compare tags within this run because VM placement and clients can change.

Each server ran alone with four workers, 16 PHP children and a RAM page cache. Each timed load followed two seconds of low server activity. The downloads include connection counts, streams, build hashes and control runs.

Same-build controls (TSV) · Changes by workload (TSV) · Build and measurement details (JSON) · Filter the raw data

### Production-host loopback comparison (v0.3.5, 8 workers, PGO, December 13, 2026)

| Workload | Shape | httpjet 0.3.5 | nginx 1.30.4 | OpenLiteSpeed |

| Static 1 KiB H2 (`c=50`) | sprint | **412.7k req/s** (278–462k, 0.354 ms p50) | 186.6k req/s (150–232k, 1.880 ms p50) | 392.8k req/s (179–423k, 0.505 ms p50) |

| Static 1 KiB H2 (`c=50`) | warmed | **596.0k req/s** (569–606k, 0.374 ms p50) | 260.3k req/s (243–280k, 1.208 ms p50) | 445.2k req/s (445–456k, 0.672 ms p50) |

| Static 1 KiB H1 (`c=50`) | sprint | 191.5k req/s (132–207k, 0.157 ms p50) | 142.3k req/s (104–176k, 0.264 ms p50) | **200.2k req/s** (88–212k, 0.187 ms p50) |

| Static 1 KiB H1 (`c=50`) | warmed | **251.4k req/s** (251–259k, 0.160 ms p50) | 193.4k req/s (191–223k, 0.146 ms p50) | 187.5k req/s (176–195k, 0.202 ms p50) |

| Static 1 KiB H3 (`c=50`) | sprint | **81.2k req/s** (62–93k, 1.829 ms p50) | 74.9k req/s (61–90k, 2.013 ms p50) | not measured |

| Static 64 KiB H2 (`c=50`) | sprint | **100.5k req/s** (61–121k, 2.178 ms p50) | 35.4k req/s (30–44k, 13 ms p50) | 59.2k req/s (42–68k, 4.447 ms p50) |

| Static 64 KiB H2 (`c=50`) | warmed | **110.9k req/s** (97–115k, 2.289 ms p50) | 56.1k req/s (50–57k, 5.985 ms p50) | 65.7k req/s (63–67k, 4.847 ms p50) |

| Static 64 KiB H1 (`c=50`) | sprint | **81.1k req/s** (52–85k, 0.468 ms p50) | 33.2k req/s (31–41k, 1.347 ms p50) | 70.3k req/s (42–73k, 0.577 ms p50) |

| Static 64 KiB H1 (`c=50`) | warmed | **84.7k req/s** (80–87k, 0.477 ms p50) | 59.2k req/s (50–63k, 0.652 ms p50) | 62.6k req/s (63–63k, 0.676 ms p50) |

| Static 64 KiB H3 (`c=50`) | sprint | **20.6k req/s** (14–23k, 8.593 ms p50) | 13.6k req/s (10–14k, 20 ms p50) | not measured |

| Light site `/robots.txt` H2 (`c=100, m=10`) | sprint | **337.0k req/s** (176–372k, 0.760 ms p50) | 147.2k req/s (131–163k, 4.503 ms p50) | 292.2k req/s (248–343k, 0.899 ms p50) |

| Light site `/robots.txt` H2 (`c=100, m=10`) | warmed | **584.5k req/s** (573–613k, 0.804 ms p50) | 266.9k req/s (220–329k, 1.923 ms p50) | 496.9k req/s (479–519k, 1.097 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | sprint | 170.2k req/s (90–180k, 0.307 ms p50) | 120.5k req/s (106–155k, 0.545 ms p50) | **175.6k req/s** (155–188k, 0.359 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | warmed | **245.4k req/s** (237–268k, 0.329 ms p50) | 232.3k req/s (222–234k, 0.362 ms p50) | 205.1k req/s (160–210k, 0.398 ms p50) |

| Heavy `.htaccess` H2 (`c=100, m=10`) | sprint | 305.9k req/s (265–343k, 0.915 ms p50) | 156.5k req/s (129–168k, 4.303 ms p50) † | **307.0k req/s** (276–340k, 0.865 ms p50) † |

| Heavy `.htaccess` H2 (`c=100, m=10`) | warmed | 491.0k req/s (486–517k, 0.926 ms p50) | 325.4k req/s (306–325k, 1.969 ms p50) † | **524.1k req/s** (520–524k, 1.014 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | sprint | 169.3k req/s (147–179k, 0.333 ms p50) | 123.4k req/s (98–147k, 0.550 ms p50) † | **205.8k req/s** (174–218k, 0.309 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | warmed | 235.3k req/s (204–241k, 0.346 ms p50) | 231.8k req/s (221–235k, 0.413 ms p50) † | **235.6k req/s** (230–250k, 0.340 ms p50) † |

| New TLS connection per request, 1 KiB H1 (`c=50`) | sprint | 1.3k req/s (1.1–1.4k, 38 ms p50) | **1.5k req/s** (1.3–1.6k, 31 ms p50) | 1.1k req/s (1.0–1.1k, 47 ms p50) |

> [Benchmark Chart: v035-loopback-servers — httpjet 0.3.5, nginx and OpenLiteSpeed on one host (December 13, 2026 · sprint rows · median of 9 rotated rounds · 8 workers · PGO · k req/s)]

The servers rotated order over 9 short rounds and 3 warmed rounds. Short runs use fresh TLS 1.3 connections and a fresh httpjet process. Warmed runs measure ten seconds after two seconds of warm-up. Each cell gives the median, range and median p50. Bold marks the highest rate.

† On the heavy rows only httpjet reads the `.htaccess` rules. nginx serves a plain file and OpenLiteSpeed has rewriting disabled in this run.

We repeated the heavy test with OpenLiteSpeed rewriting and access logs enabled. H2 sprint rates were 182.3k for OpenLiteSpeed and 304.5k for httpjet. H2 warmed rates were 218.7k for OpenLiteSpeed and 552.8k for httpjet. H1 sprint rates were 128.3k for OpenLiteSpeed and 177.4k for httpjet. H1 warmed rates were 172.8k for OpenLiteSpeed and 254.1k for httpjet.

In the main run httpjet and nginx log requests. OpenLiteSpeed does not. httpjet issues two TLS tickets per connection. The others issue none.

The HTTP/3 client uses libcurl. Skipped OpenLiteSpeed measurements have no rate. The load generator and servers shared one host, so the results depend on local load.

summary (JSON) · OpenLiteSpeed with rules on (JSON) · static rows, warmed (TSV) · static rows, sprint (TSV) · /robots.txt rows, warmed (TSV) · /robots.txt rows, sprint (TSV) · /robots.txt rows, sprint (rules on) (TSV) · /robots.txt rows, warmed (rules on) (TSV)

## 0.3.4 (a3462fb) · Dedicated lab & 6-leg A–B–B–A PHP/LSAPI (December 8, 2026)

`0.3.4` focuses on **end-to-end PHP/LSAPI throughput and tail latency** alongside multi-core HTTP/3 cBPF steering, H2 multi-frame direct-emit, H1 `write_fixed`, coalesced dynamic-HPACK `Cookie` templates (up to `2048 B`), inline `103 Early Hints` replay, lock-free thread-local `TlsParams` caching, and single-read cold tmpfs page-cache hits. On the PHP/LSAPI path, `0.3.4` adds member-cohort `script_memo`, `cookie_fingerprint` in `FAST_SCRIPT_ROUTE_MEMO`, on-core `3xx`/`4xx` `POST` finalization (`HJ_ONCORE_FINISH`), two-tier query-agnostic route promotion, pre-encoded static CGI env tails, non-blocking unframed buffered LSAPI inline completion (up to `256 KiB`), unsplit `drain_unsplit_tail`, `--php-bin`, and optional `packaging/lsphp/` SAPI/THP patches (`lsapilib-perf.patch` + `opcache-litespeed-hugepages.patch`).

### Dedicated lab · HTTP/1.1 & HTTP/2 (10 interleaved rounds, 48.8M requests, 0 errors)

Ten interleaved rounds on one dedicated GCE `c4-highmem-8` VM (loopback, 4 server vCPUs / 4 load-generator vCPUs, fresh Unified PGO builds comparing `0.3.4` at `a3462fb` against `0.3.3-2` at `0908675b` with the standard lab harness; all **340 runs completed 53,200,000 requests with 0 errors**).

| Workload | 0.3.3-2 (0908675b) req/s | 0.3.4 req/s | Change | 0.3.3-2 p99 (ms) | 0.3.4 p99 (ms) |

| H2 empty body | 1,490,520 | **1,509,725** | **+1.29%** | 0.221 | 0.247 |

| H2 static 1 KiB | 1,313,551 | **1,321,563** | **+0.61%** | 0.297 | 0.300 |

| H2 static 64 KiB | 130,700 | 130,536 | −0.13% | 3.385 | 3.580 |

| H2 heavy .htaccess | 995,511 | **1,002,075** | **+0.66%** | 0.256 | 0.257 |

| H2 page-cache hit | 1,207,572 | 1,206,661 | −0.08% | 0.673 | 0.675 |

| H2 cookied cache | 1,064,560 | **1,068,746** | **+0.39%** | 5.315 | **5.245** (−1.3%) |

| H1 static 1 KiB | 335,172 | **337,700** | **+0.75%** | 0.567 | **0.552** (−2.6%) |

| H1 heavy .htaccess | 322,251 | **324,175** | **+0.60%** | 0.481 | **0.475** (−1.2%) |

| H1 PHP/LSAPI | 63,309 | 61,470 | −2.91% | 1.140 | 1.175 |

| H2 PHP/LSAPI | 60,189 | **60,603** | **+0.69%** | 2.645 | **2.590** (−2.1%) |

> [Benchmark Chart: v034-h12-throughput — H1/H2 median throughput, 0.3.3-2 (0908675b) vs 0.3.4 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v034-h12-p99 — H1/H2 median p99 latency, 0.3.3-2 (0908675b) vs 0.3.4 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H1/H2 results (TSV) · All H1/H2 rounds (TSV)

### Dedicated lab · HTTP/3 (10 interleaved rounds, 4.4M requests, 0 errors)

Native Rust `quinn` + Hyperium `h3` client (96 connections, 4 streams/conn, 4 load threads, full body verification) on the same VM. `0.3.4` jumps **H3 static 64 KiB +71.72% to 32,191 req/s** (p50 **20.068 → 10.745 ms, −46.5%**; p99 **−16.5%**), cuts **H3 PHP/LSAPI p99 −28.5%** (**15.613 → 11.160 ms**, throughput **+1.85%**), and lifts **H3 static 1 KiB +3.61%** (**186,744 req/s**, p99 **−13.0%**).

| Workload | 0.3.3-2 (0908675b) req/s | 0.3.4 req/s | Change | 0.3.3-2 p99 (ms) | 0.3.4 p99 (ms) |

| H3 empty body | 215,895 | 200,501 | −7.13% | 2.124 | 2.136 |

| H3 static 1 KiB | 180,242 | **186,744** | **+3.61%** | 2.619 | **2.279** (−13.0%) |

| H3 heavy .htaccess | 109,975 | 99,655 | −9.38% | 3.921 | 4.329 |

| H3 page-cache hit | 106,885 | 99,931 | −6.51% | 4.077 | 4.367 |

| H3 cookied cache | 105,954 | 98,438 | −7.09% | 4.098 | 4.507 |

| H3 PHP/LSAPI | 38,123 | **38,830** | **+1.85%** | 15.613 | **11.160** (−28.5%) |

| H3 static 64 KiB | 18,746 | **32,191** | **+71.72%** | 26.832 | **22.409** (−16.5%) |

> [Benchmark Chart: v034-h3-throughput — H3 median throughput, 0.3.3-2 (0908675b) vs 0.3.4 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v034-h3-p99 — H3 median p99 latency, 0.3.3-2 (0908675b) vs 0.3.4 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H3 results (TSV) · All H3 rounds (TSV)

### 6-leg interleaved A–B–B–A PHP/LSAPI & unframed inline gains (0 errors)

| Workload | Before req/s | 0.3.4 req/s | Change | p50 Δ | p99 Δ |

| Member PHP H1 (on-core) | 32,523 | **54,318** | **+67.0%** | **−43.1%** | **−42.5%** |

| Member PHP H2 (on-core) | 34,961 | **56,178** | **+60.7%** | **−39.3%** | **−49.3%** |

| Front-controller POST H2 | 41,405 | **57,912** | **+39.9%** | **−29.5%** | **−28.3%** |

| Unframed 80 KiB PHP (inline) | 13,901 | **14,670** | **+5.5%** | **−6.6%** | **−2.6%** (streamed −86.6%) |

| Deferred-`RESP_END` 24 KiB | 18,490 | **18,575** | **+0.5%** | +0.6% | **−13.5%** (2.74 → 2.37 ms) |

> [Benchmark Chart: v034-php-throughput — PHP/LSAPI throughput: before vs 0.3.4 (6-leg interleaved A-B-B-A) (Production-host loopback · Dec 8, 2026 · 0 errors across all 6 legs · k req/s)]

> [Benchmark Chart: v034-php-p99 — PHP/LSAPI p99 latency: before vs 0.3.4 (lower is better) (Production-host loopback · Dec 8, 2026 · 6-leg interleaved A-B-B-A · ms)]

### Production-host loopback comparison (v0.3.4, 8 workers, PGO, December 10, 2026)

| Workload | Shape | httpjet 0.3.4 | nginx 1.30.4 | OpenLiteSpeed |

| Static 1 KiB H2 (`c=50`) | sprint | **449.1k req/s** (418–486k, 0.366 ms p50) | 178.3k req/s (150–207k, 1.904 ms p50) | 415.1k req/s (371–469k, 0.453 ms p50) |

| Static 1 KiB H2 (`c=50`) | warmed | **613.5k req/s** (408–640k, 0.367 ms p50) | 274.3k req/s (242–315k, 0.948 ms p50) | 463.2k req/s (433–559k, 0.619 ms p50) |

| Static 1 KiB H1 (`c=50`) | sprint | **211.2k req/s** (198–222k, 0.139 ms p50) | 169.7k req/s (120–192k, 0.221 ms p50) | 203.5k req/s (163–225k, 0.174 ms p50) |

| Static 1 KiB H1 (`c=50`) | warmed | **279.2k req/s** (275–286k, 0.145 ms p50) | 217.1k req/s (199–253k, 0.182 ms p50) | 185.3k req/s (159–217k, 0.194 ms p50) |

| Static 1 KiB H3 (`c=50`) | sprint | **91.5k req/s** (79–101k, 1.637 ms p50) | 80.6k req/s (74–95k, 1.923 ms p50) | not measured |

| Static 64 KiB H2 (`c=50`) | sprint | **113.2k req/s** (86–147k, 1.991 ms p50) | 36.3k req/s (33–51k, 12 ms p50) | 69.2k req/s (64–73k, 3.972 ms p50) |

| Static 64 KiB H2 (`c=50`) | warmed | **118.6k req/s** (109–124k, 2.149 ms p50) | 66.7k req/s (59–71k, 5.313 ms p50) | 80.4k req/s (76–83k, 3.947 ms p50) |

| Static 64 KiB H1 (`c=50`) | sprint | **89.3k req/s** (68–101k, 0.425 ms p50) | 33.2k req/s (30–39k, 1.392 ms p50) | 74.5k req/s (71–79k, 0.554 ms p50) |

| Static 64 KiB H1 (`c=50`) | warmed | **86.4k req/s** (83–92k, 0.476 ms p50) | 62.0k req/s (60–74k, 0.610 ms p50) | 76.3k req/s (71–78k, 0.581 ms p50) |

| Static 64 KiB H3 (`c=50`) | sprint | **23.6k req/s** (21–26k, 7.707 ms p50) | 14.5k req/s (14–15k, 18 ms p50) | not measured |

| Light site `/robots.txt` H2 (`c=100, m=10`) | sprint | **334.5k req/s** (272–379k, 0.736 ms p50) | 154.2k req/s (124–185k, 4.292 ms p50) | 293.3k req/s (218–306k, 1.082 ms p50) |

| Light site `/robots.txt` H2 (`c=100, m=10`) | warmed | **636.1k req/s** (498–645k, 0.744 ms p50) | 331.6k req/s (329–335k, 1.595 ms p50) | 502.5k req/s (474–540k, 1.073 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | sprint | **175.1k req/s** (161–196k, 0.294 ms p50) | 123.3k req/s (114–142k, 0.580 ms p50) | 167.5k req/s (144–183k, 0.349 ms p50) |

| Light site `/robots.txt` H1 (`c=100`) | warmed | **280.7k req/s** (275–287k, 0.290 ms p50) | 234.9k req/s (230–249k, 0.304 ms p50) | 215.6k req/s (207–218k, 0.373 ms p50) |

| Heavy `.htaccess` H2 (`c=100, m=10`) | sprint | **302.1k req/s** (242–317k, 0.928 ms p50) | 176.3k req/s (143–196k, 3.484 ms p50) † | 285.4k req/s (265–355k, 0.950 ms p50) † |

| Heavy `.htaccess` H2 (`c=100, m=10`) | warmed | 533.4k req/s (525–555k, 0.874 ms p50) | 328.4k req/s (294–359k, 2.101 ms p50) † | **546.0k req/s** (544–585k, 0.952 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | sprint | 178.9k req/s (167–190k, 0.311 ms p50) | 125.5k req/s (107–143k, 0.606 ms p50) † | **186.9k req/s** (156–212k, 0.307 ms p50) † |

| Heavy `.htaccess` H1 (`c=100`) | warmed | 249.7k req/s (247–259k, 0.324 ms p50) | 239.0k req/s (236–246k, 0.309 ms p50) † | **253.5k req/s** (181–263k, 0.322 ms p50) † |

| New TLS connection per request, 1 KiB H1 (`c=50`) | sprint | 1.4k req/s (1.3–1.5k, 37 ms p50) | **1.7k req/s** (1.6–1.7k, 30 ms p50) | 1.1k req/s (1.1–1.1k, 46 ms p50) |

> [Benchmark Chart: v034-loopback-servers — Production-host loopback comparison: httpjet 0.3.4 vs nginx vs OpenLiteSpeed (December 10, 2026 · sprint rows · median of 9 rotated rounds · 8 workers · PGO · k req/s)]

Median of 9 rounds (sprint) or 3 (warmed), the servers taking turns in a different order each round; brackets give the lowest and highest round and the median p50. Sprint: the row's fixed number of requests on fresh TLS 1.3 connections to a freshly started httpjet. Warmed: the same requests for 10 s after 2 s of warm-up. Bold marks the server that led the row.

† On the heavy rows only httpjet applies the site's `.htaccess` rules: nginx cannot, and OpenLiteSpeed's test site has rewrite off, so both serve a plain file.

Heavy rows with rewrite and `.htaccess` loading switched on for OpenLiteSpeed: H2 sprint OpenLiteSpeed 182.6k, httpjet 305.4k; H2 warmed OpenLiteSpeed 298.8k, httpjet 549.6k; H1 sprint OpenLiteSpeed 150.8k, httpjet 187.0k; H1 warmed OpenLiteSpeed 186.6k, httpjet 257.9k.

A second run of the sprint rows the same day gave medians within 6% for httpjet and 6% for OpenLiteSpeed on all 11 rows; single rounds differ far more.

Also not alike: OpenLiteSpeed's test sites write no access log (httpjet and nginx log every request), and httpjet issues two TLS session tickets per new connection (the others none).

HTTP/3 uses a different load tool (libcurl), which could not finish a run against OpenLiteSpeed. One machine, no real network, load generator on the same CPUs: this ranks the servers on this host, not on yours.

Raw files: summary (JSON) · OpenLiteSpeed with rules on (JSON) · repeat run (JSON) · every round: static rows, warmed (TSV) · every round: static rows, sprint (TSV) · every round: /robots.txt rows, warmed (TSV) · every round: /robots.txt rows, sprint (TSV) · every round: /robots.txt rows, sprint (rules on) (TSV) · every round: /robots.txt rows, warmed (rules on) (TSV) · every round: static rows, sprint (repeat run) (TSV) · every round: /robots.txt rows, sprint (repeat run) (TSV)

**Corrected December 10, 2026.** This table first showed one run per server from December 8, in a fixed order with httpjet first (1 KiB H2: httpjet 292.9k, OpenLiteSpeed 422.5k). One run cannot rank servers on a shared host: in the nine rounds above, single runs of that row ranged from 418k to 486k for httpjet and 371k to 469k for OpenLiteSpeed.

### Page-cache hits on the same host (httpjet only)

| Workload | httpjet 0.3.4 |

| Page-cache H2 hit (`/help/cookies/`) | **111.7k req/s** (3.952 ms p50) |

| Page-cache H1 hit (`/help/cookies/`) | **94.0k req/s** (0.646 ms p50) |

One run each on December 8, 2026 (`v034-20261208`). Raw CSVs and interactive charts are published at `/benchmarks/` .

## 0.3.3 (b03a6b33) · Dedicated lab · HTTP/1.1, HTTP/2 & HTTP/3 (December 7, 2026)

Ten interleaved rounds on one dedicated GCE `c4-highmem-8` VM (loopback, 4 server vCPUs / 4 load-generator vCPUs, fresh Unified PGO + fat LTO builds comparing `0.3.3` at `b03a6b33` against the prior `23f87323` checkpoint with the exact December 3 lab harness). All **340 runs completed 53,200,000 requests with 0 errors** (48.8M H1/H2 via `h2load` + 4.4M H3 via native Rust `quinn`+`h3` checking status and full body). `0.3.3` sets **four all-time-high dedicated-lab records** on the same VM — jumping **H2 cookied cache +45.22% to 1,144,008 req/s** (p50 **−31.4%** to **0.354 ms**, p99 **−33.6%** to **3.175 ms**), **H2 PHP/LSAPI +19.55% to 67,207 req/s** (p50 **−16.2%**, p99 **−17.4%** to **2.275 ms**), **H1 PHP/LSAPI +17.63% to 70,787 req/s** (p50 **−15.3%**, sub-millisecond p99 **0.933 ms**, **−17.1%**), and **H3 empty body +6.61% to 220,046 req/s** (p99 **−30.2%** to **2.080 ms**; **H3 static 1 KiB p99 −29.1%** to **2.569 ms**), alongside **H2 heavy `.htaccess` +1.83%** (**1,049,517 req/s**) and **H2 page-cache hit +0.82%** (**1,207,097 req/s**, p99 **−7.7%**) — via dynamic-HPACK `≤ 3 KiB` borrowed-head retention, a 16-shard cache-line-padded `monoio_idle` LSAPI pool with `MSG_DONTWAIT` optimistic reads and zero-alloc stack CGI assembly, a 64-slot 1-second pre-rewrite `FAST_SCRIPT_ROUTE_MEMO`, on-core `fast_memo` `304 Not Modified` / `.htaccess` `301–308` / `404` replay with status-aware `SharedHeaderBlock` HPACK wire replay, synchronous H2 `stage_from_outqueue` (`−1,064 B` connection `Future`), zero-copy borrowed-slice H1 TLS staging, and zero-syscall H3 `reap_completions()` CQ reaping.

### HTTP/1.1 & HTTP/2 (10 interleaved rounds, 48.8M requests, 0 errors)

| Workload | 23f87323 req/s | 0.3.3 (b03a6b33) req/s | Change | 23f87323 p99 (ms) | 0.3.3 p99 (ms) |

| H2 empty body | 1,621,768 | 1,592,615 | −1.80% | 0.274 | **0.273** (−0.4%) |

| H2 static 1 KiB | 1,384,971 | 1,379,784 | −0.37% | 0.304 | **0.294** (−3.3%) |

| H2 static 64 KiB | 134,588 | **134,765** | **+0.13%** | 2.080 | 2.390 |

| H2 heavy .htaccess | 1,030,641 | **1,049,517** | **+1.83%** | 0.237 | 0.237 |

| H2 page-cache hit | 1,197,277 | **1,207,097** | **+0.82%** | 0.954 | **0.881** (−7.7%) |

| H2 cookied cache | 787,790 | **1,144,008** | **+45.22%** | 4.780 | **3.175** (−33.6%) |

| H1 static 1 KiB | 369,272 | **371,409** | **+0.58%** | 0.508 | **0.499** (−1.8%) |

| H1 heavy .htaccess | 339,099 | 338,214 | −0.26% | 0.457 | 0.457 |

| H1 PHP/LSAPI | 60,177 | **70,787** | **+17.63%** | 1.125 | **0.933** (−17.1%) |

| H2 PHP/LSAPI | 56,216 | **67,207** | **+19.55%** | 2.755 | **2.275** (−17.4%) |

> [Benchmark Chart: v033-h12-throughput — H1/H2 median throughput, 23f87323 vs 0.3.3 (b03a6b33) (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

> [Benchmark Chart: v033-h12-p99 — H1/H2 median p99 latency, 23f87323 vs 0.3.3 (b03a6b33) (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

Median H1/H2 results (TSV) · All H1/H2 rounds (TSV)

### HTTP/3 (10 interleaved rounds, 4.4M requests, 0 errors)

Native Rust `quinn` + Hyperium `h3` client (96 connections, 4 streams/conn, 4 load threads, full body verification) on the same VM.

| Workload | 23f87323 req/s | 0.3.3 (b03a6b33) req/s | Change | 23f87323 p99 (ms) | 0.3.3 p99 (ms) |

| H3 empty body | 206,401 | **220,046** | **+6.61%** | 2.982 | **2.080** (−30.2%) |

| H3 static 1 KiB | 183,782 | 183,064 | −0.39% | 3.623 | **2.569** (−29.1%) |

| H3 heavy .htaccess | 93,811 | 89,541 | −4.55% | 27.886 | 29.212 |

| H3 page-cache hit | 99,113 | **99,249** | **+0.14%** | 26.007 | **25.878** (−0.5%) |

| H3 cookied cache | 99,080 | 96,881 | −2.22% | 26.739 | **26.634** (−0.4%) |

| H3 PHP/LSAPI | 40,465 | **40,522** | **+0.14%** | 15.214 | **14.626** (−3.9%) |

| H3 static 64 KiB | 19,154 | 18,731 | −2.21% | 53.684 | 64.815 |

> [Benchmark Chart: v033-h3-throughput — H3 median throughput, 23f87323 vs 0.3.3 (b03a6b33) (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

> [Benchmark Chart: v033-h3-p99 — H3 median p99 latency, 23f87323 vs 0.3.3 (b03a6b33) (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

Median H3 results (TSV) · All H3 rounds (TSV)

### Minor page-fault elimination under MIMALLOC_PURGE_DELAY=0 (production-host perf stat)

> [Benchmark Chart: v033-minor-faults — Minor page faults under MIMALLOC_PURGE_DELAY=0: 0.3.2 vs 0.3.3 (lower is better) (Production-host loopback · Dec 7, 2026 · perf stat -e minor-faults · 8 workers · PGO)]

## 0.3.2 vs 0.2.9 · Dedicated lab · HTTP/1.1, HTTP/2 & HTTP/3 (December 3, 2026)

Ten interleaved rounds on one dedicated GCE `c4-highmem-8` VM (loopback, 4 server vCPUs / 4 load-generator vCPUs, fresh Unified PGO builds for both tags with identical LLVM flags; `0.3.2` at `d2920c37` with `lto = "fat"`). All **340 runs completed 53,200,000 requests with 0 errors** (48.8M H1/H2 via `h2load` + 4.4M H3 via native Rust `quinn`+`h3` checking status and full body). `0.3.2` wins **14 of 17 workloads** over `0.2.9` — delivering all-time-high HTTP/3 throughput (**217,023 req/s** empty H3 **+55.5%**, **186,623 req/s** static 1 KiB H3 **+53.7%**, **144,992 req/s** heavy `.htaccess` H3 **+43.4%**, **121,871 req/s** page-cache H3 **+24.2%**, **114,572 req/s** cookied cache H3 **+86.9%**), **5.79×** faster cookied H2 page-cache hits (**957,806 req/s**, p99 **−89.9%**), all-time-high PHP/LSAPI (**69,198 req/s** H1, **64,876 req/s** H2), and cleaner H2 tails via fat LTO, zero-clone H3 wire borrows, direct synchronous `>4 KiB` H3 memo writes, 64-hit batched H3 accounting, in-place `Date`/`Age` hint refresh, shared H2 `ActiveMemoBatch` body backings, 4 KiB H2 inline bodies, and 15 KiB H1 wire coalescing.

### HTTP/1.1 & HTTP/2 (10 interleaved rounds, 48.8M requests, 0 errors)

| Workload | 0.2.9 req/s | 0.3.2 req/s | Change | 0.2.9 p99 (ms) | 0.3.2 p99 (ms) |

| H2 empty body | 1,757,607 | **1,788,213** | **+1.74%** | 0.142 | **0.132** (−7.0%) |

| H2 static 1 KiB | 1,509,905 | **1,556,574** | **+3.09%** | 0.224 | **0.217** (−3.1%) |

| H2 static 64 KiB | 152,524 | **153,229** | **+0.46%** | 2.050 | 2.070 |

| H2 heavy .htaccess | 1,146,603 | **1,185,052** | **+3.35%** | 0.200 | **0.195** (−2.5%) |

| H2 page-cache hit | 1,318,265 | 1,314,780 | −0.26% | 0.828 | 0.874 |

| H2 cookied cache | 165,479 | **957,806** | **+478.81%** | 10.625 | **1.070** (−89.9%) |

| H1 static 1 KiB | 407,918 | **413,352** | **+1.33%** | 0.467 | **0.462** (−1.1%) |

| H1 heavy .htaccess | 375,915 | **376,702** | **+0.21%** | 0.424 | **0.417** (−1.7%) |

| H1 PHP/LSAPI | 68,244 | **69,198** | **+1.40%** | 1.020 | **1.008** (−1.2%) |

| H2 PHP/LSAPI | 63,092 | **64,876** | **+2.83%** | 2.575 | **2.490** (−3.3%) |

> [Benchmark Chart: v032-h12-throughput — H1/H2 median throughput, 0.2.9 vs 0.3.2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

> [Benchmark Chart: v032-h12-p99 — H1/H2 median p99 latency, 0.2.9 vs 0.3.2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

Median H1/H2 results (TSV) · All H1/H2 rounds (TSV)

### HTTP/3 (10 interleaved rounds, 4.4M requests, 0 errors)

Native Rust `quinn` + Hyperium `h3` client (96 connections, 4 streams/conn, 4 load threads, full body verification) on the same VM.

| Workload | 0.2.9 req/s | 0.3.2 req/s | Change | 0.2.9 p99 (ms) | 0.3.2 p99 (ms) |

| H3 empty body | 139,549 | **217,023** | **+55.52%** | 3.420 | **2.426** (−29.1%) |

| H3 static 1 KiB | 121,439 | **186,623** | **+53.68%** | 4.222 | **2.804** (−33.6%) |

| H3 heavy .htaccess | 101,094 | **144,992** | **+43.42%** | 4.762 | 6.305 |

| H3 page-cache hit | 98,116 | **121,871** | **+24.21%** | 5.178 | 22.432 |

| H3 cookied cache | 61,317 | **114,572** | **+86.85%** | 9.788 | 22.729 |

| H3 PHP/LSAPI | 44,596 | 43,414 | −2.65% | 13.482 | 14.144 |

| H3 static 64 KiB | 11,780 | 11,743 | −0.32% | 39.184 | 50.117 |

> [Benchmark Chart: v032-h3-throughput — H3 median throughput, 0.2.9 vs 0.3.2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

> [Benchmark Chart: v032-h3-p99 — H3 median p99 latency, 0.2.9 vs 0.3.2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO + fat LTO · 0 errors)]

Median H3 results (TSV) · All H3 rounds (TSV)

## 0.3.1-2 vs 0.2.9 · Dedicated lab · HTTP/1.1, HTTP/2 & HTTP/3 (December 2, 2026)

Ten interleaved rounds on one dedicated GCE `c4-highmem-8` VM (loopback, 4 server vCPUs / 4 load-generator vCPUs, fresh Unified PGO builds for both tags with identical LLVM flags). All **340 runs completed 53,200,000 requests with 0 errors** (48.8M H1/H2 via `h2load` + 4.4M H3 via native Rust `quinn`+`h3` checking status and full body). `0.3.1-2` resolves the `0.3.0` H3 PHP/LSAPI regression (offloading H3 scripts via `--fast-early-bridge` while keeping H3 static/cache/memo on-core and H1/H2 LSAPI on-core), enables `IORING_SETUP_SINGLE_ISSUER` with tiered fallback, guards H2 `maintain_rpc` cold, pools H2 64 KiB file chunks and coalesced H3 responses through `BODY_BUFS`, and switches H3 cached QPACK headers to zero-copy `Bytes`.

### HTTP/1.1 & HTTP/2 (10 interleaved rounds, 48.8M requests, 0 errors)

| Workload | 0.2.9 req/s | 0.3.1-2 req/s | Change | 0.2.9 p99 (ms) | 0.3.1-2 p99 (ms) |

| H2 empty body | 1,799,623 | **1,825,442** | **+1.43%** | 0.128 | **0.127** (−0.8%) |

| H2 static 1 KiB | 1,592,906 | **1,601,908** | **+0.57%** | 0.197 | **0.189** (−4.1%) |

| H2 static 64 KiB | 166,781 | 165,192 | −0.95% | 1.830 | 1.955 |

| H2 heavy .htaccess | 1,202,390 | 1,189,837 | −1.04% | 0.186 | 0.196 |

| H2 page-cache hit | 1,441,135 | 1,437,609 | −0.24% | 0.611 | 0.676 |

| H2 cookied cache | 160,482 | **164,758** | **+2.66%** | 10.505 | **10.140** (−3.5%) |

| H1 static 1 KiB | 418,901 | **420,895** | **+0.48%** | 0.439 | 0.446 |

| H1 heavy .htaccess | 387,198 | **392,520** | **+1.37%** | 0.409 | 0.412 |

| H1 PHP/LSAPI | 59,403 | **63,050** | **+6.14%** | 1.210 | **1.110** (−8.3%) |

| H2 PHP/LSAPI | 55,513 | **58,225** | **+4.88%** | 6.945 | **6.480** (−6.7%) |

> [Benchmark Chart: v031-h12-throughput — H1/H2 median throughput, 0.2.9 vs 0.3.1-2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v031-h12-p99 — H1/H2 median p99 latency, 0.2.9 vs 0.3.1-2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H1/H2 results (TSV) · All H1/H2 rounds (TSV)

### HTTP/3 (10 interleaved rounds, 4.4M requests, 0 errors)

Native Rust `quinn` + Hyperium `h3` client (96 connections, 4 streams/conn, 4 load threads, full body verification) on the same VM.

| Workload | 0.2.9 req/s | 0.3.1-2 req/s | Change | 0.2.9 p99 (ms) | 0.3.1-2 p99 (ms) |

| H3 empty body | 153,102 | **153,985** | **+0.58%** | 3.143 | **3.056** (−2.8%) |

| H3 static 1 KiB | 128,869 | 127,999 | −0.68% | 3.787 | 3.815 |

| H3 heavy .htaccess | 110,221 | 108,069 | −1.95% | 4.087 | 4.162 |

| H3 page-cache hit | 107,100 | 106,576 | −0.49% | 4.429 | **4.403** (−0.6%) |

| H3 cookied cache | 67,117 | **68,364** | **+1.86%** | 8.840 | 8.843 |

| H3 PHP/LSAPI | 44,829 | **45,479** | **+1.45%** | 13.575 | **13.283** (−2.2%) |

| H3 static 64 KiB | 13,391 | 13,156 | −1.76% | 43.785 | **41.740** (−4.7%) |

> [Benchmark Chart: v031-h3-throughput — H3 median throughput, 0.2.9 vs 0.3.1-2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v031-h3-p99 — H3 median p99 latency, 0.2.9 vs 0.3.1-2 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H3 results (TSV) · All H3 rounds (TSV)

## 0.3.0 vs 0.2.9 · Dedicated lab · HTTP/1.1, HTTP/2 & HTTP/3 (December 2, 2026)

Ten interleaved rounds on one dedicated GCE `c4-highmem-8` VM (loopback, 4 server vCPUs / 4 load-generator vCPUs, fresh Unified PGO builds for both tags with identical LLVM flags). All **340 runs completed 53,200,000 requests with 0 errors** (48.8M H1/H2 via `h2load` + 4.4M H3 via native Rust `quinn`+`h3` checking status and full body). Compare the two versions within this matched run.

### HTTP/1.1 & HTTP/2 (10 interleaved rounds, 48.8M requests, 0 errors)

| Workload | 0.2.9 req/s | 0.3.0 req/s | Change | 0.2.9 p99 (ms) | 0.3.0 p99 (ms) |

| H2 empty body | 1,661,514 | 1,614,108 | −2.85% | 0.135 | 0.140 |

| H2 static 1 KiB | 1,433,233 | 1,378,868 | −3.79% | 0.232 | 0.272 |

| H2 static 64 KiB | 139,695 | 138,058 | −1.17% | 2.275 | **2.205** |

| H2 heavy .htaccess | 1,072,098 | 1,063,603 | −0.79% | 0.209 | **0.205** |

| H2 page-cache hit | 1,227,664 | 1,207,396 | −1.65% | 0.867 | **0.682** (−21.3%) |

| H2 cookied cache | 154,698 | **158,577** | **+2.51%** | 10.610 | **10.545** |

| H1 static 1 KiB | 366,304 | **373,307** | **+1.91%** | 0.530 | **0.516** |

| H1 heavy .htaccess | 353,265 | 350,237 | −0.86% | 0.438 | 0.439 |

| H1 PHP/LSAPI | 63,321 | 62,490 | −1.31% | 1.100 | **1.095** |

| H2 PHP/LSAPI | 57,715 | **59,388** | **+2.90%** | 6.240 | **6.080** |

> [Benchmark Chart: v030-h12-throughput — H1/H2 median throughput, 0.2.9 vs 0.3.0 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v030-h12-p99 — H1/H2 median p99 latency, 0.2.9 vs 0.3.0 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H1/H2 results (TSV) · All H1/H2 rounds (TSV)

### HTTP/3 (10 interleaved rounds, 4.4M requests, 0 errors)

Native Rust `quinn` + Hyperium `h3` client (96 connections, 4 streams/conn, 4 load threads, full body verification) on the same VM.

| Workload | 0.2.9 req/s | 0.3.0 req/s | Change | 0.2.9 p99 (ms) | 0.3.0 p99 (ms) |

| H3 empty body | 123,597 | **123,882** | **+0.23%** | 3.805 | 3.877 |

| H3 static 1 KiB | 106,315 | 103,424 | −2.72% | 4.653 | 4.745 |

| H3 heavy .htaccess | 90,093 | 87,444 | −2.94% | 5.080 | 5.170 |

| H3 page-cache hit | 30,912 | 30,745 | −0.54% | 16.256 | **16.082** |

| H3 cookied cache | 31,484 | 30,809 | −2.14% | 15.294 | 15.508 |

| H3 PHP/LSAPI | 43,498 | 27,367 | −37.08% | 11.523 | 16.710 |

| H3 static 64 KiB | 10,428 | 10,309 | −1.14% | 42.038 | 43.176 |

> [Benchmark Chart: v030-h3-throughput — H3 median throughput, 0.2.9 vs 0.3.0 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

> [Benchmark Chart: v030-h3-p99 — H3 median p99 latency, 0.2.9 vs 0.3.0 (Dedicated c4-highmem-8 VM · 10 interleaved rounds · 4 server / 4 client vCPUs · Unified PGO · 0 errors)]

Median H3 results (TSV) · All H3 rounds (TSV)

  ⎁   Honest findings
Across H1/H2, `0.3.0` improved `H2 PHP/LSAPI` (+2.90%, p99 −2.6%), `H2 cookied cache` (+2.51%), `H1 static 1 KiB` (+1.91%), and `H2 page-cache hit` p99 (−21.3%, 0.867 → 0.682 ms) while adding embedded ModSecurity v3, LiteSpeed ESI, multiplexed gRPC, H2 WebSockets, transactional reloads, and ACME. On HTTP/3, the new on-core H3 LSAPI path regressed `H3 PHP/LSAPI` under 96×4 high-concurrency QUIC load (−37.08%, p99 11.52 → 16.71 ms); this is tracked for a `0.3.1` fix.

**ARM64 (`aarch64`) matched native-PGO verification (Voidrune, two chained 17.6M-request 8-workload runs vs `0.2.9` `c4200be2`, calibrated A/A controls + AB/BA pairs, 0 errors):** on `php-h1` (11M matched requests), `0.3.0` improved throughput by **~+2.82%**, reduced CPU/req by **~−4.63%**, p50 by **~−2.36%**, and p99 by **~−5.49%**, while cutting CPU/req on `static-h2` (−2.58%) and `heavy-h1` (−4.81%) and p50 on `cache-h2` (−4.07%).

## 0.2.9 candidate · HTTP/1.1 and HTTP/2

November 30, 2026. Ten interleaved rounds on one Spot c4-highmem-8 VM, with four vCPUs each for server and load generator. Both versions used fresh PGO. The same LLVM jump-threading workaround was applied to both. The 180 runs completed 47,600,000 requests without errors. This run used the recovered November 29 driver. Its cookie and PHP setup differs from the November 27 publication. Compare the two versions within this run.

| Workload | 0.2.8 req/s | 0.2.9 req/s | Change | 0.2.8 p99 (ms) | 0.2.9 p99 (ms) |

| H2 empty body | 2,146,742 | 2,119,465 | -1.27% | 0.106 | 0.105 |

| H2 static 1 KiB | 1,788,883 | 1,819,695 | +1.72% | 0.203 | 0.201 |

| H2 static 64 KiB | 172,894 | 176,687 | +2.19% | 1.910 | 1.720 |

| H2 heavy .htaccess | 1,370,644 | 1,364,226 | -0.47% | 0.158 | 0.159 |

| H2 cookied cache | 171,607 | 167,370 | -2.47% | 9.815 | 9.935 |

| H1 static 1 KiB | 480,653 | 479,727 | -0.19% | 0.402 | 0.394 |

| H1 heavy .htaccess | 443,594 | 440,394 | -0.72% | 0.349 | 0.347 |

| H1 PHP/LSAPI | 45,683 | 69,039 | +51.13% | 1.630 | 0.998 |

| H2 PHP/LSAPI | 48,532 | 64,212 | +32.31% | 4.280 | 2.390 |

> [Benchmark Chart: v029-h12-throughput — H1/H2 median throughput, 0.2.8 and 0.2.9 candidate (Reconstructed same-VM run · 10 interleaved rounds · 4 server / 4 client vCPUs)]

> [Benchmark Chart: v029-h12-p99 — H1/H2 median p99 latency, 0.2.8 and 0.2.9 candidate (Reconstructed same-VM run · 10 interleaved rounds · 4 server / 4 client vCPUs)]

Median results (TSV) · All rounds (TSV)

The cookied H2 row above uses public page cache with private-cache mode off. A separate ten-round comparison with `--page-cache-private` enabled exercised the guest cookie memo path. Median throughput was 1,151,418 req/s on 0.2.8 and 1,192,716 on the candidate (+3.59%). The paired throughput interval ran from -3.42% to +11.69%. Download the private-cache rounds (TSV) .

## 0.2.9 candidate · HTTP/3

Ten interleaved rounds on the same Spot VM. The native Quinn and Hyperium h3 client checked the status and full body of all 4,400,000 responses. This run retains the published workload sizes. It uses reconstructed client settings of 96 connections, four streams per connection and four load threads.

| Workload | 0.2.8 req/s | 0.2.9 req/s | Change | 0.2.8 p99 (ms) | 0.2.9 p99 (ms) |

| H3 empty body | 235,655 | 234,779 | -0.37% | 4.040 | 4.071 |

| H3 static 1 KiB | 220,054 | 219,379 | -0.31% | 4.358 | 4.357 |

| H3 heavy .htaccess | 124,662 | 124,473 | -0.15% | 7.611 | 7.650 |

| H3 page-cache hit | 60,356 | 60,412 | +0.09% | 17.029 | 17.505 |

| H3 cookied cache | 46,948 | 46,629 | -0.68% | 15.619 | 16.341 |

| H3 PHP/LSAPI | 36,682 | 36,429 | -0.69% | 16.010 | 16.063 |

| H3 static 64 KiB | 47,087 | 47,193 | +0.23% | 17.849 | 19.109 |

> [Benchmark Chart: v029-h3-throughput — H3 median throughput, 0.2.8 and 0.2.9 candidate (Reconstructed same-VM run · 10 interleaved rounds · 4 server / 4 client vCPUs)]

> [Benchmark Chart: v029-h3-p99 — H3 median p99 latency, 0.2.8 and 0.2.9 candidate (Reconstructed same-VM run · 10 interleaved rounds · 4 server / 4 client vCPUs)]

All rounds (TSV)

## 0.2.8 dedicated lab benchmarks (HTTP/1.1, HTTP/2 & HTTP/3)

The November 27, 2026 runs compared `0.2.8` (synchronous borrowed H3 memo fast path, cached QPACK `field_section_size`, fast H3 `:method` match, H2 Frame-1 single-shot batching, cookied guest response-memo fast path with strict member isolation, O(1) LSAPI wire-header lookup + framed `BEGIN_REQUEST`, batched `reqid` minting, 64 KiB access-log chunk/writer batching, and 29 security/RFC bug fixes across Waves 1–7; **3,302 workspace tests** green) against `0.2.7` on dedicated GCE `c4-highmem-8` VMs (4 server / 4 load-generator vCPUs, Unified PGO, **10 interleaved rounds per suite, 340 runs, 0 errors**).

**HTTP/1.1 & HTTP/2 matched 10-round A/B (exact Nov 26 protocol):** every single workload improved on `0.2.8` vs `0.2.7` on the same VM — **Cookied Cache H2 +658.5%** (863.5k req/s, p99 −76.9%), **PHP H1 +11.2%** (52.1k req/s, p99 −4.3%), **PHP H2 +10.2%** (48.1k req/s, p99 −7.8%), **Empty H2 +6.6%** (1,465.8k req/s), **Heavy H2 +5.7%** (1,029.2k req/s, p99 −7.8%), **Static H2 +3.8%** (1,316.4k req/s), **Big H2 +2.2%** (128.8k req/s, p99 −19.6%), **Static H1 +0.7%** (368.0k req/s, p99 −10.1%), and **Heavy H1 +0.5%** (339.3k req/s).

**HTTP/3 matched 10-round A/B** (native Rust `quinn`+`h3` load generator): every workload improved in both throughput and p99 latency — **Cookied Cache H3 +47.4%** (97.5k req/s, p99 −80.0%), **Cached H3 +34.5%** (107.3k req/s, p99 −20.6%), **Heavy H3 +32.8%** (98.2k req/s, p99 −7.9%), **Empty H3 +15.9%** (145.0k req/s, p99 −9.8%), **Static H3 +13.2%** (116.9k req/s, p99 −8.4%), **PHP H3 +3.2%** (38.1k req/s, p99 −2.1%), and **Big H3 +1.2%** (11.3k req/s, p99 −2.6%).

> [Benchmark Chart: v028-throughput — Same-VM matched H1/H2 throughput: 0.2.7 vs 0.2.8 (Single dedicated c4-highmem-8 VM · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · 10 interleaved rounds (exact Nov 26 protocol, 0 errors))]

> [Benchmark Chart: v028-p99 — Same-VM matched H1/H2 p99 latency: 0.2.7 vs 0.2.8 (lower is better) (Single dedicated c4-highmem-8 VM · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · 10 interleaved rounds)]

> [Benchmark Chart: v028-h3-throughput — Same-VM matched HTTP/3 throughput: 0.2.7 vs 0.2.8 (Single dedicated c4-highmem-8 VM · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · 10 interleaved rounds (0 errors))]

Same-VM 10-round matched H1/H2 TSV · Same-VM 10-round matched HTTP/3 TSV

## 0.2.7 dedicated lab benchmarks

The November 26, 2026 run measured `0.2.7` (on-core monoio LSAPI for HTTP/1.1 & HTTP/2 PHP, borrowed H2 memo hints, pre-rendered CLF log prefixes, single-inline H2 flushes, and reusable `write_watch::Slot` H1 write timers) with Unified PGO on a dedicated VM. All **1,710,000 sweep requests** succeeded across eight workloads and three rounds, plus `php-h2` (**50.6k req/s**) and `wrk` H1 (**416.6k req/s**) in the extended sweep, with `0.44` minor faults / 1k req on `perf stat`.

Because separate GCE VMs can shift baseline numbers by ~10%, we also ran a **same-VM 10-round matched PGO sweep** (73.5M requests, 0 errors): `0.2.7` beat `0.2.6` on every workload — **PHP H1 +32.3%** (p99 −33.2%), **Cached H2 +20.5%** (p99 −19.3%), **PHP H2 +17.9%** (p99 −33.7%), **Static H2 +13.6%** (p99 −34.2%), **Empty H2 +12.7%** (p99 −37.6%), and **Rewrite-heavy H2 +10.0%** (p99 −17.8%).

> [Benchmark Chart: v027-throughput — Same-VM matched throughput: 0.2.6 vs 0.2.7 (Single dedicated c4-highmem-8 VM · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · 10 interleaved rounds (73.5M reqs, 0 errors))]

> [Benchmark Chart: v027-p99 — Same-VM matched p99 latency: 0.2.6 vs 0.2.7 (lower is better) (Single dedicated c4-highmem-8 VM · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · 10 interleaved rounds)]

> [Benchmark Chart: v027-static-servers — Static throughput: nginx vs httpjet 0.2.6 & 0.2.7 (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO)]

Same-VM 10-round matched TSV · 3-round sweep TSV · Extended static & PHP H2 TSV · Perf software counters · Functional checks · Raw results and hashes

## 0.2.6 dedicated lab benchmarks

The November 23, 2026 run measured 0.2.6 with Unified PGO on a dedicated VM. It is a synthetic loopback run, not a production capacity estimate. All **1,710,000 sweep requests** succeeded across eight workloads and three rounds, and the build passed the functional checks.

The charts include the published 0.2.5 and nginx results from earlier runs on separate VMs. Differences can include run-to-run and placement effects; they are not a controlled head-to-head comparison.

> [Benchmark Chart: v026-throughput — Throughput by release (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

> [Benchmark Chart: v026-p99 — p99 response time by release (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

> [Benchmark Chart: v026-static-servers — Static throughput across dedicated lab runs (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

Per-round sweep TSV · Extended static TSV · Functional checks · Raw results and hashes

## 0.2.5 production build: dedicated lab benchmarks

The November 22, 2026 run measured the 0.2.5 production source snapshot with Unified PGO. All **1,710,000 sweep requests** succeeded across eight workloads and three rounds. The lab functional checks passed.

Throughput and response-time graphs compare the new measurements with the historical November 21 run. The static server chart also shows nginx from November 21. These are loopback measurements.

> [Benchmark Chart: v025-throughput — Dedicated lab throughput by build (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

> [Benchmark Chart: v025-p99 — Dedicated lab p99 response time by build (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

> [Benchmark Chart: v025-static-servers — Static throughput across dedicated lab runs (Dedicated c4-highmem-8 VMs · loopback · 4 server / 4 load-generator vCPUs · Unified PGO · median of 3 rounds)]

Per-round sweep TSV · Extended static TSV · Functional checks · Raw results and hashes

## Release 0.2.4: transport, pipeline, and backend optimizations (Waves 1–11)

`0.2.4` (November 20, 2026) ships 11 waves of hot-path performance work and 36 reliability fixes across transport, page cache, rewrite, proxy, and lifecycle paths. Verification: **3,237 workspace tests** green, panic-lint ratchet down to 567 sites (from 572), 15/15 release functional checks pass, wire and flags unchanged.

- **Transport & framing (H1/H2/H3):** stack-local zero-map fast path for single-frame H2 requests; small-body coalescing into inline/head buffers across H1, H2, and H3; direct HPACK and QPACK encoding without scratch copies; compile-time QPACK static lookup; single-pass HPACK static/dynamic lookups; inherited listener TCP socket options.

- **`fast_memo` & request pipeline:** shared `Arc ` zero-clone `fast_memo` egress across H1/H2/H3; 50 ms coarse HTTP `Date` clock cache; single-probe router host resolution; compact IPv4/IPv6 ACL bitmask tables with a 16-slot reload-safe TLS peer cache; cached static `RootDir` descriptors with `FxHash` metadata lookups.

- **Rewrite, compression & backends:** borrowed zero-alloc header and path lookups across `.htaccess` and `mod_rewrite` evaluation; pooled plain-zstd and streamed-gzip codecs; borrowed LSAPI CGI builders and zero-alloc log escaping.

Dedicated lab VM, 2026-11-21 (c4-highmem-8, loopback, server on 4 vCPUs, `h2load` on 4, every release Unified-PGO-built from its tag, 3 rotated rounds, median; all 15 releases re-measured in one run: release-sweep-2026-11-21.tsv ):

| Workload | 0.2.2 (k req/s) | 0.2.3 (k req/s) | 0.2.4 (k req/s) | 0.2.4 vs 0.2.3 |

| HTTP/2 empty body (`c=32 × 10`) | 904.0k | 860.1k | **1,291.7k** | **+50.2%** |

| HTTP/2 static 1 KiB (`c=32 × 10`) | 794.6k | 849.1k | **1,092.6k** | **+28.7%** |

| Heavy 806-line `.htaccess` H2 (`c=32 × 10`) | 672.6k | 656.9k | **879.5k** | **+33.9%** |

| Page-cache hit H2 (37 KB, `c=32 × 32`) | 679.3k | 720.3k | **849.6k** | **+18.0%** |

| HTTP/1.1 static 1 KiB (`c=100`) | 378.8k | 383.4k | **415.7k** | **+8.4%** |

| Heavy 806-line `.htaccess` H1 (`c=100`) | 341.6k | 343.1k | **381.5k** | **+11.2%** |

| PHP/LSAPI H1 (`c=40`) | 39.6k | 39.6k | **41.8k** | **+5.6%** |

| HTTP/2 static 64 KiB (`c=32 × 10`) | 123.6k | 114.4k | 110.0k | −3.8% (noise) |

> [Benchmark Chart: lab-threeway — Lab three-way, same-host loopback (httpjet vs nginx) (dedicated lab VM c4-highmem-8 · server cores 0-3 / loadgen cores 4-7 · h2load c=32 x10 (64 KiB: n=20k) · median of 3 rounds · 2026-11-21 · req/s)]

In the same lab run, `nginx` reached 311.7k (H2 empty), 215.3k (H2 1 KiB), 265.5k (H2 `/robots.txt` without `.htaccess`), 269.3k (H1 1 KiB), and 333.7k (`wrk` H1) against httpjet `0.2.4`'s **1,161.2k** (3.73×), **932.6k** (4.33×), **940.1k** (3.54×), **415.7k** (1.54×), and **486.4k** (1.46×). Per-round data: lab-threeway-2026-11-21.tsv ; perf software counters: lab-perf-2026-11-21.tsv .

## Release 0.2.3: progressive stream-fill, single-encode zstd, buffered-work slicing

`0.2.3` (November 16, 2026) added progressive stream-fill for unframed cacheable misses (streaming to the client while a backend-paced task stores at the end), single-encode streamed zstd caching, `--buffered-work-min-bytes` (64 KiB yielding slices for large buffered encodes), borrowed static fast-path request heads, ordered proxy-pool idle expiry, lazy PHP slow-log record identity, and a dependency refresh (`aws-lc-rs 1.19`, `brotli 9.1.3`, `zstd-safe 8.3`, `io-uring 0.7.16`, `openssl 0.10.82`, `nix 0.32`). In the 2026-11-21 lab sweep, `0.2.3` vs `0.2.2` moved H2 1 KiB **794.6k → 849.1k** (+6.9%) and page-cache hits **679.3k → 720.3k** (+6.0%), with H1 static (378.8k → 383.4k), heavy `.htaccess` (672.6k → 656.9k H2, 341.6k → 343.1k H1), and PHP/LSAPI (39.6k → 39.6k) flat within round spread.

## Release 0.2.1 / 0.2.2: admission fix, second review pass

`0.2.1` (2026-11-12) sized the page-cache store-admission filter so a never-requested URL reads zero — `--page-cache-admit-threshold 2` had decayed into storing every cacheable response — kept LSAPI length-prefix guards in release builds, and added fuzz targets. `0.2.2` (2026-11-12) closed a QUIC flood-guard bypass (a second datagram re-servicing the handshake slot), re-parses access files on ctime/size/inode change, asks proxied upstreams for identity under subFilter, drops refused ACME orders, and cuts the admission filter's false positives. Neither release shipped hot-path work, and the lab shows it: 0.2.1 vs 0.2.0 and 0.2.2 vs 0.2.1 are flat within round spread on every workload.

Lab VM, 2026-11-12 (loopback, server on 4 vCPUs, loadgen on 4, every release PGO-built from its tag, 3 rotated rounds, median; all thirteen releases re-measured in this one run). The version comparisons: 0.2.0 → 0.2.1, H2 1 KiB **699.3k → 669.1k**, heavy `.htaccess` H2 **518.9k → 545.7k**, page-cache hit **604.2k → 540.9k**, PHP/LSAPI **32.3k → 32.6k**; 0.2.1 → 0.2.2, H2 1 KiB **669.1k → 665.6k**, heavy H2 **545.7k → 537.8k**, page-cache **540.9k → 542.4k**, PHP **32.6k → 32.5k**. In the same lab nginx reached 185k (H2 1 KiB) against httpjet 0.2.2's 728k three-way cell (639.7k median sweep cell; the three-way cell is noisier).

> [Benchmark Chart: lab-threeway — Lab three-way, same-host loopback (httpjet vs nginx) (dedicated lab VM c4-highmem-8 · server cores 0-3 / loadgen cores 4-7 · h2load c=32 x10 (64 KiB: n=20k) · median of 3 rounds · 2026-11-21 · req/s)]

## Release 0.2.0: security audit fixes and cold-start latency

`0.2.0` (November 11, 2026) is the result of a security and robustness review of everything added since 0.1.10. It fixes 20+ issues, each with a regression test, and changes one startup behaviour you can measure: the `.htaccess` chain is parsed once, before the first connection, and its rewrite prefilter is built off the request path. Before, every serving thread parsed the same 900-line file after each restart, reload or edit, and requests stalled for the parse (about 0.5 s of CPU).

- **Cold start:** slowest request of a 64-way burst right after boot **508 ms → 3 ms**; `httpjet check --strict` on the production config **1.5 s → 0.07 s**. Gate: `scripts/cold_start_latency_test.sh`.

- **Security and correctness:** upstream WebSocket handshake validation; no credentials in capsule revalidation; every gzip member of a backend response decoded; out-of-order LSAPI packets refused; control characters escaped in the text error log; a QUIC Initial that closes itself no longer leaves a connection behind for 60 s; shared cache bodies no longer drain the server-wide HTTP/3 body budget; listener CPU steering only where the NIC has a receive queue per worker.

- **Observability:** `httpjet_h2_conn_ends_total{reason}`, `httpjet_pagecache_ghost_hits_total`, `httpjet_htaccess_parses_total`.

- **Verification:** 3,171 workspace tests, h2spec 146/146 over TLS, memo parity 192 cells with zero diffs, HPACK and HTTP/1 fuzzers clean for 14 million runs. No flags change; the wire is unchanged.

Same-host loopback on the production x86_64 host (PGO, 8 cores, live traffic shared), 2026-11-11, standard suites. nginx 1.30 and OpenLiteSpeed ran the same docroot on alternate ports:

| Workload (c50 unless noted) | httpjet 0.2.0 | nginx | OpenLiteSpeed |

| HTTP/2 static 1 KiB | **423,164 req/s** | 153,485 req/s | 356,373 req/s |

| HTTP/1.1 static 1 KiB | 172,387 req/s | 110,481 req/s | **176,827 req/s** |

| HTTP/2 static 64 KiB | **60,314 req/s** | 28,667 req/s | — |

| Heavy `.htaccess` vhost, HTTP/2 (c100) | **310,055 req/s** | 155,196 req/s | 263,947 req/s |

| Heavy `.htaccess` vhost, HTTP/1.1 (c100) | 146,047 req/s | 118,156 req/s | **180,919 req/s** |

| Warm page-cache hit, HTTP/2 (c32/m32) | **123,591 req/s** | — | — |

| Warm page-cache hit, HTTP/1.1 (c100) | **90,566 req/s** | — | — |

Dedicated load-generator VM (c4-highcpu-8, same zone) against the production host over the private network, 2026-11-11, production traffic live, median of 3 passes with the server order rotated. The VPC firewall admits only specific ports, so the three servers ran one at a time on one allowed port:

> [Benchmark Chart: dedicated-0200 — Dedicated load-generator client, three-way (httpjet 0.2.0) (c4-highcpu-8 client VM, same zone · servers on the production host's private IP, one at a time · h2load c=50 x100, 1M requests/cell · median of 3 rotated passes · 2026-11-11 · req/s)]

`wrk` cross-check (H1, 1 KiB, c=100, 15 s): httpjet **571,500**, nginx 430,111, OpenLiteSpeed 377,631 req/s. The 0.1.12 run of the same procedure (2026-11-08: 1,183k and 1,097k on HTTP/2 empty and 1 KiB) is in the section below; the 0.2.0 cells sit within about +6% and +13% of it, inside this setup's run-to-run spread.

Lab VM, 2026-11-11 (loopback, server on 4 vCPUs, loadgen on 4, every release PGO-built from its tag, 3 rotated rounds, median). Use it to compare httpjet releases against each other: 0.2.0 vs 0.1.12 measured in the same run, H2 1 KiB **591.8k → 625.5k**, H1 1 KiB **273.3k → 311.2k**, heavy `.htaccess` H2 **402.9k → 515.3k**, PHP/LSAPI **27.8k → 32.3k**, page-cache hit **410.5k → 544.5k**, H2 empty **563.1k → 717.2k**; H2 64 KiB is flat (92.4k → 89.7k). Raw logs and the per-round TSV: release-sweep-2026-11-11/ . In the same lab nginx reached 196k (H2 1 KiB) against httpjet 0.2.0's 656k.

> [Benchmark Chart: lab-threeway — Lab three-way, same-host loopback (httpjet vs nginx) (dedicated lab VM c4-highmem-8 · server cores 0-3 / loadgen cores 4-7 · h2load c=32 x10 (64 KiB: n=20k) · median of 3 rounds · 2026-11-21 · req/s)]

        ⎁   Honest caveats
The production-host rows share a machine with live traffic, and the same servers swing ±10–20% between runs there: nginx's H2 1 KiB moved from 180,940 (2026-11-08) to 153,485 (this run) with no change on its side. Read them as the shape of the comparison, not as a precise delta against 0.1.12. The lab table, where both builds ran back to back on an idle VM, is the version-to-version comparison. The 0.1.12 dedicated load-generator table below was not re-run for 0.2.0 and still describes 0.1.12. The cache rows used a non-forum `/help/` page through the real origin cache (metrics endpoint not verified in this run; each page was primed and confirmed as `x-litespeed-cache: hit`). Raw CSVs for this run are on the benchmark page .

## Release 0.1.12: hot-path allocation and contention reductions

`0.1.12` (November 8, 2026) cuts hot-path allocation/contention: borrowed routing (`Router::resolve_ref`), single-pass header scan, HPACK name reuse, batched IDs, cached dates, sharded counters, diskstore/metablob refinements, lighter logging. No flags change. Wire unchanged. Parity gate: 192 cells, zero diffs.

Loopback, production x86_64 host, PGO, 8 cores, live traffic shared, 2026-11-08, standard suites:

| Workload (c50 unless noted) | httpjet 0.1.12 | nginx | OpenLiteSpeed |

| HTTP/2 static 1 KiB | **371,540 req/s** | 180,940 req/s | 399,505 req/s |

| HTTP/1.1 static 1 KiB | **195,446 req/s** | 117,979 req/s | 201,306 req/s |

| HTTP/2 static 64 KiB | **68,689 req/s** | 35,063 req/s | — |

| Heavy `.htaccess` vhost, HTTP/2 (c100) | **271,118 req/s** | 131,955 req/s | 333,519 req/s |

| Warm page-cache hit, HTTP/2 (c32/m32) | **110,158 req/s** | — | — |

| `v0.2.7` · Dedicated lab benchmarks 2026-11-26 | Dedicated VM, 4 server / 4 load-generator vCPUs | 0.2.7 results · PHP H1 54.9k (+20.4% vs pub 0.2.6; +32.3% same-VM matched), PHP H2 50.6k, H2 empty 1,386.4k (p99 0.145 ms), eight workloads, three rounds, all checks passed. |

| `v0.2.6` · Dedicated lab benchmarks 2026-11-23 | Dedicated VM, 4 server / 4 load-generator vCPUs | 0.2.6 results · Eight workloads, three rounds, all functional checks passed. |

| `v0.2.5` · Dedicated lab benchmarks 2026-11-22 | Dedicated VM, 4 server / 4 load-generator vCPUs | 0.2.5 results · H2 empty 1,242.7k, static 1 KiB 1,166.5k, heavy rewrite 840.7k, cache hit 900.3k req/s. Separate run with the November 21 lab protocol. |

| Warm page-cache hit, HTTP/1.1 (c100) | **80,025 req/s** | — | — |

Re-run 2026-11-08: `h2load` + `wrk` check, **dedicated load-generator VM** (c4-highcpu-8, same zone), full unpinned host over VPC, production PGO, median of 3:

> [Benchmark Chart: dedicated-0112 — Dedicated load-generator client, three-way (httpjet 0.1.12) (c4-highcpu-8 client VM, same zone · full-host servers over VPC · h2load c=50 x100, 1M requests/cell · median of 3 rounds · 2026-11-08 · req/s)]

`wrk` cross-check (H1, 1 KiB, c=100, 15 s): httpjet **540,911**, nginx 439,433, OpenLiteSpeed 341,344 req/s. Dedicated cells never compare with same-host rows. Compare August 2026 dedicated data: 891k empty-body.

Same three servers, second regime: the 2026-11-08 lab VM re-run; its three-way chart is now the 0.2.0 one in Release 0.2.0 . The dedicated-client chart above stays the cross-server headline because it matches how LiteSpeed and nginx publish.

        ⎁   Honest caveats
This build ran on a shared production host here. This section forms no A/B against `0.1.11`. The rows exercise memoized and fast-serve paths directly. They exercise cache-hit serving and logging too. Treat older dedicated-host comparisons as approximate. Full CSV receipts are published with the release on the benchmark page .

## The origin cache result

Largest real-workload fact: the origin page cache . Each hit replaces a PHP render with a memory/tmpfs copy.

> [Benchmark Chart: cache-vs-php — One forum page: cache hit vs full PHP render (HTTPS loopback · PGO · 152 KB page · req/s)]

2026-08-30 refresh, real `/help/*` hits, shared host: ~5.4k req/s h2, ~6.7k h1. Hit ratio reads low structurally: ~51% of GET-200s are one-shot bot crawls beyond any TTL. Lever there: edge TTL.

## At the instruction floor

See Where the time actually goes above. It merges this material there.

## File egress: sendfile and kTLS

> [Benchmark Chart: sendfile — File egress receipts (1 MiB bodies, c=50) (loopback · 2026-09-09 · req/s)]

Plain H1: bounded nonblocking `sendfile(2)`. TLS 1.3 H1: kernel TLS only via `--ktls=auto` + physical `tls-hw-tx-offload`. Production virtual NIC: `off [fixed]`. Forced software kTLS measured worse. `auto` refuses it. Details: Protocol stacks .

## The codegen tier — PGO + mimalloc

Production: PGO + mimalloc + `-C target-cpu=native`. `scripts/build-pgo.sh` (outside public export) runs instrument → loopback drive → rebuild. Load: h2 hits dominant, plus h2/h1 static, PHP. Frame pointers kept for pprof. Tuning belongs to one deployment. Build neutral artifacts separately.

        !   A non-PGO benchmark is not a benchmark
Debug builds run ~5× slower. Plain release differs ~10% by layout alone. Build both sides identically, interleave runs. Harness (`scripts/bench-suite.sh`, `scripts/bench-report.py`) and CSVs stay outside public export.

## Knobs that actually move production

| Lever | Effect |

| Page-cache opt-in coverage and TTLs (app side) | The dominant lever: every hit removes a PHP render. |

| `--page-cache-admit-threshold 1` with dictionaries | Cache on first sight when storage is cheap; watch `httpjet_cache_hit_ratio_real`. |

| `--cf-send-zstd` | Hands the CDN the cheapest encoding to produce; no browser-visible change. |

| Fast-memo eligibility of the docroot chain | Ineligible chains pay full pipeline per request. Fix directives, keep memo. |

| `--rewrite-ua-classify` | Collapses UA diversity onto few outcome-cache entries. |

| TLS resumption & certified idle window | ECDSA, AES-128-GCM, `--tls-session-tickets 0`, `--trusted-proxy-idle-secs` cut handshake CPU. |

| PHP: opcache, worker count, slow endpoints | `--php-slow-log` attribution. Pool rarely bottlenecks (p99.9

## All builds & benchmark receipts ledger

Filter all 14 benchmarked eras by tag, commit, workload, regime, receipt:

| Build / Commit | Regime | Measured Results & Source Receipt |

| `0.0.1` · Phase 1–7 2026-06-01 · `dcf4ca1e` | loopback A/B vs LSWS 6.3.5 | Light H1 **135,448 RPS** vs 182,743 (`0.74×`); heavy H1 **95,840** vs 160,920 (`0.60×`); H2 **~128k** vs 220.5k. Receipt: `RESULTS.md` Phase 7, `litespeed-*-run1.csv` |

| `Tier A` · StatCache + DFA 2026-05-31 · `66fc2088` | loopback A/B vs LSWS 6.3.5 | 1s TTL `statx`, `FileCache`/`StatCache`, `RegexSet` DFA: heavy `/robots.txt` **`0.46× → 0.63×`** (peak `0.70×`); 66 KB image **`0.90–0.99×`**. Receipt: `RESULTS.md` Tier A |

| `Batches 1–5` · Micro-Opts 2026-06-02 · `2d80a25` | same-session A/B shared host | Lazy headers, `Cow` env, prefix filter, `zstd > br > gzip`, regex folding (28→1): PHP H1 **31,013 → 31,300 RPS**; heavy H1 **78.6k vs 72.3k** (noise). Receipt: `RESULTS.md` Batches 1–5 |

| `Batch 6` · Codegen PGO 2026-06-02 · `5091dfc` | isolated PID A/B PGO + mimalloc | `target-cpu=native` + `mimalloc` + PGO: heavy H1 **75.4k → 84.3k (`+11.8%`)**; light H1 **88.3k → 93.0k (`+5.2%`)**. Receipt: `RESULTS.md` Batch 6, `scripts/build-pgo.sh` |

| `LSCache + H2 Fix` 2026-06-07 · `36078788` | loopback PGO HTTPS suite | Notify fix: H1 **298 → 72,371**, H2 **2,939 → 165,939**; fan-out **52.5k → 116k (`2.2×`)**; `openat` **20,000 → 0**; H2 **250.8k** vs 220.5k; PHP **44.8k** vs 38.5k; HIT **19,215** vs PHP **480 (`40×`)**; tmpfs **18,211**. Receipt: `httpjet-sweep-fixed.csv`, `httpjet-cache-run1.csv`, `httpjet-cache-jetfile.csv` |

| `io_uring` · monoio 2026-06-21 · `c4930ff6` | transport A/B uring vs epoll | `monoio` `io_uring` + `writev`: H1 **`+19%`**, H2 **`+22%`**, H3 **`+14–20%`** vs epoll. Receipt: `CLAUDE.md` / `RESULTS.md` 2026-06-21 |

| `v0.0.1` · 3-Way + Memo 2026-08-27..28 · `49c5e7c2` (pre-tag) | dedicated-client + loopback 3-way + prod telemetry | H2 empty `c=50` **891.1k** vs 838.2k; `c=200` **851.8k** vs 736.3k; memo H1 **107k → 153k (`+43%`)**, H2 **137k → 248k (`+81%`)**; heavy H2 **298.0k** vs 283.3k vs 125.4k; prod mean **9.99 ms**. Receipt: `versus5-dedicated-final-20260827.csv`, `compare-rewrite-memo-vary-pgo.csv` |

| `v0.0.2` · sendfile & kTLS 2026-09-23 · `f987d7cd` | loopback egress 1 MiB × 5,000 c=50 | H1 `sendfile(2)` **4,852.5 RPS**; TLS rustls **2,999.7**; forced kTLS **2,944.9**; dict-level 6 halved encode (`+4%` footprint). Receipt: `httpjet-sendfile-sendfile-release.csv`, `httpjet-ktls-sendfile-*-20260909.csv` |

| `v0.0.3` · openat2 + H3 PGO 2026-09-27 · `6e36d652` | 6-pair ABBA H2 + H3 PGO | `openat2` opens + H3 QPACK PGO: dict **`+4.46%`**, no-dict **`+11.66%`**, H3 **`+0.64%`** (**28,653 RPS**). Receipt: `httpjet-0.0.3-vs-previous-*-20260927.csv` |

| `v0.0.9` · CPU Campaign 2026-10-18 · `d4a4e333` | PMU counters x86 + ARM64 | Idle CPU **`−54..63%`**; guest **`−14.5%`**, PHP **`−12%`**; access memo **`13.0% → 2.7%`**; prod CPU **970 µs → 921 µs**. Receipt: `RESULTS.md` 2026-10-18 (`#958`–`#964`) |

| `v0.0.10` · TLS Idle + Dict L3 2026-10-18 · `f73fcedf` | live prod metrics x86 + voidrune | Idle window: handshakes **`0.052 → 0.0365 (−30%)`** x86, **`0.77 → 0.169 (−78%)`** ARM; dict encode **`5.3×`**, CPU **`~50% → 11%`**. Receipt: `CLAUDE.md` `#486`, `#489`, `#967` |

| `v0.1.2–0.1.3` · Task Pools 2026-10-24 · `2f259201` | perf stat PGO PURGE_DELAY=0 | `Recycled ` pools: faults **`0.80 → 0.0005`** H2, **`1.61 → 0.05`** heavy, **`0.41 → 0.001`** hits; brotli skip **`−8k` faults**. Receipt: PR `#1157`, commit `0c10fdc4` |

| `v0.1.5` · BODY_BUFS 2026-10-24 · `16ed92f9` | perf stat PGO x86 + ARM64 | `BODY_BUFS` pool: faults **`1.80 → 0.106 (−94%)`** streamed, **`0.0325 → 0.0005`** hits; RSS **`165–195 MB → 125–132 MB`**. Receipt: PR `#1163` (`16ed92f9`) |

| `v0.1.6` · Prod-Weighted Egress-at-Rest 2026-10-25 · `8938bea` | prod-weighted ABBA voidrune ARM + x86 | Voidrune `3.7 ms/req` vs x86 `0.65 ms/req`; egress-at-rest instr **`−39.9%`**, CPU `−31.4%`, RSS `−23%`. Receipt: `RESULTS.md` 2026-10-25 (0.1.6), `docs/performance/BASELINE.md` |

| `v0.1.7` · Egress-at-Rest x86 + HPACK Huffman 2026-10-25 · `6885820` | same-binary flag off/on, both orders admission threshold 1 | Miss→store CPU **`−61%`** (`+14.6%`); Huffman decode `16.6 → 4.6 µs` x86. Receipt: `RESULTS.md` 2026-10-25 (0.1.7) |

| `v0.1.8` · LSAPI Header Dedupe 2026-10-25 · `4eefffd` | microbench + W2 ABBA same-binary kill switch | Header dedupe: encode `5.7 → 4.2 µs` (`−26%`), pairs `41 → 21`, 0 rows worse. Receipt: `RESULTS.md` 2026-10-25 (0.1.8) |

| `v0.1.9` · Reset Replay + Prod-Weighted PGO 2026-10-25 · `fdca111` | x86 A/B + voidrune PGO ABBA the order that reproduced the 502s | Reset replay: **23 replays, 0 exhaustions, 0 502s**; voidrune PGO CPU `−3.1%`, 0 rows worse. Receipt: `RESULTS.md` 2026-10-25 (0.1.9) |

| `v0.1.10` · Bug/Perf Bash 2026-10-26 · `c07d345` | loopback A/B, both orders x86, vs public v0.1.5 | See Release 0.1.10 : **`0 of 80`** rows classified worse beyond noise, miss→store CPU **`−61%`**. Relative A/B only. |

| `v0.1.11` · Coop Ring + Response Memo Defaults 2026-11-07 · `54df571f` | alt-port ABBA, both orders x86; aarch64 neutral | See Release 0.1.11 : hits **`+27.6%`**, CPU **`−26.7%`**. Receipt: source commit `54df571f`. |

| `v0.1.12` · Hot-Path Allocation & Contention Reductions 2026-11-08 · `85b99e16` | lab re-run dedicated lab VM, server 4 vCPUs / loadgen 4 vCPUs, all 10 releases | See Release 0.1.12 : lab medians vs v0.1.11 — H2 1 KiB **443.2k → 549.7k**, H1 1 KiB **267.2k → 284.3k**, page-cache **396.0k → 485.7k**; dedicated-client three-way H2 **371,540**. Receipts: release-sweep-2026-11-08.tsv + raw logs ; three-way CSVs on the benchmark page |

| `v0.2.4` · Transport, Pipeline & Backend Optimizations (Waves 1–11) 2026-11-20 · `6b6f1c6` | lab re-run dedicated lab VM, server 4 vCPUs / loadgen 4 vCPUs, all 15 releases | See Release 0.2.4 : lab medians vs v0.2.3 in the same run — H2 empty **860.1k → 1,291.7k** (**+50.2%**), H2 1 KiB **849.1k → 1,092.6k** (**+28.7%**), heavy `.htaccess` H2 **656.9k → 879.5k** (**+33.9%**), page-cache **720.3k → 849.6k** (**+18.0%**), PHP **39.6k → 41.8k** (**+5.6%**); lab three-way vs nginx H2 1 KiB **932.6k vs 215.3k** (4.33×). Receipts: release-sweep-2026-11-21.tsv + raw logs + lab-threeway-2026-11-21.tsv |

| `v0.2.3` · Stream-Fill & Buffered Work 2026-11-16 · `0a9899c7` | lab re-run dedicated lab VM, server 4 vCPUs / loadgen 4 vCPUs, all 15 releases | See Release 0.2.3 : lab medians vs v0.2.2 in the same run — H2 1 KiB **794.6k → 849.1k** (+6.9%), page-cache **679.3k → 720.3k** (+6.0%), H1 1 KiB **378.8k → 383.4k**, heavy `.htaccess` H2 **672.6k → 656.9k**, PHP **39.6k → 39.6k**. Receipts: release-sweep-2026-11-21.tsv + raw logs |

| `v0.2.2` · Second Review Pass 2026-11-12 · `d59a6379` | See Release 0.2.1 / 0.2.2 : lab medians flat vs v0.2.1 in the same run — H2 1 KiB **669.1k → 665.6k**, heavy `.htaccess` H2 **545.7k → 537.8k**, page-cache **540.9k → 542.4k**, PHP **32.6k → 32.5k**. Receipts: release-sweep-2026-11-12.tsv + raw logs ; loopback CSVs on the benchmark page |

| `v0.2.1` · Admission Fix + Fuzz 2026-11-12 · `4345a424` | See Release 0.2.1 / 0.2.2 : lab medians flat vs v0.2.0 in the same run — H2 1 KiB **699.3k → 669.1k**, heavy `.htaccess` H2 **518.9k → 545.7k**, page-cache **604.2k → 540.9k**, PHP **32.3k → 32.6k**. Receipts: release-sweep-2026-11-12.tsv + raw logs |

| `v0.2.0` · Security Audit Fixes & Cold-Start Latency 2026-11-11 · `8fcb4647` | lab re-run dedicated lab VM, server 4 vCPUs / loadgen 4 vCPUs, all 11 releases | See Release 0.2.0 : lab medians vs v0.1.12 in the same run — H2 1 KiB **591.8k → 625.5k**, heavy `.htaccess` H2 **402.9k → 515.3k**, page-cache **410.5k → 544.5k**; slowest request right after boot **508 ms → 3 ms**. Receipts: release-sweep-2026-11-11.tsv + raw logs ; loopback CSVs on the benchmark page |

| `experiment` · H3 GSO Segment Cap SINGULARITY · same-binary A/B | H3 32 KiB, 100k req/arm GSO cap 10 vs 20 | Static `6,052 → 7,816/6,552 rps`, `sendmsg` `−44.6%`, instr ` current CLI defaults . Receipt: `docs/h3-gso-segment-experiment.md` in the source tree |
