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

### The channel (owner, YouTube Studio)

Each number below is **owner, YouTube Studio**: given by the owner, not in the repo, not checked here. The last column says
what the repo shows.

| number (owner, YouTube Studio) | what the repo shows |
|---|---|
| First Short posted Nov 7, 2026 | Not found. The earliest posted day in `posted_topics.json` is 2026-11-11 (3 news topics; three demo Shorts were made that day, commit 089a63e). The earliest in the lock record `../gta/shorts/_used_footage.json` is 2026-11-18. The "GTA 5 biker clip" topic has no posted day (`docs/fixes-2026-11-30.md` line 176). |
| 30 Shorts posted by Dec 21 | The two records together show more. Topics: 31 with a posted day. Locks: 26 posted. In the topics only: 6 (download on Tuesday, unlock time, regions, wanted stars, NZ Xbox trick, launch checklist), none with a lock entry. In the locks only: 1 ("highway drift into a wall", posted 2026-11-19), which no topic names. Together: 32 with a posted day, plus the undated GTA 5 biker clip. Why this differs from 30: not found. (Proof: `posted_topics.json` and `../gta/shorts/_used_footage.json`, each posted entry's name and day.) |
| 27 subscribers | Not found. |
| 77.1K views in the 28 days to Dec 16 | Not found. |
| Biggest Shorts: 20.7K, 12K, 9.9K and 9.4K views | The first three match the README's counts as of Nov 29: the overpass jump 20,720, the black SUV crash 12,016, the cops info Short 9,866 (`README.md` lines 86-87; `docs/meme-shorts.md` line 8 has the SUV at 11.9K). 9.4K: not found. |
| "Stayed to watch" 42.3 % to 83.1 %, average 63.4 % | 83.1 % (Part 1) and the 63.4 % channel average are in the repo (`docs/build-day-2026-12-19.md` line 8; `docs/build-day-2026-12-21.md` line 18). The repo's lowest is lower: "my flops 41 % and 48 %" (PR #30's body, Nov 22); 42.3 %: not found. |
| Viewers who stay watch 70-115 % of a Short | Not found. |
| Payoff-first openings 51-60 % | Matches: 51.0-59.8 % (phone 57.7 %, Part 3 51.0 %, security car 59.8 %) (`docs/build-day-2026-12-19.md` lines 8-10). |
| The showroom driving opening 64.6 % | The repo says **64.3 %** (`docs/build-day-2026-12-21.md` line 18). That Short opens on its payoff flash (the car driving out through the glass) joined to line 1's shot (`examples/series/2026-12-18-showroom-through-glass.json`). |
| The grinder + question opening, posted Dec 21, result pending | Matches: posted Dec 21 (`posted_topics.json`; commit fb4907c); its opening is in `docs/build-day-2026-12-21.md` lines 38-50. |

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
| The pacing check | A Short with more than 6 picture changes every 10 s, fewer than 4, or nothing changing on screen for over 3 s: every pacing warning is a NOT READY reason in make_short. (Dec 21: a render at 6.4 changes was NOT READY, so a shot was dropped.) A shot that stays up 2.5-3.0 s only warns. | `explainer.py:282` (`MAX_CHANGES_PER_10_S = 6.0`, `MAX_GAP_S = 3.0`), `:4322-4337` (`pacing_report`); `make_short.py:2237` (`not_ready += pacing["warnings"]`); `docs/build-day-2026-12-21.md` lines 51-52 |
| True peak | A render whose sound peaks over -1 dBTP: it is limited and measured again. | `safety.py:567` (`guard_true_peak`); `explainer.py:3956`; `meme_short.py:1473` |
| Damaged records | Any program going on with a damaged record file: it stops with an ERROR instead of reading it as empty. | `index.py:714` (`read_record`); `CLAUDE.md`, "Owner state"; PR #35 (item B1) |
| The opening warning (warn only) | Nothing: it prints a WARNING when the first picture cuts before 3.0 s. | `make_short.py:596` (`opening_cut_s`); `docs/series.md` section 8 |

## 5. How it was built: the AI-agent workflow

**Who writes the code**

- 613 of the 617 non-merge commits on `main` carry a Claude co-author line: Claude Opus 5.5 on 570 (Oct 20 to Dec 21),
  Claude Fable 5.2 on 26 (Nov 10-14), Claude Sonnet 5.5 on 17 (Nov 13-29). (Proof:
  `git log main --no-merges --format=%B | grep -iE '^Co-Authored-By: Claude' | sort | uniq -c`; the dates from
  `git log main --no-merges --grep="Co-Authored-By: Claude <model>"`.)
- The 4 without one: two "facts confirmed, Short posted" commits (1c8a02a, Dec 11; fd80d83, Dec 15), a "WIP" commit of
  Nov 16 (e70df72) and a README edit on GitHub (0ed4038, Oct 25). (Proof: the same `git log`, listing commits without the line.)
- "I don't write code by hand": the owner's statement. The trailers above support it; the repo can't prove it. The README
  says "Built with Claude Code. I designed the evals, rated every clip, marked the moments, confirmed every fact and made the
  decisions at each step." (Proof: `README.md` lines 196-197.)

**Briefs and build days**

- A build day starts from the owner's plan and runs unattended; the notes are written as it goes, "so a crash or a lost
  context loses nothing". (Proof: `docs/build-day-2026-12-17.md` lines 1-4; the first line of each build-day file says
  "unattended".)
- Where the work differs from the brief, the notes say so and why: for example "Changed from the brief, and why" (Dec 20)
  and "What the frames show, against the brief" (Dec 21). (Proof: `docs/build-day-2026-12-20.md` line 61;
  `docs/build-day-2026-12-21.md` line 101.)
- Each build day ends with the owner's own steps (what to watch, which facts to confirm, which approvals to give, in their
  words) and a list "What I am unsure about". (Proof: `docs/build-day-2026-12-19.md` lines 110-166;
  `docs/build-day-2026-12-21.md` lines 136-173.)
- Nothing real is approved by the agent: previews are `--review` renders with SIMULATED approvals; only the owner confirms
  facts and gives approvals. (Proof: `docs/build-day-2026-12-19.md` lines 3-5; `docs/build-day-2026-12-21.md` lines 3-7.)
- **Build-day notes: 6 files** for 5 build days (Dec 17, 18, 19, 20, 21; Dec 17 has a second file of research notes).
  (Proof: `ls docs/build-day-*.md`.) Before them, the record is `docs/ENGINEERING_LOG.md` (1,434 lines, the PR-by-PR diary
  to Dec 1) and day files such as `docs/review-day-2026-11-28.md` and `docs/night-2026-11-28.md`. (Proof: `wc -l`;
  `ls docs`.)
- Parallel work in git worktrees: four are checked out today beside the repo (`../gta-clipper-int`, `-one`, `-r3`,
  `-stories`). (Proof: `git worktree list`.)
- Claude Code commands for the owner: `.claude/commands/launch.md`, `new-short.md`, `batch-shorts.md`, `footage-short.md`.
  (Proof: `ls .claude/commands`.)

**Gemini's read-only reviews**

- The method: every finding is looked up in the code first; a check is written that fails on the old code; then the
  smallest fix. 21 commit subjects on `main` say "checks first" or that a check fails on the old code. (Proof:
  `docs/fixes-2026-11-30.md` line 3; `docs/build-day-2026-12-17.md` lines 74-90; commits ef02813 then c0a373c;
  `git log main --no-merges --format=%s | grep -ciE 'checks? first|failing checks first|fail on the code'`.)
- **Merged PRs that a review named as Gemini's changed: 7.**

  | PR | the review | proof |
  |---|---|---|
  | #45 | two read-only reviews of the PR: GR#1-#18 (the owner picked 12; 11 confirmed and fixed, GR#2 partly) and R2#1-#16 (14 picked, all confirmed) | `docs/fixes-2026-11-30.md`, `docs/fixes-2026-11-30b.md`; `docs/ENGINEERING_LOG.md` lines 1315-1340 |
  | #53 | "a read-only Gemini review" (review #1-#12) | PR #53's body; commits 1ba5f57, fc9e12b |
  | #60 | Gemini #1-#14 (locks by gameplay time, saved clips) | commits 652db0e, 9158144, fb04d42, ecc3c0a, 83c3f38, c4d51af |
  | #64 | it fixes "the records-and-locks group of the Dec 15 Gemini audit"; then "The review of this PR (Gemini, read-only): 12 findings, one commit each" | PR #64's body; `run_tests.py:121` |
  | #68 | "A read-only review (Gemini) found gaps in the guard" | `docs/test-guard.md` line 197; PR #68's body |
  | #69 | "The review of Dec 17 (Gemini, read-only)": findings #1-#13 and one more from its list, all confirmed | PR #69's body; `docs/build-day-2026-12-17.md` lines 72-101 |
  | #79 | Gemini's six findings on #69 and its six (a-f) on #71 | PR #79's body; commits ac667c4, 63b61ef, 43d999c, 1739382 |

- **Outside read-only reviews whose reviewer the repo doesn't name: 5 more merged PRs** (#30, #35, #37, #38, #43). #43's
  findings are numbered G#1-G#5, and `docs/ENGINEERING_LOG.md` line 1285 credits G#6-G#8 to "Gemini's whole-repo review of
  Nov 29", so #43 is likely Gemini's too; its own doc says only "A read-only review of origin/main (8547a92)". (Proof:
  PR #30's body, "Step 0: the outside review's claims"; PR #35's title; PR #37's body ("G37"); PR #38's body ("G38");
  `docs/fixes-2026-11-29.md` line 3.) PR #5 checked "an outside reviewer's eight claims" (Oct 23). (Proof: PR #5's body.)
- Gemini also has a second job: it reads the scout's pages and writes the Short ideas (`candidates.md`); that is not a
  review. (Proof: `docs/scout.md` lines 3-5, 52-60; PR #67.)
- **"In a separate clone": partly found.** `../gta-clipper-review` is a clone of its own (its `.git` is a folder, not a
  worktree link), on commit fab35c5 of Dec 18. That proves a separate clone exists, not that Gemini runs there: that part
  is the owner's statement, not found in the repo. (Proof: `git -C ../gta-clipper-review rev-parse --git-dir` gives `.git`;
  `git worktree list` doesn't list it.)

## 6. Timeline

Dates are merge dates from `gh pr list --state merged` unless a commit is named.

| date | milestone | proof |
|---|---|---|
| 2026-10-20 | First commit: an automatic clipper for **GTA V** gameplay, with a synthetic self-test | commit 469363e |
| 2026-10-22 to 10-24 | GTA V clipper measured: answer keys and the owner's ratings (#1, #3), then a one-time held-out test, planned before the held-out videos were opened (#8): the vision-model veto changed nothing on held-out, so it stays off | PRs #1, #3, #8; `eval/HELDOUT_PLAN.md`; `README.md` lines 61-73 |
| 2026-11-04 | GTA V clipper versions end at v10 (HUD profiles, `calibrate.py`) | PRs #10, #11 |
| 2026-11-07 | First narrated "explainer" Short renderer (`explainer.py`) | PR #14 |
| 2026-11-13 to 11-17 | Topic to Short with a facts file (`make_short.py`, #19); the footage indexer (#21); `/launch`, fully automatic Shorts from launch-night gameplay (#25) | PRs #19, #21, #25 |
| 2026-11-19 / 11-20 | **The GTA 6 switch:** launch night. `/launch` made 1 Short instead of 3, and it was raw gameplay; the GTA 6 HUD got its own profile, calibrated on the owner's footage | `docs/ENGINEERING_LOG.md` lines 872-876; PR #27 (Nov 20). The first posted Shorts made from the owner's own GTA 6 gameplay are dated 2026-11-19 in `../gta/shorts/_used_footage.json` (the earlier GTA 6 topics, Nov 11-17, are news Shorts with no lock entry) |
| 2026-11-28 / 11-29 | **Human in the loop:** the owner marks moments while playing (meme Shorts, #39) and confirms facts; the automatic finders only suggest (`day_scan.py`, #40). Dead code archived, README made a case study (#44) | PRs #39, #40, #44; `README.md` lines 106-109 |
| 2026-12-01 to 12-08 | **Build freeze**: a clean-up PR before it (#47: approvals, shorter info Shorts, nightly backup); the owner ended it on Dec 8 (#53). `/launch` stays frozen | PRs #47, #53; `CLAUDE.md`, "Build freeze" |
| 2026-12-10 | GTA 6's HUD changed (a bigger minimap from Dec 5): a second layout, `gta6_bigmap` | PR #55; `CLAUDE.md`, "Rules" |
| 2026-12-15 / 12-16 | **The accident:** a deliberately broken check ran `bank.py build` with its default folders and re-indexed the owner's real library (5 files, review pages, 180 frame pictures). Next day: the test guard | `docs/test-guard.md` lines 3-5; PR #68 (merged Dec 16, ba363f8) |
| 2026-12-16 to 12-18 | Series templates, game-audio shots, map approvals and an opening report (#69); Gemini's reviews of #69 and #71 fixed; Dec 17-18 work merged in one (#79) | PRs #69, #79; `docs/build-day-2026-12-17.md`, `docs/build-day-2026-12-18.md` |
| 2026-12-19 | **Retention-driven:** the payoff flash at 0:00 becomes opt-in (`"open_on": "payoff"`), and a WARNING when the first picture cuts before 3 s, after the owner's "stayed to watch" numbers | PR #80; `docs/build-day-2026-12-19.md` lines 8-10, 47-62 |
| 2026-12-20 / 12-21 | Two container-car Shorts opening on a 3 s drive (#81); then the owner's opening rule (frame 1 shows what line 1 talks about, just before the outcome, line 1 a question, no top banner): the Penumbra Short re-cut to open on the grinder and posted Dec 21 | PR #81; `docs/build-day-2026-12-20.md`; `docs/build-day-2026-12-21.md` lines 9-24; commit fb4907c |

## 7. Decisions and mistakes

**1. The vision-model veto: a negative result, kept (Oct 24).**
- What happened: the held-out test was planned before its two videos were opened. On held-out, the frozen config made
  exactly the same clips as no model, for 69.4 s of model time. A code rule written after the model's 3 dev mistakes turned
  2 right calls into wrong ones on held-out.
- What changed: the veto is off by default; the held-out videos count as dev data now, so a new claim needs new footage.
- Proof: PR #8; `eval/HELDOUT_PLAN.md`; `README.md` lines 61-73 and 113-114. Its own limit: 14 rated clips from 2 videos
  (`README.md` lines 141-142).

**2. Fully automatic Shorts did not work; a human in the loop did (Nov 19-28).**
- What happened: on launch night `/launch` made 1 Short instead of 3, and it was raw gameplay. The narrated Shorts that
  followed got 203-1,241 views. An automatic finder picked a "funny" moment for the swearing in its dialogue: "The AI
  couldn't judge funny."
- What changed: the owner marks moments while playing and confirms every fact; the finders only suggest; `/launch` is
  frozen (kept and tested, never run).
- Proof: `docs/ENGINEERING_LOG.md` lines 872-876; `README.md` lines 86-88 and 100-109; PRs #39, #40; `CLAUDE.md`, "Build
  freeze".

**3. A slow ffmpeg start, found by measuring (Nov 23 to Dec 1).**
- What happened: the installed ffmpeg took 1.9 s to start, every time; Windows held the new process before ffmpeg ran,
  "most likely the virus scanner" (never proven which program). The suites run one by one took 75.5 min for 522 checks.
- What changed: a byte-identical, SHA-256-checked copy starts in 0.03 s; the README says the full test run went from 75.5 min
  to about 8 min, with more checks. On Dec 1 the slow start moved to the copy, so every run now times both once and uses the
  faster.
- Proof: `README.md` lines 122-127; `docs/ENGINEERING_LOG.md` line 1375; `fastff.py`; PR #32 (commit 445692a); PR #47
  (commit 032570d).

**4. The Dec 15 re-index accident led to the test guard (Dec 15-16).**
- What happened: a deliberately broken check ran `bank.py build` with its default folders, and a real re-index changed the
  owner's library: 5 files, review pages and 180 frame pictures.
- What changed: that check got stand-ins; then `testguard.py` refuses every test write under the owner's folders, and one
  refused write fails the run. A Gemini review of the guard found gaps, and was itself partly wrong once ("the flags in #8
  are 0, not None"). The guard's known gaps are written down.
- Proof: `docs/test-guard.md` lines 3-5 and 197; PR #68's body; `CLAUDE.md`, "Tests" ("Known gaps").

**5. Openings: payoff first, then an unbroken drive, then the step before the reveal (Nov 30 to Dec 21).**
- Nov 29-30: Gemini's whole-repo review of Nov 29 said every Short wastes its first 2-4 s. Checked on the posted files: the
  info Shorts showed their result 23.8-30.4 s in. Change (Nov 30, PR #45, merged Dec 1): open on 2 s of the payoff, the hook
  spoken over it. (Proof: `docs/payoff-first.md` lines 1 and 7-12; PR #45.)
- Dec 19: the owner's "stayed to watch" numbers for 10 Shorts: with the payoff flash 51.0-59.8 %; the three best (83.1 %,
  73.6 %, 71.5 %) open on one unbroken 3 s shot from behind a moving car in daylight, before the result. "A strong hint, not
  proof." Change: the flash only on request (`"open_on": "payoff"`) and a 3 s opening warning. (Proof:
  `docs/build-day-2026-12-19.md` lines 8-10; `docs/series.md` lines 220-224; PR #80.)
- Dec 20: both container-car drafts open on a 3 s drive from behind the car. (Proof: `docs/build-day-2026-12-20.md`
  lines 12-13; PR #81.)
- Dec 21: the showroom Short (posted Dec 19; it opens on its payoff, the car driving out through the glass, joined to line
  1's shot) kept 64.3 % against a channel average of 63.4 %, "so that opening was not proven". Change: the owner's rule
  (frame 1 shows what line 1 talks about; bright and moving just before the outcome; line 1 doesn't give the ending away; no
  top banner). The Penumbra Short now opens on the grinder cutting the lock, under the question "What's locked inside this
  shipping container in GTA 6?", and was posted Dec 21. Its result: pending (owner). (Proof:
  `docs/build-day-2026-12-21.md` lines 9-24, 40-42, 57; `examples/series/2026-12-18-showroom-through-glass.json`
  (`"open_on": "payoff"`); commit fb4907c.)

**6. The top banner, added then dropped (Dec 8 to Dec 21).**
- What happened: a title banner of up to 5 words for 0-8 s was built for "4 Things I TESTED in GTA 6 Part 2", because "it
  works in the first 2-3 s, where the swipe is decided"; after the first render the owner asked for it bigger (size 64 to 120).
- What changed: from Dec 18 the Shorts use "Part 1's look": no top banner. On Dec 21 "No top banner" became part of the
  owner's opening rule.
- Proof: `docs/post-freeze-plan-2026-12-07.md` line 347; PR #53; commit 5676967; `docs/build-day-2026-12-18.md` line 22;
  `docs/build-day-2026-12-21.md` line 14. The banner Short's own retention: not found in the repo.

**7. Not every review finding is taken (Nov 30).**
- What happened: Gemini's read-only review of PR #45 said "not safe to merge". Of the 12 findings the owner picked, 11 were
  confirmed and fixed. GR#2's proposed fix would have brought back the morning's G#6 bug (a mark cut from the night before).
- What changed: GR#2 was taken only partly (a date on the line itself pins the day), and the owner decides.
- Proof: `docs/ENGINEERING_LOG.md` lines 1317-1320; `docs/fixes-2026-11-30.md` lines 22-28.

**8. False cutscenes from a misread HUD icon (Nov 24).**
- What happened: the index calls a stretch a cutscene when the minimap's player arrow isn't seen for 1.5 s. GTA 6 draws
  that icon two ways, and the reader knew only one, so real gameplay was labelled "cutscene".
- What changed: the reader learned the second look (PR #36): 34 of the 35 stretches whose minimap is on screen were fixed.
  Not fixed: the grey icon under water (26.5 s still called a cutscene). GTA 6's bigger minimap from Dec 5 needed a second
  layout (PR #55).
- Proof: `docs/false-cutscenes-pr36.md` lines 3-8 and 103-107; PR #36's body; PR #55; `CLAUDE.md`, "Rules".

## 8. Honest limits

**Still manual** (each step is the owner's)

- Playing and recording on the PS5, copying to a USB stick, and running the import. (Proof: `CLAUDE.md` step 1.)
- Marking the moments for meme Shorts (a PS5 saved clip, or a line in `marks.txt`). (Proof: `CLAUDE.md` step 2;
  `README.md` line 143: "Meme Shorts are only as good as my marks.")
- Info Short scripts are written by Claude in chat; the owner confirms each fact and gives each cutscene or map approval in
  their own words. (Proof: `CLAUDE.md` step 3.)
- Watching every Short, uploading it by hand and running `bank.py posted`. Nothing uploads automatically. (Proof:
  `CLAUDE.md` step 4; `README.md` line 8.)
- Listening: Whisper misses much game speech and can miss mumbled swearing, so every game-audio shot still says "listen to
  it". (Proof: `CLAUDE.md` step 3; `README.md` lines 144-145.)
- Picking ideas: the scout prepares pages and Gemini writes candidates; the owner chooses. (Proof: `docs/scout.md`.)

**What didn't work**

- Fully automatic Shorts (`/launch`): 1 Short of raw gameplay on launch night, then flat narrated Shorts (203-1,241 views);
  frozen since Dec 1. (Proof: `docs/ENGINEERING_LOG.md` line 874; `README.md` lines 86-88, 100-105; `CLAUDE.md`.)
- The vision-model veto on GTA V: no gain on held-out. (Proof: `README.md` lines 61-73.)
- Payoff-flash openings kept 51.0-59.8 % of viewers, below the drive openings' 71.5-83.1 %; the showroom opening (64.3 %)
  was "not proven". (Proof: `docs/build-day-2026-12-19.md` line 8-10; `docs/build-day-2026-12-21.md` lines 16-19.)
- The top banner was dropped (part 7, item 6).
- On Dec 17 no NPC compilation could be made: no 4 clear reactions on one theme in footage a Short may use. (Proof:
  `docs/build-day-2026-12-17.md` lines 125-126.)
- "Memes bring almost no subscribers": owner's statement; not found in the repo.

**What isn't proven**

- The evidence is small: the GTA V held-out test is 14 rated clips from 2 videos, the GTA 6 mini-eval is in-sample, and
  there is no held-out GTA 6 test. (Proof: `README.md` lines 141-142.)
- The retention pattern behind the openings is 10 Shorts: "a strong hint, not proof". (Proof:
  `docs/build-day-2026-12-19.md` line 8; PR #80's body.)
- The grinder opening's result is pending (owner). Shorts B and C of Dec 21 are unposted drafts. (Proof:
  `docs/build-day-2026-12-21.md` lines 66-130.)
- The slow ffmpeg start's cause: "most likely the virus scanner", never proven. (Proof: `README.md` lines 124-125.)
- The vision model misreads (a fall counts as a "stunt"; unsure labels are left out rather than fixed). (Proof:
  `README.md` lines 144-145.)
- The test guard stops accidents, not everything; its known gaps are listed. (Proof: `CLAUDE.md`, "Tests";
  `docs/test-guard.md` section 6.)
- Who confirms a fact: the code checks a fact's status, not who set it. 4 facts say `"status": "confirmed"` with
  `"checked_by": "claude"` (public news facts), while `facts.json`'s own rule says only the owner gives a fact as confirmed.
  Two (`wanted-six-stars`, `wanted-witness-or-alarm`) were set to confirmed by Claude "under the owner's brief of 2026-11-13";
  its commit says "The owner can accept or downgrade each one." The other two (`storage-212-gb`, `preload-no-early-play`)
  were the owner's confirmed facts on Nov 12 and were re-checked by Claude on Nov 17. (Proof: `facts.py:183-194`;
  `facts.json`, its `about` list; commits 79e2972 and 201d4f1; `git show 7c0204c:facts.json`.)
- The README's test counts (947 / 940 / 866) are older than the last runs (942 quick on Dec 21, 1012 full on Dec 19, 929 on
  GitHub). (Proof: `README.md` lines 7-8 and 90-92; part 3.)

**Scope and money**

- Built for one Windows laptop: Windows paths, Ollama for the index and the safety question, an NVIDIA GPU used when there
  is one; the recordings are not in the repo. (Proof: `README.md` lines 146-147.)
- The program is 38 Python files at the repo's root plus `testguard_site/sitecustomize.py` (32,137 lines in all), and
  `launch.py` alone is 3,348 lines. (Proof: part 3.)
- The channel earns nothing yet: owner's statement; not found in the repo.
- 27 subscribers: owner, YouTube Studio; not found in the repo.
