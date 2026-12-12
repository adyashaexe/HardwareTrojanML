# Hardware Trojan Detection with Power Traces

This project explores whether power measurements from an FPGA running AES-128 can help distinguish a clean design from hardware Trojan variants. It combines Verilog designs, FPGA power capture, signal processing, and machine-learning models.

> **Status:** Research prototype. The current session-split experiment gets 76.4% test accuracy with the 1D-CNN. Trojan recordings are still split by time within each recording, so the result does not show performance on entirely new Trojan recording sessions or unseen Trojan designs.

## Project components

- **Hardware:** AES-128 clean design and six Trojan variants implemented in Verilog for a Digilent Basys 3 FPGA.
- **Measurement:** INA219 current/power sensor and Arduino serial logger.
- **Dataset:** Six clean recording sessions and one recording for each of six Trojan variants.
- **Models:** Random Forest, RBF-SVM, and 1D-CNN. The current session-split training script reruns these three models.
- **Dashboard:** A FastAPI and React interface exists, but its backend expects a saved model bundle that the session-split script does not currently create. The dashboard is not yet integrated with this training run.

## Trojan designs

| Design | Example behavior |
|---|---|
| Clean | Standard AES-128 operation |
| Leak | Exposes a round-key byte after a trigger |
| Counter | Flips a ciphertext bit after a counter trigger |
| Tiny | Flips a ciphertext bit after a small plaintext trigger |
| Drain | Adds sustained switching activity |
| Burst | Adds switching activity during encryption |
| Hamming | Adds key-dependent switching activity |

See [`aes_128_verilog/README.md`](aes_128_verilog/README.md) for RTL details and simulation notes.

## Dataset

The `datasets/` directory contains:

- `clean_session2.csv` through `clean_session7.csv`
- `trojan_leak.csv`, `trojan_counter.csv`, `trojan_tiny.csv`, `trojan_drain.csv`, `trojan_burst.csv`, and `trojan_hamming.csv`

Each CSV contains timestamp and INA219 measurement columns, including `current_mA`, `busVoltage_V`, and `power_mW`. The session-split training script uses current and power, removes outliers, creates 128-sample windows with a 64-sample stride, and normalizes each window.

## Training and evaluation

The script `train_session_split.py` performs binary classification: `clean` versus `trojan`.

| Split | Clean recordings | Trojan recordings |
|---|---|---|
| Train | Sessions 2–5 | First 70% of each recording |
| Validation | Session 6 | Next 15% of each recording |
| Test | Session 7 | Final 15% of each recording |

Clean validation and test data come from whole recordings not used for clean training. Each Trojan type has only one recording, so its validation and test windows come from the same recording as its training windows. This is a limitation when interpreting the results.

### Run the training script

From the repository root, use Python 3.11 or newer and create a virtual environment:

```bash
python3.11 -m venv .venv
source .venv/bin/activate       # macOS/Linux
# .venv\Scripts\activate       # Windows PowerShell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python train_session_split.py
```

The script prints split counts and evaluation metrics, then writes results to `artifacts_sessionsplit/metrics_sessionsplit.json`.

## Latest session-split results

Results from the current run on 326 test windows (176 clean and 150 Trojan):

| Model | Accuracy | Weighted F1 | Clean recall | Trojan recall | False-positive rate | False-negative rate |
|---|---:|---:|---:|---:|---:|---:|
| Random Forest | 63.2% | 0.631 | 68% | 58% | 32.4% | 42.0% |
| RBF-SVM | 63.5% | 0.635 | 65% | 62% | 35.2% | 38.0% |
| 1D-CNN | **76.4%** | **0.763** | **81%** | **71%** | **18.8%** | **29.3%** |

The 1D-CNN is the strongest of these three in this run. It still misses roughly 29% of the Trojan test windows. Treat these as preliminary results: there is one recording per Trojan type, and the held-out Trojan windows are later portions of recordings also used for training.

## Hardware measurement

The measurement setup uses a Basys 3 FPGA, an INA219 sensor, and an Arduino serial bridge. The logger and setup notes are in [`power_logging/`](power_logging/). The INA219 sampling rate is approximately 500 samples per second, far below the FPGA clock rate, so the traces capture lower-frequency power behavior rather than individual AES clock cycles.

## Limitations and next steps

- Record multiple independent sessions for each Trojan variant under consistent voltage, wiring, and acquisition conditions.
- Split Trojan data by whole recording session, not by time within a single recording.
- After collecting repeated Trojan sessions, evaluate leave-one-Trojan-out detection to test generalization to unseen Trojan designs.
- Update the dashboard to load a model bundle from the current training script, or keep the dashboard marked as unintegrated.
- Report per-class recall and false-positive/false-negative rates alongside accuracy; accuracy alone can hide missed Trojans.

## Repository layout

```text
aes_128_verilog/       AES and Trojan RTL, testbenches, FPGA wrapper
artifacts/             Existing model artifacts
dashboard/             FastAPI backend and React frontend
datasets/              Clean and Trojan power recordings
power_logging/         Arduino logger and acquisition utilities
train_session_split.py Session-split training and evaluation
trojan_training1.ipynb Earlier notebook training workflow
```

## Team

Team ECSc_14, School of Electronics Engineering, KIIT Deemed to be University.
