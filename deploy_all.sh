#!/usr/bin/env bash
set -euo pipefail

# One-command batch deployer for all 10 legal, high-margin Apify Actors.
#
# Usage:
#   ./deploy_all.sh                     # Deploy all 10 Actors to your Apify account
#   ./deploy_all.sh --dry-run           # Verify auth and list Actors without pushing
#   ./deploy_all.sh seo-audit-crawler   # Deploy only specific Actor folder(s)
#
# Prerequisites:
#   1. npm install -g apify-cli
#   2. apify login   (OR export APIFY_TOKEN="apify_api_...")

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ALL_ACTORS=(
  "wayback-bulk-extractor"
  "sec-insider-whale-tracker"
  "clinical-trials-lead-extractor"
  "polymarket-kalshi-tracker"
  "seo-audit-crawler"
  "website-contact-extractor"
  "hackernews-algolia-scraper"
  "ios-appstore-reviews-scraper"
  "rss-feed-news-aggregator"
  "openfda-recalls-monitor"
)

DRY_RUN=0
SELECTED=()

for arg in "$@"; do
  if [[ "$arg" == "--dry-run" ]]; then
    DRY_RUN=1
  else
    SELECTED+=("$arg")
  fi
done

if [[ ${#SELECTED[@]} -eq 0 ]]; then
  TARGETS=("${ALL_ACTORS[@]}")
else
  TARGETS=("${SELECTED[@]}")
fi

if ! command -v apify >/dev/null 2>&1; then
  echo "❌ 'apify' CLI not found."
  echo "   Install it with:  npm install -g apify-cli"
  exit 1
fi

if [[ -n "${APIFY_TOKEN:-}" ]]; then
  echo "🔑 Using APIFY_TOKEN from environment..."
  apify login --token "$APIFY_TOKEN" >/dev/null 2>&1 || true
fi

if ! apify info >/dev/null 2>&1; then
  echo "❌ Not logged in to Apify CLI."
  echo "   Run 'apify login' (or export APIFY_TOKEN=apify_api_...) and retry."
  exit 1
fi

echo "✅ Authenticated with Apify CLI:"
apify info
echo ""

SUCCEEDED=()
FAILED=()

for actor in "${TARGETS[@]}"; do
  ACTOR_DIR="${SCRIPT_DIR}/${actor}"
  if [[ ! -d "$ACTOR_DIR" || ! -f "${ACTOR_DIR}/.actor/actor.json" ]]; then
    echo "⚠️  Skipping '${actor}' (missing .actor/actor.json)"
    FAILED+=("$actor")
    continue
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] Would push: ${actor}"
    SUCCEEDED+=("$actor")
    continue
  fi

  echo "============================================================"
  echo "🚀 Pushing Actor: ${actor}"
  echo "============================================================"
  if (cd "$ACTOR_DIR" && apify push --no-prompt); then
    echo "✅ Deployed: ${actor}"
    SUCCEEDED+=("$actor")
  else
    echo "❌ Failed: ${actor}"
    FAILED+=("$actor")
  fi
  echo ""
done

echo "============================================================"
echo "Deployment Summary: ${#SUCCEEDED[@]} succeeded, ${#FAILED[@]} failed"
if [[ ${#SUCCEEDED[@]} -gt 0 ]]; then
  echo "  ✅ Succeeded: ${SUCCEEDED[*]}"
fi
if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "  ❌ Failed:    ${FAILED[*]}"
  exit 1
fi
echo ""
echo "Next step (in console.apify.com):"
echo "  For each Actor -> Settings: set Default memory to 256 MB"
echo "  -> Publication -> Monetization -> Pay per event (apify-actor-start + apify-default-dataset-item)"
echo "  -> Publish to Apify Store!"
