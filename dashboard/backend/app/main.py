import asyncio
import json
import threading
from collections import deque

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import core

app = FastAPI(title="HardwareTrojanML Dashboard API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def decision(probs, names, threshold):
    """Binary screen: flag a window when total Trojan probability exceeds the threshold."""
    p_trojan = 1.0 - float(probs[names.index("clean")])
    return {"p_trojan": p_trojan, "flag": p_trojan >= threshold, "top": names[int(np.argmax(probs))]}


@app.get("/api/health")
def health():
    return {"ok": True, "classes": core.classes(), "sessions": core.list_sessions()}


@app.get("/api/results")
def get_results():
    return core.results()


@app.get("/api/ports")
def ports():
    try:
        from serial.tools import list_ports
        return [p.device for p in list_ports.comports()]
    except Exception:
        return []


async def stream(ws, source, threshold):
    """source yields (current, power) samples; push batches of STRIDE samples plus a prediction."""
    names, buf, batch = core.classes(), deque(maxlen=core.WINDOW), []
    async for sample in source:
        buf.append(sample)
        batch.append(sample)
        if len(batch) == core.STRIDE:
            msg = {"samples": batch}
            if len(buf) == core.WINDOW:
                probs = core.predict_proba(np.array([list(buf)]))[0]
                msg["probs"] = dict(zip(names, map(float, probs)))
                msg["decision"] = decision(probs, names, threshold)
            await ws.send_text(json.dumps(msg))
            batch = []


@app.websocket("/ws/replay")
async def ws_replay(ws: WebSocket, session: str, segment: str = "test", speed: float = 1.0,
                    threshold: float = 0.5):
    await ws.accept()
    if session not in core.list_sessions():
        await ws.close(code=4404)
        return

    async def source():
        for row in core.load_session(session, segment):
            yield [float(row[0]), float(row[1])]
            await asyncio.sleep(0.002 / max(speed, 0.1))

    try:
        await stream(ws, source(), threshold)
        await ws.send_text(json.dumps({"done": True}))
    except WebSocketDisconnect:
        pass


@app.websocket("/ws/serial")
async def ws_serial(ws: WebSocket, port: str, baud: int = 500000, threshold: float = 0.5):
    """Live mode. Line format from ina219_stream.ino: micros,current_mA,busVoltage_V,power_mW."""
    await ws.accept()
    import serial
    try:
        ser = serial.Serial(port, baud, timeout=1)
    except Exception as e:
        await ws.send_text(json.dumps({"error": f"cannot open {port}: {e}"}))
        await ws.close()
        return
    ref = None

    async def source():
        nonlocal ref
        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, ser.readline)
            parts = line.decode(errors="ignore").strip().split(",")
            try:
                _, cur, volt, pwr = (float(p) for p in parts)
            except ValueError:
                continue  # header or corrupted line
            if ref is None:
                ref = [cur, pwr, volt]
            # same 5% outlier rule as training, against the first reading as a rough median
            if abs(cur - ref[0]) > 0.05 * ref[0] or abs(pwr - ref[1]) > 0.05 * ref[1] or abs(volt - ref[2]) > 0.05 * ref[2]:
                continue
            yield [cur, pwr]

    try:
        await stream(ws, source(), threshold)
    except WebSocketDisconnect:
        pass
    finally:
        ser.close()
