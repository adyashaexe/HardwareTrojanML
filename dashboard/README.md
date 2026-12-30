# HardwareTrojanML Dashboard (v3 — Editorial Silicon Telemetry)

Includes all 5 requested upgrades plus choreographed screen-entry animations and smooth Framer-free CSS/JS motion:

1. **LOTO v2 Generalization View** — per-Trojan recall chart (`burst`, `counter`, `drain`, `hamming`, `leak`, `tiny`) with `mean ± std` stats and hard-case flags (`counter`, `hamming`, `leak`).
2. **Interactive Threshold Slider** — live FPR/FNR/accuracy/F1 updates + SVG ROC curve powered by `artifacts/cnn_val.csv` / `artifacts/cnn_test.csv` (falls back gracefully to `metrics.json` / `tuned_thresholds.json`).
3. **Upgraded Trace Inspector** — dual-channel (`current_mA` & `power_mW`) toggleable raw/z-normalized waveform, sliding-window CNN `p(trojan)` anomaly heatmap overlay, and side-by-side session compare.
4. **Live Monitor + Alert Timeline + CSV Export** — simulated/serial stream controls, live rolling waveform, threshold-crossing event log, and one-click CSV export.
5. **Dataset & Data-Hygiene Inventory** — session table with row counts, dropped outliers, and train/val/test split badges.

## Quick Start

### 1. Backend
```bash
cd dashboard/backend
uvicorn app.main:app --reload --port 8000
```
*(Or from the repo root: `uvicorn dashboard.backend.app.main:app --reload --port 8000`.)*

### 2. Frontend
```bash
cd dashboard/frontend
npm install
npm run dev
```
Open `http://localhost:5173`.
