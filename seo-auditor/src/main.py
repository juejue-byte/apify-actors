"""Technical SEO Audit & 0-100 Page Scorer Apify Actor."""

from __future__ import annotations

import asyncio
import re
import time
from collections import deque
from typing import Any
from urllib.parse import urljoin, urlparse, urldefrag

import httpx
from apify import Actor
from bs4 import BeautifulSoup

USER_AGENT = "SeoAuditCrawlerActor/1.0 (+https://apify.com)"
SKIP_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".pdf", ".zip", ".mp4", ".mp3", ".css", ".js", ".ico", ".xml")


def normalize_url(u: str) -> str:
    u = u.strip()
    if u and not u.startswith(("http://", "https://")):
        u = "https://" + u
    clean, _ = urldefrag(u)
    return clean.rstrip("/") if urlparse(clean).path in ("", "/") else clean


def audit_page(url: str, status_code: int, elapsed_ms: int, html: str) -> tuple[dict[str, Any], list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    issues: list[dict[str, str]] = []
    score = 100

    if status_code >= 400:
        score = 0
        issues.append({"priority": "high", "code": "http_error", "fix": f"Page returned HTTP {status_code}; fix broken route or redirect."})

    # Title
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    tlen = len(title)
    if tlen == 0:
        score -= 18
        issues.append({"priority": "high", "code": "missing_title", "fix": "Add a unique <title> tag (50-60 characters)."})
    elif tlen < 30 or tlen > 65:
        score -= 6
        issues.append({"priority": "medium", "code": "title_length", "fix": f"Title is {tlen} chars; aim for 30-65 characters."})

    # Meta description
    md_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = str(md_tag.get("content") or "").strip() if md_tag else ""
    mlen = len(meta_desc)
    if mlen == 0:
        score -= 12
        issues.append({"priority": "high", "code": "missing_meta_description", "fix": "Add a compelling meta description (120-160 chars)."})
    elif mlen < 70 or mlen > 165:
        score -= 4
        issues.append({"priority": "low", "code": "meta_description_length", "fix": f"Meta description is {mlen} chars; aim for 110-160."})

    # Viewport & Canonical & Robots
    has_viewport = bool(soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)}))
    if not has_viewport:
        score -= 10
        issues.append({"priority": "high", "code": "missing_viewport", "fix": "Add <meta name='viewport' content='width=device-width, initial-scale=1'> for mobile SEO."})

    canon_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in (v if isinstance(v, list) else [v])})
    canonical = str(canon_tag.get("href") or "").strip() if canon_tag else ""
    if not canonical:
        score -= 6
        issues.append({"priority": "medium", "code": "missing_canonical", "fix": "Add a self-referencing <link rel='canonical'> tag."})

    robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    robots_content = str(robots_tag.get("content") or "").strip() if robots_tag else ""
    is_noindex = "noindex" in robots_content.lower()

    # H1 / H2
    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]
    if len(h1s) == 0:
        score -= 12
        issues.append({"priority": "high", "code": "missing_h1", "fix": "Add a single descriptive <h1> heading."})
    elif len(h1s) > 1:
        score -= 5
        issues.append({"priority": "low", "code": "multiple_h1", "fix": f"Found {len(h1s)} <h1> tags; prefer one primary H1."})

    # Images alt text
    imgs = soup.find_all("img")
    missing_alt = sum(1 for im in imgs if not str(im.get("alt") or "").strip())
    if missing_alt > 0:
        score -= min(10, missing_alt * 2)
        issues.append({"priority": "medium", "code": "images_missing_alt", "fix": f"{missing_alt}/{len(imgs)} images are missing descriptive alt attributes."})

    # Structured data & OpenGraph
    has_json_ld = bool(soup.find("script", attrs={"type": "application/ld+json"}))
    if not has_json_ld:
        score -= 5
        issues.append({"priority": "low", "code": "missing_json_ld", "fix": "Add JSON-LD structured data (Organization, Article, Product, or FAQPage)."})

    has_og = bool(soup.find("meta", attrs={"property": re.compile(r"^og:title$", re.I)}))
    if not has_og:
        score -= 4
        issues.append({"priority": "low", "code": "missing_open_graph", "fix": "Add Open Graph tags (og:title, og:description, og:image) for social sharing."})

    # Speed check
    if elapsed_ms > 1500:
        score -= 8
        issues.append({"priority": "medium", "code": "slow_response", "fix": f"Server responded in {elapsed_ms}ms; aim for under 600ms."})

    # Collect internal links before stripping tags
    base_host = urlparse(url).netloc.lower()
    internal_links: list[str] = []
    external_link_count = 0
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        abs_url = normalize_url(urljoin(url, href))
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            continue
        if parsed.netloc.lower() == base_host:
            if not parsed.path.lower().endswith(SKIP_EXTS):
                internal_links.append(abs_url)
        else:
            external_link_count += 1

    # Word count
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    word_count = len(text.split())
    if word_count < 150 and status_code < 400:
        score -= 8
        issues.append({"priority": "medium", "code": "thin_content", "fix": f"Only {word_count} words detected; thin pages struggle to rank."})

    score = max(0, min(100, score))

    record = {
        "url": url,
        "seoScore": score,
        "statusCode": status_code,
        "responseTimeMs": elapsed_ms,
        "title": title[:250],
        "titleLength": tlen,
        "metaDescription": meta_desc[:350],
        "metaDescLength": mlen,
        "canonicalUrl": canonical,
        "robotsMeta": robots_content,
        "isNoindex": is_noindex,
        "hasViewport": has_viewport,
        "h1Count": len(h1s),
        "h1First": h1s[0][:200] if h1s else "",
        "h2Count": len(h2s),
        "wordCount": word_count,
        "totalImages": len(imgs),
        "imagesMissingAlt": missing_alt,
        "internalLinkCount": len(set(internal_links)),
        "externalLinkCount": external_link_count,
        "hasJsonLd": has_json_ld,
        "hasOpenGraph": has_og,
        "issueCount": len(issues),
        "issues": issues,
    }
    return record, list(dict.fromkeys(internal_links))


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        raw_urls = [normalize_url(str(u)) for u in (actor_input.get("startUrls") or []) if str(u).strip()]
        if not raw_urls:
            await Actor.fail(status_message="Input must include at least one URL in `startUrls`.")
            return

        max_pages = max(1, min(int(actor_input.get("maxPages") or 25), 2000))
        crawl_internal = bool(actor_input.get("crawlInternalLinks", True))

        queue: deque[str] = deque(raw_urls)
        visited: set[str] = set()
        total_pushed = 0

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(20.0, connect=8.0),
            follow_redirects=True,
        ) as client:
            while queue and total_pushed < max_pages:
                url = queue.popleft()
                if url in visited:
                    continue
                visited.add(url)

                t0 = time.monotonic()
                try:
                    resp = await client.get(url)
                    elapsed_ms = int((time.monotonic() - t0) * 1000)
                except httpx.HTTPError as exc:
                    Actor.log.warning(f"Failed to fetch {url}: {exc}")
                    continue

                ctype = (resp.headers.get("content-type") or "").lower()
                if "html" not in ctype and resp.status_code < 400:
                    continue

                record, discovered = audit_page(str(resp.url), resp.status_code, elapsed_ms, resp.text)
                if crawl_internal:
                    for nxt in discovered:
                        if nxt not in visited and len(visited) + len(queue) < max_pages * 3:
                            queue.append(nxt)

                charge_result = await Actor.push_data(record)
                total_pushed += 1
                if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                    Actor.log.info("User spending limit reached; stopping cleanly.")
                    break

                await asyncio.sleep(0.1)

        Actor.log.info(f"SEO audit complete. Audited {total_pushed} page(s).")
