"""SEC EDGAR Form 4 Insider Trading & Whale Tracker Apify Actor."""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from apify import Actor

SEC_USER_AGENT = "SecInsiderWhaleTracker/1.0 (apify-actor-research@example.com)"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"

TX_LABELS = {
    "P": "Open-Market Buy",
    "S": "Open-Market Sale",
    "A": "Grant / Award",
    "D": "Disposition to Issuer",
    "F": "Tax Withholding",
    "G": "Gift",
    "M": "Option Exercise",
    "C": "Derivative Conversion",
    "J": "Other",
}


def xml_text(elem: ET.Element | None, path: str) -> str:
    if elem is None:
        return ""
    found = elem.find(path)
    if found is None or found.text is None:
        return ""
    return found.text.strip()


def to_float(val: str) -> float | None:
    try:
        return float(val) if val else None
    except ValueError:
        return None


async def sec_get(client: httpx.AsyncClient, url: str, retries: int = 3) -> httpx.Response | None:
    """Polite SEC EDGAR GET respecting SEC's <=10 req/sec fair-access policy."""
    for attempt in range(retries):
        try:
            resp = await client.get(url, follow_redirects=True)
            if resp.status_code in (429, 502, 503, 504):
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp
        except httpx.HTTPError as exc:
            if attempt == retries - 1:
                Actor.log.warning(f"SEC request failed for {url}: {exc}")
                return None
            await asyncio.sleep(1.0 * (attempt + 1))
    return None


def parse_form4_xml(
    xml_bytes: bytes,
    ticker: str,
    company_name: str,
    cik: int,
    filing_date: str,
    accession: str,
    filing_url: str,
) -> list[dict[str, Any]]:
    """Parse all non-derivative transactions out of a Form 4 XML document."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []

    owner = root.find("reportingOwner")
    insider_name = xml_text(owner, "reportingOwnerId/rptOwnerName")
    insider_cik = xml_text(owner, "reportingOwnerId/rptOwnerCik")
    is_director = xml_text(owner, "reportingOwnerRelationship/isDirector") in ("1", "true", "True")
    is_officer = xml_text(owner, "reportingOwnerRelationship/isOfficer") in ("1", "true", "True")
    is_ten_pct = xml_text(owner, "reportingOwnerRelationship/isTenPercentOwner") in ("1", "true", "True")
    officer_title = xml_text(owner, "reportingOwnerRelationship/officerTitle")

    roles: list[str] = []
    if officer_title:
        roles.append(officer_title)
    elif is_officer:
        roles.append("Officer")
    if is_director:
        roles.append("Director")
    if is_ten_pct:
        roles.append("10% Owner")
    insider_title = " / ".join(roles) if roles else "Insider"

    trades: list[dict[str, Any]] = []
    for tx in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        tx_code = xml_text(tx, "transactionCoding/transactionCode").upper()
        tx_date = xml_text(tx, "transactionDate/value")
        security = xml_text(tx, "securityTitle/value")
        shares = to_float(xml_text(tx, "transactionAmounts/transactionShares/value"))
        price = to_float(xml_text(tx, "transactionAmounts/transactionPricePerShare/value"))
        acq_disp = xml_text(tx, "transactionAmounts/transactionAcquiredDisposedCode/value").upper()
        shares_after = to_float(xml_text(tx, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"))
        ownership = xml_text(tx, "ownershipNature/directOrIndirectOwnership/value").upper()

        total_usd = round(shares * price, 2) if (shares is not None and price is not None) else None

        trades.append({
            "ticker": ticker,
            "companyName": company_name,
            "cik": cik,
            "filingDate": filing_date,
            "transactionDate": tx_date,
            "accessionNumber": accession,
            "insiderName": insider_name,
            "insiderCik": insider_cik,
            "insiderTitle": insider_title,
            "isOfficer": is_officer,
            "isDirector": is_director,
            "isTenPercentOwner": is_ten_pct,
            "securityTitle": security,
            "transactionCode": tx_code,
            "transactionLabel": TX_LABELS.get(tx_code, tx_code or "Other"),
            "acquiredOrDisposed": acq_disp,
            "shares": shares,
            "pricePerShare": price,
            "totalValueUsd": total_usd,
            "sharesOwnedAfter": shares_after,
            "ownershipType": "Direct" if ownership == "D" else ("Indirect" if ownership == "I" else ownership),
            "filingUrl": filing_url,
        })

    return trades


def matches_filter(tx_code: str, tx_filter: str) -> bool:
    if tx_filter == "all":
        return True
    if tx_filter == "buys_only":
        return tx_code == "P"
    if tx_filter == "sales_only":
        return tx_code == "S"
    return tx_code in ("P", "S")


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        raw_tickers = [str(t).strip().upper() for t in (actor_input.get("tickers") or []) if str(t).strip()]
        if not raw_tickers:
            await Actor.fail(status_message="Input must include at least one stock ticker in `tickers`.")
            return

        tx_filter = str(actor_input.get("transactionFilter") or "buys_and_sales")
        days_back = max(1, min(int(actor_input.get("daysBack") or 90), 365))
        min_usd = max(0, int(actor_input.get("minTradeValueUsd") or 0))
        max_filings = max(1, min(int(actor_input.get("maxFilingsPerTicker") or 15), 200))
        cutoff_date = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%d")

        Actor.log.info(
            f"Scanning SEC Form 4 filings for {raw_tickers} | filter={tx_filter} | "
            f"since={cutoff_date} | minUsd=${min_usd:,}"
        )

        total_pushed = 0
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"},
            timeout=httpx.Timeout(25.0, connect=10.0),
        ) as client:
            tickers_resp = await sec_get(client, TICKERS_URL)
            if tickers_resp is None:
                await Actor.fail(status_message="Failed to fetch SEC ticker-to-CIK mapping.")
                return

            ticker_map: dict[str, tuple[int, str]] = {}
            for entry in tickers_resp.json().values():
                t = str(entry.get("ticker") or "").upper()
                cik_val = int(entry.get("cik_str") or 0)
                title = str(entry.get("title") or "")
                if t and cik_val:
                    ticker_map[t] = (cik_val, title)

            for ticker in raw_tickers:
                if limit_reached:
                    break
                if ticker not in ticker_map:
                    Actor.log.warning(f"Ticker not found in SEC directory: {ticker}")
                    continue

                cik_int, company_name = ticker_map[ticker]
                cik10 = f"{cik_int:010d}"
                sub_resp = await sec_get(client, SUBMISSIONS_URL.format(cik10=cik10))
                await asyncio.sleep(0.15)
                if sub_resp is None:
                    continue

                recent = (sub_resp.json().get("filings") or {}).get("recent") or {}
                forms = recent.get("form") or []
                dates = recent.get("filingDate") or []
                accessions = recent.get("accessionNumber") or []
                primary_docs = recent.get("primaryDocument") or []

                parsed_filings = 0
                for form, fdate, acc, pdoc in zip(forms, dates, accessions, primary_docs):
                    if limit_reached or parsed_filings >= max_filings:
                        break
                    if form != "4":
                        continue
                    if fdate < cutoff_date:
                        break

                    acc_nodash = acc.replace("-", "")
                    xml_name = pdoc.split("/")[-1]
                    xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{xml_name}"
                    html_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{pdoc}"

                    xml_resp = await sec_get(client, xml_url)
                    await asyncio.sleep(0.15)  # stay well under SEC 10 req/s cap
                    if xml_resp is None:
                        continue
                    parsed_filings += 1

                    trades = parse_form4_xml(xml_resp.content, ticker, company_name, cik_int, fdate, acc, html_url)
                    for trade in trades:
                        if not matches_filter(trade["transactionCode"], tx_filter):
                            continue
                        val = trade["totalValueUsd"]
                        if min_usd > 0 and (val is None or val < min_usd):
                            continue

                        charge_result = await Actor.push_data(trade)
                        total_pushed += 1
                        if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                            Actor.log.info("User spending limit reached; stopping cleanly.")
                            limit_reached = True
                            break

                Actor.log.info(f"[{ticker}] Parsed {parsed_filings} Form 4 filing(s).")

        Actor.log.info(f"Completed cleanly. Total insider trades pushed: {total_pushed}")
