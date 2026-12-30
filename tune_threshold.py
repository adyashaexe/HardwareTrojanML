import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
)


def eval_at_threshold(y_true: np.ndarray, p_trojan: np.ndarray, threshold: float) -> dict:
    y_true = np.asarray(y_true, dtype=int)
    p_trojan = np.asarray(p_trojan, dtype=float)
    y_pred = (p_trojan >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "f2_trojan": float(fbeta_score(y_true, y_pred, beta=2.0, zero_division=0)),
        "clean_recall": float(1.0 - fpr),
        "trojan_recall": float(1.0 - fnr),
        "false_positive_rate": float(fpr),
        "false_negative_rate": float(fnr),
    }


def sweep_thresholds(
    y_val: np.ndarray,
    p_val: np.ndarray,
    y_test: np.ndarray,
    p_test: np.ndarray,
    max_fpr: float = 0.25,
    label: str = "cnn_1d",
) -> dict:
    thresholds = np.linspace(0.10, 0.90, 81)
    rows = [eval_at_threshold(y_val, p_val, float(t)) for t in thresholds]

    best_bal = max(rows, key=lambda r: (r["balanced_accuracy"], -r["false_negative_rate"]))
    best_f2 = max(rows, key=lambda r: (r["f2_trojan"], -r["false_positive_rate"]))
    capped = [r for r in rows if r["false_positive_rate"] <= max_fpr]
    best_cap = (
        min(capped, key=lambda r: (r["false_negative_rate"], -r["balanced_accuracy"]))
        if capped
        else best_bal
    )

    strategies = {
        "default_0_50": eval_at_threshold(y_val, p_val, 0.50),
        "max_balanced_accuracy": best_bal,
        "max_f2_trojan": best_f2,
        f"min_fnr_fpr_le_{max_fpr:.2f}": best_cap,
    }

    print(f"\n=== {label} (selected on val -> evaluated on test) ===")
    test_results = {}
    for name, val_row in strategies.items():
        t = val_row["threshold"]
        te = eval_at_threshold(y_test, p_test, t)
        test_results[name] = {"val": val_row, "test": te}
        print(
            f"{name:24s} | t={t:.2f} | "
            f"test_acc={te['accuracy']:.3f} bal={te['balanced_accuracy']:.3f} "
            f"f1w={te['f1_weighted']:.3f} | clean_rec={te['clean_recall']:.3f} "
            f"trojan_rec={te['trojan_recall']:.3f} | FPR={te['false_positive_rate']:.3f} "
            f"FNR={te['false_negative_rate']:.3f}"
        )
    return test_results


def sweep_blend(
    y_val: np.ndarray,
    p_cnn_val: np.ndarray,
    p_svm_val: np.ndarray,
    y_test: np.ndarray,
    p_cnn_test: np.ndarray,
    p_svm_test: np.ndarray,
    max_fpr: float = 0.25,
) -> dict | None:
    best = None
    for w in np.linspace(0.0, 1.0, 11):
        p_val = w * p_cnn_val + (1.0 - w) * p_svm_val
        for t in np.linspace(0.15, 0.85, 71):
            r = eval_at_threshold(y_val, p_val, float(t))
            if r["false_positive_rate"] <= max_fpr:
                key = (r["balanced_accuracy"], -r["false_negative_rate"])
                if best is None or key > best[0]:
                    best = (key, r, float(w), float(t))

    if best is None:
        print("\nNo blend satisfied max_fpr.")
        return None

    _, r_val, w, t = best
    p_test = w * p_cnn_test + (1.0 - w) * p_svm_test
    r_test = eval_at_threshold(y_test, p_test, t)
    print(
        f"\n=== Soft Ensemble (w_cnn={w:.2f}, w_svm={1.0 - w:.2f}, t={t:.2f}) ===\n"
        f"val : bal={r_val['balanced_accuracy']:.3f} "
        f"FPR={r_val['false_positive_rate']:.3f} FNR={r_val['false_negative_rate']:.3f}\n"
        f"test: acc={r_test['accuracy']:.3f} bal={r_test['balanced_accuracy']:.3f} "
        f"f1w={r_test['f1_weighted']:.3f} clean_rec={r_test['clean_recall']:.3f} "
        f"trojan_rec={r_test['trojan_recall']:.3f} FPR={r_test['false_positive_rate']:.3f} "
        f"FNR={r_test['false_negative_rate']:.3f}"
    )
    return {"w_cnn": w, "w_svm": 1.0 - w, "threshold": t, "val": r_val, "test": r_test}


def _load_probs_csv(path: Path) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(path)
    return df["y_true"].to_numpy(dtype=int), df["p_trojan"].to_numpy(dtype=float)


def main() -> None:
    parser = argparse.ArgumentParser(description="Tune decision thresholds on val probabilities.")
    parser.add_argument("--cnn-val", type=Path, required=True, help="CSV with y_true,p_trojan")
    parser.add_argument("--cnn-test", type=Path, required=True, help="CSV with y_true,p_trojan")
    parser.add_argument("--svm-val", type=Path, default=None, help="Optional CSV with y_true,p_trojan")
    parser.add_argument("--svm-test", type=Path, default=None, help="Optional CSV with y_true,p_trojan")
    parser.add_argument("--max-fpr", type=float, default=0.25)
    parser.add_argument("--out", type=Path, default=Path("artifacts/tuned_thresholds.json"))
    args = parser.parse_args()

    y_val, p_cnn_val = _load_probs_csv(args.cnn_val)
    y_test, p_cnn_test = _load_probs_csv(args.cnn_test)

    report = {
        "max_fpr": args.max_fpr,
        "cnn_1d": sweep_thresholds(
            y_val, p_cnn_val, y_test, p_cnn_test, max_fpr=args.max_fpr, label="cnn_1d"
        ),
    }

    if args.svm_val and args.svm_test:
        y_svm_val, p_svm_val = _load_probs_csv(args.svm_val)
        y_svm_test, p_svm_test = _load_probs_csv(args.svm_test)
        if not (np.array_equal(y_val, y_svm_val) and np.array_equal(y_test, y_svm_test)):
            raise ValueError("CNN and SVM probability CSVs must have identical y_true ordering.")
        report["blend"] = sweep_blend(
            y_val,
            p_cnn_val,
            p_svm_val,
            y_test,
            p_cnn_test,
            p_svm_test,
            max_fpr=args.max_fpr,
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2))
    print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()