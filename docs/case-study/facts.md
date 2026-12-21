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

## 3. Numbers

Commands ran in Git Bash in the repo's folder on 2026-12-21, unless the line says otherwise. Data files were only read.

### The repo

| number | what it counts | proof (command or file) |
|---|---|---|
| **73** merged PRs | #1-#70, #79, #80, #81; first merged 2026-10-22 (#1), last 2026-12-21 (#81) | `gh pr list --state merged --limit 500 --json number --jq length` |
| 8 open PRs, 0 closed without merging | #71-#78. The work of #71, #72, #76, #77 and #78 reached `main` inside #79 ("Dec 17-18 in one"); #75 was replaced by #81; #73 and #74 are drafts | `gh pr list --state all --limit 500 --json number,state`; PR #79's title and body; PR #81's body |
| **709** commits on `main` | 617 without merges, 92 merges | `git rev-list --count main`; `--no-merges`; `--merges` |
| first commit **2026-10-20** | 469363e, "Add v1 gameplay auto-clipper with synthetic self-test" | `git log --reverse --format='%h %ad %s' --date=iso main` |
| last commit **2026-12-21** | f4b6126, the merge of PR #81 | `git log -1 main` |
| 50 days with a commit | out of the 63 days from Oct 20 to Dec 21 | `git log main --format=%ad --date=short \| sort -u \| wc -l` |
| **81** Python files, **66,346** lines | all tracked `.py` files; lines by `wc -l`, so blank and comment lines count | `git ls-files -- '*.py' \| wc -l`; the same list through `xargs cat \| wc -l` |
| of those: 39 files, 32,137 lines | the program (root `.py` files that are not tests, plus `testguard_site/sitecustomize.py`) | the same commands, leaving out `archive/`, `eval/` and the test files |
| 29 files, 28,680 lines | the tests (`*test.py`, `testkit.py`, `run_tests.py`) | the same commands |
| 9 files, 4,804 lines; 4 files, 725 lines | `archive/` (dead code kept, `docs/archive.md`); `eval/` | the same commands |
| largest files | `explainer.py` 4,412 lines, `banktest.py` 3,559, `launch.py` 3,348 | `git ls-files -- '*.py' \| xargs wc -l \| sort -rn` |

### Tests (from the notes and logs; not re-run for this file)

| number | what | proof |
|---|---|---|
| **942** checks, 25 suites, PASS | the last run in the build-day notes: `run_tests.py --quick`, Dec 21, 6.9 min | `docs/build-day-2026-12-21.md` line 134 |
| **1012** checks, 27 suites, PASS | the last full run: `run_tests.py --full --frozen`, Dec 19, at e7b5927, 12.7 min | `docs/build-day-2026-12-19.md` line 81; PR #80's body |
| 1012 | the sum of the 27 suites' listed check counts (each suite must run at least its number) | `run_tests.py` lines 63-91 (`SUITES`) |
| **929** checks, 25 suites, PASS | GitHub's `--ci` on `main` after PR #81 (f4b6126), 10.7 min, Windows runner | `gh run view 50775973916 --log` (line "TOTAL: 929 checks passed in 25 suites") |
| 522 checks in 75.5 min, then 536 in 8.2 min | the suites run one by one (Nov 23) vs the first `run_tests.py --full` (PR #31) | `docs/ENGINEERING_LOG.md` lines 1375-1376 |

The README's own test numbers (947 / 940 / 866) are older than these. (Proof: `README.md` lines 7-8 and 90-92.)

### The owner's footage and records (in `../gta`, outside the repo)

Read with small `json.load` scripts under `.venv`. `bank.py` was not run.

| number | what | proof |
|---|---|---|
| **145** files indexed | 141 GTA 6 (96 recordings in `input`, 45 saved clips in `marked`) and 4 GTA V test files; 15.33 hours in all; every one indexed by `qwen3-vl:4b-instruct` | `../gta/library/library.json` (`"updated": "2026-12-17T21:11:46"`): count of `videos` by `game`, folder and `model`, sum of `duration_s` |
| **1705** moments in the content bank | from 141 GTA 6 files (14.2 h recorded); status: 1583 new, 107 posted, 15 rendered, 0 rejected | `../gta/bank/content_bank.json` (`"built": "2026-12-17T21:38:47"`; the file was last written on Dec 21 by `bank.py posted`): `len(moments)`, `totals` |
| 1419 -> 1705 | moments before and after the Dec 17 build of 22 new files (2 h 12 min) | `docs/build-day-2026-12-17.md` line 154 |
| **33** topics in `posted_topics.json` | **31** with a posted day (2026-11-11 to 2026-12-21), 1 planned (2026-11-21), 1 with no day ("GTA 5 biker clip") | `posted_topics.json`: count of `topics` by `posted` / `planned` |
| 31 posted, by type | discovery 11, news 5, meme 4, crash 3, star rise 2, stunt 2, and 1 each of gta5 ride, heat-icons, aircraft taken, robbery | the same file, `type` of each posted topic |
| 26 posted Shorts with locked footage | Shorts that used the owner's own footage; 11 more are "rendered" (no lock) | `../gta/shorts/_used_footage.json`: `shorts` by `status` |
| **98** facts in `facts.json` | 50 confirmed (46 by the owner, 4 marked `checked_by: claude`), 19 reported, 29 unverified; 58 are about the owner's own footage | `facts.json`: count by `status`, `checked_by`, `kind` |

## 4. Safety and quality gates

A gate that says NOT READY stops a Short; a WARNING only prints. One line each: what it stops, and where.

| gate | what it stops | file (and line) |
|---|---|---|
| Owner-confirmed facts | A script line that states an unverified fact; a "reported" fact said in other words than its safe wording; a number no fact backs. Only the owner runs `facts.py confirm`. A time-sensitive fact goes stale after 3 days. | `facts.py:183-184` (unverified), `:189-194` (safe wording), `:36` (`STALE_DAYS = 3`), `:440` ("only the owner does this") |
| Approvals for cutscenes and maps | Footage the index calls "cutscene" or "phone", unless the script's `"approved"` list covers those seconds with the owner's words ("why"); the full-screen map only with `"map": true` as well. Menus and loading screens are never let through, and every other check still runs. | `make_short.py:22`, `:1044`, `:1084`, `:1153` (`approved_index`); `CLAUDE.md` step 3 |
| Footage locks | Footage that was posted or rejected, in any Short, ever again. Locks are matched by gameplay time across file names, so a saved clip of locked gameplay is locked too. Only posting locks; a render never does. | `make_short.py:1314`; `footage_short.py:413` (`write_used`), `:435` (`locked`); `saved_clips.py:322` (`lock_view`); `bank.py posted` |
| The test guard | Any test, or program a test starts, that tries to create, change, rename or delete anything under `../gta`, `../gta-backups` or the backup folder. Reading still works. One refused write fails the run. | `testguard.py:4`, `:30` (`PROTECTED`), `:416` (`sys.addaudithook`); `docs/test-guard.md`; PR #68 |
| The heavy-job lock | A second heavy job (render, voice, Whisper, vision model, test run) while one runs, on a 24 GB laptop. A second, short lock guards the owner's records while they are written. | `heavy.py:1-15` (why), `:174` (`acquire`), `:230` (`job`) |
| NOT READY flags | Posting a Short whose checks failed: the folder gets `NOT READY.txt` and `"ready": false`, and `bank.py posted` refuses it unless `--posted-anyway` (for one already on YouTube). | `make_short.py:2010` (`NOT_READY_FILE`); `bank.py:1726`, `:2098`; PR #64 |
| The safety question | Footage the vision model's notes say may never be shown (a child with guns, shooting, a body or blood; a body with blood); blood in the first 7 s; unchecked footage (no Ollama or a broken answer means NOT READY). | `safety.py:337` (`never_shown`), `:452` (`check_moment`); `prompts/safety_v3.txt`; `make_short.py:1381` |
| The Whisper swearing check | In an info Short, a swear word heard in the first 7 s fails it; a meme Short keeps the game's own swearing and flags it. Every game-audio shot is flagged "listen to it". | `speech.py:23` (`FIRST_S = 7.0`), `:115` (`swearing`); `make_short.py:1390-1391`; `README.md` lines 53-55 |
| The pacing check | A Short with more than 6 picture changes every 10 s, fewer than 4, or a picture held over 3 s: make_short's READY needs no pacing warning. (Dec 21: a render at 6.4 changes was NOT READY, so a shot was dropped.) | `explainer.py:276-282` (`MAX_CHANGES_PER_10_S = 6.0`, `MAX_GAP_S = 3.0`), `:4333`; `make_short.py:38`; `docs/build-day-2026-12-21.md` lines 51-52 |
| True peak | A render whose sound peaks over -1 dBTP: it is limited and measured again. | `safety.py:567` (`guard_true_peak`); `explainer.py:3956`; `meme_short.py:1473` |
| Damaged records | Any program going on with a damaged record file: it stops with an ERROR instead of reading it as empty. | `index.py:714` (`read_record`); `CLAUDE.md`, "Owner state"; PR #35 (item B1) |
| The opening warning (warn only) | Nothing: it prints a WARNING when the first picture cuts before 3.0 s. | `make_short.py:596` (`opening_cut_s`); `docs/series.md` section 8 |
