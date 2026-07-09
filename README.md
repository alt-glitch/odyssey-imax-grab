# odyssey-imax-grab

A shareable Hermes Agent skill for monitoring Fandango movie showtimes and live seat availability. It can watch a specific movie at a specific theater, rank the best available seats from Fandango's public `napi` seat-map JSON, render a seat-map PNG, and alert through a Hermes `no_agent` cron only when something changes.

Install:

```bash
hermes skills install alt-glitch/odyssey-imax-grab/odyssey-imax-grab
```

The proven starting point monitored The Odyssey in IMAX 70mm at AMC Metreon 16, but the skill is config-driven and can be used for other Fandango theaters, movies, formats, and date windows.

## Layout

```text
odyssey-imax-grab/
  SKILL.md
  references/
  scripts/
```

Core scripts:

- `scripts/find_theater.py` resolves or inspects Fandango theater metadata.
- `scripts/setup.py` writes `~/.hermes/odyssey-imax-grab/config.json`.
- `scripts/monitor_cron.py` scans, diffs, renders a PNG, and emits Hermes cron output.
- `scripts/fandango_lib.py` contains the generalized Fandango API and seat-ranking logic.
- `scripts/seatmap_render.py` renders Fandango-style dark seat maps with readable reserved-seat marks.

## Quick Smoke Test

```bash
python odyssey-imax-grab/scripts/find_theater.py AMC:AANEM --sample-date 2026-07-25
python odyssey-imax-grab/scripts/setup.py --questions
```

For PNG rendering:

```bash
uv venv odyssey-imax-grab/scripts/odyssey-venv
VIRTUAL_ENV="$PWD/odyssey-imax-grab/scripts/odyssey-venv" uv pip install Pillow
```

See `odyssey-imax-grab/SKILL.md` for the full Hermes workflow.
