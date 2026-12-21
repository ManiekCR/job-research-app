"""Arbeitsagentur (Jobsuche) adapter for the Minijob board. Uses the API behind the
public website. Not listed in main.py's SOURCE_MODULES: the Minijob run is separate."""

from __future__ import annotations

import time
import requests

from .base import Minijob

SOURCE_NAME = "arbeitsagentur"
API_URL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
# Public key used by the website itself, not a secret of ours.
HEADERS = {"X-API-Key": "jobboerse-jobsuche"}
JOB_URL = "https://www.arbeitsagentur.de/jobsuche/jobdetail/{ref}"
PAGE_SIZE = 100
MAX_PAGES = 3
REQUEST_DELAY_SECONDS = 0.5


def _hourly_pay(item: dict) -> tuple[float | None, float | None]:
    """(min, max) in EUR per hour, only when the posting states it."""
    if item.get("verguetungsangabe") != "STUNDENLOHN":
        return None, None
    fixed = item.get("festgehalt")
    if fixed is not None:
        return fixed, fixed
    return item.get("gehaltsspanneVon"), item.get("gehaltsspanneBis")


def parse_job(item: dict, category: str | None) -> Minijob | None:
    """One API result -> Minijob. None when the id or the title is missing."""
    ref = item.get("referenznummer")
    title = item.get("stellenangebotsTitel")
    if not (ref and title):
        return None

    places = item.get("stellenlokationen") or [{}]
    place = places[0]
    address = place.get("adresse") or {}
    pay_min, pay_max = _hourly_pay(item)

    return Minijob(
        source=SOURCE_NAME,
        external_id=ref,
        title=title,
        company_name=item.get("firma"),
        category=category,
        occupation=item.get("hauptberuf"),
        location=address.get("ort"),
        postcode=address.get("plz"),
        lat=place.get("breite"),
        lon=place.get("laenge"),
        is_remote=bool(item.get("homeofficemoeglich")),
        url=item.get("externeURL") or JOB_URL.format(ref=ref),
        hourly_pay_min=pay_min,
        hourly_pay_max=pay_max,
        posted_at=item.get("datumErsteVeroeffentlichung"),
    )


def _get(params: dict) -> dict:
    time.sleep(REQUEST_DELAY_SECONDS)
    response = requests.get(API_URL, params=params, headers=HEADERS, timeout=15)
    response.raise_for_status()
    return response.json()


def _results(params: dict, first_page: dict) -> list[dict]:
    """All results of a search, starting from its already-fetched first page."""
    items = list(first_page.get("ergebnisliste") or [])
    total = first_page.get("maxErgebnisse") or 0
    page = 1
    while len(items) < total and page < MAX_PAGES:
        page += 1
        items += _get({**params, "page": page}).get("ergebnisliste") or []
    return items


def fetch(lookback_days: int) -> list[Minijob]:
    """Around both centres, then remote ones."""
    jobs: list[Minijob] = []
    for criteria in ({"wo": "14195", "umkreis": 8}, {"wo": "12165", "umkreis": 8}):
        jobs += search(lookback_days=lookback_days, **criteria)
    for word in ("homeoffice", "remote"):
        jobs += [job for job in search(lookback_days=lookback_days, was=word) if job.is_remote]
    return jobs


def search(*, lookback_days: int, **criteria) -> list[Minijob]:
    """Minijobs matching `criteria` (wo + umkreis, or was), each tagged with its category.

    Results don't say which category they belong to, so we search once per category.
    Whatever no category search returns is kept with category=None."""
    params = {
        "arbeitszeit": "mj",
        "veroeffentlichtseit": lookback_days,
        "size": PAGE_SIZE,
        **criteria,
    }
    first_page = _get(params)
    counts = ((first_page.get("facetten") or {}).get("berufsfeld") or {}).get("counts") or {}

    categories: dict[str, str] = {}  # referenznummer -> category
    for category in counts:
        narrowed = {**params, "berufsfeld": category}
        try:
            for item in _results(narrowed, _get(narrowed)):
                categories[item.get("referenznummer")] = category
        except requests.RequestException as error:
            print(f"    [arbeitsagentur] category '{category}' failed: {error}")

    jobs = (
        parse_job(item, categories.get(item.get("referenznummer")))
        for item in _results(params, first_page)
    )
    return [job for job in jobs if job is not None]
