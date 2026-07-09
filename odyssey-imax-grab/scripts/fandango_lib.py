#!/usr/bin/env python3
"""Config-driven Fandango showtime and seat-map helpers.

Public endpoints used here were proven against Fandango's web app:
  - /napi/theaterMovieShowtimes/<TMS_ID>
  - /napi/seatMap/<showtimeHashCode>

The important seat-selection rule is geometric: rank seats by x-coordinate
distance from the house center, never by the numeric part of the seat ID.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

APP_DIR = Path(os.environ.get("ODYSSEY_IMAX_GRAB_HOME", "~/.hermes/odyssey-imax-grab")).expanduser()
DEFAULT_CONFIG_PATH = APP_DIR / "config.json"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
)

TIER_RANK = {"BEST": 0, "GOOD": 1, "OK": 2, "AVOID": 3}
ROW_ID_RE = re.compile(r"^([A-Z]+)\d+$")


@dataclass(frozen=True)
class TheaterCandidate:
    theater_tms: str
    chain: str
    theater_name: str
    theater_page_slug: str
    city_state_zip: str = ""
    formats: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "theater_tms": self.theater_tms,
            "chain": self.chain,
            "theater_name": self.theater_name,
            "theater_page_slug": self.theater_page_slug,
            "city_state_zip": self.city_state_zip,
            "formats": list(self.formats),
        }


def default_paths(config_path: str | os.PathLike[str] | None = None) -> dict[str, str]:
    base = Path(config_path).expanduser().parent if config_path else APP_DIR
    return {
        "state_path": str(base / "state.json"),
        "png_path": str(base / "seatmap.png"),
    }


def load_config(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    config_path = Path(path or os.environ.get("ODYSSEY_IMAX_GRAB_CONFIG", DEFAULT_CONFIG_PATH)).expanduser()
    with config_path.open() as f:
        cfg = json.load(f)
    defaults = default_paths(config_path)
    for key, value in defaults.items():
        cfg.setdefault(key, value)
    cfg["_config_path"] = str(config_path)
    return cfg


def save_config(cfg: dict[str, Any], path: str | os.PathLike[str] | None = None) -> Path:
    config_path = Path(path or cfg.get("_config_path") or DEFAULT_CONFIG_PATH).expanduser()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    out = {k: v for k, v in cfg.items() if not k.startswith("_")}
    with config_path.open("w") as f:
        json.dump(out, f, indent=2, sort_keys=True)
        f.write("\n")
    return config_path


def curl_json(url: str, referer: str) -> dict[str, Any]:
    """GET a Fandango napi endpoint and return parsed JSON."""
    r = subprocess.run(
        [
            "curl",
            "-sS",
            "-w",
            "\n%{http_code}",
            url,
            "-H",
            "accept: */*",
            "-H",
            "accept-language: en-US,en;q=0.9",
            "-H",
            f"user-agent: {UA}",
            "-H",
            "x-requested-with: XMLHttpRequest",
            "-H",
            f"referer: {referer}",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    body, _, code = r.stdout.rpartition("\n")
    if code != "200":
        raise RuntimeError(f"HTTP {code} for {url}\n{r.stderr[:300]}\n{body[:500]}")
    return json.loads(body or "{}")


def theater_page_url(cfg: dict[str, Any], d: str | None = None) -> str:
    slug = cfg["theater_page_slug"].strip("/")
    if not slug.endswith("/theater-page"):
        slug = f"{slug}/theater-page"
    url = f"https://www.fandango.com/{slug}"
    query: dict[str, str] = {}
    if cfg.get("format_label"):
        query["format"] = cfg["format_label"]
    if d:
        query["date"] = d
    return f"{url}?{urlencode(query)}" if query else url


def daterange(start: str, end: str):
    d = date.fromisoformat(start)
    last = date.fromisoformat(end)
    while d <= last:
        yield d.isoformat()
        d += timedelta(days=1)


def showtimes_url(cfg: dict[str, Any], d: str) -> str:
    return (
        f"https://www.fandango.com/napi/theaterMovieShowtimes/{cfg['theater_tms']}"
        f"?chainCode={quote(str(cfg['chain']))}&startDate={d}"
        "&isdesktop=true&partnerRestrictedTicketing="
    )


def fetch_theater_movie_showtimes(cfg: dict[str, Any], d: str) -> dict[str, Any]:
    return curl_json(showtimes_url(cfg, d), theater_page_url(cfg, d))


def _matches_movie(movie: dict[str, Any], cfg: dict[str, Any]) -> bool:
    movie_id = cfg.get("movie_id")
    if movie_id is not None and str(movie.get("id")) == str(movie_id):
        return True
    wanted = str(cfg.get("movie_title", "")).casefold().strip()
    return bool(wanted and wanted in str(movie.get("title", "")).casefold())


def _matches_format(amenity_names: list[str], cfg: dict[str, Any]) -> bool:
    terms = [str(x).casefold() for x in cfg.get("format_match", []) if str(x).strip()]
    if not terms:
        return True
    joined = " ".join(amenity_names).casefold()
    return all(term in joined for term in terms)


def list_movies_and_formats(cfg: dict[str, Any], d: str) -> list[dict[str, Any]]:
    data = fetch_theater_movie_showtimes(cfg, d)
    out: list[dict[str, Any]] = []
    for movie in data.get("viewModel", {}).get("movies", []):
        formats: list[str] = []
        for variant in movie.get("variants", []):
            for ag in variant.get("amenityGroups", []):
                names = [a.get("name", "") for a in ag.get("amenities", []) if a.get("name")]
                if names:
                    formats.append(" + ".join(names))
                elif variant.get("filmFormatHeader"):
                    formats.append(str(variant["filmFormatHeader"]))
        out.append({"id": movie.get("id"), "title": movie.get("title"), "formats": sorted(set(formats))})
    return out


def get_matching_showtimes(cfg: dict[str, Any], d: str) -> list[dict[str, Any]]:
    """Return matching non-expired showtimes for date d.

    Each call re-fetches showtimes, which is required because Fandango's
    showtimeHashCode can change and should not be cached across runs.
    """
    data = fetch_theater_movie_showtimes(cfg, d)
    movies = data.get("viewModel", {}).get("movies", [])
    movie = next((m for m in movies if _matches_movie(m, cfg)), None)
    if not movie:
        return []

    out: list[dict[str, Any]] = []
    for variant in movie.get("variants", []):
        for ag in variant.get("amenityGroups", []):
            amenity_names = [a.get("name", "") for a in ag.get("amenities", [])]
            if not _matches_format(amenity_names, cfg):
                continue
            for st in ag.get("showtimes", []):
                if st.get("expired"):
                    continue
                out.append(
                    {
                        "date": st.get("date"),
                        "hash": st.get("showtimeHashCode"),
                        "buy_url": st.get("ticketingJumpPageURL"),
                        "matinee": st.get("matineeMessage") or "",
                        "type": st.get("type"),
                        "amenities": amenity_names,
                        "film_format_header": variant.get("filmFormatHeader"),
                    }
                )
    return out


def get_seatmap(hash_code: str, cfg: dict[str, Any], d: str) -> dict[str, Any]:
    url = f"https://www.fandango.com/napi/seatMap/{hash_code}"
    return curl_json(url, theater_page_url(cfg, d))


def center_x(seatmap: dict[str, Any], seats: list[dict[str, Any]] | None = None) -> float:
    seats = seats if seats is not None else seatmap.get("seats", [])
    xs = [s.get("x", 0) + s.get("width", 0) / 2.0 for s in seats if s.get("x") is not None]
    if xs:
        return (min(xs) + max(xs)) / 2.0
    return float(seatmap.get("totalWidth", 640)) / 2.0


def house_half_width(seats: list[dict[str, Any]]) -> float:
    xs = [s.get("x", 0) + s.get("width", 0) / 2.0 for s in seats if s.get("x") is not None]
    if xs:
        return (max(xs) - min(xs)) / 2.0
    return 320.0


def seat_row_letter(seat: dict[str, Any]) -> str | None:
    sid = str(seat.get("id", ""))
    m = ROW_ID_RE.match(sid)
    return m.group(1) if m else None


def row_letters_from_seat_ids(seats: list[dict[str, Any]]) -> list[str]:
    by_row: dict[int, str] = {}
    for seat in seats:
        row = seat.get("row")
        letter = seat_row_letter(seat)
        if isinstance(row, int) and letter:
            by_row.setdefault(row, letter)
    return [by_row[k] for k in sorted(by_row)]


def row_tier_map(cfg: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, tier in (
        ("best_rows", "BEST"),
        ("good_rows", "GOOD"),
        ("ok_rows", "OK"),
        ("avoid_rows", "AVOID"),
    ):
        for row in cfg.get(key, []):
            out[str(row).upper()] = tier
    return out


def rank_available_seats(seatmap: dict[str, Any], cfg: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    seats = seatmap.get("seats", [])
    cx = center_x(seatmap, seats)
    half_width = house_half_width(seats)
    tiers = row_tier_map(cfg)
    ranked: list[tuple[int, float, str, str, str]] = []
    for seat in seats:
        if seat.get("status") != "A":
            continue
        if seat.get("type") not in ("standard", None):
            continue
        sid = str(seat.get("id", ""))
        row_letter = seat_row_letter(seat) or str(seat.get("row", ""))
        tier = tiers.get(row_letter.upper(), "OK")
        base = TIER_RANK.get(tier, 2)
        dist = abs(seat.get("x", 1e9) + seat.get("width", 0) / 2.0 - cx)
        off_center = dist > (half_width * float(cfg.get("center_band", 0.35)))
        effective = min(base + 1, 3) if off_center else base
        ranked.append((effective, round(dist, 1), sid, tier, row_letter))
    ranked.sort()
    return [
        {"id": sid, "tier": tier, "row": row_letter, "center_distance": dist}
        for _rank, dist, sid, tier, row_letter in ranked[:limit]
    ]


def summarize_seatmap(seatmap: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    seats = seatmap.get("seats", [])
    return {
        "available": seatmap.get("totalAvailableSeatCount", sum(1 for s in seats if s.get("status") == "A")),
        "total": seatmap.get("totalSeatCount", len(seats)),
        "best": rank_available_seats(seatmap, cfg),
        "row_letters": row_letters_from_seat_ids(seats),
    }


def scan(cfg: dict[str, Any], include_seatmaps: bool = True) -> tuple[dict[str, Any], list[str]]:
    result: dict[str, Any] = {}
    errors: list[str] = []
    for d in daterange(cfg["start_date"], cfg["end_date"]):
        try:
            shows = get_matching_showtimes(cfg, d)
        except Exception as e:
            errors.append(f"{d} showtimes: {e}")
            continue
        for st in shows:
            key = f"{d} {st['date']}"
            rec = {
                "date": d,
                "time": st["date"],
                "matinee": st["matinee"],
                "hash": st["hash"],
                "buy_url": st["buy_url"],
                "page_url": theater_page_url(cfg, d),
                "amenities": st.get("amenities", []),
                "film_format_header": st.get("film_format_header"),
            }
            if include_seatmaps and st.get("hash"):
                try:
                    sm = get_seatmap(st["hash"], cfg, d)
                    rec.update(summarize_seatmap(sm, cfg))
                except Exception as e:
                    errors.append(f"{key} seatmap: {e}")
                    rec.update(available=None, total=None, best=[])
            result[key] = rec
    return result, errors


def load_state(cfg: dict[str, Any]) -> dict[str, Any]:
    path = Path(cfg["state_path"]).expanduser()
    try:
        with path.open() as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(cfg: dict[str, Any], state: dict[str, Any]) -> None:
    path = Path(cfg["state_path"]).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write("\n")


def format_when(rec: dict[str, Any]) -> str:
    try:
        return datetime.fromisoformat(rec["date"]).strftime("%a %b %-d") + f", {rec['time']}"
    except Exception:
        return f"{rec.get('date')} {rec.get('time')}"


def candidate_from_showtimes_payload(data: dict[str, Any]) -> TheaterCandidate | None:
    details = data.get("viewModel", {}).get("theater", {}).get("details", {})
    if not details:
        return None
    page = str(details.get("theaterPageUrl") or "").strip("/")
    if not page:
        slugged = details.get("sluggedName")
        formatted = details.get("formattedID") or details.get("id", "").lower()
        page = f"{slugged}-{formatted}/theater-page" if slugged and formatted else ""
    formats: set[str] = set()
    for movie in data.get("viewModel", {}).get("movies", []):
        for variant in movie.get("variants", []):
            for ag in variant.get("amenityGroups", []):
                names = [a.get("name", "") for a in ag.get("amenities", []) if a.get("name")]
                formats.update(names)
    if not details.get("id") or not details.get("chainCode") or not page:
        return None
    return TheaterCandidate(
        theater_tms=details["id"],
        chain=details["chainCode"],
        theater_name=details.get("name", ""),
        theater_page_slug=page,
        city_state_zip=details.get("cityStateZip", ""),
        formats=tuple(sorted(formats)),
    )


def lookup_known_theater(tms_id: str, chain: str, sample_date: str | None = None) -> TheaterCandidate | None:
    cfg = {
        "theater_tms": tms_id.upper(),
        "chain": chain.upper(),
        "theater_page_slug": f"theater-{tms_id.lower()}/theater-page",
        "format_label": "",
    }
    d = sample_date or date.today().isoformat()
    data = fetch_theater_movie_showtimes(cfg, d)
    return candidate_from_showtimes_payload(data)


def discover_theaters(query: str, sample_date: str | None = None) -> list[TheaterCandidate]:
    """Best-effort theater discovery.

    Fandango's search/autosuggest endpoint changes more often than the showtime
    and seat-map napi endpoints. This function supports direct TMS hints such as
    "AANEM" or "AMC:AANEM". If generic search is unavailable, callers should use
    the browseruse fallback documented in references/browseruse-fallback.md.
    """
    q = query.strip()
    candidates: list[TheaterCandidate] = []
    direct = re.fullmatch(r"(?:(?P<chain>[A-Za-z]+):)?(?P<tms>[A-Za-z0-9]{4,8})", q)
    if direct:
        chain = (direct.group("chain") or "AMC").upper()
        try:
            cand = lookup_known_theater(direct.group("tms"), chain, sample_date)
            if cand:
                candidates.append(cand)
        except Exception:
            pass

    # These URLs are intentionally isolated as an adapter seam. If Fandango's
    # current search schema is captured in a browser session, add a parser here.
    attempts = [
        f"https://www.fandango.com/napi/theaters?location={quote(q)}",
        f"https://www.fandango.com/napi/autocomplete?searchTerm={quote(q)}",
        f"https://www.fandango.com/napi/search?searchTerm={quote(q)}",
    ]
    for url in attempts:
        try:
            data = curl_json(url, "https://www.fandango.com/")
        except Exception:
            continue
        candidates.extend(parse_theater_search_adapter(data))

    dedup: dict[tuple[str, str], TheaterCandidate] = {}
    for cand in candidates:
        dedup[(cand.chain, cand.theater_tms)] = cand
    return list(dedup.values())


def parse_theater_search_adapter(data: dict[str, Any]) -> list[TheaterCandidate]:
    """Adapter seam for Fandango theater search schemas.

    Keep this permissive so a newly captured schema can be wired in by mapping
    fields to TheaterCandidate without changing setup.py or monitor_cron.py.
    """
    out: list[TheaterCandidate] = []
    containers: list[Any] = [data]
    for key in ("theaters", "items", "results", "suggestions"):
        value = data.get(key)
        if isinstance(value, list):
            containers.extend(value)
    vm = data.get("viewModel")
    if isinstance(vm, dict):
        for key in ("theaters", "items", "results", "suggestions"):
            value = vm.get(key)
            if isinstance(value, list):
                containers.extend(value)

    for item in containers:
        if not isinstance(item, dict):
            continue
        details = item.get("details") if isinstance(item.get("details"), dict) else item
        tms = details.get("id") or details.get("theaterId") or details.get("tmsId") or details.get("tms")
        chain = details.get("chainCode") or details.get("circuit") or details.get("chain")
        name = details.get("name") or details.get("theaterName") or details.get("title")
        page = details.get("theaterPageUrl") or details.get("url") or details.get("link")
        if not (tms and chain and name and page):
            continue
        formats = details.get("formats") or details.get("amenities") or []
        format_names = []
        for value in formats:
            if isinstance(value, dict):
                format_names.append(str(value.get("name") or value.get("code") or ""))
            else:
                format_names.append(str(value))
        out.append(
            TheaterCandidate(
                theater_tms=str(tms),
                chain=str(chain),
                theater_name=str(name),
                theater_page_slug=str(page).strip("/"),
                city_state_zip=str(details.get("cityStateZip") or details.get("location") or ""),
                formats=tuple(sorted(x for x in format_names if x)),
            )
        )
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Scan configured Fandango movie showtimes and seats.")
    p.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="config JSON path")
    p.add_argument("--fast", action="store_true", help="skip seat-map requests")
    p.add_argument("--movies", action="store_true", help="list movies and formats on start_date")
    args = p.parse_args()

    cfg = load_config(args.config)
    if args.movies:
        print(json.dumps(list_movies_and_formats(cfg, cfg["start_date"]), indent=2))
        return
    shows, errors = scan(cfg, include_seatmaps=not args.fast)
    print(f"Scanned {len(shows)} showtimes for {cfg.get('movie_title')} ({cfg['start_date']} -> {cfg['end_date']})")
    for key in sorted(shows):
        rec = shows[key]
        seats = "seatmap n/a"
        if rec.get("available") is not None:
            seats = f"{rec['available']}/{rec['total']} avail"
        best = ", ".join(f"{b['id']}({b['tier']})" for b in rec.get("best", [])[:4])
        print(f"  {key:20} {seats:16} best: {best}")
    if errors:
        print("\nERRORS:")
        for err in errors:
            print("  " + err)


if __name__ == "__main__":
    main()
