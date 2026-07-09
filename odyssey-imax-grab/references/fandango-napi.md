# Fandango NAPI Reference

This skill uses Fandango's public web `napi` endpoints. Browser cookies copied from a live session are not required for the proven showtime and seat-map calls; most copied cookies are Akamai or Adobe analytics noise.

## Required Headers

Use these headers for both endpoints:

```text
accept: */*
user-agent: Mozilla/5.0 ... Chrome/... Safari/...
x-requested-with: XMLHttpRequest
referer: https://www.fandango.com/<theater-slug>/theater-page?date=YYYY-MM-DD
```

`accept-language` is harmless and included by the scripts.

## Showtimes

```text
GET https://www.fandango.com/napi/theaterMovieShowtimes/<TMS_ID>?chainCode=<CHAIN>&startDate=YYYY-MM-DD&isdesktop=true&partnerRestrictedTicketing=
```

Example:

```text
https://www.fandango.com/napi/theaterMovieShowtimes/AANEM?chainCode=AMC&startDate=2026-07-25&isdesktop=true&partnerRestrictedTicketing=
```

Relevant response shape:

```json
{
  "viewModel": {
    "theater": {
      "details": {
        "id": "AANEM",
        "chainCode": "AMC",
        "name": "AMC Metreon 16",
        "theaterPageUrl": "/amc-metreon-16-aanem/theater-page"
      }
    },
    "movies": [
      {
        "id": 241283,
        "title": "The Odyssey",
        "variants": [
          {
            "filmFormatHeader": "Premium Format",
            "amenityGroups": [
              {
                "amenities": [{"name": "IMAX 70MM Film"}],
                "showtimes": [
                  {
                    "date": "10:00a",
                    "expired": false,
                    "type": "Reserved Seating",
                    "showtimeHashCode": "v2-...",
                    "ticketingJumpPageURL": "https://tickets.fandango.com/...",
                    "matineeMessage": "..."
                  }
                ]
              }
            ]
          }
        ]
      }
    ]
  }
}
```

Match movies by `movie_id` when known. Match formats by substrings in `amenities[].name`, such as `IMAX` and `70MM`. `filmFormatHeader` is useful context but is not specific enough by itself for formats like IMAX 70mm.

## Seat Map

Always re-fetch showtimes first, then call the seat-map endpoint with the current `showtimeHashCode`.

```text
GET https://www.fandango.com/napi/seatMap/<showtimeHashCode>
```

Relevant response shape:

```json
{
  "seats": [
    {
      "id": "G17",
      "row": 7,
      "column": 18,
      "x": 352.4,
      "y": 160.1,
      "width": 17.6,
      "height": 17.6,
      "type": "standard",
      "status": "A"
    }
  ],
  "totalAvailableSeatCount": 42,
  "totalSeatCount": 412,
  "totalWidth": 640
}
```

Seat statuses:

- `A` means available.
- `R` means reserved.

Known seat types include `standard`, `companion`, and `wheelchair`.

## Critical Quirks

1. Seat-ID number is reversed versus column index in some rows. In a 34-wide row, `G34` can be far left and `G1` far right. Rank by x-coordinate distance from geometric center, using `x + width / 2`.
2. Rows can skip `I`. Detect row letters from actual seat IDs with a regex such as `^([A-Z]+)\d+$`.
3. Wheelchair and companion seats should be rendered but excluded from best-seat ranking unless the user explicitly asks for accessible seating.
4. Fandango has two front ends, older `smp__seats-container` and newer dark `seat-map__`. Both are backed by the same seat-map JSON.
5. Verified dark-theme colors: background `#171C20`, available `#4AA7F6`, wheelchair/companion `#0047BA`, selected `#FF7300`, screen arc `#686869`. This skill renders reserved seats as a grey `x` because it is clearer in alerts than Fandango's hollow/invisible reserved state.

## Discovery Adapter

`scripts/fandango_lib.py` has `discover_theaters()` and `parse_theater_search_adapter()` as the theater-search adapter seam. The showtime endpoint itself can return theater details when `TMS_ID` and `chainCode` are known, which is why direct hints like `AMC:AANEM` are the most reliable setup path.
