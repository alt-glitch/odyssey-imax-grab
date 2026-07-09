#!/usr/bin/env python3
"""Find or inspect Fandango theaters for this skill."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import fandango_lib as fl  # noqa: E402


TMS_HINT = (
    "To find the theater TMS, open the theater's page on fandango.com and read "
    "the URL slug: for example, .../amc-metreon-16-aanem/... means chain AMC "
    "and TMS AANEM. See references/browseruse-fallback.md."
)


def hinted_chain(query: str) -> str | None:
    m = re.fullmatch(r"(?P<chain>[A-Za-z]+):[A-Za-z0-9]{4,8}", query.strip())
    return m.group("chain").upper() if m else None


def warn_chain_mismatch(query: str, candidates: list[fl.TheaterCandidate]) -> None:
    expected = hinted_chain(query)
    if not expected:
        return
    for cand in candidates:
        actual = cand.chain.upper()
        if actual != expected:
            print(
                f"WARNING: hinted chain {expected} but Fandango returned {actual} "
                f"for TMS {cand.theater_tms}. Verify the theater URL slug or network "
                "showtimes request before using this config.",
                file=sys.stderr,
            )


def main() -> None:
    p = argparse.ArgumentParser(
        description=(
            "Discover Fandango theater metadata. Direct TMS hints like AANEM "
            "or AMC:AANEM are the most reliable; generic search falls back to "
            "best-effort adapters."
        )
    )
    p.add_argument("query", help="city/zip/theater name, or direct TMS id such as AANEM or AMC:AANEM")
    p.add_argument("--sample-date", help="date to inspect for showtimes/formats, YYYY-MM-DD")
    p.add_argument("--json", action="store_true", help="print raw JSON candidates")
    args = p.parse_args()

    candidates = fl.discover_theaters(args.query, sample_date=args.sample_date)
    warn_chain_mismatch(args.query, candidates)
    if args.json:
        if not candidates:
            print(TMS_HINT, file=sys.stderr)
        print(json.dumps([c.as_dict() for c in candidates], indent=2))
        return
    if not candidates:
        print("No theater candidates resolved from Fandango napi search.")
        print(TMS_HINT)
        return
    for idx, cand in enumerate(candidates, 1):
        print(f"{idx}. {cand.theater_name} ({cand.chain}:{cand.theater_tms})")
        if cand.city_state_zip:
            print(f"   {cand.city_state_zip}")
        print(f"   page: {cand.theater_page_slug}")
        if cand.formats:
            print(f"   formats: {', '.join(cand.formats[:16])}")


if __name__ == "__main__":
    main()
