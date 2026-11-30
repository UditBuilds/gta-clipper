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

How it tells them apart (measured on the 11 files of Nov 30 and the 33 already in input; docs/meme-shorts.md):
  - a file whose time lies inside a longer file's time is a clip saved while recording;
  - a file exactly 15, 30 or 60 s long (within 0.5 s) is a clip: "Save short video clip" makes those lengths;
  - a file that holds another file's time is a recording;
  - a file exactly 3, 5, 15, 30 or 60 min long is unsure: "Save recent gameplay" makes those lengths, and so can a
    recording that stops at its limit. On Nov 30, 5 of the 11 were (3:00, 5:00, 15:00, 15:00, 30:00), and none of the 33
    recordings in input;
  - any other file up to 61 s is unsure (a short recording, or a clip of a part-full buffer);
  - any other file is a recording (the 33 in input are 0:40-29:14, none a whole number of minutes).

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
LONG_SAVES_S = (180.0, 300.0, 900.0, 1800.0, 3600.0)     # "Save recent gameplay" lengths (and recording limits?)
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


def probe(path):
    """A video's length in seconds (ffprobe), or ValueError when it can't be read."""
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                          capture_output=True, text=True)
    try:
        return float(done.stdout.strip())
    except ValueError:
        raise ValueError(f"ffprobe can't read its length ({done.stderr.strip()[:200] or 'no answer'})") from None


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
        if outer:
            out[key] = ("clip", f"its time ({span}) lies inside {outer['name']}'s: a clip saved while recording")
        elif short:
            out[key] = ("clip", f"it is {d:.2f} s long, a \"Save short video clip\" length ({short:g} s)")
        elif inner:
            out[key] = ("recording", f"{inner['name']} lies inside its time ({span})")
        elif long_:
            out[key] = ("unsure", f"it is {hms(d)} long ({d:.2f} s), a \"Save recent gameplay\" length, and nothing "
                                        "overlaps its time to tell: a saved clip, or a recording that stopped at its "
                                        "limit?")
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


def run(src, root=ROOT, record_path=None, dry_run=False, probe=probe, free=None, copy=shutil.copyfile, log=print):
    """Copy what is new under src to root's marked, input and import-unsure folders. Returns the summary dict."""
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
               "not_ps5": [], "duplicates": [], "screenshots": len(pictures), "other_files": len(others), "bytes": 0,
               "dry_run": dry_run}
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
    new = []
    for v in videos:
        if v.name.endswith(TEMP_SUFFIX) or v.name in twins:
            continue
        if (v.name, v.stat().st_size) in done or v.name in done_names:
            summary["copied_before"].append(v.name)
            continue
        there = next((d / v.name for d in dests.values() if (d / v.name).exists()), None)
        if there is not None:
            summary["already_there"].append(f"{v.name} (in {there.parent})")
            continue
        end = stamp_of(v.name)
        try:
            duration = probe(v)
        except (ValueError, OSError) as e:
            summary["unreadable"].append(f"{v.name}: {e}")
            continue
        item = {"name": v.name, "path": v, "size": v.stat().st_size, "duration": duration}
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
            copy_whole(f["path"], dest, copy)
            rec["files"].append({"name": f["name"], "size": f["size"], "duration_s": round(f["duration"], 3),
                                 "kind": f["kind"], "why": f["why"], "to": str(dest), "from": str(f["path"]),
                                 "copied": datetime.now().isoformat(timespec="seconds")})
            index.write_json(record_path, rec)              # after each file: a stop half way loses nothing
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
