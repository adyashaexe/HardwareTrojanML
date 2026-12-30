"""Preprocessing, model loading, LOTO v2, threshold tuning, ROC, and dataset hygiene."""
import glob
import json
import os
import pickle
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score, roc_auc_score, roc_curve
from torch import nn

ROOT = Path(os.environ.get("HTML_ROOT", Path(__file__).resolve().parents[3]))
DATA_DIR = ROOT / "datasets"
ARTIFACTS_DIR = ROOT / "artifacts"
LOTO_DIR = ROOT / "artifacts_loto_v2"
MODEL_PATH = ARTIFACTS_DIR / "trojan_models.pkl"
TUNED_THRESHOLDS_PATH = ARTIFACTS_DIR / "tuned_thresholds.json"
CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE, REL_TOL = 128, 64, 0.05
SPLIT = (0.70, 0.15, 0.15)

VAL_SESSION = {
    "clean": "clean_session6", "burst": "trojan_burst_session5",
    "counter": "trojan_counter_session5", "drain": "trojan_drain_session5",
    "hamming": "trojan_hamming_session5", "leak": "trojan_leak_session5",
    "tiny": "trojan_tiny_session5",
}
TEST_SESSION = {
    "clean": "clean_session7", "burst": "trojan_burst_session6",
    "counter": "trojan_counter_session6", "drain": "trojan_drain_session6",
    "hamming": "trojan_hamming_session6", "leak": "trojan_leak_session6",
    "tiny": "trojan_tiny_session6",
}


class PowerTraceCNN(nn.Module):
    def __init__(self, channels, n_classes):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(channels, 16, 5, padding=2), nn.BatchNorm1d(16), nn.ReLU(),
            nn.Conv1d(16, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, 3, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.classifier = nn.Linear(64, n_classes)

    def forward(self, x):
        return self.classifier(self.features(x).squeeze(-1))


def normalize_windows(x):
    return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-6)


def remove_outliers(df):
    cols = [c for c in CHANNELS + ["busVoltage_V"] if c in df.columns]
    if not cols:
        return df.reset_index(drop=True)
    values = df[cols]
    med = values.median()
    return df[((values - med).abs() <= REL_TOL * med.abs()).all(axis=1)].reset_index(drop=True)


def make_windows(signal):
    if len(signal) < WINDOW:
        return np.empty((0, WINDOW, len(CHANNELS)), dtype=np.float32)
    return np.stack([signal[s:s + WINDOW] for s in range(0, len(signal) - WINDOW + 1, STRIDE)])


def variant_of(stem):
    if stem.startswith("clean"):
        return "clean"
    m = re.match(r"trojan_(\w+)_session\d+$", stem)
    return m.group(1) if m else stem


def label_of(path, class_names=None):
    stem = Path(path).stem
    if class_names is not None:
        if stem.startswith("clean") and "clean" in class_names:
            return "clean"
        if stem.startswith("trojan") and "trojan" in class_names:
            return "trojan"
    return re.sub(r"_session\d+$", "", stem)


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


def tuned_threshold(model_name="cnn_1d", strategy="default_0_50", default=0.5):
    if not TUNED_THRESHOLDS_PATH.exists():
        return default
    data = json.loads(TUNED_THRESHOLDS_PATH.read_text())
    model_block = data.get(model_name, {})
    entry = model_block.get(strategy) or model_block.get("default_0_50") or {}
    val = entry.get("val", {})
    return float(val.get("threshold", default))


def predict_proba(windows):
    arr = np.asarray(windows, dtype=np.float32)
    if arr.size == 0:
        return np.empty((0, len(classes())), dtype=np.float32)
    x = normalize_windows(arr).transpose(0, 2, 1).copy()
    with torch.no_grad():
        return torch.softmax(bundle()["cnn"](torch.tensor(x)), dim=1).numpy()


def list_sessions():
    if not DATA_DIR.exists():
        return []
    return sorted(p.stem for p in DATA_DIR.glob("*.csv"))


def list_serial_ports():
    return sorted(glob.glob("/dev/cu.*") + glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))


def load_session(name, segment="test"):
    df = remove_outliers(pd.read_csv(DATA_DIR / f"{name}.csv"))
    sig = df[CHANNELS].to_numpy(dtype=np.float32)
    n = len(sig)
    c1, c2 = int(n * SPLIT[0]), int(n * (SPLIT[0] + SPLIT[1]))
    return {"train": sig[:c1], "val": sig[c1:c2], "test": sig[c2:], "all": sig}[segment]


def trace_payload(name, segment="test", limit=512, normalize=False):
    sig = load_session(name, segment=segment)
    sliced = sig[:limit].copy()
    if normalize and len(sliced):
        sliced = (sliced - sliced.mean(axis=0, keepdims=True)) / (sliced.std(axis=0, keepdims=True) + 1e-6)
    w = make_windows(sig)
    probs = predict_proba(w)
    names = classes()
    t_idx = names.index("trojan") if "trojan" in names else 0
    window_scores = [
        {"start": int(i * STRIDE), "end": int(i * STRIDE + WINDOW), "p_trojan": float(probs[i, t_idx])}
        for i in range(len(probs))
        if i * STRIDE < limit
    ]
    return {
        "session": name,
        "segment": segment,
        "normalized": bool(normalize),
        "samples": len(sliced),
        "current_mA": [float(v) for v in sliced[:, 0]],
        "power_mW": [float(v) for v in sliced[:, 1]],
        "window_count": int(len(w)),
        "windows": window_scores,
        "mean_trojan_prob": float(probs[:, t_idx].mean()) if len(probs) else 0.0,
    }


def _load_prob_csv(split="test", model="cnn"):
    p = ARTIFACTS_DIR / f"{model}_{split}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p)
    if {"y_true", "p_trojan"}.issubset(df.columns):
        return df["y_true"].to_numpy(dtype=int), df["p_trojan"].to_numpy(dtype=float)
    return None


def threshold_metrics(t: float = 0.5, split: str = "test"):
    data = _load_prob_csv(split=split, model="cnn")
    if data is None:
        return {"available": False, "threshold": float(t), "split": split}
    y_true, p = data
    y_pred = (p >= t).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) else 0.0
    fnr = float(fn / (fn + tp)) if (fn + tp) else 0.0
    return {
        "available": True,
        "split": split,
        "threshold": float(t),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "clean_recall": float(1.0 - fpr),
        "trojan_recall": float(1.0 - fnr),
        "fpr": fpr,
        "fnr": fnr,
        "confusion": [[int(tn), int(fp)], [int(fn), int(tp)]],
    }


def roc_curve_data(split: str = "test"):
    data = _load_prob_csv(split=split, model="cnn")
    if data is None:
        return {"available": False, "points": [], "auc": None}
    y_true, p = data
    fpr, tpr, thr = roc_curve(y_true, p)
    auc = float(roc_auc_score(y_true, p))
    step = max(1, len(fpr) // 80)
    points = [
        {"fpr": float(fpr[i]), "tpr": float(tpr[i]), "threshold": float(thr[i]) if np.isfinite(thr[i]) else 1.0}
        for i in range(0, len(fpr), step)
    ]
    return {"available": True, "split": split, "auc": auc, "points": points}


def loto_summary():
    summary_csv = LOTO_DIR / "loto_v2_summary.csv"
    metrics_json = LOTO_DIR / "loto_v2_metrics.json"
    out = {"available": False, "summary": [], "folds": []}
    if summary_csv.exists():
        df = pd.read_csv(summary_csv)
        out["summary"] = df.to_dict(orient="records")
        out["available"] = True
    if metrics_json.exists():
        raw = json.loads(metrics_json.read_text())
        if isinstance(raw, dict):
            out["folds"] = raw.get("folds", raw.get("per_fold", []))
            if not out["folds"]:
                folds = []
                for k, v in raw.items():
                    if isinstance(v, dict) and k in ("burst", "counter", "drain", "hamming", "leak", "tiny"):
                        folds.append({"variant": k, **v})
                out["folds"] = folds
        out["available"] = True
    return out


@lru_cache(maxsize=1)
def dataset_inventory():
    if not DATA_DIR.exists():
        return {"sessions": [], "totals": {"files": 0, "rows": 0, "dropped": 0}}
    rows = []
    tot_rows, tot_dropped = 0, 0
    for path in sorted(DATA_DIR.glob("*.csv")):
        stem = path.stem
        variant = variant_of(stem)
        label = "clean" if variant == "clean" else "trojan"
        try:
            raw = pd.read_csv(path)
            cleaned = remove_outliers(raw)
            n_raw = int(len(raw))
            n_drop = int(n_raw - len(cleaned))
        except Exception:
            n_raw, n_drop = 0, 0
        if stem == TEST_SESSION.get(variant):
            split = "test"
        elif stem == VAL_SESSION.get(variant):
            split = "val"
        else:
            split = "train"
        tot_rows += n_raw
        tot_dropped += n_drop
        rows.append({
            "file": path.name,
            "session": stem,
            "variant": variant,
            "label": label,
            "rows": n_raw,
            "dropped": n_drop,
            "split": split,
        })
    return {"sessions": rows, "totals": {"files": len(rows), "rows": tot_rows, "dropped": tot_dropped}}


@lru_cache(maxsize=1)
def results():
    b, names = bundle(), classes()
    xs, ys = [], []
    for s in list_sessions():
        w = make_windows(load_session(s, "test"))
        if len(w) == 0:
            continue
        lbl = label_of(s, names)
        if lbl not in names:
            continue
        xs.append(w)
        ys += [names.index(lbl)] * len(w)

    if not xs:
        return {"classes": names, "cnn_threshold": tuned_threshold(), "models": {}}

    x, y = np.concatenate(xs), np.array(ys)
    flat = b["scaler"].transform(normalize_windows(x).reshape(len(x), -1)).astype(np.float32)
    cnn_probs = predict_proba(x)
    cnn_thresh = tuned_threshold("cnn_1d", "default_0_50", default=0.5)
    if "trojan" in names and len(names) == 2:
        t_idx = names.index("trojan")
        c_idx = names.index("clean") if "clean" in names else 1 - t_idx
        cnn_pred = np.where(cnn_probs[:, t_idx] >= cnn_thresh, t_idx, c_idx)
    else:
        cnn_pred = cnn_probs.argmax(1)

    preds = {
        "random_forest": b["random_forest"].predict(flat),
        "svm": b["svm"].predict(flat),
        "cnn_1d": cnn_pred,
    }
    clean = names.index("clean") if "clean" in names else 0
    out = {"classes": names, "cnn_threshold": cnn_thresh, "models": {}}
    for k, p in preds.items():
        tp = int(((y != clean) & (p != clean)).sum())
        fn = int(((y != clean) & (p == clean)).sum())
        fp = int(((y == clean) & (p != clean)).sum())
        tn = int(((y == clean) & (p == clean)).sum())
        out["models"][k] = {
            "accuracy": float((p == y).mean()),
            "f1_weighted": float(f1_score(y, p, average="weighted", zero_division=0)),
            "confusion": confusion_matrix(y, p, labels=range(len(names))).tolist(),
            "binary": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        }
    return out
