# odyssey-imax-grab

A shareable Hermes Agent skill for monitoring Fandango movie showtimes and live seat availability. It can watch a specific movie at a specific theater, rank the best available seats from Fandango's public `napi` seat-map JSON, render a seat-map PNG, and alert through a Hermes `no_agent` cron only when something changes.

Install:

```bash
hermes skills install alt-glitch/odyssey-imax-grab/odyssey-imax-grab
```

The proven starting point monitored The Odyssey in IMAX 70mm at AMC Metreon 16, but the skill is config-driven and can be used for other Fandango theaters, movies, formats, and date windows.

After install, run commands from the installed skill directory:

```bash
SKILL_DIR="$HOME/.hermes/skills/alt-glitch/odyssey-imax-grab"
cd "$SKILL_DIR"
```

For a checkout of this repository, use `SKILL_DIR="$PWD/odyssey-imax-grab"` from the repository root, or `cd odyssey-imax-grab` before running the `scripts/...` commands below.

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
python scripts/find_theater.py AMC:AANEM --sample-date 2026-07-25
python scripts/setup.py --questions
```

For a Hermes cron, copy the runtime scripts to the cron script directory, create the sibling Pillow venv there, and use the real `hermes cron create` syntax:

```bash
mkdir -p ~/.hermes/scripts
cp scripts/monitor_cron.py scripts/fandango_lib.py scripts/seatmap_render.py ~/.hermes/scripts/
uv venv ~/.hermes/scripts/odyssey-venv
VIRTUAL_ENV="$HOME/.hermes/scripts/odyssey-venv" uv pip install Pillow
hermes cron create '*/10 * * * *' --no-agent --script monitor_cron.py --deliver telegram:<chat_id> --name odyssey-seatwatch
```

`monitor_cron.py` defaults to `~/.hermes/odyssey-imax-grab/config.json`, so the Hermes `--script` cron does not need command arguments.

See `odyssey-imax-grab/SKILL.md` for the full Hermes workflow.
