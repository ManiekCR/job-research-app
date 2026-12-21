"""Xing for the Minijob board: its "minijob" and "aushilfe" Berlin landing pages. Fetching
and parsing (robots.txt, delays, stop on 403/429) come from the main Xing adapter."""

from __future__ import annotations

import time

from sources import xing

from .base import Minijob
from .existing import from_raw

SOURCE_NAME = "xing"
ROLE_PAGES = ["minijob", "aushilfe"]
MAX_DETAIL_FETCHES = 30


def fetch(lookback_days: int) -> list[Minijob]:
    jobs: list[Minijob] = []
    robots = xing._load_robots()
    if robots is None:
        return jobs
    cutoff = time.time() - lookback_days * 86_400
    try:
        candidates: dict[str, dict] = {}
        for role in ROLE_PAGES:
            try:
                page = xing._get(xing.LISTING_URL.format(role=role), robots)
            except xing._Blocked:
                raise
            except Exception as error:
                print(f"    [xing] listing '{role}' failed: {error}")
                continue
            for listing in xing.parse_listing(page):
                refreshed = xing._parse_iso(listing.get("refreshedAt"))
                if listing.get("id") and refreshed is not None and refreshed >= cutoff:
                    candidates.setdefault(listing["id"], listing)

        newest_first = sorted(candidates.values(), key=lambda item: item["refreshedAt"], reverse=True)
        for listing in newest_first[:MAX_DETAIL_FETCHES]:
            url = listing.get("url") or xing.XING_JOB_URL.format(slug=listing.get("slug", ""))
            try:
                detail = xing.parse_detail(xing._get(url, robots))
            except xing._Blocked:
                raise
            except Exception as error:
                print(f"    [xing] detail failed on {url}: {error}")
                continue
            raw = xing.to_raw_job(listing, detail)
            if raw is not None:
                jobs.append(from_raw(raw))
    except xing._Blocked as error:
        print(f"    [xing] blocked, stopping the source: {error}")
    return jobs
