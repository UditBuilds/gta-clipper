# Saved clips get an origin and an index (Dec 13)

The PS5's "Save recent gameplay" clips in `C:\AI\gta\marked` (30 s, 1, 3, 5, 15 or 30 min) were never indexed, and
`make_short.footage_origin` refused any of them without a hand-written line in `marked\_sources.json` (R2#8, Nov 30).
Since Dec 13 each one's origin is worked out from the times in the file names (`saved_clips.py`), and the ones that are
their own footage are indexed by `bank.py build` and go into the bank.

## Origin from the file names

A PS5 file name ends in `_YYYYMMDDHHMMSS`, the time the file ended (`meme_marked.stamp_of`, `span_of`). A saved clip's
span is (end - its length, end), its length read with ffprobe (format duration). Against every recording in `input`,
and (Dec 14) every recording in `library.json` whose file has left `input` (by its index's `full_duration_s`):

- wholly inside one recording (each end may be up to `NAME_ERROR_S` outside it): a **cut** of that recording,
  `from_s` = the clip's start - the recording's start (0 when it starts earlier than the recording by less than that;
  since Dec 14 its pad then grows by what was cut off, 0.4 s early: 0.9 s, so the pad still covers its true start);
- touching no recording: **own footage**, its own stem from 0;
- partly overlapping, inside two, or closer than `NAME_ERROR_S` to a recording without being inside it: **no origin**,
  with the reason; the owner writes `_sources.json` as before;
- (Dec 14) overlapping a dated file in `import-unsure` or `heldout`, or within 4 hours before one whose length isn't
  read (a held-out file is never opened): **no origin**, with the reason.

A saved clip's own index is never a recording that left `input` (Dec 14: after the first real build, 32 clips became
cuts of themselves; `saved_clips.saved_clip_entry`: an entry whose file is in a marked folder, or `"saved_clip": true`).

`_sources.json` is read with or without a byte-order mark, and a file's line is found whatever the case of its name
(Dec 14).

The owner's `_sources.json` line always wins. A line that names the clip's own stem from 0 (the two of Dec 7) makes
it own footage.

## What uses it

- `make_short.footage_place` (and `footage_origin`, its old three answers): the owner's line, else the names. A Short
  of a cut is checked on its recording's index and locks at those seconds, `NAME_ERROR_S` wider; a lock written
  under the clip's own name (before Dec 13) still blocks it. `bank.py posted` of such a Short (`narrated_entry`)
  locks the recording's seconds, as the render recorded them.
- `meme_short.py render`: a cut is rendered from the clip itself, checked with its recording's index moved to the
  clip's seconds (`cut_view`) and the locks of both names; the Short says `CUT: ...` in its flags, and `meme.json`
  keeps the `origin`. `bank.py posted` of the meme (`meme_entry`) locks the recording's seconds. A clip with no
  origin is refused (as make_short refuses it), with what to write in `_sources.json`.
- `meme_short.py hear` needs no index: it reads the clip's sound, in the clip's own seconds.
- `meme_short.py check` reads the spec only, as before.
- `bank.py build` indexes the saved clips of their own footage, 15 s or more (`launch.MIN_RECORDING_S`), not
  indexed yet, with the recordings and the same way (`index_layouts`: both HUD layouts before NO-HUD; clip.py
  alongside), under their own names; so they go into the bank. A cut is not indexed again. `--dry-run` lists every
  saved clip: its length, its origin and whether it would be indexed.
- `meme_short.py marked` (Dec 14): each saved clip is placed before it is measured (`Tools.index_of` is
  `meme_short.source_and_index`): a cut is checked with its recording's index in its seconds and its origin, a clip
  that is a recording in input gets that recording's index, and a clip with no origin is listed in picks.md as failed
  with what to write in `_sources.json`, never made. It still reads a clip's last 25 s.
- `meme_short.source_and_index` places a file in marked (or one a `_sources.json` beside it lists, anywhere) before it
  uses any index: a clip's own index (made while it was its own footage) is used only while it is its own footage.
- The bank, the meme finder and the library leave out a saved clip's own index once it is a cut, or has no place
  (`saved_clips.stale_own_index`): its recording's index has those moments.

## Locks by time (Dec 14)

A lock in `_used_footage.json` is (file stem, from_s, to_s), and a saved clip and its recording are two names for the
same gameplay. Every lock check now reads the locks through one view, `saved_clips.lock_view` (and `never_view` for the
bank's never-shown list): each span also goes onto every other known file whose span by its name's time overlaps it,
`NAME_ERROR_S` wider on each side and inside that file (`by_time`).

- Known files (`known_files`): the videos in `input`, `marked`, `import-unsure` and `heldout` with a PS5 time in their
  name and a length ffprobe reads, and every recording in `library.json` whose file has left those folders (its
  index's length). A file with no time, a length that can't be read, or held out (never opened, so never probed) is
  listed with why, and a lock on it stays under its own name only. Nothing is guessed.
- The same file in two folders (same name, same length: the 5 copies in marked) gets nothing moved onto it.
- Readers: `make_short.gameplay_checks`, `meme_short.lock_inputs` (render and find; marked mode renders through it),
  `bank.status_spans` (statuses, candidates, refresh), and footage_short's picker (`footage_short.locks`). launch.py is
  frozen and still matches by name; it is never run.
- The view is **never written**: every writer (`save_used`, `set_status`, `bank.py rejected`, `bank.py migrate`) reads
  the raw file (`load_used`) and writes through `footage_short.write_used`, which refuses a view. `warn_long_locks`
  counts the file's own spans only.
- Cost: no cache; ffprobe runs once per file per run (about 56 ms a file).

## How far off the names are (measured Dec 13)

Before trusting the names, saved clips were lined up with recordings by their sound (scratch 8 kHz WAVs of the
overlapping seconds, normalized cross-correlation in `.venv-tts`; every match was sample-exact, correlation 1.000):

- No saved clip of the owner's (in `marked` or `import-unsure`) is wholly inside a recording, except 5 files in
  `marked` that are the very recordings in `input` (same name, same size: `_20261129115739`, `_20261129122953`,
  `_20261130000704`, `_20261130123903`, `_20261130125610`, copied to both folders before the Dec 1 import rules).
  Two of them lined up at exactly +0.000 s, which says nothing about the names: they are one file.
- Two saved clips overlap a recording in part, and those are real tests of the names:
  - `marked\_20261206135955` (179.8 s) against `input\_20261206135816` (562.6 s): the names put the clip's start at
    481.832 s of the recording; the sound puts it at 481.480 s. **-0.352 s**, the same from two 30 s windows.
  - `marked\_20261211161536` (179.9 s) against `input\_20261211161242` (155.8 s, 5.9 s of overlap by the names):
    **-0.244 s** (the clip's first 5 s found in the recording) and **+0.233 s** the other way round (the recording's
    last 5 s found in the clip): the same offset, measured both ways.

So the names put a clip's seconds 0.24-0.35 s from where they are in the recording: under the 2 s limit, and the cut
mapping is built on them. Every lock check of a cut is padded by `NAME_ERROR_S` = 0.5 s (the largest error measured,
rounded up to the HUD's half second), both ways: what a cut shows is locked in its recording 0.5 s wider on each side,
and a cut's seconds are checked against the recording's locks 0.5 s wider too. A clip that is its recording (same
name, same length) gets no pad. The names are to the whole second, so an error near 1 s is possible in theory; none
was seen.
