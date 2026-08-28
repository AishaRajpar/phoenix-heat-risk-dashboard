"""
Heat-risk classification.

Uses NOAA/NWS heat-index risk bands (in Fahrenheit) as a defensible,
citable public standard for turning a raw temperature/heat-index value
into a risk category and a simple alert.
"""

from dataclasses import dataclass


@dataclass
class RiskLevel:
    label: str
    color: str       # hex, for charts/badges
    description: str


RISK_BANDS = [
    (125.0, RiskLevel("Extreme Danger", "#7f0000",
                       "Heat stroke highly likely with continued exposure.")),
    (103.0, RiskLevel("Danger", "#d7191c",
                       "Heat cramps/exhaustion likely; heat stroke possible.")),
    (90.0,  RiskLevel("Extreme Caution", "#fdae61",
                       "Heat cramps/exhaustion possible with prolonged exposure.")),
    (80.0,  RiskLevel("Caution", "#ffffbf",
                       "Fatigue possible with prolonged exposure/activity.")),
    (float("-inf"), RiskLevel("Low", "#2c7bb6",
                       "No significant heat risk expected.")),
]


def classify(temp_f: float) -> RiskLevel:
    """Return the RiskLevel bucket for a given temperature / heat-index value (°F)."""
    for threshold, level in RISK_BANDS:
        if temp_f >= threshold:
            return level
    return RISK_BANDS[-1][1]


def celsius_to_fahrenheit(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def is_alertable(temp_f: float, alert_threshold_f: float = 103.0) -> bool:
    """Simple alert rule: flag anything at/above 'Danger' by default."""
    return temp_f >= alert_threshold_f
