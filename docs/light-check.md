# make_short.py --check: what would be NOT READY, without a render (Dec 15, 2026)

```powershell
.\.venv-tts\Scripts\python.exe make_short.py script.json --check
```

Until Dec 15 `--check` waited for heavy.py's lock, so no script could be checked during a two-hour bank build. And it passed
scripts whose footage was already posted: that showed only after a whole render.

## It runs beside any other job

`--check` starts no video encode, no Ollama, no Whisper and no voice. It runs ffprobe (a file's length), ffmpeg's
`-version`, and ffmpeg once on made-up input to measure how wide a label's letters are (no file is read or written). So it
doesn't take the lock. A render, `--review` and `--compare` take it as before. `meme_short.py check` never took it.

## What it says now

- **Footage**: each shot of your recordings against the footage locks (posted or rejected, matched by gameplay time), the
  bank's never-shown list, and the index's cutscene, menu, phone and loading labels. Your `"approved"` list lets the same
  labels through as in a render. It is the render's own check (`gameplay_checks`), so the reasons are word for word the same.
- **Length**: the script's words at the rate past Shorts were spoken at, against 18-60 s.

The last line is `CHECK OK` (exit code 0), or `NOT READY (--check, nothing rendered): ...` with every reason (exit code 1).

## What is estimated

- **The length.** The finished Shorts' log.json files give words a second: 2.93-3.82 at speed 1.0, 2.72-3.02 at 1.1 (early
  Shorts full of dates and numbers) and 3.73-4.11 at 1.2. Another speed is scaled from the nearest, and the line says so. It
  is NOT READY only when even the rate that suits it best is outside 18-60 s. When only some rates are, it is a WARNING.
- **Where a shot stops.** Its start is exact, and so is a shot with `"seconds"`. The others end where their line's words
  would: in the 7 Shorts of Nov 28 to Dec 11, 9 in 10 of 116 shots were within 0.5 s, the worst 1.0 s. So only the seconds
  sure to be shown (1.0 s less than the estimate) make it NOT READY. A lock or label near an estimated end, from 1.0 s
  before it to 0.8 s after it, is a WARNING: give the shot `"seconds"`, or look again after the render.

Run it with `.venv-tts`: the plan is explainer.py's. Under `.venv` it now ends NOT READY and says so, where it used to pass
with a note.

**Dec 16:** for a script with a `"series"` or another setting of that day (or with `--opening`), `--check` also reads the first 1.5 s
of the opening footage and the seconds of each game-audio shot: ffmpeg decodes them and writes nothing ([series.md](series.md)).
Any other script is checked as above, word for word.

What still needs the render: the pacing, the safety question on the frames, and Whisper on the sound.

Checks: `checktest.py`.
