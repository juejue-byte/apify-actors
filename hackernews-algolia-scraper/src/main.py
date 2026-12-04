"""Hacker News Search, Show HN & Trends Scraper Apify Actor (Official Algolia API)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from apify import Actor

USER_AGENT = "HackerNewsAlgoliaActor/1.0 (+https://apify.com)"


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        query = str(actor_input.get("query") or "").strip()
        feed_type = str(actor_input.get("feedType") or "story")
        sort_by = str(actor_input.get("sortBy") or "date")
        days_back = max(0, int(actor_input.get("daysBack") or 0))
        min_points = max(0, int(actor_input.get("minPoints") or 0))
        max_results = max(1, min(int(actor_input.get("maxResults") or 50), 2000))

        endpoint = (
            "https://hn.algolia.com/api/v1/search_by_date"
            if sort_by == "date"
            else "https://hn.algolia.com/api/v1/search"
        )

        numeric_filters: list[str] = []
        if days_back > 0:
            since_ts = int(time.time()) - days_back * 86400
            numeric_filters.append(f"created_at_i>{since_ts}")
        if min_points > 0 and feed_type != "comment":
            numeric_filters.append(f"points>={min_points}")

        total_pushed = 0
        page = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(20.0, connect=8.0),
        ) as client:
            while total_pushed < max_results and not limit_reached:
                hits_per_page = min(100, max_results - total_pushed)
                params: dict[str, Any] = {
                    "tags": feed_type,
                    "hitsPerPage": hits_per_page,
                    "page": page,
                }
                if query:
                    params["query"] = query
                if numeric_filters:
                    params["numericFilters"] = ",".join(numeric_filters)

                resp = await client.get(endpoint, params=params)
                resp.raise_for_status()
                payload = resp.json()
                hits = payload.get("hits") or []
                if not hits:
                    break

                for h in hits:
                    if total_pushed >= max_results or limit_reached:
                        break
                    oid = str(h.get("objectID") or "")
                    item = {
                        "objectId": oid,
                        "title": h.get("title") or h.get("story_title") or "",
                        "url": h.get("url") or h.get("story_url") or "",
                        "hnUrl": f"https://news.ycombinator.com/item?id={oid}" if oid else "",
                        "author": h.get("author") or "",
                        "points": h.get("points") or 0,
                        "numComments": h.get("num_comments") or 0,
                        "createdAt": h.get("created_at") or "",
                        "storyText": (h.get("story_text") or h.get("comment_text") or "")[:1500],
                        "tags": h.get("_tags") or [],
                    }
                    charge_result = await Actor.push_data(item)
                    total_pushed += 1
                    if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                        limit_reached = True
                        break

                nb_pages = int(payload.get("nbPages") or 0)
                page += 1
                if page >= nb_pages:
                    break
                await asyncio.sleep(0.1)

        Actor.log.info(f"Completed cleanly. Total Hacker News items pushed: {total_pushed}")
