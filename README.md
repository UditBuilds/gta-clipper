# gta-clipper

- **What it does today:** it turns my own PS5 recordings of GTA 6 into YouTube Shorts. I mark the funny moments while I
  play, or confirm the facts a Short may state. The pipeline finds the footage, cuts it, captions it and checks it.
- **How:** everything runs locally on one Windows laptop: ffmpeg, a local vision model (Qwen3-VL through Ollama),
  faster-whisper and the Kokoro voice, and many plain code rules that decide what may ship.
- **Checked:** 947 automated checks, 940 of them in the laptop's full test run (7 more check only the frozen /launch),
  and GitHub runs 866 of them on every pull request. Nothing is uploaded automatically: I watch every Short and upload it myself.

## How it works

Two live pipelines share the same footage index and the same gates. /launch, the fully automatic version, is frozen
(kept and tested, no longer developed; see [How it got here](#how-it-got-here)).

```mermaid
flowchart LR
    rec["PS5 recording<br/>GTA 6, VP9 .webm"]
    hud["clip.py<br/>HUD pixel rules: wanted stars, minimap arrow<br/>audio + picture action score"]
    idx["index.py<br/>Qwen3-VL index: a sheet every 6 s"]
    saf["safety.py<br/>Qwen3-VL safety notes: phone, menus,<br/>cutscenes, blood, subtitles"]
    asr["speech.py<br/>faster-whisper: what is said"]
    bank["bank.py<br/>content bank: every moment,<br/>labelled, with its status"]
    marks["I mark moments while I play<br/>PS5 saved clips or marks.txt"]
    facts["facts.json<br/>only facts I confirmed"]
    meme["(a) meme Short<br/>meme_short.py marked"]
    info["(b) info Short<br/>make_short.py"]
    gates{"gates, all in code<br/>safety: never shown, no blood in the first 7 s<br/>first second: it moves or speaks<br/>loudness: true peak under -1 dBTP<br/>footage locks: posted is never reused"}
    review["review page:<br/>I watch it"]
    yt["YouTube<br/>uploaded by me"]
    rec --> hud & idx & saf & asr
    hud & idx & saf --> bank
    marks --> meme
    facts --> info
    bank --> meme
    idx --> info
    meme & info --> gates
    saf & asr --> gates
    gates -- READY --> review --> yt
```

- **(a) Meme Short** (`meme_short.py marked`): I save the moment on the PS5 or type its clock time in `marks.txt`. The
  pipeline finds it in the recording, finds the punch (the biggest jump of sound and picture), cuts it to 7-12 s (a gag)
  or 15-24 s (dialogue) with the game's own sound, writes one caption from what the vision model sees (never from swear
  words) and renders it.
- **(b) Info Short** (`make_short.py`): a script where every line names the `facts.json` facts it states; only facts I
  confirmed may be stated, and a fact that can change goes stale after 3 days. The pictures are Rockstar's, picked by what
  they show, or my own footage at named seconds, checked against the index like any other footage. Kokoro reads it,
  with word captions. When the script marks the shot of the result (`"payoff": true`), the Short opens on 2 s of it at
  0:00, with the hook spoken over it ([docs/payoff-first.md](docs/payoff-first.md)). A script can start from a series's
  settings (`"series": "npc"`), let the game's own sound play while the voice waits, and show the game's map where I approved
  it ([docs/series.md](docs/series.md)).
- **The gates** stop a Short; they don't just warn. A child together with guns, a body or blood, or a body together
  with blood, is never shown (`safety.never_shown`). There is no blood in the first 7 s. faster-whisper listens to the
  finished Short: in an info Short, swearing in the first 7 s fails it; a meme Short keeps the game's own swearing and
  flags it. A meme Short must move or speak in its first second (measured on the cut), and /launch's Shorts must also
  show the hook's subject at 0:00 and say its first words as written. Every render's true peak stays under -1 dBTP.
  Footage I posted or rejected is locked for good, and a damaged record file stops every program.

## Results

**1. The GTA V clipper's held-out test (Oct 2026): the vision model added nothing, so it stays off.** I wrote the plan,
including the rule that picks the final config, before the two held-out videos were opened
([eval/HELDOUT_PLAN.md](eval/HELDOUT_PLAN.md)). Each config then ran once.

| Postable@5 (out of 10) | dev: test1 + test2 | held-out: heldout1 + heldout2 |
|---|---|---|
| no vision model | 8 | 5 |
| the frozen vision-model config (4b + star rule) | 8 | 5 |
| 4b + stars, the one config worse than none | 8 | 4 |

On held-out, the frozen config made exactly the same clips as no model at all, for 69.4 s of model time. A code rule I
wrote after seeing the model's 3 dev mistakes fixed those, and on held-out it turned 2 right calls into wrong ones. This
is weak evidence: 14 rated clips from 2 videos. Details in [eval/BASELINE.md, v8](eval/BASELINE.md#v8-the-one-time-held-out-test-2026-10-24).

**2. A GTA 6 mini-eval (Nov 29): two small dev-set regression checks, not held-out.**
[eval/GTA6_MINI_EVAL.md](eval/GTA6_MINI_EVAL.md) has the method; one command reproduces it.

- *The wanted-star reader against GTA 6's red security-camera icon.* On 27 real frames from 9 recordings, counted by eye,
  the icon read as a star on 8 of 12 frames before a pixel rule was added, and on 0 of 12 after. Real stars were right on
  15 of 15 both ways. The rule's threshold was set on these frames, so "after" is in-sample.
- *payoffs.py against sentences a reviewer wrote to break it.* The first version scored 100 % on the lines it was
  written with. On the review's 30 break sentences its "animal attack" test had 29 % precision and 50 % recall ("nearly
  attacked" and a billboard counted; "gets bit by a dog" didn't). Today's scores 100 %, because those sentences are now
  its tests.

**3. The channel, as of Nov 29, 2026:** the overpass jump 20,720 views, the black SUV crash 12,016, and the cops info Short
9,866. These are three posted Shorts, not a controlled test. The narrated Shorts that followed got 203-1,241 views,
which is why the pipeline changed (below).

**4. Tests:** 940 checks in the full run (about 12 min on the laptop; 947 with `--frozen`, which adds the suite that
checks only the frozen /launch), 877 in the quick run, and 866 on GitHub's
Windows machines for every pull request. Before the ffmpeg fix below, 522 checks took 75.5 min.

## How it got here

1. **An automatic clipper for GTA V (Oct 2026).** `clip.py` reads the HUD from pixels (no minimap means a menu or a
   cutscene; wanted stars add to the score) and scores loudness and picture change. I measured it with answer keys and
   my own blind ratings, then ran the held-out test above. *What failed:* the vision-model veto. It called clips with 27.5
   s or more of wanted stars "boring", and on held-out it changed nothing.
2. **The AI picks the moments and writes narrated Shorts (/launch, Nov 2026).** For GTA 6's launch, `launch.py` indexed
   every recording, mined the moments, picked 3, and had Claude write narrated scripts under truth rules: every line
   cites evidence that is on screen while it is spoken, or a confirmed fact. It went through four render engines in its
   first week; engine v4 (payoff first, shots as spans of the recording, nothing shown twice) is the one that stayed. *What
   failed:* the Shorts that did well were physics chaos with a quick payoff, and the narrated ones went flat. When an
   automatic finder picked a "funny" moment, it chose it for the swearing in its dialogue. The AI couldn't judge funny.
3. **Human in the loop (Nov 28).** Now I mark the moments while I play, and I confirm the facts. The pipeline only edits
   and checks, and the automatic finders only suggest (`day_scan.py` puts a day's candidates on one page for me).
   /launch is frozen, not deleted: engine v4 still renders and is tested. Engines v1-v3, the old hook burner and the
   October review pages were archived on Nov 29 ([docs/archive.md](docs/archive.md)).

## Engineering highlights

- **A pre-registered held-out test, and a negative result I kept.** The vision-model veto is off by default because
  the test said it added nothing. Since then those videos count as dev data, and a new claim needs new footage.
- **Pixels where pixels are reliable, the model where they aren't, and code that makes them agree.** Wanted stars are
  read per slot by colour and shape, not by the model; the model says what is happening. An animal attack or an aircraft
  taken counts as a payoff only when two separate looks at the same seconds agree (`payoffs.py`).
- **Claims and safety are code, not prompts.** `truth.py` refuses a line that names something no evidence shows, and
  `facts.py` refuses a fact I haven't confirmed. `safety.py` and `speech.py` are the gates above. When a review found that
  `never_shown` ignored the safety notes on recordings with no index, the fix came with a check that failed on the old
  code ([docs/fixes-2026-11-29.md](docs/fixes-2026-11-29.md)).
- **Windows problems, found by measuring.**
  - *ffmpeg's start.* The installed ffmpeg.exe took 1.9 s to start, every time, even for `-version`. Windows held the new
    process for 1.88 s before ffmpeg ran, most likely the virus scanner reading the 211 MB file at each start (the repo
    never proved which program it was). A byte-identical copy in another folder, checked by SHA-256 at every start (`fastff.py`), starts in
    0.03 s. The full test run went from 75.5 min to about 8 min, with more checks. On Dec 1 the slow start moved to the
    copy (1.9 s, the installed one 0.03 s), so now each run times both once and uses the faster, and says which.
  - *Memory.* Launch night's prepare was stopped twice for low memory on the 24 GB laptop. `heavy.py` now lets one
    heavy job run at a time (renders, the voice, Whisper, the vision model), takes over a lock whose process is gone,
    and prints the free memory at every start.
  - *PS5 colours.* PS5 VP9 recordings say "limited range" in the container and "full range" in the VP9 header, and
    ffmpeg follows the header, so pictures came out washed out. A bitstream filter rewrites the header
    (`clip.RANGE_FIX_ARGS`), and a check renders made-up twin files with and without it to show the difference.
- **Tests that can't pass by accident.** A check must return a real True or False (`testkit.verdict`), and the runner
  fails a suite that prints no result, runs fewer checks than listed, or isn't listed at all.
- **Tests that can't touch my real footage or records.** `testguard.py` refuses their writes there while
  tests run ([docs/test-guard.md](docs/test-guard.md) says how, and what it can't see).

## Honest limitations

- The evidence is small. The GTA V held-out test is 14 rated clips from 2 videos. The GTA 6 mini-eval is in-sample.
  There is no held-out GTA 6 test yet.
- The pipeline can't tell what is funny. Meme Shorts are only as good as my marks.
- The vision model misreads: a person falling counts as a "stunt" (no question asks about falls), and unsure labels are
  kept out rather than fixed. Whisper can miss mumbled swearing, so every Short still says "listen once".
- It is built for one laptop: Windows paths (`C:\AI\gta`), Ollama for the index and the safety question, and an NVIDIA
  GPU used when there is one. The recordings are not in the repo.
- The code is still about 50 flat .py files at the repo's root, and `launch.py` is 3,300 lines even after the archive.

## How to run

Windows 11, ffmpeg 9.0 on PATH, and two Pythons: `.venv` (3.14, standard library only) for the checks, the index and
the bank, and `.venv-tts` (3.13, from `requirements-explainer.txt`: Kokoro, numpy, faster-whisper) for anything that
renders or listens. The index and the safety question need Ollama with `qwen3-vl:4b-instruct` or `8b-instruct`.

```powershell
.\.venv\Scripts\python.exe bank.py build                     # index what is new and label every moment (needs Ollama)
.\.venv-tts\Scripts\python.exe meme_short.py marked          # my marked moments -> meme Shorts, and picks.md
.\.venv-tts\Scripts\python.exe make_short.py examples\shorts\gta6-drawbridge.json --check   # an info Short: checks only
.\.venv-tts\Scripts\python.exe make_short.py examples\series\npc-irresponsible.json --check   # ...one that starts from a series
.\.venv\Scripts\python.exe bank.py posted ID --name "..."    # after I post it: its footage is locked (ID, or its folder)
.\.venv\Scripts\python.exe backup.py --list                  # what the nightly copy of my records holds, and where
.\.venv\Scripts\python.exe run_tests.py --quick              # about 4 min; --full once at the end (CLAUDE.md)
.\.venv\Scripts\python.exe eval\gta6_mini_eval.py --part b   # the GTA 6 mini-eval's payoff part: no footage needed
.\.venv\Scripts\python.exe eval\eval.py <clip.py run folder> # the GTA V clipper: score a run against its answer key
```

Every flag and output file of the clipper is in [docs/DETAILS.md](docs/DETAILS.md); the PS5 steps for marking
moments are in [docs/meme-shorts.md](docs/meme-shorts.md).

## Repo map

Live entry points:

| file | what it is |
|---|---|
| `meme_short.py`, `meme_marked.py` | meme Shorts: `marked` (my marks), `render`, `check`, `hear` (what is said), `find` (suggestions only) |
| `make_short.py` | an info Short from a script and `facts.json`, with Rockstar's pictures or my own footage |
| `series.json`, `series.py` | the settings each series of Shorts starts from (tests, mystery, cars, npc), and how a script overrides them |
| `bank.py` | the content bank: `build`, and `posted` / `rejected`, which only I run; `tags` (`series_tags.py`) writes which series each moment could make, and why ([docs/series-tags.md](docs/series-tags.md)) |
| `index.py`, `library.py` | the footage index (the vision model's look every 6 s) and its search |
| `clip.py` | HUD pixel rules and the action score; on its own, the October GTA V clipper |
| `day_scan.py` | a day's footage, prepared for finding ideas: `scout` (`scout.py`) makes sheets of frames, words, labels and locks for each file (`--series` keeps one series's files); `set <series>` puts every moment of a series, on every day, on one page |
| `cut_pack.py` | one cut in detail, for checking what a Short says against the frames |
| `launch.py` | /launch, frozen: `prepare` and `render` with engine v4 |

Shared parts: `explainer.py`, `assemble.py`, `cutplan.py`, `steady.py`, `proof.py` (rendering); `truth.py`, `facts.py`,
`safety.py`, `speech.py`, `payoffs.py` (the gates); `subtitle_crop.py` (does a crop cut the game's subtitles?); `vlm.py`, `tag_media.py`, `picker.py` (the vision model and
Rockstar's pictures); `footage_short.py` (the footage locks; retired as a command, use `make_short.py`);
`calibrate.py`, `calibrate_guided.py` (HUD profiles); `fastff.py`, `heavy.py` (ffmpeg, the one-job lock and the
records' lock); `import_ps5.py` (the PS5 stick), `backup.py` (a nightly copy of my records to OneDrive). Tests:
`run_tests.py`, `testkit.py` and the `*test.py` suites. Evals: `eval/`. Dead code: `archive/`.

## How it was built

Built with Claude Code. I designed the evals, rated every clip, marked the moments, confirmed every fact and made the
decisions at each step. The PR-by-PR record, with every number as it was measured at the time, is in
[docs/ENGINEERING_LOG.md](docs/ENGINEERING_LOG.md) (this README until Nov 29, 2026).
