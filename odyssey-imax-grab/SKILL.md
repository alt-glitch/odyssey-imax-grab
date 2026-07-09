---
name: odyssey-imax-grab
description: Use this when a user wants to monitor movie tickets, watch for seats, track IMAX 70mm seats, use Fandango, get notified when tickets or seats open, render a seat map PNG, or create a cron seat watch for a theater/movie/date window.
---

# Odyssey IMAX Grab

Monitor a Fandango movie at a specific theater, rank live available seats, render a PNG seat map, and deliver alerts from a Hermes cron.

Linked references:

- `references/fandango-napi.md` - endpoints, schemas, headers, and quirks.
- `references/seat-ranking.md` - row-tier policy and tuning for each auditorium.
- `references/browseruse-fallback.md` - browser/network fallback when theater discovery changes.

## Quick Start

1. Install the skill:

```bash
hermes skills install alt-glitch/odyssey-imax-grab/odyssey-imax-grab
```

2. Ask the user for their theater/location, movie, preferred format, date range, and alert destination. Reuse an existing Telegram/Discord/etc chat id from the user's prior Hermes crons when available.

   If city/name search fails, ask them to open the theater page on fandango.com and read the slug: `.../amc-metreon-16-aanem/...` means chain `AMC`, TMS `AANEM`; see `references/browseruse-fallback.md`.

3. If the user knows the Fandango theater id, resolve it directly:

```bash
python odyssey-imax-grab/scripts/find_theater.py AMC:AANEM --sample-date 2026-07-25
```

4. Generate config:

```bash
python odyssey-imax-grab/scripts/setup.py \
  --theater AMC:AANEM \
  --movie "The Odyssey" \
  --format-match "IMAX,70MM" \
  --format-label "IMAX 70mm" \
  --start-date 2026-07-25 \
  --end-date 2026-08-02
```

5. Install Pillow in the dedicated script venv for PNG rendering:

```bash
uv venv odyssey-imax-grab/scripts/odyssey-venv
VIRTUAL_ENV="$PWD/odyssey-imax-grab/scripts/odyssey-venv" uv pip install Pillow
```

6. Smoke test:

```bash
python odyssey-imax-grab/scripts/monitor_cron.py --config ~/.hermes/odyssey-imax-grab/config.json --dry-run --force
```

7. Create a Hermes `no_agent` cron. Empty stdout means no alert; non-empty stdout is delivered. PNGs are attached by printing `MEDIA:/path/to/seatmap.png`.

```bash
cronjob create --no-agent --schedule '*/10 * * * *' -- \
  python /absolute/path/to/odyssey-imax-grab/scripts/monitor_cron.py \
  --config ~/.hermes/odyssey-imax-grab/config.json
```

## Workflow

1. Run `setup.py --questions` and ask the user the missing inputs.
2. Run `find_theater.py` with a direct `CHAIN:TMS_ID` if possible. Generic city/name search is best effort because Fandango's search schema changes more often than showtimes/seat maps.
3. Run `setup.py` with the selected theater/movie/format/dates. It resolves the movie id, samples a seat map, detects row letters from seat IDs, proposes row tiers, and writes `~/.hermes/odyssey-imax-grab/config.json`.
4. Review row tiers in the config. For true large-format IMAX 70mm rooms, the sweet spot is usually slightly behind the geometric row center.
5. Run `monitor_cron.py --dry-run --force`.
6. Create the Hermes cron with `--no-agent` and the user's messaging delivery target.

## Pitfalls

- Always fetch showtimes first and use the current `showtimeHashCode` before fetching `/napi/seatMap/...`; do not cache hashes across runs.
- Seat numbers are reversed versus x position in some houses. Example: in a 34-wide row, `G34` can be far left and `G1` far right. Rank by `x + width / 2` distance from the house center.
- Rows can skip `I`. Detect row letters by regex on actual seat IDs, not by `A..Z` assumptions.
- Wheelchair and companion seats appear in the map. The ranking filters to `type == "standard"`.
- Fandango has older `smp__seats-container` and newer dark `seat-map__` front ends, but both consume the same `napi/seatMap` JSON. Render from JSON.
- System Python may be PEP-668 managed, and `uv venv` may not include pip. Use `uv venv <dir> && VIRTUAL_ENV=<abs> uv pip install Pillow`. `monitor_cron.py` re-execs into `scripts/odyssey-venv/bin/python` once if `PIL` is missing.
- PNG rendering is best effort. Scan and state persistence still run if Pillow or rendering fails.

## Advanced

- Use `references/fandango-napi.md` when modifying endpoint calls or schema parsing.
- Use `references/seat-ranking.md` before changing row tiers or center-band logic.
- Use `references/browseruse-fallback.md` if Fandango theater discovery fails or a chain needs a captured adapter.
