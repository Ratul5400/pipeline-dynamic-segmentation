"""Turn map layers into linear events on a pipeline centerline.

Requires shapely (pip install shapely). The rest of the package does not.

All geometries must be in the same projected coordinate system as the
centerline. Measures are found by projecting points onto the centerline, which
is reliable only if the centerline does not cross or double back on itself.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator, List, Tuple

try:
    from shapely.geometry import LineString, Point
    from shapely.geometry.base import BaseGeometry
    from shapely.ops import linemerge
except ImportError as exc:  # pragma: no cover
    raise ImportError("pipeseg.geometry needs shapely: pip install shapely") from exc

from .events import TOL, Event, EventError, clip, merge_adjacent


@dataclass
class LinearRef:
    """A centerline with a measure system.

    start_m is the measure at the first vertex. scale converts coordinate
    units to measure units: 1.0 if both are the same, 3.280839895 for measures
    in feet on a centerline in metres.
    """

    line: LineString
    start_m: float = 0.0
    scale: float = 1.0

    def __post_init__(self) -> None:
        if self.line.is_empty or self.line.length <= 0:
            raise EventError("centerline is empty")
        if self.scale <= 0:
            raise EventError("scale must be positive")

    @property
    def end_m(self) -> float:
        return self.start_m + self.scale * self.line.length

    def measure(self, x: float, y: float) -> float:
        return self.start_m + self.scale * self.line.project(Point(x, y))

    def point(self, m: float) -> Point:
        return self.line.interpolate((m - self.start_m) / self.scale)


def _line_parts(geom: BaseGeometry) -> Iterator[LineString]:
    if geom.is_empty:
        return
    if geom.geom_type == "LineString":
        yield geom
    elif geom.geom_type in ("MultiLineString", "GeometryCollection"):
        lines = [g for g in geom.geoms if g.geom_type == "LineString" and not g.is_empty]
        if lines:
            merged = linemerge(lines) if len(lines) > 1 else lines[0]
            if merged.geom_type == "LineString":
                yield merged
            else:
                yield from merged.geoms


def _point_parts(geom: BaseGeometry) -> Iterator[Point]:
    if geom.is_empty:
        return
    if geom.geom_type == "Point":
        yield geom
    elif geom.geom_type in ("MultiPoint", "GeometryCollection"):
        for g in geom.geoms:
            if g.geom_type == "Point":
                yield g


def polygon_events(
    route_id: str, ref: LinearRef, polygons: Iterable[Tuple[BaseGeometry, Any]]
) -> List[Event]:
    """Events for the parts of the centerline that lie inside polygons.

    polygons yields (geometry, value) pairs, for example flood-zone polygons
    with their zone code or soil map units with their rating. Overlapping
    polygons produce overlapping events; pass the result through
    events.resolve_overlaps.
    """
    events: List[Event] = []
    for geom, value in polygons:
        for part in _line_parts(ref.line.intersection(geom)):
            first, last = part.coords[0], part.coords[-1]
            m0, m1 = ref.measure(first[0], first[1]), ref.measure(last[0], last[1])
            lo, hi = min(m0, m1), max(m0, m1)
            if hi - lo > TOL:
                events.append(Event(route_id, lo, hi, value))
    return events


def proximity_events(
    route_id: str,
    ref: LinearRef,
    features: Iterable[Tuple[BaseGeometry, Any]],
    distance: float,
) -> List[Event]:
    """Events for the parts of the centerline within `distance` of features.

    distance is in coordinate units.
    """
    return polygon_events(route_id, ref, ((geom.buffer(distance), value) for geom, value in features))


def crossing_events(
    route_id: str,
    ref: LinearRef,
    lines: Iterable[Tuple[BaseGeometry, Any]],
    window: float,
) -> List[Event]:
    """Events centred on each point where a line feature crosses the centerline.

    window is the half-length of each event in measure units, for example 50
    for a stream-crossing zone reaching 50 ft either side of the crossing.
    """
    if window <= 0:
        raise EventError("window must be positive")
    events: List[Event] = []
    for geom, value in lines:
        inter = ref.line.intersection(geom)
        for pt in _point_parts(inter):
            m = ref.measure(pt.x, pt.y)
            events.append(Event(route_id, m - window, m + window, value))
        for part in _line_parts(inter):
            first, last = part.coords[0], part.coords[-1]
            m0, m1 = ref.measure(first[0], first[1]), ref.measure(last[0], last[1])
            events.append(Event(route_id, min(m0, m1) - window, max(m0, m1) + window, value))
    return clip(events, ref.start_m, ref.end_m)


def sampled_events(
    route_id: str,
    ref: LinearRef,
    sampler: Callable[[float, float], Any],
    step: float,
) -> List[Event]:
    """Events from a function sampled along the centerline.

    sampler(x, y) returns the value at a location, for example a class read
    from a slope or flood raster. The route is divided into intervals of
    length `step` (measure units); each is sampled at its midpoint, and
    consecutive intervals with the same value are joined. A feature shorter
    than `step` can be missed, so choose a step no larger than the raster cell.
    """
    if step <= 0:
        raise EventError("step must be positive")
    count = max(1, math.ceil((ref.end_m - ref.start_m) / step - 1e-9))
    events: List[Event] = []
    for k in range(count):
        a = ref.start_m + k * step
        b = min(a + step, ref.end_m)
        if b - a <= TOL:
            continue
        pt = ref.point((a + b) / 2.0)
        events.append(Event(route_id, a, b, sampler(pt.x, pt.y)))
    return merge_adjacent(events)
