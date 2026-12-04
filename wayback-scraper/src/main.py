"""Wayback Machine & Internet Archive Bulk Extractor Apify Actor."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from apify import Actor
from bs4 import BeautifulSoup

CDX_API_URL = "https://web.archive.org/cdx/search/cdx"
USER_AGENT = "WaybackBulkExtractorActor/1.0 (+https://apify.com)"


def format_timestamp(ts: str) -> str:
    """Convert YYYYMMDDhhmmss timestamp to ISO-8601 UTC string."""
    if len(ts) >= 14:
        try:
            dt = datetime.strptime(ts[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            pass
    return ts


def parse_html_metadata(html: str) -> dict[str, Any]:
    """Extract clean title, meta description, H1/H2 headings, and plain text excerpt."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta_desc = ""
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_tag and meta_tag.get("content"):
        meta_desc = str(meta_tag["content"]).strip()

    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1")[:5] if h.get_text(strip=True)]
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2")[:8] if h.get_text(strip=True)]

    raw_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    words = raw_text.split()
    return {
        "pageTitle": title[:300],
        "metaDescription": meta_desc[:500],
        "h1Headings": h1s,
        "h2Headings": h2s,
        "wordCount": len(words),
        "textExcerpt": raw_text[:1500],
    }


async def fetch_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: list[tuple[str, str]] | None = None,
    retries: int = 3,
) -> httpx.Response | None:
    """Perform polite HTTP GET with exponential backoff for Archive.org rate limits."""
    for attempt in range(retries):
        try:
            resp = await client.get(url, params=params, follow_redirects=True)
            if resp.status_code in (429, 502, 503, 504):
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except httpx.HTTPError as exc:
            if attempt == retries - 1:
                Actor.log.warning(f"Request failed after {retries} attempts for {url}: {exc}")
                return None
            await asyncio.sleep(1.2 * (attempt + 1))
    return None


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        urls = [str(u).strip() for u in (actor_input.get("urls") or []) if str(u).strip()]
        if not urls:
            await Actor.fail(status_message="Input must include at least one URL in `urls`.")
            return

        match_type = str(actor_input.get("matchType") or "exact")
        from_year = actor_input.get("fromYear")
        to_year = actor_input.get("toYear")
        only_200 = bool(actor_input.get("onlyStatus200", True))
        collapse_by = str(actor_input.get("collapseBy") or "digest")
        max_per_url = max(1, min(int(actor_input.get("maxSnapshotsPerUrl") or 25), 5000))
        extract_meta = bool(actor_input.get("extractPageMetadata", False))

        Actor.log.info(
            f"Starting Wayback extraction for {len(urls)} URL(s) | matchType={match_type} | "
            f"maxPerUrl={max_per_url} | extractMeta={extract_meta}"
        )

        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(30.0, connect=10.0),
        ) as client:
            for raw_url in urls:
                if limit_reached:
                    break

                # Negative limit returns the most recent N snapshots first from CDX API
                params: list[tuple[str, str]] = [
                    ("url", raw_url),
                    ("output", "json"),
                    ("matchType", match_type),
                    ("fl", "timestamp,original,mimetype,statuscode,digest,length"),
                    ("limit", str(-max_per_url)),
                ]
                if from_year:
                    params.append(("from", f"{int(from_year)}0101"))
                if to_year:
                    params.append(("to", f"{int(to_year)}1231"))
                if only_200:
                    params.append(("filter", "statuscode:200"))
                if collapse_by and collapse_by != "none":
                    params.append(("collapse", collapse_by))

                resp = await fetch_with_retry(client, CDX_API_URL, params=params)
                if resp is None:
                    continue

                try:
                    rows = resp.json()
                except ValueError:
                    Actor.log.warning(f"Non-JSON CDX response for {raw_url}")
                    continue

                if not isinstance(rows, list) or len(rows) <= 1:
                    Actor.log.info(f"No snapshots found for {raw_url}")
                    continue

                header = rows[0]
                data_rows = list(reversed(rows[1:]))  # newest first
                Actor.log.info(f"Found {len(data_rows)} snapshot(s) for {raw_url}")

                for row in data_rows:
                    if len(row) != len(header):
                        continue
                    rec = dict(zip(header, row))
                    ts = str(rec.get("timestamp") or "")
                    original = str(rec.get("original") or raw_url)
                    status_raw = str(rec.get("statuscode") or "")
                    length_raw = str(rec.get("length") or "")

                    # id_ modifier serves raw archived HTML without Wayback toolbar wrapper
                    raw_wayback_url = f"https://web.archive.org/web/{ts}id_/{original}"
                    browse_wayback_url = f"https://web.archive.org/web/{ts}/{original}"

                    item: dict[str, Any] = {
                        "inputUrl": raw_url,
                        "originalUrl": original,
                        "timestamp": ts,
                        "capturedAt": format_timestamp(ts),
                        "statusCode": int(status_raw) if status_raw.isdigit() else None,
                        "mimeType": rec.get("mimetype") or "",
                        "digest": rec.get("digest") or "",
                        "byteLength": int(length_raw) if length_raw.isdigit() else None,
                        "waybackUrl": browse_wayback_url,
                        "rawSnapshotUrl": raw_wayback_url,
                    }

                    if extract_meta and "html" in str(item["mimeType"]).lower():
                        page_resp = await fetch_with_retry(client, raw_wayback_url, retries=2)
                        if page_resp is not None and page_resp.text:
                            item.update(parse_html_metadata(page_resp.text))
                        await asyncio.sleep(0.35)

                    charge_result = await Actor.push_data(item)
                    total_pushed += 1
                    if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                        Actor.log.info("User spending limit reached; stopping cleanly.")
                        limit_reached = True
                        break

                await asyncio.sleep(0.25)

        Actor.log.info(f"Completed cleanly. Total snapshots pushed: {total_pushed}")
