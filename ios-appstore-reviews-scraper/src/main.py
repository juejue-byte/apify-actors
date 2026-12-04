"""iOS App Store Reviews & Ratings Extractor Apify Actor (Official Apple iTunes RSS Feed)."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx
from apify import Actor

USER_AGENT = "IosAppStoreReviewsActor/1.0 (+https://apify.com)"
ID_RE = re.compile(r"(?:id)?(\d{6,12})")


def extract_app_id(raw: str) -> str | None:
    m = ID_RE.search(raw.strip())
    return m.group(1) if m else None


def label(obj: Any) -> str:
    if isinstance(obj, dict):
        return str(obj.get("label") or "").strip()
    return str(obj or "").strip()


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        raw_apps = [str(a).strip() for a in (actor_input.get("appIds") or []) if str(a).strip()]
        app_ids = [aid for aid in (extract_app_id(a) for a in raw_apps) if aid]
        if not app_ids:
            await Actor.fail(status_message="Input must include at least one valid numeric App ID or apps.apple.com URL.")
            return

        countries = [str(c).strip().lower() for c in (actor_input.get("countries") or ["us"]) if str(c).strip()]
        max_star = max(1, min(int(actor_input.get("maxStarRating") or 5), 5))
        max_per = max(1, min(int(actor_input.get("maxReviewsPerApp") or 100), 500))

        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(20.0, connect=8.0),
        ) as client:
            for app_id in app_ids:
                for country in countries:
                    if limit_reached:
                        break
                    pushed_here = 0
                    for page in range(1, 11):  # Apple RSS supports pages 1..10 (50 reviews each)
                        if pushed_here >= max_per or limit_reached:
                            break
                        url = f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"
                        try:
                            resp = await client.get(url)
                            if resp.status_code == 404:
                                break
                            resp.raise_for_status()
                            feed = resp.json().get("feed") or {}
                        except (httpx.HTTPError, ValueError) as exc:
                            Actor.log.warning(f"Failed page {page} for app {app_id} ({country}): {exc}")
                            break

                        entries = feed.get("entry") or []
                        if isinstance(entries, dict):
                            entries = [entries]
                        if not entries:
                            break

                        for e in entries:
                            if pushed_here >= max_per or limit_reached:
                                break
                            rating_str = label(e.get("im:rating"))
                            if not rating_str.isdigit():
                                continue
                            rating = int(rating_str)
                            if rating > max_star:
                                continue

                            item = {
                                "appId": app_id,
                                "country": country.upper(),
                                "reviewId": label(e.get("id")),
                                "rating": rating,
                                "appVersion": label(e.get("im:version")),
                                "updatedAt": label(e.get("updated")),
                                "author": label((e.get("author") or {}).get("name")),
                                "title": label(e.get("title")),
                                "content": label(e.get("content")),
                                "voteCount": int(label(e.get("im:voteCount")) or 0),
                            }
                            charge_result = await Actor.push_data(item)
                            pushed_here += 1
                            total_pushed += 1
                            if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                                limit_reached = True
                                break

                        await asyncio.sleep(0.15)
                    Actor.log.info(f"[App {app_id} / {country.upper()}] Pushed {pushed_here} review(s).")

        Actor.log.info(f"Completed cleanly. Total App Store reviews pushed: {total_pushed}")
