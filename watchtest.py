"""Checks for watch.py (Dec 23): which seconds it lets Gemini watch, when it starts a call, what it does with a note, and the page.

Everything is made up, in temporary folders: tiny videos, a made-up bank and records, a stand-in for agy (a small program that
writes notes and a trace) and for the local model. The real agy is never started here: watch.AGY is taken away below.

Usage:  .venv\\Scripts\\python.exe watchtest.py
"""
import atexit
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import index
import testkit
import watch

CHECKS = []
P = "Grand Theft Auto VI_"
VIDEOS = Path(tempfile.mkdtemp(prefix="watchtest-"))
atexit.register(shutil.rmtree, VIDEOS, ignore_errors=True)


def check(fn):
    CHECKS.append(fn)
    return fn


# --- A made-up world ---

def video(seconds, still=0):
    """A small moving picture with a tone; its last `still` seconds are one picture. Made once for each length."""
    path = VIDEOS / f"{seconds}-{still}.mp4"
    if not path.is_file():
        moving = seconds - still
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=192x108:r=10:d={moving}", "-f", "lavfi", "-i",
                        f"sine=440:d={seconds}", "-vf", f"tpad=stop_mode=clone:stop_duration={still}", "-t", str(seconds), "-c:v", "libx264",
                        "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "32k", str(path)], check=True)
    return path


SAVED = {"20261210120000": (100, 10), "20261210110000": (30, 0), "20261210100000": (30, 0), "20261210090000": (30, 0),
         "20261210080000": (40, 0), "20261210070000": (30, 0), "20261210060000": (30, 0)}
FREE, POSTED, REJECTED, NEVER, PART, CUT, NEW = SAVED
REC = "20261209100000"                                   # a recording of 60 s that ended at 10:00:00 on Dec 9


def moment(n, stem, a, b, peak, category="crash", score=5.0, **more):
    return {"id": f"m{n}", "video": P + stem, "path": "", "start_s": a, "end_s": b, "peak_s": peak, "category": category, "family": "main",
            "shelf": "action", "score": score, "payoff": {"tier": 3}, "label": {"text": f"moment {n}", "sure": True}, "status": "new", **more}


class World:
    """root with input, marked, shorts, bank and library, as watch.py reads them."""

    def __init__(self, saved=(FREE, POSTED, REJECTED, NEVER, PART), moments=None, watched=None):
        self.box = tempfile.TemporaryDirectory()
        self.root = root = Path(self.box.name) / "gta"
        for d in ("input", "marked", "shorts", "bank", "library", "review", "examples"):
            (root / d).mkdir(parents=True)
        shutil.copy(video(60), root / "input" / f"{P}{REC}.mp4")
        for s in saved:
            shutil.copy(video(*SAVED[s]), root / "marked" / f"{P}{s}.mp4")
        moments = moments if moments is not None else [moment(1, REC, 20, 30, 25)]
        for m in moments:
            m["path"] = str(root / "input" / f"{m['video']}.mp4")
        stems = [P + s for s in (REC, *saved) if s != NEW]
        self.json("bank/content_bank.json", {
            "moments": moments, "recordings": [{"stem": s, "duration_s": 30.0} for s in stems],
            "never_used": [{"id": "n1", "video": P + NEVER, "start_s": 0.0, "end_s": 30.0, "why": ["a body"]}]})
        self.json("library/library.json", {"version": 1, "videos": {}})
        self.json("shorts/_used_footage.json", {
            "shorts": [{"name": "one", "status": "posted", "spans": [[P + POSTED, 0.0, 30.0]]}],
            "rejected": [{"id": "r1", "spans": [[P + REJECTED, 0.0, 30.0]]}]})
        self.json("watched.json", {"watched": watched if watched is not None else [seen(PART, 0.0, 15.0)]})

    def json(self, name, data):
        (self.root / name).write_text(json.dumps(data), encoding="utf-8")

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def choose(self, count=10, **more):
        taken = watch.read_taken(self.root, examples=self.root / "examples")
        return watch.choose(count, self.root, taken=taken, log=lambda m: None, **more)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.box.cleanup()


def seen(stem, a, b, clip="2026-12-22/factory/001"):
    return {"video": P + stem, "start_s": a, "end_s": b, "day": "2026-12-22", "clip": clip, "result": "note"}


def spans(rows):
    return {r["video"][len(P):]: (r["start_s"], r["end_s"]) for r in rows}


def tree(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}


def overlaps(got, stem, a, b):
    return any(r["video"] == P + stem and r["start_s"] < b and a < r["end_s"] for r in got)


# --- 1. Choosing and cutting ---

@check
def no_posted_rejected_never_shown_or_watched_second_is_chosen():
    """five saved clips: one free, one posted, one rejected, one never to be shown, one watched up to 0:15: only the free one and
    what is left of the watched one are chosen, and the three others say why not"""
    with World() as w:
        got, out = w.choose()
    why = {r["video"][len(P):]: r["why"] for r in out}
    ok = (not any(overlaps(got, s, 0, 30) for s in (POSTED, REJECTED, NEVER)) and not overlaps(got, PART, 0, 15.0)
          and overlaps(got, PART, 16, 40) and overlaps(got, FREE, 80, 85)
          and "posted" in why[POSTED] and "rejected" in why[REJECTED] and "never shown" in why[NEVER])
    return ok, (spans(got), why)


@check
def a_lock_on_a_recording_counts_on_the_clip_saved_from_it():
    """seconds posted, or watched, under the recording's name are taken in the saved clip of the same minute too, by the times in
    the file names, and the reverse: a lock on the clip blocks the recording's moment; the owner's own line in _sources.json counts
    where the names say nothing"""
    clip = "20261209095950"                              # it ended 10 s before the recording did: its 0:00-0:30 is 0:20-0:50 there
    out = []
    for used, watched in (([[P + REC, 20.0, 50.0]], []), ([], [seen(REC, 20.0, 50.0)])):
        with World(saved=(), watched=watched, moments=[]) as w:
            shutil.copy(video(30), w.root / "marked" / f"{P}{clip}.mp4")
            w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": used}]})
            out.append(w.choose()[0])
    for used, watched in (([[P + clip, 0.0, 30.0]], []), ([], [seen(clip, 0.0, 30.0)])):        # the recording's 0:20-0:50
        with World(saved=(), watched=watched, moments=[moment(1, REC, 30, 40, 35)]) as w:
            shutil.copy(video(30), w.root / "marked" / f"{P}{clip}.mp4")
            w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": used}]})
            out.append(w.choose()[0])
    with World(saved=(), watched=[], moments=[]) as w:       # two saves of one minute, 10 s apart: one of them is posted
        for s in ("20261208100000", "20261208095950"):
            shutil.copy(video(30), w.root / "marked" / f"{P}{s}.mp4")
        data = w.read("bank/content_bank.json")
        data["recordings"] += [{"stem": P + s, "duration_s": 30.0} for s in ("20261208100000", "20261208095950")]
        w.json("bank/content_bank.json", data)
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + "20261208100000", 0.0, 30.0]]}]})
        out.append(w.choose()[0])
    with World(saved=(CUT,), watched=[], moments=[]) as w:
        w.json("marked/_sources.json", {f"{P}{CUT}.mp4": {"recording": P + REC, "from_s": 5}})
        free = spans(w.choose()[0])
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + REC, 5.0, 35.0]]}]})
        out.append(w.choose()[0])
    return out == [[]] * 6 and CUT in free, (out, free)


@check
def saved_clips_come_first_then_the_banks_best_new_moments():
    """saved clips newest first, one that was watched in part after the others, then the bank's new moments by its own order; a
    moment that is posted in part (its peak wasn't shown), and one whose peak was watched, are left out"""
    moments = [moment(1, REC, 2, 8, 7, score=1.0, category="stunt"), moment(2, REC, 28, 34, 31, score=9.0),
               moment(3, REC, 50, 58, 55, score=20.0, category="reaction")]
    with World(moments=moments, watched=[seen(PART, 0.0, 15.0)]) as w:
        first = [r["why"].split(":")[0] + r["video"][-6:] for r in w.choose()[0]]
        w.json("watched.json", {"watched": [seen(REC, 54.0, 56.0)]})
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + REC, 1.0, 3.0]]}]})
        later = [r["why"].split(":")[0] for r in w.choose()[0] if r["from"] == "bank"]
    want = ["your saved clip" + FREE[-6:], "your saved clip" + PART[-6:], "bank m3" + REC[-6:], "bank m2" + REC[-6:]]
    return first == want and later == ["bank m2"], (first, later)


@check
def a_clip_is_the_last_75_seconds_before_the_picture_freezes():
    """a saved clip of 100 s whose last 10 s are one still picture: 0:15 to 1:30 is chosen, no longer than 75 s; a clip that nobody
    can place in time, or that the bank doesn't know yet, is left out and says so"""
    with World(saved=(FREE, NEW), watched=[]) as w:
        shutil.copy(video(30), w.root / "marked" / "holiday.mp4")
        got, out = w.choose()
    a, b = spans(got)[FREE]
    why = {r["video"]: r["why"] for r in out}
    ok = abs(b - 90.0) < 0.6 and abs(b - a - 75.0) < 0.01 and "isn't known" in why["holiday"] and "bank.py build" in why[P + NEW]
    return ok, (spans(got), why)


@check
def what_a_draft_already_shows_is_left_out():
    """a script in examples that shows 6 s of a saved clip: the clip is left out and names the draft; one that shows 1 s of it doesn't
    count; neither does a render that was never posted lock it, but it is a draft too"""
    script = lambda s: {"title": "t", "lines": [{"say": "x", "beats": [{"file": f"marked/{P}{FREE}.mp4", "at": "0:40", "seconds": s}]}]}
    with World(saved=(FREE,), watched=[], moments=[]) as w:
        w.json("examples/my-draft.json", script(6))
        long = w.choose()
        w.json("examples/my-draft.json", script(1))
        short = w.choose()
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "made-one", "status": "rendered", "spans": [[P + FREE, 40.0, 46.0]]}]})
        made = w.choose()
    ok = long[0] == [] and "my-draft" in long[1][0]["why"] and len(short[0]) == 1 and made[0] == [] and "made-one" in made[1][0]["why"]
    return ok, (long, short, made)


@check
def a_doubtful_clip_says_maybe_story():
    """the index's line near the clip speaks of a mission: the chosen clip says MAYBE STORY, ask the owner; without such a line it
    doesn't"""
    with World(saved=(FREE,), watched=[], moments=[]) as w:
        folder = w.root / "library" / (P + FREE)
        folder.mkdir()
        (folder / "index.json").write_text(json.dumps({"segments": [{"notable": [{"t": 50.0, "text": "Mission prompt: drive the hunter home"}]}]}))
        yes = w.choose()[0][0]
        (folder / "index.json").write_text(json.dumps({"segments": [{"notable": [{"t": 50.0, "text": "A man laughs"}]}]}))
        no = w.choose()[0][0]
    return "MAYBE STORY, ask the owner" in watch.chosen_line(yes) and "MAYBE" not in watch.chosen_line(no), (yes, no)


@check
def the_cuts_are_small_have_sound_and_change_no_recording():
    """the chosen seconds are cut to 540p with sound, each as long as chosen; every recording and record is as it was, byte for byte;
    a second go cuts nothing again"""
    with World(saved=(FREE, PART)) as w:
        before = tree(w.root)
        rows, _ = w.choose()
        for n, r in enumerate(rows, 1):
            r["clip"] = f"{n:03d}"
        out = Path(w.box.name) / "clips"
        watch.cut(rows, out, log=lambda m: None)
        said = [subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0", str(p)],
                               capture_output=True, text=True).stdout.split() for p in sorted(out.iterdir())]
        times = {p.name: p.stat().st_mtime_ns for p in out.iterdir()}
        watch.cut(rows, out, log=lambda m: None)
        again = times == {p.name: p.stat().st_mtime_ns for p in out.iterdir()}
        same = tree(w.root) == before
    ok = (len(rows) == 3 and all(sorted(s) == ["audio", "video,960,540"] for s in said) and len(said) == 3 and same and again
          and all(abs(r["length_s"] - (r["end_s"] - r["start_s"])) < 0.3 and r["length_s"] <= 75.2 for r in rows))
    return ok, (rows, said, same, again)


@check
def the_record_is_by_file_and_seconds_and_a_damaged_one_stops_the_run():
    """the clips of an earlier run go in by file name (not by folder: a file is moved from import-unsure to marked) and seconds, once
    however often; a record that is cut short stops everything, and stays as it is"""
    with World(saved=(FREE,), watched=[], moments=[]) as w:
        (w.root / "watched.json").unlink()
        run = w.root / "review" / "2026-12-22" / "factory" / "clips"
        run.mkdir(parents=True)
        (run / "clips.json").write_text(json.dumps([{"clip": "007", "source": f"C:\\gta\\import-unsure\\{P}{FREE}.webm", "start_s": 15, "end_s": 90.5}]))
        added = [watch.seed(run / "clips.json", w.root) for _ in range(2)]
        rows, got = w.read("watched.json")["watched"], w.choose()
        (w.root / "watched.json").write_text('{"watched": [')
        try:
            w.choose()
            stopped = False
        except index.StateError:
            stopped = (w.root / "watched.json").read_text() == '{"watched": ['
    ok = (added == [1, 0] and rows[0]["video"] == P + FREE and rows[0]["clip"] == "2026-12-22/factory/007" and got[0] == []
          and "already watched" in got[1][0]["why"] and stopped)
    return ok, (added, rows, got, stopped)


def main():
    return testkit.run(CHECKS)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
