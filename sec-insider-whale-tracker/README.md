# SEC EDGAR Form 4 Insider Trading & Whale Tracker

Extract real-time **SEC Form 4 insider stock buys and sells** directly from official SEC EDGAR XML filings—no paid financial API key, no browser overhead, and zero proxy cost.

## Features
- **Ticker-to-CIK auto-resolution** across all US public companies.
- **Exact Form 4 XML parsing:** insider name, title (`CEO`, `CFO`, `Director`, `10% Owner`), open-market buy (`P`) vs. sale (`S`), share count, execution price, total USD value, post-trade share count, and direct SEC filing link.
- **Whale & Buy-Only Filtering:** Filter exclusively for open-market purchases (`buys_only`) and minimum dollar size (e.g., `$100,000+`).
- **Scheduled & MCP Ready:** Built for hourly/daily quant pipelines, n8n/Discord/Slack alerts, and AI finance agents.

## Input Example
```json
{
  "tickers": ["NVDA", "AAPL", "PLTR"],
  "transactionFilter": "buys_and_sales",
  "daysBack": 60,
  "minTradeValueUsd": 50000,
  "maxFilingsPerTicker": 15
}
```

## Output Example
```json
{
  "ticker": "NVDA",
  "companyName": "NVIDIA CORP",
  "cik": 1045810,
  "filingDate": "2026-11-28",
  "transactionDate": "2026-11-26",
  "insiderName": "HUANG JEN HSUN",
  "insiderTitle": "President and CEO / Director",
  "transactionCode": "S",
  "transactionLabel": "Open-Market Sale",
  "shares": 75000.0,
  "pricePerShare": 142.35,
  "totalValueUsd": 10676250.0,
  "sharesOwnedAfter": 75420000.0,
  "ownershipType": "Direct",
  "filingUrl": "https://www.sec.gov/Archives/edgar/data/1045810/..."
}
```

## Pricing (Pay-Per-Event)
Uses Apify's synthetic Pay-Per-Event billing (`apify-actor-start` + `apify-default-dataset-item`) and halts cleanly when your run budget cap is reached.
