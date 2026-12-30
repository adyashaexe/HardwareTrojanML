"""
Leave-one-Trojan-DESIGN-out, v2 -- now that every Trojan variant has 6
recording sessions (not 1), this can finally test "unseen design" without
it being confounded with "unseen recording session" the way the original
evaluation/leave_one_trojan_out.py necessarily was (its own docstring said
so explicitly).

Per fold, one Trojan variant is held out ENTIRELY (all 6 of its sessions
go to test, none to train/val) -- a true unseen-design test. The other 5
variants contribute their own held-out sessions to train/val, so "seen"
variants are evaluated with session generalization too, not just the
unseen one.

  train: clean_session{2-5} + sessions {1-4} of the 5 seen variants
  val:   clean_session6     + session 5 of the 5 seen variants
  test:  clean_session7     + ALL 6 sessions of the held-out variant

Train is downsampled to balance clean vs. trojan (see rebuild_artifacts_v2.py
for why this matters: trojan now heavily outnumbers clean per fold).

Run from the repository root. Writes artifacts_loto_v2/.
"""
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_class_weight
from torch import nn

warnings.filterwarnings("ignore")

DATA_DIR = Path("datasets")
OUT_DIR = Path("artifacts_loto_v2")
OUT_DIR.mkdir(exist_ok=True)
CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE = 128, 64
REL_TOL = 0.05
RF_TREES = 300
CNN_EPOCHS, CNN_BATCH, CNN_LR = 40, 64, 1e-3
SEED = 42
CLASS_NAMES = ["clean", "trojan"]

CLEAN_TRAIN = [f"clean_session{i}" for i in (2, 3, 4, 5)]
CLEAN_VAL, CLEAN_TEST = "clean_session6", "clean_session7"
VARIANTS = ["burst", "counter", "drain", "hamming", "leak", "tiny"]
SEEN_TRAIN_SESSIONS = (1, 2, 3, 4)
SEEN_VAL_SESSION = 5


def variant_of(stem):
    if stem.startswith("clean"):
        return "clean"
    m = re.match(r"trojan_(\w+)_session\d+$", stem)
    return m.group(1) if m else stem


def remove_outliers(df):
    values = df[CHANNELS + ["busVoltage_V"]]
    median = values.median()
    return df[((values - median).abs() <= REL_TOL * median.abs()).all(axis=1)].reset_index(drop=True)


def make_windows(signal):
    if len(signal) < WINDOW:
        return np.empty((0, WINDOW, len(CHANNELS)), dtype=np.float32)
    return np.stack([signal[s:s + WINDOW] for s in range(0, len(signal) - WINDOW + 1, STRIDE)])


def normalize_windows(x):
    return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-6)


ALL_FILES = {p.stem: p for p in DATA_DIR.glob("*.csv")}
_cache = {}


def load_windows(stem):
    if stem not in _cache:
        raw = pd.read_csv(ALL_FILES[stem])
        sig = remove_outliers(raw)[CHANNELS].to_numpy(dtype=np.float32)
        _cache[stem] = make_windows(sig)
    return _cache[stem]


class PowerTraceCNN(nn.Module):
    def __init__(self, channels, n_classes):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(channels, 16, 5, padding=2), nn.BatchNorm1d(16), nn.ReLU(),
            nn.Conv1d(16, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, 3, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1))
        self.classifier = nn.Linear(64, n_classes)

    def forward(self, x):
        return self.classifier(self.features(x).squeeze(-1))


def evaluate(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    clean_recall = cm[0, 0] / cm[0].sum() if cm[0].sum() else None
    trojan_recall = cm[1, 1] / cm[1].sum() if cm[1].sum() else None
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "clean_recall": clean_recall, "trojan_recall": trojan_recall,
        "false_positive_rate": 1 - clean_recall if clean_recall is not None else None,
        "false_negative_rate": 1 - trojan_recall if trojan_recall is not None else None,
        "confusion_matrix": cm.tolist(), "n_test": int(len(y_true)),
    }


def run_fold(held_out_variant, seed=SEED):
    seen = [v for v in VARIANTS if v != held_out_variant]
    train_stems = list(CLEAN_TRAIN) + [f"trojan_{v}_session{n}" for v in seen for n in SEEN_TRAIN_SESSIONS]
    val_stems = [CLEAN_VAL] + [f"trojan_{v}_session{SEEN_VAL_SESSION}" for v in seen]
    test_stems = [CLEAN_TEST] + [f"trojan_{held_out_variant}_session{n}" for n in range(1, 7)]

    def build(stems):
        xs, ys = [], []
        for s in stems:
            w = load_windows(s)
            xs.append(w)
            ys += [0 if variant_of(s) == "clean" else 1] * len(w)
        return np.concatenate(xs), np.array(ys)

    xr_train, y_train = build(train_stems)
    xr_val, y_val = build(val_stems)
    xr_test, y_test = build(test_stems)

    # balance the training set (trojan heavily outnumbers clean per fold)
    rng = np.random.default_rng(seed)
    idx0, idx1 = np.where(y_train == 0)[0], np.where(y_train == 1)[0]
    n_min = min(len(idx0), len(idx1))
    keep = np.sort(np.concatenate([
        rng.choice(idx0, n_min, replace=False) if len(idx0) > n_min else idx0,
        rng.choice(idx1, n_min, replace=False) if len(idx1) > n_min else idx1]))
    xr_train, y_train = xr_train[keep], y_train[keep]

    flat = {k: normalize_windows(v).reshape(len(v), -1) for k, v in
            (("train", xr_train), ("val", xr_val), ("test", xr_test))}
    scaler = StandardScaler().fit(flat["train"])
    flat = {k: scaler.transform(v) for k, v in flat.items()}
    seq = {"train": normalize_windows(xr_train).transpose(0, 2, 1),
           "val": normalize_windows(xr_val).transpose(0, 2, 1),
           "test": normalize_windows(xr_test).transpose(0, 2, 1)}

    classes = np.unique(y_train)
    cw = dict(zip(classes, compute_class_weight("balanced", classes=classes, y=y_train)))

    rf = RandomForestClassifier(n_estimators=RF_TREES, random_state=seed, n_jobs=-1, class_weight=cw)
    rf.fit(flat["train"], y_train)

    svm = SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", random_state=seed)
    svm.fit(flat["train"], y_train)

    torch.manual_seed(seed)
    cnn = PowerTraceCNN(len(CHANNELS), 2)
    opt = torch.optim.Adam(cnn.parameters(), lr=CNN_LR)
    w = torch.tensor([cw[0], cw[1]], dtype=torch.float32)
    crit = nn.CrossEntropyLoss(weight=w)
    xt, yt = torch.tensor(seq["train"]), torch.tensor(y_train, dtype=torch.long)
    xv, yv = torch.tensor(seq["val"]), torch.tensor(y_val, dtype=torch.long)
    loader = torch.utils.data.DataLoader(torch.utils.data.TensorDataset(xt, yt), batch_size=CNN_BATCH,
                                          shuffle=True, generator=torch.Generator().manual_seed(seed))
    best_state, best_val = None, -1.0
    for _ in range(CNN_EPOCHS):
        cnn.train()
        for xb, yb in loader:
            opt.zero_grad(); loss = crit(cnn(xb), yb); loss.backward(); opt.step()
        cnn.eval()
        with torch.no_grad():
            vpred = cnn(xv).argmax(1)
            recalls = [(vpred[yv == c] == c).float().mean().item() if (yv == c).any() else 0.0 for c in (0, 1)]
            va_balanced = float(np.mean(recalls))
        if va_balanced >= best_val:
            best_val, best_state = va_balanced, {k: v.clone() for k, v in cnn.state_dict().items()}
    cnn.load_state_dict(best_state)
    cnn.eval()
    with torch.no_grad():
        cnn_pred = cnn(torch.tensor(seq["test"])).argmax(1).numpy()

    return {
        "held_out_variant": held_out_variant,
        "n_train_per_class": n_min,
        "models": {
            "random_forest": evaluate(y_test, rf.predict(flat["test"])),
            "svm": evaluate(y_test, svm.predict(flat["test"])),
            "cnn_1d": evaluate(y_test, cnn_pred),
        },
    }


def main():
    folds = []
    for variant in VARIANTS:
        print(f"\n=== Fold: holding out '{variant}' entirely (all 6 sessions) ===")
        fold = run_fold(variant)
        folds.append(fold)
        for name, m in fold["models"].items():
            print(f"{name}: accuracy={m['accuracy']:.3f}  balanced_acc={m['balanced_accuracy']:.3f}  "
                  f"clean_recall={m['clean_recall']:.3f}  unseen_trojan_recall={m['trojan_recall']:.3f}")

    rows = []
    for model in ("random_forest", "svm", "cnn_1d"):
        for metric in ("accuracy", "balanced_accuracy", "f1_weighted", "clean_recall", "trojan_recall",
                       "false_positive_rate", "false_negative_rate"):
            vals = [f["models"][model][metric] for f in folds if f["models"][model][metric] is not None]
            rows.append({"model": model, "metric": metric, "mean": float(np.mean(vals)),
                         "std": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0})
    summary = pd.DataFrame(rows)

    with open(OUT_DIR / "loto_v2_metrics.json", "w") as f:
        json.dump({"folds": folds, "summary": rows}, f, indent=2)
    summary.to_csv(OUT_DIR / "loto_v2_summary.csv", index=False)

    print("\n=== Six-fold mean +/- std (multi-session, true unseen-design test) ===")
    print(summary.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nSaved {OUT_DIR / 'loto_v2_metrics.json'}")
    print(f"Saved {OUT_DIR / 'loto_v2_summary.csv'}")


if __name__ == "__main__":
    main()
