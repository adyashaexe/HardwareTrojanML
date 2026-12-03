<div align="center">

# HardwareTrojanML

### The threat is hidden in the logic. The signal is hiding in the power.

**Machine-learning-assisted hardware Trojan detection through side-channel power analysis on a real FPGA.**

<p>
  <img src="https://img.shields.io/badge/FPGA-Basys3%20%7C%20Artix--7-2563EB?style=for-the-badge&logo=xilinx&logoColor=white" alt="FPGA">
  <img src="https://img.shields.io/badge/ML-1D--CNN%20%7C%20RF%20%7C%20SVM-7C3AED?style=for-the-badge" alt="Machine learning">
  <img src="https://img.shields.io/badge/Status-Research%20prototype-F59E0B?style=for-the-badge" alt="Research prototype">
</p>
<p>
  <img src="https://img.shields.io/badge/Verilog-HDL-1F6FEB?style=flat-square">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/PyTorch-1D--CNN-EE4C2C?style=flat-square&logo=pytorch&logoColor=white">
  <img src="https://img.shields.io/badge/scikit--learn-RF%20%7C%20SVM-F7931E?style=flat-square&logo=scikitlearn&logoColor=white">
  <img src="https://img.shields.io/badge/Arduino-INA219-00979D?style=flat-square&logo=arduino&logoColor=white">
  <img src="https://img.shields.io/badge/FastAPI%20%2B%20React-Dashboard-009688?style=flat-square">
</p>

[Idea](#the-idea) · [Designs](#the-seven-designs) · [Dataset](#dataset) · [ML pipeline](#machine-learning-pipeline) · [Results](#results) · [Dashboard](#dashboard) · [Quick start](#quick-start) · [Hardware](#hardware-experiment) · [Limitations](#limitations)

<br>
<img src="artifacts/training_dashboard.png" alt="Hardware Trojan ML training dashboard" width="95%">
<sub>Power traces in. Model predictions out. A practical hardware-security experiment.</sub>

</div>

---

> **Status: research prototype.** Every headline number in this README is reported together with balanced accuracy and the false-positive rate, because on this dataset plain accuracy can look good while the detector still misses most clean windows. Read [How to read these numbers](#how-to-read-these-numbers) and [Limitations](#limitations) before quoting any score.

## Table of contents

1. [The idea](#the-idea)
2. [At a glance](#at-a-glance)
3. [How it works](#how-it-works)
4. [The seven designs](#the-seven-designs)
5. [Dataset](#dataset)
6. [Machine-learning pipeline](#machine-learning-pipeline)
7. [Results](#results)
8. [Dashboard](#dashboard)
9. [Quick start](#quick-start)
10. [Hardware experiment](#hardware-experiment)
11. [FPGA build and validation](#fpga-build-and-validation)
12. [Repository structure](#repository-structure)
13. [Limitations](#limitations)
14. [Roadmap](#roadmap)
15. [References and further reading](#references-and-further-reading)
16. [Team](#team)

## The idea

A **hardware Trojan** is malicious circuitry inserted into an integrated circuit. It can stay dormant during normal operation and activate only on a rare trigger. Once active, it may leak secrets, corrupt computation, or drain power.

That makes conventional functional testing hard: a Trojan can be physically present without changing any output seen during ordinary test cases.

**HardwareTrojanML asks a different question: can the physical power signature reveal what functional testing misses?**

The project builds a clean AES-128 core on an FPGA, adds six Trojan-infected variants with different triggers and payloads, records real power traces from the running board, and trains machine-learning models to tell the designs apart.

| Layer | What the project covers |
|---|---|
| **Digital design** | AES-128 RTL and six Trojan insertions in Verilog, verified against FIPS-197 |
| **Hardware measurement** | Real current, voltage and power acquisition from a Basys3 FPGA with an INA219 sensor |
| **Signal processing** | Outlier rejection, overlapping windows, per-window normalisation |
| **Machine learning** | Random Forest, RBF-SVM, 1D-CNN, and a residual CNN ensemble (CNN v2) |
| **Tooling** | Training script, executed notebooks, and a live FastAPI + React dashboard |

> **Objective:** investigate whether low-rate power side-channel measurements can help classify clean and Trojan-infected FPGA designs, and be honest about what the current data does and does not prove.

## At a glance

| Component | Implementation |
|---|---|
| Target circuit | AES-128 encryption core |
| Designs | 1 clean baseline + 6 Trojan variants (leak, counter, tiny, drain, burst, hamming) |
| HDL | Verilog |
| FPGA | Digilent Basys3, Xilinx Artix-7 `xc7a35tcpg236-1` |
| Power sensor | INA219 (0.1 ohm shunt) |
| Data acquisition | Arduino over serial, 500,000 baud |
| Sampling interval | 2 ms (nominal 500 samples/s) |
| Recordings | 7 files, about 22.5 s each, about 11,100 to 11,300 samples each |
| Tasks | 7-class (clean + 6 Trojans) and binary (clean vs any Trojan) |
| ML models | Random Forest, RBF-SVM, 1D-CNN, residual 1D-CNN v2 |
| ML framework | scikit-learn, PyTorch |

## How it works

<div align="center">
  <img src="docs/project_flowchart.png" alt="Workflow from Verilog design and FPGA measurement to machine-learning classification" width="72%">
</div>

| Stage | What happens |
|---|---|
| **01 Design** | Create a clean AES-128 core and six Trojan-infected RTL variants. |
| **02 Deploy** | Synthesize the selected design (one `VARIANT` parameter) and program it onto the Basys3. |
| **03 Measure** | Read current, bus voltage and power through the INA219 and an Arduino serial bridge. |
| **04 Prepare** | Reject corrupted samples, form overlapping windows, normalise each window. |
| **05 Learn** | Train Random Forest, SVM and CNN classifiers on a chronological split. |
| **06 Evaluate** | Report accuracy, weighted F1, balanced accuracy, per-class recall, FPR and FNR. |
| **07 Inspect** | Replay recordings or stream live data in the dashboard and watch per-window predictions. |

## The seven designs

All designs implement the same AES-128 encryption and produce the same ciphertext under normal use. They differ only in the hidden logic.

| Design | Trigger | Payload | Intended power effect |
|---|---|---|---|
| **Clean** | None | Standard AES-128 | Baseline |
| **Leak** | Plaintext equals `DEADBEEF` repeated across 128 bits | Exposes the first round-key byte on a spare `leak_out` port | Tiny: one 128-bit comparator and an 8-bit register |
| **Counter** | Hidden 8-bit counter reaches 128 encryptions, then fires every 128th | Flips the ciphertext least-significant bit | Tiny: counter, comparator and one XOR |
| **Tiny** | `plaintext[7:0] == 0x5A` | Flips one bit of the final ciphertext byte | Smallest footprint: a 4-bit comparator and one XOR |
| **Drain** | Hidden counter; latches active after `TRIGGER_COUNT + 1` encryptions | A 512-bit flip-flop ring rotates every clock | Large, steady extra current |
| **Burst** | `plaintext[31:0] == 32'hDEADBEEF` at start, latched | Eight 32-bit counters (256 flip-flops) that increment only during an encryption | Extra power that rises and falls with AES activity |
| **Hamming** | Latches active after `TRIGGER_COUNT + 1` encryptions | Toggles a flip-flop bank a number of times set by the Hamming weight of `key[7:0]` | Small, data-dependent power step |

Design notes:

- **Leak, Counter and Tiny** change only a handful of cells. They are deliberate stress cases: a 0.1 mA, 2 ms INA219 may not resolve them.
- **Drain** is sized so its power step is clearly above the sensor resolution. It is the class a detector should learn first.
- **Burst** differs from Drain in time structure: its extra activity follows the encryption rather than sitting at a constant offset. Bursts last about 12 clock cycles per encryption, so log this variant with continuous run enabled.
- **Hamming** makes power depend on a secret value, the property that power-analysis literature relies on. It is included for teaching and detection, and the key is never driven to an output pin.

The Basys3 wrapper `basys3_top_v2.v` builds any of the seven designs by changing a single `VARIANT` parameter (0 clean, 1 leak, 2 counter, 3 tiny, 4 drain, 5 burst, 6 hamming). The original `basys3_top.v` is kept so the earlier Leak bitstream flow still works.

## Dataset

Seven raw INA219 recordings are included, one per design.

| Recording | Label | Samples | Duration | Mean current | Current std | Median bus voltage | Mean power |
|---|---|---:|---:|---:|---:|---:|---:|
| `clean_session2.csv` | clean | 11,127 | 22.5 s | 125.23 mA | 0.18 | 6.316 V | 790.8 mW |
| `trojan_leak.csv` | trojan_leak | 11,187 | 22.7 s | 117.99 mA | 1.11 | 6.632 V | 782.5 mW |
| `trojan_counter.csv` | trojan_counter | 11,161 | 22.7 s | 118.83 mA | 0.21 | 6.596 V | 783.9 mW |
| `trojan_tiny.csv` | trojan_tiny | 11,284 | 22.8 s | 119.25 mA | 0.18 | 6.568 V | 783.0 mW |
| `trojan_drain.csv` | trojan_drain | 11,145 | 22.4 s | 129.46 mA | 1.23 | 6.324 V | 818.8 mW |
| `trojan_burst.csv` | trojan_burst | 11,130 | 22.4 s | 125.25 mA | 0.44 | 6.356 V | 796.3 mW |
| `trojan_hamming.csv` | trojan_hamming | 11,189 | 22.5 s | 125.63 mA | 0.17 | 6.336 V | 795.9 mW |

**CSV columns:** `pc_timestamp`, `arduino_micros`, `current_mA`, `busVoltage_V`, `power_mW`.

The training code derives the class label from the filename and removes a trailing `_session<N>` suffix, so `clean_session2.csv` becomes `clean`.

**Window counts (128 samples, stride 64):** 845 train, 175 validation and 175 test windows in total, which is 25 test windows per class in the 7-class task.

> **Look at the voltage column.** The recordings fall into two groups: about 6.57 to 6.63 V (leak, counter, tiny) and about 6.32 to 6.36 V (clean, drain, burst, hamming). The supply level differs per recording, and this matters a lot for interpretation. See [The session fingerprint problem](#the-session-fingerprint-problem).

## Machine-learning pipeline

### Shared preprocessing

| Step | Implementation |
|---|---|
| Outlier rejection | Drop samples where current, power or bus voltage is more than 5% from the recording median |
| Windowing | 128 samples per window, stride 64 (50% overlap) |
| Input channels | `current_mA` and `power_mW` |
| Split | Chronological 70 / 15 / 15 train, validation, test split **per recording** (no window crosses a split boundary) |
| Normalisation | Per-window z-score for every model; `StandardScaler` for RF and SVM |
| Class imbalance | Balanced class weights for RF, SVM and the CNN loss |
| Reproducibility | Global seed 42 |

Per-window z-scoring removes each window's mean and scale, so the models see the **shape** of the trace rather than its absolute level. This is intentional: absolute level is exactly what recording conditions change.

### Models

| Model | Configuration |
|---|---|
| Random Forest | 300 trees, balanced class weights, incremental validation curve |
| RBF-SVM | `C=1.0`, `gamma="scale"`, balanced class weights (untuned baseline) |
| 1D-CNN (v1) | Conv(16, k=5) → Conv(32, k=5) → MaxPool → Conv(64, k=3), BatchNorm and ReLU, global average pooling, linear head. Adam, lr 1e-3, 40 epochs, batch 64, best epoch kept by validation accuracy |
| 1D-CNN v2 | See below |

### CNN v2

A second, higher-capacity CNN is trained in [`trojan_training1.ipynb`](trojan_training1.ipynb) and stored separately as `cnn_1d_v2`.

| Change | Detail |
|---|---|
| Longer windows | 256 samples, stride 64 for training, stride 128 for validation and test |
| Richer inputs | Normalised signal plus its first difference as sequence channels; 32 log spectral band energies per channel as an auxiliary vector |
| Architecture | Convolutional stem plus four residual blocks, average and max pooling, dropout 0.3 |
| Training | AdamW, one-cycle learning rate (max 3e-3), label smoothing 0.05, up to 60 epochs, patience 15 |
| Augmentation | Gain jitter (about 10%), Gaussian noise, random time shift (up to 16 samples) |
| Ensemble | Three seeds (42, 7, 123), softmax outputs averaged |
| Amplitude feature | `V2_USE_AMPLITUDE = False` on purpose: per-window scale can encode which session a window came from |

## Results

### How to read these numbers

Binary mode (clean vs any Trojan) has **six Trojan recordings for every one clean recording**. The test set therefore has 25 clean windows and 150 Trojan windows (CNN v2: 12 and 72). A model that predicts "Trojan" for everything scores:

> **Majority-class baseline: 150 / 175 = 85.7% accuracy** (the same 85.7% for the CNN v2 test set), while catching 0% of clean windows.

So accuracy alone cannot tell a useful detector from a constant guess. Every table below therefore also shows:

- **Clean recall:** share of clean windows correctly called clean.
- **FPR:** share of clean windows wrongly flagged as Trojan (`1 - clean recall`).
- **FNR:** share of Trojan windows wrongly passed as clean.
- **Balanced accuracy:** mean of clean recall and Trojan recall. A constant guess scores 50%.

### Binary: clean vs Trojan

Test set: 175 windows (25 clean, 150 Trojan), 128-sample windows. Source: `metrics.json`.

| Model | Accuracy | Weighted F1 | Clean recall | Trojan recall | FPR | FNR | Balanced accuracy |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Random Forest (300 trees) | 85.1% | 0.788 | 0.0% (0 / 25) | 99.3% (149 / 150) | 100% | 0.7% | 49.7% |
| RBF-SVM | 84.6% | 0.785 | 0.0% (0 / 25) | 98.7% (148 / 150) | 100% | 1.3% | 49.3% |
| **1D-CNN (v1)** | **90.3%** | **0.888** | 40.0% (10 / 25) | 98.7% (148 / 150) | 60% | 1.3% | **69.3%** |
| Always predict "Trojan" (reference) | 85.7% | n/a | 0.0% | 100% | 100% | 0% | 50.0% |

CNN v2 (256-sample windows, 3-seed ensemble), test set 84 windows (12 clean, 72 Trojan). Source: `metrics_cnn_v2.json`.

| Model | Accuracy | Weighted F1 | Clean recall | Trojan recall | FPR | FNR | Balanced accuracy |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 1D-CNN v2 ensemble | 86.9% | 0.818 | 8.3% (1 / 12) | 100% (72 / 72) | 91.7% | 0% | 54.2% |
| Always predict "Trojan" (reference) | 85.7% | n/a | 0.0% | 100% | 100% | 0% | 50.0% |

Confusion matrices (rows are the true class, columns the predicted class, order `clean`, `trojan`):

| | RF | SVM | CNN v1 | CNN v2 |
|---|:---:|:---:|:---:|:---:|
| **clean** | 0 · 25 | 0 · 25 | 10 · 15 | 1 · 11 |
| **trojan** | 1 · 149 | 2 · 148 | 2 · 148 | 0 · 72 |

What this shows:

- All models are very good at saying "Trojan" and poor at saying "clean". Almost every miss is a clean window flagged as a Trojan.
- RF and SVM are **at or below the constant-guess baseline** on accuracy and sit at about 50% balanced accuracy. They have not learned to recognise clean windows.
- CNN v1 is the only model with a real signal (69.3% balanced accuracy), but it still flags 15 of 25 clean windows.
- CNN v2 raised accuracy to 86.9% but caught only 1 of 12 clean windows. On a 12-window clean test set, one window is 8.3 percentage points, so the difference between v1 and v2 is within noise.

### Seven-class: clean plus six Trojans

Test set: 175 windows, 25 per class, chance level 14.3%. Source: `train.py` and `trojan_training_results.ipynb`.

| Model | Accuracy | Weighted F1 |
|---|:---:|:---:|
| Random Forest (300 trees) | 38.9% | 0.374 |
| RBF-SVM | 24.6% | 0.247 |
| **1D-CNN (v1)** | **53.1%** | **0.511** |

CNN v1 per-class recall:

| Class | Correct | Recall |
|---|:---:|:---:|
| `trojan_leak` | 25 / 25 | **100%** |
| `trojan_counter` | 18 / 25 | **72%** |
| `clean` | 16 / 25 | **64%** |
| `trojan_tiny` | 13 / 25 | **52%** |
| `trojan_drain` | 9 / 25 | **36%** |
| `trojan_hamming` | 8 / 25 | **32%** |
| `trojan_burst` | 4 / 25 | **16%** |

Burst, drain and hamming are mostly confused with each other, and tiny is confused with clean and hamming. The SVM is an untuned baseline (`C=1`, `gamma="scale"`) and should not be read as a limit of SVM-based detection.

> An earlier four-class run (`clean_session1` plus leak, counter and tiny) reported a 77% CNN. That recording set is no longer in `datasets/`, and the numbers above supersede it.

### The session fingerprint problem

The strongest evidence about this dataset is not a model score. It is what a model can do **without looking at the trace at all**. Using only the mean of each window (7-class task, same split and 175 test windows):

| Input to a Random Forest | Test accuracy |
|---|:---:|
| Per-window z-scored trace shape (CNN v1) | 53.1% |
| Mean current of the window, one number | 84.6% |
| **Mean bus voltage of the window, one number** | **100%** |

Reproduce it in a few lines:

```python
import re, numpy as np, pandas as pd
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier

W, S = 128, 64
X = {"train": [], "test": []}; y = {"train": [], "test": []}
for p in sorted(Path("datasets").glob("*.csv")):
    label = re.sub(r"_session\d+$", "", p.stem)
    d = pd.read_csv(p)[["current_mA", "busVoltage_V"]].to_numpy()
    n = len(d)
    for part, seg in (("train", d[:int(n * .70)]), ("test", d[int(n * .85):])):
        for i in range(0, len(seg) - W + 1, S):
            X[part].append(seg[i:i + W].mean(axis=0)); y[part].append(label)

Xtr, Xte = np.array(X["train"]), np.array(X["test"])
for name, col in (("bus voltage only", [1]), ("current only", [0])):
    rf = RandomForestClassifier(200, random_state=42).fit(Xtr[:, col], y["train"])
    print(name, round(rf.score(Xte[:, col], y["test"]), 3))
```

Each recording sits at its own supply voltage and baseline current (see the [dataset table](#dataset)). A model that is given the DC level can identify the **recording** perfectly, which says nothing about whether it can identify a **Trojan**. This is why the main pipeline normalises each window, and why `--use-level` (train script) and `V2_USE_AMPLITUDE` (CNN v2) are off by default. Any jump to 95% or more that appears when level or amplitude features are switched on should be treated as session leakage, not as detection.

### What the evidence supports

| Claim | Supported? |
|---|---|
| The pipeline runs end to end on real hardware recordings | Yes |
| Trace shape carries some signal beyond chance (7-class CNN 53.1% vs 14.3% chance) | Yes, but confounded with recording session |
| The system reliably separates clean from Trojan | **No.** Balanced accuracy is 49 to 69%, and FPR is 60 to 100% |
| The system detects small Trojans (leak, counter, tiny) at the hardware level | **Not shown.** These were recorded in a different supply-voltage session from the only clean recording |
| Results generalise to new boards, power cycles or unseen Trojans | **Not tested** |

## Dashboard

A small web dashboard replays recorded sessions or reads the Arduino/INA219 live, classifies each 128-sample window with the trained 1D-CNN, and shows test-set results.

| View | What it shows |
|---|---|
| **Live monitor** | Current and power traces, CNN class probabilities, a clean or suspected-Trojan badge, and a flag-threshold slider. Replay a train, validation or test segment, or stream from a serial port |
| **Model results** | Accuracy, weighted F1, confusion matrix, and binary FNR and FPR for RF, SVM and the CNN, recomputed from the saved models |

```bash
# Backend (from dashboard/backend)
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000

# Frontend (from dashboard/frontend, second terminal)
npm install
npm run dev
```

Open <http://localhost:5173>. Details are in [`dashboard/README.md`](dashboard/README.md).

Notes: replay the **test** segment for honest numbers (the train segment is data the model has already seen); serial mode expects `micros,current_mA,busVoltage_V,power_mW` at 500,000 baud and is untested without hardware; the pickle in `artifacts/` needs the scikit-learn major version it was trained with.

## Quick start

### 1. Clone the repository

```bash
git clone https://github.com/adyashaexe/HardwareTrojanML.git
cd HardwareTrojanML
```

### 2. Create an environment and install dependencies

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows
# .venv\Scripts\activate

pip install -r requirements.txt
pip install jupyter ipykernel
```

### 3. Train the models

**Option A: script (fastest, no Jupyter needed)**

```bash
python train.py                      # 7-class: clean + 6 Trojans
python train.py --binary             # clean vs any Trojan
python train.py --epochs 60 --window 128 --stride 64 --trees 300
python train.py --out-dir my_run     # keep existing artifacts/ untouched
```

`--use-level` also feeds each window's mean level to RF and SVM. It exposes the session fingerprint described above, so leave it off for any result you intend to report.

**Option B: notebooks**

| Notebook | Purpose |
|---|---|
| [`trojan_training.ipynb`](trojan_training.ipynb) | Original pipeline with a live dashboard |
| [`trojan_training1.ipynb`](trojan_training1.ipynb) | Binary clean-vs-Trojan run plus the CNN v2 ensemble |
| [`trojan_training_results.ipynb`](trojan_training_results.ipynb) | Executed notebook with the live dashboard, confusion matrices and tables saved as output |

Open a notebook from the repo root (next to `datasets/`) and select **Run All**.

### Expected outputs

```text
artifacts/
├── metrics.json              # accuracy, F1, confusion matrix, per-class recall, FNR/FPR
├── trojan_models.pkl         # scaler, label encoder, RF, SVM, CNN weights
├── training_dashboard.png    # training summary figure
├── metrics_cnn_v2.json       # CNN v2 ensemble metrics (from trojan_training1.ipynb)
└── trojan_cnn_v2.pkl         # CNN v2 weights (from trojan_training1.ipynb)
```

## Hardware experiment

To reproduce the measurement pipeline you need a Digilent Basys3 FPGA, an INA219 module, an Arduino Uno or Nano, jumper wires and Xilinx Vivado.

### Sensor wiring

| INA219 | Connection |
|---|---|
| VCC | Arduino 5V |
| GND | Arduino GND |
| SDA | Arduino A4 |
| SCL | Arduino A5 |
| VIN+ | Positive supply input |
| VIN- | Basys3 positive power input |

Use a common ground for the supply, Basys3 and Arduino. Check the board power requirements and the sensor module ratings before wiring or powering the setup.

### Flash the Arduino logger

Open [`power_logging/ina219_stream.ino`](power_logging/ina219_stream.ino), install the Adafruit INA219 library and upload the sketch. It is configured for a 0.1 ohm shunt calibration, 400 kHz I2C, 500,000 baud serial and one sample every 2 ms.

### Record a power session

```bash
cd power_logging
pip install pyserial pandas numpy

# List available serial ports
python log_power_session.py --list

# Record a session (replace the port for your system)
python log_power_session.py --port /dev/ttyACM0 --output ../datasets/trojan_leak.csv --duration 40
```

On macOS the port usually looks like `/dev/tty.usbmodem...`; on Windows use a `COM` port. The logger validates incoming lines, rejects corrupted ones, refuses to overwrite an existing recording unless `--force` is given, and reports the measured sample rate.

Practical recording tips:

- Program the board with **one** design at a time and keep a written record of which bitstream produced which CSV.
- Set `SW[14] = 1` (continuous run) so encryptions run back to back with no idle gaps. This matters most for Burst.
- Set `SW[15] = 1` to use the `DEADBEEF` plaintext that arms the Leak and Burst triggers.
- Counter, Drain and Hamming arm after an encryption count, so let enough encryptions run before the window you care about.
- **Record every design in the same session**, with the same supply, cables and warm-up time, ideally several times each. See [Limitations](#limitations) for why.

For optional per-encryption trace segmentation (`segment_traces.py`) see [`power_logging/README.md`](power_logging/README.md).

## FPGA build and validation

The Verilog sources are in [`aes_128_verilog/`](aes_128_verilog/), with a detailed walkthrough in [`aes_128_verilog/README.md`](aes_128_verilog/README.md).

1. Create a Vivado RTL project for the Digilent Basys3 (part `xc7a35tcpg236-1`).
2. Add the shared modules `aes_sbox.v`, `key_expansion.v` and `aes_transforms.v`.
3. Add the AES implementations you need: the clean core and the Trojan variants.
4. Add `basys3_top_v2.v` and `basys3_constraints.xdc`; set `basys3_top_v2` as the top module and choose the design with its `VARIANT` parameter.
5. For the leak variant, connect its `leak_out` port as required (Pmod JA).
6. Run the behavioural testbenches `tb_aes_128.v` and `tb_new_trojans.v` and check the FIPS-197 vector.
7. Run synthesis and implementation, generate the bitstream and program the board.

The wrapper uses the fixed FIPS-197 AES-128 test vector:

- **Key:** `000102030405060708090a0b0c0d0e0f`
- **Plaintext:** `00112233445566778899aabbccddeeff`
- **Expected ciphertext:** `69c4e0d86a7b0430d8cdb78070b4c55a`

Board controls on `basys3_top_v2`:

| Control | Function |
|---|---|
| BTNU | Reset |
| BTNC | Single encryption start (ignored while `SW[14] = 1`) |
| `SW[3:0]` | Selects which ciphertext byte is shown on `LED[7:0]` |
| `SW[14]` | 1 = continuous run (back-to-back encryptions) |
| `SW[15]` | 0 = FIPS-197 plaintext, 1 = `DEADBEEF`-pattern plaintext |
| LED15 | Encryption done |
| Pmod JA `leak_out[7:0]` | Leak byte (leak variant); the `tap` bit on `leak_out[0]` for drain, burst and hamming |

## Repository structure

```text
HardwareTrojanML/
├── aes_128_verilog/
│   ├── aes_128.v
│   ├── aes_128_trojan_leak.v
│   ├── aes_128_trojan_counter.v
│   ├── aes_128_trojan_tiny.v
│   ├── aes_128_trojan_drain.v
│   ├── aes_128_trojan_burst.v
│   ├── aes_128_trojan_hamming.v
│   ├── aes_sbox.v
│   ├── key_expansion.v
│   ├── aes_transforms.v
│   ├── basys3_top.v
│   ├── basys3_top_v2.v
│   ├── basys3_constraints.xdc
│   ├── tb_aes_128.v
│   ├── tb_new_trojans.v
│   └── README.md
├── power_logging/
│   ├── ina219_stream.ino
│   ├── log_power_session.py
│   ├── segment_traces.py
│   └── README.md
├── datasets/
│   ├── clean_session2.csv
│   ├── trojan_leak.csv
│   ├── trojan_counter.csv
│   ├── trojan_tiny.csv
│   ├── trojan_drain.csv
│   ├── trojan_burst.csv
│   └── trojan_hamming.csv
├── dashboard/
│   ├── backend/              # FastAPI + PyTorch
│   ├── frontend/             # React + Vite
│   └── README.md
├── artifacts/
├── docs/
│   └── project_flowchart.png
├── train.py                          # script entry point (7-class or --binary)
├── trojan_training.ipynb             # original pipeline
├── trojan_training1.ipynb            # binary run + CNN v2
├── trojan_training_results.ipynb     # executed notebook with saved outputs
└── requirements.txt
```

## Limitations

This is an experimental prototype. The points below matter more than any single score.

1. **Recordings are separable by supply level alone.** Each design was captured at its own supply voltage and baseline current. A one-number, trace-free classifier reaches 100% on the 7-class test set ([evidence](#the-session-fingerprint-problem)). The models may be learning *which recording* a window came from as well as *which Trojan* it contains.
2. **One clean recording, from a different session than half the Trojans.** `clean_session2` (about 6.32 V) was recorded alongside burst, drain and hamming, not alongside leak, counter and tiny (about 6.6 V). Clean-vs-leak/counter/tiny is therefore not a like-for-like comparison.
3. **Binary mode is imbalanced 1 : 6.** A constant "Trojan" prediction scores 85.7%. Use balanced accuracy, clean recall and FPR, not accuracy alone.
4. **Very small test sets.** The 7-class test has 25 windows per class and the CNN v2 test has 12 clean windows. One window moves clean recall by 4 to 8 points, and there is a single chronological split with no confidence intervals.
5. **Acquisition bandwidth.** The INA219 samples at a nominal 500 Hz with about 0.1 mA resolution, against a 100 MHz FPGA clock. The traces capture low-frequency power behaviour, not individual AES rounds, so very small Trojans may be below the sensor floor.
6. **Seen-Trojan evaluation only.** Models are tested on Trojan types seen in training. Generalisation to unseen Trojans, other boards or power cycles is untested.
7. **False positives.** The best current clean-vs-Trojan model flags 15 of 25 clean windows. It is not suitable for operational use.

## Roadmap

- [x] Implement and verify the clean AES-128 core against FIPS-197.
- [x] Create six Trojan variants with distinct triggers and payloads (leak, counter, tiny, drain, burst, hamming).
- [x] Build the Basys3 wrapper (`basys3_top_v2`) that selects any design with one parameter.
- [x] Implement INA219 + Arduino power acquisition and CSV logging.
- [x] Record a labelled dataset across seven designs.
- [x] Train and evaluate RF, SVM and 1D-CNN in 7-class and binary modes.
- [x] Add a residual CNN v2 ensemble.
- [x] Add a live FastAPI + React dashboard.
- [ ] Record **all seven designs in the same session**, including a clean recording for every group.
- [ ] Collect repeated sessions per class, including power cycles and re-flashes.
- [ ] Split training and testing **by session** instead of by time.
- [ ] Report balanced accuracy, ROC-AUC and confidence intervals as the primary metrics.
- [ ] Evaluate leave-one-Trojan-out generalisation.
- [ ] Tune the SVM and explore signal features and PCA.
- [ ] Investigate higher-bandwidth acquisition.
- [ ] Add more Trojan trigger and payload variants.
- [ ] Benchmark against published work and prepare a research write-up.

## References and further reading

1. Zantout, *Hardware Trojan detection on FPGA AES via power traces* (UC Irvine thesis, 2018).
2. Puspa et al., *ML-based hardware Trojan detection* (arXiv, 2024).
3. John, Pitta, Dofe and Pandey (2025), work on Artix-7, AES-128 and ML using power traces.
4. [Trust-Hub hardware Trojan benchmarks](https://trust-hub.org/).

## Team

<div align="center">

**Team ECSc_14**
School of Electronics Engineering · KIIT Deemed to be University

Adyasha Mohanty · Ayush Anand · Ayushman Mahapatra · Bidisha Jana

**Supervisors**
Prof. Swati Swayamsiddha · Prof. Kananbala Ray

</div>

---

<div align="center">

### Hardware security deserves more than functional testing.

**Explore · Experiment · Detect**

[Repository](https://github.com/adyashaexe/HardwareTrojanML) · [Report an issue](https://github.com/adyashaexe/HardwareTrojanML/issues)

<sub>Built with Verilog, FPGA hardware, side-channel measurements and machine learning.</sub>

</div>