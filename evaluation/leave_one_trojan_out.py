"""Binary leave-one-Trojan-out evaluation for the HardwareTrojanML dataset.

Each fold holds one complete Trojan recording out of training and validation.
The model trains on clean sessions 2-5 and five Trojan recordings, validates
on clean session 6 and the validation portions of those five Trojans, then
tests on clean session 7 and the complete held-out Trojan recording.

This is a preliminary unseen-design evaluation: there is currently only one
recording session for each Trojan design, and the known Trojan recordings are
still divided chronologically for training and validation.
"""

import json
import random
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
)
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_class_weight
from torch import nn

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "datasets"
OUT_DIR = ROOT / "artifacts_loto"
OUT_DIR.mkdir(exist_ok=True)

CLEAN_TRAIN_SESSIONS = [f"clean_session{i}" for i in range(2, 6)]
CLEAN_VAL_SESSION = "clean_session6"
CLEAN_TEST_SESSION = "clean_session7"
TROJAN_FILES = [
    "trojan_burst.csv",
    "trojan_counter.csv",
    "trojan_drain.csv",
    "trojan_hamming.csv",
    "trojan_leak.csv",
    "trojan_tiny.csv",
]

CHANNELS = ["current_mA", "power_mW"]
WINDOW, STRIDE = 128, 64
REL_TOL = 0.05
RF_TREES = 300
CNN_EPOCHS, CNN_BATCH, CNN_LR = 40, 64, 1e-3
SEED = 42
CLASS_NAMES = ["clean", "trojan"]  # encoded as 0 and 1


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def remove_outliers(df):
    required = CHANNELS + ["busVoltage_V"]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"Missing columns {missing} in dataset CSV")

    values = df[required]
    median = values.median()
    keep = ((values - median).abs() <= REL_TOL * median.abs()).all(axis=1)
    return df.loc[keep].reset_index(drop=True)


def make_windows(signal):
    starts = range(0, len(signal) - WINDOW + 1, STRIDE)
    if len(signal) < WINDOW:
        return np.empty((0, WINDOW, len(CHANNELS)), dtype=np.float32)
    return np.stack([signal[start:start + WINDOW] for start in starts]).astype(np.float32)


def normalize_windows(x):
    return (x - x.mean(axis=1, keepdims=True)) / (
        x.std(axis=1, keepdims=True) + 1e-6
    )


def load_windows(stem, segment):
    path = DATA_DIR / f"{stem}.csv"
    if not path.exists():
        raise FileNotFoundError(f"Required dataset file not found: {path}")

    cleaned = remove_outliers(pd.read_csv(path))
    signal = cleaned[CHANNELS].to_numpy(dtype=np.float32)
    n = len(signal)

    if stem.startswith("clean_session"):
        signal_part = signal  # clean files are assigned wholly to one split
    elif segment == "train":
        signal_part = signal[: int(n * 0.70)]
    elif segment == "val":
        signal_part = signal[int(n * 0.70): int(n * 0.85)]
    elif segment == "test":
        signal_part = signal[int(n * 0.85):]
    elif segment == "all":
        signal_part = signal
    else:
        raise ValueError(f"Unknown segment: {segment}")

    windows = make_windows(signal_part)
    return windows


def combine(pairs):
    """Combine (windows, label) pairs into X and integer y arrays."""
    xs, ys = [], []
    for windows, label in pairs:
        if len(windows):
            xs.append(windows)
            ys.extend([1 if label == "trojan" else 0] * len(windows))

    if not xs:
        raise ValueError("A split has no windows; check the dataset recordings.")
    return np.concatenate(xs), np.asarray(ys, dtype=np.int64)


def features(x):
    return normalize_windows(x).reshape(len(x), -1)


def evaluate(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    clean_total = int(cm[0].sum())
    trojan_total = int(cm[1].sum())
    clean_recall = float(cm[0, 0] / clean_total) if clean_total else None
    trojan_recall = float(cm[1, 1] / trojan_total) if trojan_total else None

    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted")),
        "clean_recall": clean_recall,
        "trojan_recall": trojan_recall,
        "false_positive_rate": float(cm[0, 1] / clean_total) if clean_total else None,
        "false_negative_rate": float(cm[1, 0] / trojan_total) if trojan_total else None,
        "confusion_matrix": cm.tolist(),
        "test_counts": {"clean": clean_total, "trojan": trojan_total},
    }


class PowerTraceCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(len(CHANNELS), 16, 5, padding=2),
            nn.BatchNorm1d(16),
            nn.ReLU(),
            nn.Conv1d(16, 32, 5, padding=2),
            nn.BatchNorm1d(32),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, 3, padding=1),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.classifier = nn.Linear(64, 2)

    def forward(self, x):
        return self.classifier(self.features(x).squeeze(-1))


def train_cnn(x_train, y_train, x_val, y_val, seed):
    seed_everything(seed)
    model = PowerTraceCNN()
    optimizer = torch.optim.Adam(model.parameters(), lr=CNN_LR)

    train_classes = np.unique(y_train)
    class_weights = compute_class_weight(
        class_weight="balanced", classes=train_classes, y=y_train
    )
    weights = torch.ones(2, dtype=torch.float32)
    weights[torch.as_tensor(train_classes, dtype=torch.long)] = torch.as_tensor(
        class_weights, dtype=torch.float32
    )
    criterion = nn.CrossEntropyLoss(weight=weights)

    x_train_tensor = torch.tensor(
        normalize_windows(x_train).transpose(0, 2, 1).copy(), dtype=torch.float32
    )
    y_train_tensor = torch.tensor(y_train, dtype=torch.long)
    x_val_tensor = torch.tensor(
        normalize_windows(x_val).transpose(0, 2, 1).copy(), dtype=torch.float32
    )
    y_val_tensor = torch.tensor(y_val, dtype=torch.long)

    generator = torch.Generator().manual_seed(seed)
    loader = torch.utils.data.DataLoader(
        torch.utils.data.TensorDataset(x_train_tensor, y_train_tensor),
        batch_size=CNN_BATCH,
        shuffle=True,
        generator=generator,
    )

    best_state, best_val = None, -1.0
    for _ in range(CNN_EPOCHS):
        model.train()
        for batch_x, batch_y in loader:
            optimizer.zero_grad()
            loss = criterion(model(batch_x), batch_y)
            loss.backward()
            optimizer.step()

        model.eval()
        with torch.no_grad():
            val_accuracy = (
                (model(x_val_tensor).argmax(1) == y_val_tensor)
                .float()
                .mean()
                .item()
            )
        if val_accuracy >= best_val:
            best_val = val_accuracy
            best_state = {key: value.clone() for key, value in model.state_dict().items()}

    model.load_state_dict(best_state)
    model.eval()
    return model, best_val


def run_fold(held_out_file, fold_index):
    seed = SEED + fold_index
    held_out_stem = Path(held_out_file).stem

    train_pairs = [
        (load_windows(stem, "all"), "clean") for stem in CLEAN_TRAIN_SESSIONS
    ]
    val_pairs = [(load_windows(CLEAN_VAL_SESSION, "all"), "clean")]
    test_pairs = [(load_windows(CLEAN_TEST_SESSION, "all"), "clean")]

    known_trojans = [name for name in TROJAN_FILES if name != held_out_file]
    for filename in known_trojans:
        stem = Path(filename).stem
        train_pairs.append((load_windows(stem, "train"), "trojan"))
        val_pairs.append((load_windows(stem, "val"), "trojan"))

    # The held-out Trojan is never used for training or model selection.
    test_pairs.append((load_windows(held_out_stem, "all"), "trojan"))

    x_train, y_train = combine(train_pairs)
    x_val, y_val = combine(val_pairs)
    x_test, y_test = combine(test_pairs)

    scaler = StandardScaler().fit(features(x_train))
    x_train_flat = scaler.transform(features(x_train))
    x_val_flat = scaler.transform(features(x_val))
    x_test_flat = scaler.transform(features(x_test))

    class_ids = np.unique(y_train)
    class_weights = compute_class_weight(
        class_weight="balanced", classes=class_ids, y=y_train
    )
    weights = dict(zip(class_ids, class_weights))

    rf = RandomForestClassifier(
        n_estimators=RF_TREES,
        random_state=seed,
        n_jobs=-1,
        class_weight=weights,
    )
    rf.fit(x_train_flat, y_train)

    svm = SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced")
    svm.fit(x_train_flat, y_train)

    cnn, cnn_val_accuracy = train_cnn(x_train, y_train, x_val, y_val, seed)
    with torch.no_grad():
        cnn_test_x = torch.tensor(
            normalize_windows(x_test).transpose(0, 2, 1).copy(), dtype=torch.float32
        )
        cnn_predictions = cnn(cnn_test_x).argmax(1).numpy()

    fold = {
        "held_out_trojan": held_out_stem,
        "train_counts": {
            "clean": int((y_train == 0).sum()),
            "trojan": int((y_train == 1).sum()),
        },
        "validation_counts": {
            "clean": int((y_val == 0).sum()),
            "trojan": int((y_val == 1).sum()),
        },
        "test_counts": {
            "clean": int((y_test == 0).sum()),
            "trojan": int((y_test == 1).sum()),
        },
        "models": {
            "random_forest": evaluate(y_test, rf.predict(x_test_flat)),
            "svm": evaluate(y_test, svm.predict(x_test_flat)),
            "cnn_1d": evaluate(y_test, cnn_predictions),
        },
        "cnn_best_validation_accuracy": float(cnn_val_accuracy),
    }
    return fold


def main():
    required = [
        *(f"{stem}.csv" for stem in CLEAN_TRAIN_SESSIONS),
        f"{CLEAN_VAL_SESSION}.csv",
        f"{CLEAN_TEST_SESSION}.csv",
        *TROJAN_FILES,
    ]
    missing = [name for name in required if not (DATA_DIR / name).exists()]
    if missing:
        raise FileNotFoundError(
            "Missing required dataset files: " + ", ".join(missing)
        )

    folds = []
    for index, held_out_file in enumerate(TROJAN_FILES):
        print(f"\n=== Fold {index + 1}/6: holding out {held_out_file} ===")
        fold = run_fold(held_out_file, index)
        folds.append(fold)
        for model_name, metrics in fold["models"].items():
            print(
                f"{model_name}: accuracy={metrics['accuracy']:.3f}, "
                f"balanced_accuracy={metrics['balanced_accuracy']:.3f}, "
                f"unseen_trojan_recall={metrics['trojan_recall']:.3f}, "
                f"clean_FPR={metrics['false_positive_rate']:.3f}"
            )

    summary_rows = []
    for model_name in ("random_forest", "svm", "cnn_1d"):
        for metric_name in (
            "accuracy",
            "balanced_accuracy",
            "f1_weighted",
            "clean_recall",
            "trojan_recall",
            "false_positive_rate",
            "false_negative_rate",
        ):
            values = [
                fold["models"][model_name][metric_name]
                for fold in folds
                if fold["models"][model_name][metric_name] is not None
            ]
            summary_rows.append(
                {
                    "model": model_name,
                    "metric": metric_name,
                    "mean": float(np.mean(values)),
                    "std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
                }
            )

    summary = pd.DataFrame(summary_rows)
    with open(OUT_DIR / "loto_metrics.json", "w", encoding="utf-8") as file:
        json.dump({"folds": folds, "summary": summary_rows}, file, indent=2)
    summary.to_csv(OUT_DIR / "loto_summary.csv", index=False)

    print("\n=== Six-fold mean ± standard deviation ===")
    print(summary.to_string(index=False, float_format=lambda value: f"{value:.3f}"))
    print(f"\nSaved {OUT_DIR / 'loto_metrics.json'}")
    print(f"Saved {OUT_DIR / 'loto_summary.csv'}")


if __name__ == "__main__":
    main()
