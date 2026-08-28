# 🌡️ Phoenix Heat Risk Dashboard

Built for **FortyGuard Hackathon'26 — "Building the World's Temperature AI"**
Track: Resilient Cities & Infrastructure / general Impact & Relevance

A Streamlit dashboard that uses the FortyGuard Temperature API to identify
unusual heat and highlight high-risk zones across Phoenix, AZ. It visualizes
temperature trends, compares locations side-by-side, and raises simple
heat-risk alerts.

## Features

- **Overview & Alerts** — current conditions across 7 Phoenix locations,
  color-coded by NWS heat-risk band, with an alert banner for anything at
  or above a configurable threshold (default 103°F / "Danger").
- **Trends** — daily temperature trend for a chosen location over a date
  range, with an alert-threshold reference line.
- **Compare Locations** — side-by-side comparison of multiple points at a
  given date/time (hottest vs coolest, spread in °F).
- **Heatmap** — calls `POST /v1/heatmap` over a fixed downtown-Phoenix
  polygon to generate a tile-by-tile thermal map.
- **Demo mode** — every tab works with synthetic-but-realistic Phoenix
  summer data with zero API calls, so you (or judges) can explore the app
  without an API key or spending credits.

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and paste your real FORTYGUARD_API_KEY

streamlit run app.py
```

Open the local URL Streamlit prints (usually http://localhost:8501).

## Data source

All live data comes from the **FortyGuard Temperature API**
(`https://api.fortyguard.com`), via the **official `fortyguard` Python
client** (vendored into this project's `fortyguard/` folder, MIT-licensed,
sourced from FortyGuard's own `temperature-api-quickstart` repo) rather than
a hand-rolled HTTP wrapper — so payload shapes and response parsing are
correct, not guessed.

- `client.create_heatmap(...)` — tile-by-tile thermal map over a small
  polygon. This project uses it as the *primary* temperature source: for
  each point of interest, a small (~500m) box is queried and the mean tile
  temperature (`stats_data.temperature_stats.mean`, °C) becomes that
  location's reading. This mirrors how FortyGuard's own use-case notebooks
  source point temperatures.
- Auth via `api-key` header, key read from `FORTYGUARD_API_KEY` in `.env`.
- Async submit → poll pattern (`GET /v1/status/{activity_id}`) handled
  internally by the client.

**Why not `env_params` for temperature?** Per FortyGuard's own docs,
`env_params` *takes* a `temperature` value as an input anchor (to derive
heat index / apparent temperature / humidity) rather than returning a raw
reading — using it standalone for "what's the temperature here" produces
wrong results. This project sticks to `create_heatmap` for that purpose,
which is a more direct, cheaper, better-fit source. `env_params` is a good
follow-up feature if you want to add heat-index/AQI context later — see the
`environmental_parameters()` method already available in `fortyguard/client.py`.

## Project structure

```
app.py                 Streamlit UI (4 tabs)
fortyguard/              Official FortyGuard Python client (vendored, MIT license)
data_sources.py         Demo-vs-live data layer, sourced from create_heatmap
locations.py             Phoenix points of interest + AOI polygon builders
risk.py                  NWS-based heat-risk classification + alert rule
requirements.txt
.env.example
```

## Coverage & constraints (per hackathon rules)

- U.S.-only coverage — this project is scoped to Phoenix, AZ.
- Dates from 2021-01-01 to now (+12h for heatmap forecasting).
- Downtown polygon is kept well under the ~130 km² AOI cap.

## Submission checklist (from the handbook)

- [ ] Live demo link (deploy via Streamlit Community Cloud — free, fast)
- [ ] Public/judge-accessible repo, with `hackathon@fortyguard.com` added
      as a collaborator, and this README as the "how to run" doc
- [ ] Demo video (≤3 minutes)
- [ ] Written summary (≤500 words): problem → user → FortyGuard
      endpoints/features used → measured result

## License / usage note

Built using FortyGuard's Temperature API under the Hackathon'26 trial
credentials, for hackathon purposes only, per the event's Terms &
Conditions.
