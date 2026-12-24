"""Copy the PS5's recordings and saved clips off the USB stick, each to where it goes (Nov 30). Standard library and
ffprobe only.

  .\\.venv\\Scripts\\python.exe import_ps5.py                    find the stick (a drive with a PS5 folder), copy what is new
  .\\.venv\\Scripts\\python.exe import_ps5.py --from <folder>    copy from that folder instead (a copy of the stick's PS5 folder)
  .\\.venv\\Scripts\\python.exe import_ps5.py --dry-run          say what it would do, copy nothing

Recordings and "Save recent gameplay" clips come off the PS5 onto one stick, mixed, with the same kind of name
("Grand Theft Auto VI_20261130125610.webm": the time the file was saved, IST). Each new one is copied to:

  C:\\AI\\gta\\marked          a saved clip (meme_short.py marked makes a Short of its last 25 s)
  C:\\AI\\gta\\input           a recording
  C:\\AI\\gta\\import-unsure   one it can't tell; listed, never guessed. Nothing reads this folder: move each file
                             to marked or input yourself.

How it tells them apart (measured on the 11 files of Nov 30 and the 33 already in input; docs/meme-shorts.md). A saved
length is 15, 30 or 60 s ("Save short video clip") or 3, 5, 15 or 30 min ("Save recent gameplay"), within 0.5 s:
  - a file exactly 60:00 long is a recording: a Start New Recording that stopped at the PS5's 1-hour limit (Dec 1 b, the
    owner; from Dec 1 to then it was a "Save recent gameplay" clip);
  - a file whose time lies inside a longer file's time is a clip saved while recording, when it is a saved length;
    inside another at any other length it is unsure (R2#6, Nov 30: any length was a clip);
  - a file exactly 30 s long is a clip: the owner's PS5 saves 30 s clips (set on Nov 30). A lone 15 s or 60 s file is
    unsure (R2#6: they were clips, and a manual recording of that length would have gone to marked);
  - a file exactly 3, 5, 15 or 30 min long is a clip, even when another file lies inside its time: the owner's "Save
    recent gameplay" saves, taken right after a funny moment (Dec 1, the owner; from R2#6 to then it was unsure, and
    before R2#6 a recording when it held another file). On Nov 30, 5 of the 11 were (3:00, 5:00, 15:00, 15:00, 30:00),
    and none of the 33 recordings in input;
  - a file that holds another file's time is a recording;
  - any other file up to 61 s is unsure (a short recording, or a clip of a part-full buffer);
  - any other file is a recording (the 33 in input are 0:40-29:14, none a whole number of minutes).

A new file is copied only when its size and modified time stayed the same for 10 s (one wait a run) and ffprobe decodes
its picture near its end (R2#5): a file still being copied into the folder is listed and left for the next run. ffprobe
sometimes answers nothing about a whole file, so it is asked up to 3 times before a file is called unreadable (Dec 24). Two
videos with one name are listed and neither is copied (R2#4). One file's error is listed; the rest go on.

It never deletes, renames or changes anything on the stick (or in --from): it only reads. Each file is copied under a
temporary name (<name>.importing, which no other program here reads: they take .webm, .mp4, .mkv and .mov only) and
renamed when the copy is whole, so nothing ever sees half a file. What it copied is kept in C:\\AI\\gta\\import_record.json
(written whole or not at all), so a file is copied once; a damaged record stops it, and nothing is copied. Screenshots
are skipped. It checks the free space first.
"""
import argparse
import os
import re
import shutil
import string
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import index

ROOT = Path(r"C:\AI\gta")
RECORD = ROOT / "import_record.json"
VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".mov")            # index.VIDEO_EXTS
PICTURE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".heic")
TEMP_SUFFIX = ".importing"                                # a copy in progress; no lister here reads it
STAMP = re.compile(r"_(\d{14})$")
SHORT_SAVES_S = (15.0, 30.0, 60.0)                       # "Save short video clip" lengths
CLIP_SAVE_S = 30.0                                        # the one the owner's PS5 saves (set on Nov 30): alone, a clip
LONG_SAVES_S = (180.0, 300.0, 900.0, 1800.0)            # "Save recent gameplay" lengths: clips (Dec 1)
RECORDING_LIMIT_S = 3600.0                                # a Start New Recording stops at 1 hour: a recording (Dec 1 b)
LENGTH_TOL_S = 0.5                                       # Nov 30: the saved lengths seen were 0.02-0.35 s short
SHORT_MAX_S = 61.0
INSIDE_SLACK_S = 1.0
SPACE_MARGIN = 2 * 1024 ** 3                              # left free on the laptop's disk after the copy
GB = 1024 ** 3


class ImportStop(Exception):
    """A problem with the whole import (no stick, too little space, a damaged record): nothing more is copied."""


def stamp_of(name):
    """When a PS5 file was saved, from its name (..._YYYYMMDDHHMMSS), or None."""
    m = STAMP.search(Path(name).stem)
    try:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S") if m else None
    except ValueError:
        return None


READS = 3                 # ffprobe now and then answers nothing about a whole file (Dec 24: 3 of 248 reads of a real clip),
                          # so a file is called unreadable only after this many reads


def probe(path):
    """A video's length in seconds (ffprobe), or ValueError when READS reads in a row can't tell it."""
    for _ in range(READS):
        done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                              capture_output=True, text=True)
        try:
            return float(done.stdout.strip())
        except ValueError:
            pass
    raise ValueError(f"ffprobe can't read its length ({done.stderr.strip()[:200] or 'no answer'})")


SETTLE_S = 10.0           # a file is copied only when its size and modified time stayed the same this long (R2#5)
TAIL_S = 3.0              # ...and its picture decodes in its last this many seconds,
TAIL_END_S = 1.5          # up to this close to its end
TAIL_TIMEOUT_S = 300.0    # ffprobe gives up after this (a 2-minute VP9 file reads in 0.2 s)


def tail_read(path, duration):
    """None when the file's picture decodes in its last TAIL_S seconds, to within TAIL_END_S of its end; else why not
    (R2#5, Nov 30). Explorer gives a file its whole size when a copy starts and fills it in order, so a file still being
    copied (or copied half) has its length in its header and only zeros at its end: its size alone can't tell. A read that
    says why not is done again, READS in all (Dec 24): one good read is enough, and a broken file fails every one."""
    for _ in range(READS):
        try:
            why = tail_once(path, duration)
        except subprocess.TimeoutExpired:                # not again: three such reads would take 15 minutes
            return f"ffprobe couldn't read its last {TAIL_S:g} s in {TAIL_TIMEOUT_S:g} s"
        if why is None:
            return None
    return why


def tail_once(path, duration):
    """One read of tail_read: None, or why not. A read that takes longer than TAIL_TIMEOUT_S raises TimeoutExpired."""
    import json
    at = max(0.0, float(duration) - TAIL_S)
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"{at:.3f}%", "-show_entries",
                           "frame=best_effort_timestamp_time:format=start_time", "-of", "json", str(path)],
                          capture_output=True, text=True, timeout=TAIL_TIMEOUT_S)
    try:
        got = json.loads(done.stdout or "{}")
    except ValueError:
        got = {}
    times = []
    for frame in got.get("frames") or []:
        try:
            times.append(float(frame.get("best_effort_timestamp_time")))
        except (TypeError, ValueError):
            pass
    try:
        start = float((got.get("format") or {}).get("start_time") or 0.0)
    except ValueError:
        start = 0.0
    end = start + float(duration)
    if not times:
        return (f"no picture decodes in its last {TAIL_S:g} s ({done.stderr.strip()[:120] or 'nothing read'}): still "
                "being copied, or copied half?")
    if max(times) < end - TAIL_END_S:
        return f"its picture stops at {max(times) - start:.1f} s of {duration:.1f} s: still being copied, or copied half?"
    return None


def drive_roots():
    """Every drive's root, A: to Z: on Windows."""
    if hasattr(os, "listdrives"):
        return [Path(d) for d in os.listdrives()]
    return [Path(f"{letter}:\\") for letter in string.ascii_uppercase]


def find_stick(drives=None):
    """The stick's PS5 folder: the one drive with a PS5 folder at its top. ImportStop when there is none or more than
    one (then --from says which)."""
    found = []
    for root in (drives if drives is not None else drive_roots()):
        try:
            if (Path(root) / "PS5").is_dir():
                found.append(Path(root) / "PS5")
        except OSError:                                    # an empty card reader, a drive that isn't ready
            continue
    if not found:
        raise ImportStop("no drive has a PS5 folder: plug in the stick (or give the folder with --from)")
    if len(found) > 1:
        raise ImportStop("more than one drive has a PS5 folder (" + ", ".join(map(str, found)) + "): say which with "
                         "--from")
    return found[0]


def scan(src):
    """(videos, pictures, others) under src, every folder down, sorted by name."""
    videos, pictures, others = [], [], []
    for folder, _, names in os.walk(src):
        for name in names:
            path = Path(folder) / name
            ext = path.suffix.lower()
            (videos if ext in VIDEO_EXTS else pictures if ext in PICTURE_EXTS else others).append(path)
    key = lambda p: (p.name, str(p))
    return sorted(videos, key=key), sorted(pictures, key=key), sorted(others, key=key)


def read_record(path=RECORD):
    """The record of what was copied ({"files": [...]}), empty when it isn't there. A damaged one is index.StateError:
    never read as empty, which would copy everything again."""
    return index.read_record(path, "files") or {"files": []}


def nearest(seconds, lengths):
    """The length in lengths that seconds is (within LENGTH_TOL_S), or None."""
    return next((n for n in lengths if abs(seconds - n) <= LENGTH_TOL_S), None)


def hms(seconds):
    seconds = int(round(seconds))
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else \
        f"{seconds // 60}:{seconds % 60:02d}"


def classify(new, known=()):
    """{key: (kind, why)} for the new files, kind "clip", "recording" or "unsure"; a file's key is its path on the stick
    ("path"), or its name when it has none (R2#4, Nov 30: keyed by name, two files with one name got one answer). new
    and known: [{name, duration, start, end}] (known: the recordings already in input). The rules are in the docstring
    at the top."""
    spans = list(new) + list(known)

    def inside(f):
        return next((o for o in spans if o is not f and o["duration"] > f["duration"] + 1.0
                     and o["start"] - timedelta(seconds=INSIDE_SLACK_S) <= f["start"]
                     and f["end"] <= o["end"] + timedelta(seconds=INSIDE_SLACK_S)), None)

    def holds(f):
        return next((o for o in spans if o is not f and f["duration"] > o["duration"] + 1.0
                     and f["start"] - timedelta(seconds=INSIDE_SLACK_S) <= o["start"]
                     and o["end"] <= f["end"] + timedelta(seconds=INSIDE_SLACK_S)), None)
    out = {}
    for f in new:
        key = str(f.get("path") or f["name"])
        d, span = f["duration"], f"{f['start']:%Y-%m-%d %H:%M:%S}-{f['end']:%H:%M:%S}"
        outer, inner = inside(f), holds(f)
        short, long_ = nearest(d, SHORT_SAVES_S), nearest(d, LONG_SAVES_S)
        saved = short or long_
        # R2#6 (Nov 30): inside another file is a clip only at a saved length; a lone file is a clip only at the owner's
        # save length (30 s since Nov 30). Dec 1: a "Save recent gameplay" length is a clip, even when it holds another.
        # Dec 1 b (the owner): exactly 60:00 is a Start New Recording that hit the PS5's 1-hour limit
        if nearest(d, (RECORDING_LIMIT_S,)):
            out[key] = ("recording", f"it is {hms(d)} long ({d:.2f} s): a Start New Recording that stopped at the PS5's "
                                     "1-hour limit" + (f" ({inner['name']} lies inside its time)" if inner else ""))
        elif outer and saved:
            out[key] = ("clip", f"its time ({span}) lies inside {outer['name']}'s and it is {d:.2f} s long, a saved "
                                f"length ({hms(saved) if saved >= 60 else f'{saved:g} s'}): a clip saved while recording")
        elif outer:
            out[key] = ("unsure", f"its time ({span}) lies inside {outer['name']}'s, but it is {d:.1f} s long, not a "
                                  "saved length: a clip, or a recording whose time is off (a clock change)?")
        elif short == CLIP_SAVE_S:
            out[key] = ("clip", f"it is {d:.2f} s long, the \"Save short video clip\" length your PS5 saves "
                                f"({CLIP_SAVE_S:g} s)")
        elif long_:
            # Dec 1 (the owner): these are their "Save recent gameplay" saves, taken right after a funny moment (until
            # then unsure: a recording that stopped at its limit would be the same length)
            out[key] = ("clip", f"it is {hms(d)} long ({d:.2f} s), a \"Save recent gameplay\" length: your save of what "
                                "you just played" + (f" ({inner['name']} lies inside its time)" if inner else ""))
        elif inner:
            out[key] = ("recording", f"{inner['name']} lies inside its time ({span})")
        elif short:
            out[key] = ("unsure", f"it is {d:.1f} s long, a \"Save short video clip\" length but not {CLIP_SAVE_S:g} s, "
                                  "the length your PS5 saves now: a short recording, or a clip saved before?")
        elif d <= SHORT_MAX_S:
            out[key] = ("unsure", f"it is only {d:.1f} s long but not a \"Save short video clip\" length: a short "
                                  "recording, or a clip of a part-full buffer?")
        else:
            out[key] = ("recording", f"it is {hms(d)} long, not a saved length, and inside no other file")
    return out


def copy_whole(src, dest, copy=shutil.copyfile):
    """src copied to dest under a temporary name, renamed to dest only when the copy is whole (its size matches). A
    dest that is already there is never written over. A copy that breaks off leaves nothing under dest's name."""
    tmp = dest.with_name(dest.name + TEMP_SUFFIX)
    try:
        copy(src, tmp)
        got, want = tmp.stat().st_size, Path(src).stat().st_size
        if got != want:
            raise OSError(f"the copy is {got} bytes and the file {want}")
        if dest.exists():
            raise FileExistsError(f"{dest} appeared during the copy: not written over")
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def run(src, root=ROOT, record_path=None, dry_run=False, probe=probe, free=None, copy=shutil.copyfile, log=print,
        tail=tail_read, sleep=time.sleep, settle_s=SETTLE_S):
    """Copy what is new under src to root's marked, input and import-unsure folders. Returns the summary dict.

    A new file is copied only when its size and modified time stayed the same for settle_s (one wait for the whole run)
    and tail() reads its picture near its end (R2#5, Nov 30: a file still being copied into the stick's folder could be
    copied half empty and recorded as done). One that fails either is listed and left for the next run. One file's
    OSError (a failed copy, a file that vanished) is listed and the import goes on; Ctrl+C still stops it."""
    src, root = Path(src), Path(root)
    if not src.is_dir():
        raise ImportStop(f"{src} is not a folder")
    dests = {"clip": root / "marked", "recording": root / "input", "unsure": root / "import-unsure"}
    record_path = Path(record_path or root / "import_record.json")
    rec = read_record(record_path)
    # Copied before: the same name AND size (R2#4, Nov 30: by name alone, another file under a name already copied was
    # skipped for good). An entry with no size, if any, still counts by its name
    done = {(e.get("name"), e.get("size")) for e in rec["files"]}
    done_names = {e.get("name") for e in rec["files"] if e.get("size") is None}
    videos, pictures, others = scan(src)
    summary = {"clip": [], "recording": [], "unsure": [], "copied_before": [], "already_there": [], "unreadable": [],
               "not_ps5": [], "duplicates": [], "still_writing": [], "failed": [], "screenshots": len(pictures),
               "other_files": len(others), "bytes": 0, "dry_run": dry_run}
    # Two videos with one name in different folders can't both go where they go (R2#4: the second copy stopped the
    # whole import with FileExistsError, and the record then skipped it for good): neither is copied, both are listed,
    # every run, until one is moved off the stick or copied by hand
    by_name = {}
    for v in videos:
        if not v.name.endswith(TEMP_SUFFIX):
            by_name.setdefault(v.name, []).append(v)
    twins = {n for n, ps in by_name.items() if len(ps) > 1}
    for n in sorted(twins):
        summary["duplicates"].append(f"{n}: {len(by_name[n])} files have this name (in " + ", ".join(
            str(p.parent) for p in by_name[n]) + "), so neither is copied: copy the one you want by hand, or move the "
            "other off the stick, and run again")
    failed = lambda name, e: summary["failed"].append(f"{name}: {type(e).__name__}: {e}")
    waiting = []                                         # [(file, (size, modified time))]: new, not looked at yet
    for v in videos:
        if v.name.endswith(TEMP_SUFFIX) or v.name in twins:
            continue
        try:
            st = v.stat()
        except OSError as e:
            failed(v.name, e)
            continue
        if (v.name, st.st_size) in done or v.name in done_names:
            summary["copied_before"].append(v.name)
            continue
        there = next((d / v.name for d in dests.values() if (d / v.name).exists()), None)
        if there is not None:
            summary["already_there"].append(f"{v.name} (in {there.parent})")
            continue
        waiting.append((v, (st.st_size, st.st_mtime_ns)))
    if waiting:                                          # one wait for them all, not one each
        log(f"  {len(waiting)} new file(s): waiting {settle_s:g} s to see that none is still being written ...")
        sleep(settle_s)
    new = []
    for v, before in waiting:
        try:
            st = v.stat()
        except OSError as e:
            failed(v.name, e)
            continue
        if (st.st_size, st.st_mtime_ns) != before:
            summary["still_writing"].append(f"{v.name}: it changed in the last {settle_s:g} s, so it is still being "
                                            "written there: not copied; run again when that copy has finished")
            continue
        end = stamp_of(v.name)
        try:
            duration = probe(v)
            why = tail(v, duration)
        except (ValueError, OSError) as e:
            summary["unreadable"].append(f"{v.name}: {e}")
            continue
        if why:
            summary["unreadable"].append(f"{v.name}: {why}")
            continue
        item = {"name": v.name, "path": v, "size": st.st_size, "duration": duration}
        if end is None:
            summary["not_ps5"].append(v.name)
            item.update(kind="unsure", why="its name has no PS5 time (..._YYYYMMDDHHMMSS), so it can't be placed")
        else:
            item.update(start=end - timedelta(seconds=duration), end=end)
        new.append(item)
    # The recordings already in input, for "inside a recording"
    known = []
    for p in sorted(dests["recording"].iterdir()) if dests["recording"].is_dir() else []:
        end = stamp_of(p.name)
        if end is None or p.suffix.lower() not in VIDEO_EXTS:
            continue
        try:
            d = probe(p)
        except (ValueError, OSError):
            continue
        known.append({"name": p.name, "duration": d, "start": end - timedelta(seconds=d), "end": end})
    kinds = classify([f for f in new if "kind" not in f], known)
    for f in new:
        if "kind" not in f:
            f["kind"], f["why"] = kinds[str(f["path"])]
    need = sum(f["size"] for f in new)
    have = free(root) if free else shutil.disk_usage(root if root.exists() else root.anchor).free
    if not dry_run and need + SPACE_MARGIN > have:
        raise ImportStop(f"the copy needs {need / GB:.1f} GB and {root.anchor} has {have / GB:.1f} GB free (with "
                         f"{SPACE_MARGIN / GB:.0f} GB to spare): free some space, nothing was copied")
    for f in new:
        dest = dests[f["kind"]] / f["name"]
        line = f"{f['name']} ({hms(f['duration'])}, {f['size'] / GB:.2f} GB): {f['why']}"
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            log(f"  copying {f['name']} to {dest.parent} ...")
            try:
                copy_whole(f["path"], dest, copy)
            except OSError as e:                             # listed; the rest go on (R2#5). Ctrl+C is not an OSError
                summary["failed"].append(f"{f['name']}: the copy failed ({type(e).__name__}: {e}); nothing is left "
                                         "under its name, and the next run tries it again")
                continue
            rec["files"].append({"name": f["name"], "size": f["size"], "duration_s": round(f["duration"], 3),
                                 "kind": f["kind"], "why": f["why"], "to": str(dest), "from": str(f["path"]),
                                 "copied": datetime.now().isoformat(timespec="seconds")})
            try:
                index.write_json(record_path, rec)          # after each file: a stop half way loses nothing
            except OSError as e:
                raise ImportStop(f"{f['name']} was copied to {dest.parent}, but {record_path.name} can't be written "
                                 f"({type(e).__name__}: {e}), so nothing more is copied; the record as it was is still "
                                 "whole") from None
        summary["bytes"] += f["size"]
        summary[f["kind"]].append(line)
    return summary


def report(s, root=ROOT, log=print):
    """The summary as plain lines."""
    verb = "would copy" if s["dry_run"] else "copied"
    log("")
    log(f"Saved clips ({len(s['clip'])}) {verb} to {Path(root) / 'marked'}:")
    log("".join(f"  - {x}\n" for x in s["clip"]).rstrip() or "  none")
    log(f"Recordings ({len(s['recording'])}) {verb} to {Path(root) / 'input'}:")
    log("".join(f"  - {x}\n" for x in s["recording"]).rstrip() or "  none")
    log(f"Unsure ({len(s['unsure'])}) {verb} to {Path(root) / 'import-unsure'} (nothing reads that folder; move each one "
        "yourself):")
    log("".join(f"  - {x}\n" for x in s["unsure"]).rstrip() or "  none")
    if s["unsure"]:
        log("  A clip:      Move-Item \"" + str(Path(root) / "import-unsure" / "<name>") + "\" " + str(Path(root) / "marked"))
        log("  A recording: Move-Item \"" + str(Path(root) / "import-unsure" / "<name>") + "\" " + str(Path(root) / "input"))
    log(f"Skipped: {len(s['copied_before'])} copied before, {len(s['already_there'])} already there, {s['screenshots']} "
        f"screenshot(s), {s['other_files']} other file(s), {len(s['unreadable'])} that can't be read, "
        f"{len(s['not_ps5'])} without a PS5 name")
    for x in s["already_there"] + s["unreadable"]:
        log(f"  - {x}")
    for key, title in (("still_writing", "Not copied yet, still being written"), ("failed", "Failed, tried again next run")):
        if s.get(key):
            log(f"{title} ({len(s[key])}):")
            for x in s[key]:
                log(f"  - {x}")
    if s.get("duplicates"):
        log(f"Not copied, two files with one name ({len(s['duplicates'])}):")
        for x in s["duplicates"]:
            log(f"  - {x}")
    log(f"{'Would copy' if s['dry_run'] else 'Copied'} {s['bytes'] / GB:.1f} GB. Nothing on the stick was changed.")


def main():
    import fastff
    fastff.use()
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="Copy new PS5 recordings and saved clips off the USB stick.")
    parser.add_argument("--from", dest="src", help="copy from this folder instead of the stick's PS5 folder")
    parser.add_argument("--dry-run", action="store_true", help="say what it would copy where; copy nothing")
    args = parser.parse_args()
    try:
        src = Path(args.src) if args.src else find_stick()
        print(f"From {src}")
        s = run(src, dry_run=args.dry_run)
    except (ImportStop, index.StateError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)
    report(s)


if __name__ == "__main__":
    main()
