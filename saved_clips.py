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
import copy
import math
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
    can't be read or is no finite length above 0 (Gemini #10, Dec 14: "inf" was taken as a length). Kept in memory by
    path, size and modified time, so a run probes each file once."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return None
    key = (os.path.normcase(str(path.resolve())), st.st_size, st.st_mtime_ns)
    if key not in _lengths:
        done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                              capture_output=True, text=True)
        _lengths[key] = real_length(done.stdout.strip())
    return _lengths[key]


def videos_in(folder):
    """The video files directly in a folder, by name (none when it isn't there)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def saved_clip_entry(entry):
    """Whether a library.json entry is a saved clip's own index (Dec 14 b): its file is in a marked folder (bank.py build
    indexes a saved clip of its own footage under its own name, where it is; whatever the case of the folder's name, and
    whether the file is still there), or it says "saved_clip": true. Such an entry is never a recording that has left
    input: taken for one, every indexed clip was inside itself (the first real build: 32 clips "cut of <its own stem> at
    0 s", and the bank left them all out)."""
    if not isinstance(entry, dict):
        return False
    video = entry.get("video")
    return entry.get("saved_clip") is True or (isinstance(video, str)
                                                and Path(video.replace("\\", "/")).parent.name.lower() == "marked")


def left_input(input_dir, lib_dir):
    """[(stem, length)] of the recordings in lib_dir's library.json whose file is no longer in input_dir (Dec 14): a saved
    clip inside one is still a cut of it. A saved clip's own entry is never one (saved_clip_entry, Dec 14 b). The length
    is the index's full_duration_s (else duration_s, else library.json's); None when none has one. A library.json or an
    index.json that is there and can't be read is an index.StateError (Dec 15), here, in known_files and in survey: read
    as empty, a cut of such a recording was taken for its own footage and the locks on it didn't count."""
    import index
    if lib_dir is None:
        return []
    stamp_of = times()[0]
    lib = index.read_library(lib_dir)
    here = videos_in(input_dir)
    out = []
    for stem, v in sorted((lib.get("videos") or {}).items()):
        path = v.get("video") if isinstance(v, dict) else None
        if (not path or stamp_of(stem) is None or saved_clip_entry(v)
                or any(same_path(path, p) or p.stem == stem for p in here)):
            continue
        idx = index.read_index(Path(lib_dir) / str(v.get("index") or f"{stem}/index.json")) or {}
        out.append((stem, real_length((idx.get("video") or {}).get("full_duration_s"))
                    or real_length((idx.get("video") or {}).get("duration_s")) or real_length(v.get("duration_s"))))
    return out


def origin(clip, input_dir, lib_dir=None, others=()):
    """Where a saved clip's footage is, from the file names: {"clip" (stem), "path", "duration_s", "kind" ("cut", "own"
    or "none"), "recording", "from_s", "pad_s", "why"}. A cut: its recording's stem, the recording's second where it
    starts, and pad_s (NAME_ERROR_S; 0 for a clip that is its recording, same name and length; Dec 14, Gemini #5: plus
    what the clip starts before the recording, as from_s is then 0). Own footage: the clip's stem from 0. None: why, in
    words. Fails closed: whatever can't be measured is no origin.

    The recordings are those in input_dir and (Dec 14, Gemini #4) those in lib_dir's library.json that have left it.
    others: folders (import-unsure, heldout) whose dated files are no recording to cut from but may show the same
    gameplay: a clip overlapping one, or near one whose length isn't read (a held-out file is never opened), has no
    origin."""
    import index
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
    inside, partial, unsure, elsewhere = [], [], [], []
    recs = [(rec.stem, lambda rec=rec: duration_of(rec)) for rec in videos_in(input_dir)]
    recs += [(stem, lambda n=n: n) for stem, n in left_input(input_dir, lib_dir)]
    for folder in others:
        for f in videos_in(folder):
            f_end = stamp_of(f.name)
            if f_end is None:
                continue
            held = index.off_limits(f) is not None
            f_len = None if held else duration_of(f)
            where = f"{f.name} in {Path(folder).name}" + (" (held out: never opened, so its length isn't read)" if held
                                                         else " (its length can't be read)" if f_len is None else "")
            if f_len is None:
                if start - pad < f_end < end + timedelta(seconds=max_file_s) + pad:
                    elsewhere.append(where)
            elif min(end, f_end) - max(start, f_end - timedelta(seconds=f_len)) > -pad:
                elsewhere.append(where)
    for stem, length_of in recs:
        rec_end = stamp_of(stem)
        if rec_end is None:
            continue                                   # not a PS5 recording (test1.webm): it has no time to compare
        rec_len = length_of()
        if rec_len is None:
            # Its start is unknown, up to MAX_FILE_S before its end: near the clip, it may hold it
            if start - pad < rec_end < end + timedelta(seconds=max_file_s) + pad:
                unsure.append(stem)
            continue
        rec_start = rec_end - timedelta(seconds=rec_len)
        if min(end, rec_end) - max(start, rec_start) <= -pad:
            continue                                   # apart, by more than the names can be off
        if start >= rec_start - pad and end <= rec_end + pad:
            inside.append((stem, rec_start, rec_len))
        else:
            a = max(start, rec_start)
            b = min(end, rec_end)
            partial.append(f"{stem} (by the names, the clip's {clock(max(0.0, (a - start).total_seconds()))}-"
                           f"{clock(max(0.0, (b - start).total_seconds()))} are the recording's "
                           f"{clock(max(0.0, (a - rec_start).total_seconds()))}-"
                           f"{clock(max(0.0, (b - rec_start).total_seconds()))})")
    if unsure:
        return dict(out, why=f"the length of {', '.join(unsure)} in {input_dir} can't be read, so whether the clip is part of "
                             "it isn't known")
    if partial:
        return dict(out, why=f"it overlaps a recording in part, or is too near one to tell: {'; '.join(partial)}")
    if elsewhere:
        return dict(out, why=f"by the names it overlaps a file that is no recording to cut from, or is too near one to "
                             f"tell: {'; '.join(elsewhere)}")
    if len(inside) > 1:
        return dict(out, why=f"by the names it is inside more than one recording: {', '.join(s for s, _, _ in inside)}")
    if inside:
        stem, rec_start, rec_len = inside[0]
        same = stem == clip.stem and abs(rec_len - length) <= SAME_S
        early = max(0.0, (rec_start - start).total_seconds())      # cut off by from_s 0: the pad still covers it (#5)
        return dict(out, kind="cut", recording=stem, from_s=round(max(0.0, (start - rec_start).total_seconds()), 3),
                    pad_s=0.0 if same else round(NAME_ERROR_S + early, 3))
    return dict(out, kind="own", recording=clip.stem, from_s=0.0)


# --- Locks by time (Dec 14) ---
# A footage lock in _used_footage.json is (file stem, from_s, to_s). A saved clip and the recording it is part of are two
# names for the same gameplay, so a lock under one name must block the other. Every lock check reads the locks through
# lock_view: each span also goes onto every other known file whose span (by its name's time) overlaps it, NAME_ERROR_S
# wider on each side. The view is never written: footage_short.write_used refuses it (VIEW_KEY).

LOCK_FOLDERS = ("input", "marked", "import-unsure", "heldout")    # where a PS5 file of the owner's may be
VIEW_KEY = "_by_time"                                             # in a view of the locks only; never in the file


def same_path(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def real_path(path):
    """path as the file system spells it (Path.resolve: a relative path, a short 8.3 name such as RUNNER~1 or a link
    spelled out), to tell two spellings of one file apart from two files; the path as given when it can't be resolved."""
    try:
        return Path(path).resolve()
    except (OSError, RuntimeError, ValueError):
        return Path(path)


def lock_stem(video):
    """The file stem a lock's video names: "X", "X.webm" and "input\\X.webm" are all X."""
    p = Path(str(video).replace("\\", "/"))
    return p.stem if p.suffix.lower() in VIDEO_EXTS else p.name


def known_files(root, lib_dir=None, held_out=None):
    """(files, unread): every file a lock can be moved onto, and those that can't be placed in time. files: [{"stem",
    "where", "start", "end", "length"}] of the videos in root's input, marked, import-unsure and heldout folders whose
    name has a PS5 time and whose length ffprobe reads (duration_of), and of every recording in lib_dir's library.json
    (default root\\library) whose file is in none of them any more (it left input), by its index's full_duration_s (else
    library.json's duration_s); the paths are compared as the file system spells them, and a saved clip's own entry
    while a clip of its name is in marked is that clip (Dec 14 b: a clip was listed twice). unread: [{"file", "stem", "why"}] of the files with no time in their name, a length that
    can't be read, or held out (index.OFF_LIMITS, or held_out: never opened, so never probed). Nothing is guessed: a lock
    on an unread file stays under its own name only."""
    import index
    stamp_of, span_of, _ = times()
    root = Path(root)
    lib_dir = Path(lib_dir) if lib_dir is not None else root / "library"
    held = [Path(h) for h in (held_out if held_out is not None else index.OFF_LIMITS)]
    files, unread, here = [], [], []
    for folder in LOCK_FOLDERS:
        for p in videos_in(root / folder):
            here.append(p)
            where = f"{folder}\\{p.name}"
            if stamp_of(p.name) is None:
                unread.append({"file": where, "stem": p.stem, "why": "no PS5 time in its name, so when it was played "
                                                                     "isn't known"})
                continue
            if any(same_path(h, p.parent) or Path(h).resolve() in p.resolve().parents for h in held):
                unread.append({"file": where, "stem": p.stem, "why": "held out: never opened, so its length isn't read"})
                continue
            length = duration_of(p)
            if length is None:
                unread.append({"file": where, "stem": p.stem, "why": "its length can't be read (ffprobe)"})
                continue
            start, end = span_of(p.stem, length)
            files.append({"stem": p.stem, "where": where, "start": start, "end": end, "length": float(length)})
    lib = index.read_library(lib_dir)
    real_here = {os.path.normcase(str(real_path(p))) for p in here}
    in_marked = {p.stem for p in here if p.parent.name.lower() == "marked"}
    for stem, v in sorted((lib.get("videos") or {}).items()):
        path = v.get("video") if isinstance(v, dict) else None
        if (not path or stamp_of(stem) is None or any(same_path(path, p) for p in here)
                or os.path.normcase(str(real_path(path))) in real_here
                or saved_clip_entry(v) and stem in in_marked):
            continue                       # still in a folder above (read there, however its path is spelled: Dec 14 b,
                                           # a saved clip was listed twice), or not a PS5 recording (test1)
        idx = index.read_index(lib_dir / str(v.get("index") or f"{stem}/index.json")) or {}
        length = (real_length((idx.get("video") or {}).get("full_duration_s"))
                  or real_length((idx.get("video") or {}).get("duration_s")) or real_length(v.get("duration_s")))
        where = f"library: {stem} (its file {path} isn't in {', '.join(LOCK_FOLDERS)})"
        if length is None:
            unread.append({"file": where, "stem": stem, "why": "no length in its index or library.json"})
            continue
        start, end = span_of(stem, length)
        files.append({"stem": stem, "where": where, "start": start, "end": end, "length": length})
    return files, unread


def real_length(value):
    """value as a length in seconds when it is a finite number above 0, else None."""
    if isinstance(value, bool):
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if math.isfinite(seconds) and seconds > 0 else None


def same_file(f, g):
    """One file seen twice (a recording copied to input and marked): the same name and the same length."""
    return f["stem"] == g["stem"] and abs(f["length"] - g["length"]) <= SAME_S


def by_time(spans, files, pad_s=NAME_ERROR_S):
    """(moved, unplaced): moved is [(stem, from_s, to_s)], each lock span's seconds in every other file of files whose
    span overlaps them (by the names' times), NAME_ERROR_S wider on each side and inside that file; the same file in
    another folder gets nothing. unplaced: the spans' videos no file of files is. pad_s: 0 only where the seconds are no
    lock (watch.py's drafts, Dec 23): a lock always keeps its room."""
    pad = timedelta(seconds=pad_s)
    named = {}
    for f in files:
        named.setdefault(f["stem"], []).append(f)
    out, unplaced = [], []
    for span in spans:
        try:
            video, a, b = span[0], float(span[1]), float(span[2])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if not (math.isfinite(a) and math.isfinite(b)):
            continue
        sources = named.get(lock_stem(video))
        if not sources:
            unplaced.append(video)
            continue
        for src in sources:
            t0, t1 = src["start"] + timedelta(seconds=a), src["start"] + timedelta(seconds=b)
            for f in files:
                if same_file(f, src) or not (t0 - pad < f["end"] and f["start"] < t1 + pad):
                    continue
                x = max(0.0, (t0 - f["start"]).total_seconds() - pad_s)
                y = min(f["length"], (t1 - f["start"]).total_seconds() + pad_s)
                if y > x:
                    out.append((f["stem"], round(x, 3), round(y, 3)))
    return list(dict.fromkeys(out)), list(dict.fromkeys(unplaced))


def lock_view(used, root, lib_dir=None, files=None):
    """_used_footage.json's record as the lock checks read it: a copy in which every entry's spans (posted, rendered and
    rejected alike) also hold by_time's moved spans, so every check that matches a lock by name sees it under every
    file of that gameplay. used[VIEW_KEY]: {"moved", "onto" {stem: spans}, "unplaced", "unread"}. Never written back
    (footage_short.write_used refuses it). A view given again is returned as it is."""
    if used.get(VIEW_KEY):
        return used
    if files is None:
        files, unread = known_files(root, lib_dir)
    else:
        unread = []
    out = copy.deepcopy(used)
    onto, unplaced = {}, []
    for key in ("shorts", "rejected"):
        for e in out.get(key) or []:
            if not isinstance(e, dict) or not isinstance(e.get("spans"), list):
                continue
            moved, missing = by_time(e["spans"], files)
            unplaced += missing
            for stem, x, y in moved:
                if [stem, x, y] not in e["spans"]:
                    e["spans"].append([stem, x, y])
                    onto[stem] = onto.get(stem, 0) + 1
    out[VIEW_KEY] = {"moved": sum(onto.values()), "onto": onto, "unplaced": list(dict.fromkeys(unplaced)),
                     "unread": unread}
    return out


def never_view(never, root, lib_dir=None, files=None):
    """The bank's never-shown list ([{"id", "video", "start_s", "end_s", "why"}]) with each moment also under every
    other file of that gameplay (by_time), as the lock checks read it."""
    if files is None:
        files, _ = known_files(root, lib_dir)
    out = list(never or [])
    for n in never or []:
        try:
            moved, _ = by_time([(n["video"], n["start_s"], n["end_s"])], files)
        except (KeyError, TypeError):
            continue
        out += [dict(n, video=stem, start_s=x, end_s=y, by_time_of=n["video"]) for stem, x, y in moved]
    return out


def stale_own_index(video_path):
    """Why the index of a saved clip, made under its own name when it was its own footage (bank.py build), must not be
    used any more, or None (Dec 14, Gemini #3). A clip in a marked folder that is now a cut of a recording (the recording
    copied to input since, or the owner's _sources.json line) shows moments its recording's index already has, so the
    bank, the meme finder and the library leave its own index out; so does one with no place now (it can't be made into
    a Short). A file elsewhere, or a clip still of its own footage: None."""
    p = Path(str(video_path))
    kind, place = own_index_now(p)
    if kind == "own":
        return None
    if kind == "cut":
        return f"{p.name} is a cut of {place['recording']} now (from {place['from_s']:g} s): its recording's index is used"
    return f"{p.name} has no place now: {place.get('reason') or place['why']}"


def own_index_now(video_path):
    """(kind_of, footage_place) of an indexed video now: a file that isn't in a marked folder is its own ("own", None)."""
    p = Path(str(video_path))
    if p.parent.name.lower() != "marked":
        return "own", None
    import make_short
    place = make_short.footage_place(p, p.parent.parent)
    return kind_of(place, p.stem), place


def cut_of(video_path):
    """The recording (its stem) a saved clip is a cut of now, or None: a clip of its own footage, one with no place, and any
    file that isn't in a marked folder are a cut of nothing."""
    kind, place = own_index_now(video_path)
    return place["recording"] if kind == "cut" else None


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
    have = index.read_library(lib_dir).get("videos") or {}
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
