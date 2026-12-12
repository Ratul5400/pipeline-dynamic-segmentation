"""Read and write event and segment tables (CSV) and map layers (GeoJSON)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from .events import Event, EventError
from .overlay import Segment

PathLike = Union[str, Path]


def read_events_csv(
    path: PathLike,
    value_field: str,
    route_field: str = "route_id",
    from_field: str = "from_m",
    to_field: str = "to_m",
    cast: Optional[Callable[[str], Any]] = None,
) -> List[Event]:
    """Read events from a CSV file with one row per event.

    A blank value is rejected. Record what a blank means (NO, UNKNOWN,
    NOT_EVALUATED) in the source table instead.
    """
    events: List[Event] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=2):
            raw = (row.get(value_field) or "").strip()
            if raw == "":
                raise EventError(f"{path}, line {number}: blank {value_field!r}")
            try:
                events.append(
                    Event(
                        row[route_field].strip(),
                        float(row[from_field]),
                        float(row[to_field]),
                        cast(raw) if cast else raw,
                    )
                )
            except (KeyError, ValueError) as exc:
                raise EventError(f"{path}, line {number}: {exc}") from exc
    return events


def write_events_csv(path: PathLike, events: Iterable[Event], value_field: str = "value") -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["route_id", "from_m", "to_m", value_field])
        for e in events:
            writer.writerow([e.route_id, _fmt(e.from_m), _fmt(e.to_m), e.value])


def write_segments_csv(path: PathLike, segments: Sequence[Segment]) -> None:
    """Write segments with one column per overlaid layer."""
    keys: List[str] = []
    for s in segments:
        for key in s.attrs:
            if key not in keys:
                keys.append(key)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["route_id", "from_m", "to_m", "length"] + keys)
        for s in segments:
            writer.writerow(
                [s.route_id, _fmt(s.from_m), _fmt(s.to_m), _fmt(s.length)]
                + [_fmt(s.attrs.get(key, "")) for key in keys]
            )


def read_geojson(path: PathLike) -> List[Tuple[Any, Dict[str, Any]]]:
    """Read a GeoJSON FeatureCollection as (shapely geometry, properties) pairs.

    Requires shapely. GeoJSON carries no reliable coordinate system; make sure
    every layer is in the same projected system as the centerline.
    """
    from shapely.geometry import shape

    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("type") != "FeatureCollection":
        raise EventError(f"{path}: expected a GeoJSON FeatureCollection")
    return [
        (shape(feature["geometry"]), dict(feature.get("properties") or {}))
        for feature in data.get("features", [])
        if feature.get("geometry")
    ]


def _fmt(value: Any) -> Any:
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return value
