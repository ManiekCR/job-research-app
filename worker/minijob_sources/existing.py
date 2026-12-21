"""Arbeitnow, Greenhouse and Lever have no search: we reuse the main adapters as they are
and convert their results. minijobs.py keeps only the ones that are Minijobs."""

from __future__ import annotations

from datetime import datetime, timezone

from sources import arbeitnow, greenhouse, lever
from sources.base import RawJob

from .base import Minijob


def from_raw(raw: RawJob) -> Minijob:
    return Minijob(
        source=raw.source,
        external_id=raw.external_id,
        title=raw.title,
        url=raw.url,
        company_name=raw.company_name,
        location=raw.location or None,
        is_remote=raw.remote,
        posted_at=datetime.fromtimestamp(raw.created_at, tz=timezone.utc).date().isoformat(),
        description=raw.description,
    )


class _Wrapped:
    def __init__(self, module):
        self.module = module
        self.SOURCE_NAME = module.SOURCE_NAME

    def fetch(self, lookback_days: int) -> list[Minijob]:
        return [from_raw(job) for job in self.module.fetch(lookback_days * 24)]


ADAPTERS = [_Wrapped(module) for module in (arbeitnow, greenhouse, lever)]
