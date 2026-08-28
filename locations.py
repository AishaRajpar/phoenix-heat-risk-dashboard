"""
Points of interest and study-area polygons for Phoenix, AZ.

Coordinates are [longitude, latitude] to match GeoJSON convention used by
the FortyGuard API (handbook §7.6).
"""

# Named points across Phoenix chosen for contrasting microclimates:
# dense downtown asphalt, industrial south side, leafy east-side neighborhood,
# and a park/mountain preserve as a "cool zone" baseline.
PHOENIX_POIS = [
    {"name": "Downtown Phoenix", "lon": -112.0740, "lat": 33.4484, "type": "urban_core"},
    {"name": "South Phoenix (Industrial)", "lon": -112.0713, "lat": 33.3931, "type": "industrial"},
    {"name": "Arcadia", "lon": -111.9989, "lat": 33.5083, "type": "residential"},
    {"name": "Desert Ridge", "lon": -111.9700, "lat": 33.6700, "type": "suburban"},
    {"name": "South Mountain Park", "lon": -112.0616, "lat": 33.3406, "type": "park_preserve"},
    {"name": "Sky Harbor Airport Area", "lon": -112.0078, "lat": 33.4342, "type": "industrial"},
    {"name": "Encanto Park", "lon": -112.0879, "lat": 33.4757, "type": "park_preserve"},
]

def make_point_aoi(lon: float, lat: float, half_extent_deg: float = 0.0025) -> dict:
    """
    Build a small square polygon AOI around a point, for per-location heatmap
    calls. ~0.0025 deg ~= 250-280m half-extent at Phoenix's latitude, so the
    box is roughly 500m across -- a handful of 60-100m tiles, well within any
    area cap, and consistent with how the FortyGuard quickstart's parcel
    notebooks size site-level AOIs.
    """
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [lon - half_extent_deg, lat - half_extent_deg],
                        [lon + half_extent_deg, lat - half_extent_deg],
                        [lon + half_extent_deg, lat + half_extent_deg],
                        [lon - half_extent_deg, lat + half_extent_deg],
                        [lon - half_extent_deg, lat - half_extent_deg],
                    ]],
                },
            }
        ],
    }


# A small downtown polygon (~well under the 130 km^2 / 50 mi^2 cap in §7.7)
# for heatmap tile generation.
DOWNTOWN_PHOENIX_POLYGON = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [-112.0850, 33.4380],
                    [-112.0620, 33.4380],
                    [-112.0620, 33.4600],
                    [-112.0850, 33.4600],
                    [-112.0850, 33.4380],  # first == last, closes the ring
                ]],
            },
        }
    ],
}
