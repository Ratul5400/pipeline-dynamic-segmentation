"""Length-weighted summaries of segments, and re-segmentation.

Everything here weights by length. A summary computed this way does not change
when the same pipe is cut into more or fewer pieces, which is the property a
route-level risk figure needs.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .events import EventError
from .overlay import NOT_EVALUATED, Segment


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value)


def length_weighted_mean(segments: Sequence[Segment], key: str) -> Tuple[Optional[float], float]:
    """Return (mean of a numeric attribute weighted by length, evaluated length).

    Segments whose value is not a number (for example NOT_EVALUATED) are left
    out of both figures. The mean is None if nothing was evaluated.
    """
    weighted = 0.0
    evaluated = 0.0
    for s in segments:
        value = s.attrs.get(key)
        if _is_number(value):
            weighted += value * s.length
            evaluated += s.length
    return (weighted / evaluated if evaluated > 0 else None), evaluated


def integral(segments: Sequence[Segment], key: str) -> float:
    """Sum of value x length over the segments where the value is a number."""
    return sum(s.attrs[key] * s.length for s in segments if _is_number(s.attrs.get(key)))


def share_by_value(segments: Sequence[Segment], key: str) -> Dict[Any, float]:
    """Share of total length taken by each value of an attribute."""
    total = sum(s.length for s in segments)
    if total <= 0:
        return {}
    shares: Dict[Any, float] = {}
    for s in segments:
        value = s.attrs.get(key, NOT_EVALUATED)
        shares[value] = shares.get(value, 0.0) + s.length / total
    return shares


def fixed_breaks(start: float, end: float, step: float) -> List[float]:
    """Breakpoints every `step` from start, always ending exactly at end."""
    if step <= 0:
        raise EventError("step must be positive")
    breaks = [start]
    k = 1
    while start + k * step < end - 1e-9:
        breaks.append(start + k * step)
        k += 1
    breaks.append(end)
    return breaks


def resegment(
    segments: Sequence[Segment],
    breaks: Sequence[float],
    numeric: Sequence[str] = (),
    categorical: Sequence[str] = (),
    fill: Any = NOT_EVALUATED,
) -> List[Segment]:
    """Re-cut one route's segments at the given breakpoints.

    numeric attributes become the length-weighted mean of the evaluated part
    of each new segment; categorical attributes become the value covering the
    greatest length (the earlier one along the route wins a tie). An attribute
    with nothing evaluated in a new segment gets the fill value.
    """
    if len({s.route_id for s in segments}) > 1:
        raise EventError("resegment works on one route at a time")
    ordered = sorted(segments, key=lambda s: s.from_m)
    route_id = ordered[0].route_id if ordered else ""
    out: List[Segment] = []
    for a, b in zip(breaks, breaks[1:]):
        if not b > a:
            raise EventError("breaks must be strictly increasing")
        pieces = []
        for s in ordered:
            overlap = min(s.to_m, b) - max(s.from_m, a)
            if overlap > 1e-9:
                pieces.append((overlap, s))
        attrs: Dict[str, Any] = {}
        for key in numeric:
            weighted = sum(w * s.attrs[key] for w, s in pieces if _is_number(s.attrs.get(key)))
            evaluated = sum(w for w, s in pieces if _is_number(s.attrs.get(key)))
            attrs[key] = weighted / evaluated if evaluated > 0 else fill
        for key in categorical:
            lengths: Dict[Any, float] = {}
            for w, s in pieces:
                value = s.attrs.get(key, fill)
                lengths[value] = lengths.get(value, 0.0) + w
            attrs[key] = max(lengths, key=lambda v: lengths[v]) if lengths else fill
        out.append(Segment(route_id, a, b, attrs))
    return out
