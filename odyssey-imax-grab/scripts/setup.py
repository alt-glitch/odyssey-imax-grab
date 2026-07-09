#!/usr/bin/env python3
"""Create an odyssey-imax-grab config for a user's theater/movie/date window."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import fandango_lib as fl  # noqa: E402


def split_csv(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def propose_row_tiers(row_letters: list[str], large_format: bool = True) -> dict[str, list[str]]:
    """Default heuristic: center/back-center rows are best for large formats."""
    if not row_letters:
        return {
            "best_rows": ["J", "K"],
            "good_rows": ["L", "H"],
            "ok_rows": ["G", "M", "F", "E"],
            "avoid_rows": ["A", "B", "C", "D", "N"],
        }

    n = len(row_letters)
    best_center = 0.68 if large_format else 0.52
    best_i = max(0, min(n - 1, round((n - 1) * best_center)))
    best = {best_i}
    if best_i + 1 < n:
        best.add(best_i + 1)
    good = {i for i in (best_i - 1, best_i + 2) if 0 <= i < n}
    front_avoid_last = 3 if large_format else 2
    avoid = {i for i in range(n) if i <= front_avoid_last or i >= n - 1}
    ok = set(range(n)) - best - good - avoid
    return {
        "best_rows": [row_letters[i] for i in sorted(best)],
        "good_rows": [row_letters[i] for i in sorted(good)],
        "ok_rows": [row_letters[i] for i in sorted(ok)],
        "avoid_rows": [row_letters[i] for i in sorted(avoid)],
    }


def find_movie_id(cfg: dict, movie_query: str, start_date: str) -> tuple[int | None, str | None, list[dict]]:
    movies = fl.list_movies_and_formats(cfg, start_date)
    q = movie_query.casefold()
    matches = [m for m in movies if q in str(m.get("title", "")).casefold()]
    if len(matches) == 1:
        return matches[0].get("id"), matches[0].get("title"), movies
    return None, None, movies


def sample_row_layout(cfg: dict) -> list[str]:
    for d in fl.daterange(cfg["start_date"], cfg["end_date"]):
        shows = fl.get_matching_showtimes(cfg, d)
        for show in shows:
            if not show.get("hash"):
                continue
            seatmap = fl.get_seatmap(show["hash"], cfg, d)
            rows = fl.row_letters_from_seat_ids(seatmap.get("seats", []))
            if rows:
                return rows
    return []


def print_questions() -> None:
    print("Ask the user for:")
    print("1. Theater/location: city, zip, theater name, or direct Fandango TMS hint such as AMC:AANEM.")
    print("   If they do not know the TMS, have them open the theater page on fandango.com and read")
    print("   the slug: .../amc-metreon-16-aanem/... means chain AMC and TMS AANEM.")
    print("2. Movie title and preferred format words, e.g. The Odyssey + IMAX 70mm or Dolby.")
    print("3. Start and end dates to monitor, YYYY-MM-DD.")
    print("4. Delivery destination for the Hermes cron, reusing an existing chat/channel id if available.")
    print("")
    print("Then run setup.py with --theater, --movie, --format-match, --format-label, --start-date, and --end-date.")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate ~/.hermes/odyssey-imax-grab/config.json.")
    p.add_argument("--config", default=str(fl.DEFAULT_CONFIG_PATH), help="config path to write")
    p.add_argument("--questions", action="store_true", help="print the questions the agent should ask")
    p.add_argument("--theater", help="direct theater hint, e.g. AMC:AANEM or AANEM")
    p.add_argument("--theater-name", help="override theater display name")
    p.add_argument("--theater-page-slug", help="override Fandango theater page slug")
    p.add_argument("--chain", help="override chain code")
    p.add_argument("--movie", help="movie title query")
    p.add_argument("--movie-id", type=int, help="Fandango movie id if already known")
    p.add_argument("--format-match", required=False, help="comma-separated amenity substrings, e.g. IMAX,70MM")
    p.add_argument("--format-label", required=False, help="friendly format label, e.g. IMAX 70mm")
    p.add_argument("--start-date", help="first date to monitor, YYYY-MM-DD")
    p.add_argument("--end-date", help="last date to monitor, YYYY-MM-DD")
    p.add_argument("--best-rows", help="override best rows, comma-separated")
    p.add_argument("--good-rows", help="override good rows, comma-separated")
    p.add_argument("--ok-rows", help="override ok rows, comma-separated")
    p.add_argument("--avoid-rows", help="override avoid rows, comma-separated")
    p.add_argument("--dry-run", action="store_true", help="print config instead of writing it")
    args = p.parse_args()

    if args.questions or not (args.theater and args.movie and args.start_date and args.end_date):
        print_questions()
        if not args.questions:
            raise SystemExit(2)
        return

    candidates = fl.discover_theaters(args.theater, sample_date=args.start_date)
    if not candidates and not (args.chain and args.theater_page_slug):
        raise SystemExit(
            "Could not resolve theater from Fandango napi. Use find_theater.py with a direct TMS hint "
            "or follow references/browseruse-fallback.md, then pass --chain and --theater-page-slug."
        )

    cand = candidates[0] if candidates else None
    chain = args.chain or (cand.chain if cand else "AMC")
    theater_tms = args.theater.split(":", 1)[-1].upper()
    if cand:
        theater_tms = cand.theater_tms
    cfg = {
        "theater_tms": theater_tms,
        "chain": chain,
        "theater_name": args.theater_name or (cand.theater_name if cand else theater_tms),
        "theater_page_slug": args.theater_page_slug or (cand.theater_page_slug if cand else ""),
        "movie_id": args.movie_id,
        "movie_title": args.movie,
        "format_match": split_csv(args.format_match or args.format_label or ""),
        "format_label": args.format_label or args.format_match or "",
        "start_date": args.start_date,
        "end_date": args.end_date,
    }
    cfg.update(fl.default_paths(args.config))

    if not cfg["movie_id"]:
        movie_id, movie_title, movies = find_movie_id(cfg, args.movie, args.start_date)
        if not movie_id:
            print("Could not uniquely resolve movie. Available movies/formats on start date:")
            print(json.dumps(movies, indent=2))
            raise SystemExit("Re-run with --movie-id.")
        cfg["movie_id"] = movie_id
        cfg["movie_title"] = movie_title or args.movie

    rows = sample_row_layout(cfg)
    tiers = propose_row_tiers(rows, large_format=True)
    for key, override in (
        ("best_rows", args.best_rows),
        ("good_rows", args.good_rows),
        ("ok_rows", args.ok_rows),
        ("avoid_rows", args.avoid_rows),
    ):
        cfg[key] = split_csv(override) if override else tiers[key]

    if args.dry_run:
        print(json.dumps(cfg, indent=2, sort_keys=True))
        return

    path = fl.save_config(cfg, args.config)
    cron_dir = Path("~/.hermes/scripts").expanduser()
    print(f"Wrote {path}")
    print("")
    print("Install the cron scripts under ~/.hermes/scripts/ so hermes --script can run them:")
    print("mkdir -p ~/.hermes/scripts")
    print(
        "cp "
        f"{SCRIPT_DIR / 'monitor_cron.py'} "
        f"{SCRIPT_DIR / 'fandango_lib.py'} "
        f"{SCRIPT_DIR / 'seatmap_render.py'} "
        "~/.hermes/scripts/"
    )
    print("")
    print("Install Pillow in the copied script venv for PNG rendering:")
    print(f"uv venv {cron_dir / 'odyssey-venv'}")
    print(f"VIRTUAL_ENV={cron_dir / 'odyssey-venv'} uv pip install Pillow")
    print("")
    print("Create the Hermes cron with no_agent delivery, for example:")
    print(
        "hermes cron create '*/10 * * * *' --no-agent --script monitor_cron.py "
        "--deliver telegram:<chat_id> --name odyssey-seatwatch"
    )
    print("")
    print(f"monitor_cron.py defaults to {fl.DEFAULT_CONFIG_PATH}; no --config is passed by Hermes cron.")


if __name__ == "__main__":
    main()
