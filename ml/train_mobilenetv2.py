"""Train and fine-tune a MobileNetV2 waste image classifier on 6 waste categories.

Expected dataset directory layout (compatible with TrashNet or custom waste datasets):
    dataset_dir/
      Cardboard/
      Glass/
      Metal/
      Paper/
      Plastic/
      Organic/

Usage:
    python ml/train_mobilenetv2.py --data-dir ml/dataset --epochs 15 --fine-tune-epochs 10
"""

import argparse
import json
from pathlib import Path
import sys

EXPECTED_CLASSES = ["Cardboard", "Glass", "Metal", "Organic", "Paper", "Plastic"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train EcoTrack AI MobileNetV2 waste classifier")
    parser.add_argument("--data-dir", required=True, help="Root directory containing class subfolders")
    parser.add_argument(
        "--output-model",
        default="ml/models/ecotrack_mobilenetv2.keras",
        help="Destination path for saved Keras model",
    )
    parser.add_argument(
        "--output-labels",
        default="ml/models/class_labels.json",
        help="Destination path for class label mapping JSON",
    )
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--fine-tune-epochs", type=int, default=8)
    parser.add_argument("--val-split", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data_dir = Path(args.data_dir)
    if not data_dir.exists():
        print(f"ERROR: Dataset directory '{data_dir}' does not exist.", file=sys.stderr)
        return 1

    try:
        import tensorflow as tf
        from tensorflow.keras import layers, models
        from tensorflow.keras.applications import MobileNetV2
        from tensorflow.keras.applications.mobilenet_v2 import preprocess_input
    except ImportError:
        print("ERROR: TensorFlow is required. Install with: pip install tensorflow", file=sys.stderr)
        return 1

    img_size = (args.image_size, args.image_size)

    train_ds = tf.keras.utils.image_dataset_from_directory(
        data_dir,
        validation_split=args.val_split,
        subset="training",
        seed=args.seed,
        image_size=img_size,
        batch_size=args.batch_size,
        label_mode="categorical",
    )
    val_ds = tf.keras.utils.image_dataset_from_directory(
        data_dir,
        validation_split=args.val_split,
        subset="validation",
        seed=args.seed,
        image_size=img_size,
        batch_size=args.batch_size,
        label_mode="categorical",
    )

    class_names = list(train_ds.class_names)
    print(f"Detected classes ({len(class_names)}): {class_names}")
    if len(class_names) < 2:
        print("ERROR: Need at least 2 class folders in dataset.", file=sys.stderr)
        return 1

    AUTOTUNE = tf.data.AUTOTUNE
    train_ds = train_ds.prefetch(buffer_size=AUTOTUNE)
    val_ds = val_ds.prefetch(buffer_size=AUTOTUNE)

    data_augmentation = tf.keras.Sequential(
        [
            layers.RandomFlip("horizontal"),
            layers.RandomRotation(0.15),
            layers.RandomZoom(0.15),
            layers.RandomContrast(0.1),
        ],
        name="waste_augmentation",
    )

    base_model = MobileNetV2(
        input_shape=(args.image_size, args.image_size, 3),
        include_top=False,
        weights="imagenet",
    )
    base_model.trainable = False

    inputs = layers.Input(shape=(args.image_size, args.image_size, 3))
    x = data_augmentation(inputs)
    x = layers.Lambda(preprocess_input, name="mobilenetv2_preprocess")(x)
    x = base_model(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)
    x = layers.Dense(128, activation="relu")(x)
    x = layers.Dropout(0.2)(x)
    outputs = layers.Dense(len(class_names), activation="softmax")(x)

    model = models.Model(inputs, outputs, name="ecotrack_mobilenetv2")

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )

    out_model_path = Path(args.output_model)
    out_model_path.parent.mkdir(parents=True, exist_ok=True)
    out_labels_path = Path(args.output_labels)
    out_labels_path.parent.mkdir(parents=True, exist_ok=True)

    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_accuracy", patience=4, restore_best_weights=True
        ),
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(out_model_path),
            monitor="val_accuracy",
            save_best_only=True,
        ),
    ]

    print("--- Phase 1: Training classification head ---")
    model.fit(train_ds, validation_data=val_ds, epochs=args.epochs, callbacks=callbacks)

    if args.fine_tune_epochs > 0:
        print("--- Phase 2: Fine-tuning top MobileNetV2 layers ---")
        base_model.trainable = True
        for layer in base_model.layers[:-30]:
            layer.trainable = False

        model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=1e-5),
            loss="categorical_crossentropy",
            metrics=["accuracy"],
        )
        model.fit(
            train_ds,
            validation_data=val_ds,
            epochs=args.fine_tune_epochs,
            callbacks=callbacks,
        )

    loss, acc = model.evaluate(val_ds, verbose=0)
    print(f"Final Validation Loss: {loss:.4f} | Validation Accuracy: {acc * 100:.2f}%")

    model.save(out_model_path)
    with open(out_labels_path, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "classes": class_names,
                "image_size": args.image_size,
                "val_accuracy": round(float(acc), 4),
            },
            fh,
            indent=2,
        )

    print(f"Saved model to {out_model_path} and class labels to {out_labels_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
