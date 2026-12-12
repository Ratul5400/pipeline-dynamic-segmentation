"""Linear referencing and dynamic segmentation for pipeline hazard overlays."""

from .aggregate import fixed_breaks, integral, length_weighted_mean, resegment, share_by_value
from .events import Event, EventError, by_route, clip, find_overlaps, gaps, merge_adjacent, resolve_overlaps
from .overlay import NOT_EVALUATED, Segment, dissolve_slivers, overlay

__version__ = "0.1.0"

__all__ = [
    "Event",
    "EventError",
    "NOT_EVALUATED",
    "Segment",
    "by_route",
    "clip",
    "dissolve_slivers",
    "find_overlaps",
    "fixed_breaks",
    "gaps",
    "integral",
    "length_weighted_mean",
    "merge_adjacent",
    "overlay",
    "resegment",
    "resolve_overlaps",
    "share_by_value",
]
