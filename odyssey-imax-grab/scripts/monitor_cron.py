#!/usr/bin/env python3
"""Hermes cron entry: scan Fandango, diff state, emit alert text and MEDIA PNG."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
VENV_PY = SCRIPT_DIR / "odyssey-venv" / "bin" / "python"

if not os.environ.get("_ODYSSEY_IMAX_GRAB_REEXEC"):
    try:
        import PIL  # noqa: F401
    except Exception:
        if VENV_PY.exists() and Path(sys.executable).resolve() != VENV_PY.resolve():
            os.environ["_ODYSSEY_IMAX_GRAB_REEXEC"] = "1"
            os.execv(str(VENV_PY), [str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]])

sys.path.insert(0, str(SCRIPT_DIR))
import fandango_lib as fl  # noqa: E402

LOGIN_NOTE = "Buy links open Fandango's ticketing flow; sign in there to check out."


def tier_ids(rec: dict, tier: str) -> set[str]:
    return {b["id"] for b in rec.get("best", []) if b.get("tier") == tier}


def fmt_show(rec: dict) -> str:
    seats = "seats n/a"
    if rec.get("available") is not None:
        seats = f"{rec['available']}/{rec['total']} seats"
    best = ", ".join(f"{b['id']}({b['tier']})" for b in rec.get("best", [])[:5]) or "-"
    matinee = f"  {rec['matinee']}" if rec.get("matinee") else ""
    return (
        f"* {rec['date']} {rec['time']} - {seats}{matinee}\n"
        f"  best: {best}\n"
        f"  tickets: {rec.get('buy_url') or rec.get('page_url')}"
    )


def render_best_show_png(cfg: dict, candidates: list[dict]) -> str | None:
    """Render the most useful changed show. Rendering is best-effort."""
    if not candidates:
        return None
    try:
        import seatmap_render as sr
    except Exception:
        return None

    def score(rec: dict):
        n_best = sum(1 for b in rec.get("best", []) if b.get("tier") == "BEST")
        n_good = sum(1 for b in rec.get("best", []) if b.get("tier") == "GOOD")
        return (-n_best, -n_good, rec.get("date", ""), rec.get("time", ""))

    rec = sorted(candidates, key=score)[0]
    if not rec.get("hash"):
        return None
    try:
        seatmap = fl.get_seatmap(rec["hash"], cfg, rec["date"])
        summary = fl.summarize_seatmap(seatmap, cfg)
        best_ids = [b["id"] for b in summary["best"] if b["tier"] == "BEST"]
        good_ids = [b["id"] for b in summary["best"] if b["tier"] == "GOOD"]
        title = f"{cfg.get('movie_title', 'Movie')} - {cfg.get('format_label', 'Fandango')}"
        subtitle = (
            f"{cfg.get('theater_name', cfg.get('theater_tms'))} - "
            f"{fl.format_when(rec)} - {summary['available']}/{summary['total']} seats open"
        )
        return sr.render_seatmap(seatmap, cfg["png_path"], best_ids=best_ids, good_ids=good_ids, title=title, subtitle=subtitle)
    except Exception:
        return None


def build_alert(cfg: dict, cur: dict, prev: dict, errors: list[str]) -> tuple[str, list[dict]]:
    prev_shows = prev.get("shows", {})
    first_run = not prev.get("initialized") and not prev_shows
    lines: list[str] = []
    png_candidates: list[dict] = []

    label = f"{cfg.get('movie_title', 'Movie')} {cfg.get('format_label', '')}".strip()
    theater = cfg.get("theater_name", cfg.get("theater_tms", "theater"))

    if first_run:
        lines.append(f"{label} monitor is live - {theater}")
        lines.append(f"Tracking {len(cur)} showtimes, {cfg['start_date']} -> {cfg['end_date']}. Baseline snapshot:")
        lines.append("")
        with_prime = [
            cur[k]
            for k in sorted(cur)
            if any(b.get("tier") in ("BEST", "GOOD") for b in cur[k].get("best", []))
        ]
        if with_prime:
            lines.append("Shows with best/good seats open now:")
            for rec in with_prime[:12]:
                lines.append(fmt_show(rec))
            lines.append("")
            png_candidates = with_prime
        lines.append(f"({len(cur)} total showtimes tracked; future runs are silent unless something changes.)")
    else:
        new_shows: list[dict] = []
        newly_best: list[dict] = []
        reopened: list[dict] = []
        for key, rec in sorted(cur.items()):
            old = prev_shows.get(key)
            if old is None:
                new_shows.append(rec)
                continue
            old_best = tier_ids(old, "BEST")
            new_best = tier_ids(rec, "BEST")
            if new_best - old_best and not old_best:
                newly_best.append(rec)
            old_available = old.get("available") or 0
            new_available = rec.get("available") or 0
            threshold = int(cfg.get("reopen_threshold", 5))
            if old_available <= threshold < new_available:
                reopened.append(rec)

        if new_shows:
            lines.append(f"New {label} showtime(s):")
            for rec in new_shows:
                lines.append(fmt_show(rec))
            lines.append("")
        if newly_best:
            lines.append("Best-tier center seats just opened up:")
            for rec in newly_best:
                lines.append(fmt_show(rec))
            lines.append("")
        if reopened:
            lines.append("Showtime reopened from near-sold-out:")
            for rec in reopened:
                lines.append(fmt_show(rec))
            lines.append("")
        png_candidates = newly_best or reopened or new_shows

    body = "\n".join(lines).strip()
    if not cur and errors:
        fail_lines = [f"{label} monitor: scan failed"]
        fail_lines.extend("  " + e for e in errors[:5])
        body = "\n".join(fail_lines)
    return body, png_candidates


def main() -> None:
    p = argparse.ArgumentParser(description="Run the Fandango seat monitor cron once.")
    p.add_argument("--config", default=str(fl.DEFAULT_CONFIG_PATH), help="config JSON path")
    p.add_argument("--dry-run", action="store_true", help="scan and print without saving state")
    p.add_argument("--force", action="store_true", help="ignore previous state and emit a baseline")
    args = p.parse_args()

    cfg = fl.load_config(args.config)
    cur, errors = fl.scan(cfg, include_seatmaps=True)
    prev = {} if args.force else fl.load_state(cfg)
    body, png_candidates = build_alert(cfg, cur, prev, errors)

    if not args.dry_run:
        fl.save_state(cfg, {"shows": cur, "errors": errors, "initialized": True})

    if body:
        print(body)
        png = render_best_show_png(cfg, png_candidates)
        if png:
            print(f"MEDIA:{png}")


if __name__ == "__main__":
    main()
