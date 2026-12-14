"""The expected look of each marker (MS-43, MS-44), written from the table of the requirement."""

from __future__ import annotations

from domain.market_structure.marker_appearance import MarkerAppearance

LEVEL_HIGH = MarkerAppearance("▽", "above", "#1E88E5", "levels.regular")
LEVEL_LOW = MarkerAppearance("△", "below", "#1E88E5", "levels.regular")
LIQUIDITY_HIGH = MarkerAppearance("▽", "above", "#FB8C00", "levels.liquidity")
LIQUIDITY_LOW = MarkerAppearance("△", "below", "#FB8C00", "levels.liquidity")
TREND = MarkerAppearance("●", None, "#FDD835", "trends")

# (kind, role) of a marker id `<TF>:<kind>:<minute>:<role>`: the role of a level is its side, else the trend.
LOOKS = {
    ("level", "high"): LEVEL_HIGH,
    ("level", "low"): LEVEL_LOW,
    ("ext", "down"): LIQUIDITY_LOW,
    ("int", "down"): LIQUIDITY_HIGH,
    ("cand", "down"): LIQUIDITY_HIGH,
    ("ext", "up"): LIQUIDITY_HIGH,
    ("int", "up"): LIQUIDITY_LOW,
    ("cand", "up"): LIQUIDITY_LOW,
    ("trend", "down"): TREND,
    ("trend", "up"): TREND,
    ("break", "down"): TREND,
    ("break", "up"): TREND,
}


def look_of(marker_id: str) -> MarkerAppearance:
    """Return the expected look of the `create` of `marker_id`."""
    _, kind, _, role = marker_id.split(":")
    return LOOKS[(kind, role)]
