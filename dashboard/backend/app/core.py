"""Preprocessing, model loading and evaluation. Mirrors trojan_training.ipynb exactly."""
import os
import pickle
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

ROOT = Path(os.environ.get("HTML_ROOT", Path(__file__).resolve().parents[3]))
DATA_DIR = ROOT / "datasets"
MODEL_PATH = ROOT / "artifacts" / "trojan_models.pkl"
CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE, REL_TOL = 128, 64, 0.05
SPLIT = (0.70, 0.15, 0.15)


class PowerTraceCNN(nn.Module):  # same architecture as the notebook
    def __init__(self, channels, classes):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(channels, 16, 5, padding=2), nn.BatchNorm1d(16), nn.ReLU(),
            nn.Conv1d(16, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, 3, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.classifier = nn.Linear(64, classes)

    def forward(self, x):
        return self.classifier(self.features(x).squeeze(-1))


def normalize_windows(x):
    return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-6)


def remove_outliers(df):
    values = df[CHANNELS + ["busVoltage_V"]]
    med = values.median()
    return df[((values - med).abs() <= REL_TOL * med.abs()).all(axis=1)].reset_index(drop=True)


def make_windows(signal):
    return np.stack([signal[s:s + WINDOW] for s in range(0, len(signal) - WINDOW + 1, STRIDE)])


def label_of(path):
    return re.sub(r"_session\d+$", "", Path(path).stem)


@lru_cache(maxsize=1)
def bundle():
    with open(MODEL_PATH, "rb") as f:
        b = pickle.load(f)
    cnn = PowerTraceCNN(len(b["channels"]), len(b["label_encoder"].classes_))
    cnn.load_state_dict(b["cnn_state_dict"])
    cnn.eval()
    b["cnn"] = cnn
    return b


def classes():
    return [str(c) for c in bundle()["label_encoder"].classes_]


def predict_proba(windows):
    """windows: (n, 128, 2) raw values -> (n, classes) CNN softmax."""
    x = normalize_windows(np.asarray(windows, dtype=np.float32)).transpose(0, 2, 1).copy()
    with torch.no_grad():
        return torch.softmax(bundle()["cnn"](torch.tensor(x)), dim=1).numpy()


def list_sessions():
    return sorted(p.stem for p in DATA_DIR.glob("*.csv"))


def load_session(name, segment="test"):
    df = remove_outliers(pd.read_csv(DATA_DIR / f"{name}.csv"))
    sig = df[CHANNELS].to_numpy(dtype=np.float32)
    n = len(sig)
    c1, c2 = int(n * SPLIT[0]), int(n * (SPLIT[0] + SPLIT[1]))
    return {"train": sig[:c1], "val": sig[c1:c2], "test": sig[c2:], "all": sig}[segment]


@lru_cache(maxsize=1)
def results():
    """Recompute test-set metrics and confusion matrices from the saved models."""
    from sklearn.metrics import confusion_matrix, f1_score
    b, names = bundle(), classes()
    xs, ys = [], []
    for s in list_sessions():
        w = make_windows(load_session(s, "test"))
        xs.append(w)
        ys += [names.index(label_of(s))] * len(w)
    x, y = np.concatenate(xs), np.array(ys)
    flat = b["scaler"].transform(normalize_windows(x).reshape(len(x), -1)).astype(np.float32)
    preds = {
        "random_forest": b["random_forest"].predict(flat),
        "svm": b["svm"].predict(flat),
        "cnn_1d": predict_proba(x).argmax(1),
    }
    clean = names.index("clean")
    out = {"classes": names, "models": {}}
    for k, p in preds.items():
        tp = int(((y != clean) & (p != clean)).sum()); fn = int(((y != clean) & (p == clean)).sum())
        fp = int(((y == clean) & (p != clean)).sum()); tn = int(((y == clean) & (p == clean)).sum())
        out["models"][k] = {
            "accuracy": float((p == y).mean()),
            "f1_weighted": float(f1_score(y, p, average="weighted", zero_division=0)),
            "confusion": confusion_matrix(y, p, labels=range(len(names))).tolist(),
            "binary": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        }
    return out
