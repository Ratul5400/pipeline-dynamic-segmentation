"""Synthetic event layers for examples and tests.

Everything here is generated from a random seed. It describes no real
pipeline, operator or location.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence

from .events import Event

ROUTE_ID = "SYN-001"
ROUTE_LENGTH_FT = 52800.0  # ten miles


def _blocks(
    rng: random.Random,
    route_id: str,
    length: float,
    mean_block: float,
    values: Sequence,
    weights: Sequence[float],
    leave_gap: Optional[float] = None,
) -> List[Event]:
    events: List[Event] = []
    cursor = 0.0
    while cursor < length:
        size = max(50.0, rng.expovariate(1.0 / mean_block))
        end = min(length, round(cursor + size, 1))
        if end - cursor < 1.0:
            break
        value = rng.choices(values, weights)[0]
        if leave_gap is None or rng.random() > leave_gap:
            events.append(Event(route_id, cursor, end, value))
        cursor = end
    return events


def generate_layers(seed: int = 7, route_id: str = ROUTE_ID, length: float = ROUTE_LENGTH_FT) -> Dict[str, List[Event]]:
    """Return synthetic layers keyed by name, with measures in feet.

    flood_zone        categorical; "SFHA" marks a mapped special flood hazard area
    slope_deg         numeric; maximum slope near the line, in degrees
    soil_corrosivity  categorical; has unmapped stretches on purpose
    material          categorical pipe material
    """
    rng = random.Random(seed)
    slope_classes = _blocks(rng, route_id, length, 2500.0, ("LOW", "MODERATE", "HIGH"), (0.6, 0.3, 0.1))
    slope_range = {"LOW": (0.5, 6.0), "MODERATE": (6.0, 18.0), "HIGH": (18.0, 35.0)}
    slope = [
        Event(e.route_id, e.from_m, e.to_m, round(rng.uniform(*slope_range[e.value]), 1))
        for e in slope_classes
    ]
    return {
        "flood_zone": _blocks(rng, route_id, length, 4000.0, ("X", "SFHA"), (0.75, 0.25)),
        "slope_deg": slope,
        "soil_corrosivity": _blocks(
            rng, route_id, length, 3000.0, ("LOW", "MODERATE", "HIGH"), (0.4, 0.4, 0.2), leave_gap=0.12
        ),
        "material": _blocks(
            rng, route_id, length, 8000.0, ("PE", "STEEL_COATED", "STEEL_BARE", "CAST_IRON"), (0.5, 0.3, 0.12, 0.08)
        ),
    }
