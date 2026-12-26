# Setup and commands

gta-clipper was built for one Windows laptop and its owner. You can read everything and run the tests anywhere on Windows. Making a Short also needs your own
recordings, in the folders below.

## What it needs

| Part | Needed for |
|---|---|
| Windows 11, Python 3.14 and Python 3.13 | everything |
| ffmpeg 9.0 on the PATH | everything that touches video |
| [Ollama](https://ollama.com) with `qwen3-vl:4b-instruct` | the index and the safety question |
| Kokoro voice files | the voice |
| faster-whisper `small.en` (downloads itself, 464 MB) | hearing speech |
| Antigravity CLI (`agy`) with a Gemini plan | only `watch.py` |
| An NVIDIA GPU | optional. Without one, ffmpeg encodes on the CPU |

There are two Python environments because the voice library does not support Python 3.14 yet.

## Set it up

Run these in Windows PowerShell, in the repo folder.

```powershell
py -3.14 -m venv .venv                                                          # standard library only
py -3.13 -m venv .venv-tts                                                      # voice, speech, numpy
.\.venv-tts\Scripts\python.exe -m pip install -r requirements-explainer.txt

mkdir C:\AI\gta\models\kokoro
$base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
curl.exe -L -o C:\AI\gta\models\kokoro\kokoro-v1.0.onnx "$base/kokoro-v1.0.onnx"
curl.exe -L -o C:\AI\gta\models\kokoro\voices-v1.0.bin "$base/voices-v1.0.bin"

ollama pull qwen3-vl:4b-instruct
```

## Run the tests

```powershell
.\.venv\Scripts\python.exe run_tests.py --ci       # what GitHub runs: no GPU, voice, Ollama or footage needed
.\.venv\Scripts\python.exe run_tests.py --quick    # while working on the laptop
.\.venv\Scripts\python.exe run_tests.py --full     # every check, with real renders
.\.venv\Scripts\python.exe eval\gta6_mini_eval.py --part b    # a small evaluation that needs no footage
```

## Make Shorts

```powershell
# 1. Bring in footage and label it
.\.venv\Scripts\python.exe import_ps5.py --dry-run             # says what it would copy
.\.venv\Scripts\python.exe import_ps5.py                       # copies new files from the USB stick
.\.venv\Scripts\python.exe bank.py build                       # indexes and labels what is new (needs Ollama)

# 2. Find an idea
.\.venv\Scripts\python.exe watch.py --dry-run                  # which clips the agent would watch
.\.venv\Scripts\python.exe watch.py                            # writes ideas.html

# 3. Make it
.\.venv-tts\Scripts\python.exe make_short.py script.json --check               # checks only, renders nothing
.\.venv-tts\Scripts\python.exe make_short.py script.json --preview FOLDER      # a draft that cannot be posted
.\.venv\Scripts\python.exe facts.py confirm FACT-ID                            # only the owner does this
.\.venv-tts\Scripts\python.exe make_short.py script.json                       # the real render
.\.venv-tts\Scripts\python.exe meme_short.py marked                            # or: Shorts from saved moments

# 4. After posting it by hand
.\.venv\Scripts\python.exe bank.py posted FOLDER --name "what it was"          # locks its footage
```

Example scripts are in [`examples/`](../examples). They name recordings that are not in the repo, so on another computer they are for reading.

## Guides for each tool

- [series.md](series.md): writing a script for an info Short, and every setting
- [meme-shorts.md](meme-shorts.md): saving moments on the PS5 and making meme Shorts
- [watch.md](watch.md): the agent that watches clips
- [scout.md](scout.md): turning a day of footage into pages
- [cut-pack.md](cut-pack.md): checking one cut against the footage
- [check.md](check.md) and [light-check.md](light-check.md): previews and checks without a render
- [DETAILS.md](DETAILS.md): every flag of the October clipper, `clip.py`
