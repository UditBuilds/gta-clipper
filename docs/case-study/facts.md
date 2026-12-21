# gta-clipper: facts for a case study

Raw facts only, not the case study. Collected on 2026-12-21 from `main` at `f4b6126` (the merge of PR #81).

**How to read this file**

- Every fact names its proof: a file in this repo, a commit, a PR number, or the command that was run.
- Paths are relative to the repo's root. The owner's data folder sits beside the repo, so it is written `../gta/...`.
- "not found" means the repo, its PRs and its history don't show it. Nothing is rounded up.
- Numbers marked **owner, YouTube Studio** come from the owner's YouTube Studio. They are not in the repo and were not
  checked here.
- Who did what: the owner writes the briefs, makes the decisions, records the footage, confirms the facts and posts every
  Short. Claude Code writes the code. Gemini reviews pull requests read-only. The owner doesn't write code by hand
  (owner's statement; see part 5 for what the repo shows).

## 1. What it does

1. It turns the owner's own PS5 recordings of GTA 6 into YouTube Shorts: the files come off a USB stick, get indexed by a
   local vision model, and wait in a "content bank" of labelled moments. (Proof: `README.md` lines 3-6; `CLAUDE.md`,
   "Today's workflow", step 1; `import_ps5.py`; `bank.py`.)
2. Two kinds of Short come out: a meme Short cut around a moment the owner marked while playing, and an info Short from a
   script whose every fact the owner confirmed. Each is cut, voiced or given the game's own sound, captioned and checked.
   (Proof: `README.md` lines 41-51; `meme_short.py`; `make_short.py`; `CLAUDE.md`, steps 2-3.)
3. A Short that passes every check is marked READY and the owner watches it and uploads it by hand; nothing is uploaded
   automatically, and posting locks its footage so it is never used twice. (Proof: `README.md` line 8; `CLAUDE.md`, step 4;
   `bank.py posted`.)

## 2. The pipeline, stage by stage

Each stage was checked in the code (file:line). Everything runs on one Windows laptop; the only cloud model is Gemini,
which reads the scout's pages (stage 6).

| # | stage | file that does it | tool or model it uses | proof in the code |
|---|---|---|---|---|
| 1 | PS5 stick to laptop: each new file is sorted into recordings, saved clips, or "unsure" by its length | `import_ps5.py` | ffprobe (length and decode check) | `import_ps5.py:2` ("ffprobe only"), `:86-92` |
| 2 | A saved clip's origin: a cut of a recording, its own footage, or none, from the times in the file names | `saved_clips.py` | plain code | `CLAUDE.md` step 1; `saved_clips.py:322` (`lock_view`) |
| 3 | Index: a sheet of frames every 6 s, read by a local vision model, plus HUD pixel rules (wanted stars, minimap arrow) | `bank.py build` -> `index.py`, `clip.py` | Qwen3-VL `qwen3-vl:4b-instruct` through Ollama on `localhost:11434` | `index.py:68` (`MODEL`), `vlm.py:31` (`OLLAMA_URL`), `bank.py:85` (imports index); all 145 indexed files say `"model": "qwen3-vl:4b-instruct"` (command in part 3) |
| 4 | Safety notes: a second look at 4-frame sheets (phone, menus, cutscenes, blood, subtitles) | `safety.py` | the same Qwen3-VL model, prompt `prompts/safety_v3.txt` | `safety.py:39` (`PROMPT_VERSION`), `:204` (`model=index.MODEL`) |
| 5 | Content bank: every moment labelled, with its status (new, rendered, posted, rejected); an animal attack or an aircraft taken is a payoff only when two looks agree | `bank.py`, `payoffs.py` | plain code over stages 3-4 | `bank.py:55`, `:88` (imports payoffs); `README.md` lines 115-117 |
| 6 | Ideas: a day's footage made into pages of frames, words, labels and locks; Gemini reads them and writes `candidates.md` | `day_scan.py scout` -> `scout.py` | faster-whisper `small.en` for the words; Gemini (the `agy` command) reads | `scout.py:49`, `:268`; `docs/scout.md` lines 3-5, 42, 52-60 |
| 7 | Series tags: which series (tests, mystery, cars, npc) each moment could make | `bank.py tags` -> `series_tags.py` | plain code | `README.md` line 180; `docs/series-tags.md` |
| 8a | Meme Short: finds the marked moment, its punch (the biggest jump of sound and picture), cuts it with the game's own sound and one caption | `meme_short.py marked` (`meme_marked.py`) | ffmpeg; Qwen3-VL for the caption (prompt `meme_caption_v1`) | `meme_marked.py:58` (`CAPTION_PROMPT`), `:391` (`find_punch`); `README.md` lines 41-44 |
| 8b | Info Short: a script (written by Claude in chat) whose lines name confirmed facts; rendered with a voice, word captions, music and sound effects | `make_short.py` -> `explainer.py`; `facts.py` | Kokoro (`kokoro_onnx`, voice `am_puck`); ffmpeg with `h264_nvenc` when a 1-frame test encode works, else `libx264` | `explainer.py:1687` (`from kokoro_onnx import Kokoro`), `:70` (`am_puck`), `:3786-3789` (NVENC test, libx264 fallback); `CLAUDE.md` step 3 |
| 8c | Rockstar's own pictures for an info Short, picked by what they show | `tag_media.py`, `picker.py` | Qwen3-VL `qwen3-vl:8b-instruct` | `tag_media.py:65` |
| 9 | Checking a script's lines against the footage: one folder per cut with its frames, HUD, words and labels | `cut_pack.py` | ffmpeg; Whisper `small.en` words | `cut_pack.py:416`; `docs/cut-pack.md` |
| 10 | Gates on the finished Short: the safety question, what Whisper hears, true peak under -1 dBTP, pacing, footage locks | `make_short.py`, `safety.py`, `speech.py`, `explainer.py` | Qwen3-VL (Ollama), faster-whisper `small.en` on CPU (int8), ffmpeg loudness | `make_short.py:1390-1391` (`speech.swearing`), `speech.py:1-21`, `safety.py:567` (`guard_true_peak`), `explainer.py:3956`; part 4 lists each gate |
| 11 | The owner watches and uploads; posting locks the footage | `bank.py posted` | plain code | `CLAUDE.md` step 4; `footage_short.py:413` (`write_used`) |
| 12 | Nightly copy of the owner's records to OneDrive at 23:45, keeping 14 | `backup.py` | Windows Task Scheduler | `backup.py:5`, `:16`, `:21-23`; `CLAUDE.md`, "Owner state" |

- **ffmpeg itself:** each program's `main()` calls `fastff.use()`, which times the installed ffmpeg and a SHA-256-checked copy
  once a run and uses the faster. (Proof: `CLAUDE.md`, "Rules"; `fastff.py`.)
- **NVENC is not required:** the GPU encoder is used only when a 1-frame test encode works; otherwise the render falls back
  to the CPU encoder `libx264`. (Proof: `explainer.py:3786`; `clip.py:1031-1036`.)
- **Two Pythons:** `.venv` (Python 3.14, standard library only) and `.venv-tts` (Python 3.13: Kokoro, numpy,
  faster-whisper). No other pip packages. (Proof: `CLAUDE.md`, "Rules"; `requirements-explainer.txt`.)
