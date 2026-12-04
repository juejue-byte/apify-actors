"""Polymarket & Kalshi Prediction Markets Tracker Apify Actor."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from apify import Actor

POLY_URL = "https://gamma-api.polymarket.com/markets"
KALSHI_URL = "https://api.elections.kalshi.com/trade-api/v2/markets"
USER_AGENT = "PolymarketKalshiTrackerActor/1.0 (+https://apify.com)"


def to_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_json_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, list) else []
        except ValueError:
            return []
    return []


async def fetch_polymarket(
    client: httpx.AsyncClient,
    keyword: str,
    min_vol: float,
    max_items: int,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    offset = 0
    kw = keyword.lower().strip()
    max_pages = 15 if kw else max(1, (max_items // 100) + 2)

    for _ in range(max_pages):
        if len(results) >= max_items:
            break
        params = {
            "active": "true",
            "closed": "false",
            "limit": "100",
            "offset": str(offset),
            "order": "volume24hr",
            "ascending": "false",
        }
        resp = await client.get(POLY_URL, params=params)
        resp.raise_for_status()
        batch = resp.json()
        if not isinstance(batch, list) or not batch:
            break

        for m in batch:
            if len(results) >= max_items:
                break
            question = str(m.get("question") or "").strip()
            if kw and kw not in question.lower() and kw not in str(m.get("description") or "").lower():
                continue
            total_vol = to_float(m.get("volume")) or 0.0
            if min_vol > 0 and total_vol < min_vol:
                continue

            outcomes = parse_json_list(m.get("outcomes"))
            prices = [to_float(p) for p in parse_json_list(m.get("outcomePrices"))]
            yes_p = prices[0] if len(prices) > 0 else None
            no_p = prices[1] if len(prices) > 1 else None
            slug = str(m.get("slug") or "")

            results.append({
                "platform": "polymarket",
                "marketId": str(m.get("id") or ""),
                "conditionId": str(m.get("conditionId") or ""),
                "question": question,
                "outcomes": outcomes,
                "yesPrice": round(yes_p, 4) if yes_p is not None else None,
                "noPrice": round(no_p, 4) if no_p is not None else None,
                "impliedYesPct": round(yes_p * 100.0, 2) if yes_p is not None else None,
                "volume24h": round(to_float(m.get("volume24hr")) or 0.0, 2),
                "totalVolume": round(total_vol, 2),
                "liquidity": round(to_float(m.get("liquidity")) or 0.0, 2),
                "openInterest": None,
                "endDate": str(m.get("endDate") or ""),
                "marketUrl": f"https://polymarket.com/market/{slug}" if slug else "",
            })

        offset += len(batch)
        if len(batch) < 100:
            break
        await asyncio.sleep(0.15)

    return results


async def fetch_kalshi(
    client: httpx.AsyncClient,
    keyword: str,
    min_vol: float,
    max_items: int,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    cursor: str | None = None
    kw = keyword.lower().strip()
    max_pages = 15 if kw else max(1, (max_items // 100) + 2)

    for _ in range(max_pages):
        if len(results) >= max_items:
            break
        params: dict[str, str] = {"status": "open", "limit": "100"}
        if cursor:
            params["cursor"] = cursor
        resp = await client.get(KALSHI_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
        batch = payload.get("markets") or []
        if not batch:
            break

        for m in batch:
            if len(results) >= max_items:
                break
            title = str(m.get("title") or m.get("yes_sub_title") or "").strip()
            rules = str(m.get("rules_primary") or "")
            if kw and kw not in title.lower() and kw not in rules.lower() and kw not in str(m.get("ticker") or "").lower():
                continue

            total_vol = to_float(m.get("volume_fp") or m.get("volume")) or 0.0
            vol_24h = to_float(m.get("volume_24h_fp") or m.get("volume_24h")) or 0.0
            if min_vol > 0 and total_vol < min_vol:
                continue

            yes_p = to_float(m.get("last_price_dollars") or m.get("yes_ask_dollars") or m.get("yes_bid_dollars"))
            if yes_p is None and m.get("last_price") is not None:
                yes_p = (to_float(m.get("last_price")) or 0.0) / 100.0
            no_p = to_float(m.get("no_ask_dollars") or m.get("no_bid_dollars"))
            if no_p is None and yes_p is not None:
                no_p = round(1.0 - yes_p, 4)

            ticker = str(m.get("ticker") or "")
            event_ticker = str(m.get("event_ticker") or "")

            results.append({
                "platform": "kalshi",
                "marketId": ticker,
                "conditionId": event_ticker,
                "question": title,
                "outcomes": ["Yes", "No"],
                "yesPrice": round(yes_p, 4) if yes_p is not None else None,
                "noPrice": round(no_p, 4) if no_p is not None else None,
                "impliedYesPct": round(yes_p * 100.0, 2) if yes_p is not None else None,
                "volume24h": round(vol_24h, 2),
                "totalVolume": round(total_vol, 2),
                "liquidity": round(to_float(m.get("liquidity_dollars") or m.get("liquidity")) or 0.0, 2),
                "openInterest": round(to_float(m.get("open_interest_fp") or m.get("open_interest")) or 0.0, 2),
                "endDate": str(m.get("close_time") or m.get("expiration_time") or ""),
                "marketUrl": f"https://kalshi.com/markets/{event_ticker.lower()}" if event_ticker else "",
            })

        cursor = payload.get("cursor")
        if not cursor:
            break
        await asyncio.sleep(0.15)

    return results


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        platforms = [str(p).lower() for p in (actor_input.get("platforms") or ["polymarket", "kalshi"])]
        keyword = str(actor_input.get("keyword") or "").strip()
        min_vol = max(0.0, float(actor_input.get("minVolumeUsd") or 0))
        max_per = max(1, min(int(actor_input.get("maxMarketsPerPlatform") or 50), 2000))

        Actor.log.info(f"Fetching prediction markets | platforms={platforms} | keyword={keyword!r} | maxPer={max_per}")

        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(25.0, connect=10.0),
        ) as client:
            for plat in platforms:
                if limit_reached:
                    break
                try:
                    rows = (
                        await fetch_polymarket(client, keyword, min_vol, max_per)
                        if plat == "polymarket"
                        else await fetch_kalshi(client, keyword, min_vol, max_per)
                    )
                except httpx.HTTPError as exc:
                    Actor.log.warning(f"Failed fetching {plat}: {exc}")
                    continue

                Actor.log.info(f"[{plat}] Extracted {len(rows)} market(s).")
                for row in rows:
                    charge_result = await Actor.push_data(row)
                    total_pushed += 1
                    if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                        limit_reached = True
                        break

        Actor.log.info(f"Completed cleanly. Total markets pushed: {total_pushed}")
