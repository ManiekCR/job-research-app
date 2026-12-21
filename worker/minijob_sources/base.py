"""Common type that every Minijob adapter must produce."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Minijob:
    source: str
    external_id: str
    title: str
    url: str
    company_name: str | None = None
    category: str | None = None
    occupation: str | None = None
    location: str | None = None
    postcode: str | None = None
    lat: float | None = None
    lon: float | None = None
    is_remote: bool = False
    hourly_pay_min: float | None = None
    hourly_pay_max: float | None = None
    posted_at: str | None = None  # "YYYY-MM-DD"
    description: str = ""  # only used to check it is a Minijob, never stored
