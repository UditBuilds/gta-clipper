# The test guard: tests can't change the owner's real data (Dec 16, 2026)

On Dec 15 a deliberately broken check ran `bank.py build` with its default folders, and a real re-index changed the owner's
library: 5 files, review pages and 180 frame pictures. That check got stand-ins. Nothing stopped the next one. This is what
does.

Protected: `C:\AI\gta`, `C:\AI\gta-backups`, and the folder `backup.py` copies to (`backup.destination()`). Reading them
stays allowed. One exception: heavy.py's lock, `C:\AI\gta\_heavy_job.json`, and its `.stale` marker.

## 1. How a test could reach them (inventory, read only)

### Default folders: what a program writes there when a check leaves its folder out

| # | default | where | what is written |
|---:|---|---|---|
| 1 | `index.LIBRARY` | `library` | index.json, hud.json, review.html, frames, library.json, `_cache` (the safety answers too) |
| 2 | `bank.BANK` (or `GTA_BANK`) | `bank` | content_bank.json, bank.html, `backups`, `clip_runs`, `logs` |
| 3 | `make_short.GTA_ROOT`: `SHORTS_DIR`, `LIBRARY`, `BANK_FILE`, `REVIEW_ROOT` | `shorts`, `review` | a Short's folder, a review render |
| 4 | `footage_short.SHORTS_DIR`, `launch.SHORTS_DIR`, `launch.GTA_ROOT` (copies of 3) | `shorts` | `_used_footage.json`, launch folders, `_launch_runs.json` |
| 5 | `picker.GTA_ROOT`, `picker.USED_LOG` | `shorts` | `_used_media.json` |
| 6 | `explainer.ROOT` (`--out`'s default) | `explainers` | a render's folder |
| 7 | `meme_short.ROOT`, `SHORTS` | `shorts` | a meme's folder |
| 8 | `meme_marked.ROOT`, `MARKED_DIR` (copies of 7) | `marked` | the folder itself, `marked_record.json` |
| 9 | `import_ps5.ROOT`, `RECORD` | `marked`, `input`, `import-unsure` | copied recordings, `import_record.json` |
| 10 | `day_scan.ROOT`, `BANK_RUNS`, `BANK_LOGS` | `review`, `bank` | a day's scan, transcripts, pictures, the page |
| 11 | `cut_pack.ROOT` | `review` | a cut pack |
| 12 | `scout.ROOT` (a copy of 11) | `review` | the scout's folders |
| 13 | `clip.DEFAULT_OUT` | `output` | a clip run |
| 14 | `vlm.DEFAULT_CACHE` | `vlm_cache` | the model's answers |
| 15 | `calibrate.CALIB_ROOT` | `calib` | a calibration session, its frames |
| 16 | `facts.BACKUPS` | `bank\backups` | a copy of facts.json |
| 17 | `speech.MODEL_DIR` | `models\whisper` | the folder; the model when it has to be downloaded |
| 18 | `tag_media.MEDIA_ROOT` | `rockstar` | `_tags.json`, the check sheet and its thumbnails |
| 19 | `star_check.py --library` (default: 1) | `library` | star_check.html and its pictures |
| 20 | `backup.destination()`, `backup.LOCAL` | OneDrive, `C:\AI\gta-backups` | a dated copy, the log; old copies are deleted |
| 21 | `heavy.LOCK` (or `GTA_HEAVY_LOCK`) | `C:\AI\gta` | the one-job lock: **the one exception** |
| 22 | `heavy.records(shorts_dir)` | `shorts` | `_records_lock.json`: not an exception |
| 23 | `selftest.TEST_DIR`, `selftest.OUT_ROOT` | `test`, `output` | its 3-minute video; a clip run each time (clip.py's default) |

Only read: `launch.INPUT`, `day_scan.INPUT`, `meme_marked.INPUT_DIR`, `explainer.MODEL_DIR`, `meme_short.MUSIC_DIR`,
`hudtest.DEFAULT_VIDEOS`, `index.OFF_LIMITS`.

### Why swapping one default isn't enough

- **Copies made at import.** `scout.ROOT` is cut_pack's, `meme_marked.ROOT` is meme_short's, `launch.SHORTS_DIR` is
  footage_short's, which is make_short's. `make_short.LIBRARY` and `index.LIBRARY` are two names for one folder. A check that
  swaps one leaves the others on the real folder.
- **Defaults bound when the function is made.** `cut_pack` (12 functions, `root=ROOT`), `make_short` (7), `import_ps5` (2),
  `launch` (5), `picker` (2), `tag_media` (3), `index.index_video`, `library.load_library`, `footage_short.footage_short`.
  Swapping the module's name does nothing to them.

### Checks that swap a default and put it back

24. `index.LIBRARY`: banktest (2 places), memetest (4).
25. `calibrate.CALIB_ROOT` and `clip.PROFILE_DIR`: calibtest (3), footagetest (2), launchtest (1).
26. `vlm.DEFAULT_CACHE`: vlmtest.
27. `day_scan.ROOT` and `scout.ROOT`: scouttest. `cut_pack.ROOT`: saved and put back in cutpacktest, which passes its folder.
28. `heavy.LOCK`: cutpacktest, scouttest.
29. `backup.destination`: backuptest.
30. `sys.argv` and a program's own `main()` with its functions swapped for stand-ins: banktest (the Dec 15 one, and `bank.py
    posted`), scouttest (`day_scan.main`), cutpacktest, backuptest, indextest (`index.py --review-only`, with `--library` in
    temp) and editortest (`launch.main`, with `launch.render` a stand-in). A check like that is only safe while every function
    behind the refusal it tests has a stand-in. (runnertest runs no program's `main()`: it calls `run_tests.run_suite`.
    guardtest runs `run_tests.main()`, in a program of its own.)
31. `index.OFF_LIMITS`: cutpacktest, footagetest, indextest, launchtest, scouttest, shorttest. It is only read, but it keeps
    held-out recordings from being opened. `day_scan.INPUT`: scouttest (only read). `launch.POSTED_FILE`: banktest (once for
    the whole suite, three checks again) and varietytest; it is `posted_topics.json`, in the repo, so the guard doesn't
    cover it (below).

### Programs the checks start

32. **Python:** `explainer.py` (explainertest), `clip.py` (hooktest, vlmtest, selftest; launch.py's clip step), `library.py`
    and `footage_short.py` (footagetest), `make_short.py` and `meme_short.py` (checktest, shorttest), `star_check.py`
    (calibrate_guided.py), code given with `-c` (banktest runs launch.py that way, shorttest runs itself), made-up suites
    (runnertest and guardtest, through `run_tests.run_suite`) and guardtest's own small programs, also under `.venv-tts`.
33. **ffmpeg:** about 60 places in the suites and 40 in the programs. Three kinds need care: an output that isn't the last
    word (`index.py` and `clip.py` give ffmpeg two outputs), an output named without its folder (index.py runs ffmpeg
    *inside* `library\<recording>\frames`), and a filter that writes a file while the output is `-` (clip.py's
    `metadata=print:file=`, steady.py's vidstab `result=`).

`hudtest.py` (only reads) and `selftest.py` (number 23) don't use testkit.

`eval/indexeval.py` and `eval/gta6_mini_eval.py` are run by hand, not by run_tests.py, so **they run without the guard**. They
only read: indexeval reads `index.LIBRARY`, gta6_mini_eval reads recordings in `C:\AI\gta\input` through ffmpeg (its output
is `-`) and old files through `git show`; both print their tables and write no file. `eval.py` and `vlmeval.py` read the run
folder they are given; evaltest and vlmtest import them, guarded.

### Not under a protected folder

`posted_topics.json` and `facts.json` are the owner's records too, but they are in the repo. The guard doesn't cover them;
git does.

## 2. The way in: not `fastff.use()`

The plan was to switch the guard on in `fastff.use()`, which "runs first in every main()". It doesn't: `clip.py` (a check even
demands that it doesn't name fastff), `library.py`, `star_check.py`, `footage_short.py`, `facts.py`, `picker.py`,
`backup.py`, `calibrate.py` and every `-c` program start without it. The one thing every Python program passes through is
Python's own start: it imports `sitecustomize` from `PYTHONPATH` before the program's first line. Neither `.venv` nor
`.venv-tts` has one, and `PYTHONPATH` isn't set on the laptop or in the GitHub job.

## 3. What Windows Python really reports (measured on 3.14.7 and 3.13.15, the same on both)

| done | audit events |
|---|---|
| `shutil.copy2`, `Path.copy` | only `_winapi.CopyFile2`: no `shutil.*`, no `open` |
| `shutil.copy`, `copyfile` | `shutil.copyfile`, then `open` |
| `os.replace`, `Path.rename`, `Path.replace` | `os.rename` |
| `Path.mkdir(exist_ok=True)` on a folder that is there | `os.mkdir` all the same (nothing changes) |
| `tempfile.NamedTemporaryFile(dir=...)` | `open` on the *folder* with `w+`, then `tempfile.mkstemp` |
| `os.open` | `open` with no mode: only the flags say that it writes |
| a file that C code opens (`ssl`'s `keylog_filename`) | `open` with a mode and flags 0: only the mode says that it writes |
| `os.startfile` | `os.startfile`, then `os.startfile/2` |
| `_winapi.CreateProcess` | its own event, but the command line in it is garbled (`'\x01'`), so nothing can be judged by it |
| `subprocess.run([...])` | `subprocess.Popen` with one command line, not a list |

Every copy `bank.py` makes before a re-index is a `copy2`, so a guard without the first row would have missed them.

## 4. The log-only run (Dec 16, before anything was refused)

`run_tests.py --full --frozen` once with a guard that only took notes: 24 suites, 890 checks, all passed, 12.2 min. Names,
sizes and times of all 75,483 files and folders under the protected folders were compared before and after.

| file | check | what it wrote | how it was fixed |
|---|---|---|---|
| `clip.py`, started by selftest.py | the end-to-end run on a made-up 3-minute video | 6 hits: `C:\AI\gta\output\synthetic_test_3min\<time>\`: the folder, 3 clips, timeline.csv, scores.json | `--out` is a temp folder |
| `selftest.py` | the same | 4 hits: `frames` in that folder, 3 pictures | it reads and writes in the same temp folder |

10 hits in the log, 10 new files and folders on the disk, the same ones: the guard missed nothing there. (The time of
`C:\AI\gta` itself changed too: the heavy lock was made and deleted.) selftest also kept its made-up video in
`C:\AI\gta\test`; it was there already, so nothing was written this time. Both are now in
`%TEMP%\gta-clipper-tests\selftest`, and the checks on them are the same ones. No other suite, and no model that was loaded
(Whisper, Kokoro), wrote anything there.

## 5. The guard (`testguard.py`)

- **On:** `run_tests.py` switches it on for the whole run, testkit for a suite run on its own (hudtest and selftest do it
  themselves). It is off unless `GTA_TEST_GUARD` is set; no program sets that, or names
  the guard or testkit, in any folder of the repo (guardtest looks through every `.py` file that isn't a test).
- **In this process:** `sys.addaudithook`. A change under a protected folder raises `PermissionError("test guard: refused
  <what> <path>")` before it happens. A path is compared as written and as it really is: another letter case, `/`, `..`,
  `\\?\`, a relative path, a short name (`GTA-BA~1`) or a junction makes no difference. `mkdir` of a folder that is there
  passes, because it changes nothing (heavy.py does that to `C:\AI\gta` each time). An open counts as a write when its mode
  or its flags say so. `os.startfile` is refused for any file.
- **In a Python program a test starts:** `testguard_site\sitecustomize.py`, through `PYTHONPATH`. If the guard can't start,
  the program stops (exit code 97). No program is started with an environment that lost the guard or names
  another log (a shell could start Python with it), nor Python with `-I`, `-E` or `-S`. There is no switch to start one
  without. guardtest's own programs have the whole guard, with a log of their own; a real folder in that log is an error.
- **ffmpeg:** judged by its command line: the last word, any other whole path or `file:` address that isn't an input, the file
  of `-passlogfile`, `-progress`, `-vstats_file` and `-sdp_file`, what its filters write, the report of `-report` or
  `FFREPORT` (ffprobe's too), and the folder it runs in. Any other program with a protected folder in its command line
  isn't started.
- **The log:** `%TEMP%\gta-clipper-tests\test-guard.log` (a suite on its own: `test-guard-<suite>.log`): when, the check, the
  program, what and where. A check with a new line fails, whatever it returned, and so does the run. A run
  whose log is gone, or has fewer lines than when it began, fails too.
- **The exception:** `C:\AI\gta\_heavy_job.json` and its `.stale` marker, to write and delete. Nothing else, whatever
  `GTA_HEAVY_LOCK` says. (guardtest's made-up folder, in temp, has its own.)

`guardtest.py` checks all of it on a made-up folder in temp (29 checks, on GitHub too: that job runs on Windows). Its Dec 15
check runs the same code twice: protected, it stops at its first write; not protected, the made-up library is overwritten. The
checks of "no guard" take the switch away inside a program and run its start again, with the test run's own guard still on
underneath for the real folders: no program in the tests ever runs without one.

## 6. Known gaps: what it can't see

The guard is there for accidents of our own code, not for someone who wants to get round it. No test uses one of the first seven on
a real folder today (a search of the code, Dec 16); each would need its own work if that changes.

- **The command line of any other program (cmd, PowerShell, robocopy):** it isn't started when a protected folder stands in it
  whole, or when it runs in one. A relative path, a path put together from variables and a script file it reads aren't
  seen. A later idea: a list of the programs that tests may start, and no others.
- **An ffmpeg output in the middle of its command line that is named without its folder** (and without `file:`) and points out
  of the folder it runs in (`..\gta\x.mp4`, then another output).
- **Other files that ffmpeg writes:** of a `tee`, only whole paths, and all of its outputs when it is the last word, if it has
  two or more; of filters, only `file=`, `result=`, `stats_file=`, `log_path=` and `destfile=`; of other options
  (`-segment_list`, say) only whole paths.
- **sqlite3 addresses (URIs):** `file:C:/...` is judged like a path, but not one with `%`-codes, and one with `mode=ro`
  anywhere in it counts as read only. No code here uses sqlite.
- **Windows' other names for a file:** a hidden stream on the protected folder itself (`C:\AI\gta:x`; one on a file inside it is
  seen), `\\.\` and `\\?\Volume{...}` paths, and trailing dots (`C:\AI\gta.\x` was tried and is seen; nothing else was).
- **Another `sitecustomize.py`** that Python finds before ours would hide ours, and the program would run without the guard.
  Neither Python has one, and nor does the repo.
- **A refusal whose line can't be written,** when the code swallows the error and never tries the same thing again: the change
  is stopped, but no log says so.
- **A Python option inside another program's words** (`cmd /c "python -I x.py"`), and a program started through
  `_winapi.CreateProcess` itself, as multiprocessing does: Python reports no command line that can be read (section 3).
  Python there still gets the guard from its environment.
- **Native code inside Python:** a library that opens files by itself (onnxruntime, ctranslate2, PyAV), and ctypes calls. The
  log-only run's comparison of the disk showed none.
- **Programs that were running already:** Ollama writes where it likes. The nightly backup (23:45) isn't a test and isn't
  guarded, so it works during a run.
- **A network path to the same disk** (`\\localhost\C$\AI\gta`).
- **`posted_topics.json` and `facts.json`:** in the repo, so not protected (section 1).
- **What isn't a test:** `eval\*.py` run by hand has no guard (section 1), and neither has any real job. That is meant.

## 7. The review of PR 68 (Dec 16): what it found, and the deliberate breaks

A read-only review (Gemini) found gaps in the guard; each was looked up in the code before anything changed, and each got a
check in guardtest.py first. "Failed on" is what the check was seen to fail on: the code as it was, or a line put back on
purpose after the fix. Every one passed again with the fix in. Names, sizes and times of the real folders were compared
before and after the breaks.

| review | what was wrong | check | failed on | then |
|---|---|---|---|---|
| #8 | a file that C code opens (`ssl`'s `keylog_filename`) was taken for a read: Python reports `("open", path, "ab", 0)`. The review had the flags as None; they are the number 0, so `hook()` let it through before `judge()` saw it | `a_file_that_c_code_opens_is_judged_by_its_mode` | the old code: all 10 ways went through, ssl's log was written | passed |
| #11 | any file called `_heavy_job.json` was let through when `GTA_HEAVY_LOCK` named it, in `library` or `shorts` too | `in_the_real_folders_only_heavy_py_s_own_lock_is_let_through` | the old code: the guard let 4 wrong locks through (library, shorts, both backup folders), and the made-up one in `library` was written | passed |
| #9a | a refusal whose line couldn't be written counted as told, so it never got a line | `a_refusal_that_couldnt_be_noted_is_noted_the_next_time` | the old code: 3 refusals, no line | passed |
| #9b | a run that began on a log 23 hours old left it looking old: an hour later another program began it again | `a_log_in_use_never_looks_old` | the old code: the log's time stayed 23 hours back, for a run and for a program of a run | passed |
| #9b | a log that was begun again in the middle of a run counted as clean | `a_log_that_lost_lines_is_not_clean` | the old code: 2 lines at the start, 1 or 0 at the end, "clean" | passed |
| #9c | a program could be started with another log, which the run never reads | `a_program_that_names_another_log_isnt_started` | the old code: a Python program and a shell both ran | passed |
| #13 | the scan for programs that name the guard read only the top folder, and didn't look for testkit, whose import is enough to switch the guard on | `no_program_in_any_folder_can_switch_the_guard_on_unseen` | the old scan on a made-up repo: 2 of 5 found; `eval`, `archive` and the one with testkit were missed | passed |
| #12 | run_tests.py had the guard only because it imports testkit, and looked up the lock before `--ci` named its own | `run_tests_switches_the_guard_on_itself` | the old code: with a testkit that doesn't start it, the first suite ran with no guard; with the real one, `--ci` still let the real lock through | passed |
| #14 | an empty `sys.argv` stopped the guard from starting | `a_program_with_no_sys_argv_gets_a_log_too` | the old code: IndexError in `default_log()` (AttributeError with no `sys.argv` at all) | passed |
| #14 | nothing showed a refusal under Python 3.13, which many suites run on (the guard did work there) | `both_pythons_of_the_repo_refuse_the_same` | a break: a line of testguard.py in syntax that only 3.14 knows (`except A, B:`) | passed |
| #14 | on a disk that makes no short names (`GTA-BA~1`) that part of a check passed without a word | `what_this_pc_cant_check_is_a_skip_line` | a break: the SKIP line taken out | passed |
| #13 | (the same scan, on the repo itself) | `without_the_switch_nothing_is_refused` | a break: the word testkit in a comment of `eval/indexeval.py` | passed |
| #1 | ffmpeg's files named from the folder it runs in: after `file:`, `-passlogfile`, `-progress`, `-vstats_file`, `-sdp_file`; and the report of `-report` or `FFREPORT`, ffprobe's too | `every_file_that_ffmpeg_and_ffprobe_write_is_judged` | the old code: all 14 were started, and the made-up folder had changed | passed |
| #3 | `os.startfile` opens a file in whatever program Windows has for it; it was refused only with a protected path | `os_startfile_is_refused` | the old code: two files in temp were passed on to Windows (they don't exist, so nothing opened) | passed |
| #6 | `_winapi.CreateFile` was judged by some of its rights only: not MAXIMUM_ALLOWED, WRITE_DAC, WRITE_OWNER or FILE_DELETE_CHILD, nor a call that makes or empties the file, nor delete-on-close | `a_file_opened_through_winapi_is_judged_by_all_it_could_do` | the old code: everything but GENERIC_WRITE went to Windows; the made-up library.json was deleted on close | passed |
| #2 | `-I`, `-E` or `-S` wasn't seen after an option whose value is a word of its own at the end of a cluster (`-uW ignore -I`) or after `--check-hash-based-pycs always`; and the harmless `-uWError` was refused for the E in it | `python_s_options_are_read_as_python_reads_them` | the old code: 3 of 7 programs ran without the guard | passed |
| #9c | (our own follow-up) guardtest's programs keep a log of their own, so a real folder in it would be seen by nobody | `a_real_folder_refused_in_a_made_up_check_is_an_error` | a break: World.run without that look | passed |

After the last fix each piece of it was taken out again on its own, and guardtest.py run: 22 breaks, and each time the check
of that finding failed (and passed with the piece back in):

- **#8** `hook()` looks at the flags only.
- **#11** a lock anywhere in the made-up folder; a lock at the top of any protected folder.
- **#9** a refusal counts as told before its line is written; no `os.utime`; the log's lines aren't counted; the log isn't
  compared.
- **#12** no `testguard.start()` in `run_tests.main()`; the lock isn't looked up again.
- **#14** `sys.argv[0]` with nothing to fall back on.
- **#1** no `file:` address; no `-vstats_file`; no `:v` after an option; no report in the working folder; FFREPORT's `file=` not
  read.
- **#3** `os.startfile` isn't watched.
- **#6** without FILE_DELETE_CHILD; without MAXIMUM_ALLOWED; any disposition; no delete-on-close.
- **#2** no value after a cluster that ends in W or X; none after `--check-hash-based-pycs`.

What the review said that wasn't so: the flags of #8 are 0, not None (above); runnertest runs no program's `main()` (#15); and
two of the gaps it named are narrower than it said (`_winapi.CreateProcess` does raise an event, and a trailing dot is seen).
