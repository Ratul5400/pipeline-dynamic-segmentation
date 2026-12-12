"""Linear events on a pipeline route.

An event is a stretch of one route, from one measure to another, that carries a
single value: a flood zone, a slope class, a soil rating, a pipe material. The
functions here keep a list of events well formed (sorted, clipped, free of
overlaps) so that layers can be overlaid without silent double counting.

Measures are in whatever unit the route uses (feet, metres, stationing). All
events passed to one function must belong to the same route.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

TOL = 1e-9

OVERLAP_POLICIES = ("error", "max", "min", "first", "last")


class EventError(ValueError):
    """Raised when events are malformed or cannot be combined."""


@dataclass(frozen=True)
class Event:
    """A value that applies to a route between two measures."""

    route_id: str
    from_m: float
    to_m: float
    value: Any

    def __post_init__(self) -> None:
        if not self.to_m > self.from_m:
            raise EventError(
                f"event on route {self.route_id!r} must have to_m > from_m "
                f"(got {self.from_m} to {self.to_m})"
            )

    @property
    def length(self) -> float:
        return self.to_m - self.from_m


def by_route(events: Iterable[Event]) -> Dict[str, List[Event]]:
    """Group events by route id."""
    grouped: Dict[str, List[Event]] = {}
    for event in events:
        grouped.setdefault(event.route_id, []).append(event)
    return grouped


def _single_route(events: Sequence[Event]) -> Optional[str]:
    routes = {e.route_id for e in events}
    if len(routes) > 1:
        raise EventError(f"events from several routes passed together: {sorted(routes)}")
    return next(iter(routes)) if routes else None


def sort_events(events: Iterable[Event]) -> List[Event]:
    return sorted(events, key=lambda e: (e.from_m, e.to_m))


def clip(events: Iterable[Event], start: float, end: float) -> List[Event]:
    """Keep the part of each event that lies inside [start, end]."""
    out: List[Event] = []
    for e in events:
        lo, hi = max(e.from_m, start), min(e.to_m, end)
        if hi - lo > TOL:
            out.append(Event(e.route_id, lo, hi, e.value))
    return out


def merge_adjacent(events: Iterable[Event], tol: float = TOL) -> List[Event]:
    """Join events that touch or overlap and carry the same value."""
    ordered = sort_events(events)
    _single_route(ordered)
    out: List[Event] = []
    for e in ordered:
        if out and out[-1].value == e.value and e.from_m <= out[-1].to_m + tol:
            last = out[-1]
            out[-1] = Event(last.route_id, last.from_m, max(last.to_m, e.to_m), last.value)
        else:
            out.append(e)
    return out


def find_overlaps(events: Iterable[Event], tol: float = TOL) -> List[Tuple[Event, Event]]:
    """Return pairs of events that cover the same stretch of route."""
    ordered = sort_events(events)
    _single_route(ordered)
    pairs: List[Tuple[Event, Event]] = []
    reach: Optional[Event] = None
    for e in ordered:
        if reach is not None and e.from_m < reach.to_m - tol:
            pairs.append((reach, e))
        if reach is None or e.to_m > reach.to_m:
            reach = e
    return pairs


def gaps(events: Iterable[Event], start: float, end: float, tol: float = TOL) -> List[Tuple[float, float]]:
    """Return the stretches of [start, end] that no event covers."""
    out: List[Tuple[float, float]] = []
    cursor = start
    for e in sort_events(clip(events, start, end)):
        if e.from_m - cursor > tol:
            out.append((cursor, e.from_m))
        cursor = max(cursor, e.to_m)
    if end - cursor > tol:
        out.append((cursor, end))
    return out


def resolve_overlaps(
    events: Iterable[Event],
    policy: str = "error",
    order: Optional[Sequence[Any]] = None,
) -> List[Event]:
    """Return non-overlapping events, choosing one value where events overlap.

    policy
        "error"  raise EventError if any two events overlap (the default, so an
                 overlap is never resolved without a decision);
        "max"    keep the highest value, "min" the lowest;
        "first"  keep the value of the event listed first in the input,
        "last"   the one listed last.
    order
        For "max" and "min" on categorical values, the values from lowest to
        highest, for example ("LOW", "MODERATE", "HIGH"). Without it the values
        are compared directly.
    """
    if policy not in OVERLAP_POLICIES:
        raise EventError(f"unknown overlap policy {policy!r}; use one of {OVERLAP_POLICIES}")
    evs = list(events)
    if not evs:
        return []
    route = _single_route(evs)
    if policy == "error":
        clashes = find_overlaps(evs)
        if clashes:
            a, b = clashes[0]
            raise EventError(
                f"{len(clashes)} overlapping event pair(s) on route {route!r}; first: "
                f"[{a.from_m}, {a.to_m}]={a.value!r} and [{b.from_m}, {b.to_m}]={b.value!r}"
            )
        return merge_adjacent(evs)

    def rank(value: Any) -> Any:
        if order is None:
            return value
        try:
            return list(order).index(value)
        except ValueError:
            raise EventError(f"value {value!r} is not in the given order {tuple(order)}") from None

    indexed = sorted(enumerate(evs), key=lambda pair: pair[1].from_m)
    points = sorted({e.from_m for e in evs} | {e.to_m for e in evs})
    out: List[Event] = []
    active: List[Tuple[int, Event]] = []
    k = 0
    for a, b in zip(points, points[1:]):
        while k < len(indexed) and indexed[k][1].from_m <= a:
            active.append(indexed[k])
            k += 1
        active = [pair for pair in active if pair[1].to_m > a]
        if not active:
            continue
        if policy == "max":
            chosen = max(active, key=lambda pair: rank(pair[1].value))
        elif policy == "min":
            chosen = min(active, key=lambda pair: rank(pair[1].value))
        elif policy == "first":
            chosen = min(active, key=lambda pair: pair[0])
        else:
            chosen = max(active, key=lambda pair: pair[0])
        out.append(Event(route, a, b, chosen[1].value))
    return merge_adjacent(out)
