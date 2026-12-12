# pipeline-dynamic-segmentation

Linear referencing and dynamic segmentation for gas pipeline centerlines:
overlay flood, terrain, soil and asset layers into segments that are
homogeneous in every layer, and summarise them by length.

> **Status: initial scaffold, version 0.1.0.** The example data is synthetic.
> See "What is not here" before relying on any output.

## What it does

A pipeline risk model scores segments. Before it can, each hazard layer has to
be brought onto the pipe: which stretch lies in a mapped flood zone, which
crosses steep ground, which sits in corrosive soil. This package does that
step and keeps it auditable.

| Module | What it provides |
|---|---|
| `pipeseg.events` | Linear events (route, from-measure, to-measure, value); clipping, gap finding, and explicit policies for overlapping events |
| `pipeseg.overlay` | Dynamic segmentation: cut a route wherever any layer changes; mark uncovered stretches `NOT_EVALUATED`; dissolve slivers |
| `pipeseg.aggregate` | Length-weighted means, shares of length, and re-segmentation at any breakpoints |
| `pipeseg.geometry` | Events from map layers: polygons (flood zones, soil units), proximity buffers, line crossings (streams, faults), and sampled rasters. Needs `shapely` |
| `pipeseg.io` | CSV event and segment tables; GeoJSON layers |

Three rules are built in:

1. **An overlap is never resolved silently.** Two events of one layer on the
   same stretch raise an error until you choose a policy (`max`, `min`,
   `first`, `last`).
2. **A gap is never read as "no hazard".** A stretch that a layer does not
   cover is given the value `NOT_EVALUATED`, and blank values in input tables
   are rejected.
3. **Summaries are weighted by length.** A length-weighted figure is the same
   however the pipe is cut. The example prints the comparison: the
   length-weighted mean stays fixed while the plain sum of segment values
   changes with the number of segments.

## Quick start

Python 3.9 or later. The core has no third-party dependencies; the geometry
module needs `shapely`.

```
python examples/run_example.py
python -m unittest discover -s tests
```

```python
from pipeseg import Event, overlay, resolve_overlaps, length_weighted_mean, share_by_value

flood = [Event("R1", 0, 400, "X"), Event("R1", 400, 700, "SFHA"), Event("R1", 700, 1000, "X")]
soil = resolve_overlaps(
    [Event("R1", 0, 550, "LOW"), Event("R1", 500, 1000, "HIGH")],
    policy="max", order=("LOW", "MODERATE", "HIGH"),
)
segments = overlay("R1", 0, 1000, {"flood_zone": flood, "soil_corrosivity": soil})
print(share_by_value(segments, "flood_zone"))
```

From map layers (all in the same projected coordinate system):

```python
from shapely.geometry import LineString
from pipeseg import geometry, io

ref = geometry.LinearRef(LineString(centerline_coords), start_m=0.0, scale=3.280839895)  # feet on a metre CRS
zones = io.read_geojson("flood_zones.geojson")
flood = geometry.polygon_events("R1", ref, [(geom, props["FLD_ZONE"]) for geom, props in zones])
streams = geometry.crossing_events("R1", ref, stream_lines, window=50.0)
slope = geometry.sampled_events("R1", ref, slope_class_at, step=10.0)
```

## Input

Event tables are CSV files with `route_id`, `from_m`, `to_m` and one value
column. Measures may be in feet, metres or stationing, as long as one route
uses one unit throughout.

## What is not here

- **No operator data.** `pipeseg.sample` generates its layers from a random
  seed. They describe no real pipeline, operator or location.
- **No risk scores.** The package prepares the segment table that a risk model
  consumes. It does not score anything.
- **No coordinate transformation.** Reproject layers in a GIS first.
- **No route calibration.** Measures come from geometric length times a scale
  factor. Calibration points and measure equations are not supported.
- TODO(author): describe any use on real centerlines, with the data source.

## Limits

Measures from `pipeseg.geometry` are found by projecting onto the centerline,
which is unreliable where a centerline crosses or doubles back on itself.
`sampled_events` can miss a feature shorter than its step. `dissolve_slivers`
changes attributes on the dissolved length; report that length when you use
it. The package does not show that a program complies with 49 CFR Part 192.

## Related repositories

`lidar-terrain-instability`, `soil-corrosivity-ssurgo` and
`satellite-flood-exposure` produce hazard layers that this package overlays.
`pipeline-integrity-risk-audit` scores the resulting segments and
`pipeline-risk-validation` tests the scores against leak history.
TODO(author): replace these names with links once the repositories are public,
and remove any that are not published.

## Sources

The length-weighting rule follows the segmentation finding reported in:

- Debnath, R. (2026). Independent Technical Evaluation and Modernization of a
  Transmission Integrity Management Risk Model: An Anonymized TIMP
  Risk-Assessment Case Study. *American Journal of Data Science and
  Analytics*, 7(6), 507-544. doi:10.63125/yqsa2m21

The hazard layers named in the examples are those used in:

- Debnath, R. (2026). A GIS-Based Geospatial Risk Modeling Framework for
  Natural Gas Distribution Pipeline Infrastructure Integrity and Resilience.
  *Journal of Sustainable Development and Policy*, 5(1), 1-33.
  doi:10.63125/6z18x885

## Development note

TODO(author): state how this code was developed and tested, including any
tools or assistance used.

## License

TODO(author): choose a license and add a `LICENSE` file before publishing.
