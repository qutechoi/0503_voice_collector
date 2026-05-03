# Voice Collector

A web app to **collect voices** and have any of them **read any text** — in 600+ languages — using zero-shot voice cloning via [OmniVoice](https://github.com/k2-fsa/OmniVoice).

Record 3–10 seconds of someone speaking, save it as a named voice, then type any text in any language and hear it spoken in that voice. No fine-tuning, no training — the cloning happens at inference time.

---

## Features

- **Browser recording** — capture voices directly with the mic (MediaRecorder API), or upload an existing clip.
- **Voice library** — browse, preview, and delete saved voices. One-click "Use" to load a voice into the synthesizer.
- **Multilingual TTS** — type in Korean, English, Chinese, Japanese, … (600+ languages supported by OmniVoice).
- **Voice design mode** — describe a voice with attributes (`female, low pitch, british accent`) when you don't have a reference clip.
- **Auto device selection** — uses CUDA / Apple Silicon MPS / CPU automatically.
- **Lazy model loading** — server boots in <1s; the heavy model loads on first generation (or via `/api/warmup`).
- **No build step** — vanilla HTML/CSS/JS frontend, single Python backend file. The whole app fits in a few hundred lines.

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI + uvicorn | Type-checked routes, async, OpenAPI for free |
| TTS | OmniVoice (k2-fsa) | 600+ languages, RTF ~0.025, zero-shot cloning |
| Audio normalization | ffmpeg (subprocess) | Already on most systems, handles any input format |
| Storage | Filesystem (one folder per voice) | YAGNI — no DB needed at this scale |
| Frontend | Vanilla HTML/CSS/JS | No build, no npm, ships in seconds |
| Dependency mgmt | uv | 10–100× faster than pip, lockfile included |

---

## Quickstart

Requires Python 3.10–3.12, `ffmpeg` on PATH, and ideally a GPU (Apple Silicon or NVIDIA).

```bash
# Clone
git clone https://github.com/qutechoi/0503_voice_collector.git
cd 0503_voice_collector

# Create env + install
uv venv --python 3.11
uv pip install -e .

# Install PyTorch for your platform
# Apple Silicon / CPU:
uv pip install torch==2.8.0 torchaudio==2.8.0
# NVIDIA GPU (replace cu128 with your CUDA version):
# uv pip install torch==2.8.0+cu128 torchaudio==2.8.0+cu128 --index-url https://download.pytorch.org/whl/cu128

# Run
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000>.

> The first TTS request downloads the OmniVoice weights (a few GB) and warms up the model — expect 30–60 seconds. Subsequent generations take a second or two on GPU.

---

## How to use

The UI has three tabs:

1. **Collect** — Click "Record" and speak for 3–10 seconds (or upload a clip). Give it a name. Optionally type the exact transcript — it improves cloning quality. Leave the transcript blank to let Whisper auto-transcribe.
2. **Library** — Lists every saved voice with playback. "Use ▶" jumps to the Speak tab with the voice preselected.
3. **Speak** — Pick a voice (or leave it on "Auto voice"), type any text, hit Generate. The clip plays inline and is saved under `data/outputs/`.

For voice design (no reference clip), expand the "Voice design" section in the Speak tab and describe the voice — e.g. `male, elderly, american accent`. Voice design works best in English/Chinese (training data); other languages may be unstable.

---

## API

The full HTTP API is OpenAPI-documented at `/docs` once the server is running.

| Method | Path | Purpose |
|---|---|---|
| `GET`    | `/api/status`              | Model load state, device, dtype |
| `POST`   | `/api/warmup`              | Trigger model load in the background |
| `GET`    | `/api/voices`              | List saved voices |
| `POST`   | `/api/voices`              | Upload a voice (multipart: `audio`, `name`, `language`, `transcript`) |
| `GET`    | `/api/voices/{id}/sample`  | Download the sample WAV |
| `DELETE` | `/api/voices/{id}`         | Remove a voice |
| `POST`   | `/api/tts`                 | JSON `{ text, voice_id?, instruct? }` → `{ url }` |
| `GET`    | `/api/outputs/{name}`      | Download a generated clip |

---

## Project layout

```
.
├── app/
│   ├── main.py        # FastAPI routes
│   ├── tts.py         # OmniVoice wrapper (lazy load, device pick, inference lock)
│   └── storage.py     # Filesystem voice DB + ffmpeg normalization
├── static/
│   ├── index.html     # 3-tab UI
│   ├── style.css
│   └── app.js         # Recorder, library, TTS calls
├── data/              # Created at runtime (gitignored)
│   ├── voices/<id>/   # sample.wav + meta.json per voice
│   └── outputs/       # generated clips
├── pyproject.toml
├── README.md
└── FOR_Qute.md        # In-depth Korean walkthrough of the design
```

---

## Limitations and notes

- First generation is slow because the model has to download and load. Use `POST /api/warmup` to start it in the background.
- Inference is serialized via a lock — fine for a personal/team tool, not built for high concurrency. For multi-user load, run multiple workers behind a queue.
- Cross-lingual cloning may carry an accent from the reference language. Use a same-language sample for the cleanest result.
- No authentication. Anyone who can reach the port can see and use every voice. Put it behind a reverse proxy with auth, or wrap it in your own gateway, before exposing publicly.
- Voice design (attribute-driven generation) was trained on Chinese + English; other languages may sound off.

---

## Misuse warning

Voice cloning can be misused for impersonation, fraud, or harassment. **Only clone voices you have explicit consent to use.** This project is intended for personal use, accessibility, content production with permitted speakers, and research. Comply with applicable laws and the OmniVoice [disclaimer](https://github.com/k2-fsa/OmniVoice#disclaimer).

---

## Credits

- [OmniVoice](https://github.com/k2-fsa/OmniVoice) — the TTS model that does all the heavy lifting (Apache 2.0, by the k2-fsa team).
- [FastAPI](https://fastapi.tiangolo.com/) and [uv](https://github.com/astral-sh/uv) for a lean Python stack.

## License

MIT for this wrapper code. The OmniVoice model itself is Apache 2.0 — see its repo for details.
