# Browseruse Fallback

Use this when Fandango theater discovery fails, a chain has a changed search schema, or the setup flow cannot resolve a theater from `napi` alone.

The core showtime and seat-map endpoints are stable enough to keep using once you have `theater_tms`, `chain`, and `theater_page_slug`. The fragile piece is generic theater search.

## If the User Does Not Know Their TMS

Ask them to open `https://www.fandango.com/`, search for their theater, and open the theater page. Read the theater URL slug: for example, `.../amc-metreon-16-aanem/...` means `chain` is `AMC` and `theater_tms` is `AANEM`. Do not rely on guessed TMS IDs: Fandango TMS IDs are global, and a guessed `CHAIN:TMS` can resolve to another chain's theater. If the slug alone is not enough, continue with the network-capture procedure below and look for the theater search XHR or the showtimes request.

## Goal

Capture enough live browser network information to fill a config or update the adapter seam:

```json
{
  "theater_tms": "AANEM",
  "chain": "AMC",
  "theater_name": "AMC Metreon 16",
  "theater_page_slug": "amc-metreon-16-aanem/theater-page"
}
```

Optionally capture a search endpoint response and wire it into `parse_theater_search_adapter()` in `scripts/fandango_lib.py`.

## Procedure

1. Open `https://www.fandango.com/` in a browser automation session.
2. Search for the user's city, zip, or theater name.
3. Open the target theater page.
4. In the browser console/network log, filter for `fetch` or `XHR` calls containing `/napi/`.
5. Record the theater page URL. The slug is the path before query parameters, for example `/amc-metreon-16-aanem/theater-page`.
6. Look for `/napi/theaterMovieShowtimes/<TMS_ID>?chainCode=<CHAIN>&startDate=...`. Extract `<TMS_ID>` and `<CHAIN>`.
7. Save a representative JSON response. Confirm it contains `viewModel.theater.details.id`, `chainCode`, `name`, and `theaterPageUrl`.
8. If the browser shows a search/autosuggest endpoint that returns theater candidates, save its URL, request headers, and a trimmed response sample.
9. Add or update a parser branch in `parse_theater_search_adapter()` that maps the captured schema into `TheaterCandidate`.
10. Run `find_theater.py '<same query>' --json` to confirm the adapter returns structured candidates.

If `find_theater.py CHAIN:TMS` warns that Fandango returned a different `chainCode`, stop and re-check the real theater page slug or network request before generating config.

## Console Snippet

If the browser tool can evaluate JavaScript before the flow, inject this to log fetch calls:

```javascript
(() => {
  const origFetch = window.fetch;
  window.fetch = async (...args) => {
    const res = await origFetch(...args);
    try {
      const url = String(args[0] && args[0].url ? args[0].url : args[0]);
      if (url.includes('/napi/')) console.log('[napi fetch]', url, res.status);
    } catch (e) {}
    return res;
  };
})();
```

If DevTools network capture is available, prefer it because it includes response previews and request headers.

## Degradation Rule

Do not block monitoring just because generic discovery is unavailable. Ask the user for a direct Fandango theater URL or a `CHAIN:TMS_ID` hint, then use the stable showtime endpoint to inspect theater details and formats.
