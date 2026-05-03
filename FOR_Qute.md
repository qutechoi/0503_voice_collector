# Voice Collector — Qute를 위한 풀이

> "사람들의 목소리를 모아두고, 필요할 때 그 목소리로 아무 텍스트나 읽게 하는 웹앱"
> 한 줄로 요약하면 이거예요. 이 문서는 그게 어떻게 굴러가는지, 왜 이렇게 만들었는지, 그리고 다음 프로젝트에 가져갈 만한 교훈이 뭔지를 풀어 씁니다.

---

## 1. 무엇을 만든 거예요?

브라우저로 열면 세 개의 탭이 보입니다.

1. **Collect (수집)** — 마이크 버튼을 누르고 3~10초 말하거나 오디오 파일을 업로드합니다. 이름과 받아쓰기(transcript)를 입력하면 서버가 그걸 음성 라이브러리에 저장해요.
2. **Library (보관함)** — 모은 목소리들이 카드 형태로 쭉 떠요. 각 카드에서 미리 듣거나 삭제할 수 있고, "Use ▶" 버튼을 누르면 그 목소리를 자동으로 다음 탭에 골라줘요.
3. **Speak (말하기)** — 목소리 하나를 고르고, 한국어든 영어든 어떤 텍스트나 입력하고 Generate를 누르면, **그 목소리로** 말한 음성이 만들어져서 재생됩니다.

내부에서 일어나는 일은 한 줄로 줄이면:
> "수집한 목소리 샘플을 *reference audio*로 두고, OmniVoice라는 zero-shot TTS 모델에게 '이 목소리로 이 텍스트를 말해줘' 라고 시킨다."

OmniVoice는 별도 학습(fine-tuning)이 필요 없어요. 3~10초짜리 샘플 하나만 있으면 그 사람의 음색을 흉내내는 게 가능합니다. 이게 zero-shot voice cloning의 마법이에요.

---

## 2. 기술 스택을 뜯어봅시다

### 백엔드: **FastAPI + uvicorn**
- Python으로 OmniVoice를 직접 호출해야 하니 Python 웹 프레임워크는 자연스러운 선택.
- FastAPI는 타입 힌트만으로 검증/문서화가 자동으로 되고, async 친화적이라 모델 추론을 backround로 돌리기도 편해요.
- `uvicorn[standard]`은 운영용 ASGI 서버. 프로덕션에서도 그대로 쓸 수 있는 수준이에요.

### TTS 엔진: **OmniVoice (k2-fsa)**
- Kaldi 만든 Daniel Povey 팀(k2-fsa)이 2026년 봄에 공개한 zero-shot TTS.
- 600개 이상 언어 지원, RTF 0.025 (실시간 대비 40배 빠름).
- 핵심 API는 단 한 줄: `model.generate(text=..., ref_audio=..., ref_text=...)`. 끝.
- 모델은 HuggingFace Hub에서 자동 다운로드 됨 (`k2-fsa/OmniVoice`).

### 프런트엔드: **순수 HTML/CSS/JS**
- 빌드 도구 없음, npm 없음, 프레임워크 없음. 단일 페이지의 작은 SPA.
- 왜? 이 앱은 화면 3개, 폼 2개, 목록 1개가 전부예요. React/Vue를 갖다 붙이면 빌드 환경이 코드보다 무거워집니다. 도구는 문제에 비례해서 골라야 해요.
- 음성 녹음은 브라우저 내장 **MediaRecorder API** + WebM/Opus 코덱.

### 오디오 변환: **ffmpeg**
- MediaRecorder가 뱉어내는 WebM은 OmniVoice가 직접 읽지 못해요. ffmpeg로 모노 24kHz WAV로 통일시켜서 저장합니다.
- 시스템에 이미 깔려 있는 ffmpeg를 subprocess로 호출. 추가 Python 의존성 없음.

### 의존성 관리: **uv**
- pip의 10~100배 빠른 차세대 패키지 매니저 (Astral 제작).
- `pyproject.toml` 하나로 끝. `uv venv`로 격리된 Python 3.11 환경 생성, `uv pip install`로 설치.

---

## 3. 코드베이스 한 바퀴 산책

```
0503_voice_collector/
├── pyproject.toml          # 의존성 + Python 버전 핀
├── README.md               # 실행 방법
├── FOR_Qute.md             # 이 문서
├── app/                    # 백엔드 (Python)
│   ├── main.py             # FastAPI 라우트
│   ├── tts.py              # OmniVoice 래퍼 (lazy load + thread safe)
│   └── storage.py          # 파일 시스템 기반 voice DB
├── static/                 # 프런트엔드 (빌드 없음)
│   ├── index.html
│   ├── style.css
│   └── app.js
└── data/                   # 런타임 생성됨
    ├── voices/<id>/sample.wav + meta.json
    └── outputs/<uuid>.wav
```

각 파일이 어떻게 손을 잡는지 그려보면:

```
브라우저(app.js)
    │ POST /api/voices  (audio + name + transcript)
    ▼
main.py (라우트)
    │
    ▼
storage.save_voice()
    │ ffmpeg로 WAV 변환
    │ data/voices/<id>/sample.wav 저장
    │ meta.json 기록
    ▼
voice_id 반환

────────────────

브라우저(app.js)
    │ POST /api/tts  ({ voice_id, text })
    ▼
main.py
    │ storage.get_voice()로 ref_audio 경로 찾기
    ▼
tts_service.generate()
    │ (최초 1회) OmniVoice 모델 로드
    │ model.generate(text=..., ref_audio=..., ref_text=...)
    │ data/outputs/<uuid>.wav로 저장
    ▼
{ url: "/api/outputs/<uuid>.wav" }
```

---

## 4. 왜 이렇게 만들었나 — 결정의 근거

### "데이터베이스 없음, 그냥 파일시스템"
SQLite든 PostgreSQL이든 끌어들일 이유가 없어요. 한 voice = 한 폴더 = `sample.wav` + `meta.json`. 이게 전부예요.
장점:
- 의존성 0
- `ls data/voices/` 한 번이면 디버깅 끝
- 백업이 `tar`로 끝남

YAGNI(You Aren't Gonna Need It) 원칙. 100명까지는 이걸로 차고 넘쳐요. 그 이상으로 커지면 그때 옮기면 돼요.

### "모델은 첫 호출 때만 로드한다 (lazy loading)"
서버 부팅에 2분이 걸리면 개발할 때 짜증나요. `tts.py`의 `TTSService.load()`는 첫 `/api/tts` 호출 시점에만 모델을 메모리에 올립니다. `/api/warmup` 엔드포인트로 백그라운드 워밍업도 가능.

```python
def generate(self, ...):
    if self._model is None:
        self.load()      # 여기서만 무거운 import + 다운로드
    ...
```

### "추론은 한 번에 하나씩"
딥러닝 모델은 동시에 두 명이 부르면 GPU 메모리가 폭발하기 쉬워요. `_infer_lock`으로 직렬화합니다. 큐가 길어지면 백그라운드 워커를 따로 두면 되지만, 일단은 락이면 충분.

### "MediaRecorder + WebM → ffmpeg → WAV"
브라우저에서 raw PCM을 뽑아 WAV를 직접 만드는 방법도 있어요(AudioWorklet 등). 그런데 그 코드가 100줄을 넘어갑니다. ffmpeg subprocess 한 번이면 끝나는 일을 굳이 클라이언트에 떠넘기지 마라 — 운영 환경에 이미 있는 도구를 활용해라. **"이미 있는 게 가장 좋은 도구다"** 라는 시니어 엔지니어의 격언.

### "장치(device) 자동 감지"
```python
def _pick_device():
    if torch.cuda.is_available(): return "cuda:0", "float16"
    if torch.backends.mps.is_available(): return "mps", "float32"
    return "cpu", "float32"
```
사용자가 어떤 머신에 깔든 알아서 굴러가요. MPS(Apple Silicon)는 fp16에 까칠하니 fp32로 안전하게.

### "lazy import — torch도, omnivoice도"
`tts.py`를 보세요. `import torch`, `from omnivoice import OmniVoice`가 **함수 안**에 있어요. 모듈 최상단이 아닙니다. 왜?
- 서버를 띄우는 데 필요 없는 무거운 import는 미루는 게 좋아요.
- 테스트할 때 OmniVoice를 stub으로 갈아끼우기 쉬워져요.
- import 에러가 모델 로드 시점에 나야 메시지가 명확해요.

---

## 5. 만들면서 마주친 함정들

### 함정 1: Python 3.14의 신선함
사용자 시스템에 Python 3.14가 깔려 있었어요. 그런데 PyTorch 2.8은 아직 3.14용 휠을 안 빌드합니다. → `pyproject.toml`에 `requires-python = ">=3.10,<3.13"`로 핀, `uv venv --python 3.11`로 안전한 버전 강제.
**교훈**: ML 라이브러리는 항상 가장 최신 Python보다 한두 단계 뒤처져 있어요. 새 Python이 나왔다고 바로 갈아타면 의존성 지옥.

### 함정 2: uv venv가 pip를 안 깔아 줌
`uv venv` 후 `.venv/bin/pip` 호출하니 "no such file or directory". uv는 자체 패키지 매니저(`uv pip`)를 쓰지, pip 자체를 venv에 안 깔아요. → `uv pip install ...`로 해결.
**교훈**: 새 도구를 쓸 땐 그 도구의 일관된 워크플로우를 따라야 해요. pip와 uv를 섞지 마세요.

### 함정 3: ASGI 라우트 순서
처음에 `app.mount("/", StaticFiles(...))`를 코드 상단에 두면 모든 요청이 정적 파일 서버로 가버려서 `/api/*`가 404가 나요. → mount는 라우트 등록의 **맨 마지막**.
**교훈**: ASGI/WSGI 라우트는 등록 순서가 매칭 우선순위예요. 와일드카드(`/`)는 항상 마지막.

### 함정 4: 파일 업로드 후 임시 파일 누수
`UploadFile`을 받아 `tempfile.NamedTemporaryFile`로 디스크에 쓰고 ffmpeg로 변환한 뒤, **그 임시 파일을 지우지 않으면** `/tmp`이 점점 차요. → `try/finally`로 `tmp_path.unlink(missing_ok=True)`.
**교훈**: 시스템 자원(파일, 소켓, 락)은 반드시 finally에서 정리. Python의 `with` 문도 좋지만 `delete=False`로 만든 임시 파일은 직접 지워야 해요.

### 함정 5: 첫 추론은 진짜 느립니다
OmniVoice 모델 다운로드 (수 GB) + GPU 로드까지 합치면 30~60초. 사용자가 그동안 "버그인가?" 의심하지 않게 프런트에서 명시적 메시지를 띄우고, `/api/status`를 4초마다 폴링해 상태 배지를 갱신해요.
**교훈**: 느린 동작은 숨기지 말고 **보여줘라**. 진행률, 단계 표시, 예상 시간. 사용자는 기다리는 것보단 모르는 것을 더 싫어해요.

---

## 6. 새로 쓴 기술 — 기억해 둘 만한 것들

### **MediaRecorder API**
브라우저가 마이크 입력을 직접 인코딩(WebM/Opus)해 주는 표준 API. 한때는 RecorderJS 같은 외부 라이브러리가 필요했는데 이제 30줄짜리 vanilla JS면 충분해요.

```js
const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
const recorder = new MediaRecorder(stream, { mimeType: "audio/webm;codecs=opus" });
recorder.ondataavailable = (e) => chunks.push(e.data);
recorder.onstop = () => { /* Blob 완성 */ };
recorder.start();
// ... recorder.stop();
```

### **uv (의존성 관리)**
설치도 빠르고 lockfile도 깔끔해요. 앞으로 새 Python 프로젝트는 default로 uv 추천. `requirements.txt`보단 `pyproject.toml` + `uv lock`.

### **Zero-shot voice cloning의 작동 원리 (직관)**
3초 샘플로 어떻게 그 사람 목소리가 나올까요? 핵심 아이디어는 이래요:
- 모델은 거대한 다국어 음성 코퍼스로 사전학습돼서 "음색의 임베딩 공간"을 학습한 상태.
- 추론 시 reference audio에서 음색 임베딩을 추출 → 그걸 디퓨전(diffusion) 디코더에 condition으로 넣음.
- 텍스트 → 음성 변환은 평소처럼 진행되지만, 출력의 음색이 임베딩 쪽으로 끌려가요.
- "스타일 transfer"의 음성판이라고 보면 됩니다. 학습할 필요가 없는 게 핵심.

---

## 7. 시니어 엔지니어처럼 생각하는 법 — 이 프로젝트에서

이 프로젝트가 작긴 해도 좋은 시니어 습관이 들어가 있어요:

### "가장 단순한 게 동작할 때까지는 단순함을 지킨다"
DB 없음. 큐 없음. 인증 없음. WebSocket 없음. **할 일이 정해진 다음에**, 진짜 그게 필요해질 때 추가하는 거예요. 처음부터 마이크로서비스 아키텍처로 시작하는 사람을 조심하세요.

### "경계에서만 검증한다"
`text: str = Field(min_length=1, max_length=2000)` — Pydantic이 외부 입력은 자동으로 막아줍니다. 내부 함수끼리 호출할 땐 굳이 또 검증 안 해요. **신뢰 경계**(trust boundary)를 명확히 그어 두면 코드가 가벼워져요.

### "에러는 빨리, 명확하게 터뜨린다"
`HTTPException(404, "voice not found")` — 침묵하지 마세요. try/except로 모든 걸 삼키면 디버깅 지옥이에요. 의미 있는 메시지와 함께 빠르게 실패하는 게 운영 친화적입니다.

### "타입 힌트는 문서다"
`def list_voices() -> list[Voice]:` — 함수 시그니처만 봐도 뭘 받고 뭘 돌려주는지 알아요. 주석 한 줄 안 써도 돼요. **타입이 곧 계약**이에요.

### "lazy하게, 게으르게"
필요할 때까지 무거운 작업 안 함. 모델 로드, 디렉터리 생성, import — 다 lazy. 부팅이 가벼우면 개발 사이클이 빨라져요.

### "도구를 갈아끼우기 쉽게 만든다"
`TTSService` 클래스 한 곳에만 OmniVoice 의존성이 있어요. 내일 더 좋은 모델이 나오면 이 파일 하나만 갈아 끼우면 돼요. **격리 = 미래의 자유**.

---

## 8. 다음에 더 해볼 만한 것들

지금은 MVP라 비어 있는 자리들이 있어요:

- **인증/멀티 유저** — 누구의 목소리인지 사용자별로 격리. 지금은 모두가 모든 voice를 봅니다.
- **WebSocket 스트리밍** — 긴 텍스트는 청크 단위로 스트림하면 첫 음성이 더 빨리 들려요.
- **품질 체크** — 업로드 시 SNR, 길이, clipping 검사해서 안 좋은 샘플은 reject.
- **다국어 transcript 자동 생성** — 빈 transcript면 Whisper로 자동. (OmniVoice가 이미 지원하지만 명시적으로 보여 주면 UX가 좋아져요.)
- **voice design 강화** — 지금은 텍스트 박스. "성별/나이/억양" 슬라이더 UI를 만들면 더 직관적.
- **outputs 자동 청소** — `data/outputs/`에 무한 누적되니 24시간 후 정리하는 cron.
- **음성 합성 비용/시간 표시** — 사용자가 자기가 얼마나 쓰는지 알게.

---

## 9. 한 문장으로 줄이면

> "도구를 작게 시작해서, 진짜 쓰이는 부분에만 무게를 더해라."

OmniVoice가 무거운 일을 다 하니까, 우리가 만든 건 **"그 무거운 일을 사람이 쉽게 쓸 수 있게 한 얇은 껍데기"** 뿐이에요. 좋은 시스템은 보통 이렇게 생겼어요. 핵심을 잘 고르고, 그걸 둘러싼 인터페이스는 단순하게.

즐겁게 써 주세요. 🎙️
