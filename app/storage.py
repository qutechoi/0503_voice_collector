"""Voice sample storage. One directory per voice with sample.wav + meta.json."""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import soundfile as sf

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VOICES_DIR = DATA_DIR / "voices"
OUTPUTS_DIR = DATA_DIR / "outputs"


@dataclass
class Voice:
    id: str
    name: str
    language: str
    transcript: str
    created_at: float
    duration_sec: float

    @property
    def sample_path(self) -> Path:
        return VOICES_DIR / self.id / "sample.wav"

    @property
    def meta_path(self) -> Path:
        return VOICES_DIR / self.id / "meta.json"


def _convert_to_wav(src: Path, dst: Path, target_sr: int = 24000) -> None:
    """Convert any audio to mono wav at target_sr using ffmpeg."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(src),
        "-ac", "1", "-ar", str(target_sr),
        "-c:a", "pcm_s16le",
        str(dst),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()}")


def _wav_duration(path: Path) -> float:
    info = sf.info(str(path))
    return float(info.frames) / float(info.samplerate)


def save_voice(
    upload_path: Path,
    name: str,
    language: str,
    transcript: str,
) -> Voice:
    vid = uuid.uuid4().hex[:12]
    voice_dir = VOICES_DIR / vid
    voice_dir.mkdir(parents=True, exist_ok=True)
    sample = voice_dir / "sample.wav"
    _convert_to_wav(upload_path, sample)
    voice = Voice(
        id=vid,
        name=name.strip() or "Untitled",
        language=language.strip() or "auto",
        transcript=transcript.strip(),
        created_at=time.time(),
        duration_sec=_wav_duration(sample),
    )
    (voice_dir / "meta.json").write_text(
        json.dumps(asdict(voice), ensure_ascii=False, indent=2)
    )
    return voice


def list_voices() -> list[Voice]:
    if not VOICES_DIR.exists():
        return []
    voices = []
    for d in sorted(VOICES_DIR.iterdir()):
        meta = d / "meta.json"
        if not meta.exists():
            continue
        try:
            data = json.loads(meta.read_text())
            voices.append(Voice(**data))
        except (json.JSONDecodeError, TypeError):
            continue
    voices.sort(key=lambda v: v.created_at, reverse=True)
    return voices


def get_voice(vid: str) -> Voice | None:
    meta = VOICES_DIR / vid / "meta.json"
    if not meta.exists():
        return None
    return Voice(**json.loads(meta.read_text()))


def delete_voice(vid: str) -> bool:
    voice_dir = VOICES_DIR / vid
    if not voice_dir.exists():
        return False
    shutil.rmtree(voice_dir)
    return True


def output_path(name: str) -> Path:
    return OUTPUTS_DIR / name
