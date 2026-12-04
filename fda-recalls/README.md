# FDA Food, Drug & Medical Device Recalls Monitor (openFDA API)

Extract real-time US FDA recall enforcement reports across **Food**, **Pharmaceutical Drugs**, and **Medical Devices** directly from the official public **openFDA REST API** (`api.fda.gov`).

## Why Use This Actor?
- **100% Official US Government Data**: Queries `api.fda.gov/{food|drug|device}/enforcement.json` directly—no browser automation, no proxies, no login, zero breakage.
- **High-Value Compliance & Risk Alerts**: Filter instantly by **Class I / Class II / Class III** severity, US state, status (`Ongoing`, `Completed`, `Terminated`), or keyword (e.g., `Listeria`, `undeclared`, `peanut`, `insulin`).
- **Ready for Automation & AI Agents**: Exports clean, normalized ISO dates and structured columns to JSON, CSV, Excel, n8n, Make, Zapier, Slack alerts, and MCP AI agents.

## Use Cases
- **Food & Retail QA Teams**: Automated daily Slack/email alerts when suppliers or ingredients hit Class I/II recalls.
- **Healthcare & Pharmacy Compliance**: Monitor drug lot numbers, NDCs, and medical device recalls.
- **Legal & Insurance Analysts**: Track recalls by recalling firm, state, and distribution pattern.
- **AI Newsletters & Media Monitoring**: Feed freshly published FDA enforcement actions directly into LLM pipelines.

## Recommended Settings
- **Memory**: `256 MB` (lightweight pure-HTTP Python Actor)
- **Pricing**: Pay-Per-Event (`apify-actor-start` + `apify-default-dataset-item`)
