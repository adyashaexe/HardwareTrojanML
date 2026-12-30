from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from . import core

app = FastAPI(title="HardwareTrojanML Telemetry API", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "classes": core.classes(),
        "sessions": core.list_sessions(),
        "cnn_threshold": core.tuned_threshold("cnn_1d", "default_0_50", default=0.5),
    }


@app.get("/api/results")
def get_results():
    return core.results()


@app.get("/api/loto")
def get_loto():
    return core.loto_summary()


@app.get("/api/threshold")
def get_threshold(t: float = Query(0.5, ge=0.05, le=0.95), split: str = Query("test")):
    return core.threshold_metrics(t, split=split)


@app.get("/api/roc")
def get_roc(split: str = Query("test")):
    return core.roc_curve_data(split=split)


@app.get("/api/ports")
def ports():
    return core.list_serial_ports()


@app.get("/api/datasets")
def datasets():
    return core.dataset_inventory()


@app.get("/api/trace/{session_name}")
def get_trace(
    session_name: str,
    segment: str = "test",
    limit: int = 512,
    normalize: bool = False,
):
    return core.trace_payload(session_name, segment=segment, limit=limit, normalize=normalize)
