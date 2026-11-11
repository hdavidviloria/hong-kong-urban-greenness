import importlib.util
from pathlib import Path
import unittest
import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location(
    "analysis", Path(__file__).resolve().parents[1] / "run_analysis.py"
)
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class DistrictMethods(unittest.TestCase):
    def test_config_matches_fixed_method(self):
        import json

        cfg = json.loads(
            (Path(__file__).resolve().parents[1] / "design.json").read_text()
        )
        a.validate_config(cfg)

    def test_unsupported_grid_edit_is_rejected(self):
        import json

        cfg = json.loads(
            (Path(__file__).resolve().parents[1] / "design.json").read_text()
        )
        cfg["q2"]["block_m"] = 1000
        with self.assertRaises(ValueError):
            a.validate_config(cfg)

    def test_auc_ties_and_classes(self):
        self.assertEqual(a.auc([0, 0, 1, 1], [0, 1, 2, 3]), 1)
        self.assertEqual(a.auc([0, 1], [1, 1]), 0.5)
        self.assertTrue(np.isnan(a.auc([1, 1], [0, 1])))

    def test_threshold_is_actual_maximizer(self):
        rng = np.random.default_rng(2)
        for _ in range(100):
            y = rng.integers(2, size=30)
            s = rng.integers(8, size=30)
            t, b = a.threshold(y, s)
            self.assertAlmostEqual(a.balanced_accuracy(y, s >= t), b)
            self.assertAlmostEqual(
                b,
                max(
                    a.balanced_accuracy(y, s >= v) for v in np.r_[-1, np.unique(s), 10]
                ),
            )

    def test_split_global_and_deterministic(self):
        self.assertEqual(a.split(71, 80), a.split(71, 80))
        self.assertIn(a.split(-1, 2), ["train", "test"])

    def test_coordinate_priority_stable(self):
        x = np.array([180005, 180015, 180025])
        y = np.array([2520005, 2520015, 2520025])
        np.testing.assert_array_equal(
            a.pixel_priority(x, y)[::-1], a.pixel_priority(x[::-1], y[::-1])
        )

    def test_q2_threshold_inclusivity(self):
        c = {
            "valid_boundary_fraction_min": 0.5,
            "water_fraction_max": 0.1,
            "dense_built_min": 0.6,
            "mixed_built_min": 0.1,
            "mixed_built_max": 0.3,
        }
        self.assertEqual(a.q2_zone(0.6, 0.1, 0.5, c), "dense_built")
        self.assertEqual(a.q2_zone(0.1, 0, 1, c), "mixed_built")
        self.assertEqual(a.q2_zone(0.3, 0, 1, c), "mixed_built")
        self.assertEqual(a.q2_zone(0.31, 0, 1, c), "excluded")
        self.assertEqual(a.q2_zone(0.9, 0.11, 1, c), "excluded")

    def test_q2_joint_cluster_bootstrap_preserves_constant_difference(self):
        f = pd.DataFrame(
            [
                {"cluster_2km": str(k), "zone": zone, "ndvi_mean": v}
                for k in range(5)
                for zone, v in [
                    ("dense_built", k / 100),
                    ("mixed_built", k / 100 + 0.2),
                ]
            ]
        )
        r = a.q2_contrast(
            f, {"min_blocks_per_group": 5, "min_clusters_for_interval": 5}, 100
        )
        self.assertAlmostEqual(r["ci_low"], 0.2)
        self.assertAlmostEqual(r["ci_high"], 0.2)

    def test_insufficient_groups_remain_explicit(self):
        f = pd.DataFrame(
            [{"cluster_2km": "0|0", "zone": "dense_built", "ndvi_mean": 0.1}]
        )
        r = a.q2_contrast(
            f, {"min_blocks_per_group": 5, "min_clusters_for_interval": 5}
        )
        self.assertEqual(r["status"], "INSUFFICIENT_GROUP_BLOCKS")
        self.assertTrue(np.isnan(r["ci_low"]))


if __name__ == "__main__":
    unittest.main()
