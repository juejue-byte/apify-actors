#!/usr/bin/env bash
set -euo pipefail

# One-command batch deployer for all 10 legal, high-margin Apify Actors.
#
# What this script does:
#   1. Validates .actor/actor.json, input_schema.json, and dataset_schema.json locally
#   2. Renames any previously deployed legacy long-slug Actors in-place (zero duplicates)
#   3. Pushes each Actor via `apify push` (tagging version 1.0 builds as `latest`)
#   4. Syncs Store title, Google SEO title/description, and 256 MB default memory via Apify API
#
# Usage:
#   ./deploy_all.sh                              # Validate, migrate old slugs, push & sync SEO for all 10
#   ./deploy_all.sh --dry-run                    # Validate & preview actions without pushing
#   ./deploy_all.sh --validate-only              # Validate all local schemas (no Apify login required)
#   ./deploy_all.sh --no-rename                  # Skip renaming legacy slugs on Apify
#   ./deploy_all.sh hackernews-scraper fda-recalls  # Deploy only specific Actor folder(s)
#
# Prerequisites:
#   1. npm install -g apify-cli
#   2. apify login   (OR export APIFY_TOKEN="apify_api_...")

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SEO_CONFIG="${SCRIPT_DIR}/actors_seo.json"

ALL_ACTORS=(
  "wayback-scraper"
  "sec-form4-tracker"
  "clinical-trials-scraper"
  "polymarket-kalshi"
  "seo-auditor"
  "contact-extractor"
  "hackernews-scraper"
  "appstore-reviews"
  "rss-news-scraper"
  "fda-recalls"
)

DRY_RUN=0
VALIDATE_ONLY=0
NO_RENAME=0
SELECTED=()

for arg in "$@"; do
  case "$arg" in
    --dry-run)       DRY_RUN=1 ;;
    --validate-only) VALIDATE_ONLY=1 ;;
    --no-rename)     NO_RENAME=1 ;;
    *)               SELECTED+=("$arg") ;;
  esac
done

if [[ ${#SELECTED[@]} -eq 0 ]]; then
  TARGETS=("${ALL_ACTORS[@]}")
else
  TARGETS=("${SELECTED[@]}")
fi

# ---------------------------------------------------------------------------
# 1. Local pre-flight validation (catches Apify schema errors before upload)
# ---------------------------------------------------------------------------
echo "🔍 Running local pre-flight schema validation..."
python3 - "$SCRIPT_DIR" "$SEO_CONFIG" "${TARGETS[@]}" <<'PY'
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
seo_cfg = json.loads(Path(sys.argv[2]).read_text())
seo_map = {a["slug"]: a for a in seo_cfg["actors"]}
targets = sys.argv[3:]

errors = []
for slug in targets:
    actor_dir = root / slug
    if not actor_dir.is_dir():
        errors.append(f"{slug}: directory not found")
        continue

    actor_json_path = actor_dir / ".actor" / "actor.json"
    input_schema_path = actor_dir / ".actor" / "input_schema.json"
    dataset_schema_path = actor_dir / ".actor" / "dataset_schema.json"

    for req_file in (actor_json_path, input_schema_path, dataset_schema_path):
        if not req_file.is_file():
            errors.append(f"{slug}: missing {req_file.relative_to(root)}")

    if not actor_json_path.is_file() or not input_schema_path.is_file():
        continue

    try:
        actor_cfg = json.loads(actor_json_path.read_text())
    except json.JSONDecodeError as exc:
        errors.append(f"{slug}: invalid actor.json ({exc})")
        continue

    name = actor_cfg.get("name", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", name):
        errors.append(f"{slug}: invalid actor name '{name}'")
    if name != slug:
        errors.append(f"{slug}: actor.json name '{name}' does not match folder '{slug}'")
    desc = actor_cfg.get("description", "")
    if len(desc) > 300:
        errors.append(f"{slug}: actor.json description is {len(desc)} chars (max 300)")
    if not actor_cfg.get("buildTag"):
        errors.append(f"{slug}: actor.json missing buildTag (should be 'latest')")

    try:
        inp = json.loads(input_schema_path.read_text())
    except json.JSONDecodeError as exc:
        errors.append(f"{slug}: invalid input_schema.json ({exc})")
        continue

    for prop, spec in inp.get("properties", {}).items():
        for field in ("title", "type", "description"):
            if not spec.get(field):
                errors.append(f"{slug}: input_schema property '{prop}' missing required '{field}'")
        if spec.get("type") in ("string", "array") and not spec.get("editor"):
            errors.append(f"{slug}: input_schema property '{prop}' missing 'editor'")
        if "enum" in spec and "enumTitles" in spec and len(spec["enum"]) != len(spec["enumTitles"]):
            errors.append(f"{slug}: input_schema property '{prop}' enum/enumTitles length mismatch")

    try:
        json.loads(dataset_schema_path.read_text())
    except json.JSONDecodeError as exc:
        errors.append(f"{slug}: invalid dataset_schema.json ({exc})")

    if slug in seo_map:
        st = seo_map[slug]["seoTitle"]
        sd = seo_map[slug]["seoDescription"]
        if not (35 <= len(st) <= 60):
            errors.append(f"{slug}: seoTitle length {len(st)} outside recommended 40-50 chars")
        if not (120 <= len(sd) <= 160):
            errors.append(f"{slug}: seoDescription length {len(sd)} outside recommended 140-156 chars")

if errors:
    print("❌ Schema validation failed:")
    for e in errors:
        print(f"   - {e}")
    sys.exit(1)

print(f"✅ All {len(targets)} Actor schema(s) passed local validation.")
PY

if [[ "$VALIDATE_ONLY" -eq 1 ]]; then
  exit 0
fi

# ---------------------------------------------------------------------------
# 2. Verify Apify CLI & authentication
# ---------------------------------------------------------------------------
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

# Resolve API token for optional in-place rename & SEO/memory sync (never printed)
RESOLVED_TOKEN="${APIFY_TOKEN:-}"
if [[ -z "$RESOLVED_TOKEN" ]]; then
  RESOLVED_TOKEN="$(apify auth token 2>/dev/null | tr -d '\r\n' || true)"
fi
if [[ -z "$RESOLVED_TOKEN" && -f "${HOME}/.apify/auth.json" ]]; then
  RESOLVED_TOKEN="$(python3 -c 'import json, os; d=json.load(open(os.path.expanduser("~/.apify/auth.json"))); print(d.get("token",""))' 2>/dev/null || true)"
fi

HAS_VALIDATE_CMD=0
if apify validate-schema --help >/dev/null 2>&1; then
  HAS_VALIDATE_CMD=1
fi

# Helper: rename legacy slug OR sync SEO/memory via Apify REST API v2
apify_api_helper() {
  local mode="$1"
  local slug="$2"
  APIFY_API_TOKEN="$RESOLVED_TOKEN" python3 - "$mode" "$slug" "$SCRIPT_DIR" "$SEO_CONFIG" "$DRY_RUN" <<'PY'
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

mode, slug, root_str, seo_cfg_path, dry_run_str = sys.argv[1:6]
dry_run = dry_run_str == "1"
token = os.environ.get("APIFY_API_TOKEN", "").strip()
if not token:
    sys.exit(0)

seo_entries = {a["slug"]: a for a in json.loads(Path(seo_cfg_path).read_text())["actors"]}
entry = seo_entries.get(slug)
if not entry:
    sys.exit(0)

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

def api_call(method: str, path: str, body=None):
    url = f"https://api.apify.com/v2{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="ignore")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"raw": raw}
        return err.code, parsed

status, me = api_call("GET", "/users/me")
if status != 200:
    print(f"⚠️  Could not query Apify API user info (HTTP {status}); skipping API sync.")
    sys.exit(0)
username = me.get("data", {}).get("username")
if not username:
    sys.exit(0)

if mode == "rename":
    legacy = entry.get("legacySlug")
    if not legacy or legacy == slug:
        sys.exit(0)
    new_status, _ = api_call("GET", f"/acts/{username}~{slug}")
    if new_status == 200:
        sys.exit(0)  # Already exists under new short slug
    old_status, _ = api_call("GET", f"/acts/{username}~{legacy}")
    if old_status != 200:
        sys.exit(0)  # Legacy Actor does not exist
    if dry_run:
        print(f"[dry-run] Would rename existing Apify Actor: {username}/{legacy} -> {username}/{slug}")
        sys.exit(0)
    upd_status, upd_body = api_call("PUT", f"/acts/{username}~{legacy}", {"name": slug})
    if upd_status == 200:
        print(f"🔄 Renamed existing Apify Actor in-place: {username}/{legacy} -> {username}/{slug}")
    else:
        msg = upd_body.get("error", {}).get("message", upd_body)
        print(f"⚠️  Could not rename {username}/{legacy} (HTTP {upd_status}): {msg}")

elif mode == "sync-seo":
    actor_json = json.loads((Path(root_str) / slug / ".actor" / "actor.json").read_text())
    payload = {
        "title": entry["title"],
        "description": actor_json["description"],
        "seoTitle": entry["seoTitle"],
        "seoDescription": entry["seoDescription"],
        "defaultRunOptions": {
            "build": "latest",
            "memoryMbytes": entry.get("defaultMemoryMbytes", 256),
            "timeoutSecs": 300,
        },
    }
    if dry_run:
        print(f"[dry-run] Would sync SEO & 256 MB default memory for {username}/{slug}")
        sys.exit(0)
    upd_status, upd_body = api_call("PUT", f"/acts/{username}~{slug}", payload)
    if upd_status == 200:
        print(f"✨ Synced SEO metadata & 256 MB default memory for {username}/{slug}")
        print(f"   Store URL: https://apify.com/{username}/{slug}")
    else:
        msg = upd_body.get("error", {}).get("message", upd_body)
        print(f"⚠️  SEO/memory API sync skipped for {username}/{slug} (HTTP {upd_status}): {msg}")
PY
}

# ---------------------------------------------------------------------------
# 3. Deploy each Actor
# ---------------------------------------------------------------------------
SUCCEEDED=()
FAILED=()

for actor in "${TARGETS[@]}"; do
  ACTOR_DIR="${SCRIPT_DIR}/${actor}"
  if [[ ! -d "$ACTOR_DIR" || ! -f "${ACTOR_DIR}/.actor/actor.json" ]]; then
    echo "⚠️  Skipping '${actor}' (missing .actor/actor.json)"
    FAILED+=("$actor")
    continue
  fi

  if [[ "$NO_RENAME" -eq 0 && -n "$RESOLVED_TOKEN" ]]; then
    apify_api_helper "rename" "$actor"
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] Would push: ${actor}"
    if [[ -n "$RESOLVED_TOKEN" ]]; then
      apify_api_helper "sync-seo" "$actor"
    fi
    SUCCEEDED+=("$actor")
    continue
  fi

  echo "============================================================"
  echo "🚀 Pushing Actor: ${actor}"
  echo "============================================================"

  if [[ "$HAS_VALIDATE_CMD" -eq 1 ]]; then
    if ! (cd "$ACTOR_DIR" && apify validate-schema); then
      echo "❌ Schema validation failed via Apify CLI: ${actor}"
      FAILED+=("$actor")
      echo ""
      continue
    fi
  fi

  if (cd "$ACTOR_DIR" && apify push); then
    if [[ -n "$RESOLVED_TOKEN" ]]; then
      apify_api_helper "sync-seo" "$actor"
    else
      echo "ℹ️  No API token exposed to script; set Default memory (256 MB) & SEO fields in Console if needed."
    fi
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
echo "  1. Run one quick smoke test on each Actor using the prefilled input (~3-5s)"
echo "  2. Open Publication -> Monetization -> Pay per event"
echo "     (apify-actor-start + apify-default-dataset-item)"
echo "  3. Set Categories & click Publish to Apify Store!"
