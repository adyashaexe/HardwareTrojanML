"""
Full session-held-out training: every class now has multiple recording
sessions (clean: 7, each of the 6 Trojan variants: 6), so this holds out
ONE WHOLE SESSION PER CLASS for validation and ONE WHOLE SESSION PER CLASS
for test -- not just for "clean" as the previous rebuild_artifacts.py did.

This replaces the clean-only session split now that per-Trojan-variant
session diversity exists (datasets/trojan_<variant>_session{1..6}.csv).
Still binary (clean vs trojan): a session held out for "burst" counts as
held-out "trojan" data in val/test, same as a held-out clean session.

Run from the repository root. Writes artifacts/ in the same shape
dashboard/backend/app/core.py expects.
"""
import json
import pickle
import re
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_class_weight
from torch import nn

from tune_threshold import sweep_blend, sweep_thresholds

warnings.filterwarnings("ignore")

DATA_DIR = Path("datasets")
OUT_DIR = Path("artifacts")
OUT_DIR.mkdir(exist_ok=True)
CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE = 128, 64
REL_TOL = 0.05
RF_TREES, RF_STEP = 300, 10
CNN_EPOCHS, CNN_BATCH, CNN_LR = 40, 64, 1e-3
SEED = 42
MAX_FPR = 0.25
USE_LEVEL = False  # must match dashboard/backend/app/core.py's preprocessing

# one whole session held out per *variant* (clean counts as its own variant)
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

np.random.seed(SEED)
torch.manual_seed(SEED)


def variant_of(stem):
    """clean_session3 -> clean; trojan_burst_session2 -> burst."""
    if stem.startswith("clean"):
        return "clean"
    m = re.match(r"trojan_(\w+)_session\d+$", stem)
    return m.group(1) if m else stem


def remove_outliers(df):
    values = df[CHANNELS + ["busVoltage_V"]]
    median = values.median()
    ok = ((values - median).abs() <= REL_TOL * median.abs()).all(axis=1)
    return df[ok].reset_index(drop=True)


def make_windows(signal):
    if len(signal) < WINDOW:
        return np.empty((0, WINDOW, len(CHANNELS)), dtype=np.float32)
    starts = range(0, len(signal) - WINDOW + 1, STRIDE)
    return np.stack([signal[s:s + WINDOW] for s in starts])


def normalize_windows(x):
    return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-6)


def window_features(x):
    flat = normalize_windows(x).reshape(len(x), -1)
    return np.concatenate([flat, x.mean(axis=1)], axis=1) if USE_LEVEL else flat


def evaluate(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=range(len(CLASS_NAMES)))
    recall = {CLASS_NAMES[i]: (cm[i, i] / cm[i].sum() if cm[i].sum() else None) for i in range(len(CLASS_NAMES))}
    out = {
        "accuracy": accuracy_score(y_true, y_pred),
        "f1_weighted": f1_score(y_true, y_pred, average="weighted"),
        "confusion_matrix": cm.tolist(),
        "per_class_recall": recall,
    }
    if "clean" in CLASS_NAMES:
        ci, ti = CLASS_NAMES.index("clean"), [i for i, n in enumerate(CLASS_NAMES) if n != "clean"]
        clean_total, trojan_total = cm[ci].sum(), cm[ti, :].sum()
        out["binary_fpr"] = float((cm[ci].sum() - cm[ci, ci]) / clean_total) if clean_total else None
        out["binary_fnr"] = float((cm[ti, :].sum() - cm[ti][:, ti].sum()) / trojan_total) if trojan_total else None
    return out


def save_probs_csv(path, y_true, p_trojan):
    pd.DataFrame({"y_true": y_true, "p_trojan": p_trojan}).to_csv(path, index=False)


parts = {k: [] for k in ("train", "val", "test")}
labels = {k: [] for k in ("train", "val", "test")}
rows = []
for path in sorted(DATA_DIR.glob("*.csv")):
    stem = path.stem
    variant = variant_of(stem)
    label = "clean" if variant == "clean" else "trojan"
    raw = pd.read_csv(path)
    df = remove_outliers(raw)
    sig = df[CHANNELS].to_numpy(dtype=np.float32)

    if stem == TEST_SESSION.get(variant):
        cuts = {"train": sig[:0], "val": sig[:0], "test": sig}
    elif stem == VAL_SESSION.get(variant):
        cuts = {"train": sig[:0], "val": sig, "test": sig[:0]}
    else:
        cuts = {"train": sig, "val": sig[:0], "test": sig[:0]}

    row = {"file": path.name, "variant": variant, "label": label, "rows": len(raw), "dropped": len(raw) - len(df)}
    for name, seg in cuts.items():
        w = make_windows(seg)
        parts[name].append(w)
        labels[name] += [label] * len(w)
        row[name] = len(w)
    rows.append(row)

x_raw = {k: np.concatenate(v) for k, v in parts.items()}
y_raw = {k: np.array(v) for k, v in labels.items()}
print(pd.DataFrame(rows).to_string(index=False))

rng = np.random.default_rng(SEED)
tr_y = y_raw["train"]
idx_by_label = {lbl: np.where(tr_y == lbl)[0] for lbl in np.unique(tr_y)}
n_min = min(len(v) for v in idx_by_label.values())
keep = np.concatenate([
    rng.choice(v, n_min, replace=False) if len(v) > n_min else v
    for v in idx_by_label.values()
])
keep.sort()
x_raw["train"] = x_raw["train"][keep]
y_raw["train"] = y_raw["train"][keep]
print(
    f"train downsampled to {n_min} windows per class "
    f"({dict(zip(*np.unique(y_raw['train'], return_counts=True)))})"
)

encoder = LabelEncoder().fit(np.concatenate([y_raw["train"], y_raw["val"], y_raw["test"]]))
y = {k: encoder.transform(v) for k, v in y_raw.items()}
CLASS_NAMES = [str(c) for c in encoder.classes_]
trojan_idx = CLASS_NAMES.index("trojan") if "trojan" in CLASS_NAMES else 1
print("classes:", CLASS_NAMES)
for k in ("train", "val", "test"):
    print(k, "counts:", {CLASS_NAMES[c]: int((y[k] == c).sum()) for c in np.unique(y[k])})

flat = {k: window_features(v) for k, v in x_raw.items()}
scaler = StandardScaler().fit(flat["train"])
flat = {k: scaler.transform(v) for k, v in flat.items()}
seq = {k: normalize_windows(v).transpose(0, 2, 1) for k, v in x_raw.items()}

results = {}
dash_rf = ([], [])

classes = np.unique(y["train"])
cw = dict(zip(classes, compute_class_weight("balanced", classes=classes, y=y["train"])))
rf = RandomForestClassifier(
    n_estimators=RF_STEP, warm_start=True, random_state=SEED, n_jobs=-1, class_weight=cw
)
for trees in range(RF_STEP, RF_TREES + 1, RF_STEP):
    rf.n_estimators = trees
    rf.fit(flat["train"], y["train"])
    dash_rf[0].append(trees)
    dash_rf[1].append(accuracy_score(y["val"], rf.predict(flat["val"])))
results["random_forest"] = evaluate(y["test"], rf.predict(flat["test"]))
print("RF done, val_acc", dash_rf[1][-1])

svm = SVC(
    kernel="rbf", C=1.0, gamma="scale", class_weight="balanced",
    probability=True, random_state=SEED
)
svm.fit(flat["train"], y["train"])
svm_cls_idx = list(svm.classes_).index(trojan_idx)
p_svm_val = svm.predict_proba(flat["val"])[:, svm_cls_idx]
p_svm_test = svm.predict_proba(flat["test"])[:, svm_cls_idx]
results["svm"] = evaluate(y["test"], svm.predict(flat["test"]))
print("SVM done, val_acc", accuracy_score(y["val"], svm.predict(flat["val"])))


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


torch.manual_seed(SEED)
n_cls = len(CLASS_NAMES)
cnn = PowerTraceCNN(len(CHANNELS), n_cls)
opt = torch.optim.Adam(cnn.parameters(), lr=CNN_LR)
w = torch.zeros(n_cls)
w[torch.tensor(classes)] = torch.tensor(
    compute_class_weight("balanced", classes=classes, y=y["train"]), dtype=torch.float32
)
crit = nn.CrossEntropyLoss(weight=w)
xt, yt = torch.tensor(seq["train"]), torch.tensor(y["train"], dtype=torch.long)
xv, yv = torch.tensor(seq["val"]), torch.tensor(y["val"], dtype=torch.long)
loader = torch.utils.data.DataLoader(
    torch.utils.data.TensorDataset(xt, yt), batch_size=CNN_BATCH,
    shuffle=True, generator=torch.Generator().manual_seed(SEED)
)
dash_cnn = {"loss": [], "val_loss": [], "acc": [], "val_acc": []}
best_state, best_val = None, -1.0
for epoch in range(1, CNN_EPOCHS + 1):
    cnn.train()
    tot, ok = 0.0, 0
    for xb, yb in loader:
        opt.zero_grad()
        out = cnn(xb)
        loss = crit(out, yb)
        loss.backward()
        opt.step()
        tot += loss.item() * len(xb)
        ok += (out.argmax(1) == yb).sum().item()
    cnn.eval()
    with torch.no_grad():
        ov = cnn(xv)
        vl = crit(ov, yv).item()
        vpred = ov.argmax(1)
        va = (vpred == yv).float().mean().item()
        per_class_recall = [
            (vpred[yv == c] == c).float().mean().item() if (yv == c).any() else 0.0
            for c in yv.unique().tolist()
        ]
        va_balanced = float(np.mean(per_class_recall))
    for k, v in zip(("loss", "acc", "val_loss", "val_acc"), (tot / len(xt), ok / len(xt), vl, va)):
        dash_cnn[k].append(v)
    if va_balanced >= best_val:
        best_val, best_state = va_balanced, {k: v.clone() for k, v in cnn.state_dict().items()}

cnn.load_state_dict(best_state)
cnn.eval()
with torch.no_grad():
    p_cnn_val = torch.softmax(cnn(xv), dim=1)[:, trojan_idx].numpy()
    logits_test = cnn(torch.tensor(seq["test"]))
    p_cnn_test = torch.softmax(logits_test, dim=1)[:, trojan_idx].numpy()
    pred = logits_test.argmax(1).numpy()
results["cnn_1d"] = evaluate(y["test"], pred)
print("CNN done, best_val_acc", best_val)

# Save validation & test probabilities for standalone CLI tuning
save_probs_csv(OUT_DIR / "cnn_val.csv", y["val"], p_cnn_val)
save_probs_csv(OUT_DIR / "cnn_test.csv", y["test"], p_cnn_test)
save_probs_csv(OUT_DIR / "svm_val.csv", y["val"], p_svm_val)
save_probs_csv(OUT_DIR / "svm_test.csv", y["test"], p_svm_test)

# Tune thresholds & soft blend strictly on validation, then report on test
cnn_tuning = sweep_thresholds(
    y["val"], p_cnn_val, y["test"], p_cnn_test, max_fpr=MAX_FPR, label="cnn_1d"
)
blend_tuning = sweep_blend(
    y["val"], p_cnn_val, p_svm_val, y["test"], p_cnn_test, p_svm_test, max_fpr=MAX_FPR
)
tuning_report = {
    "max_fpr": MAX_FPR,
    "trojan_class_index": trojan_idx,
    "cnn_1d": cnn_tuning,
    "blend": blend_tuning,
}
with open(OUT_DIR / "tuned_thresholds.json", "w") as f:
    json.dump(tuning_report, f, indent=2)

summary = pd.DataFrame({
    k: {
        "accuracy": r["accuracy"],
        "weighted_F1": r["f1_weighted"],
        "binary_FPR": r.get("binary_fpr"),
        "binary_FNR": r.get("binary_fnr"),
    }
    for k, r in results.items()
}).T.round(3)
recall = pd.DataFrame({k: r["per_class_recall"] for k, r in results.items()}).round(2)
print("\n=== SUMMARY (session-held-out split, all classes) ===")
print(summary.to_string())
print("\n=== PER-CLASS RECALL ===")
print(recall.to_string())

metrics_payload = dict(results)
metrics_payload["tuning"] = tuning_report

with open(OUT_DIR / "trojan_models.pkl", "wb") as f:
    pickle.dump({
        "channels": CHANNELS, "window": WINDOW, "scaler": scaler, "label_encoder": encoder,
        "random_forest": rf, "svm": svm,
        "cnn_state_dict": {k: v.cpu() for k, v in cnn.state_dict().items()},
        "metrics": metrics_payload,
    }, f)
with open(OUT_DIR / "metrics.json", "w") as f:
    json.dump(metrics_payload, f, indent=2)

fig = plt.figure(figsize=(15, 8))
gs = fig.add_gridspec(2, 3)
ax = fig.add_subplot(gs[0, 0])
ax.plot(dash_rf[0], dash_rf[1], color="#2a9d8f", marker="o", ms=3, label="validation")
ax.set(title="Random Forest: validation accuracy vs trees", xlabel="trees", ylabel="accuracy", ylim=(0, 1.02))
ax.grid(alpha=.25); ax.legend()
ep = range(1, len(dash_cnn["loss"]) + 1)
ax = fig.add_subplot(gs[0, 1])
ax.plot(ep, dash_cnn["loss"], label="train", color="#457b9d")
ax.plot(ep, dash_cnn["val_loss"], label="val", color="#e76f51")
ax.set(title="CNN: loss", xlabel="epoch"); ax.grid(alpha=.25); ax.legend()
ax = fig.add_subplot(gs[0, 2])
ax.plot(ep, dash_cnn["acc"], label="train", color="#457b9d")
ax.plot(ep, dash_cnn["val_acc"], label="validation", color="#e76f51")
ax.set(title="CNN: accuracy", xlabel="epoch", ylabel="accuracy", ylim=(0, 1.02)); ax.grid(alpha=.25); ax.legend()
ax = fig.add_subplot(gs[1, 0:2])
keys = list(results); pos = np.arange(len(keys))
for off, m, c in ((-.18, "accuracy", "#2a9d8f"), (.18, "f1_weighted", "#457b9d")):
    bars = ax.bar(pos + off, [results[k][m] for k in keys], .36, label=m, color=c)
    for b in bars:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + .01, f"{b.get_height():.2f}", ha="center", fontsize=8)
ax.set_xticks(pos); ax.set_xticklabels(keys); ax.set_ylim(0, 1.05); ax.set_title("Test accuracy / F1 (all-class session-held-out split)")
ax.legend(); ax.grid(alpha=.25, axis="y")
ax = fig.add_subplot(gs[1, 2])
cm = np.array(results["cnn_1d"]["confusion_matrix"])
im = ax.imshow(cm, cmap="Blues")
ax.set_xticks(range(len(CLASS_NAMES))); ax.set_xticklabels(CLASS_NAMES)
ax.set_yticks(range(len(CLASS_NAMES))); ax.set_yticklabels(CLASS_NAMES)
for i in range(cm.shape[0]):
    for j in range(cm.shape[1]):
        ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black")
ax.set_title("CNN v1 confusion matrix (test)")
fig.suptitle("HardwareTrojanML -- one held-out session per class (val + test)", fontsize=13)
fig.tight_layout(rect=(0, 0, 1, .96))
fig.savefig(OUT_DIR / "training_dashboard.png", dpi=140)
plt.close(fig)
print("\nsaved:", sorted(p.name for p in OUT_DIR.iterdir()))