# Apify Actors Portfolio (10 Zero-Risk, High-Margin Python Actors)

A complete portfolio of **10 lightweight, HTTP-only Python Apify Actors** modeled after top-earning Apify Store demand categories—built strictly on **official public APIs, US government open data, and public non-login web pages**.

- **Zero legal/ban risk**: No login/cookie scraping, no CAPTCHA/Cloudflare bypass, no anti-bot evasion, no private PII scraping.
- **Ultra-high profit margin**: Pure HTTP/JSON/HTML (~128–256 MB RAM, zero headless browsers, zero paid proxies). Platform compute costs ~$0.0005–$0.002/run.
- **SEO-optimized slugs & metadata**: Short, keyword-focused URL slugs (`apify.com/<you>/<slug>`), crisp Store titles, and Google-tuned `seoTitle` (40–50 chars) / `seoDescription` (140–156 chars) in [`actors_seo.json`](./actors_seo.json).
- **2026 Pay-Per-Event (PPE) ready**: Every Actor handles `ChargeResult.event_charge_limit_reached` cleanly so you never run unbilled compute past a user's spend cap.
- **MCP AI Agent & Automation ready**: Clean flat schemas with `dataset_schema.json` views for JSON, CSV, Excel, n8n, Make, Clay, Claude, and ChatGPT MCP.

---

## Included Actors (All 10 Folders)

| # | Folder / URL Slug | Store Title | Data Source (100% Public) | Default Memory | Recommended PPE Pricing |
| :-: | :--- | :--- | :--- | :-: | :--- |
| 1 | `wayback-scraper` | **Wayback Machine Scraper** | Archive.org CDX API | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 2 | `sec-form4-tracker` | **SEC Form 4 Insider Tracker** | SEC EDGAR Submissions + Form 4 XML | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 3 | `clinical-trials-scraper` | **ClinicalTrials.gov Scraper** | ClinicalTrials.gov v2 REST API | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 4 | `polymarket-kalshi` | **Polymarket & Kalshi Tracker** | Polymarket Gamma API + Kalshi Trade API v2 | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 5 | `seo-auditor` | **SEO Audit Crawler** | Public website HTML (HTTP crawl) | `256 MB` | Start: `$0.005` · Item: `$0.003` (`$3/1K`) |
| 6 | `contact-extractor` | **Website Contact Extractor** | Public business home/contact/about pages | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 7 | `hackernews-scraper` | **Hacker News Scraper** | Official HN Algolia Search API | `256 MB` | Start: `$0.005` · Item: `$0.001` (`$1/1K`) |
| 8 | `appstore-reviews` | **App Store Reviews Scraper** | Official Apple iTunes RSS JSON Feed | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 9 | `rss-news-scraper` | **RSS & Google News Scraper** | Public RSS/Atom & Google News RSS | `256 MB` | Start: `$0.005` · Item: `$0.001` (`$1/1K`) |
| 10 | `fda-recalls` | **FDA Recalls Monitor** | Official US openFDA REST API | `256 MB` | Start: `$0.005` · Item: `$0.003` (`$3/1K`) |

---

## Method A: Deploy All 10 Actors in 1 Command (Fastest!)

Requires Node.js (for `apify-cli`), Python 3, and your Apify API token from [Apify Console → Settings → Integrations](https://console.apify.com/settings/integrations):

```bash
# 1. Pull latest changes
git pull origin main

# 2. Install Apify CLI & log in once
npm install -g apify-cli
apify login

# 3. Validate, rename any old long slugs in-place, push all 10, and sync SEO + 256 MB memory!
./deploy_all.sh
```

What `./deploy_all.sh` automatically handles for you:
1. **Local pre-flight schema validation** (catches missing `input_schema.json` descriptions, >300-char descriptions, or bad slugs before uploading).
2. **In-place legacy slug migration** — if you previously pushed any of the older longer slugs (e.g. `openfda-recalls-monitor`), it renames them in-place to the new shorter slugs (e.g. `fda-recalls`) before pushing so you don't end up with duplicate Actors.
3. **`latest` build tagging** — every `.actor/actor.json` now sets `"buildTag": "latest"` so version `1.0` builds are tagged properly.
4. **Automatic SEO & memory sync** — sets Store `title`, Google `seoTitle` (40–50 chars), Google `seoDescription` (140–156 chars), and `defaultRunOptions.memoryMbytes = 256` via the Apify API.

> Tips:
> - Validate locally without logging in: `./deploy_all.sh --validate-only`
> - Preview renames & pushes without changing Apify: `./deploy_all.sh --dry-run`
> - Deploy specific Actor(s) only: `./deploy_all.sh hackernews-scraper rss-news-scraper`

---

## Method B: Import From GitHub via Apify Console (No CLI Needed)

Use this if you want Apify to **auto-rebuild directly from GitHub** whenever you push commits:

1. Open [console.apify.com](https://console.apify.com) → **Actors** → **Create new** → **Link Git repository**.
2. Paste `https://github.com/juejue-byte/apify-actors`, set **Branch** to `main`, and set **Folder path** to one of the 10 short folder names in the table above (for example `polymarket-kalshi`).
3. Set the Actor's **Unique name (URL slug)** to match the folder name (`polymarket-kalshi`) **before** publishing—once published to Apify Store, never change the URL slug.
4. Click **Build**, then in **Settings → Run options**, confirm **Default memory** is `256 MB`.
5. Run one quick smoke test with the prefilled input (takes ~3–5 seconds).
6. Open **Publication → Monetization**, choose **Pay per event**, add the two built-in synthetic events (`apify-actor-start` and `apify-default-dataset-item`) using the recommended prices in the table above, pick categories, and click **Publish to Store**!
