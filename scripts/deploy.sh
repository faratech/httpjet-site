#!/usr/bin/env bash
# Build -> deploy to Cloudflare Pages -> purge edge cache -> validate sitemap -> IndexNow ping.
set -euo pipefail
cd "$(dirname "$0")/.."
# One build: site_build.py runs docs-src/build.py itself, then lays the site pages, the /performance/
# section and the docs chrome over it and writes .wrangler/site. The gate stops the release if an
# old URL or deep link would break, a link is dead, or indexing/analytics/CSP are wrong.
python3 docs-src/site_build.py --production
# every earlier bundle kept in .wrangler/baseline-* must still resolve too (URLs and deep links)
OLD="--old .wrangler/dist"
for b in .wrangler/baseline-*; do [ -d "$b" ] && OLD="$OLD --old $b"; done
python3 docs-src/site/check_site.py .wrangler/site $OLD --production
source /web/.env
CLOUDFLARE_API_KEY="$CLOUDFLARE_GLOBAL_TOKEN" CLOUDFLARE_EMAIL="$CLOUDFLARE_EMAIL" \
  npx wrangler pages deploy .wrangler/site --project-name httpjet-site --branch main --commit-dirty=true
curl -fsS -X POST "https://api.cloudflare.com/client/v4/zones/eca70844e857e4536077875d442b2d79/purge_cache" \
  -H "X-Auth-Email: $CLOUDFLARE_EMAIL" -H "X-Auth-Key: $CLOUDFLARE_GLOBAL_TOKEN" \
  -H "Content-Type: application/json" --data '{"purge_everything":true}' >/dev/null
sleep 30
python3 scripts/validate_sitemap.py --live
python3 scripts/indexnow.py
