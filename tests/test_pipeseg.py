import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pipeseg import (  # noqa: E402
    NOT_EVALUATED,
    Event,
    EventError,
    Segment,
    dissolve_slivers,
    find_overlaps,
    fixed_breaks,
    gaps,
    integral,
    length_weighted_mean,
    merge_adjacent,
    overlay,
    resegment,
    resolve_overlaps,
    share_by_value,
)
from pipeseg import io, sample  # noqa: E402

try:
    import shapely  # noqa: F401

    HAVE_SHAPELY = True
except ImportError:
    HAVE_SHAPELY = False

R = "R1"


class EventTests(unittest.TestCase):
    def test_event_needs_positive_length(self):
        with self.assertRaises(EventError):
            Event(R, 10, 10, "A")
        with self.assertRaises(EventError):
            Event(R, 10, 5, "A")

    def test_merge_adjacent_joins_equal_values_only(self):
        merged = merge_adjacent([Event(R, 0, 10, "A"), Event(R, 10, 20, "A"), Event(R, 20, 30, "B")])
        self.assertEqual([(e.from_m, e.to_m, e.value) for e in merged], [(0, 20, "A"), (20, 30, "B")])

    def test_gaps(self):
        self.assertEqual(gaps([Event(R, 10, 20, "A"), Event(R, 30, 40, "A")], 0, 50), [(0, 10), (20, 30), (40, 50)])

    def test_overlap_is_an_error_by_default(self):
        events = [Event(R, 0, 60, "LOW"), Event(R, 40, 100, "HIGH")]
        self.assertEqual(len(find_overlaps(events)), 1)
        with self.assertRaises(EventError):
            resolve_overlaps(events)

    def test_overlap_policies(self):
        events = [Event(R, 0, 60, "LOW"), Event(R, 40, 100, "HIGH")]
        order = ("LOW", "MODERATE", "HIGH")
        worst = resolve_overlaps(events, "max", order)
        self.assertEqual([(e.from_m, e.to_m, e.value) for e in worst], [(0, 40, "LOW"), (40, 100, "HIGH")])
        best = resolve_overlaps(events, "min", order)
        self.assertEqual([(e.from_m, e.to_m, e.value) for e in best], [(0, 60, "LOW"), (60, 100, "HIGH")])
        first = resolve_overlaps(events, "first")
        self.assertEqual(first[0].to_m, 60)
        last = resolve_overlaps(events, "last")
        self.assertEqual(last[0].to_m, 40)

    def test_mixed_routes_rejected(self):
        with self.assertRaises(EventError):
            merge_adjacent([Event("A", 0, 1, 1), Event("B", 0, 1, 1)])


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.layers = {
            "flood": [Event(R, 0, 40, "X"), Event(R, 40, 70, "SFHA"), Event(R, 70, 100, "X")],
            "soil": [Event(R, 0, 55, "LOW"), Event(R, 80, 100, "HIGH")],
        }

    def test_overlay_cuts_at_every_change(self):
        segs = overlay(R, 0, 100, self.layers)
        self.assertEqual([(s.from_m, s.to_m) for s in segs], [(0, 40), (40, 55), (55, 70), (70, 80), (80, 100)])
        self.assertEqual(segs[1].attrs, {"flood": "SFHA", "soil": "LOW"})

    def test_uncovered_stretch_is_marked_not_evaluated(self):
        segs = overlay(R, 0, 100, self.layers)
        self.assertEqual(segs[2].attrs["soil"], NOT_EVALUATED)
        self.assertEqual(segs[3].attrs, {"flood": "X", "soil": NOT_EVALUATED})

    def test_overlay_preserves_length_and_layer_shares(self):
        layers = sample.generate_layers()
        segs = overlay(sample.ROUTE_ID, 0, sample.ROUTE_LENGTH_FT, layers)
        self.assertAlmostEqual(sum(s.length for s in segs), sample.ROUTE_LENGTH_FT)
        for a, b in zip(segs, segs[1:]):
            self.assertEqual(a.to_m, b.from_m)
            self.assertNotEqual(a.attrs, b.attrs)
        sfha_in = sum(e.length for e in layers["flood_zone"] if e.value == "SFHA")
        self.assertAlmostEqual(share_by_value(segs, "flood_zone")["SFHA"], sfha_in / sample.ROUTE_LENGTH_FT)

    def test_overlay_rejects_overlapping_layer(self):
        with self.assertRaises(EventError):
            overlay(R, 0, 100, {"x": [Event(R, 0, 60, 1), Event(R, 50, 100, 2)]})

    def test_other_routes_ignored(self):
        segs = overlay(R, 0, 10, {"x": [Event("OTHER", 0, 10, 1)]})
        self.assertEqual(segs[0].attrs["x"], NOT_EVALUATED)

    def test_dissolve_slivers(self):
        segs = [Segment(R, 0, 50, {"a": 1}), Segment(R, 50, 52, {"a": 2}), Segment(R, 52, 100, {"a": 1})]
        out = dissolve_slivers(segs, 5)
        self.assertEqual([(s.from_m, s.to_m, s.attrs["a"]) for s in out], [(0, 100, 1)])
        self.assertEqual(len(dissolve_slivers(segs, 1)), 3)


class AggregateTests(unittest.TestCase):
    def test_length_weighted_mean_skips_unevaluated(self):
        segs = [Segment(R, 0, 30, {"v": 10.0}), Segment(R, 30, 40, {"v": NOT_EVALUATED}), Segment(R, 40, 100, {"v": 20.0})]
        mean, evaluated = length_weighted_mean(segs, "v")
        self.assertAlmostEqual(mean, (10 * 30 + 20 * 60) / 90)
        self.assertEqual(evaluated, 90)

    def test_fixed_breaks(self):
        self.assertEqual(fixed_breaks(0, 250, 100), [0, 100, 200, 250])
        self.assertEqual(fixed_breaks(0, 200, 100), [0, 100, 200])

    def test_route_figures_do_not_depend_on_segmentation(self):
        layers = sample.generate_layers(seed=3)
        segs = overlay(sample.ROUTE_ID, 0, sample.ROUTE_LENGTH_FT, {"slope_deg": layers["slope_deg"]})
        mean_before, _ = length_weighted_mean(segs, "slope_deg")
        total_before = integral(segs, "slope_deg")
        for step in (100.0, 528.0, 5280.0):
            recut = resegment(segs, fixed_breaks(0, sample.ROUTE_LENGTH_FT, step), numeric=("slope_deg",))
            mean_after, _ = length_weighted_mean(recut, "slope_deg")
            self.assertAlmostEqual(mean_after, mean_before, places=6)
            self.assertAlmostEqual(integral(recut, "slope_deg"), total_before, places=3)
        # The sum of per-segment values does change with the cut, which is the trap.
        fine = resegment(segs, fixed_breaks(0, sample.ROUTE_LENGTH_FT, 100.0), numeric=("slope_deg",))
        coarse = resegment(segs, fixed_breaks(0, sample.ROUTE_LENGTH_FT, 5280.0), numeric=("slope_deg",))
        self.assertGreater(sum(s.attrs["slope_deg"] for s in fine), 10 * sum(s.attrs["slope_deg"] for s in coarse))

    def test_resegment_categorical_takes_dominant_value(self):
        segs = [Segment(R, 0, 30, {"c": "A"}), Segment(R, 30, 100, {"c": "B"})]
        out = resegment(segs, [0, 50, 100], categorical=("c",))
        self.assertEqual([s.attrs["c"] for s in out], ["A", "B"])


class IOTests(unittest.TestCase):
    def test_csv_round_trip_and_blank_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.csv"
            io.write_events_csv(path, [Event(R, 0, 12.5, "SFHA"), Event(R, 12.5, 40, "X")], "zone")
            back = io.read_events_csv(path, "zone")
            self.assertEqual([(e.from_m, e.to_m, e.value) for e in back], [(0, 12.5, "SFHA"), (12.5, 40, "X")])
            path.write_text("route_id,from_m,to_m,zone\nR1,0,10,\n", encoding="utf-8")
            with self.assertRaises(EventError):
                io.read_events_csv(path, "zone")
            segs = overlay(R, 0, 40, {"zone": back})
            io.write_segments_csv(Path(tmp) / "segments.csv", segs)
            lines = (Path(tmp) / "segments.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[0], "route_id,from_m,to_m,length,zone")
            self.assertEqual(lines[1], "R1,0,12.5,12.5,SFHA")


@unittest.skipUnless(HAVE_SHAPELY, "shapely not installed")
class GeometryTests(unittest.TestCase):
    def setUp(self):
        from shapely.geometry import LineString

        from pipeseg import geometry

        self.g = geometry
        self.line = LineString([(0, 0), (100, 0), (100, 100)])
        self.ref = geometry.LinearRef(self.line)

    def test_polygon_events_across_a_bend(self):
        from shapely.geometry import box

        events = self.g.polygon_events(R, self.ref, [(box(80, -10, 120, 30), "SFHA")])
        merged = merge_adjacent(events)
        self.assertEqual(len(merged), 1)
        self.assertAlmostEqual(merged[0].from_m, 80)
        self.assertAlmostEqual(merged[0].to_m, 130)

    def test_measures_follow_scale_and_start(self):
        from shapely.geometry import box

        ref = self.g.LinearRef(self.line, start_m=1000.0, scale=3.280839895)
        events = self.g.polygon_events(R, ref, [(box(10, -5, 20, 5), "A")])
        self.assertAlmostEqual(events[0].from_m, 1000 + 10 * 3.280839895)
        self.assertAlmostEqual(events[0].length, 10 * 3.280839895)
        self.assertAlmostEqual(ref.end_m, 1000 + 200 * 3.280839895)

    def test_crossing_events_are_clipped_to_the_route(self):
        from shapely.geometry import LineString

        streams = [(LineString([(5, -20), (5, 20)]), "STREAM"), (LineString([(60, -20), (60, 20)]), "STREAM")]
        events = sorted(self.g.crossing_events(R, self.ref, streams, 15), key=lambda e: e.from_m)
        self.assertEqual([(round(e.from_m, 6), round(e.to_m, 6)) for e in events], [(0, 20), (45, 75)])

    def test_proximity_events(self):
        from shapely.geometry import Point

        events = merge_adjacent(self.g.proximity_events(R, self.ref, [(Point(50, 5), "FAULT")], 13))
        self.assertAlmostEqual(events[0].from_m, 38, places=1)
        self.assertAlmostEqual(events[0].to_m, 62, places=1)

    def test_sampled_events_run_length(self):
        events = self.g.sampled_events(R, self.ref, lambda x, y: "HIGH" if y > 50 else "LOW", 10)
        self.assertEqual([(e.from_m, e.to_m, e.value) for e in events], [(0, 150, "LOW"), (150, 200, "HIGH")])

    def test_geojson_reader(self):
        import json

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "zones.geojson"
            feature = {
                "type": "Feature",
                "properties": {"zone": "AE"},
                "geometry": {"type": "Polygon", "coordinates": [[[0, -1], [10, -1], [10, 1], [0, 1], [0, -1]]]},
            }
            path.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}), encoding="utf-8")
            layer = io.read_geojson(path)
            events = self.g.polygon_events(R, self.ref, [(geom, props["zone"]) for geom, props in layer])
            self.assertEqual((events[0].from_m, events[0].to_m, events[0].value), (0, 10, "AE"))


if __name__ == "__main__":
    unittest.main()
