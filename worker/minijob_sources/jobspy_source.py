"""Indeed and LinkedIn (guest mode, through JobSpy) for the Minijob board."""

from __future__ import annotations

import pandas as pd
from jobspy import scrape_jobs

from .base import Minijob

SOURCE_NAME = "jobspy"

# (site, search term, location, radius in miles, results wanted, remote search?)
SEARCHES = [
    ("indeed", "minijob", "Dahlem, Berlin, Germany", 5, 100, False),
    ("indeed", "minijob", "Steglitz, Berlin, Germany", 5, 100, False),
    ("linkedin", "minijob", "Steglitz, Berlin, Germany", 5, 50, False),
    ("indeed", "minijob homeoffice", "Germany", None, 30, True),
    ("linkedin", "minijob homeoffice", "Germany", None, 30, True),
]


def _str(value) -> str | None:
    # pandas uses NaN for missing values, and NaN is "truthy".
    return None if value is None or pd.isna(value) else str(value)


def parse_row(row: dict, *, remote_search: bool = False) -> Minijob | None:
    url, title = _str(row.get("job_url")), _str(row.get("title"))
    if not (url and title):
        return None
    date = _str(row.get("date_posted"))
    flagged = row.get("is_remote")
    remote = remote_search and (
        (flagged is not None and not pd.isna(flagged) and bool(flagged))
        or "homeoffice" in title.lower()
        or "remote" in title.lower()
    )
    return Minijob(
        source=row["site"],
        external_id=str(row["id"]),
        title=title,
        url=url,
        company_name=_str(row.get("company")),
        location=_str(row.get("location")),
        is_remote=remote,
        posted_at=date[:10] if date else None,
        description=_str(row.get("description")) or "",
    )


def fetch(lookback_days: int) -> list[Minijob]:
    jobs: list[Minijob] = []
    for site, term, location, miles, wanted, remote_search in SEARCHES:
        options = {"distance": miles} if miles else {}
        try:
            frame = scrape_jobs(
                site_name=[site],
                search_term=term,
                location=location,
                results_wanted=wanted,
                hours_old=lookback_days * 24,
                country_indeed="Germany",
                linkedin_fetch_description=True,
                **options,
            )
        except Exception as error:
            print(f"    [jobspy] {site} '{term}' failed: {error}")
            continue
        for row in frame.to_dict(orient="records"):
            job = parse_row(row, remote_search=remote_search)
            if job and (job.is_remote or not remote_search):
                jobs.append(job)
    return jobs
