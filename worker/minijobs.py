"""Pure rules of the Minijob board: what is kept, how far it is, what kind of work it is,
and how results from several sources and runs are merged. No network, no database."""

from __future__ import annotations

import math
import re

from minijob_sources.base import Minijob

CENTRES = [(52.4590, 13.2837), (52.4565, 13.3220)]  # Dahlem (14195), Steglitz (12165)
MAX_DISTANCE_KM = 8

_MINIJOB_RE = re.compile(r"mini[- ]?job|geringfügig", re.IGNORECASE)
# These two only return Minijobs or were searched for "minijob". Adzuna sends a description
# cut at 500 characters, so checking the text again would throw real Minijobs away.
_TRUSTED_SOURCES = ("arbeitsagentur", "adzuna")

# Berlin districts that are clearly more than 8 km away, for results without coordinates.
_FAR_DISTRICTS = (
    "kreuzberg", "friedrichshain", "prenzlauer", "pankow", "weißensee", "lichtenberg",
    "marzahn", "hellersdorf", "spandau", "reinickendorf", "wedding", "köpenick", "treptow",
    "mitte",
)

# First match wins. Names follow the Arbeitsagentur "Berufsfeld" categories.
_CATEGORY_RULES = [
    ("Reinigung", r"reinig|putz|cleaner|spülkraft|housekeep|zimmermädchen"),
    ("Verkauf (ohne Produktspezialisierung)", r"verkauf|verkäuf|kassier|kasse\b|kassen|filial|store|shop"),
    ("Speisenzubereitung", r"küche|koch|köch|spüler|pizza|bäcker"),
    ("Gastronomie", r"service|kellner|barista|gastro|theke|catering|barkeep"),
    ("Lagerwirtschaft, Post und Zustellung, Güterumschlag", r"lager|liefer|kurier|zustell|fahrer|kommission|verräum|paket|zeitung"),
    ("Nichtärztliche Therapie und Heilkunde", r"therap"),
    ("Arzt- und Praxishilfe", r"praxis|\bmfa\b|\bzfa\b|arzthelf|medizinische.? fach"),
    ("Gesundheits- und Krankenpflege", r"pflege"),
    ("Erziehung, Sozialarbeit, Heilerziehungspflege", r"erzieh|kita|betreu|sozial|alltags"),
    ("Lehre und Nachhilfe", r"nachhilfe|tutor|lehrer|dozent|trainer|coach"),
    ("Büro und Sekretariat", r"büro|office|sekretar|empfang|sachbearbeit|assisten|daten|verwaltung"),
    ("Informatik", r"\bit\b|it-|software|developer|entwickl|informatik"),
    ("Objekt-, Personen-, Brandschutz, Arbeitssicherheit", r"security|sicherheit|wach"),
    ("Werbung und Marketing", r"promot|marketing|social media|content"),
    ("Veranstaltungen", r"event|veranstalt"),
]


def categorize(text: str) -> str:
    lowered = text.lower()
    return next((name for name, pattern in _CATEGORY_RULES if re.search(pattern, lowered)), "Other")


def distance_km(lat: float, lon: float) -> float:
    """Straight-line distance to the nearer of the two centres (haversine)."""

    def to(centre: tuple[float, float]) -> float:
        lat0, lon0 = map(math.radians, centre)
        lat1, lon1 = math.radians(lat), math.radians(lon)
        a = (math.sin((lat1 - lat0) / 2) ** 2
             + math.cos(lat0) * math.cos(lat1) * math.sin((lon1 - lon0) / 2) ** 2)
        return 2 * 6371 * math.asin(math.sqrt(a))

    return round(min(to(c) for c in CENTRES), 1)


def is_minijob(job: Minijob) -> bool:
    return job.source in _TRUSTED_SOURCES or bool(_MINIJOB_RE.search(f"{job.title} {job.description}"))


def _coordinates(job: Minijob) -> tuple[float, float] | None:
    if job.lat is None or job.lon is None:
        return None
    # Arbeitsagentur entries without a postcode carry a city-centre point.
    if job.source == "arbeitsagentur" and not job.postcode:
        return None
    return job.lat, job.lon


def locate(job: Minijob) -> tuple[bool, float | None]:
    """(keep it?, distance in km or None when unknown)."""
    point = _coordinates(job)
    distance = distance_km(*point) if point else None
    if job.is_remote:
        return True, distance
    if distance is not None:
        return distance <= MAX_DISTANCE_KM, distance
    place = (job.location or "").lower()
    return "berlin" in place and not any(d in place for d in _FAR_DISTRICTS), None


def _norm(value: str | None) -> str:
    return re.sub(r"\W+", " ", (value or "").lower()).strip()


def _key(company: str | None, title: str, external_id: str) -> tuple[str, str]:
    """Same company + same title = same job. Without a company we can't tell."""
    return (_norm(company) or external_id, _norm(title))


def to_row(job: Minijob, distance: float | None) -> dict:
    return {
        "source": job.source,
        "sources_seen": [job.source],
        "external_id": job.external_id,
        "title": job.title.strip(),
        "company_name": job.company_name,
        "category": job.category or categorize(f"{job.occupation or ''} {job.title}"),
        "occupation": job.occupation,
        "location": job.location,
        "postcode": job.postcode,
        "lat": job.lat,
        "lon": job.lon,
        "distance_km": distance,
        "is_remote": job.is_remote,
        "url": job.url,
        "hourly_pay_min": job.hourly_pay_min,
        "hourly_pay_max": job.hourly_pay_max,
        "posted_at": job.posted_at,
    }


def build_rows(jobs: list[Minijob]) -> list[dict]:
    """Keeps the relevant Minijobs and merges duplicates. Earlier jobs win, so pass the
    richest source first; later copies only fill the blanks."""
    rows: dict[tuple[str, str], dict] = {}
    for job in jobs:
        keep, distance = locate(job)
        if not (keep and is_minijob(job)):
            continue
        row = to_row(job, distance)
        key = _key(job.company_name, job.title, job.external_id)
        first = rows.get(key)
        if first is None:
            rows[key] = row
            continue
        if job.source not in first["sources_seen"]:
            first["sources_seen"].append(job.source)
        for field in ("distance_km", "lat", "lon", "postcode", "hourly_pay_min", "hourly_pay_max", "posted_at"):
            if first[field] is None:
                first[field] = row[field]
    return list(rows.values())


def merge_with_existing(existing: list[dict], rows: list[dict]) -> tuple[list[dict], int]:
    """A job already stored (same source id, or same company + title) keeps its identity, so
    the upsert updates it instead of adding a copy. Returns (rows to upsert, number new)."""
    by_id = {(e["source"], e["external_id"]): e for e in existing}
    by_key = {_key(e["company_name"], e["title"], e["external_id"]): e for e in existing}
    result: dict[tuple[str, str], dict] = {}
    new = 0
    for row in rows:
        known = by_id.get((row["source"], row["external_id"])) or by_key.get(
            _key(row["company_name"], row["title"], row["external_id"])
        )
        if known:
            seen = list(dict.fromkeys([*known["sources_seen"], *row["sources_seen"]]))
            row = {**row, "source": known["source"], "external_id": known["external_id"], "sources_seen": seen}
        identity = (row["source"], row["external_id"])
        if identity not in result:
            new += 0 if known else 1
        result[identity] = row
    return list(result.values()), new
