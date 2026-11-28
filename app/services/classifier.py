"""Waste image classification service backed by a fine-tuned TensorFlow MobileNetV2 model.

IMPORTANT:
- Only uses a genuinely trained model saved at MODEL_PATH with class labels at CLASS_LABELS_PATH.
- Never fabricates predictions when the trained model or TensorFlow runtime is unavailable.
- Marks low-confidence (< threshold) or unavailable predictions with needs_manual_review=True.
"""

import json
import logging
from pathlib import Path
from typing import Any, Optional
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

WASTE_CATEGORIES = ["Plastic", "Paper", "Metal", "Glass", "Organic", "Cardboard"]
DEFAULT_IMAGE_SIZE = (224, 224)


class WasteClassifierService:
    """Lazy-loading wrapper around a trained MobileNetV2 waste classification model."""

    def __init__(
        self,
        model_path: str,
        labels_path: str,
        confidence_threshold: float = 0.70,
    ) -> None:
        self.model_path = Path(model_path)
        self.labels_path = Path(labels_path)
        self.confidence_threshold = float(confidence_threshold)
        self._model: Any = None
        self._labels: list[str] = list(WASTE_CATEGORIES)
        self._load_attempted = False
        self._load_error: Optional[str] = None

    def _load_labels(self) -> list[str]:
        if self.labels_path.exists():
            with open(self.labels_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list) and len(data) == len(WASTE_CATEGORIES):
                return [str(item) for item in data]
            if isinstance(data, dict) and "classes" in data:
                return [str(item) for item in data["classes"]]
        return list(WASTE_CATEGORIES)

    def _ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        if self._load_attempted:
            return False
        self._load_attempted = True

        if not self.model_path.exists():
            self._load_error = (
                f"Trained model file not found at '{self.model_path}'. "
                "Train the MobileNetV2 classifier with ml/train_mobilenetv2.py first."
            )
            return False

        try:
            import tensorflow as tf  # type: ignore

            self._model = tf.keras.models.load_model(str(self.model_path))
            self._labels = self._load_labels()
            self._load_error = None
            return True
        except ImportError:
            self._load_error = (
                "TensorFlow is not installed in the current Python environment."
            )
            return False
        except Exception as exc:
            self._load_error = f"Failed to load trained model: {exc}"
            logger.exception("Error loading MobileNetV2 model")
            return False

    def status(self) -> dict:
        """Return honest runtime availability status of the trained ML classifier."""
        available = self._ensure_loaded()
        return {
            "model_available": available,
            "model_path": str(self.model_path),
            "confidence_threshold": self.confidence_threshold,
            "categories": self._labels if available else WASTE_CATEGORIES,
            "model_version": self.model_path.name if available else "unavailable",
            "message": (
                "Trained MobileNetV2 waste classifier loaded and ready."
                if available
                else self._load_error or "Trained model unavailable; manual review required."
            ),
        }

    @staticmethod
    def preprocess_image(image_path: str, target_size: tuple[int, int] = DEFAULT_IMAGE_SIZE) -> np.ndarray:
        """Load and preprocess an image to MobileNetV2 [-1, 1] input tensor (1, 224, 224, 3)."""
        with Image.open(image_path) as img:
            rgb = img.convert("RGB").resize(target_size, Image.Resampling.BILINEAR)
            arr = np.asarray(rgb, dtype=np.float32)
        # Standard MobileNetV2 preprocessing: scale [0, 255] -> [-1, 1]
        arr = (arr / 127.5) - 1.0
        return np.expand_dims(arr, axis=0)

    def predict(self, image_path: str) -> dict:
        """Run inference on an image file if a trained model is loaded; otherwise require manual review."""
        if not self._ensure_loaded():
            return {
                "model_available": False,
                "model_version": "unavailable",
                "predicted_category": None,
                "confidence_score": 0.0,
                "needs_manual_review": True,
                "probabilities": {},
                "message": self._load_error or "Trained MobileNetV2 model is not available.",
            }

        batch = self.preprocess_image(image_path)
        raw_preds = self._model.predict(batch, verbose=0)
        probs = np.asarray(raw_preds[0], dtype=np.float64)

        if probs.ndim != 1 or len(probs) != len(self._labels):
            raise ValueError(
                f"Model output shape {probs.shape} does not match {len(self._labels)} waste classes."
            )

        # Normalize in case model outputs logits instead of softmax probabilities
        if np.any(probs < 0) or not np.isclose(np.sum(probs), 1.0, atol=1e-2):
            exp_p = np.exp(probs - np.max(probs))
            probs = exp_p / np.sum(exp_p)

        best_idx = int(np.argmax(probs))
        best_label = self._labels[best_idx]
        confidence = round(float(probs[best_idx]), 4)
        needs_review = confidence < self.confidence_threshold

        return {
            "model_available": True,
            "model_version": self.model_path.name,
            "predicted_category": best_label,
            "confidence_score": confidence,
            "needs_manual_review": needs_review,
            "probabilities": {
                label: round(float(probs[idx]), 4) for idx, label in enumerate(self._labels)
            },
            "message": (
                f"Low confidence ({confidence * 100:.1f}% < {self.confidence_threshold * 100:.0f}%): manual review recommended."
                if needs_review
                else f"Classified as {best_label} ({confidence * 100:.1f}% confidence)."
            ),
        }
