# Saved clips get an origin and an index (Dec 13)

The PS5's "Save recent gameplay" clips in `C:\AI\gta\marked` (30 s, 1, 3, 5, 15 or 30 min) were never indexed, and
`make_short.footage_origin` refused any of them without a hand-written line in `marked\_sources.json` (R2#8, Nov 30).
Since Dec 13 each one's origin is worked out from the times in the file names (`saved_clips.py`), and the ones that are
their own footage are indexed by `bank.py build` and go into the bank.

## Origin from the file names

A PS5 file name ends in `_YYYYMMDDHHMMSS`, the time the file ended (`meme_marked.stamp_of`, `span_of`). A saved clip's
span is (end - its length, end), its length read with ffprobe (format duration). Against every recording in `input`:

- wholly inside one recording (each end may be up to `NAME_ERROR_S` outside it): a **cut** of that recording,
  `from_s` = the clip's start - the recording's start (0 when it starts earlier than the recording by less than that);
- touching no recording: **own footage**, its own stem from 0;
- partly overlapping, inside two, or closer than `NAME_ERROR_S` to a recording without being inside it: **no origin**,
  with the reason; the owner writes `_sources.json` as before.

The owner's `_sources.json` line always wins. A line that names the clip's own stem from 0 (the two of Dec 7) makes
it own footage.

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
