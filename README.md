<div align="center">

# HardwareTrojanML

### Detect Hardware Trojans in AES-128. Check every verdict against the power trace.

An end-to-end side-channel security pipeline with INA219 power logging, session-held-out validation, 6-fold Leave-One-Trojan-Out generalization, and a live telemetry dashboard.

![Python](https://img.shields.io/badge/Python-3.10+-D9A05B?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-D9A05B?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-dashboard-D9A05B?logo=react&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-1D--CNN-D9A05B?logo=pytorch&logoColor=white)

<img src="docs/dashboard.png" alt="HardwareTrojanML end-to-end pipeline from AES-128 Verilog RTL and INA219 power logging to ML evaluation and dashboard" width="100%">

</div>

> Models are evaluated on **strict session-held-out** and **Leave-One-Trojan-Out (LOTO v2)** splits so unseen recording drift and unseen Trojan architectures are never leaked into training.

---

## Contents

[Features](#-features) · [Architecture](#-architecture) · [Quick start](#-quick-start) · [Configuration](#%EF%B8%8F-configuration) · [API](#-api) · [Evaluation](#-evaluation) · [Project structure](#-project-structure) · [Development](#-development) · [Limitations](#-limitations)

## ✨ Features

| | |
|---|---|
| **AES-128 RTL & Trojans** | Clean baseline (`aes_128.v`, `aes128_clean1..5.v`) plus 6 Trojan variants (`burst`, `counter`, `drain`, `hamming`, `leak`, `tiny`) for Digilent Basys 3 |
| **INA219 power logging** | Arduino streaming firmware (`ina219_stream.ino`), serial logger, and trace segmenter capturing `current_mA`, `power_mW`, and `busVoltage_V` |
| **Leak-free preprocessing** | Relative-median outlier filtering (`REL_TOL = 0.05`), sliding windows (`128` samples, stride `64`), per-window z-normalization, and train-only balanced downsampling |
| **Multi-model pipeline** | PyTorch `PowerTraceCNN` (1D-CNN), RBF-kernel `SVM` (`probability=True`), and `RandomForest` (`300` trees) trained on the same session splits |
| **Threshold tuning** | Validation-only threshold sweep and `CNN + SVM` soft-ensemble evaluation (`tune_threshold.py`) |
| **LOTO v2 evaluation** | 6-fold Leave-One-Trojan-Out testing across all 6 variants to measure zero-shot detection of unseen Trojan designs |
| **Trace explainability** | Dual-channel (`power_mW` and `current_mA`) waveform viewer with raw/z-normalized toggle, sliding-window `p(trojan)` anomaly shading, and session compare |
| **Dashboard v3** | Dark-brass silicon telemetry console with 6 views (`Overview`, `LOTO v2`, `Threshold & ROC`, `Trace Inspector`, `Live Monitor`, `Datasets`) and alert CSV export |

## 🧠 Architecture

```mermaid
flowchart TB
    subgraph Acquisition
        A[AES-128 Verilog RTL] --> B[Digilent Basys 3 FPGA] --> C[INA219 Sensor + Arduino] --> D[(datasets/*.csv)]
    end
    subgraph Pipeline
        D --> E[Outlier filter + 128-sample windows] --> F[Z-normalize + train-only balance]
        F --> G[1D-CNN / SVM / Random Forest]
        G --> H[Validation threshold lock t=0.50]
        H --> I[(artifacts/ + artifacts_loto_v2/)]
    end
    subgraph Console
        I --> J[FastAPI Backend] --> K[React + Vite Dashboard v3]
    end
```

| Stage | Details |
|---|---|
| **Outlier removal** | Drops rows where `current_mA`, `power_mW`, or `busVoltage_V` deviates by more than `±5%` from the session median (`REL_TOL = 0.05`). |
| **Windowing** | `WINDOW = 128`, `STRIDE = 64` over `(current_mA, power_mW)`. Each window is z-normalized independently. |
| **Splitting** | One full session per variant held out for validation (`clean_session6`, `trojan_*_session5`) and one for test (`clean_session7`, `trojan_*_session6`). |
| **Thresholding** | Swept strictly on validation (`artifacts/cnn_val.csv`) and locked at `t = 0.50` for `cnn_1d` before evaluating test. |
| **LOTO v2** | Holds out all 6 sessions of one Trojan variant per fold (`evaluation/leave_one_trojan_out_v2.py`). |

**Primary model:** `PowerTraceCNN` (1D-CNN: `Conv1d 16 → 32 → MaxPool → 64 → AdaptiveAvgPool → Linear`).

## 🚀 Quick start

You need **Python 3.10+** and **Node.js** (for the React/Vite dashboard).

**macOS / Linux**

```bash
git clone [https://github.com/adyashaexe/HardwareTrojanML.git](https://github.com/adyashaexe/HardwareTrojanML.git)
cd HardwareTrojanML
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
uvicorn dashboard.backend.app.main:app --reload --port 8000
```

**Windows (PowerShell)**

```powershell
git clone [https://github.com/adyashaexe/HardwareTrojanML.git](https://github.com/adyashaexe/HardwareTrojanML.git)
cd HardwareTrojanML
python -m venv venv
venv\Scripts\Activate.ps1
python3 -m pip install -r requirements.txt
uvicorn dashboard.backend.app.main:app --reload --port 8000
```

In a second terminal, launch the frontend:

```bash
cd dashboard/frontend
npm install
npm run dev
```

Open **http://localhost:5173** (Vite proxies `/api/*` requests to `http://127.0.0.1:8000`).

> To rebuild all models, probability CSVs, and training figures from scratch, run `python3 rebuild_artifacts_v2.py`.

## ⚙️ Configuration

| Variable | Default | Purpose |
|---|---|---|
| `HTML_ROOT` | repo root | Base directory containing `datasets/`, `artifacts/`, and `artifacts_loto_v2/` |
| `VITE_API_BASE` | `""` (proxied) | Override FastAPI base URL when serving frontend separately |
| `WINDOW` / `STRIDE` | `128` / `64` | Sliding window length and step size in `core.py` |
| `REL_TOL` | `0.05` | Relative median deviation tolerance for outlier filtering |
| `SPLIT` | `(0.70, 0.15, 0.15)` | Segment boundaries for trace inspection endpoints |

## 🔌 API

Interactive docs are at **http://127.0.0.1:8000/docs**.

| Method | Endpoint | Does |
|---|---|---|
| `GET` | `/api/health` | Server status, class names, session list, and locked CNN threshold |
| `GET` | `/api/results` | Held-out test metrics, confusion matrices, and binary TP/FP/TN/FN |
| `GET` | `/api/loto` | 6-fold LOTO v2 summary and per-variant unseen recall |
| `GET` | `/api/threshold?t=0.50&split=test` | Live metrics and confusion matrix at any threshold (`0.05`–`0.95`) |
| `GET` | `/api/roc?split=test` | ROC curve coordinates and AUC score |
| `GET` | `/api/trace/{session_name}` | Dual-channel trace + sliding-window CNN probabilities (`segment`, `limit`, `normalize`) |
| `GET` | `/api/ports` | Detected serial ports for live INA219 capture |
| `GET` | `/api/datasets` | Session inventory, dropped outlier counts, and split assignments |

```bash
curl -s [http://127.0.0.1:8000/api/threshold?t=0.50](http://127.0.0.1:8000/api/threshold?t=0.50)\&split=test
```

## 📊 Evaluation

<img src="artifacts/training_dashboard.png" alt="Dark-brass training dashboard showing RF validation curve, CNN loss/accuracy, grouped test bars, and embedded confusion matrices" width="100%">

<img src="artifacts/combined_confusion_matrices.png" alt="Combined test confusion matrices across Random Forest, SVM, 1D-CNN, and CNN v2" width="100%">

- **Session-held-out split:** evaluates generalization to completely unseen recording sessions (`clean_session7`, `trojan_*_session6`)
- **LOTO v2 (6-fold):** evaluates zero-shot detection of unseen Trojan variants by holding out all 6 sessions of one variant per fold

### Held-out test comparison (`rebuild_artifacts_v2.py`)

| Model | Accuracy | Weighted F1 | Clean Recall | Trojan Recall | FPR | FNR |
|---|---:|---:|---:|---:|---:|---:|
| **`cnn_1d` (`t = 0.50`)** | **0.749** | **0.781** | **0.835** | **0.733** | **0.165** | **0.267** |
| `svm` (RBF, balanced) | 0.715 | 0.752 | 0.710 | 0.720 | 0.290 | 0.284 |
| `random_forest` (300 trees) | 0.597 | 0.652 | 0.730 | 0.570 | 0.273 | 0.427 |

### Six-fold LOTO v2 summary (`leave_one_trojan_out_v2.py`)

| Model | Accuracy (mean ± std) | Balanced Acc (mean ± std) | Weighted F1 (mean ± std) | FPR | FNR |
|---|---:|---:|---:|---:|---:|
| **`cnn_1d`** | **0.704 ± 0.087** | **0.756 ± 0.055** | **0.744 ± 0.072** | **0.170 ± 0.045** | **0.318 ± 0.102** |
| `svm` | 0.679 ± 0.031 | 0.685 ± 0.034 | 0.723 ± 0.026 | 0.306 ± 0.041 | 0.324 ± 0.031 |
| `random_forest` | 0.597 ± 0.111 | 0.618 ± 0.073 | 0.650 ± 0.097 | 0.351 ± 0.020 | 0.412 ± 0.127 |

**Read these with care.** On unseen Trojans, `cnn_1d` leads on `tiny` (`80.9%`), `burst` (`75.9%`), and `drain` (`74.7%`), while `svm` achieves higher recall on the harder subtle variants: `leak` (`70.2%` vs `61.3%`), `hamming` (`68.3%` vs `59.1%`), and `counter` (`66.8%` vs `57.1%`). Optimizing raw `F2` drops the threshold to `0.17` and collapses clean recall to `36.9%` (`63.1%` FPR), which is why `cnn_1d` remains locked at **`t = 0.50`**.

## 📁 Project structure

```text
HardwareTrojanML/
├── aes_128_verilog/           # Clean & Trojan-infected AES-128 RTL, Basys 3 XDC & testbenches
├── artifacts/                 # Trained models, metrics, prob CSVs, training_dashboard.png & combined_confusion_matrices.png
├── artifacts_loto_v2/         # 6-fold LOTO v2 metrics JSON & summary CSV
├── dashboard/
│   ├── backend/app/
│   │   ├── main.py            # FastAPI routes
│   │   └── core.py            # Preprocessing, model loading, ROC, LOTO & dataset hygiene
│   └── frontend/src/          # React + Vite dark-brass telemetry console (6 tabs)
├── datasets/                  # Clean & Trojan INA219 power-trace CSV sessions
├── docs/                      # Architecture flowchart (project_flowchart.png)
├── evaluation/                # leave_one_trojan_out.py & leave_one_trojan_out_v2.py
├── power_logging/             # INA219 Arduino sketch, serial logger & trace segmenter
├── rebuild_artifacts_v2.py    # Session-held-out training, eval & probability export
├── train_session_split.py     # Session-split baseline training script
├── tune_threshold.py          # Validation-only threshold & CNN+SVM soft-ensemble sweeper
├── trojan_training1.ipynb     # Exploratory training notebook
└── requirements.txt           # Core Python dependencies
```

## 🛠 Development

```bash
# rebuild models, metrics, plots & probability CSVs
python3 rebuild_artifacts_v2.py

# run 6-fold Leave-One-Trojan-Out generalization test
python3 evaluation/leave_one_trojan_out_v2.py

# sweep validation thresholds & CNN+SVM soft blend
python3 tune_threshold.py \
  --cnn-val artifacts/cnn_val.csv \
  --cnn-test artifacts/cnn_test.csv \
  --svm-val artifacts/svm_val.csv \
  --svm-test artifacts/svm_test.csv \
  --max-fpr 0.25
```

## 🚧 Limitations

- Subtle, low-activity Trojans (`counter`, `hamming`, `leak`) show higher miss rates under 1D-CNN LOTO than burst/drain variants
- Validation and test splits are Trojan-skewed (`955` vs `176` windows in test), so raw accuracy or `F2` can hide high false-positive rates
- Power traces are collected from a single Basys 3 / INA219 bench setup; cross-board generalization is not yet measured
- The dashboard is designed for local lab use with no authentication—do not expose it directly to the public internet
```
