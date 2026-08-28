"""
Data access layer for the dashboard.

Two modes, selected in the Streamlit sidebar:
  - "Demo (sample data)": synthetic but realistic Phoenix summer temperatures,
    no API key needed, no credits spent.
  - "Live (FortyGuard API)": real calls through fortyguard.FortyGuardClient.

LIVE DATA STRATEGY
-------------------
Per the FortyGuard quickstart's own guidance, `env_params` needs a
`temperature` value as an *input* (an "anchor" the endpoint uses to derive
heat index / apparent temperature / humidity-driven metrics) -- it does not
hand back a raw temperature on its own. The actual measured temperature at a
point comes from `create_heatmap`'s tile grid (Celsius, via `stats_data` /
`map_data.features[].properties`).

So for this dashboard's core "how hot is it here" question, we call
`create_heatmap` over a small (~500m) box around each point of interest and
use `stats_data.temperature_stats.mean` as that location's temperature.
This matches how the quickstart's own use-case notebooks source temperature
for point-based analysis, and keeps things to one endpoint / one call per
location instead of a two-step heatmap-then-env_params chain.
"""

import datetime as dt
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import streamlit as st

from locations import make_point_aoi
from risk import celsius_to_fahrenheit

# --------------------------------------------------------------------- #
# Demo mode: synthetic but realistic Phoenix summer temperatures
# --------------------------------------------------------------------- #

DEMO_PEAK_TEMP_F = {
    "urban_core": 110,
    "industrial": 113,
    "residential": 106,
    "suburban": 104,
    "park_preserve": 100,
    "default": 107,
}
DEMO_DAILY_SWING_F = 18


def _demo_temp_for(poi: dict, when: dt.datetime) -> float:
    peak = DEMO_PEAK_TEMP_F.get(poi.get("type"), DEMO_PEAK_TEMP_F["default"])
    hour = when.hour + when.minute / 60.0
    closeness_to_peak = max(0.0, 1 - abs(((hour - 15.5 + 12) % 24) - 12) / 12.0)
    temp = peak - DEMO_DAILY_SWING_F * (1 - closeness_to_peak)
    seed = hash((poi["name"], when.date().isoformat())) % 1000
    rng = random.Random(seed)
    noise = rng.uniform(-1.5, 1.5)
    return round(temp + noise, 1)


# --------------------------------------------------------------------- #
# Live mode: real FortyGuard API calls
# --------------------------------------------------------------------- #

@st.cache_data(show_spinner=False, ttl=3600)
def _live_point_temperature_f(_client, lon: float, lat: float,
                               date_str: str, time_str: str) -> dict:
    """Call create_heatmap over a small box and return mean tile temp in F."""
    polygon = make_point_aoi(lon, lat)
    resp = _client.create_heatmap(
        polygon_aoi=polygon,
        start_date=date_str,
        start_time=time_str,
        filter_type=1,
        granularity=100,
        poll_interval=2.0,
        timeout=60.0,
    )
    result = resp["result"]
    mean_c = _extract_mean_temp_c(result)
    return {
        "temp_f": round(celsius_to_fahrenheit(mean_c), 1),
        "heat_index_f": None,
        "aqi": None,
        "raw": result,
    }


def _extract_mean_temp_c(result: dict) -> float:
    """
    Pull a mean tile temperature (°C) out of a create_heatmap result,
    tolerating a couple of plausible response shapes.
    """
    # Shape A (cached sample data): result["stats_data"]["temperature_stats"]["mean"]
    stats_data = result.get("stats_data")
    if isinstance(stats_data, dict):
        temp_stats = stats_data.get("temperature_stats")
        if isinstance(temp_stats, dict) and "mean" in temp_stats:
            return temp_stats["mean"]
        # Shape B: mean directly under stats_data
        if "mean" in stats_data:
            return stats_data["mean"]

    # Shape C: compute it ourselves from the tile list, if present
    map_data = result.get("map_data")
    if isinstance(map_data, dict):
        feats = map_data.get("features") or []
        vals = [
            f["properties"]["average_temperature"]
            for f in feats
            if isinstance(f.get("properties"), dict) and "average_temperature" in f["properties"]
        ]
        if vals:
            return sum(vals) / len(vals)

    # Nothing matched -- surface exactly what we got so we can fix parsing fast.
    raise KeyError(
        "Could not find a mean temperature in the API response. "
        f"Top-level keys were: {list(result.keys())}. "
        f"stats_data keys were: {list(stats_data.keys()) if isinstance(stats_data, dict) else stats_data}. "
        "Please share this message so the parsing can be corrected."
    )


def get_current_conditions(mode: str, client: Optional[object], poi: dict,
                            when: dt.datetime) -> dict:
    if mode == "demo":
        temp_f = _demo_temp_for(poi, when)
        return {"temp_f": temp_f, "heat_index_f": temp_f + 3, "aqi": None, "raw": None}

    return _live_point_temperature_f(
        client, poi["lon"], poi["lat"],
        when.strftime("%Y-%m-%d"), when.strftime("%H:%M"),
    )


def get_current_conditions_bulk(mode: str, client: Optional[object], pois: list,
                                 when: dt.datetime, max_workers: int = 7) -> dict:
    """
    Fetch current conditions for multiple POIs concurrently instead of one
    at a time -- turns ~5 minutes of sequential live API calls into roughly
    the time of a single call. Returns {poi_name: conditions_dict_or_exception}.
    """
    if mode == "demo":
        return {poi["name"]: get_current_conditions(mode, client, poi, when) for poi in pois}

    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_to_name = {
            pool.submit(get_current_conditions, mode, client, poi, when): poi["name"]
            for poi in pois
        }
        for future in as_completed(future_to_name):
            name = future_to_name[future]
            try:
                results[name] = future.result()
            except Exception as e:
                results[name] = e
    return results


def get_trend(mode: str, client: Optional[object], poi: dict,
               start_date: dt.date, end_date: dt.date, hour: int = 15,
               max_workers: int = 8) -> list:
    """
    Return a list of {date, temp_f} across a date range for one location,
    sampled at a fixed hour (default 3pm, near typical peak heat).
    Live-mode calls are fetched concurrently to avoid a long sequential wait.
    """
    all_dates = []
    d = start_date
    while d <= end_date:
        all_dates.append(d)
        d += dt.timedelta(days=1)

    if mode == "demo":
        return [
            {"date": d, "temp_f": _demo_temp_for(poi, dt.datetime(d.year, d.month, d.day, hour, 0))}
            for d in all_dates
        ]

    def fetch_one(d):
        when = dt.datetime(d.year, d.month, d.day, hour, 0)
        conditions = get_current_conditions(mode, client, poi, when)
        return d, conditions["temp_f"]

    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(fetch_one, d) for d in all_dates]
        for future in as_completed(futures):
            d, temp_f = future.result()
            results[d] = temp_f

    return [{"date": d, "temp_f": results[d]} for d in all_dates]


def get_heatmap_tiles(mode: str, client: Optional[object], polygon_aoi: dict,
                       when: dt.datetime, granularity: int = 100) -> list:
    if mode == "demo":
        return _demo_heatmap_tiles(polygon_aoi)

    resp = client.create_heatmap(
        polygon_aoi=polygon_aoi,
        start_date=when.strftime("%Y-%m-%d"),
        start_time=when.strftime("%H:%M"),
        filter_type=1,
        granularity=granularity,
    )
    features = resp["result"]["map_data"]["features"]
    tiles = []
    for feat in features:
        coords = feat["geometry"]["coordinates"][0]
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        centroid_lon = sum(lons) / len(lons)
        centroid_lat = sum(lats) / len(lats)
        avg_c = feat["properties"]["average_temperature"]
        tiles.append({
            "lon": centroid_lon,
            "lat": centroid_lat,
            "temp_f": round(celsius_to_fahrenheit(avg_c), 1),
        })
    return tiles


def _demo_heatmap_tiles(polygon_aoi: dict) -> list:
    coords = polygon_aoi["features"][0]["geometry"]["coordinates"][0]
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)

    grid_n = 12
    rng = random.Random(42)
    tiles = []
    for i in range(grid_n):
        for j in range(grid_n):
            lon = min_lon + (max_lon - min_lon) * (i + 0.5) / grid_n
            lat = min_lat + (max_lat - min_lat) * (j + 0.5) / grid_n
            dx = (i - grid_n / 2) / (grid_n / 2)
            dy = (j - grid_n / 2) / (grid_n / 2)
            dist = (dx ** 2 + dy ** 2) ** 0.5
            base = 112 - 10 * dist
            temp_f = round(base + rng.uniform(-2, 2), 1)
            tiles.append({"lon": lon, "lat": lat, "temp_f": temp_f})
    return tiles