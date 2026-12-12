"""Overlay synthetic hazard layers on a synthetic route and summarise them.

Run from the repository root:  python examples/run_example.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeseg import (  # noqa: E402
    dissolve_slivers,
    fixed_breaks,
    gaps,
    integral,
    length_weighted_mean,
    overlay,
    resegment,
    sample,
    share_by_value,
)
from pipeseg.io import write_segments_csv  # noqa: E402


def main() -> None:
    route, length = sample.ROUTE_ID, sample.ROUTE_LENGTH_FT
    layers = sample.generate_layers()

    print(f"Route {route}, {length / 5280:.1f} miles (synthetic)")
    for name, events in layers.items():
        missing = sum(b - a for a, b in gaps(events, 0, length))
        print(f"  layer {name:<17} {len(events):>3} events, {missing / length:6.1%} of route not covered")

    segments = overlay(route, 0, length, layers)
    print(f"\nOverlay: {len(segments)} homogeneous segments")
    cleaned = dissolve_slivers(segments, 25.0)
    print(f"After dissolving slivers under 25 ft: {len(cleaned)} segments")

    print("\nShare of route length")
    for key in ("flood_zone", "soil_corrosivity", "material"):
        shares = share_by_value(cleaned, key)
        print(f"  {key:<17} " + ", ".join(f"{v} {s:.1%}" for v, s in sorted(shares.items(), key=lambda p: -p[1])))

    mean, evaluated = length_weighted_mean(cleaned, "slope_deg")
    print(f"\nLength-weighted mean slope: {mean:.2f} deg over {evaluated / 5280:.2f} miles")

    print("\nSame route, different segment lengths")
    print("  segment length   segments   length-weighted mean   sum of segment values")
    for step in (100.0, 528.0, 2640.0, 5280.0):
        recut = resegment(cleaned, fixed_breaks(0, length, step), numeric=("slope_deg",))
        recut_mean, _ = length_weighted_mean(recut, "slope_deg")
        naive = sum(s.attrs["slope_deg"] for s in recut)
        print(f"  {step:>10.0f} ft   {len(recut):>8}   {recut_mean:>20.2f}   {naive:>21.1f}")
    print(f"  (value x length is {integral(cleaned, 'slope_deg'):,.0f} deg-ft at every segment length)")

    out = ROOT / "data" / "synthetic_segments.csv"
    write_segments_csv(out, cleaned)
    print(f"\nWrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
