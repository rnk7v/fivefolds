# Fivefolds

A free daily five-letter word puzzle. Guess the word in six tries, with colour-coded feedback after each valid guess.

[Play Fivefolds](https://playfivefolds.pages.dev/)

![Fivefolds — daily word puzzle](assets/og.png)

## Features

- A deterministic daily puzzle, with a new word at local midnight.
- Physical and on-screen keyboard controls, with hard mode and repeated-letter scoring.
- Local statistics, streaks, guess distribution and shareable results.
- Dark theme, high contrast and reduced-motion settings.
- Local progress and manual backup/restore; no account required.
- Installable progressive web app with offline play after the first successful online load.

## Run locally

The checked-in `dist/` is the supplied production snapshot. Serve it at the root of a local HTTP origin:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Open http://127.0.0.1:8000/. The simple Python server does not apply the Cloudflare `_headers` rules; production does. A different origin has separate local storage.

## Build and verify

Requires Python 3 and Node.js. The builder uses a local esbuild if available, otherwise tries `esbuild@0.25.5` via npx and retains unminified source if minification is unavailable.

```sh
python3 tools/verify.py
python3 tools/build.py
python3 tools/verify.py --rebuilt
```

The build strips diagnostics from production, checks JavaScript syntax, validates asset references, generates the service worker and builds a hash-based Content Security Policy. The source contains browser diagnostics at `src/index.html#self-test` when served for development. For example, serve the repository root with `python3 -m http.server 8001 --bind 127.0.0.1` and open `http://127.0.0.1:8001/src/index.html#self-test`. The source page's absolute production asset URLs may not resolve at that development URL; use `dist/` for normal play. Diagnostics are not included in the production snapshot.

## Layout

- `src/index.html` — game, UI, bundled word lists and development diagnostics.
- `assets/` — icons, sharing art, manifest and service-worker template.
- `tools/` — Python build, asset generation and snapshot verification.
- `dist/` — supplied production snapshot; rebuilds may have different bytes depending on the minifier.

## Data and licensing

Progress and settings are stored on the device. Back up your progress before clearing site data. The daily answer logic and word lists are bundled with the client, not a server-side anti-cheat system.

This repository is public for inspection. No open-source license was included with the supplied project. Word-list provenance and redistribution terms have not been independently established; confirm applicable rights before redistribution or reuse. No new license is asserted here.
