# gta-clipper

Turns the owner's PS5 GTA 6 recordings into YouTube Shorts. README.md says how it works; this file is what is used today,
how to test, and what not to touch.

## Build freeze: ended 2026-12-08

- The build freeze that began on 2026-12-01 ended on 2026-12-08, by the owner's decision.
- **/launch is FROZEN** (`launch.py`, engine v4, `.claude/commands/launch.md`): kept and tested, never run, never changed.
  Code it shares with the live path (safety.py, truth.py, explainer.py, the bank's use of launch.py) may get a fix that
  unblocks posting, checked with `--frozen` too.
  Since Dec 8 the shared modules (explainer.py, safety.py, truth.py) may also get opt-in features for the live path, as
  long as /launch's behaviour is unchanged and `run_tests.py --quick --frozen` passes.

## Today's workflow

1. **PS5 -> USB stick -> laptop.** The owner copies the recordings and saved clips to the stick, then runs
   `.\.venv\Scripts\python.exe import_ps5.py` (`--dry-run` says what it would do). It copies each new file once:
   - "Save recent gameplay" saves (3, 5, 15 or 30 min) and 30 s clips to `C:\AI\gta\marked`;
   - recordings to `C:\AI\gta\input`, a file of exactly 60:00 too (a recording that hit the 1-hour limit);
   - anything it can't tell (a lone 15 s or 60 s file, among others) to `C:\AI\gta\import-unsure`, which nothing makes
     a Short of (since Dec 14 its files' names and lengths are read, for the locks and the saved clips' origin).
   A saved clip's origin comes from the file names' times (saved_clips.py, Dec 13): a cut of the recording it is inside,
   its own footage (bank.py build indexes it; `--marked-only` just the new clips, `--only STEM ...` just those files,
   Dec 16), or none (the owner writes `marked\_sources.json`, whose line always wins).
   Footage locks are matched by gameplay time across file names (saved_clips.lock_view, Dec 14); the moved spans are
   never written to `_used_footage.json` (footage_short.write_used refuses them).
   **Ideas (the scout, Dec 16):** `.\.venv-tts\Scripts\python.exe day_scan.py scout --day YYYY-MM-DD` makes a folder a
   file of that day (sheets of frames, words, labels, locks) and index.md; Gemini reads it with the brief in docs/scout.md
   and writes candidates.md. Don't pull frames or transcripts by hand for scouting.
   **Watch (Dec 23, docs/watch.md):** `.\.venv\Scripts\python.exe watch.py` (`--dry-run` changes nothing) lets Gemini watch
   police and reaction moments first, then the saved clips and the bank's other new moments (one place a run is kept for the newest free save), checks its notes against the picture and writes `C:\AI\gta\review\<day>\watch\ideas.html`.
   It spends the owner's Gemini quota: run it only on the owner's word, never in a test. `C:\AI\gta\watched.json` is its record of
   what was watched (`heavy.records`, `index.write_json`). A changed `prompts/watch_*.txt` or rule must be measured again
   (`watch_proof.py`); never tune them on Dec 22's notes.
2. **Meme Shorts:** `.\.venv-tts\Scripts\python.exe meme_short.py marked` makes a Short of each new saved clip in
   `marked` and each new line in `C:\AI\gta\marks.txt`, and lists them all in `shorts\marked-<date>\picks.md`
   (docs/meme-shorts.md).
3. **Info Shorts:** Claude (chat) writes `script.json`; the owner confirms each fact it states
   (`.\.venv\Scripts\python.exe facts.py confirm ID ...`) and runs `.\.venv-tts\Scripts\python.exe make_short.py
   script.json` (`--check` renders nothing, runs beside any other job, and says what would be NOT READY:
   docs/light-check.md). Only facts the owner confirmed may be stated. Seconds of a recording the
   owner watched whose index label "cutscene" or "phone" is wrong go in the script's `"approved"` list, with the owner's
   why (docs/cleanup-2026-12-01.md); never add one without the owner's word. The same goes for `"map": true` on an entry (Dec
   16): it also lets the game's full-screen map through there, never a menu or a loading screen. `"blood": true` (Dec 24) says that
   what looks like blood in exactly those seconds isn't: it lifts only "a body and blood", nothing else (docs/series.md, section 3).
   **Series, game audio, maps (Dec 16, docs/series.md):** `"series": "tests" | "mystery" | "cars" | "npc"` takes series.json's
   settings where the script gives none (the owner tunes that file); `"audio": "game"` with `"seconds"` on a shot plays the game's
   own sound with the voice silent; `--check` then prints every setting's origin and what the first 1.5 s show (`--opening` for any
   script). Whisper misses much game speech: say "listen to it" for every game-audio shot.
   **Openings (Dec 19, docs/series.md section 8):** a Short opens on line 1's own shot; `"payoff": true` alone no longer flashes
   the payoff at 0:00, `"open_on": "payoff"` (script or series) does. `--check` and renders WARN (never NOT READY) when the
   first picture cuts before 3.0 s. A line's `"pronounce": {"Joven": "Hoven"}` changes only what the voice says.
   **Preview and check (Dec 22, docs/check.md):** `make_short.py script.json --preview FOLDER` before the owner confirms or approves
   anything; it stops on blur, black bars, "wasted" and a dark start, and makes the folder for a fresh checker.
   Check each line against the footage first: `.\.venv-tts\Scripts\python.exe cut_pack.py STEM FROM TO` or
   `cut_pack.py --script script.json` puts a cut's frames, HUD, words and labels in one folder (docs/cut-pack.md).
4. The owner watches every Short and uploads it, then locks its footage:
   `.\.venv\Scripts\python.exe bank.py posted ID --name "what it was"` (or `bank.py rejected ID`). ID is a moment's id or
   the Short's folder. A folder whose checks said NOT READY, or whose last render stopped (`NOT READY.txt` in it,
   `"ready": false` in its log.json), is refused; `--posted-anyway` locks it when it really is on YouTube.

The owner's data commands (`import_ps5.py`, `meme_short.py marked`, `bank.py build`, `bank.py posted` / `rejected`) run
on real data only when the owner says so. Never change, move or delete a recording, or anything in `C:\AI\gta\marked`,
`input`, `usb-drop`, `import-unsure`, `marks.txt` or a Short's folder.

## Tests

```powershell
.\.venv\Scripts\python.exe run_tests.py --quick --only shorttest importtest   # after a change: the suites you touched
.\.venv\Scripts\python.exe run_tests.py --quick                               # then the quick tier (about 4 min)
.\.venv\Scripts\python.exe run_tests.py --full                                # once, at the end: every check
```

- **During a session:** after each change run only the suites you touched (`--only ...`) plus `--quick`. Run `--full`
  **once, at the end**, before saying "safe to merge". Never run two test runs (or any heavy job) at once.
- **The test guard** (testguard.py, docs/test-guard.md): no test, and no program a test starts, can change anything under
  `C:\AI\gta`, `C:\AI\gta-backups` or backup.py's destination; reading works. Point a check that is refused at a temp folder.
- Its log is `%TEMP%\gta-clipper-tests\test-guard.log` (a suite on its own: `test-guard-<suite>.log`); a new line fails the run.
- Its one exception is heavy.py's lock (`C:\AI\gta\_heavy_job.json` and `.stale`; guardtest's made-up folder, in temp, has its
  own at its top). Never add another.
- **Known gaps** (docs/test-guard.md, section 6): it stops accidents, not everything. It can't judge sqlite3 URIs; a relative path, a
  variable or a script in a cmd, PowerShell or robocopy command line; streams on the folder itself, `\\.\` and Volume paths, odd
  trailing dots; a sitecustomize.py found before ours; `_winapi.CreateProcess`; every form of ffmpeg's tee and of the files its
  filters write. Don't use these on real paths in a test.
- **Frozen suites:** a suite that tests only /launch is marked `frozen` in run_tests.py's SUITES (today: storytest). The
  local `--quick` and `--full` leave it out and say so; `--frozen` adds it back, `--only storytest` runs it, and GitHub's
  `--ci` always runs it. A suite that also checks code the live path runs is not frozen (launchtest, editortest,
  topictest and varietytest are not, for that reason).
- GitHub runs `--ci` (the quick checks that need no NVIDIA card, voice model, Ollama or footage) on every pull request.
- The runner picks each suite's Python, runs them one at a time (the laptop has little RAM; heavy.py's lock), and fails
  when a check fails, when a suite has no RESULT line, or when fewer checks ran than expected. Read its exit code and
  its last line, not just the PASS lines.
- A new check is quick unless it is tagged `@testkit.full`: tag a real render, the Kokoro voice or a long made-up video.
  Tag what GitHub's machines don't have with `@testkit.needs("kokoro")`, `"whisper"`, `"gta"` (files under C:\AI\gta) or
  `"nvenc"`. When a suite gains checks, raise its number in SUITES (and MINIMUM).
- Never remove, skip or weaken a check to make a run pass, and never widen a tolerance.

## Owner state

- `C:\AI\gta\bank\content_bank.json` and `bank.html`: every moment of every GTA 6 recording.
- Footage is locked when it is **posted** (or rejected), never by a render. Only the owner posts.
- The owner's records: `shorts\_used_footage.json`, `shorts\_used_media.json`, `bank\content_bank.json`,
  `marked\marked_record.json`, `import_record.json`, `marks.txt`, and the repo's `posted_topics.json` and `facts.json`.
  Copy one before any change, never lose an entry. A damaged one stops every program with an ERROR
  (`index.read_record`): never delete or empty it to get on, say so. The same for `library\library.json`
  (`index.read_library`). Write one only through `index.write_json` / `write_text`, and a footage, media or bank record
  only inside `heavy.records(shorts_dir, "what")` (a second, short lock; not heavy.py's one-job lock).
- `backup.py` copies them, `library.json`, `marked\_sources.json` and `watched.json` (Dec 23) every night at 23:45 (the Windows task "gta-clipper
  backup") to
  `%OneDrive%\gta-clipper-backups\<date_time>`, keeping the last 14 copies; it only reads them. Its log is
  `backup-log.txt` there. Remove the task: `schtasks /Delete /TN "gta-clipper backup" /F`.

## Rules

- `.venv` (Python 3.14) is standard library only and runs clip.py; `.venv-tts` (Python 3.13) has the voice, numpy and
  faster-whisper. No new pip packages. clip.py stays standard library only.
- GTA 6 has two HUD layouts (library.LAYOUTS): profiles/gta6.json (the small minimap, to Dec 4) and gta6_bigmap.json
  (the big one, Dec 5 on). bank.py tries both before NO-HUD; a GTA 6 recording is GTA 6 whatever its profile is called,
  so never test a profile's name for "gta6" (library.game_of, game_name). Never calibrate over either
  (docs/big-minimap-2026-12-10.md).
- ffmpeg: every program's main() calls `fastff.use()` first. It times the installed ffmpeg and the SHA-256-checked copy
  in `C:\AI\tools\ffmpeg` once a run and uses the faster (on Dec 1 the copy took 1.9 s to start, the installed one
  0.03 s). Nothing happens on import. run_tests.py makes the same choice for the suites.
- One heavy job at a time (heavy.py): renders, Kokoro, Whisper, Ollama, test runs. Never work round its lock.
- A meme's punchline is what the owner's note or the owner says it is. Never end a cut before the payoff to avoid a flag (blood, weapon wheel): include it and list the flags in the report (Dec 13).
- Never commit recordings or other media; test fixtures stay under 5 MB in all.
- The owner merges. Never merge a PR, never delete a branch, never force-push.
