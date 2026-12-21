"""Adzuna adapter for the Minijob board (same free API keys as the main search)."""

from __future__ import annotations

import os
import time

import requests

from .base import Minijob

SOURCE_NAME = "adzuna"
API_URL = "https://api.adzuna.com/v1/api/jobs/de/search/{page}"
RESULTS_PER_PAGE = 50
MAX_PAGES = 8  # newest 400 per search
REQUEST_DELAY_SECONDS = 2.5  # the free tier is limited to 25 calls a minute

# (extra query parameters, is this the remote search?)
SEARCHES = [
    ({"what": "minijob", "where": "Dahlem", "distance": 8}, False),
    ({"what": "minijob", "where": "Steglitz", "distance": 8}, False),
    ({"what": "minijob homeoffice"}, True),
]


def parse_job(item: dict, *, remote_search: bool = False) -> Minijob | None:
    if not (item.get("id") and item.get("title") and item.get("redirect_url")):
        return None
    location = item.get("location") or {}
    # area = ["Deutschland", "Berlin", "Dahlem"]. Without a district, the coordinates are
    # just the city centre, which would give a made-up distance.
    precise = len(location.get("area") or []) > 2
    text = f"{item['title']} {item.get('description', '')}".lower()
    return Minijob(
        source=SOURCE_NAME,
        external_id=str(item["id"]),
        title=item["title"],
        url=item["redirect_url"],
        company_name=(item.get("company") or {}).get("display_name"),
        location=location.get("display_name"),
        lat=item.get("latitude") if precise else None,
        lon=item.get("longitude") if precise else None,
        is_remote=remote_search and ("homeoffice" in text or "remote" in text),
        posted_at=(item.get("created") or "")[:10] or None,
        description=item.get("description", ""),
    )


def fetch(lookback_days: int) -> list[Minijob]:
    jobs: list[Minijob] = []
    for criteria, remote_search in SEARCHES:
        for page in range(1, (2 if remote_search else MAX_PAGES) + 1):
            time.sleep(REQUEST_DELAY_SECONDS)
            response = requests.get(
                API_URL.format(page=page),
                params={
                    "app_id": os.environ["ADZUNA_APP_ID"],
                    "app_key": os.environ["ADZUNA_APP_KEY"],
                    "max_days_old": lookback_days,
                    "results_per_page": RESULTS_PER_PAGE,
                    "sort_by": "date",
                    **criteria,
                },
                timeout=20,
            )
            # Never raise_for_status() here: its message contains the URL, API key included,
            # and the workflow logs of a public repository are public.
            if response.status_code != 200:
                print(f"    [adzuna] HTTP {response.status_code}, stopping this search")
                break
            results = response.json().get("results", [])
            for item in results:
                job = parse_job(item, remote_search=remote_search)
                if job and (job.is_remote or not remote_search):
                    jobs.append(job)
            if len(results) < RESULTS_PER_PAGE:
                break
    return jobs
