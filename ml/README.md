# EcoTrack AI — MobileNetV2 Waste Classification Pipeline

This directory contains the real TensorFlow/Keras MobileNetV2 transfer-learning
training and evaluation pipeline for classifying waste images into 6 categories:

- `Plastic`
- `Paper`
- `Metal`
- `Glass`
- `Organic`
- `Cardboard`

## 1. Prepare a Labeled Dataset

Organize labeled training images (for example, TrashNet combined with an Organic waste subset) under `ml/dataset/`:

```text
ml/dataset/
├── Cardboard/
├── Glass/
├── Metal/
├── Organic/
├── Paper/
└── Plastic/
```

## 2. Train and Fine-Tune MobileNetV2

```bash
pip install tensorflow scikit-learn
python ml/train_mobilenetv2.py --data-dir ml/dataset --epochs 12 --fine-tune-epochs 8
```

This exports:
- `ml/models/ecotrack_mobilenetv2.keras`
- `ml/models/class_labels.json`

## 3. Evaluate on a Holdout Split

```bash
python ml/evaluate_model.py --data-dir ml/dataset_test
```

## 4. Runtime Behavior Without a Trained Model

If `ml/models/ecotrack_mobilenetv2.keras` is not present (or TensorFlow is not installed),
EcoTrack AI will **never fabricate predictions**. Instead, the API and UI clearly show
`model_available: false` and route newly submitted reports into **Manual Review**,
allowing staff or administrators to assign the verified waste category manually.
