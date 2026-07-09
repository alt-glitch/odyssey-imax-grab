#!/usr/bin/env python3
"""Render a Fandango-style seat map PNG from napi seatMap JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

BG = (23, 28, 32)            # #171C20
SEAT_AVAIL = (74, 167, 246)  # #4AA7F6
SEAT_AVAIL_EDGE = (120, 190, 250)
SEAT_ACCESS = (0, 71, 186)   # #0047BA
SEAT_RESERVED = (74, 78, 84)
SCREEN_ARC = (104, 104, 105) # #686869
TEXT = (242, 243, 243)
TEXT_DIM = (150, 154, 160)
BEST_FILL = (255, 205, 60)
BEST_EDGE = (255, 230, 130)
GOOD_FILL = (80, 220, 150)

SCALE = 2.2
MARGIN_X = 40
MARGIN_TOP = 150
MARGIN_BOTTOM = 70


def _new_canvas(width: int = 900, height: int = 360):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), BG)
    return img, ImageDraw.Draw(img)


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _draw_header(draw, width: int, title: str | None, subtitle: str | None) -> None:
    if title:
        draw.text((MARGIN_X, 18), title, font=_font(26, bold=True), fill=TEXT)
    if subtitle:
        draw.text((MARGIN_X, 52), subtitle, font=_font(17), fill=TEXT_DIM)


def _render_empty(out_path: str | Path, title: str | None, subtitle: str | None) -> str:
    width, height = 900, 320
    img, draw = _new_canvas(width, height)
    _draw_header(draw, width, title, subtitle)
    arc_top = MARGIN_TOP - 40
    arc_box = [MARGIN_X, arc_top - 26, width - MARGIN_X, arc_top + 34]
    draw.arc(arc_box, start=200, end=340, fill=SCREEN_ARC, width=6)
    msg = "No seat data returned"
    msg_font = _font(22, bold=True)
    msg_w = draw.textlength(msg, font=msg_font)
    draw.text(((width - msg_w) / 2, MARGIN_TOP + 34), msg, font=msg_font, fill=TEXT_DIM)
    out = Path(out_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    return str(out)


def render_seatmap(
    seatmap: dict,
    out_path: str | Path,
    best_ids: list[str] | set[str] | None = None,
    good_ids: list[str] | set[str] | None = None,
    title: str | None = None,
    subtitle: str | None = None,
) -> str:
    best_ids = set(best_ids or [])
    good_ids = set(good_ids or [])
    seats = seatmap.get("seats", [])
    if not seats:
        return _render_empty(out_path, title, subtitle)

    drawable = [s for s in seats if s.get("x") is not None and s.get("y") is not None]
    if not drawable:
        return _render_empty(out_path, title, subtitle)

    xs = [s["x"] for s in drawable]
    ys = [s["y"] for s in drawable]
    ws = [s.get("width", 12.7) for s in drawable]
    hs = [s.get("height", 12.7) for s in drawable]
    min_x, min_y = min(xs), min(ys)
    max_x = max(x + w for x, w in zip(xs, ws))
    max_y = max(y + h for y, h in zip(ys, hs))

    grid_w = (max_x - min_x) * SCALE
    grid_h = (max_y - min_y) * SCALE
    width = int(grid_w + 2 * MARGIN_X)
    height = int(grid_h + MARGIN_TOP + MARGIN_BOTTOM)
    width = max(width, 320)
    height = max(height, 240)

    img, draw = _new_canvas(width, height)

    def px(x, y):
        return (MARGIN_X + (x - min_x) * SCALE, MARGIN_TOP + (y - min_y) * SCALE)

    _draw_header(draw, width, title, subtitle)

    arc_top = MARGIN_TOP - 40
    arc_box = [MARGIN_X, arc_top - 26, width - MARGIN_X, arc_top + 34]
    draw.arc(arc_box, start=200, end=340, fill=SCREEN_ARC, width=6)
    screen_font = _font(15, bold=True)
    screen_w = draw.textlength("SCREEN", font=screen_font)
    draw.text(((width - screen_w) / 2, arc_top - 24), "SCREEN", font=screen_font, fill=TEXT_DIM)

    for seat in drawable:
        x, y = px(seat["x"], seat["y"])
        seat_w = seat.get("width", 12.7) * SCALE
        seat_h = seat.get("height", 12.7) * SCALE
        pad = seat_w * 0.12
        box = [x + pad, y + pad, x + seat_w - pad, y + seat_h - pad]
        radius = (seat_w - 2 * pad) * 0.32
        sid = seat.get("id")
        status = seat.get("status")
        seat_type = seat.get("type", "standard")

        if status == "A":
            if sid in best_ids:
                _rounded(draw, box, radius, BEST_FILL, outline=BEST_EDGE, width=2)
            elif sid in good_ids:
                _rounded(draw, box, radius, GOOD_FILL)
            elif seat_type in ("wheelchair", "companion"):
                _rounded(draw, box, radius, SEAT_ACCESS)
            else:
                _rounded(draw, box, radius, SEAT_AVAIL, outline=SEAT_AVAIL_EDGE, width=1)

            if seat_type in ("wheelchair", "companion"):
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                glyph = "\u267f" if seat_type == "wheelchair" else "+"
                glyph_font = _font(int(seat_h * 0.5), bold=True)
                glyph_w = draw.textlength(glyph, font=glyph_font)
                draw.text((cx - glyph_w / 2, cy - seat_h * 0.32), glyph, font=glyph_font, fill=(220, 230, 245))
        else:
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            mark = (box[2] - box[0]) * 0.34
            draw.line([(cx - mark, cy - mark), (cx + mark, cy + mark)], fill=SEAT_RESERVED, width=2)
            draw.line([(cx - mark, cy + mark), (cx + mark, cy - mark)], fill=SEAT_RESERVED, width=2)

    legend_y = height - MARGIN_BOTTOM + 20
    legend_x = MARGIN_X
    legend_font = _font(14)

    def chip(color, label, outline=None):
        nonlocal legend_x
        box = [legend_x, legend_y, legend_x + 16, legend_y + 16]
        if color is None:
            draw.line([(box[0], box[1]), (box[2], box[3])], fill=SEAT_RESERVED, width=2)
            draw.line([(box[0], box[3]), (box[2], box[1])], fill=SEAT_RESERVED, width=2)
        else:
            _rounded(draw, box, 5, color, outline=outline, width=1)
        draw.text((legend_x + 22, legend_y + 1), label, font=legend_font, fill=TEXT_DIM)
        legend_x += 26 + int(draw.textlength(label, font=legend_font)) + 26

    chip(BEST_FILL, "Best", outline=BEST_EDGE)
    chip(GOOD_FILL, "Good")
    chip(SEAT_AVAIL, "Available", outline=SEAT_AVAIL_EDGE)
    chip(None, "Taken")

    out = Path(out_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    return str(out)


def main() -> None:
    p = argparse.ArgumentParser(description="Render a Fandango seatMap JSON payload to PNG.")
    p.add_argument("seatmap_json", help="path to a saved seatMap JSON payload")
    p.add_argument("out_png", nargs="?", default="/tmp/seatmap.png", help="output PNG path")
    p.add_argument("--best", default="", help="comma-separated best seat IDs to highlight")
    p.add_argument("--good", default="", help="comma-separated good seat IDs to highlight")
    p.add_argument("--title", default="Seat map")
    p.add_argument("--subtitle", default="")
    args = p.parse_args()
    with Path(args.seatmap_json).expanduser().open() as f:
        seatmap = json.load(f)
    best = [x.strip() for x in args.best.split(",") if x.strip()]
    good = [x.strip() for x in args.good.split(",") if x.strip()]
    print(render_seatmap(seatmap, args.out_png, best_ids=best, good_ids=good, title=args.title, subtitle=args.subtitle))


if __name__ == "__main__":
    main()
