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
    output_schema_path = actor_dir / ".actor" / "output_schema.json"
    dataset_schema_path = actor_dir / ".actor" / "dataset_schema.json"

    for req_file in (actor_json_path, input_schema_path, output_schema_path, dataset_schema_path):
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
    if not actor_cfg.get("output"):
        errors.append(f"{slug}: actor.json missing output schema reference")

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
        out = json.loads(output_schema_path.read_text())
        if out.get("actorOutputSchemaVersion") != 1 or not out.get("title") or "properties" not in out:
            errors.append(f"{slug}: output_schema.json missing required fields (actorOutputSchemaVersion, title, properties)")
    except json.JSONDecodeError as exc:
        errors.append(f"{slug}: invalid output_schema.json ({exc})")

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
# Uses Node.js built-in https module (always installed alongside apify-cli and
# includes Mozilla CA roots, avoiding macOS Python.framework SSL cert errors).
apify_api_helper() {
  local mode="$1"
  local slug="$2"
  APIFY_API_TOKEN="$RESOLVED_TOKEN" node - "$mode" "$slug" "$SCRIPT_DIR" "$SEO_CONFIG" "$DRY_RUN" <<'JS'
const fs = require("fs");
const https = require("https");
const path = require("path");

const [, , mode, slug, rootDir, seoCfgPath, dryRunStr] = process.argv;
const dryRun = dryRunStr === "1";
const token = (process.env.APIFY_API_TOKEN || "").trim();
if (!token) process.exit(0);

const seoCfg = JSON.parse(fs.readFileSync(seoCfgPath, "utf8"));
const entry = seoCfg.actors.find((a) => a.slug === slug);
if (!entry) process.exit(0);

function apiCall(method, apiPath, body) {
  return new Promise((resolve, reject) => {
    const payload = body !== undefined ? JSON.stringify(body) : null;
    const req = https.request(
      {
        hostname: "api.apify.com",
        path: `/v2${apiPath}`,
        method,
        timeout: 20000,
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/json",
          ...(payload
            ? {
                "Content-Type": "application/json",
                "Content-Length": Buffer.byteLength(payload),
              }
            : {}),
        },
      },
      (res) => {
        let raw = "";
        res.on("data", (chunk) => (raw += chunk));
        res.on("end", () => {
          let parsed = {};
          try {
            parsed = raw ? JSON.parse(raw) : {};
          } catch {
            parsed = { raw };
          }
          resolve({ status: res.statusCode || 0, body: parsed });
        });
      }
    );
    req.on("error", reject);
    req.on("timeout", () => req.destroy(new Error("Request timed out")));
    if (payload) req.write(payload);
    req.end();
  });
}

(async () => {
  try {
    const me = await apiCall("GET", "/users/me");
    if (me.status !== 200) {
      console.log(`⚠️  Could not query Apify API user info (HTTP ${me.status}); skipping API sync.`);
      return;
    }
    const username = me.body?.data?.username;
    if (!username) return;

    if (mode === "rename") {
      const legacy = entry.legacySlug;
      if (!legacy || legacy === slug) return;

      const existingNew = await apiCall("GET", `/acts/${username}~${slug}`);
      if (existingNew.status === 200) return; // Already exists under short slug

      const existingOld = await apiCall("GET", `/acts/${username}~${legacy}`);
      if (existingOld.status !== 200) return; // Legacy Actor not found

      if (dryRun) {
        console.log(`[dry-run] Would rename existing Apify Actor: ${username}/${legacy} -> ${username}/${slug}`);
        return;
      }

      const upd = await apiCall("PUT", `/acts/${username}~${legacy}`, { name: slug });
      if (upd.status === 200) {
        console.log(`🔄 Renamed existing Apify Actor in-place: ${username}/${legacy} -> ${username}/${slug}`);
      } else {
        const msg = upd.body?.error?.message || JSON.stringify(upd.body);
        console.log(`⚠️  Could not rename ${username}/${legacy} (HTTP ${upd.status}): ${msg}`);
      }
    } else if (mode === "sync-seo") {
      const actorJsonPath = path.join(rootDir, slug, ".actor", "actor.json");
      const actorJson = JSON.parse(fs.readFileSync(actorJsonPath, "utf8"));
      const payload = {
        title: entry.title,
        description: actorJson.description,
        seoTitle: entry.seoTitle,
        seoDescription: entry.seoDescription,
        defaultRunOptions: {
          build: "latest",
          memoryMbytes: entry.defaultMemoryMbytes || 256,
          timeoutSecs: 300,
        },
      };

      if (dryRun) {
        console.log(`[dry-run] Would sync SEO & 256 MB default memory for ${username}/${slug}`);
        return;
      }

      const upd = await apiCall("PUT", `/acts/${username}~${slug}`, payload);
      if (upd.status === 200) {
        console.log(`✨ Synced SEO metadata & 256 MB default memory for ${username}/${slug}`);
        console.log(`   Store URL: https://apify.com/${username}/${slug}`);
      } else {
        const msg = upd.body?.error?.message || JSON.stringify(upd.body);
        console.log(`⚠️  SEO/memory API sync skipped for ${username}/${slug} (HTTP ${upd.status}): ${msg}`);
      }
    }
  } catch (err) {
    console.log(`⚠️  Apify API helper skipped (${err.message}); continuing with apify push.`);
  }
})();
JS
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

  if (cd "$ACTOR_DIR" && apify push --force); then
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
