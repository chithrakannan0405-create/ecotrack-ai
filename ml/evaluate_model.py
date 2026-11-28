"""Evaluate a trained EcoTrack AI MobileNetV2 model on a labeled directory."""

import argparse
import json
from pathlib import Path
import sys
import numpy as np


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate trained MobileNetV2 waste model")
    parser.add_argument("--data-dir", required=True, help="Labeled evaluation image directory")
    parser.add_argument("--model-path", default="ml/models/ecotrack_mobilenetv2.keras")
    parser.add_argument("--labels-path", default="ml/models/class_labels.json")
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--batch-size", type=int, default=32)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    model_path = Path(args.model_path)
    if not model_path.exists():
        print(f"ERROR: Trained model not found at '{model_path}'.", file=sys.stderr)
        return 1

    try:
        import tensorflow as tf
        from sklearn.metrics import classification_report, confusion_matrix
    except ImportError:
        print("ERROR: TensorFlow and scikit-learn are required.", file=sys.stderr)
        return 1

    model = tf.keras.models.load_model(str(model_path))
    with open(args.labels_path, "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    class_names = meta["classes"] if isinstance(meta, dict) else meta

    ds = tf.keras.utils.image_dataset_from_directory(
        args.data_dir,
        image_size=(args.image_size, args.image_size),
        batch_size=args.batch_size,
        shuffle=False,
        class_names=class_names,
    )

    y_true = []
    y_pred = []
    for images, labels in ds:
        preds = model.predict(images, verbose=0)
        y_true.extend(labels.numpy().tolist())
        y_pred.extend(np.argmax(preds, axis=1).tolist())

    print("=== Classification Report ===")
    print(classification_report(y_true, y_pred, target_names=class_names, digits=4))
    print("=== Confusion Matrix ===")
    print(confusion_matrix(y_true, y_pred))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
