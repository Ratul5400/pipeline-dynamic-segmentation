"""Dynamic segmentation: overlay event layers into homogeneous segments.

The route is cut wherever any layer changes value. Each resulting segment has
exactly one value for every layer. A stretch that a layer does not cover is
given an explicit fill value (NOT_EVALUATED by default), so that "no hazard"
and "nobody looked" cannot be confused downstream.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence

from .events import Event, EventError, clip, find_overlaps, sort_events

NOT_EVALUATED = "NOT_EVALUATED"


@dataclass
class Segment:
    """A stretch of route on which every overlaid layer is constant."""

    route_id: str
    from_m: float
    to_m: float
    attrs: Dict[str, Any] = field(default_factory=dict)

    @property
    def length(self) -> float:
        return self.to_m - self.from_m


def overlay(
    route_id: str,
    start: float,
    end: float,
    layers: Mapping[str, Sequence[Event]],
    fill: Any = NOT_EVALUATED,
) -> List[Segment]:
    """Cut one route into segments that are homogeneous in every layer.

    layers maps a layer name to its events. Events of other routes are
    ignored. Each layer must be free of overlaps on this route; resolve them
    first with events.resolve_overlaps, which makes the choice explicit.

    The segments returned are contiguous, cover [start, end] exactly, and
    adjacent segments always differ in at least one attribute.
    """
    if not end > start:
        raise EventError(f"route {route_id!r} must have end > start (got {start} to {end})")

    prepared: Dict[str, List[Event]] = {}
    points = {start, end}
    for name, events in layers.items():
        evs = clip([e for e in events if e.route_id == route_id], start, end)
        if find_overlaps(evs):
            raise EventError(
                f"layer {name!r} has overlapping events on route {route_id!r}; "
                "call resolve_overlaps on it first"
            )
        evs = sort_events(evs)
        prepared[name] = evs
        for e in evs:
            points.add(e.from_m)
            points.add(e.to_m)

    ordered = sorted(points)
    cursor = {name: 0 for name in prepared}
    segments: List[Segment] = []
    for a, b in zip(ordered, ordered[1:]):
        attrs: Dict[str, Any] = {}
        for name, evs in prepared.items():
            i = cursor[name]
            while i < len(evs) and evs[i].to_m <= a:
                i += 1
            cursor[name] = i
            attrs[name] = evs[i].value if i < len(evs) and evs[i].from_m <= a else fill
        if segments and segments[-1].attrs == attrs:
            segments[-1] = Segment(route_id, segments[-1].from_m, b, attrs)
        else:
            segments.append(Segment(route_id, a, b, attrs))
    return segments


def dissolve_slivers(segments: Sequence[Segment], min_length: float) -> List[Segment]:
    """Merge segments shorter than min_length into their longer neighbour.

    Slivers appear when two layers have boundaries a few feet apart. A sliver
    takes the attributes of the neighbour it is merged into, so this step
    changes data on a length of at most min_length per sliver. Total route
    length is unchanged. Report the dissolved length when you use it.
    """
    segs = [Segment(s.route_id, s.from_m, s.to_m, dict(s.attrs)) for s in segments]
    while len(segs) > 1:
        i = min(range(len(segs)), key=lambda k: segs[k].length)
        if segs[i].length >= min_length:
            break
        left = segs[i - 1] if i > 0 else None
        right = segs[i + 1] if i + 1 < len(segs) else None
        if right is None or (left is not None and left.length >= right.length):
            segs[i - 1] = Segment(left.route_id, left.from_m, segs[i].to_m, left.attrs)
        else:
            segs[i + 1] = Segment(right.route_id, segs[i].from_m, right.to_m, right.attrs)
        del segs[i]
    merged: List[Segment] = []
    for s in segs:
        if merged and merged[-1].attrs == s.attrs:
            merged[-1] = Segment(s.route_id, merged[-1].from_m, s.to_m, s.attrs)
        else:
            merged.append(s)
    return merged
