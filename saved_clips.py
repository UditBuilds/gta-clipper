"""Saved clips (Dec 13): where each PS5 "Save recent gameplay" clip in C:\\AI\\gta\\marked comes from, from the times in
the file names alone (docs/saved-clips-2026-12-13.md).

A PS5 file name ends in _YYYYMMDDHHMMSS, the time the file ENDED (meme_marked.stamp_of, span_of), so a clip's span is
(end - its length, end), its length read with ffprobe. Against every recording directly in the input folder:
  - wholly inside one recording (each end may be NAME_ERROR_S outside it): a CUT of that recording, from_s = the clip's
    start - the recording's start;
  - touching no recording: OWN footage, the clip's own stem from 0;
  - anything else (partly overlapping, inside two, nearer than NAME_ERROR_S without being inside, a recording whose
    length can't be read near it, no time in the name, a length that can't be read): NO origin, with the reason.
The owner's line in marked\\_sources.json always wins over this (make_short.footage_place reads it first).

Nothing here writes a file: lengths are kept in memory for one run only. Standard library only.
"""
import os
import subprocess
from datetime import timedelta
from pathlib import Path

VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".mov")
# How far a clip's seconds can be from where the file names put them in a recording. Measured by sound on Dec 13
# (docs/saved-clips-2026-12-13.md): -0.352 s (_20261206135955 in _20261206135816) and -0.244/+0.233 s (_20261211161536
# and _20261211161242), so 0.5 s, the largest rounded up to the HUD's half second. Every lock check of a cut is this much
# wider on each side, and so is "inside a recording".
NAME_ERROR_S = 0.5
SAME_S = 0.05            # a clip this close in length to the recording of the same name IS that recording (no pad)
KINDS = ("cut", "own", "none")

_lengths = {}            # (path, size, modified) -> seconds or None, for this run only


def times():
    """(stamp_of, span_of, MAX_FILE_S) of meme_marked: one copy of the name rules (imported here, not at the top: it
    imports meme_short, which imports what make_short's callers import)."""
    import meme_marked
    return meme_marked.stamp_of, meme_marked.span_of, meme_marked.MAX_FILE_S


def duration_of(path):
    """A video's length in seconds (ffprobe's format duration, as launch.probe_duration reads it), or None when it
    can't be read or is 0. Kept in memory by path, size and modified time, so a run probes each file once."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return None
    key = (os.path.normcase(str(path.resolve())), st.st_size, st.st_mtime_ns)
    if key not in _lengths:
        done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                              capture_output=True, text=True)
        try:
            seconds = float(done.stdout.strip())
        except ValueError:
            seconds = None
        _lengths[key] = seconds if seconds is not None and seconds > 0 else None
    return _lengths[key]


def videos_in(folder):
    """The video files directly in a folder, by name (none when it isn't there)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def origin(clip, input_dir):
    """Where a saved clip's footage is, from the file names: {"clip" (stem), "path", "duration_s", "kind" ("cut", "own"
    or "none"), "recording", "from_s", "pad_s", "why"}. A cut: its recording's stem, the recording's second where it
    starts, and pad_s (NAME_ERROR_S; 0 for a clip that is its recording, same name and length). Own footage: the clip's
    stem from 0. None: why, in words. Fails closed: whatever can't be measured is no origin."""
    stamp_of, span_of, max_file_s = times()
    clip = Path(clip)
    out = {"clip": clip.stem, "path": str(clip), "duration_s": None, "kind": "none", "recording": None, "from_s": None,
           "pad_s": 0.0, "why": None}
    if stamp_of(clip.name) is None:
        return dict(out, why=f"{clip.name} has no PS5 time in its name (_YYYYMMDDHHMMSS), so when it was played isn't known")
    if not clip.is_file():
        return dict(out, why=f"{clip} is not there")
    length = duration_of(clip)
    if length is None:
        return dict(out, why=f"the length of {clip.name} can't be read (ffprobe), so when it started isn't known")
    out["duration_s"] = round(length, 3)
    start, end = span_of(clip.stem, length)
    pad = timedelta(seconds=NAME_ERROR_S)
    inside, partial, unsure = [], [], []
    for rec in videos_in(input_dir):
        rec_end = stamp_of(rec.name)
        if rec_end is None:
            continue                                   # not a PS5 recording (test1.webm): it has no time to compare
        rec_len = duration_of(rec)
        if rec_len is None:
            # Its start is unknown, up to MAX_FILE_S before its end: near the clip, it may hold it
            if start - pad < rec_end < end + timedelta(seconds=max_file_s) + pad:
                unsure.append(rec.stem)
            continue
        rec_start = rec_end - timedelta(seconds=rec_len)
        if min(end, rec_end) - max(start, rec_start) <= -pad:
            continue                                   # apart, by more than the names can be off
        if start >= rec_start - pad and end <= rec_end + pad:
            inside.append((rec.stem, rec_start, rec_len))
        else:
            a = max(start, rec_start)
            b = min(end, rec_end)
            partial.append(f"{rec.stem} (by the names, the clip's {clock(max(0.0, (a - start).total_seconds()))}-"
                           f"{clock(max(0.0, (b - start).total_seconds()))} are the recording's "
                           f"{clock(max(0.0, (a - rec_start).total_seconds()))}-"
                           f"{clock(max(0.0, (b - rec_start).total_seconds()))})")
    if unsure:
        return dict(out, why=f"the length of {', '.join(unsure)} in {input_dir} can't be read, so whether the clip is part of "
                             "it isn't known")
    if partial:
        return dict(out, why=f"it overlaps a recording in part, or is too near one to tell: {'; '.join(partial)}")
    if len(inside) > 1:
        return dict(out, why=f"by the names it is inside more than one recording: {', '.join(s for s, _, _ in inside)}")
    if inside:
        stem, rec_start, rec_len = inside[0]
        same = stem == clip.stem and abs(rec_len - length) <= SAME_S
        return dict(out, kind="cut", recording=stem, from_s=round(max(0.0, (start - rec_start).total_seconds()), 3),
                    pad_s=0.0 if same else NAME_ERROR_S)
    return dict(out, kind="own", recording=clip.stem, from_s=0.0)


def kind_of(place, clip_stem):
    """"cut", "own" or "none" of make_short.footage_place's answer for a saved clip: own when it names the clip itself
    from 0 (by the names, or the owner's line naming the clip's own stem, as the two of Dec 7 do), cut when it names a
    recording, none when it has no place."""
    if place["why"] or place["recording"] is None:
        return "none"
    if place.get("kind") in KINDS:            # placed by the names: origin()'s own answer (a clip that is the recording
        return place["kind"]                  # of the same name in input is a cut of it, from 0)
    return "own" if place["recording"] == clip_stem and not place["from_s"] else "cut"


def survey(root, lib_dir, min_s, prefix=""):
    """Every video file directly in root's marked folder: [{"clip", "path", "duration_s", "kind", "recording", "from_s",
    "pad_s", "by", "why", "indexed", "index"}], by name. by: "owner" (its _sources.json line), "names" or "input" (the
    file is a recording in input too: never, as marked is not input). indexed: the library has it under its own stem.
    index: what bank.py build would index (own footage, min_s or longer, named with prefix, not indexed yet)."""
    import index
    import make_short
    lib = index.read_json(Path(lib_dir) / "library.json") or {}
    have = lib.get("videos") or {}
    out = []
    for p in videos_in(Path(root) / "marked"):
        place = make_short.footage_place(p, root)
        kind = kind_of(place, p.stem)
        length = place.get("duration_s") or duration_of(p)
        row = {"clip": p.stem, "path": str(p), "duration_s": round(length, 3) if length else None, "kind": kind,
               "recording": place["recording"], "from_s": place["from_s"], "pad_s": place["pad_s"], "by": place["by"],
               "why": place.get("reason") or place["why"], "indexed": p.stem in have}
        row["index"] = bool(kind == "own" and not row["indexed"] and row["duration_s"] is not None
                            and row["duration_s"] >= min_s and p.name.startswith(prefix) and not index.off_limits(p))
        out.append(row)
    return out


def line_of(row, min_s):
    """One line of bank.py build --dry-run about a saved clip."""
    length = f"{row['duration_s']:.1f} s" if row["duration_s"] else "length unknown"
    if row["kind"] == "cut":
        what = (f"cut of {row['recording']} at {row['from_s']:g} s" + (f" (+/-{row['pad_s']:g} s)" if row["pad_s"] else "")
                + (" (your _sources.json line)" if row["by"] == "owner" else ""))
        todo = "not indexed: its recording's index is used at that offset"
    elif row["kind"] == "own":
        what = "own footage" + (" (your _sources.json line)" if row["by"] == "owner" else "")
        todo = ("already indexed" if row["indexed"] else "WOULD BE INDEXED" if row["index"]
                else f"not indexed: under {min_s:g} s" if row["duration_s"] and row["duration_s"] < min_s
                else "not indexed")
    else:
        what, todo = f"no origin: {row['why']}", "not indexed"
    return f"  {row['clip']}  {length}  {what}; {todo}"
