"""
Re-run RF / SVM / CNN-v1 with a SESSION-LEVEL split for the clean class.

Why: with only one clean recording, the notebook's chronological 70/15/15
split-per-file meant every clean window in train/val/test came from the same
session, while the model could learn "trojan" from six different sessions.
RF and SVM collapsed to always predicting "trojan" (0% clean recall).

Now that there are 7 clean sessions (clean_session2..clean_session7), this
script holds out two whole clean sessions for val and test and trains on the
other five, so the model can no longer memorise "this one session = clean".
Each trojan variant still only has a single recording, so those still use the
chronological per-file split (same as the notebook) - that limitation is
unchanged and flagged in the report.
"""
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_class_weight
from torch import nn

warnings.filterwarnings("ignore")

DATA_DIR = Path("datasets")
OUT_DIR = Path("artifacts_sessionsplit")
OUT_DIR.mkdir(exist_ok=True)
CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE = 128, 64
REL_TOL = 0.05
RF_TREES = 300
CNN_EPOCHS, CNN_BATCH, CNN_LR = 40, 64, 1e-3
SEED = 42
BINARY = True
USE_LEVEL = False

# clean sessions held out whole for val / test; rest go to train
CLEAN_VAL_SESSIONS = {"clean_session6"}
CLEAN_TEST_SESSIONS = {"clean_session7"}

np.random.seed(SEED)
torch.manual_seed(SEED)


def label_from_name(path):
    return re.sub(r"_session\d+$", "", path.stem)


def remove_outliers(df):
    values = df[CHANNELS + ["busVoltage_V"]]
    median = values.median()
    ok = ((values - median).abs() <= REL_TOL * median.abs()).all(axis=1)
    return df[ok].reset_index(drop=True)


def make_windows(signal):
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
        clean_total = cm[ci].sum()
        trojan_total = cm[ti, :].sum()
        out["binary_fpr"] = float((cm[ci].sum() - cm[ci, ci]) / clean_total) if clean_total else None
        out["binary_fnr"] = float((cm[ti, :].sum() - cm[ti][:, ti].sum()) / trojan_total) if trojan_total else None
    return out


parts = {k: [] for k in ("train", "val", "test")}
labels = {k: [] for k in ("train", "val", "test")}
rows = []
for path in sorted(DATA_DIR.glob("*.csv")):
    label = label_from_name(path)
    stem = path.stem
    if BINARY and label != "clean":
        label = "trojan"
    raw = pd.read_csv(path)
    df = remove_outliers(raw)
    sig = df[CHANNELS].to_numpy(dtype=np.float32)
    n = len(sig)

    if label == "clean":
        if stem in CLEAN_TEST_SESSIONS:
            cuts = {"train": sig[:0], "val": sig[:0], "test": sig}
        elif stem in CLEAN_VAL_SESSIONS:
            cuts = {"train": sig[:0], "val": sig, "test": sig[:0]}
        else:
            cuts = {"train": sig, "val": sig[:0], "test": sig[:0]}
    else:
        cuts = {"train": sig[: int(n * .70)], "val": sig[int(n * .70): int(n * .85)], "test": sig[int(n * .85):]}

    row = {"file": path.name, "label": label, "rows": len(raw), "dropped": len(raw) - len(df)}
    for name, seg in cuts.items():
        w = make_windows(seg) if len(seg) >= WINDOW else np.empty((0, WINDOW, len(CHANNELS)), dtype=np.float32)
        parts[name].append(w)
        labels[name] += [label] * len(w)
        row[name] = len(w)
    rows.append(row)

x_raw = {k: np.concatenate(v) for k, v in parts.items()}
y_raw = {k: np.array(v) for k, v in labels.items()}
print(pd.DataFrame(rows).to_string(index=False))

encoder = LabelEncoder().fit(np.concatenate([y_raw["train"], y_raw["val"], y_raw["test"]]))
y = {k: encoder.transform(v) for k, v in y_raw.items()}
CLASS_NAMES = [str(c) for c in encoder.classes_]
print("classes:", CLASS_NAMES)
for k in ("train", "val", "test"):
    print(k, "counts:", {CLASS_NAMES[c]: int((y[k] == c).sum()) for c in np.unique(y[k])})

flat = {k: window_features(v) for k, v in x_raw.items()}
scaler = StandardScaler().fit(flat["train"])
flat = {k: scaler.transform(v) for k, v in flat.items()}
seq = {k: v.transpose(0, 2, 1) for k, v in x_raw.items()}
seq = {k: normalize_windows(v) for k, v in x_raw.items()}
seq = {k: v.transpose(0, 2, 1) for k, v in seq.items()}

results = {}

classes = np.unique(y["train"])
cw = dict(zip(classes, compute_class_weight("balanced", classes=classes, y=y["train"])))
rf = RandomForestClassifier(n_estimators=RF_TREES, random_state=SEED, n_jobs=-1, class_weight=cw)
rf.fit(flat["train"], y["train"])
results["random_forest"] = evaluate(y["test"], rf.predict(flat["test"]))
print("RF val_acc", accuracy_score(y["val"], rf.predict(flat["val"])))

svm = SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", random_state=SEED)
svm.fit(flat["train"], y["train"])
results["svm"] = evaluate(y["test"], svm.predict(flat["test"]))
print("SVM val_acc", accuracy_score(y["val"], svm.predict(flat["val"])))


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


torch.manual_seed(SEED)
n_cls = len(CLASS_NAMES)
cnn = PowerTraceCNN(len(CHANNELS), n_cls)
opt = torch.optim.Adam(cnn.parameters(), lr=CNN_LR)
w = torch.zeros(n_cls)
w[torch.tensor(classes)] = torch.tensor(compute_class_weight("balanced", classes=classes, y=y["train"]), dtype=torch.float32)
crit = nn.CrossEntropyLoss(weight=w)
xt, yt = torch.tensor(seq["train"]), torch.tensor(y["train"], dtype=torch.long)
xv, yv = torch.tensor(seq["val"]), torch.tensor(y["val"], dtype=torch.long)
loader = torch.utils.data.DataLoader(torch.utils.data.TensorDataset(xt, yt), batch_size=CNN_BATCH,
                                      shuffle=True, generator=torch.Generator().manual_seed(SEED))
best_state, best_val = None, -1.0
for epoch in range(1, CNN_EPOCHS + 1):
    cnn.train()
    for xb, yb in loader:
        opt.zero_grad(); out = cnn(xb); loss = crit(out, yb); loss.backward(); opt.step()
    cnn.eval()
    with torch.no_grad():
        ov = cnn(xv)
        va = (ov.argmax(1) == yv).float().mean().item()
    if va >= best_val:
        best_val, best_state = va, {k: v.clone() for k, v in cnn.state_dict().items()}
cnn.load_state_dict(best_state)
cnn.eval()
with torch.no_grad():
    xte = torch.tensor(seq["test"])
    pred = cnn(xte).argmax(1).numpy()
results["cnn_1d"] = evaluate(y["test"], pred)
print("CNN best_val_acc", best_val)

summary = pd.DataFrame({k: {"accuracy": r["accuracy"], "weighted_F1": r["f1_weighted"],
                             "binary_FPR": r.get("binary_fpr"), "binary_FNR": r.get("binary_fnr")}
                        for k, r in results.items()}).T.round(3)
recall = pd.DataFrame({k: r["per_class_recall"] for k, r in results.items()}).round(2)
print("\n=== SUMMARY (session-level split for clean) ===")
print(summary.to_string())
print("\n=== PER-CLASS RECALL ===")
print(recall.to_string())

with open(OUT_DIR / "metrics_sessionsplit.json", "w") as f:
    json.dump(results, f, indent=2)
print("\nsaved", OUT_DIR / "metrics_sessionsplit.json")
