# HardwareTrojanML Dashboard

A small web dashboard for the HardwareTrojanML project. It replays recorded power sessions (or reads the
Arduino/INA219 live), classifies each 128-sample window with the trained 1D-CNN, and shows the
test-set results.

Place this folder at the root of the repo, next to `datasets/` and `artifacts/`:

```
HardwareTrojanML/
  datasets/  artifacts/  power_logging/  ...
  dashboard/            <- this folder
    backend/            FastAPI + PyTorch (preprocessing identical to trojan_training.ipynb)
      app/core.py       model loading, windowing, metrics
      app/main.py       REST + WebSocket endpoints
      requirements.txt
    frontend/           React + Vite
      src/App.jsx
      src/components/   LiveMonitor, Results, ConfusionMatrix, Trace
```

## Run

Backend (from `dashboard/backend`):

```
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Frontend (from `dashboard/frontend`, second terminal):

```
npm install
npm run dev
```

Open http://localhost:5173.

## Views

- **Live monitor:** replay a session (test, validation or train segment) or stream from a serial port.
  Shows current and power traces, CNN class probabilities, a clean or suspected-Trojan badge, and a
  flag threshold slider.
- **Model results:** four-class accuracy, weighted F1, confusion matrix and the binary
  clean-vs-Trojan FNR and FPR for the Random Forest, SVM and 1D-CNN, recomputed from the saved models.

## Notes

- Set `HTML_ROOT` to the repo path if the dashboard folder is not at `<repo>/dashboard`.
- Serial mode expects the sketch output `micros,current_mA,busVoltage_V,power_mW` at 500000 baud. It is
  untested without hardware.
- The pickle in `artifacts/` needs the same scikit-learn major version it was trained with.
- Replaying the **train** segment shows data the model has already seen, so use **test** for honest numbers.
- This is a research prototype, trained on one session per class. Do not present it as a deployable detector.
