"""ClinicalTrials.gov v2 Recruiting Trials & Sponsor Contact Extractor Apify Actor."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

CT_API_URL = "https://clinicaltrials.gov/api/v2/studies"
USER_AGENT = "ClinicalTrialsLeadExtractorActor/1.0 (+https://apify.com)"


def flatten_study(study: dict[str, Any]) -> dict[str, Any]:
    """Flatten a ClinicalTrials.gov v2 study object into a clean CRM/spreadsheet row."""
    proto = study.get("protocolSection") or {}
    ident = proto.get("identificationModule") or {}
    status = proto.get("statusModule") or {}
    sponsor_mod = proto.get("sponsorCollaboratorsModule") or {}
    design = proto.get("designModule") or {}
    conds = (proto.get("conditionsModule") or {}).get("conditions") or []
    arms = proto.get("armsInterventionsModule") or {}
    interventions = [
        f"{iv.get('type', '')}: {iv.get('name', '')}".strip(": ")
        for iv in (arms.get("interventions") or [])
        if iv.get("name")
    ]
    contacts_mod = proto.get("contactsLocationsModule") or {}
    central_contacts = contacts_mod.get("centralContacts") or []
    overall_officials = contacts_mod.get("overallOfficials") or []
    locations = contacts_mod.get("locations") or []

    # Collect primary contact (central contact preferred, fallback to first site contact)
    primary = central_contacts[0] if central_contacts else {}
    if not primary:
        for loc in locations:
            loc_contacts = loc.get("contacts") or []
            if loc_contacts:
                primary = loc_contacts[0]
                break

    all_emails: list[str] = []
    for c in central_contacts:
        if c.get("email") and c["email"] not in all_emails:
            all_emails.append(str(c["email"]))
    for loc in locations[:25]:
        for c in (loc.get("contacts") or []):
            if c.get("email") and c["email"] not in all_emails:
                all_emails.append(str(c["email"]))

    countries = sorted({str(loc.get("country")) for loc in locations if loc.get("country")})
    cities = sorted({
        f"{loc.get('city')}, {loc.get('state') or loc.get('country') or ''}".strip(", ")
        for loc in locations[:20]
        if loc.get("city")
    })

    nct_id = str(ident.get("nctId") or "")
    lead_sponsor = sponsor_mod.get("leadSponsor") or {}
    enrollment = design.get("enrollmentInfo") or {}
    phases = design.get("phases") or []

    return {
        "nctId": nct_id,
        "briefTitle": ident.get("briefTitle") or "",
        "officialTitle": ident.get("officialTitle") or "",
        "overallStatus": status.get("overallStatus") or "",
        "startDate": (status.get("startDateStruct") or {}).get("date") or "",
        "primaryCompletionDate": (status.get("primaryCompletionDateStruct") or {}).get("date") or "",
        "lastUpdateDate": (status.get("lastUpdatePostDateStruct") or {}).get("date") or "",
        "leadSponsor": lead_sponsor.get("name") or "",
        "sponsorClass": lead_sponsor.get("class") or "",
        "studyType": design.get("studyType") or "",
        "phases": ", ".join(phases) if phases else "",
        "enrollmentCount": enrollment.get("count"),
        "conditions": conds,
        "interventions": interventions[:10],
        "primaryContactName": primary.get("name") or "",
        "primaryContactRole": primary.get("role") or "",
        "primaryContactEmail": primary.get("email") or (all_emails[0] if all_emails else ""),
        "primaryContactPhone": primary.get("phone") or "",
        "allContactEmails": all_emails[:15],
        "principalInvestigators": [
            f"{o.get('name', '')} ({o.get('affiliation', '')})".strip(" ()")
            for o in overall_officials[:5]
            if o.get("name")
        ],
        "siteCount": len(locations),
        "countries": countries,
        "sampleCities": cities[:10],
        "studyUrl": f"https://clinicaltrials.gov/study/{nct_id}" if nct_id else "",
    }


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        condition = str(actor_input.get("condition") or "").strip()
        intervention = str(actor_input.get("intervention") or "").strip()
        sponsor = str(actor_input.get("sponsor") or "").strip()
        location = str(actor_input.get("location") or "").strip()
        statuses = [str(s).strip() for s in (actor_input.get("statuses") or []) if str(s).strip()]
        only_with_email = bool(actor_input.get("onlyWithEmail", False))
        max_results = max(1, min(int(actor_input.get("maxResults") or 50), 5000))

        if not any([condition, intervention, sponsor, location]):
            condition = "obesity"

        Actor.log.info(
            f"Querying ClinicalTrials.gov v2 | cond={condition!r} intr={intervention!r} "
            f"spons={sponsor!r} loc={location!r} statuses={statuses} max={max_results}"
        )

        total_pushed = 0
        next_page_token: str | None = None
        limit_reached = False

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(30.0, connect=10.0),
        ) as client:
            while total_pushed < max_results and not limit_reached:
                page_size = min(100, max_results - total_pushed) if not only_with_email else 100
                params: dict[str, Any] = {"pageSize": page_size}
                if condition:
                    params["query.cond"] = condition
                if intervention:
                    params["query.intr"] = intervention
                if sponsor:
                    params["query.spons"] = sponsor
                if location:
                    params["query.locn"] = location
                if statuses:
                    params["filter.overallStatus"] = ",".join(statuses)
                if next_page_token:
                    params["pageToken"] = next_page_token

                resp = await client.get(CT_API_URL, params=params)
                resp.raise_for_status()
                payload = resp.json()
                studies = payload.get("studies") or []
                if not studies:
                    break

                for study in studies:
                    if total_pushed >= max_results or limit_reached:
                        break
                    row = flatten_study(study)
                    if only_with_email and not row["primaryContactEmail"]:
                        continue
                    charge_result = await Actor.push_data(row)
                    total_pushed += 1
                    if charge_result and getattr(charge_result, "event_charge_limit_reached", False):
                        Actor.log.info("User spending limit reached; stopping cleanly.")
                        limit_reached = True
                        break

                next_page_token = payload.get("nextPageToken")
                if not next_page_token:
                    break
                await asyncio.sleep(0.15)

        Actor.log.info(f"Completed cleanly. Total clinical trials pushed: {total_pushed}")
