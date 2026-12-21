"""Database reads and writes of the Minijob run. Its own tables only."""

from __future__ import annotations

from datetime import datetime, timezone

from db import get_client

_PAGE = 1000  # PostgREST returns at most this many rows per request


def create_run(user_id: str) -> str:
    result = get_client().table("minijob_runs").insert({"user_id": user_id}).execute()
    return result.data[0]["id"]


def finish_run(run_id: str, status: str, found: int, new: int, log: str | None = None) -> None:
    get_client().table("minijob_runs").update(
        {
            "status": status,
            "jobs_found": found,
            "jobs_new": new,
            "log": log,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("id", run_id).execute()


def existing_jobs(user_id: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = (
            get_client()
            .table("minijobs")
            .select("source, external_id, company_name, title, sources_seen")
            .eq("user_id", user_id)
            .order("id")
            .range(len(rows), len(rows) + _PAGE - 1)
            .execute()
            .data
        )
        rows += page
        if len(page) < _PAGE:
            return rows


def upsert_jobs(user_id: str, rows: list[dict]) -> None:
    """`status` and `first_seen_at` are never sent, so a rescan can't overwrite them."""
    now = datetime.now(timezone.utc).isoformat()
    payload = [{**row, "user_id": user_id, "last_seen_at": now} for row in rows]
    for start in range(0, len(payload), 200):
        get_client().table("minijobs").upsert(
            payload[start : start + 200], on_conflict="user_id,source,external_id"
        ).execute()
