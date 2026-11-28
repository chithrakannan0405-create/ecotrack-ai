"""Unit tests for the WasteClassifierService (missing model fallback + mocked inference pipeline)."""

from pathlib import Path
import tempfile
import unittest
import numpy as np
from PIL import Image

from app.services.classifier import WASTE_CATEGORIES, WasteClassifierService


class _StubModel:
    def __init__(self, probs):
        self._probs = np.array([probs], dtype=np.float32)

    def predict(self, batch, verbose=0):
        return self._probs


class ClassifierServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.img_path = Path(self.tmp_dir.name) / "sample.png"
        Image.new("RGB", (120, 120), color=(34, 139, 34)).save(self.img_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_missing_model_honest_fallback(self):
        svc = WasteClassifierService(
            model_path=str(Path(self.tmp_dir.name) / "missing.keras"),
            labels_path=str(Path(self.tmp_dir.name) / "missing.json"),
            confidence_threshold=0.70,
        )
        status = svc.status()
        self.assertFalse(status["model_available"])
        self.assertEqual(status["model_version"], "unavailable")

        result = svc.predict(str(self.img_path))
        self.assertFalse(result["model_available"])
        self.assertIsNone(result["predicted_category"])
        self.assertEqual(result["confidence_score"], 0.0)
        self.assertTrue(result["needs_manual_review"])

    def test_preprocess_shape_and_range(self):
        tensor = WasteClassifierService.preprocess_image(str(self.img_path))
        self.assertEqual(tensor.shape, (1, 224, 224, 3))
        self.assertGreaterEqual(float(tensor.min()), -1.0)
        self.assertLessEqual(float(tensor.max()), 1.0)

    def test_high_and_low_confidence_thresholds_with_stub_model(self):
        svc = WasteClassifierService(
            model_path="stub.keras",
            labels_path="stub.json",
            confidence_threshold=0.70,
        )
        svc._load_attempted = True
        svc._labels = list(WASTE_CATEGORIES)

        # High confidence for Plastic (index 0)
        svc._model = _StubModel([0.88, 0.03, 0.02, 0.02, 0.03, 0.02])
        high_res = svc.predict(str(self.img_path))
        self.assertTrue(high_res["model_available"])
        self.assertEqual(high_res["predicted_category"], "Plastic")
        self.assertAlmostEqual(high_res["confidence_score"], 0.88, places=3)
        self.assertFalse(high_res["needs_manual_review"])

        # Uncertain prediction for Glass (index 3)
        svc._model = _StubModel([0.20, 0.15, 0.10, 0.40, 0.10, 0.05])
        low_res = svc.predict(str(self.img_path))
        self.assertEqual(low_res["predicted_category"], "Glass")
        self.assertAlmostEqual(low_res["confidence_score"], 0.40, places=3)
        self.assertTrue(low_res["needs_manual_review"])


if __name__ == "__main__":
    unittest.main()
