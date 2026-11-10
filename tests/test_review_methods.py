"""Small offline tests; they do not substitute for end-to-end raster validation."""

from pathlib import Path
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "review", ROOT / "scripts/review_recorded_tables.py"
)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class ReviewMethodsTest(unittest.TestCase):
    def test_perfect_and_reversed_auc(self):
        """AUC endpoints should identify perfect and reversed score rankings."""
        self.assertEqual(review.auc([0, 0, 1, 1], [0, 1, 2, 3]), 1)
        self.assertEqual(review.auc([0, 0, 1, 1], [3, 2, 1, 0]), 0)

    def test_ties_have_half_credit(self):
        """All equal scores carry no ranking information."""
        self.assertEqual(review.auc([0, 1, 0, 1], [5, 5, 5, 5]), 0.5)

    def test_balanced_accuracy_weights_classes_equally(self):
        """A majority-class-only classifier scores 0.5, not its raw accuracy."""
        self.assertEqual(review.balanced_accuracy([0, 0, 0, 1], [0, 0, 0, 0]), 0.5)

    def test_one_class_is_rejected(self):
        """Undefined metrics must fail rather than return a misleading number."""
        with self.assertRaises(ValueError):
            review.auc([1, 1], [1, 2])
        with self.assertRaises(ValueError):
            review.balanced_accuracy([0, 0], [0, 0])

    def test_recorded_tables(self):
        """Check all included Q2/Q3B numerical claims against their saved rows."""
        self.assertEqual(review.verify_tables()["status"], "PASS")

    def test_rasterio_affine_compatibility(self):
        """Exercise the transform operation that failed in the legacy environment."""
        from affine import Affine
        from rasterio.transform import xy

        transform = Affine(10, 0, 180000, 0, -10, 2520000)
        self.assertEqual(len(list(transform)), 9)
        self.assertEqual(xy(transform, 0, 0), (180005, 2519995))


if __name__ == "__main__":
    unittest.main()
