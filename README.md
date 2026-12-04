# Apify Actors Portfolio

Lightweight, HTTP-only, high-margin Python Apify Actors built for **Pay-Per-Event (PPE)** monetization, **MCP AI agents**, and **n8n / Make / Clay** workflows.

## Included Actors (Import each folder directly in Apify Console)

| Folder Path | Actor | Target API | Recommended PPE Pricing |
| :--- | :--- | :--- | :--- |
| `wayback-bulk-extractor` | **Wayback Machine & Internet Archive Bulk Extractor** | Archive.org CDX API | `apify-actor-start`: \$0.005 · `apify-default-dataset-item`: \$0.002 (\$2/1K) |
| `sec-insider-whale-tracker` | **SEC EDGAR Form 4 Insider Trading & Whale Tracker** | SEC EDGAR Submissions + Form 4 XML | `apify-actor-start`: \$0.005 · `apify-default-dataset-item`: \$0.004 (\$4/1K) |
| `clinical-trials-lead-extractor` | **ClinicalTrials.gov Recruiting Trials & Sponsor Contact Extractor** | ClinicalTrials.gov v2 API | `apify-actor-start`: \$0.005 · `apify-default-dataset-item`: \$0.004 (\$4/1K) |

## How to Import Into Apify Console (2 Minutes per Actor)
1. Open [console.apify.com](https://console.apify.com) → **Actors** → **Create new** → **Link Git repository**.
2. Paste this GitHub repo URL, Branch: `main`, and set **Folder path** to one of the folders above (e.g., `wayback-bulk-extractor`).
3. Click **Build**, run one quick test with the prefilled input, then open **Publication** → **Monetization** → **Pay per event** and publish to Apify Store!
