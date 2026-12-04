# Apify Actors Portfolio (10 Zero-Risk, High-Margin Python Actors)

A complete portfolio of **10 lightweight, HTTP-only Python Apify Actors** modeled after top-earning Apify Store demand categories—built strictly on **official public APIs, US government open data, and public non-login web pages**.

- **Zero legal/ban risk**: No login/cookie scraping, no CAPTCHA/Cloudflare bypass, no anti-bot evasion, no private PII scraping.
- **Ultra-high profit margin**: Pure HTTP/JSON/HTML (~128–256 MB RAM, zero headless browsers, zero paid proxies). Platform compute costs ~$0.0005–$0.002/run.
- **2026 Pay-Per-Event (PPE) ready**: Every Actor handles `ChargeResult.event_charge_limit_reached` cleanly so you never run unbilled compute past a user's spend cap.
- **MCP AI Agent & Automation ready**: Clean flat schemas with `dataset_schema.json` views for JSON, CSV, Excel, n8n, Make, Clay, Claude, and ChatGPT MCP.

---

## Included Actors (All 10 Folders)

| # | Folder Path | Actor Name | Top Store Pattern | Data Source (100% Public) | Recommended Memory | Recommended PPE Pricing |
| :-: | :--- | :--- | :--- | :--- | :-: | :--- |
| 1 | `wayback-bulk-extractor` | **Wayback Machine & Internet Archive Bulk Extractor** | Archived site / SEO / domain history scrapers | Archive.org CDX API | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 2 | `sec-insider-whale-tracker` | **SEC EDGAR Form 4 Insider Trading & Whale Tracker** | Finance / hedge-fund / SEC filing scrapers | SEC EDGAR Submissions + Form 4 XML | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 3 | `clinical-trials-lead-extractor` | **ClinicalTrials.gov Recruiting Trials & Sponsor Contact Extractor** | B2B healthcare / biotech lead extractors | ClinicalTrials.gov v2 REST API | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 4 | `polymarket-kalshi-tracker` | **Polymarket & Kalshi Prediction Markets Tracker** | Prediction market / Polymarket / Kalshi odds APIs | Polymarket Gamma API + Kalshi Trade API v2 | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 5 | `seo-audit-crawler` | **Technical SEO Audit & 0-100 Page Scorer** | Website SEO audit / meta / broken-link crawlers | Public website HTML (HTTP crawl) | `256 MB` | Start: `$0.005` · Item: `$0.003` (`$3/1K`) |
| 6 | `website-contact-extractor` | **Business Website Contact & Social Links Extractor** | Contact Details Scraper (top B2B lead enrichment) | Public business home/contact/about pages | `256 MB` | Start: `$0.005` · Item: `$0.004` (`$4/1K`) |
| 7 | `hackernews-algolia-scraper` | **Hacker News Search, Show HN & Trends Scraper** | Tech trend / startup launch / Reddit-style monitors | Official HN Algolia Search API | `256 MB` | Start: `$0.005` · Item: `$0.001` (`$1/1K`) |
| 8 | `ios-appstore-reviews-scraper` | **iOS App Store Reviews & Ratings Extractor** | App Store / Play Store review sentiment scrapers | Official Apple iTunes RSS JSON Feed | `256 MB` | Start: `$0.005` · Item: `$0.002` (`$2/1K`) |
| 9 | `rss-feed-news-aggregator` | **RSS, Atom & Google News Feed Aggregator API** | Google News / media monitoring / AI newsletter feeds | Public RSS/Atom & Google News RSS | `256 MB` | Start: `$0.005` · Item: `$0.001` (`$1/1K`) |
| 10 | `openfda-recalls-monitor` | **FDA Food, Drug & Medical Device Recalls Monitor** | Compliance / legal / supply-chain risk monitors | Official US openFDA REST API | `256 MB` | Start: `$0.005` · Item: `$0.003` (`$3/1K`) |

---

## Method A: Deploy All 10 Actors in 1 Command (Fastest!)

Requires Node.js (for `apify-cli`) and your free Apify account API token from [Apify Console → Settings → Integrations](https://console.apify.com/settings/integrations):

```bash
# 1. Clone this repo
git clone https://github.com/juejue-byte/apify-actors.git
cd apify-actors

# 2. Install Apify CLI & log in once
npm install -g apify-cli
apify login

# 3. Push ALL 10 Actors to your Apify account in one shot!
./deploy_all.sh
```

> Tip: You can test first with `./deploy_all.sh --dry-run` or deploy a single Actor with `./deploy_all.sh polymarket-kalshi-tracker`.

---

## Method B: Import From GitHub via Apify Console (No CLI Needed)

Use this if you want Apify to **auto-rebuild directly from GitHub** whenever you push commits:

1. Open [console.apify.com](https://console.apify.com) → **Actors** → **Create new** → **Link Git repository**.
2. Paste `https://github.com/juejue-byte/apify-actors`, set **Branch** to `main`, and set **Folder path** to one of the 10 folder names in the table above (for example `polymarket-kalshi-tracker`).
3. Click **Build**.
4. In **Settings → Run options**, set **Default memory** to `256 MB` (keeps compute near zero and maximizes your profit).
5. Run one quick test with the prefilled input (takes ~3–5 seconds).
6. Open **Publication → Monetization**, choose **Pay per event**, add the two built-in synthetic events (`apify-actor-start` and `apify-default-dataset-item`) using the recommended prices in the table above, and click **Publish to Store**!
