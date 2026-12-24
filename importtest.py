"""Checks for import_ps5.py: copying the PS5's recordings and saved clips off the stick (Nov 30). Standard library only;
made-up files in temp folders and stand-ins for ffprobe (their lengths), the 10 s wait and the read of a file's end, so
nothing needs the stick. One check (R2#5) makes a tiny real .webm with ffmpeg, to show the real end read tells a whole
video from one whose end is still zeros.

  .\\.venv\\Scripts\\python.exe importtest.py
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import import_ps5
import index
import testkit

CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


def gta(stamp, ext=".webm"):
    return f"Grand Theft Auto VI_{stamp}{ext}"


# The 11 files from the stick on Nov 30, with their real lengths (ffprobe), and how they are sorted
NOV30 = {gta("20261128154639"): 522.755562, gta("20261128224326"): 124.891429, gta("20261128234021"): 489.655843,
         gta("20261129115739"): 299.649343, gta("20261129122953"): 1799.9315, gta("20261130000704"): 899.765562,
         gta("20261130123903"): 179.979796, gta("20261130125610"): 899.64875, gta("20261130130044"): 93.726968,
         gta("20261130131254"): 655.805125, gta("20261130132425"): 112.662546}
NOV30_SAVES = {gta("20261129115739"), gta("20261129122953"), gta("20261130000704"), gta("20261130123903"),
               gta("20261130125610")}                  # 5:00, 30:00, 15:00, 3:00, 15:00: unsure until Dec 1, now clips


def stick(tmp, files, extra=()):
    """A made-up stick under tmp: PS5\\CREATE\\Video Clips\\Grand Theft Auto VI\\<files>, each a few bytes; extra: other
    relative paths (screenshots...)."""
    clips = Path(tmp) / "stick" / "PS5" / "CREATE" / "Video Clips" / "Grand Theft Auto VI"
    clips.mkdir(parents=True, exist_ok=True)
    for n, name in enumerate(files):
        (clips / name).write_bytes(b"x" * (100 + n))
    for rel in extra:
        p = Path(tmp) / "stick" / "PS5" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"a picture")
    return Path(tmp) / "stick" / "PS5"


def lengths(table):
    """A stand-in for ffprobe: the length of a file by its name; ValueError for one not in the table."""
    def probe(path):
        if Path(path).name not in table:
            raise ValueError("ffprobe can't read its length")
        return table[Path(path).name]
    return probe


def snapshot(folder):
    """Every file under folder: its name, size, modified time and SHA-256."""
    out = {}
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(folder))] = (st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
    return out


def quiet(*a):
    pass


# Stand-ins for the 10 s wait and the read of a file's end (R2#5): the files here are a few made-up bytes, not videos.
# r2_5_... checks that production gets the real ones.
FAST = {"tail": lambda path, duration: None, "sleep": lambda seconds: None}


@check
def the_nov30_files_sort_into_recordings_and_unsure_and_none_is_guessed():
    """The 11 files of Nov 30: none lies inside another's time, so nothing is a clip by that; the 5 that are exactly 3, 5,
    15, 15 and 30 min long (a "Save recent gameplay" length) are clips and go to marked (Dec 1, the owner: they are their
    saves; until then they were unsure); the other 6 (1:33-10:55, not a saved length) are recordings, like the 33 already
    in input; none is unsure"""
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, NOV30)
        s = import_ps5.run(src, root=Path(tmp) / "gta", **FAST, probe=lengths(NOV30), free=lambda r: 100 * 1024 ** 3,
                           log=quiet)
        got = {kind: sorted(line.split(" (")[0] for line in s[kind]) for kind in ("clip", "recording", "unsure")}
        placed = {kind: sorted(p.name for p in (Path(tmp) / "gta" / folder).iterdir())
                  for kind, folder in (("clip", "marked"), ("recording", "input"), ("unsure", "import-unsure"))
                  if (Path(tmp) / "gta" / folder).is_dir()}
    return (got["unsure"] == [] and set(got["clip"]) == NOV30_SAVES
            and set(got["recording"]) == set(NOV30) - NOV30_SAVES
            and placed.get("clip") == sorted(NOV30_SAVES) and placed.get("recording") == got["recording"]
            and "unsure" not in placed), (got, placed)


@check
def a_clip_is_inside_a_recording_or_a_short_saved_length():
    """A file whose time lies inside a longer file's (a recording in this import or already in input) is a saved clip
    when it is a saved length; so is one exactly 30 s long. A short file of another length is unsure, and so is a video
    whose name has no PS5 time. R2#6 (the owner's rule, Nov 30) changed three answers here, nothing else: a file inside
    another that isn't a saved length (45 s, 120 s) is unsure, not a clip; and the 15:00 file that holds a clip is
    unsure, not a recording. Dec 1 (the owner) changed one: that 15:00 file is a clip (a "Save recent gameplay" save)"""
    files = {gta("20261130131254"): 655.8,             # 13:01:58-13:12:54, a recording
             gta("20261130130500"): 45.0,              # 13:04:15-13:05:00, inside it, not a saved length: unsure
             gta("20261130140000"): 29.96,             # alone, 30 s: a clip
             gta("20261130141500"): 899.7,             # 14:00:00-14:15:00, 15 min, holds the next one: a clip (Dec 1)
             gta("20261130141000"): 59.98,             # inside it and 60 s: a clip
             gta("20261130150000"): 39.7,              # alone, 39.7 s: unsure
             "my clip.webm": 30.0}                     # no PS5 time: unsure
    known = gta("20261130120000")                      # already in input: 11:30:00-12:00:00
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, list(files) + [gta("20261130115500")], extra=["CREATE/Screenshots/x/shot.jpg"])
        (Path(tmp) / "gta" / "input").mkdir(parents=True)
        (Path(tmp) / "gta" / "input" / known).write_bytes(b"old")
        table = {**files, known: 1800.0, gta("20261130115500"): 120.0}   # 11:53-11:55, inside the known one: unsure
        s = import_ps5.run(src, root=Path(tmp) / "gta", **FAST, probe=lengths(table), free=lambda r: 100 * 1024 ** 3,
                           log=quiet)
    kind = {line.split(" (")[0]: k for k in ("clip", "recording", "unsure") for line in s[k]}
    return (kind == {gta("20261130131254"): "recording", gta("20261130130500"): "unsure", gta("20261130140000"): "clip",
                     gta("20261130141500"): "clip", gta("20261130141000"): "clip", gta("20261130150000"): "unsure",
                     "my clip.webm": "unsure", gta("20261130115500"): "unsure"}
            and s["screenshots"] == 1 and s["not_ps5"] == ["my clip.webm"]), (kind, s["screenshots"], s["not_ps5"])


@check
def it_never_changes_the_stick_and_copies_each_file_once():
    """Nothing on the stick (or the --from folder) is deleted, renamed, changed or added: every file's name, size, time
    and SHA-256 are the same after two runs. The second run copies nothing (the record says what was copied, written
    whole); a file copied before is skipped even after it was moved out of the folder it went to. R2#10 (Nov 30): the
    "written whole" part looked for import_record.json.tmp (the temp file is import_record.tmp) after the temp folder was
    gone, so it couldn't fail; now no temp file is left after a run, and a third run whose record write breaks half way
    (whatever its temp file is called: testkit.half_written, Dec 15) stops with the error and leaves the record of the
    first two whole"""
    files = {gta("20261130131254"): 655.8, gta("20261130130500"): 30.0}      # 30 s inside it: a clip (R2#6: was 45 s)
    third = gta("20261130140000")
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files, extra=["CREATE/Screenshots/x/shot.jpg"])
        before = snapshot(src)
        root = Path(tmp) / "gta"
        first = import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, log=quiet)
        (root / "marked" / gta("20261130130500")).unlink()        # the owner moved it on, or deleted it
        second = import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, log=quiet)
        after = snapshot(src)
        rec = json.loads((root / "import_record.json").read_text(encoding="utf-8"))
        copied = (root / "input" / gta("20261130131254")).read_bytes() == (Path(src) / "CREATE" / "Video Clips" /
                                                                          "Grand Theft Auto VI" / gta("20261130131254")).read_bytes()
        temps = sorted(p.name for p in root.glob("*.tmp"))
        (Path(src) / "CREATE" / "Video Clips" / "Grand Theft Auto VI" / third).write_bytes(b"y" * 120)
        with testkit.half_written("import_record.json") as written:
            try:
                import_ps5.run(src, root=root, **FAST, probe=lengths({**files, third: 29.9}),
                               free=lambda r: 100 * 1024 ** 3, log=quiet)
                broke = "no error"
            except (OSError, import_ps5.ImportStop) as e:
                broke = str(e)
        kept = [e["name"] for e in import_ps5.read_record(root / "import_record.json")["files"]]
    return (before == after and len(first["clip"]) == 1 and len(first["recording"]) == 1 and second["clip"] == []
            and second["recording"] == [] and len(second["copied_before"]) == 2 and len(rec["files"]) == 2 and copied
            and temps == [] and "the disk is full" in broke and len(written) == 1 and sorted(kept) == sorted(files)), (
        first, second, rec, temps, broke, kept)


@check
def a_half_copied_file_is_never_seen_under_its_real_name():
    """Each file is copied as <name>.importing and renamed only when whole (its size matches). A copy that breaks off
    (the stick pulled out, Ctrl+C) leaves nothing under the real name, the next run copies it again, and no program
    here reads a .importing file: marked mode, bank.py's new recordings, index.py and /launch list .webm, .mp4, .mkv
    and .mov only"""
    import bank
    import meme_marked
    files = {gta("20261130131254"): 655.8}
    calls = []

    def breaks(src, dst):
        calls.append(Path(dst).name)
        Path(dst).write_bytes(Path(src).read_bytes()[:10])
        raise KeyboardInterrupt
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files)
        root = Path(tmp) / "gta"
        try:
            import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, copy=breaks,
                           log=quiet)
            stopped = False
        except KeyboardInterrupt:
            stopped = True
        left = sorted(p.name for p in (root / "input").iterdir())
        rec = import_ps5.read_record(root / "import_record.json")
        # A .importing file sitting in the folders: every lister passes it by
        lone = root / "input" / (gta("20261130120000") + import_ps5.TEMP_SUFFIX)
        lone.write_bytes(b"half")
        (root / "marked").mkdir()
        (root / "marked" / lone.name).write_bytes(b"half")
        seen = (meme_marked.videos_in(root / "input") + meme_marked.videos_in(root / "marked")
                + bank.new_recordings(root / "input", root / "library"))
        lone.unlink()
        again = import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, log=quiet)
        whole = (root / "input" / gta("20261130131254")).stat().st_size
    return (stopped and calls == [gta("20261130131254") + import_ps5.TEMP_SUFFIX] and left == [] and rec["files"] == []
            and seen == [] and Path(lone.name).suffix.lower() not in index.VIDEO_EXTS
            and len(again["recording"]) == 1 and whole == 100), (stopped, calls, left, rec, seen, again)


@check
def it_checks_the_free_space_first_and_never_writes_over_a_file():
    """With too little free space nothing is copied and it says how much is needed; a file already in input, marked or
    import-unsure (copied by hand) is skipped and never written over"""
    files = {gta("20261130131254"): 655.8, gta("20261130132425"): 112.7}
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files)
        root = Path(tmp) / "gta"
        try:
            import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 1024 ** 3, log=quiet)
            full = "copied"
        except import_ps5.ImportStop as e:
            full = str(e)
        nothing = not (root / "input").exists() or not any((root / "input").iterdir())
        (root / "input").mkdir(parents=True, exist_ok=True)
        (root / "input" / gta("20261130132425")).write_bytes(b"the owner's own copy")
        s = import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, log=quiet)
        kept = (root / "input" / gta("20261130132425")).read_bytes()
    return ("GB free" in full and nothing and len(s["recording"]) == 1 and len(s["already_there"]) == 1
            and kept == b"the owner's own copy"), (full, s)


@check
def it_finds_the_stick_by_its_ps5_folder_and_a_damaged_record_stops_it():
    """The stick is the one drive with a PS5 folder at its top; none or two is an error that says to use --from. A
    record that can't be read stops the import before anything is copied (read as empty, it would copy everything
    again). A dry run copies nothing and writes no record"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("C", "E", "F"):
            (t / d).mkdir()
        (t / "E" / "PS5").mkdir()
        one = import_ps5.find_stick([t / "C", t / "E"])
        (t / "F" / "PS5").mkdir()
        errors = []
        for drives in ([t / "C"], [t / "C", t / "E", t / "F"]):
            try:
                import_ps5.find_stick(drives)
            except import_ps5.ImportStop as e:
                errors.append(str(e))
        files = {gta("20261130131254"): 655.8}
        src = stick(tmp, files)
        root = t / "gta"
        dry = import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 0, dry_run=True, log=quiet)
        dry_clean = not (root / "input").exists() and not (root / "import_record.json").exists()
        root.mkdir(parents=True, exist_ok=True)
        (root / "import_record.json").write_text("{not json", encoding="utf-8")
        try:
            import_ps5.run(src, root=root, **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3, log=quiet)
            damaged = "copied"
        except index.StateError as e:
            damaged = str(e)
        untouched = not (root / "input").exists()
    return (one == t / "E" / "PS5" and len(errors) == 2 and "no drive" in errors[0] and "--from" in errors[1]
            and len(dry["recording"]) == 1 and dry_clean and "can't be read" in damaged and untouched), (
        one, errors, dry, damaged)


@check
def r2_4_two_videos_with_one_name_are_listed_never_copied_and_never_skipped_for_good():
    """R2#4 (Gemini's second review, Nov 30): two videos with the same name in different folders of the stick were sorted
    by name (classify() kept one answer for both), the second copy hit FileExistsError and stopped the whole import, and
    the record (by name alone) then skipped it for good. Now such a pair is found first and listed, neither is copied,
    the rest of the import goes on, and the next run lists them again. And a file the record holds is "copied before"
    only with the same size: another file under that name later (after the first was moved on) is copied"""
    one, other, later = gta("20261130131254"), gta("20261130132425"), gta("20261130140000")
    table = {one: 655.8, other: 112.7, later: 655.0}
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, [one, other])
        twin = Path(src) / "CREATE" / "Video Clips" / "Another Game" / one
        twin.parent.mkdir(parents=True)
        twin.write_bytes(b"z" * 300)
        root = Path(tmp) / "gta"
        kw = dict(root=root, **FAST, probe=lengths(table), free=lambda r: 100 * 1024 ** 3, log=quiet)
        runs = []
        for _ in range(2):
            try:
                runs.append(import_ps5.run(src, **kw))
            except Exception as e:
                runs.append(f"{type(e).__name__}: {e}")
        placed = sorted(p.name for d in ("input", "marked", "import-unsure") if (root / d).is_dir()
                        for p in (root / d).iterdir())
        # The owner moved the copied recording on; a new, different file comes off the stick under that same name
        clips = Path(src) / "CREATE" / "Video Clips" / "Grand Theft Auto VI"
        (root / "input" / other).unlink()
        (clips / other).write_bytes(b"n" * 999)
        try:
            again = import_ps5.run(src, **kw)
        except Exception as e:
            again = f"{type(e).__name__}: {e}"
        recopied = (root / "input" / other).is_file() and (root / "input" / other).stat().st_size == 999
    first, second = runs
    ok = (isinstance(first, dict) and isinstance(second, dict) and isinstance(again, dict)
          and any(one in d and "Another Game" in d for d in first.get("duplicates", []))
          and any(one in d for d in second.get("duplicates", [])) and one not in placed
          and [line.split(" (")[0] for line in first["recording"]] == [other]
          and second.get("copied_before") == [other] and recopied)
    return ok, (first, second, placed, again)


def media(folder, name, seconds=4.0):
    """A real tiny VP9 .webm with sound, as the PS5 records (made with ffmpeg)."""
    import subprocess
    out = Path(folder) / name
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s=160x90:r=30:d={seconds}", "-f",
                    "lavfi", "-i", f"sine=f=440:d={seconds}", "-c:v", "libvpx-vp9", "-deadline", "realtime", "-g", "30",
                    "-c:a", "libopus", "-shortest", str(out)], check=True, capture_output=True)
    return out


@check
def r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed():
    """R2#5 (Gemini's second review, Nov 30): a file still being copied INTO the stick's folder (Explorer gives it its
    whole size first and fills it in order) could be copied half empty and recorded as done for good; and one file's
    OSError ended the whole import. Now a file is copied only when its size and modified time have stayed the same for
    10 s (one wait for the whole run) and its picture decodes near its end (ffprobe); a file that fails either is listed
    and left for the next run, never recorded. A copy that fails with an OSError is listed and the import goes on (Ctrl+C
    still stops it). The production defaults are the real 10 s wait and the real ffprobe read, which tells a whole video
    from the same video with its end still zeros"""
    import inspect
    import time
    growing, half, breaks, fine = (gta("20261130131254"), gta("20261130132425"), gta("20261130133000"),
                                   gta("20261130134500"))
    table = {growing: 655.8, half: 112.7, breaks: 310.5, fine: 400.2}
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, list(table))
        clips = Path(src) / "CREATE" / "Video Clips" / "Grand Theft Auto VI"
        root = Path(tmp) / "gta"
        waits = []

        def wait(seconds):                 # the copy into the stick's folder goes on during the wait
            waits.append(seconds)
            with open(clips / growing, "ab") as f:
                f.write(b"more")

        def copy(a, b):
            if Path(a).name == breaks:
                raise OSError("the stick was pulled out")
            shutil.copyfile(a, b)
        tail = lambda path, d: "its picture stops at 50.1 s of 112.7 s" if Path(path).name == half else None
        s = import_ps5.run(src, root=root, probe=lengths(table), tail=tail, sleep=wait, copy=copy,
                           free=lambda r: 100 * 1024 ** 3, log=quiet)
        rec = [e["name"] for e in import_ps5.read_record(root / "import_record.json")["files"]]
        again = import_ps5.run(src, root=root, probe=lengths(table), tail=lambda p, d: None, sleep=lambda x: None,
                               free=lambda r: 100 * 1024 ** 3, log=quiet)
        whole = media(Path(tmp) / "real", "whole.webm")
        size = whole.stat().st_size
        filling = Path(tmp) / "real" / "filling.webm"
        filling.write_bytes(whole.read_bytes()[:size * 2 // 5] + bytes(size - size * 2 // 5))
        d = import_ps5.probe(whole)
        real = (import_ps5.tail_read(whole, d), import_ps5.tail_read(filling, d))
    defaults = inspect.signature(import_ps5.run).parameters
    return (rec == [fine] and [line.split(" (")[0] for line in s["recording"]] == [fine] and waits == [10.0]
            and any(growing in x for x in s["still_writing"]) and any(half in x and "50.1" in x for x in s["unreadable"])
            and any(breaks in x and "pulled out" in x for x in s["failed"])
            and sorted(line.split(" (")[0] for line in again["recording"]) == sorted([growing, half, breaks])
            and real[0] is None and isinstance(real[1], str)
            and defaults["sleep"].default is time.sleep and defaults["tail"].default is import_ps5.tail_read
            and import_ps5.SETTLE_S == 10.0), (s, rec, waits, again, real)


class Ffprobe:
    """import_ps5's subprocess, whose first `misses` answers about a file are empty (exit code 0 and nothing on stderr, as ffprobe
    gave them on Dec 24) or, with `few`, stop too early; the rest are the real ffprobe's. asked: {file name: how many times}."""
    def __init__(self, misses, few=False):
        import subprocess
        self.misses, self.few, self.asked = misses, few, {}
        self.real, self.TimeoutExpired = subprocess.run, subprocess.TimeoutExpired

    def run(self, args, **kw):
        import subprocess
        name = Path(args[-1]).name
        self.asked[name] = self.asked.get(name, 0) + 1
        if self.asked[name] > self.misses:
            return self.real(args, **kw)
        early = '{"frames": [{"best_effort_timestamp_time": "1.0"}], "format": {"start_time": "0.0"}}'
        return subprocess.CompletedProcess(args, 0, stdout=early if self.few else "", stderr="")


@check
def dec24_a_whole_file_that_ffprobe_answers_nothing_about_once_is_read_again():
    """Dec 24: ffprobe now and then answers nothing, or too little, about a whole file (3 of 248 reads of a real clip), and the
    import called it unreadable and left it on the stick. Now the end of a file, and its length, are read up to 3 times
    before that: one good answer is enough. A read that ran into the 5-minute limit isn't tried again"""
    import subprocess
    real, got = import_ps5.subprocess, {}
    with tempfile.TemporaryDirectory() as tmp:
        whole = media(tmp, "whole.webm")
        d = import_ps5.probe(whole)
        try:
            for name, few, misses in (("nothing once", False, 1), ("nothing twice", False, 2), ("too little once", True, 1)):
                import_ps5.subprocess = Ffprobe(misses, few)
                got[name] = (import_ps5.tail_read(whole, d), import_ps5.subprocess.asked[whole.name])
            import_ps5.subprocess = Ffprobe(2)
            got["length"] = (import_ps5.probe(whole), import_ps5.subprocess.asked[whole.name])
            slow = Ffprobe(0)

            def too_slow(args, **kw):
                slow.asked["slow"] = slow.asked.get("slow", 0) + 1
                raise subprocess.TimeoutExpired(args, 300)
            slow.run = too_slow
            import_ps5.subprocess = slow
            got["too slow"] = (import_ps5.tail_read(whole, d), slow.asked["slow"])
        except ValueError as e:
            got["stopped"] = str(e)
        finally:
            import_ps5.subprocess = real
    return (got.get("nothing once") == (None, 2) and got.get("nothing twice") == (None, 3)
            and got.get("too little once") == (None, 2) and got.get("length") == (d, 3)
            and "couldn't read" in str(got.get("too slow", ("",))[0]) and got["too slow"][1] == 1), got


@check
def dec24_a_broken_file_is_still_listed_after_three_reads_and_never_copied():
    """Dec 24: reading again never makes a broken file good. In one import with the real ffprobe, whose first answer about each file
    is empty: the whole file is copied, and the half-copied one (its end still zeros) and the one that is no video at all are
    listed as unreadable, not copied and not recorded, each after no more than 3 reads of its end or its length"""
    whole, half, junk = gta("20261130131254"), gta("20261130132425"), gta("20261130133000")
    real = import_ps5.subprocess
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "stick"
        size = media(src, whole).stat().st_size
        (src / half).write_bytes((src / whole).read_bytes()[:size * 2 // 5] + bytes(size - size * 2 // 5))
        (src / junk).write_bytes(b"not a video" * 50)
        root = Path(tmp) / "gta"
        import_ps5.subprocess = fake = Ffprobe(1)
        try:
            s = import_ps5.run(src, root=root, sleep=lambda x: None, free=lambda r: 100 * 1024 ** 3, log=quiet)
        finally:
            import_ps5.subprocess = real
        rec = [e["name"] for e in import_ps5.read_record(root / "import_record.json")["files"]]
        there = sorted(p.name for p in root.rglob("*.webm"))
    return (rec == [whole] and there == [whole] and s["failed"] == [] and len(s["unreadable"]) == 2
            and any(x.startswith(half) and "copied half" in x for x in s["unreadable"])
            and any(x.startswith(junk) and "length" in x for x in s["unreadable"])
            and fake.asked[junk] == 3 and fake.asked[half] <= 6), (s["unreadable"], rec, there, fake.asked)


@check
def r2_6_inside_another_is_a_clip_only_at_a_saved_length_and_a_saved_length_is_never_a_sure_recording():
    """R2#6 (Gemini's second review, Nov 30): "inside a longer file" made a clip of any length (a recording whose time is
    off by a clock change would go to marked); a 15:00 save that held a 30 s save was a recording, because "holds another
    file" was asked before the saved lengths; and any lone file of 15, 30 or 60 s was a clip, a manual recording of that
    length too. Now a file inside another is a clip only at a saved length (15/30/60 s or 3/5/15/30/60 min), else unsure;
    a file of a "Save recent gameplay" length is never a sure recording, even when it holds another (unsure until Dec 1;
    a clip since, the owner's saves); and a lone file of 15 s or 60 s is unsure: the owner's call, never a guess"""
    files = {gta("20261130131254"): 655.8,             # 13:01:58-13:12:54: a recording
             gta("20261130130500"): 45.0,              # inside it, 45 s: not a saved length
             gta("20261130131000"): 29.98,             # inside it, 30 s: a clip
             gta("20261130141500"): 899.7,             # 14:00:00-14:15:00, 15 min, holds the next
             gta("20261130141000"): 179.9,             # inside it, 3 min: a clip
             gta("20261130160000"): 15.0,              # alone, 15 s
             gta("20261130170000"): 59.9,              # alone, 60 s
             gta("20261130180000"): 30.1}              # alone, 30 s: a clip
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files)
        s = import_ps5.run(src, root=Path(tmp) / "gta", **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3,
                           log=quiet)
    kind = {line.split(" (")[0]: k for k in ("clip", "recording", "unsure") for line in s[k]}
    why = {line.split(" (")[0]: line for k in ("clip", "recording", "unsure") for line in s[k]}
    return (kind == {gta("20261130131254"): "recording", gta("20261130130500"): "unsure",
                     gta("20261130131000"): "clip", gta("20261130141500"): "clip", gta("20261130141000"): "clip",
                     gta("20261130160000"): "unsure", gta("20261130170000"): "unsure", gta("20261130180000"): "clip"}
            and "inside" in why[gta("20261130130500")] and gta("20261130141000") in why[gta("20261130141500")]), (
        kind, why)


@check
def dec1_4_a_save_recent_gameplay_length_goes_to_marked_and_a_lone_15_or_60_s_file_stays_unsure():
    """Dec 1 (the owner): a file of exactly 3, 5, 15 or 30 minutes (within 0.5 s) is the owner's "Save recent
    gameplay" save, taken right after a funny moment: it is a clip and goes to marked, alone or holding another file's
    time (until Dec 1: import-unsure). A lone 15 s or 60 s file still goes to import-unsure, a lone 30 s file to marked as
    before, and a file of any other length (20:00, 5:00.8) is a recording. 60:00 (Dec 1 b, the owner): a recording that
    hit the 1-hour limit, no longer a clip (dec1b_b_...)"""
    files = {gta("20261201100300"): 179.98,            # alone, 3:00
             gta("20261201101000"): 299.65,            # alone, 4:59.65: 5 min within 0.5 s
             gta("20261201113000"): 899.7,             # 15:00, holds the next one
             gta("20261201112900"): 30.0,              # inside it, 30 s: a clip
             gta("20261201130000"): 1799.93,           # alone, 30:00
             gta("20261201150000"): 3600.2,            # alone, 60:00: a recording since Dec 1 b
             gta("20261201160000"): 15.0,              # alone, 15 s: unsure
             gta("20261201170000"): 59.9,              # alone, 60 s: unsure
             gta("20261201180000"): 30.1,              # alone, 30 s: a clip
             gta("20261201190000"): 1200.0,            # 20:00: a recording
             gta("20261201200000"): 300.8}             # 5:00.8, not within 0.5 s of 5 min: a recording
    clips = {gta(s) for s in ("20261201100300", "20261201101000", "20261201113000", "20261201112900", "20261201130000",
                              "20261201180000")}
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files)
        s = import_ps5.run(src, root=Path(tmp) / "gta", **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3,
                           log=quiet)
        marked = sorted(p.name for p in (Path(tmp) / "gta" / "marked").iterdir()) \
            if (Path(tmp) / "gta" / "marked").is_dir() else []
    kind = {line.split(" (")[0]: k for k in ("clip", "recording", "unsure") for line in s[k]}
    why = {line.split(" (")[0]: line for k in ("clip", "recording", "unsure") for line in s[k]}
    want = {**{n: "clip" for n in clips}, gta("20261201160000"): "unsure", gta("20261201170000"): "unsure",
            gta("20261201190000"): "recording", gta("20261201200000"): "recording", gta("20261201150000"): "recording"}
    return (kind == want and marked == sorted(clips) and "Save recent gameplay" in why[gta("20261201130000")]
            and gta("20261201112900") in why[gta("20261201113000")]), (kind, marked)


@check
def dec1b_b_a_60_minute_file_is_a_recording_that_hit_the_limit_and_3_to_30_minute_saves_stay_clips():
    """Dec 1 b (the owner): a file of exactly 60:00 (within 0.5 s) is a Start New Recording that hit the PS5's 1-hour
    limit: a recording, copied to input, alone or holding another file's time (from Dec 1 to then: a clip, to marked).
    Files of exactly 3, 5, 15 and 30 minutes are still "Save recent gameplay" saves in marked, a clip inside the 60:00
    recording is still a clip, and a lone 60 s file is still unsure"""
    files = {gta("20261202100000"): 3599.8,            # alone, 60:00: a recording
             gta("20261202120000"): 3600.3,            # 60:00, holds the next one: a recording
             gta("20261202113000"): 30.0,              # inside it, 30 s: a clip
             gta("20261202130300"): 180.1,             # 3:00: a clip
             gta("20261202131000"): 299.7,             # 5:00: a clip
             gta("20261202133000"): 900.2,             # 15:00: a clip
             gta("20261202141000"): 1799.9,            # 30:00: a clip
             gta("20261202150000"): 59.9}              # alone, 60 s: unsure
    with tempfile.TemporaryDirectory() as tmp:
        src = stick(tmp, files)
        s = import_ps5.run(src, root=Path(tmp) / "gta", **FAST, probe=lengths(files), free=lambda r: 100 * 1024 ** 3,
                           log=quiet)
        listed = {k: sorted(p.name for p in (Path(tmp) / "gta" / k).iterdir()) if (Path(tmp) / "gta" / k).is_dir()
                  else [] for k in ("input", "marked")}
    kind = {line.split(" (")[0]: k for k in ("clip", "recording", "unsure") for line in s[k]}
    why = {line.split(" (")[0]: line for k in ("clip", "recording", "unsure") for line in s[k]}
    recordings = sorted([gta("20261202100000"), gta("20261202120000")])
    clips = sorted(gta(x) for x in ("20261202113000", "20261202130300", "20261202131000", "20261202133000",
                                    "20261202141000"))
    want = {**{n: "recording" for n in recordings}, **{n: "clip" for n in clips}, gta("20261202150000"): "unsure"}
    return (kind == want and listed == {"input": recordings, "marked": clips}
            and all("1-hour" in why[n] for n in recordings)), (kind, listed, why)


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
