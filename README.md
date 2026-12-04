<div align="center">

# HardwareTrojanML

### The threat is hidden in the logic. The signal is hiding in the power.

**Machine-learning-assisted hardware Trojan detection through side-channel power analysis.**

<p>
  <img src="https://img.shields.io/badge/FPGA-Basys3%20%7C%20Artix--7-2563EB?style=for-the-badge&logo=xilinx&logoColor=white" alt="FPGA">
  <img src="https://img.shields.io/badge/ML-1D--CNN%20%7C%20RF%20%7C%20SVM-7C3AED?style=for-the-badge" alt="Machine learning">
</p>
<p>
  <img src="https://img.shields.io/badge/Verilog-HDL-1F6FEB?style=flat-square">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/PyTorch-1D--CNN-EE4C2C?style=flat-square&logo=pytorch&logoColor=white">
  <img src="https://img.shields.io/badge/scikit--learn-RF%20%7C%20SVM-F7931E?style=flat-square&logo=scikitlearn&logoColor=white">
  <img src="https://img.shields.io/badge/Arduino-INA219-00979D?style=flat-square&logo=arduino&logoColor=white">
</p>

[Pipeline](#-how-it-works) · [Results](#-results) · [Quick start](#-quick-start) · [Hardware](#-hardware-experiment) · [Limitations](#-limitations)

<br>
<img src="artifacts/training_dashboard.png" alt="Hardware Trojan ML training dashboard" width="95%">
<sub>Power traces in. Model predictions out. A practical hardware-security experiment.</sub>

</div>

---

## The idea

A **Hardware Trojan** is malicious circuitry inserted into an integrated circuit. It can remain dormant during normal operation and activate only when a rare trigger occurs. Once activated, it may leak sensitive information, manipulate computation, or disrupt a system.

That makes conventional functional testing difficult: a Trojan can be physically present without changing the outputs observed during ordinary test cases.

**HardwareTrojanML asks a different question: can the physical power signature reveal what functional testing misses?**

This project builds a clean AES-128 FPGA implementation, introduces six Trojan-infected variants, records their power behaviour on real hardware, and trains machine-learning models to tell a clean circuit from a Trojan-infected one.

- **Digital design:** AES-128 RTL and six Trojan insertions in Verilog.
- **Hardware measurement:** real power/current acquisition from a Basys3 FPGA.
- **Signal processing:** cleaning, windowing, and normalising measurement traces.
- **Machine learning:** Random Forest, RBF-SVM, and 1D convolutional neural networks (two architectures).

> **Objective:** investigate whether power side-channel measurements can help classify an FPGA design as Trojan-free or Trojan-infected.

## At a glance

| Component | Implementation |
|---|---|
| Target circuit | AES-128 encryption core |
| HDL | Verilog |
| FPGA | Digilent Basys3 · Xilinx Artix-7 `xc7a35tcpg236-1` |
| Power sensor | INA219 |
| Data acquisition | Arduino over serial |
| Sampling interval | 2 ms (nominal 500 samples/s) |
| Trojan variants | 6 (leak, counter, tiny, drain, burst, hamming) |
| Classification task | Binary: clean vs. Trojan-infected (6 variants pooled) |
| ML models | Random Forest, RBF-SVM, 1D-CNN (v1), residual 1D-CNN ensemble (v2) |
| ML framework | scikit-learn, PyTorch |

## How it works

<div align="center">
  <img src="docs/project_flowchart.png" alt="Workflow from Verilog design and FPGA measurement to machine-learning classification" width="72%">
</div>

| Stage | What happens |
|---|---|
| **01 · Design** | Create a clean AES-128 core and six Trojan-infected RTL variants. |
| **02 · Deploy** | Synthesize the selected design and program it onto the Basys3 FPGA. |
| **03 · Measure** | Read current, voltage, and power through the INA219 and Arduino serial bridge. |
| **04 · Prepare** | Reject corrupted measurements, form overlapping windows, and normalise the signals per window. |
| **05 · Learn** | Train Random Forest, SVM, and two 1D-CNN variants (a compact baseline and a residual/ensemble model). |
| **06 · Evaluate** | Compare model performance and inspect the confusion matrix and per-class recall. |

## The Trojan variants

The experiment compares one clean AES-128 implementation against six hardware modifications. Each Trojan has a different activation mechanism and payload; the first three were sized to be minimal, the last three were specifically engineered to produce a larger, more sensor-visible power signature.

| Design | Trigger | Payload | Extra HW |
|---|---|---|---|
| **Clean** | None | Standard AES-128 encryption | — |
| **Leak** | Plaintext matches `DEADBEEF` repeated across 128 bits | Exposes the first round-key byte through a spare `leak_out` port | 128-bit comparator + 8-bit reg |
| **Counter** | Hidden 8-bit counter reaches 128 encryptions, then repeats every 128 | Flips the ciphertext least-significant bit | 8-bit counter + comparator |
| **Tiny** | `plaintext[7:0] == 0x5A` | Flips one ciphertext bit (deliberately minimal footprint) | 8-bit comparator + XOR |
| **Drain** | Fires after the 16th encryption, then stays active | A 512-bit ring of flip-flops toggles every clock | 512 flip-flops |
| **Burst** | `plaintext[31:0] == DEADBEEF`, active only while an encryption is running | Eight 32-bit free-running counters increment while busy | 256 flip-flops |
| **Hamming** | Fires after the 32nd encryption, then stays active | Toggles a bank once per `1` bit in `key[7:0]` (its Hamming weight) | 64 flip-flops |

Leak, Counter, and Tiny stress-test detection against a tiny hardware footprint. Drain, Burst, and Hamming were added specifically because the INA219's ~500 Hz sampling made the first three Trojans' power signature hard to separate from noise; see [`aes_128_verilog/README.md`](aes_128_verilog/README.md) for the full design rationale and simulation verification against the clean baseline.

## Results

<div align="center">
  <img src="artifacts/training_dashboard.png" alt="Model training curves, confusion matrix and evaluation dashboard" width="100%">
</div>

### Model comparison (binary: clean vs. Trojan, held-out test windows)

| Model | Accuracy | Weighted F1 | Clean recall | Trojan recall |
|---|:---:|:---:|:---:|:---:|
| Random Forest · 300 trees | 85.1% | 0.788 | **0%** (0/25) | 99.3% |
| RBF-SVM (untuned, `C=1`) | 84.6% | 0.785 | **0%** (0/25) | 98.7% |
| 1D-CNN (v1) | 90.3% | 0.888 | 40% (10/25) | 98.7% |
| 1D-CNN v2 (residual, spectral features, 3-seed ensemble) | 86.9% | 0.818 | **8%** (1/12) | 100% |

> **Read this table carefully before quoting it.** Accuracy alone is misleading here: the test set is dominated by Trojan windows (one clean recording pooled against six Trojan recordings), so a model that always predicts "Trojan" scores 85%+ while detecting **zero** clean circuits. That is exactly what Random Forest and SVM are doing, despite `class_weight="balanced"`. CNN v1 is the only model that does any real clean-vs-Trojan separation, and even it misses the majority of clean windows. CNN v2's added complexity (residual blocks, spectral features, augmentation, ensembling) did not fix this and performs worse than CNN v1 on clean recall.
>
> **Root cause:** there is currently only one clean recording session versus six Trojan sessions, so the dataset is both imbalanced and the only way to add "clean" diversity is to record more clean sessions. See [Limitations](#-limitations) and [Roadmap](#-roadmap).

**These are experimental, in-progress results, not a claim of production-ready Trojan detection.**

## Machine-learning pipeline

The current training workflow is in [`trojan_training1.ipynb`](trojan_training1.ipynb) (binary clean-vs-Trojan framing, two CNN architectures). An earlier multi-class iteration is kept in [`trojan_training.ipynb`](trojan_training.ipynb) for reference.

| Step | Implementation |
|---|---|
| Label framing | Binary: `clean` vs. `trojan` (all six Trojan variants pooled). Toggle via `BINARY` in the config cell. |
| Outlier rejection | Remove samples where current, power, or bus voltage deviates by more than 5% from the recording median |
| Windowing (v1) | 128 samples per window, stride 64 (50% overlap) |
| Windowing (v2) | 256 samples per window, stride 64 train / 128 val-test |
| Input channels | `current_mA` and `power_mW` (v2 adds a first-difference channel and spectral band-energy features) |
| Split | Chronological 70 / 15 / 15 train-validation-test split per recording |
| Normalisation | Per-window z-score (deliberately **not** global/session-level — see note below); StandardScaler for RF/SVM |
| Random Forest | 300 trees, balanced class weights, incremental validation curve |
| SVM | RBF kernel, `C=1.0`, `gamma="scale"`, balanced class weights (untuned baseline) |
| 1D-CNN v1 | Conv(16, k=5) → Conv(32, k=5) → MaxPool → Conv(64, k=3), BatchNorm, ReLU, global average pooling, linear output, class-weighted loss |
| 1D-CNN v2 | Residual Conv1d stack, spectral + first-difference features, augmentation (gain/noise/shift), AdamW + one-cycle LR, label smoothing, 3-seed ensemble |
| Reproducibility | Global seed = 42 |

**Why per-window normalisation, deliberately:** an earlier investigation found that Leak/Counter/Tiny were recorded at a different supply voltage (~6.6 V) than the other sessions (~6.3 V) — a recording-session artifact, not a Trojan effect. A model given the raw signal level can partly learn "which session" instead of "which circuit." Per-window normalisation removes the absolute level before the model sees it, which avoids that shortcut at the cost of also suppressing genuine DC-level Trojan signatures (Drain, Hamming). The same reasoning is why CNN v2 keeps `V2_USE_AMPLITUDE = False` by default. Once multiple, time-interleaved sessions exist per class (see [Roadmap](#-roadmap)), level-based features can be safely reintroduced.

The notebook saves evaluation metrics, trained models, and the dashboard under `artifacts/`.

## Dataset

Seven raw INA219 recordings are included: one clean, one per Trojan variant.

| Recording | Label | Samples | Mean current | Median bus voltage | Duration |
|---|---|---:|---:|---:|---:|
| `clean_session2.csv` | clean | 11,127 | 125.2 mA | 6.316 V | ~22.5 s |
| `trojan_leak.csv` | trojan | 11,187 | 118.0 mA | 6.632 V | ~22.7 s |
| `trojan_counter.csv` | trojan | 11,161 | 118.8 mA | 6.596 V | ~22.7 s |
| `trojan_tiny.csv` | trojan | 11,284 | 119.3 mA | 6.568 V | ~22.8 s |
| `trojan_drain.csv` | trojan | 11,145 | 129.5 mA | 6.324 V | ~22.4 s |
| `trojan_burst.csv` | trojan | 11,130 | 125.3 mA | 6.356 V | ~22.4 s |
| `trojan_hamming.csv` | trojan | 11,189 | 125.6 mA | 6.336 V | ~22.5 s |

**CSV columns:** `pc_timestamp`, `arduino_micros`, `current_mA`, `busVoltage_V`, `power_mW`.

Each recording is approximately 22-23 seconds, one continuous session per class. The notebook derives the class label from the filename and removes a trailing `_session<N>` suffix. Note the voltage split visible above (Leak/Counter/Tiny ≈ 6.6 V vs. the rest ≈ 6.3 V) — this is the session artifact discussed in [Results](#-results) and [Limitations](#-limitations).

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

```bash
jupyter notebook trojan_training1.ipynb
```

Open the notebook and select **Run All**. It processes the included recordings, trains Random Forest, SVM, and both CNN variants, evaluates performance, and saves the generated artifacts.

### Expected outputs

```text
artifacts/
├── metrics.json              # Random Forest, SVM, CNN v1
├── metrics_cnn_v2.json       # CNN v2 ensemble
├── trojan_models.pkl         # used by dashboard/backend
├── trojan_cnn_v2.pkl
└── training_dashboard.png
```

## Hardware experiment

To reproduce the measurement pipeline, you will need a Digilent Basys3 FPGA, an INA219 module, an Arduino Uno/Nano, jumper wires, and Xilinx Vivado.

### Sensor wiring

| INA219 | Connection |
|---|---|
| VCC | Arduino 5V |
| GND | Arduino GND |
| SDA | Arduino A4 |
| SCL | Arduino A5 |
| VIN+ | Positive supply input |
| VIN− | Basys3 positive power input |

Use a common ground for the supply, Basys3, and Arduino. Check the board power requirements and the sensor module voltage/current ratings before wiring or powering the setup.

### Flash the Arduino logger

Open [`power_logging/ina219_stream.ino`](power_logging/ina219_stream.ino), install the Adafruit INA219 library, and upload the sketch.

The current sketch is configured for a 0.1 Ω shunt calibration, 400 kHz I²C, 500,000 baud serial, and one sample every 2 ms.

### Record a power session

```bash
cd power_logging
pip install pyserial pandas numpy

# List available serial ports
python log_power_session.py --list

# Record a session (replace the port for your system)
python log_power_session.py --port /dev/ttyACM0 --output ../datasets/clean_session3.csv --duration 40
```

On macOS, the serial port commonly appears as `/dev/tty.usbmodem...` or `/dev/tty.usbserial...`. On Windows, use the appropriate `COM` port.

The logger validates incoming measurements, rejects corrupted lines, avoids overwriting existing recordings unless `--force` is supplied, and reports the measured sample rate.

**When recording new sessions (see [Roadmap](#-roadmap)):** interleave clean and Trojan recordings in time rather than batching all of one class together, keep the same power source, cabling, and button-press pattern across sessions, and let the board run for a minute or two before logging starts so thermal drift settles beforehand rather than during the recording.

For optional per-encryption trace segmentation and its parameters, see [`power_logging/README.md`](power_logging/README.md).

## FPGA build and validation

The Verilog sources are in [`aes_128_verilog/`](aes_128_verilog/).

1. Create a Vivado RTL project for the Digilent Basys3 board (part `xc7a35tcpg236-1`).
2. Add shared AES modules: `aes_sbox.v`, `key_expansion.v`, and `aes_transforms.v`.
3. Add **one** AES implementation: the clean core or one Trojan variant.
4. Add `basys3_top_v2.v` and `basys3_constraints.xdc`; set `basys3_top_v2` as the top module and its `VARIANT` parameter to select clean or any of the six Trojans.
5. Run the behavioural testbenches `tb_aes_128.v` (clean core) and `tb_new_trojans.v` (Drain/Burst/Hamming) and check the FIPS-197 test vector.
6. Run synthesis and implementation, generate the bitstream, and program the board.

The board wrapper uses the fixed FIPS-197 AES-128 test vector:

- **Key:** `000102030405060708090a0b0c0d0e0f`
- **Plaintext:** `00112233445566778899aabbccddeeff`
- **Expected ciphertext:** `69c4e0d86a7b0430d8cdb78070b4c55a`

On the Basys3 wrapper, BTNU resets, BTNC starts encryption, LED15 indicates completion, and SW[3:0] selects the ciphertext byte displayed on LED[7:0].

Reprogram the same board for each design variant and keep a clear record of which bitstream produced each recording.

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
│   └── tb_new_trojans.v
├── power_logging/
│   ├── ina219_stream.ino
│   ├── log_power_session.py
│   ├── segment_traces.py
│   └── README.md
├── datasets/
├── artifacts/
├── dashboard/              # FastAPI backend + React frontend serving trojan_models.pkl
├── docs/
│   └── project_flowchart.png
├── trojan_training1.ipynb  # current pipeline
├── trojan_training.ipynb   # earlier multi-class iteration, kept for reference
└── requirements.txt
```

## Limitations

This is an experimental prototype. Several constraints matter when interpreting its performance:

- **Class imbalance from unequal session counts:** one clean recording versus six Trojan recordings means Random Forest and SVM currently achieve 0% recall on clean circuits while still reporting 85%+ accuracy. Accuracy alone is not a trustworthy metric here; see [Results](#-results).
- **Limited recording diversity:** each class is represented by one approximately 23-second session. Models may learn session-specific conditions as well as Trojan-related patterns.
- **A known voltage confound:** Leak, Counter, and Tiny were recorded at a different supply voltage (~6.6 V) than the other four sessions (~6.3 V). Per-window normalisation avoids leaking this directly into the models, but it also suppresses genuine DC-level Trojan signatures as a side effect.
- **Acquisition bandwidth:** the INA219 samples at a nominal 500 Hz, far below the FPGA's 100 MHz clock. The recorded traces capture low-frequency power behaviour, not individual AES rounds.
- **Small held-out test set:** evaluation uses well under 200 windows per model. A handful of predictions can noticeably change the reported metrics.
- **Seen-Trojan evaluation:** models are evaluated on Trojan types included in training. Generalisation to previously unseen Trojan designs remains untested.
- **Session-blind splitting:** train/val/test are currently split chronologically within each file, not by session. With only one session per class this is unavoidable, but it means the test split cannot yet prove cross-session generalisation.

## Roadmap

- [x] Implement and verify the clean AES-128 core against FIPS-197.
- [x] Create three Trojan variants with distinct triggers and payloads (Leak, Counter, Tiny).
- [x] Build the Basys3 FPGA wrapper and constraints.
- [x] Implement INA219 + Arduino power acquisition and CSV logging.
- [x] Record a labelled dataset across the first four classes.
- [x] Design, simulate, and verify three additional, more sensor-visible Trojan variants (Drain, Burst, Hamming).
- [x] Record real hardware power traces for all six Trojan variants.
- [x] Reframe the task as binary clean-vs-Trojan and train RF, SVM, CNN v1, and a residual CNN v2 ensemble.
- [ ] **Record several more clean sessions, interleaved in time with re-recorded Trojan sessions**, to fix both the class imbalance and the voltage confound.
- [ ] Split training and testing by acquisition session once multiple sessions per class exist.
- [ ] Re-evaluate with balanced accuracy / per-class recall as the headline metric, not plain accuracy.
- [ ] Evaluate leave-one-Trojan-out generalisation.
- [ ] Tune SVM and explore signal features / PCA.
- [ ] Investigate higher-bandwidth acquisition.
- [ ] Decide whether `dashboard/backend` should serve the v2 model, given it is not currently better than v1 on clean recall.
- [ ] Benchmark against published work and prepare a research write-up.

## References & further reading

1. Zantout, *Hardware Trojan detection on FPGA AES via power traces* (UC Irvine thesis, 2018).
2. Puspa et al., *ML-based hardware Trojan detection* (arXiv, 2024).
3. John, Pitta, Dofe & Pandey (2025), work on Artix-7, AES-128, and ML using power traces.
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

<sub>Built with Verilog, FPGA hardware, side-channel measurements, and machine learning.</sub>

</div>
