"""Stage 2b: train a MobileNetV3 frame classifier (slide / code / speaker / other) and label every frame.

Evaluation uses leave-one-lecture-out cross-validation: each lecture's labelled frames are predicted
by a model trained only on the other four lectures. Frames 5 s apart look almost identical, so a
random split would leak near-duplicates into the test set and overstate accuracy.
Then a final model is trained on all labels and run over every extracted frame.

Writes reports/classifier_metrics.json, models/frame_clf.pt and
data/interim/frame_classes.csv (lecture_no, t_sec, frame_path, pred_label, confidence).
Run: .venv\\Scripts\\python.exe src\\frame_classifier.py
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from torch import nn
from torchvision import transforms
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ["slide", "code", "speaker", "other"]
W, H = 384, 216  # keeps the 16:9 frame shape
EPOCHS, BATCH, LR, DEVICE = 12, 32, 3e-4, "cuda"

NORM = transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
# No horizontal flips: mirrored slides and code would not look like real frames.
TRAIN_TF = transforms.Compose([transforms.ColorJitter(0.2, 0.2, 0.2),
                               transforms.RandomAffine(0, translate=(0.03, 0.03), scale=(0.95, 1.05)),
                               transforms.ToTensor(), NORM])
TEST_TF = transforms.Compose([transforms.ToTensor(), NORM])


def load(path: str) -> Image.Image:
    return Image.open(ROOT / path).convert("RGB").resize((W, H))


def build() -> nn.Module:
    model = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(CLASSES))
    return model.to(DEVICE)


def fit(images: list, y: np.ndarray) -> nn.Module:
    torch.manual_seed(0)
    model = build()
    counts = np.bincount(y, minlength=len(CLASSES))
    # Weight rare classes (code, other) up so the model can't ignore them.
    weights = torch.tensor(len(y) / (len(CLASSES) * np.maximum(counts, 1)), dtype=torch.float32, device=DEVICE)
    loss_fn = nn.CrossEntropyLoss(weight=weights)
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    y_t = torch.tensor(y)
    for _ in range(EPOCHS):
        model.train()
        for idx in torch.randperm(len(y)).split(BATCH):
            if len(idx) < 2:  # BatchNorm cannot train on a single image
                continue
            x = torch.stack([TRAIN_TF(images[i]) for i in idx]).to(DEVICE)
            loss = loss_fn(model(x), y_t[idx].to(DEVICE))
            opt.zero_grad()
            loss.backward()
            opt.step()
    return model


@torch.no_grad()
def predict(model: nn.Module, items: list) -> np.ndarray:
    """items are PIL images or frame paths (paths are loaded batch by batch to save memory)."""
    model.eval()
    probs = []
    for i in range(0, len(items), 64):
        batch = [im if isinstance(im, Image.Image) else load(im) for im in items[i:i + 64]]
        x = torch.stack([TEST_TF(im) for im in batch]).to(DEVICE)
        probs.append(torch.softmax(model(x), 1).cpu())
    return torch.cat(probs).numpy()


def main() -> None:
    t0 = time.perf_counter()
    labels = pd.read_csv(ROOT / "data/labels/label_sample.csv").merge(
        pd.read_csv(ROOT / "data/labels/frame_labels.csv"), on="sample_id", validate="one_to_one")
    images = [load(p) for p in labels["frame_path"]]
    y = labels["label"].map(CLASSES.index).to_numpy()
    assert not np.isnan(y.astype(float)).any(), "unknown label in frame_labels.csv"

    pred, folds = np.empty_like(y), []
    for lec in sorted(labels["lecture_no"].unique()):
        test = (labels["lecture_no"] == lec).to_numpy()
        model = fit([images[i] for i in np.flatnonzero(~test)], y[~test])
        p = predict(model, [images[i] for i in np.flatnonzero(test)]).argmax(1)
        pred[test] = p
        present = np.unique(y[test])
        folds.append({"held_out_lecture": int(lec), "n": int(test.sum()),
                      "accuracy": round(accuracy_score(y[test], p), 4),
                      "macro_f1": round(f1_score(y[test], p, labels=present, average="macro"), 4)})
        print(folds[-1], flush=True)

    metrics = {
        "method": "MobileNetV3-Small (ImageNet weights) fine-tuned; leave-one-lecture-out cross-validation",
        "n_labelled": int(len(y)),
        "class_counts": labels["label"].value_counts().to_dict(),
        "accuracy": round(accuracy_score(y, pred), 4),
        "macro_f1": round(f1_score(y, pred, average="macro"), 4),
        "per_class": classification_report(y, pred, labels=range(len(CLASSES)), target_names=CLASSES,
                                           output_dict=True, zero_division=0),
        "confusion_matrix": {"rows_true_cols_pred": CLASSES,
                             "matrix": confusion_matrix(y, pred, labels=range(len(CLASSES))).tolist()},
        "folds": folds,
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/classifier_metrics.json").write_text(json.dumps(metrics, indent=2))

    model = fit(images, y)
    (ROOT / "models").mkdir(exist_ok=True)
    torch.save(model.state_dict(), ROOT / "models/frame_clf.pt")

    manifest = pd.read_csv(ROOT / "data/interim/frames_manifest.csv")
    probs = predict(model, manifest["frame_path"].tolist())
    manifest["pred_label"] = [CLASSES[i] for i in probs.argmax(1)]
    manifest["confidence"] = probs.max(1).round(4)
    manifest.to_csv(ROOT / "data/interim/frame_classes.csv", index=False)

    print(f"LOLO accuracy {metrics['accuracy']:.3f}, macro F1 {metrics['macro_f1']:.3f}")
    print("confusion (rows true, cols pred)", CLASSES, *metrics["confusion_matrix"]["matrix"], sep="\n  ")
    print(manifest["pred_label"].value_counts().to_string())
    print(f"done in {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
