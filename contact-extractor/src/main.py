"""Business Website Contact & Social Links Extractor Apify Actor."""

from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from apify import Actor
from bs4 import BeautifulSoup

USER_AGENT = "WebsiteContactExtractorActor/1.0 (+https://apify.com)"
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,12}\b")
PHONE_RE = re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")
IGNORE_EMAIL_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".woff2")
IGNORE_EMAIL_DOMAINS = {"example.com", "sentry.io", "wixpress.com", "yourdomain.com", "domain.com"}

SOCIAL_HOSTS = {
    "linkedin": ("linkedin.com",),
    "twitter": ("twitter.com", "x.com"),
    "instagram": ("instagram.com",),
    "tiktok": ("tiktok.com",),
    "facebook": ("facebook.com", "fb.com"),
    "youtube": ("youtube.com", "youtu.be"),
    "github": ("github.com",),
}


def normalize_url(u: str) -> str:
    u = u.strip()
    if u and not u.startswith(("http://", "https://")):
        u = "https://" + u
    return u


def clean_email(e: str) -> str | None:
    e = e.strip().lower().rstrip(".,;:")
    if not e or any(e.endswith(ext) for ext in IGNORE_EMAIL_EXTS):
        return None
    dom = e.split("@")[-1]
    if dom in IGNORE_EMAIL_DOMAINS or ".." in e:
        return None
    return e


def extract_from_html(base_url: str, html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    emails: set[str] = set()
    phones: set[str] = set()
    socials: dict[str, list[str]] = {k: [] for k in SOCIAL_HOSTS}
    subpages: list[str] = []
    base_host = urlparse(base_url).netloc.lower()

    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        low = href.lower()
        if low.startswith("mailto:"):
            raw = href[7:].split("?")[0]
            ce = clean_email(raw)
            if ce:
                emails.add(ce)
            continue
        if low.startswith("tel:"):
            ph = re.sub(r"[^\d+()\-.\s]", "", href[4:]).strip()
            if len(re.sub(r"\D", "", ph)) >= 7:
                phones.add(ph)
            continue

        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        host = parsed.netloc.lower()
        for plat, domains in SOCIAL_HOSTS.items():
            if any(host == d or host.endswith("." + d) for d in domains):
                if abs_url not in socials[plat] and not any(x in low for x in ("/sharer", "/intent/", "share?")):
                    socials[plat].append(abs_url)
                break

        if host == base_host and any(k in parsed.path.lower() for k in ("/contact", "/about", "/support", "/team", "/connect")):
            if abs_url not in subpages:
                subpages.append(abs_url)

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    for m in EMAIL_RE.findall(text):
        ce = clean_email(m)
        if ce:
            emails.add(ce)
    for p in PHONE_RE.findall(text):
        phones.add(p.strip())

    return {
        "title": title[:200],
        "emails": sorted(emails),
        "phones": sorted(phones),
        "socials": socials,
        "subpages": subpages,
    }


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        raw_urls = [normalize_url(str(u)) for u in (actor_input.get("urls") or []) if str(u).strip()]
        if not raw_urls:
            await Actor.fail(status_message="Input must include at least one URL in `urls`.")
            return
        check_subpages = bool(actor_input.get("checkContactSubpages", True))

        total_pushed = 0
        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(20.0, connect=8.0),
            follow_redirects=True,
        ) as client:
            for url in raw_urls:
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                except httpx.HTTPError as exc:
                    Actor.log.warning(f"Failed fetching {url}: {exc}")
                    continue

                data = extract_from_html(str(resp.url), resp.text)
                emails = set(data["emails"])
                phones = set(data["phones"])
                socials = {k: list(v) for k, v in data["socials"].items()}
                pages_scanned = 1

                if check_subpages:
                    for sub in data["subpages"][:2]:
                        try:
                            sresp = await client.get(sub)
                            if sresp.status_code < 400 and "html" in (sresp.headers.get("content-type") or "").lower():
                                sdata = extract_from_html(str(sresp.url), sresp.text)
                                emails.update(sdata["emails"])
                                phones.update(sdata["phones"])
                                for k, vals in sdata["socials"].items():
                                    for v in vals:
                                        if v not in socials[k]:
                                            socials[k].append(v)
                                pages_scanned += 1
                        except httpx.HTTPError:
                            pass
                        await asyncio.sleep(0.1)

                sorted_emails = sorted(emails)
                sorted_phones = sorted(phones)
                domain = urlparse(str(resp.url)).netloc.lower()

                item = {
                    "inputUrl": url,
                    "finalUrl": str(resp.url),
                    "domain": domain,
                    "companyTitle": data["title"],
                    "primaryEmail": sorted_emails[0] if sorted_emails else "",
                    "allEmails": sorted_emails[:20],
                    "primaryPhone": sorted_phones[0] if sorted_phones else "",
                    "allPhones": sorted_phones[:10],
                    "linkedinUrl": socials["linkedin"][0] if socials["linkedin"] else "",
                    "twitterUrl": socials["twitter"][0] if socials["twitter"] else "",
                    "instagramUrl": socials["instagram"][0] if socials["instagram"] else "",
                    "tiktokUrl": socials["tiktok"][0] if socials["tiktok"] else "",
                    "facebookUrl": socials["facebook"][0] if socials["facebook"] else "",
                    "youtubeUrl": socials["youtube"][0] if socials["youtube"] else "",
                    "githubUrl": socials["github"][0] if socials["github"] else "",
                    "pagesScanned": pages_scanned,
                }

                charge_result = await Actor.push_data(item)
                total_pushed += 1
                if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                    break
                await asyncio.sleep(0.1)

        Actor.log.info(f"Extracted contact details for {total_pushed} website(s).")
