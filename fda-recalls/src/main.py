from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

OPENFDA_BASE = "https://api.fda.gov"
VALID_CATEGORIES = ("food", "drug", "device")
PAGE_SIZE = 100


def _format_fda_date(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s


def _escape_query_term(text: str) -> str:
    cleaned = text.strip().replace('"', "").replace("\\", "")
    return f'"{cleaned}"' if " " in cleaned else cleaned


def _build_search_query(
    keyword: str,
    classification: str,
    state: str,
    status: str,
) -> str:
    clauses: list[str] = []
    if classification and classification != "all":
        clauses.append(f'classification:"{classification}"')
    if state:
        clauses.append(f'state:"{state.strip().upper()}"')
    if status and status != "all":
        clauses.append(f'status:"{status}"')
    if keyword:
        term = _escape_query_term(keyword)
        clauses.append(
            f"(product_description:{term} OR reason_for_recall:{term} OR recalling_firm:{term})"
        )
    return " AND ".join(clauses)


def _normalize_record(category: str, rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "category": category,
        "recallNumber": rec.get("recall_number", ""),
        "eventId": rec.get("event_id", ""),
        "reportDate": _format_fda_date(rec.get("report_date")),
        "recallInitiationDate": _format_fda_date(rec.get("recall_initiation_date")),
        "centerClassificationDate": _format_fda_date(rec.get("center_classification_date")),
        "terminationDate": _format_fda_date(rec.get("termination_date")),
        "classification": rec.get("classification", ""),
        "status": rec.get("status", ""),
        "voluntaryMandated": rec.get("voluntary_mandated", ""),
        "recallingFirm": rec.get("recalling_firm", ""),
        "city": rec.get("city", ""),
        "state": rec.get("state", ""),
        "country": rec.get("country", ""),
        "productType": rec.get("product_type", ""),
        "productDescription": rec.get("product_description", ""),
        "reasonForRecall": rec.get("reason_for_recall", ""),
        "productQuantity": rec.get("product_quantity", ""),
        "distributionPattern": rec.get("distribution_pattern", ""),
        "codeInfo": rec.get("code_info", ""),
        "initialFirmNotification": rec.get("initial_firm_notification", ""),
    }


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}

        raw_categories = actor_input.get("categories") or ["food", "drug"]
        if isinstance(raw_categories, str):
            raw_categories = [raw_categories]
        categories = [c.lower() for c in raw_categories if str(c).lower() in VALID_CATEGORIES]
        if not categories:
            categories = ["food", "drug"]

        keyword = str(actor_input.get("keyword") or "").strip()
        classification = str(actor_input.get("classification") or "all").strip()
        state = str(actor_input.get("state") or "").strip().upper()
        status = str(actor_input.get("status") or "all").strip()
        max_per_category = max(1, min(1000, int(actor_input.get("maxResultsPerCategory") or 50)))

        search_query = _build_search_query(keyword, classification, state, status)
        Actor.log.info(
            f"Fetching FDA recalls for categories={categories}, search={search_query or 'ALL'}, "
            f"maxResultsPerCategory={max_per_category}"
        )

        headers = {
            "User-Agent": "ApifyOpenFDARecallsMonitor/1.0 (https://apify.com)",
            "Accept": "application/json",
        }

        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(headers=headers, timeout=30.0, follow_redirects=True) as client:
            for category in categories:
                if limit_reached:
                    break

                endpoint = f"{OPENFDA_BASE}/{category}/enforcement.json"
                fetched_for_cat = 0
                skip = 0

                while fetched_for_cat < max_per_category and not limit_reached:
                    batch_limit = min(PAGE_SIZE, max_per_category - fetched_for_cat)
                    params: dict[str, Any] = {
                        "limit": batch_limit,
                        "skip": skip,
                        "sort": "report_date:desc",
                    }
                    if search_query:
                        params["search"] = search_query

                    try:
                        resp = await client.get(endpoint, params=params)
                    except httpx.HTTPError as exc:
                        Actor.log.warning(f"Network error querying {endpoint}: {exc}")
                        break

                    if resp.status_code == 404:
                        Actor.log.info(f"No matching FDA {category} recalls found for current filter.")
                        break
                    if resp.status_code == 429:
                        Actor.log.warning(f"openFDA rate limit hit on {category}; backing off 2s...")
                        await asyncio.sleep(2.0)
                        resp = await client.get(endpoint, params=params)
                    if resp.status_code != 200:
                        Actor.log.warning(
                            f"openFDA returned HTTP {resp.status_code} for {category}: {resp.text[:200]}"
                        )
                        break

                    payload = resp.json()
                    results = payload.get("results") or []
                    if not results:
                        break

                    for raw_rec in results:
                        item = _normalize_record(category, raw_rec)
                        charge_result = await Actor.push_data(item)
                        total_pushed += 1
                        fetched_for_cat += 1

                        if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                            Actor.log.info("Pay-per-event charge limit reached; stopping cleanly.")
                            limit_reached = True
                            break

                        if fetched_for_cat >= max_per_category:
                            break

                    total_available = (
                        payload.get("meta", {}).get("results", {}).get("total", 0)
                    )
                    skip += len(results)
                    if skip >= total_available or len(results) < batch_limit:
                        break

                    await asyncio.sleep(0.25)

                Actor.log.info(f"Category '{category}': pushed {fetched_for_cat} recall reports.")

        Actor.log.info(f"Finished openFDA recalls run. Total records pushed: {total_pushed}")
