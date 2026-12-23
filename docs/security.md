# Security & access control — httpjet Documentation

> Control who can reach your sites.

- **Canonical URL:** https://httpjet.net/docs/security
- **Source Repository:** https://github.com/faratech/httpjet

---

# Security & access control

Decide **who the client is** and **who may ask** here. Check each control’s trust and failure policy. For example, the opt-in throttle can admit untracked requests under state pressure.

        resolve    acl    rewrite    cache    dispatch    finalize    store

## Client identity

Resolve the client IP per request after vhost selection and the plaintext mTLS check. Access policy can evaluate both the peer and the resolved client, while GeoIP, request throttling, and application logging use the resolved address.

> [Diagram: client-ip] From socket peer to client identity. The default setting is mode 2. It reads forwarded client addresses only when peer and TLS requirements are met. The modes below describe other supported policies.

| `useIpInProxyHeader` | Forwarded headers are believed… |

| 0 | never |

| 1 | Uses the leftmost untrusted X-Forwarded-For address without a peer trust check. Use only behind a restricted listener. |

| 4 | Uses the last valid X-Forwarded-For address without a peer trust check. Use only behind a restricted listener. |

| 2 (default) | Requires a trusted peer and TLS. If the listener requests client certificates, a valid presented certificate is also required. Prefers `CF-Connecting-IP`, then the rightmost untrusted X-Forwarded-For address. |

| 3 | Same address resolution as mode 2. |

The admin write API marks `useIpInProxyHeader` and ` ` **restart-required**. Trust never changes under a running generation.

## Network ACLs

**Summary:** CIDRs decide access most-specific-wins; static opens stay beneath the docroot.

Evaluate ` ` CIDRs most-specific-wins; trailing `T` marks a trusted proxy. Never serve ` ` globs; malformed globs hard-fail. Mode `2` fails closed to never-follow.

Open statics with `openat2(RESOLVE_BENEATH)` (plus `RESOLVE_NO_SYMLINKS` when denying symlinks). Refuse non-regular files. Without `openat2`, walk `O_NOFOLLOW` components beneath the docroot (v0.1.10).

## Per-client-IP throttle

Cap requests per client IP per fixed window with ` ` (or `--per-ip-rate`). Set the window with `perIpRateWindowSecs` (default 1 s). Excess requests get 429. Count once per request, in 64 shards with 4096 tracked IPs per shard.

        !   Off by default, and fail-open
Default 0 (disabled): a shared NAT egress aggregates many visitors behind one address. Under pressure the throttle evicts expired windows, then *admits untracked*. It degrades fairness, never availability. Watch `httpjet_throttle_{allowed,rejected}_total`.

## GeoIP / ASN rules

Get country/network membership from `hj-geo` (no runtime network access). Point ` ` at a CidrList file; ranges binary-search as merged intervals. Judge IPv4-mapped IPv6 in v4 space.

           **geo source** · CidrList format
```
# country
country US 203.0.113.0/24 198.51.100.0/24
country DE 2001:db8::/32
# asn
asn 13335 203.0.113.0/24
```

Resolve `geoAllow`/`geoDeny`/`asnAllow`/`asnDeny` at build: **deny first**; allow-alone is a **fail-closed whitelist**. Unknown labels or a missing database hard-fail. Judge the *resolved* IP in both funnels.

## PROXY protocol trust

Require a PROXY v2/v1 header on every connection to a `proxyProtocol=1` listener. Consume it before TLS or the h1/h2c sniff. The opt-in *is* the trust decision — never enable it on a public bind (`check` warns). Refuse loopback or unspecified source claims at the parser (2026-09-16). Details: Protocol stacks .

## TLS & mTLS

- **mTLS** — set `clientVerify` 1–3 for a webpki verifier on the *listener* CA; level 2 requires a client certificate. `--no-mtls` is local testing only; confirm flags with `systemctl show -p ExecStart`.

- **Revocation and resumption** — add `crlFile` for PEM CRL enforcement; absent means none. One TLS 1.3 suite, 0-RTT off, single-use tickets only without client verification, resumption off with OCSP.

- **One config, two transports** — a certificate, verifier or CRL change lands on TCP and QUIC together. See TLS, ACME & OCSP .

A plaintext request for an mTLS vhost is refused unless from loopback. TLS stream splitting was made memory-safe in the 2026-09-06 round.

## Request limits & resource fences

| Fence | Enforcement |

| Header, URL, connections, timeouts | From ` `. `maxReqURLLen`, `maxReqHeaderSize`, `maxConnections`, `connTimeout`, `keepAliveTimeout`, `maxKeepAliveReq`. |

| Body size | `maxReqBodySize`, per-context override. 413 on every terminal; reserve decoded growth first. |

| Body budget | Process-wide byte budget with owned leases. Released on completion or teardown; see `httpjet_body_buffer_*`. |

| Request decompression | Gzip default; br/zstd opt-in. 16 MiB ceiling, 17 MiB workspace, zstd window ≤ 2 24 , one coding ( → ). |

| Egress bandwidth | Per-connection token bucket (`bandwidthLimit`). H2 paces per connection; H3 unpaced. |

| Ranges · sub_filter · `.htaccess` | 8 ranges / 8 MiB. 4 MiB then raw pass-through; 64 levels then deny-all. |

| H2 / H3 memory | Stream and connection limits, Bomb mitigation. Leases release on reset/EOF/error. |

| Page cache | 100 MiB object cap; index/file/hot budgets; identity guard. Integrity key validated like admin tokens; purge is loopback POST-only. |

| Reload safety | Broken SIGHUP config keeps the old generation. Out-of-range isolation modes are hard errors. |

| Worker pinning | Core indices clamped to `CPU_SETSIZE`. No pin past the set size. |

Incomplete request reads stay bounded (2026-09-06). H2 frame/body deadlines apply on both loops. Judge integrity state by `httpjet_pagecache_integrity_active`; `--page-cache-integrity-required` makes an uninstallable key a boot failure.

## WAF inspection seam

httpjet embeds no rules engine. Enable `--waf-sidecar-addr` for a bounded call over a Unix socket (peer UID via `SO_PEERCRED` vs `--waf-sidecar-uid`) or loopback TCP. Run it before rewrite, cache and dispatch, so warm hits still get inspected. Default failure is **closed** (503); `--waf-fail-open` is explicit. A sidecar 403 always blocks. See Extending httpjet .

## The PHP jail

Configure suEXEC (` `, off by default; uid 0 always rejected), chroot (`chrootMode` 0–2) and namespaces (`pid` accepted, not honored). An unsafe jail disables PHP with 503 — never unjailed. Workers never run as root. See LSAPI & PHP .

## Control surfaces

**Summary:** every control surface requires loopback, a token, or both — check the guard before you expose one.

| Surface | Guard |

| `/__hj_cache_purge`, `/__hj_cache_ready` | Raw TCP peer must be loopback. POST-only purge (405 + `Allow`); ready takes GET/HEAD; a `unix:` listener opens both to local processes. |

| `--metrics-addr` (`/metrics`, `/cache-entries`, `/__mimalloc-stats`, `/__alloc-count`, `/debug/pprof/profile`) | Loopback bind required. `/metrics` is available there without a token. Diagnostics require a Bearer token from `--profile-token-file` or `--profile-token` (403 when unset). |

| `--admin-addr` (`/v1/status`) | Loopback TCP only. Loopback Host required; Origin headers and bodies rejected. |

| `--admin-write-addr` (`/v1/revision`, `/v1/config[/validate]`) | Loopback + Bearer token from a 0400/0600 single-link file. Constant-time compare, exact `If-Match`, explicit resource roots. |

| LSAPI control and generation files | Root-only control socket. Web pools mmap the generation file read-only; parent must not be group-writable. |

| ACME store · DNS token · integrity key · admin token | Owner and mode checks on the descriptor. No symlink following, bounded reads. |

## Day-1 auth middleware & ModSecurity v3 WAF

In addition to LiteSpeed/Apache `.htaccess` auth and the HTTP WAF sidecar, httpjet ships built-in declarative edge authentication and native ModSecurity v3 inspection:

| Control | Configuration | Behavior |

| JWT / JWKS auth | `[[vhosts.jwt_auth]]` in `httpjet.toml` | Verifies RS/ES/EdDSA/HS tokens against `jwks_uri` (auto-refreshed, bounded `jwks_max_stale_secs`) or `static_keys`, enforces `issuer`/`audience`/`require_exp`, and injects verified claims via `claim_headers`. |

| Forward auth | `[[vhosts.forward_auth]]` | Issues a bounded-timeout subrequest to an auth service and forwards approved `copy_headers` while rejecting non-2xx responses before reaching the backend. |

| Basic Auth & CORS | `[[vhosts.basic_auth]]` · `[[vhosts.cors]]` | Path-scoped Basic Auth (with `exclude_prefixes` and `htpasswd_file`) and preflight-aware CORS policies, plus per-route `rate_limit`. |

| ModSecurity v3 (native) | `--waf-modsecurity-library`, `--waf-modsecurity-rules`, `--waf-modsecurity-response`, `--waf-response-body-max` | Dynamically loads `libmodsecurity.so` on GNU/libc Linux builds and evaluates OWASP CRS rules directly on request (and optional bounded identity response) phases without a separate HTTP sidecar hop. |

| Per-vhost purge isolation | `--page-cache-isolate-vhost-purges` | Scopes response `X-LiteSpeed-Purge` tags and `*` purges strictly to the sending vhost for multi-tenant deployments (and disables the server-wide loopback `/__hj_cache_purge` endpoint). |

## Audit posture

| Date | Scope | Headline |

| 2026-08-30 | #362–#368 | No exploitable High. Five low/informational fixes. |

| 2026-09-06 | Five findings | H2/H3 reservation leaks, gzip accounting, Basic-auth merging. Plus authenticated-static caching and UA memo keys. |

| 2026-09-16 | Twelve fixes | Unreadable `.htaccess` fail-closed, PROXY loopback claims, `[P]` screening. Plus CGI deny-list, never-root, single Content-Length. |

| 2026-10-06 | #560–#575 (0.0.4) | H3 budget at `Connected`, RFC 9112 intake, docroot-confined `AuthUserFile`. Plus POST-only purge, fuzz targets, RustSec CI. |

| — | 0.0.5 (#579–#593) | 15 findings. |

| 2026-10-13 | 0.0.6 (#594–#611) | Truncated LSAPI/FastCGI aborts, HPACK over-cap stream error. Plus H3 backpressure, OCSP SAN checks. |

| 2026-10-14..24 | 0.0.7–0.1.5, bug-bash 1–16, #1138 | OLS parity, APR1/MD5-crypt + auth rate limit, SHA-256 vary hashing. Plus WAF peer-UID, rustls 0.23.46. |

| 2026-10-25 | 0.1.10 bug/perf bash | 23 issues, 22 fixed, one closed by decision. No-follow walk, H1 send deadlines, dropped-POST replay. |

| 2026-11-10..11 | 0.2.0 review of v0.1.10..v0.1.12 + the 2026-10-30 sweep (#1193–#1230) | 28 issues fixed, each with a regression test; two read-only reviews found no wrong-content path in the response memo or page cache. Upstream WebSocket handshake validation, no credentials in capsule revalidation, every gzip member decoded, LSAPI packet order, error-log escaping, QUIC self-closing Initials (pre-handshake memory), shared cache bodies off the server-wide H3 budget, listener address checks, CPU steering gated on NIC queues. |

| 2026-11-20 | 0.2.4 audit remediation + follow-up pass | 36 reliability and correctness fixes across H1/H2/H3 transport, page cache, rewrite/`.htaccess`, proxy pooling, TLS/OCSP lifecycle, and backend gateways; panic-lint ratchet reduced from 572 to 567 sites. |

| 2026-11-27 | 0.2.8 multi-wave security & RFC audit (#1310–#1340) | 29 fixes across HTTP/1/2/3 framing, LSAPI `HEAD`/body parity, hop-by-hop header stripping, WebSocket upgrade timeouts, Range parsing, IPv4-mapped IPv6 prefix folding, strict RFC 9111 delta-seconds, `hj-compress` q-value/expires guards, and loopback admin/metrics canonicalization. |

Gates re-run after each round: full suite (3,302 tests at 0.2.8; 3,237 at 0.2.4; 3,171 at 0.2.0; 3,068 at 0.1.10), fast-memo parity, cache xurl/scheme/xhost, h2spec 146/146.

        i   Reporting
Use private responsible disclosure per `SECURITY.md`, not a public issue. Findings reconcile against source and regression tests. Nothing here proves production exploitation, or absence of other vulnerabilities.
