# ClinicalTrials.gov Recruiting Trials & Sponsor Contact Extractor

Extract flat, CRM-ready clinical trial records directly from the official **ClinicalTrials.gov v2 REST API**—including **lead sponsor, phase, enrollment count, central contact name/email/phone, principal investigators, and recruiting site locations**.

## Use Cases
- **Biotech & Pharma B2B Sales:** Pull recruiting trial sponsors and central contact emails into HubSpot, Clay, or Apollo.
- **CRO & Patient Recruitment:** Track newly recruiting Phase 2/3 studies by condition and country on a daily schedule.
- **Competitive Intelligence & AI Agents (MCP):** Monitor competitor drug pipelines (`GLP-1`, `oncology`, `CAR-T`) with zero browser overhead.

## Input Example
```json
{
  "condition": "obesity",
  "intervention": "semaglutide",
  "location": "United States",
  "statuses": ["RECRUITING"],
  "onlyWithEmail": true,
  "maxResults": 50
}
```

## Pricing (Pay-Per-Event)
Uses Apify's synthetic Pay-Per-Event billing (`apify-actor-start` + `apify-default-dataset-item`) with automatic budget-cap protection.
