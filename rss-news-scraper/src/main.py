"""RSS, Atom & Google News Feed Aggregator Apify Actor."""

from __future__ import annotations

import asyncio
import re
import warnings
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import httpx
from apify import Actor
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

USER_AGENT = "RssNewsAggregatorActor/1.0 (+https://apify.com)"


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def normalize_date(raw: str) -> str:
    if not raw:
        return ""
    try:
        return parsedate_to_datetime(raw).isoformat()
    except (TypeError, ValueError):
        return raw.strip()


def local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_feed(xml_bytes: bytes, source_label: str, feed_url: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []

    items: list[dict[str, Any]] = []
    # Support RSS 2.0 (<item>) and Atom (<entry>)
    entries = [el for el in root.iter() if local_tag(el.tag) in ("item", "entry")]

    for entry in entries:
        title = ""
        link = ""
        pub = ""
        summary = ""
        publisher = ""
        guid = ""
        for child in entry:
            t = local_tag(child.tag)
            txt = (child.text or "").strip()
            if t == "title" and not title:
                title = strip_html(txt)
            elif t == "link" and not link:
                link = (child.attrib.get("href") or txt).strip()
            elif t in ("pubdate", "published", "updated") and not pub:
                pub = normalize_date(txt)
            elif t in ("description", "summary", "content") and not summary:
                summary = strip_html(txt)[:1000]
            elif t == "source" and not publisher:
                publisher = strip_html(txt)
            elif t in ("guid", "id") and not guid:
                guid = txt

        if not title and not link:
            continue
        items.append({
            "sourceQuery": source_label,
            "feedUrl": feed_url,
            "title": title,
            "link": link,
            "publisher": publisher,
            "publishedAt": pub,
            "summary": summary,
            "guid": guid or link,
        })
    return items


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        queries = [str(q).strip() for q in (actor_input.get("newsQueries") or []) if str(q).strip()]
        feed_urls = [str(u).strip() for u in (actor_input.get("feedUrls") or []) if str(u).strip()]
        lang = str(actor_input.get("language") or "en-US").strip()
        country = str(actor_input.get("country") or "US").strip().upper()
        max_per = max(1, min(int(actor_input.get("maxItemsPerSource") or 25), 500))

        sources: list[tuple[str, str]] = []
        for q in queries:
            hl_lang = lang.split("-")[0]
            gnews_url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={lang}&gl={country}&ceid={country}:{hl_lang}"
            sources.append((f"news:{q}", gnews_url))
        for u in feed_urls:
            sources.append((u, u))

        if not sources:
            sources.append(("news:AI agents", "https://news.google.com/rss/search?q=AI+agents&hl=en-US&gl=US&ceid=US:en"))

        seen_links: set[str] = set()
        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(25.0, connect=15.0),
            follow_redirects=True,
        ) as client:
            for src_label, url in sources:
                if limit_reached:
                    break
                resp = None
                for attempt in range(2):
                    try:
                        resp = await client.get(url)
                        resp.raise_for_status()
                        break
                    except httpx.HTTPError as exc:
                        if attempt == 0:
                            await asyncio.sleep(1.0)
                        else:
                            Actor.log.warning(f"Failed fetching feed {url}: {exc}")
                            resp = None
                if resp is None:
                    continue

                parsed = parse_feed(resp.content, src_label, url)
                pushed_here = 0
                for item in parsed:
                    if pushed_here >= max_per or limit_reached:
                        break
                    dedup_key = item["link"] or item["guid"]
                    if dedup_key in seen_links:
                        continue
                    seen_links.add(dedup_key)

                    charge_result = await Actor.push_data(item)
                    pushed_here += 1
                    total_pushed += 1
                    if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                        limit_reached = True
                        break

                Actor.log.info(f"[{src_label}] Pushed {pushed_here} article(s).")
                await asyncio.sleep(0.15)

        Actor.log.info(f"Completed cleanly. Total articles pushed: {total_pushed}")
