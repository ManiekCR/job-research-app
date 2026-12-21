"""The Minijob run, triggered by the button on /minijobs. Separate from main.py: its own
sources, tables and workflow, and no LLM calls."""

from __future__ import annotations

import os
import traceback

from dotenv import load_dotenv

import minijobs
import minijobs_db
from minijob_sources import adzuna, arbeitsagentur, existing, jobspy_source, xing
from minijob_sources.base import Minijob

LOOKBACK_DAYS = 28

# Order matters for duplicates: the first source wins (Arbeitsagentur has type and pay).
# Xing goes last because it is deliberately slow.
SOURCES = [arbeitsagentur, adzuna, jobspy_source, *existing.ADAPTERS, xing]


def fetch_all() -> list[Minijob]:
    jobs: list[Minijob] = []
    for source in SOURCES:
        try:
            found = source.fetch(LOOKBACK_DAYS)
            print(f"  [{source.SOURCE_NAME}] {len(found)} result(s), "
                  f"{len(minijobs.build_rows(found))} kept.", flush=True)
            jobs += found
        except Exception as error:
            # A failing source must not stop the others. Only the error type is printed:
            # some messages contain the request URL, and these logs are public.
            print(f"  [{source.SOURCE_NAME}] FAILED: {type(error).__name__}", flush=True)
    return jobs


def main() -> None:
    load_dotenv()
    user_id = os.environ["APP_USER_ID"]
    run_id = minijobs_db.create_run(user_id)
    try:
        rows = minijobs.build_rows(fetch_all())
        rows, new = minijobs.merge_with_existing(minijobs_db.existing_jobs(user_id), rows)
        minijobs_db.upsert_jobs(user_id, rows)
        minijobs_db.finish_run(run_id, "done", len(rows), new)
        print(f"Done: {new} new Minijob(s) out of {len(rows)} kept.")
    except Exception:
        log = traceback.format_exc()
        minijobs_db.finish_run(run_id, "error", 0, 0, log)
        print(log)
        raise


if __name__ == "__main__":
    main()
