# Wayback Machine & Internet Archive Bulk Extractor

Bulk-extract historical snapshots, capture timestamps, HTTP status codes, content hashes, and optional archived page metadata (**title, meta description, H1/H2 headings, word count, and clean text excerpt**) from **Archive.org's Wayback Machine**.

Built with pure lightweight HTTP (`httpx` + Archive.org CDX API)—**no headless browser, tiny memory footprint (~128 MB RAM), fast runs, and MCP / n8n / Make ready**.

## Use Cases
- **SEO & Expired Domain Research:** Audit historical titles, spam history, and content pivots before buying expired domains.
- **Competitor Pricing & Copy History:** Pull historical `/pricing` or landing page snapshots across years.
- **OSINT & Journalism:** Recover deleted articles, timestamps, and immutable archive links in bulk.
- **AI Agents (MCP):** Give Claude, ChatGPT, or n8n instant historical web memory.

## Input Example
```json
{
  "urls": ["stripe.com/pricing", "example.com"],
  "matchType": "exact",
  "fromYear": 2022,
  "onlyStatus200": true,
  "collapseBy": "digest",
  "maxSnapshotsPerUrl": 10,
  "extractPageMetadata": true
}
```

## Output Example
```json
{
  "inputUrl": "example.com",
  "originalUrl": "https://example.com/",
  "timestamp": "20261115120410",
  "capturedAt": "2026-11-15T12:04:10+00:00",
  "statusCode": 200,
  "mimeType": "text/html",
  "digest": "3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ",
  "byteLength": 1256,
  "waybackUrl": "https://web.archive.org/web/20261115120410/https://example.com/",
  "rawSnapshotUrl": "https://web.archive.org/web/20261115120410id_/https://example.com/",
  "pageTitle": "Example Domain",
  "metaDescription": "",
  "h1Headings": ["Example Domain"],
  "h2Headings": [],
  "wordCount": 28,
  "textExcerpt": "Example Domain This domain is for use in illustrative examples..."
}
```

## Pricing (Pay-Per-Event)
Uses Apify's standard synthetic Pay-Per-Event billing (`apify-actor-start` + `apify-default-dataset-item`) and stops immediately when your run spending limit is reached.
