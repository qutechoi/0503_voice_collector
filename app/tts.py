"""OmniVoice TTS service. Loads the model once on first use, then reuses it."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf

SAMPLE_RATE = 24000
Status = Literal["idle", "loading", "ready", "error"]


def _pick_device() -> tuple[str, str]:
    import torch

    if torch.cuda.is_available():
        return "cuda:0", "float16"
    if torch.backends.mps.is_available():
        return "mps", "float32"  # mps is happier in fp32
    return "cpu", "float32"


class TTSService:
    def __init__(self, model_id: str = "k2-fsa/OmniVoice") -> None:
        self.model_id = model_id
        self._model = None
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self.status: Status = "idle"
        self.error: str | None = None
        self.device: str | None = None
        self.dtype: str | None = None

    def load(self) -> None:
        with self._lock:
            if self._model is not None or self.status == "loading":
                return
            self.status = "loading"
            self.error = None
        try:
            import torch
            from omnivoice import OmniVoice

            device, dtype = _pick_device()
            torch_dtype = getattr(torch, dtype)
            model = OmniVoice.from_pretrained(
                self.model_id, device_map=device, dtype=torch_dtype
            )
            with self._lock:
                self._model = model
                self.device = device
                self.dtype = dtype
                self.status = "ready"
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self.status = "error"
                self.error = f"{type(exc).__name__}: {exc}"
            raise

    def generate(
        self,
        text: str,
        ref_audio: Path | None,
        ref_text: str | None,
        instruct: str | None,
        out_path: Path,
    ) -> Path:
        if self._model is None:
            self.load()
        kwargs: dict = {"text": text}
        if ref_audio is not None:
            kwargs["ref_audio"] = str(ref_audio)
            if ref_text:
                kwargs["ref_text"] = ref_text
        if instruct:
            kwargs["instruct"] = instruct
        # OmniVoice generate is not necessarily thread-safe; serialize calls.
        with self._infer_lock:
            audio_list = self._model.generate(**kwargs)
        audio = audio_list[0] if isinstance(audio_list, (list, tuple)) else audio_list
        audio = np.asarray(audio, dtype=np.float32)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_path, audio, SAMPLE_RATE, subtype="PCM_16")
        return out_path


tts_service = TTSService()
