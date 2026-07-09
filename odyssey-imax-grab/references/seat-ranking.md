# Seat Ranking

The ranking policy is intentionally separate from the Fandango API plumbing. The API tells us which seats exist and whether they are available; the config tells us which rows the user considers best.

## Geometry First

Do not rank by seat number. Rank by x-coordinate distance from the seating block's geometric center:

```python
seat_center = seat["x"] + seat["width"] / 2
house_center = (min(seat_centers) + max(seat_centers)) / 2
distance = abs(seat_center - house_center)
```

This handles the Fandango quirk where a row's seat ID numbers can run right-to-left while x-coordinates run left-to-right.

## Row Tiers

The config controls row tiers:

```json
{
  "best_rows": ["J", "K"],
  "good_rows": ["L", "H"],
  "ok_rows": ["G", "M", "F", "E"],
  "avoid_rows": ["A", "B", "C", "D", "N"]
}
```

The ranking sorts by:

1. Effective row tier.
2. X-coordinate distance from center.
3. Seat id for stable output.

The code demotes a seat by one tier if it is outside the central band. This prevents an edge seat in a nominally perfect row from beating a centered seat one row away. The default `center_band` is `0.35`, meaning the central 70% of the house is not demoted.

## Large-Format Heuristic

For a generic auditorium, the best row is often near the physical middle. For a true large-format IMAX 70mm room, the sweet spot often skews farther back because the screen is taller and closer. `setup.py` samples a seat map, detects actual row letters from seat IDs, and proposes:

- best rows around 65-70% back,
- good rows adjacent to those,
- front rows and the very back row as avoid.

Review this with local knowledge. For AMC Metreon 16 IMAX 70mm, the proven defaults are `J/K` best, `L/H` good, `G/M/F/E` ok, and `A/B/C/D/N` avoid.

## Accessible Seats

Rows can include wheelchair and companion seats. The renderer displays them, but best-seat ranking filters to `type == "standard"`. If the user wants accessible seat monitoring, add a separate ranking mode rather than mixing those seats into the default ranking.
