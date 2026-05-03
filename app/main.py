"""Voice Collector FastAPI app."""
from __future__ import annotations

import tempfile
import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .storage import (
    OUTPUTS_DIR,
    VOICES_DIR,
    delete_voice,
    get_voice,
    list_voices,
    output_path,
    save_voice,
)
from .tts import tts_service

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

VOICES_DIR.mkdir(parents=True, exist_ok=True)
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Voice Collector")


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice_id: str | None = None
    instruct: str | None = None


@app.get("/api/status")
def status() -> dict:
    return {
        "status": tts_service.status,
        "device": tts_service.device,
        "dtype": tts_service.dtype,
        "error": tts_service.error,
        "model_id": tts_service.model_id,
        "voice_count": len(list_voices()),
    }


@app.post("/api/warmup")
def warmup(bg: BackgroundTasks) -> dict:
    if tts_service.status in ("ready", "loading"):
        return {"status": tts_service.status}
    bg.add_task(tts_service.load)
    return {"status": "loading"}


@app.get("/api/voices")
def voices() -> list[dict]:
    return [asdict(v) for v in list_voices()]


@app.post("/api/voices")
async def create_voice(
    audio: UploadFile,
    name: str = Form(...),
    language: str = Form("auto"),
    transcript: str = Form(""),
) -> dict:
    if not audio.filename:
        raise HTTPException(400, "audio file required")
    suffix = Path(audio.filename).suffix or ".bin"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await audio.read())
        tmp_path = Path(tmp.name)
    try:
        voice = save_voice(tmp_path, name=name, language=language, transcript=transcript)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc))
    finally:
        tmp_path.unlink(missing_ok=True)
    return asdict(voice)


@app.get("/api/voices/{vid}/sample")
def voice_sample(vid: str) -> FileResponse:
    voice = get_voice(vid)
    if voice is None:
        raise HTTPException(404, "voice not found")
    return FileResponse(voice.sample_path, media_type="audio/wav")


@app.delete("/api/voices/{vid}")
def remove_voice(vid: str) -> dict:
    if not delete_voice(vid):
        raise HTTPException(404, "voice not found")
    return {"deleted": vid}


@app.post("/api/tts")
def tts(req: TTSRequest) -> dict:
    ref_audio = None
    ref_text = None
    voice_name = None
    if req.voice_id:
        voice = get_voice(req.voice_id)
        if voice is None:
            raise HTTPException(404, "voice not found")
        ref_audio = voice.sample_path
        ref_text = voice.transcript or None
        voice_name = voice.name

    out_name = f"{uuid.uuid4().hex[:12]}.wav"
    out_file = output_path(out_name)
    try:
        tts_service.generate(
            text=req.text,
            ref_audio=ref_audio,
            ref_text=ref_text,
            instruct=req.instruct,
            out_path=out_file,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"tts failed: {type(exc).__name__}: {exc}")
    return {
        "output": out_name,
        "url": f"/api/outputs/{out_name}",
        "voice_id": req.voice_id,
        "voice_name": voice_name,
    }


@app.get("/api/outputs/{name}")
def output(name: str) -> FileResponse:
    # basic traversal guard
    if "/" in name or ".." in name:
        raise HTTPException(400, "invalid name")
    path = output_path(name)
    if not path.exists():
        raise HTTPException(404, "not found")
    return FileResponse(path, media_type="audio/wav")


# Serve the SPA last so /api/* takes precedence.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")


@app.exception_handler(404)
def not_found(_, exc):  # type: ignore[no-untyped-def]
    return JSONResponse({"detail": str(exc.detail) if hasattr(exc, "detail") else "not found"}, status_code=404)
