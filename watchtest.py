"""Checks for watch.py (Dec 23): which seconds it lets Gemini watch, when it starts a call, what it does with a note, and the page.

Everything is made up, in temporary folders: tiny videos, a made-up bank and records, a stand-in for agy (a small program that
writes notes and a trace) and for the local model. The real agy is never started here: watch.agy_command
refuses while the test guard is on.

Usage:  .venv\\Scripts\\python.exe watchtest.py
"""
import atexit
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import asks
import heavy
import index
import testkit
import watch
import watch_proof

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
            m["path"] = m["path"] or str(root / "input" / f"{m['video']}.mp4")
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
        taken = watch.read_taken(self.root, examples=self.root / "examples", posted=self.root / "posted_topics.json")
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
def never_shown_seconds_count_under_other_names():
    """seconds that may never be shown, or were rejected, written down under one save's name, are taken in the other save of that minute, and in
    the bank's moment of the recording; without them one of the two files is chosen"""
    other, out = {"a save": "20261208100000", "the recording": "20261209095950"}, {}      # the second is REC's 0:20-0:50
    for name, stem in other.items():
        for how in ("never", "rejected", "free"):
            with World(saved=(), watched=[], moments=[moment(1, REC, 30, 40, 35)] if name == "the recording" else []) as w:
                data = w.read("bank/content_bank.json")
                data["never_used"] = [{"id": "n1", "video": P + stem, "start_s": 0.0, "end_s": 30.0, "why": ["a body"]}] if how == "never" else []
                data["recordings"] += [{"stem": P + s, "duration_s": 30.0} for s in ("20261208100000", "20261208095950")]
                w.json("bank/content_bank.json", data)
                w.json("shorts/_used_footage.json", {"shorts": [], "rejected": [{"id": "r1", "spans": [[P + stem, 0.0, 30.0]]}] if how == "rejected" else []})
                for s in (stem, *(["20261208095950"] if name == "a save" else [])):
                    shutil.copy(video(30), w.root / "marked" / f"{P}{s}.mp4")
                out[name, how] = [r["video"][len(P):] for r in w.choose()[0]]
    want = {("a save", "free"): ["20261208100000"], ("the recording", "free"): ["20261209095950"]}
    return out == {k: want.get(k, []) for k in out}, out


@check
def the_same_gameplay_is_chosen_once_in_a_run():
    """a saved clip is chosen first; the same gameplay is then taken under every other name of it: the bank's moment in the recording it
    was cut from (placed by the names' times, or only by the owner's line), a second save of that minute, a second cut the owner placed;
    a moment elsewhere in that recording may still be chosen"""
    clip, out = "20261209095950", {}                     # by its name it is the recording's 0:20-0:50
    with World(saved=(), watched=[], moments=[moment(1, REC, 30, 40, 35)]) as w:
        shutil.copy(video(30), w.root / "marked" / f"{P}{clip}.mp4")
        out["by the names"] = w.choose()[0]
    for name, saved, moments in (("by the owner's line", (CUT,), [moment(1, REC, 15, 25, 20)]), ("two cuts he placed", (CUT, REJECTED), []),
                                 ("elsewhere", (CUT,), [moment(1, REC, 47, 57, 52)])):
        with World(saved=saved, watched=[], moments=moments) as w:
            w.json("shorts/_used_footage.json", {"shorts": []})
            w.json("marked/_sources.json", {f"{P}{CUT}.mp4": {"recording": P + REC, "from_s": 5}, f"{P}{REJECTED}.mp4": {"recording": P + REC, "from_s": 8}})
            out[name] = w.choose()[0]
    with World(saved=(), watched=[], moments=[]) as w:
        for s in ("20261208100000", "20261208095955"):
            shutil.copy(video(30), w.root / "marked" / f"{P}{s}.mp4")
        data = w.read("bank/content_bank.json")
        data["recordings"] += [{"stem": P + s, "duration_s": 30.0} for s in ("20261208100000", "20261208095955")]
        w.json("bank/content_bank.json", data)
        out["two saves of a minute"] = w.choose()[0]
    got = {k: [(r["video"][len(P):], r["start_s"], r["end_s"]) for r in v] for k, v in out.items()}
    return {k: len(v) for k, v in got.items()} == {"by the names": 1, "by the owner's line": 1, "two cuts he placed": 1, "elsewhere": 2,
                                                   "two saves of a minute": 1}, got


@check
def saved_clips_come_before_the_banks_other_moments():
    """after the bank's reaction: saved clips newest first, one that was watched in part after the others, then the bank's other new moments; a
    moment that is posted in part (its peak wasn't shown), and one whose peak was watched, are left out"""
    moments = [moment(1, REC, 2, 8, 7, score=1.0, category="stunt"), moment(2, REC, 28, 34, 31, score=9.0, category="chase"),
               moment(3, REC, 50, 58, 55, score=20.0, category="reaction")]
    with World(moments=moments, watched=[seen(PART, 0.0, 15.0)]) as w:
        first = [r["why"].split(":")[0] + r["video"][-6:] for r in w.choose()[0]]
        w.json("watched.json", {"watched": [seen(REC, 54.0, 56.0)]})
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + REC, 1.0, 3.0]]}]})
        later = [r["why"].split(":")[0] for r in w.choose()[0] if r["from"] == "bank"]
    want = ["bank m3" + REC[-6:], "your saved clip" + FREE[-6:], "your saved clip" + PART[-6:], "bank m2" + REC[-6:]]
    return first == want and later == ["bank m2"], (first, later)


@check
def police_and_reactions_come_before_every_save():
    """one list (the owner's order of Dec 24): first what the bank's text calls police, a cop, an officer or SWAT, or its kind calls a reaction, also
    where the bank itself calls it plain driving or a plain crash; then his saves, newest first; then the bank's other moments; last what
    repeats a posted topic, also with police in it, and plain crashes and drives. A policy, a copper pipe and a helicopter are no police"""
    of = lambda text="x", category="action", kinds=(), kind="unsure", repeats=(): watch.group_of(
        {"category": category, "kinds": list(kinds), "label": {"kind": kind, "text": text}, "repeats": list(repeats)}, {"wanted stars"})
    first = [of("Police cars drive on a muddy track.", "driving", (), "driving"), of("Red car crashes, police nearby.", "driving", ["crash"]), of("SWAT near a motorcycle.", "action", ["crash"]),
             of("An officer talks to a man."), of("Two OFFICERS wait."), of("Player chased by cops.", "chase", ["chase"]), of("A man yells.", "action", ["shooting", "reaction"]),
             of("A man yells.", "reaction"), of("A police car waits.", repeats=["wanted stars"])]
    other = [of("A policy on a wall."), of("A copper pipe."), of("A helicopter over a beach.", "discovery")]
    last = [of("Police stop a red pickup.", "chase", ["chase"], repeats=["red pickup traffic crash"]), of("A man yells.", "reaction", ["reaction"], repeats=["a fox"]),
            of("A car drives on.", "driving"), of("A car hits a wall.", "crash", ["crash"])]
    says = lambda text: {"label": {"text": text, "sure": True, "kind": "unsure"}}
    moments = [moment(1, REC, 2, 6, 4, "shootout", 90.0, **says("A shootout.")), moment(2, REC, 22, 26, 24, "driving", 1.0, **says("Police drive by.")),
               moment(3, "20261209120000", 2, 6, 4, "driving", 90.0, **says("A car drives on.")), moment(4, "20261209120000", 22, 26, 24, "reaction", 2.0, **says("A man yells."))]
    with World(saved=(FREE, CUT), watched=[], moments=moments) as w:
        shutil.copy(video(60), w.root / "input" / f"{P}20261209120000.mp4")
        w.json("shorts/_used_footage.json", {"shorts": []})
        order = [r["why"].split(":")[0] + ("" if r["from"] == "bank" else r["video"][-6:]) for r in w.choose()[0]]
    want = ["bank m4", "bank m2", "your saved clip" + FREE[-6:], "your saved clip" + CUT[-6:], "bank m1", "bank m3"]
    return set(first) == {1} and set(other) == {3} and set(last) == {4} and order == want, (first, other, last, order)


BET, ROB = "A thousand bucks says you can't choke me out! I'll let you set it up.", "Give me your wallet or I'll shoot!"


def transcript(w, stem, *lines):
    folder = w.root / "review" / "2026-12-24" / "offers" / "transcripts"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"a": a, "b": a + 3, "text": t, "words": [[a + n, a + n + 1, x] for n, x in enumerate(t.split())] if len(t) > 90 else []} for a, t in lines]
    (folder / f"{P}{stem}.json").write_text(json.dumps({"segments": rows}), encoding="utf-8")
    return folder


@check
def an_offer_or_an_order_scores_and_a_price_alone_does_not():
    """each phrase counts once, and money is only a price unless somebody offers or asks something too. Both listens of a file count, a long
    sentence is heard from every 10 s on, and the scout's transcripts or a broken file stop nothing"""
    got = [asks.score(t) for t in (BET, ROB, "You want me to tag you? You need written permission to film us.", "It cost five hundred dollars.", "Bets, bets, bets!")]
    with World(saved=(), watched=[]) as w:
        transcript(w, REC, (5, "Hello."))
        folder = transcript(w, REC + ".loud", (5, "la " * 24 + BET))
        (folder / "scout.json").write_text(json.dumps({"segments": [{"start": 1, "text": BET}]}), encoding="utf-8")
        (folder / "half.json").write_text('{"segments": [', encoding="utf-8")
        heard = asks.heard(w.root)
    ok = min(got[:3]) >= asks.ENOUGH > got[4] > got[3] == 0 and asks.score(BET * 3) == got[0]
    rows = heard.get(P + REC, [])
    return ok and set(heard) == {P + REC} and [a for a, _ in rows] == [5, 5, 15, 25, 35] and rows[2][1] >= asks.ENOUGH > rows[0][1], (got, heard)


@check
def an_offer_leads_the_list_and_is_heard_in_the_clip():
    """what comes of an offer is in the first group, also a plain drive, and starts where the offer is said; talk that began over 30 s before a moment,
    or after it, isn't its own; two such moments, then one of police; what repeats a posted topic stays last; without transcripts nothing moves"""
    other, of = "20261209120000", lambda n, stem, a, b, text, score, category="action", **more: moment(
        n, stem, a, b, a + 1, category, score, label={"text": text, "sure": True, "kind": "unsure"}, **more)
    moments = [of(1, REC, 34, 38, "A car drives on.", 1.0, "driving"), of(2, REC, 55, 58, "A jump.", 90.0, "stunt"), of(3, other, 2, 6, "Police wait.", 80.0),
               of(4, other, 20, 24, "A man waits.", 2.0), of(5, other, 26, 30, "A man waits.", 3.0, repeats=["a fox"]), of(6, other, 8, 12, "A cop.", 70.0)]
    with World(saved=(), watched=[], moments=moments) as w, mock.patch.object(watch, "too_broad", lambda moments: set()):
        rows = lambda: [(m["id"], m["group"], m["start_s"]) for m in watch.bank_moments(w.root, {"bank": w.read("bank/content_bank.json")})]
        before = [i for i, _, _ in rows()]
        transcript(w, REC, (12, BET), (59, ROB))
        transcript(w, other, (19, ROB))
        after = rows()
    want = [("m1", 1, 12), ("m4", 1, 19), ("m3", 1, 2), ("m6", 1, 8), ("m2", 3, 55), ("m5", 4, 26)]
    return before == ["m3", "m6", "m2", "m4", "m5", "m1"] and after == want, (before, after)


@check
def a_talking_cop_comes_before_a_silent_chase():
    """in the first group: moments with subtitles first, however few points they have, a chase with subtitles too; then the ones without; and
    last plain driving or a chase in which nobody talks, by the bank's kind or by its text. A reaction without subtitles is no plain drive,
    also when a car drives in it. Each part keeps the bank's order"""
    says = lambda text, kinds=(), subtitles=False, kind="unsure": {"label": {"text": text, "sure": True, "kind": kind}, "kinds": list(kinds), "subtitles": subtitles}
    of = lambda text, category="action", kinds=(), subtitles=False, kind="unsure": watch.talk_of({"category": category, **says(text, kinds, subtitles, kind)})
    parts = [[of("A cop talks.", subtitles=True), of("Police chase.", "chase", ["chase"], True), of("Police car drives.", "driving", (), True)],
             [of("A cop waits."), of("Police cars and a fire.", kinds=["crash", "explosion"]), of("Two animals fight in a van, then drive on.", "reaction", ["reaction"])],
             [of("Police car on a road.", "driving"), of("Police car on a road.", kind="driving"), of("Police on a road.", "chase"), of("Police on a road.", "star rise", ["chase", "star rise"]),
              of("Police car drives on mud.", "star rise"), of("Police pursuit at night.", "boat"), of("Player chased by cops.", "mechanic", ["mechanic"])]]
    far = [f"2026120912{n}000" for n in range(5)]
    moments = [moment(1, far[0], 22, 26, 24, "chase", 90.0, **says("Police chase.", ["chase"])), moment(2, far[1], 22, 26, 24, "action", 50.0, **says("A cop waits.")),
               moment(3, far[2], 22, 26, 24, "mechanic", 2.0, **says("A cop talks.", (), True)), moment(4, far[3], 22, 26, 24, "chase", 1.0, **says("Police chase.", ["chase"], True)),
               moment(5, far[4], 22, 26, 24, "action", 60.0, **says("An officer waits."))]
    with World(saved=(), watched=[], moments=moments) as w:
        for s in far:
            shutil.copy(video(60), w.root / "input" / f"{P}{s}.mp4")
        order = [r["why"].split(":")[0][5:] for r in w.choose()[0]]
    return [set(x) for x in parts] == [{0}, {1}, {2}] and order == ["m3", "m4", "m5", "m2", "m1"], (parts, order)


@check
def a_short_save_stands_where_its_moment_does():
    """a save of 75 s or less is still watched whole, but the bank moment in it says where it stands: police or a reaction first, by its points
    among the bank's own; a plain drive, a plain crash or a repeat last; without a moment, with one that was posted (in part too), or whose peak was
    watched already, it is one of his other saves. The best moment counts, also one of the recording that it was cut from; and when its middle was watched,
    the part with that moment is cut, not the part at the end"""
    says = lambda text, **k: {"label": {"text": text, "sure": True, "kind": "unsure"}, **k}
    day = lambda n: f"202612081{n}0000"                     # ten saves of 30 s, an hour apart: 9 is the newest
    moments = [moment(1, day(9), 10, 16, 13, "driving", 90.0, **says("A car drives on.")), moment(2, day(8), 10, 16, 13, "action", 5.0, **says("A cop waits.")),
               moment(3, day(7), 2, 6, 4, "driving", 90.0, **says("A car drives on.")), moment(4, day(7), 20, 26, 23, "reaction", 7.0, **says("A man yells.")),
               moment(5, day(6), 10, 16, 13, "discovery", 90.0, **says("A statue.")), moment(6, day(4), 10, 16, 13, "discovery", 90.0, **says("A fox.", repeats=["a fox"])),
               moment(7, day(3), 2, 6, 4, "action", 90.0, **says("A cop waits.")), moment(8, REC, 22, 28, 25, "stunt", 6.0, **says("Police watch a jump.")),
               moment(9, day(1), 2, 6, 4, "shootout", 90.0, **says("A cop shoots."), status="posted"), moment(10, "20261209120000", 22, 26, 24, "explosion", 6.5, **says("Police and a fire.")),
               moment(11, day(2), 3, 9, 5, "action", 4.0, **says("An officer waits.")),
               *(moment(n, "20261101000000", n, n + 5, n + 2, "discovery", **says("A statue.")) for n in range(20, 220))]
    with World(saved=(CUT,), watched=[seen(day(3), 0.0, 10.0), seen(day(2), 20.0, 40.0)], moments=moments) as w:
        shutil.copy(video(60), w.root / "input" / f"{P}20261209120000.mp4")
        data = w.read("bank/content_bank.json")
        for n in (9, 8, 7, 6, 5, 4, 3, 1):
            shutil.copy(video(30), w.root / "marked" / f"{P}{day(n)}.mp4")
            data["recordings"].append({"stem": P + day(n), "duration_s": 30.0})
        shutil.copy(video(60), w.root / "marked" / f"{P}{day(2)}.mp4")
        data["recordings"].append({"stem": P + day(2), "duration_s": 60.0})
        w.json("bank/content_bank.json", data)
        w.json("marked/_sources.json", {f"{P}{CUT}.mp4": {"recording": P + REC, "from_s": 10}})
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + day(1), 0.0, 3.4]]}]})
        rows = w.choose(20)[0]
    got = [(r["video"][len(P):], r["end_s"] - r["start_s"] == 30.0, r["from"]) for r in rows]
    want = [(day(7), True, "saved"), ("20261209120000", False, "bank"), (CUT, True, "saved"), (day(8), True, "saved"), (day(2), False, "saved"), (day(6), True, "saved"), (day(5), True, "saved"),
            (day(1), False, "saved"), (day(3), False, "saved"), (day(9), True, "saved"), (day(4), True, "saved")]
    return got == want and "bank m4: A man yells." in rows[0]["why"] and rows[6]["why"] == "your saved clip" and spans(rows)[day(2)] == (0.0, 19.5), (got, spans(rows))


@check
def one_place_a_run_is_for_his_newest_save():
    """every run keeps one place for his newest save that has no watched second, isn't taken (posted, rejected, or a draft shows it) and doesn't
    repeat a posted topic (the owner, Dec 24); the other places go down the list as always. It stands where the list has it, and counts in the 2
    of a kind and 2 of a recording. A plain drive is no repeat. Without such a save the place goes to the next in the list. A long save has
    the place with its best moment that doesn't repeat, and is chosen once"""
    says = lambda text, **k: {"label": {"text": text, "sure": True, "kind": "unsure"}, **k}
    day = lambda n: f"202612081{n}0000"                     # saves an hour apart: the highest number is the newest
    far = [f"2026120912{n}000" for n in range(4)]
    cops = [moment(20 + n, far[n], 22, 26, 24, k, 9.0 - n, **says("A cop waits.")) for n, k in enumerate(("action", "stunt", "crash", "action"))]
    many = [moment(n, "20261101000000", n, n + 5, n + 2, "discovery", **says("A statue.")) for n in range(100, 300)]
    out = {}

    def run_(count, saves, moments=(), watched=(), spans_=(), drafts=(), length=30):
        with World(saved=(), watched=[seen(day(n), a, b) for n, a, b in watched], moments=[dict(m) for m in (*cops, *many, *moments)]) as w:
            data = w.read("bank/content_bank.json")
            for s in far:
                shutil.copy(video(60), w.root / "input" / f"{P}{s}.mp4")
            for n in saves:
                shutil.copy(video(length), w.root / "marked" / f"{P}{day(n)}.mp4")
                data["recordings"].append({"stem": P + day(n), "duration_s": float(length)})
            w.json("bank/content_bank.json", data)
            w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + day(n), a, b] for n, a, b in spans_]},
                                                            {"name": "draft", "status": "rendered", "spans": [[P + day(n), a, b] for n, a, b in drafts]}]})
            rows = w.choose(count)[0]
        return [r["video"][len(P):] for r in rows], rows
    out["newest first"] = run_(3, (5, 6, 7))[0] == [far[0], far[1], day(7)]
    out["one place"] = run_(1, (5, 6, 7))[0] == [day(7)]
    out["none"] = run_(3, ())[0] == far[:3]
    fox = moment(1, day(9), 10, 16, 13, "discovery", 90.0, **says("A fox.", repeats=["a fox"]))
    drive = moment(2, day(5), 10, 16, 13, "driving", 90.0, **says("A car drives on."))
    out["the next one"] = run_(2, (5, 6, 7, 8, 9), [fox, drive], [(8, 20.0, 29.0)], [(7, 0.0, 30.0)], [(6, 2.0, 28.0)])[0] == [far[0], day(5)]
    out["none is free"] = run_(2, (6, 7, 8, 9), [fox], [(8, 20.0, 29.0)], [(7, 0.0, 30.0)], [(6, 2.0, 28.0)])[0] == far[:2]
    out["limits"] = run_(5, (5,), [moment(3, day(5), 10, 16, 13, "action", 1.0, **says("A statue."))])[0] == [*far[:3], day(5)]
    long = [moment(4, day(5), 10, 16, 13, "discovery", 90.0, **says("A fox.", repeats=["a fox"])), moment(5, day(5), 60, 66, 63, "stunt", 2.0, **says("A jump.")),
            moment(6, day(5), 80, 86, 83, "stunt", 1.0, **says("A jump."))]
    got, rows = run_(2, (5,), long, length=100)
    out["a long one"] = got == [far[0], day(5)] and rows[1]["start_s"] <= 63 < rows[1]["end_s"] and "bank m5" in rows[1]["why"]
    out["chosen once"] = run_(20, (5,), long, length=100)[0] == [*far, day(5)]
    return all(out.values()) and len(out) == 8, out


@check
def two_of_a_kind_and_two_of_a_recording_in_the_whole_list():
    """a run has at most 2 clips of a category and 2 of a recording, his saves counted with the bank's moments (one list, Dec 24): of four
    reactions, two saved and two not, the best two; of three cuts of one recording, two. What had to wait says so when he saved it. Saves without
    a moment have no category: all of them are chosen"""
    says = lambda text, **k: {"label": {"text": text, "sure": True, "kind": "unsure"}, **k}
    day = lambda n: f"202612081{n}0000"
    far = ["20261209120000", "20261209130000"]
    moments = [moment(1, day(1), 10, 16, 13, "reaction", 9.0, **says("A man yells.")), moment(2, far[0], 22, 26, 24, "reaction", 8.0, **says("A man yells.")),
               moment(3, day(2), 10, 16, 13, "reaction", 7.0, **says("A man yells.")), moment(4, far[1], 22, 26, 24, "reaction", 6.0, **says("A man yells."))]
    with World(saved=(), watched=[], moments=moments) as w:
        data = w.read("bank/content_bank.json")
        for s in far:
            shutil.copy(video(60), w.root / "input" / f"{P}{s}.mp4")
        for n in (1, 2, 3, 4, 5):
            shutil.copy(video(30), w.root / "marked" / f"{P}{day(n)}.mp4")
            data["recordings"].append({"stem": P + day(n), "duration_s": 30.0})
        w.json("bank/content_bank.json", data)
        kinds, waits = w.choose()
    long = "20261207100000"
    with World(saved=(POSTED, REJECTED, CUT), watched=[], moments=[moment(1, REC, 2, 6, 4, "stunt")]) as w:
        shutil.copy(video(200), w.root / "input" / f"{P}{long}.mp4")
        data = w.read("bank/content_bank.json")
        data["recordings"].append({"stem": P + long, "duration_s": 200.0})
        w.json("bank/content_bank.json", data)
        w.json("shorts/_used_footage.json", {"shorts": []})
        w.json("marked/_sources.json", {f"{P}{s}.mp4": {"recording": P + long, "from_s": a} for s, a in ((POSTED, 10), (REJECTED, 60), (CUT, 120))})
        cuts, wait = w.choose()
    stems = lambda rows: [r["video"][len(P):] for r in rows]
    ok = stems(kinds) == [day(1), far[0], day(5), day(4), day(3)] and stems(waits) == [day(2)] and "2 clips of its kind (reaction)" in waits[0]["why"]
    return ok and stems(cuts) == [POSTED, REJECTED, REC] and stems(wait) == [CUT] and "2 clips of its recording" in wait[0]["why"], (
        stems(kinds), waits, stems(cuts), wait)


@check
def a_save_that_was_left_out_does_not_come_back_as_a_bank_moment():
    """the bank has moments of his saves too. A save that nobody can place (its locks can't be checked) is left out, and so is the bank's own
    row of that file, a cop in it or not; a save that is chosen gives one clip, not one more for each of the bank's moments in it"""
    says = lambda text: {"label": {"text": text, "sure": True, "kind": "unsure"}}
    moments = [moment(1, "holiday", 10, 16, 13, "action", 9.0, **says("A cop waits.")), moment(2, FREE, 20, 26, 22, "action", 8.0, **says("A cop waits.")),
               moment(3, FREE, 50, 56, 52, "stunt", 7.0, **says("A cop jumps."))]
    with World(saved=(FREE,), watched=[], moments=moments) as w:
        for m in moments:
            m["path"] = str(w.root / "marked" / f"{m['video']}.mp4")
        shutil.copy(video(30), w.root / "marked" / f"{P}holiday.mp4")
        data = {**w.read("bank/content_bank.json"), "moments": moments}
        data["recordings"].append({"stem": P + "holiday", "duration_s": 30.0})
        w.json("bank/content_bank.json", data)
        got, out = w.choose()
    return [(r["video"][len(P):], r["from"]) for r in got] == [(FREE, "saved")] and "isn't known" in out[0]["why"], (got, out)


@check
def a_save_that_has_to_wait_is_not_cut_short_as_a_bank_moment():
    """two better reactions fill the run's places for that kind and a newer save has the kept place, so a short save with a reaction waits. The bank also has a police chase and a jump
    in that save, of other kinds: none of them comes in its place as a cut of 10 s round it, and neither when a draft shows the save"""
    says = lambda text, **k: {"label": {"text": text, "sure": True, "kind": "unsure"}, **k}
    far, out = ["20261209120000", "20261209130000"], {}
    moments = [moment(1, far[0], 22, 26, 24, "reaction", 9.0, **says("A man yells.")), moment(2, far[1], 22, 26, 24, "reaction", 8.0, **says("A man yells.")),
               moment(3, CUT, 2, 6, 4, "reaction", 7.0, **says("A man yells.")), moment(4, CUT, 20, 26, 23, "chase", 6.0, **says("Police chase.")),
               moment(5, CUT, 12, 16, 14, "stunt", 5.0, **says("A jump."))]
    for name in ("waits", "draft"):
        with World(saved=(FREE, CUT) if name == "waits" else (CUT,), watched=[], moments=[dict(m) for m in (moments if name == "waits" else moments[2:])]) as w:
            for s in far:
                shutil.copy(video(60), w.root / "input" / f"{P}{s}.mp4")
            data = w.read("bank/content_bank.json")
            for m in data["moments"]:
                m["path"] = str(w.root / ("marked" if m["video"] == P + CUT else "input") / f"{m['video']}.mp4")
            w.json("bank/content_bank.json", data)
            if name == "draft":
                w.json("examples/my-draft.json", {"title": "t", "lines": [{"say": "x", "beats": [{"file": f"marked/{P}{CUT}.mp4", "at": "0:02", "seconds": 3}]}]})
            got, left = w.choose()
            out[name] = [r["video"][len(P):] for r in got], [r["why"] for r in left if r["video"] == P + CUT]
    return (out["waits"][0] == [*far, FREE] and "it waits: this run has 2 clips of its kind (reaction)" in out["waits"][1][0]
            and out["draft"][0] == [] and "a draft exists" in out["draft"][1][0]), out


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
def repeats_and_plain_crashes_and_drives_go_last():
    """what repeats a posted topic, a plain crash and a plain drive wait until everything else was chosen, however high they score, in a long
    save as in the bank: the bank's reaction, the save's shootout, a short save, and only then the save that has only a drive and the bank's
    crash. A crash with a stunt in it, a chase and a shootout aren't plain; a moment that the bank calls driving, or unsure and
    mined as a crash, is"""
    of = lambda category, kinds=(), label="unsure", repeats=(): watch.group_of({"category": category, "kinds": list(kinds), "label": {"kind": label}, "repeats": list(repeats)}) == watch.LAST
    plain = [of("crash", ["crash"], "crash"), of("crash"), of("driving"), of("driving", ["crash"]), of("action", [], "driving"), of("action", ["crash"]),
             of("shootout", ["shooting"], "shooting", ["wanted stars"])]
    good = [of("shootout", ["shooting"], "shooting"), of("crash", ["crash", "stunt"], "crash"), of("chase", ["chase", "crash"]), of("driving", ["stunt"]),
            of("action", [], "on_foot"), of("reaction", ["reaction"]), of("chase", ["crash"]), of("discovery")]
    drive = "20261211100000"
    more = lambda **k: {"label": {"text": "x", "sure": True, "kind": k.pop("kind")}, **k}
    moments = [moment(1, FREE, 20, 26, 22, "driving", 90.0, **more(kind="driving", kinds=[])), moment(2, FREE, 50, 56, 52, "shootout", 1.0, **more(kind="shooting", kinds=["shooting"])),
               moment(3, drive, 20, 26, 22, "driving", 90.0, **more(kind="driving", kinds=[])), moment(4, REC, 2, 6, 4, "crash", 90.0, **more(kind="crash", kinds=["crash"])),
               moment(5, REC, 40, 46, 43, "reaction", 1.0, **more(kind="unsure", kinds=["reaction"]))]
    with World(saved=(FREE, CUT), watched=[], moments=moments) as w:
        shutil.copy(video(100), w.root / "marked" / f"{P}{drive}.mp4")
        data = w.read("bank/content_bank.json")
        data["recordings"].append({"stem": P + drive, "duration_s": 100.0})
        w.json("bank/content_bank.json", data)
        w.json("shorts/_used_footage.json", {"shorts": []})
        order = [(r["video"][len(P):], r["start_s"]) for r in w.choose()[0]]
    return all(plain) and not any(good) and order == [(REC, 30.0), (FREE, 40.0), (CUT, 0.0), (drive, 10.0), (REC, 0.0)], (plain, good, order)


@check
def a_topic_that_fits_nearly_everything_holds_nothing_back():
    """a bank with 200 new moments: a topic marked on 3 of them (more than 1 %) is too broad and sends none of them last, in the bank and in
    a long save; one marked on 2 (1 %) does, also when the bank has more of it that are posted; a moment with both goes last for that one"""
    broad, narrow = "stand in the road", "a man on a roof"
    moments = [moment(1, REC, 2, 6, 4, "reaction", 1.0, repeats=[broad]), moment(2, REC, 40, 46, 43, "shootout", 90.0, repeats=[narrow]),
               moment(3, FREE, 20, 26, 22, "shootout", 90.0, repeats=[broad, narrow]), moment(4, FREE, 50, 56, 52, "reaction", 1.0, repeats=[broad]),
               *(moment(n, POSTED, 2, 6, 4, "reaction", repeats=[narrow]) for n in (5, 6)),
               *(moment(n, "20261101000000", n, n + 5, n + 2, "reaction") for n in range(10, 206))]
    with World(saved=(FREE,), watched=[], moments=moments) as w:
        order = [r["why"].split("bank ")[1].split(":")[0] for r in w.choose()[0]]
        last = {m["id"] for m in watch.bank_moments(w.root, watch.read_taken(w.root, examples=w.root / "examples", posted=w.root / "posted_topics.json")) if m["group"] == watch.LAST}
    return order == ["m1", "m4", "m2"] and last == {"m2", "m3", "m5", "m6"}, (order, last)


@check
def a_moment_whose_text_only_says_driving_goes_last():
    """the bank mined it as a mechanic, or named it nothing, and its text says that somebody drives: it goes last, after a bank moment with a
    tenth of its points. Not when there is more in it than a mechanic and a crash, when police or a cop is in the text (a helicopter is no
    cop), or when nobody drives (a driveway, a parked car)"""
    of = lambda text, category="mechanic", kinds=("mechanic",): watch.group_of({"category": category, "kinds": list(kinds), "label": {"kind": "unsure", "text": text}}) == watch.LAST
    drive = [of("Car drives through urban streets at dusk."), of("Nighttime DRIVING with neon lights."), of("Player drives golden car on highway.", "chase", ["crash"]),
             of("Van drives on tarmac with helicopter overhead.", "chase", ["mechanic", "crash"]), of("Player drives yacht through tropical waters.", "boat", []),
             of("He drove off the road.", "action", [])]
    more = [of("Player drives car near police in urban setting."), of("Player driving, chased by cops."), of("Player drives while a man yells.", "reaction", ["mechanic", "reaction"]),
            of("Two cars parked in a driveway."), of("Characters discuss towing a car."), of("Player checks the driver's seat.")]
    label = lambda text: {"label": {"text": text, "sure": True, "kind": "unsure"}, "kinds": ["mechanic"]}
    moments = [moment(1, REC, 2, 6, 4, "mechanic", 90.0, **label("Car drives through urban streets.")), moment(2, REC, 40, 46, 43, "mechanic", 9.0, **label("Player drives near police."))]
    with World(saved=(), watched=[], moments=moments) as w:
        order = [r["why"].split(":")[0] for r in w.choose()[0]]
    return all(drive) and not any(more) and order == ["bank m2", "bank m1"], (drive, more, order)


@check
def a_long_save_is_cut_around_its_best_free_moment():
    """a save of 100 s whose picture freezes at 1:30, with moments at 0:22, 0:52 and, the best by far, one that begins before the freeze and has
    its peak in it (12 s of it still move, so only its peak tells): the run takes one
    clip of it, the best moment that moves with 10 s on each side; the next run takes the other, the third says why there is none left,
    and never falls back on the last 75 s; a posted moment is passed over; a save shorter than 75 s is still watched whole; a save cut
    from a recording has that recording's moments"""
    best = [moment(1, FREE, 20, 26, 22, score=8.0), moment(2, FREE, 50, 56, 52, score=5.0), moment(3, FREE, 88, 97, 95, score=20.0),
            moment(4, CUT, 5, 9, 7, score=30.0)]
    got = []
    with World(saved=(FREE, CUT), watched=[], moments=best) as w:
        w.json("shorts/_used_footage.json", {"shorts": []})
        for _ in range(3):
            rows, out = w.choose()
            got.append([(r["video"][len(P):], r["start_s"], r["end_s"], r["why"]) for r in rows])
            w.json("watched.json", {"watched": w.read("watched.json")["watched"] + [seen(r["video"][len(P):], r["start_s"], r["end_s"]) for r in rows]})
        w.json("watched.json", {"watched": []})
        w.json("shorts/_used_footage.json", {"shorts": [{"name": "one", "status": "posted", "spans": [[P + FREE, 21.0, 24.0]]}]})
        posted = spans(w.choose()[0]).get(FREE)
    long = "20261207100000"
    with World(saved=(FREE,), watched=[], moments=[moment(1, long, 120, 126, 122), moment(2, long, 160, 170, 165)]) as w:
        shutil.copy(video(200), w.root / "input" / f"{P}{long}.mp4")
        data = w.read("bank/content_bank.json")
        data["recordings"].append({"stem": P + long, "duration_s": 200.0})
        w.json("bank/content_bank.json", data)
        w.json("marked/_sources.json", {f"{P}{FREE}.mp4": {"recording": P + long, "from_s": 50}})
        cut = [(r["video"][len(P):], r["start_s"], r["end_s"]) for r in w.choose()[0]]
    ok = (got[0] == [(CUT, 0.0, 30.0, "your saved clip, bank m4: moment 4"), (FREE, 10.0, 36.0, "your saved clip, bank m1: moment 1")] or
          got[0] == [(FREE, 10.0, 36.0, "your saved clip, bank m1: moment 1"), (CUT, 0.0, 30.0, "your saved clip, bank m4: moment 4")])
    why = next((r["why"] for r in out if r["video"] == P + FREE), "")
    ok = ok and [r[:3] for r in got[1]] == [(FREE, 40.0, 66.0)] and got[2] == [] and "already watched" in why and "the picture stands still from 1:30" in why
    return ok and posted == (40.0, 66.0) and cut == [(FREE, 60.0, 86.0), (long, 150.0, 180.0)], (got, out, posted, cut)


@check
def a_long_pause_at_the_end_is_never_watched():
    """the picture freezes 100 s before the end of a 200 s clip: 0:25 to 1:40 is chosen, all of it moving; 170 s before the end, longer than
    two looks: the 30 s that moved; one that is a still picture from its first second is left out and says so; a clip that only froze for
    10 s is looked at once"""
    looks, real, got, out = [], subprocess.run, {}, {}
    for name, seconds, still in (("100", 200, 100), ("170", 200, 170), ("all", 200, 199), ("10", 200, 10)):
        with World(saved=(), watched=[], moments=[]) as w:
            shutil.copy(video(seconds, still), w.root / "marked" / f"{P}{FREE}.mp4")
            data = w.read("bank/content_bank.json")
            data["recordings"].append({"stem": P + FREE, "duration_s": 30.0})
            w.json("bank/content_bank.json", data)
            count = []
            watch.subprocess.run = lambda args, *a, **k: (count.append(1) if "freezedetect" in " ".join(map(str, args)) else None, real(args, *a, **k))[1]
            try:
                rows, left = w.choose()
            finally:
                watch.subprocess.run = real
            got[name], out[name] = spans(rows).get(FREE), [r["why"] for r in left]
            looks.append(len(count))
    near = lambda span, a, b: span is not None and abs(span[0] - a) < 0.6 and abs(span[1] - b) < 0.6
    ok = near(got["100"], 25, 100) and near(got["170"], 0, 30) and got["all"] is None and "stands still" in out["all"][0] and near(got["10"], 115, 190)
    return ok and looks[3] == 1, (got, out, looks)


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
def a_drafts_seconds_are_counted_once_and_as_they_are():
    """a saved clip that was cut from a recording, and a draft (a script, or a render that was never posted) that shows 0.1 s or 1.0 s of
    that recording, the same second twice, or two shots of 0.9 s: under 2 s, so the clip is chosen and the page says those very seconds;
    two shots of 1.1 s, or one of 3 s, by the clip's name or the recording's: left out, with the real number"""
    clip, out = "20261209095950", {}                     # the recording's 0:20-0:50
    script = lambda *shots: {"title": "t", "lines": [{"say": "x", "beats": [{"file": f, "at": at, "seconds": s} for f, at, s in shots]}]}
    rec, mine = f"input/{P}{REC}.mp4", f"marked/{P}{clip}.mp4"
    cases = {"0.1": [(rec, "0:30", 0.1)], "1.0": [(rec, "0:30", 1.0)], "twice": [(rec, "0:30", 1.5), (rec, "0:30", 1.5), (mine, "0:10", 1.5)],
             "0.9 and 0.9": [(rec, "0:25", 0.9), (rec, "0:35", 0.9)], "1.1 and 1.1": [(rec, "0:25", 1.1), (rec, "0:35", 1.1)], "3.0": [(rec, "0:30", 3.0)],
             "3.0 of the clip": [(mine, "0:10", 3.0)]}
    with World(saved=(), watched=[], moments=[]) as w:
        shutil.copy(video(30), w.root / "marked" / f"{P}{clip}.mp4")

        def look():
            """The status line of the chosen clip, or why it was left out."""
            got, why = w.choose()
            taken = watch.read_taken(w.root, examples=w.root / "examples")
            return watch.status_of(got[0], {"story": "no", "story_why": ""}, taken)[0] if got else "OUT " + why[0]["why"]
        w.json("shorts/_used_footage.json", {"shorts": []})
        for name, shots in cases.items():
            w.json("examples/my-draft.json", script(*shots))
            out[name] = look()
        (w.root / "examples" / "my-draft.json").unlink()
        for name, s in (("render 1.0", 1.0), ("render 3.0", 3.0)):
            w.json("shorts/_used_footage.json", {"shorts": [{"name": "my-draft", "status": "rendered", "spans": [[P + REC, 30.0, 30.0 + s]]}]})
            out[name] = look()
    shows = lambda s: f"draft exists: my-draft shows {s} s of this clip"
    left = lambda s: f"OUT a draft exists: my-draft shows {s} s of it"
    want = {"0.1": shows("0.1"), "1.0": shows("1.0"), "twice": shows("1.5"), "0.9 and 0.9": shows("1.8"), "1.1 and 1.1": left("2.2"), "3.0": left("3.0"),
            "3.0 of the clip": left("3.0"), "render 1.0": shows("1.0"), "render 3.0": left("3.0")}
    return out == want, out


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
def a_cut_starts_at_its_own_second():
    """a clip that is dark for 15 s, which may never be shown, and light after it: the cut's first picture and its last are light"""
    with World(saved=(NEVER,), watched=[], moments=[]) as w:
        source = w.root / "marked" / f"{P}{NEVER}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=192x108:r=10:d=30", "-f", "lavfi", "-i", "sine=440:d=30",
                        "-vf", "lutyuv=y=val/4:enable='lt(t,15)',lutyuv=y=190+val/4:enable='gte(t,15)'",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)], check=True)
        data = w.read("bank/content_bank.json")
        data["never_used"][0]["end_s"] = 15.0
        w.json("bank/content_bank.json", data)
        rows, _ = w.choose()
        rows[0]["clip"] = "001"
        watch.cut(rows, w.root / "cuts", log=lambda m: None)

        def light(path, *at):
            """How light a picture is, 0 to 255."""
            return subprocess.run(["ffmpeg", "-v", "error", *at, "-i", str(path), "-frames:v", "1", "-vf", "scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"],
                                  capture_output=True).stdout[0]
        got = [light(source), light(w.root / "cuts" / "001.mp4"), light(w.root / "cuts" / "001.mp4", "-sseof", "-0.3")]
    return rows[0]["start_s"] == 15.5 and got[0] < 60 and got[1] > 180 and got[2] > 180, (rows, got)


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


# --- 2. Gemini, played by a small program ---

FAKE = VIDEOS / "fake_agy.py"
FAKE.write_text(r'''"""A stand-in for agy: plan.json in FAKE_AGY says what it does; what it was asked and opened goes in files there."""
import json, os, re, sys, time
from pathlib import Path
box = Path(os.environ["FAKE_AGY"])
plan = json.loads((box / "plan.json").read_text(encoding="utf-8"))
def put(name, text):
    with open(box / name, "a", encoding="utf-8") as f:
        f.write(text + "\n")
if sys.argv[1] == "usage":
    calls = (box / "calls.txt").read_text(encoding="utf-8").splitlines() if (box / "calls.txt").exists() else []
    five, week = plan["quotas"][min(len(calls), len(plan["quotas"]) - 1)] if "quotas" in plan else plan.get("quota", [100, 100])      # quotas: after 0, 1, 2 ... calls
    print(plan.get("usage") or f"Gemini Models\tWeekly Limit Remaining\t{week}%\t2026-12-29T06:33:43Z\n"
          f"Gemini Models\tFive Hour Limit Remaining\t{five}%\t\nClaude and GPT models\tFive Hour Limit Remaining\t100%\t")
    sys.exit()
prompt, here = sys.argv[sys.argv.index("-p") + 1], Path.cwd()
put("prompts.txt", json.dumps(prompt)); put("calls.txt", " ".join(sys.argv[3:]))
put("heavy.txt", str(Path(os.environ["FAKE_HEAVY"]).exists()))
say = lambda d: print(json.dumps(d), flush=True)
def step(tool, state="DONE", **given):
    say({"event": "step_update", "step_update": {"state": state, "step_type": "tool", "tool_name": tool, "tool_info": {"name": tool, "parameters": given}}})
say({"event": "init", "init": {"cwd": plan.get("cwd") or str(here), "tools": ["run_command"]}})
if plan.get("dead"):                                             # it never reached Gemini ...
    if plan["dead"] == "garbled":                                # ... or it did, and only the trace doesn't show a tool
        print("{half a line\n{and another", flush=True)
    if plan["dead"] in ("subagent_update", "agent_response"):
        say({"event": "step_update", "step_update": {"state": "DONE", "step_type": plan["dead"]}})
    if plan["dead"] == "error":                                  # a real trace has the prompt in it, and an error, without Gemini
        for kind in ("user_input", "error_message"):
            say({"event": "step_update", "step_update": {"state": "DONE", "step_type": kind}})
    if plan["dead"] != True:
        say({"event": "result", "result": {"status": plan.get("status", "ERROR")}})
    sys.exit(1)
step("read_file", Path=str(here / "brief.md"))
for tool, given in plan.get("first", []):
    step(tool, **given)
(here / "brief.md").read_text(encoding="utf-8")
watching = re.findall(r"clips.(\d{3})\.mp4: [\d.]+ s long", prompt)
def write_ranking():
    if not plan.get("no_ranking"):
        (here / "ranking.json").write_text(plan.get("rank_text") or json.dumps(plan.get("ranking", [])), encoding="utf-8")
        if not plan.get("silent"):
            step("write_file", Path=str(here / "ranking.json"))
if not watching:
    named = re.findall(r"notes.(\d{3})\.md", prompt)             # it can't list a folder: it reads what the prompt names
    for c in named:
        step("read_file", Path=str(here / "notes" / f"{c}.md"))
    if not named:
        plan["ranking"] = []
    for tool, given in plan.get("rank_extra", []):
        step(tool, **given)
    write_ranking()
for n, clip in enumerate(watching, 1):
    path = str(here / "clips" / f"{clip}.mp4")
    if plan.get("die_before") == n:
        os._exit(1)
    if clip not in plan.get("unopened", []):
        put("opened.txt", clip)
        step("read_file", "ACTIVE", Path=path)
        time.sleep(plan.get("slow", 0))
        if plan.get("die_at") == n:
            sys.stdout.write('{"event": "step_up'); sys.stdout.flush(); os._exit(1)
        step("read_file", Path=path, VideoOptions={"ContentLayers": ["frames", "audio"]})
    for tool, given in plan.get("extra", []):
        step(tool, **given)
    if "step_type" in plan:
        say({"event": "step_update", "step_update": {"state": "DONE", "step_type": plan["step_type"]}})
    if plan.get("garbage"):
        print("{half a line", flush=True)
    f = {"second": 5, "kind": "npc", "stop": 6, "payoff": 7, "story": "no - none seen", **plan.get("notes", {}).get(clip, {})}
    (here / "notes" / f"{clip}.md").write_text(f.get("text") or f"- **What happens:** A man in clip {clip} waves at 5s.\n- **The payoff:** At 5s he falls over.\n"
        + "".join(f"- **{name}:** {f[key]}\n" for name, key in (("Viewer takeaway", "takeaway"), ("Already obvious?", "obvious")) if key in f) +
        f"- **First line of voice:** \"Line {clip}\"\n- **Problems:** none\nPAYOFF SECOND: {f['second']}\nKIND: {f['kind']}\n"
        f"STOP SCORE: {f['stop']}\nPAYOFF SCORE: {f['payoff']}\nMAIN STORY: {f['story']}\n", encoding="utf-8")
    step("write_file", Path=str(here / "notes" / f"{clip}.md"))
if watching and "ranking.json" in prompt:
    write_ranking()
say({"event": "result", "result": {"status": plan.get("status", "SUCCESS")}})
''', encoding="utf-8")
AGY = [sys.executable, str(FAKE)]
heavy.LOCK = VIDEOS / "heavy.json"
os.environ["FAKE_HEAVY"] = str(heavy.LOCK)
NOW = datetime(2026, 12, 23, 9, 30, tzinfo=timezone.utc)


class Day(World):
    """A world with three saved clips free to watch, and what the stand-in for agy should do."""

    def __init__(self, saved=(CUT, NEW, FREE), known=True, moments=(), **plan):
        super().__init__(saved=saved, moments=list(moments), watched=[])
        if known:
            data = self.read("bank/content_bank.json")
            data["recordings"] += [{"stem": P + NEW, "duration_s": 30.0}]
            self.json("bank/content_bank.json", data)
        self.fake = Path(self.box.name) / "fake"
        self.fake.mkdir()
        self.plan(**plan)

    def plan(self, **plan):
        (self.fake / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

    def read_clip(self, clip):
        return next(c for c in watch.read_state(self.folder)["clips"] if c["clip"] == clip)

    def lines(self, name):
        path = self.fake / name
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def batches(self):
        """How many calls watched clips (the others only rank)."""
        return sum("Then watch these" in p for p in self.lines("prompts.txt"))

    def run(self, **more):
        """watch.run with the stand-in; its folder's state, or the WatchError's text."""
        return self.run_with(watch.run, **more)

    def run_with(self, real, count=None, **more):
        """The same, for a check that has put something else in watch.run's place."""
        os.environ["FAKE_AGY"] = str(self.fake)
        self.said = []
        try:
            self.folder = real(count, root=self.root, agy=AGY, sleep=lambda s: time.sleep(0.05), log=self.said.append,
                                    examples=self.root / "examples", posted=self.root / "posted_topics.json", **{"ask": model(), "now": NOW, **more})
        except watch.WatchError as e:
            return str(e)
        return watch.read_state(self.folder)


@contextlib.contextmanager
def batches_of(n):
    """Calls of at most n clips instead of 8, so that a few clips need more than one."""
    was, watch.BATCH = watch.BATCH, n
    try:
        yield
    finally:
        watch.BATCH = was


def results(state):
    return {c["clip"]: c.get("result") for c in state["clips"]} if isinstance(state, dict) else state


@check
def no_batch_starts_under_40_percent_of_the_5_hours():
    """39 % left: no call, nothing chosen and nothing cut; 40 %: one call; a usage answer that can't be read, or that has only Claude's
    lines: no call, and it says so"""
    out = {}
    for name, plan in (("39", {"quota": [39, 90]}), ("40", {"quota": [40, 90]}), ("odd", {"usage": "Please sign in"}),
                       ("claude", {"usage": "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\nClaude and GPT models\tWeekly Limit Remaining\t100%\t"})):
        with Day(**plan) as d:
            got = d.run()
            out[name] = (results(got), d.batches(), len(list((d.root / "review").rglob("*.mp4"))))
    ok = (out["39"] == ({}, 0, 0) and out["40"][0] == {"001": "note", "002": "note", "003": "note"} and out["40"][1] == 1
          and all("nothing was started" in out[k][0] and out[k][1:] == (0, 0) for k in ("odd", "claude")))
    return ok, out


@check
def the_week_is_spread_over_its_days():
    """at most 10 a day; 52 % of the week with 6 days to go gives 5 clips, and none more once 5 were watched that day; what is left on the
    last day may all be used; the 5 hours keep room for the ranking call"""
    left = lambda five, week, days, today: watch.may_watch({"five": five, "week": week, "week_reset": NOW + timedelta(days=days)}, today, NOW)[0]
    got = [left(100, 100, 7, 0), left(100, 100, 3, 0), left(100, 100, 3, 7), left(100, 52, 5.9, 0), left(100, 46.5, 5.9, 5), left(100, 12, 0.5, 0),
           left(40, 100, 3, 0), left(100, 3, 5, 0)]
    return got == [10, 10, 3, 5, 0, 8, 6, 0], got


@check
def the_quota_is_read_again_between_two_calls():
    """four clips in calls of two: 100 % of the 5 hours is left at first and 35 % after the first call: the second doesn't start, two clips wait and
    the program says why; with 60 % left it does start"""
    out = {}
    for left in (35, 60):
        with batches_of(2), Day(saved=(CUT, NEW, REJECTED, POSTED), quotas=[[100, 100], [left, 95]]) as d:
            d.json("shorts/_used_footage.json", {"shorts": []})
            out[left] = (list(results(d.run()).values()), d.batches(), any("2 clip(s) still wait (35 % of the 5-hour quota is left" in m for m in d.said))
    return out == {35: (["note", "note", None, None], 1, True), 60: (["note"] * 4, 2, False)}, out


@check
def clips_n_is_a_limit_for_this_run():
    """"--clips 2" with four clips free: two are chosen and watched, however much quota is left; with four chosen and waiting, "--clips 1" watches
    one of them, and "--clips 3" in calls of two watches three, not four; "--clips 0" is refused"""
    real, out = watch.run, {}
    with batches_of(2), Day(saved=(CUT, NEW, REJECTED, POSTED)) as d:
        d.json("shorts/_used_footage.json", {"shorts": []})
        watch.run = lambda count=None: d.run_with(real, count)       # main() only knows the real folders: it may never get to them here
        try:
            with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):
                out["refused"] = watch.main(["--clips", "0"]), d.batches()
                out["2"] = watch.main(["--clips", "2"]), results(watch.read_state(d.folder))
        finally:
            watch.run = real
    for count, want in ((1, 1), (3, 3)):
        with batches_of(2), Day(saved=(CUT, NEW, REJECTED, POSTED), dead=True) as d:
            d.json("shorts/_used_footage.json", {"shorts": []})
            waiting = list(results(d.run()).values())
            d.plan()
            out[f"{count} of 4"] = waiting, list(results(d.run(count=count)).values())
    return out == {"refused": (1, 0), "2": (0, {"001": "note", "002": "note"}), "1 of 4": ([None] * 4, ["note", None, None, None]),
                   "3 of 4": ([None] * 4, ["note", "note", "note", None])}, out


@check
def a_stopped_run_goes_on_and_watches_no_clip_twice():
    """the call dies while it watches the second of three clips: the first note counts, the second clip is spent and never asked for
    again, and the same command goes on with the third; one more run finds nothing left to do"""
    with Day(die_at=2) as d:
        first = results(d.run())
        d.plan()
        second = results(d.run())
        again = d.run()
        opened, record = d.lines("opened.txt"), {r["clip"][-3:]: r["result"] for r in d.read("watched.json")["watched"]}
    ok = (first == {"001": "note", "002": "no note", "003": None} and second == {"001": "note", "002": "no note", "003": "note"}
          and results(again) == second and opened == ["001", "002", "003"] and record == second)
    return ok, (first, second, opened, record)


@check
def one_watch_at_a_time_whatever_the_day():
    """while one watch.py still chooses its clips, before midnight, another is started after midnight: it is refused, asks Gemini nothing and makes
    no second day; so is making the page again; when the first is done the next may start"""
    said, first = [], iter([True])
    with Day(saved=(CUT, NEW)) as d:
        os.environ["FAKE_AGY"] = str(d.fake)

        def look(path, length):
            """The first run looks at its first clip (it looks at three at once): only now do the others start."""
            if next(first, False):
                for more in ("1", "page"):
                    said.append(subprocess.run([sys.executable, __file__, "--child", str(d.root), more], capture_output=True, text=True, timeout=120).stdout.strip())
            return length
        got = results(d.run(still=look))
        days, calls = [p.name for p in (d.root / "review").iterdir() if p.is_dir()], len(d.lines("calls.txt"))
        later = d.run(now=NOW + timedelta(days=1), count=1)
    return (all(s.startswith("watch.py is running already") for s in said) and len(said) == 2 and got == {"001": "note", "002": "note"} and days == ["2026-12-23"]
            and calls == 1 and isinstance(later, dict)), (said, got, days, calls, later if isinstance(later, str) else "")


@check
def a_failed_call_stops_the_run():
    """Gemini ends a call with an error after two notes (as one real call of Dec 22 did): the notes count, but the next call doesn't start, also not
    the one that only ranks; the same command later goes on with the clips that wait, and then a call ranks all the notes"""
    with batches_of(2), Day(saved=(CUT, NEW, REJECTED, POSTED), status="ERROR", no_ranking=True, ranking=[idea("004"), idea("001")], notes={"004": {"kind": "meme"}}) as d:
        d.json("shorts/_used_footage.json", {"shorts": []})
        first, calls = list(results(d.run()).values()), len(d.lines("calls.txt"))
        why = any("still wait (the last call failed: ERROR)" in m for m in d.said)
        d.plan(status="ERROR", ranking=[idea("004"), idea("001")], notes={"004": {"kind": "meme"}})
        second = d.run()                                                       # the other two, and that call fails too: no call ranks
        how, calls2 = second["ranking"]["how"], len(d.lines("calls.txt"))
        d.plan(ranking=[idea("004"), idea("001")])
        third, calls3 = d.run(count=0), len(d.lines("calls.txt"))
    ok = first == ["note", "note", None, None] and calls == 1 and why and list(results(second).values()) == ["note"] * 4 and calls2 == 2 and "the last call failed" in how
    return ok and third["ideas"] == ["004", "001"] and calls3 == 3, (first, calls, why, results(second), how, calls2, third["ideas"], calls3)


@check
def a_failed_ranking_can_be_tried_once_more():
    """the call that only ranks leaves nothing: the scores decide, and the same command later asks once more, and takes that; when it fails again no
    third call is made for these notes; one that worked isn't made again"""
    out = {}
    for name, later in (("then it works", {"ranking": [idea("003"), idea("001")]}), ("it never works", {"no_ranking": True})):
        with batches_of(2), Day(saved=(CUT, NEW, REJECTED), notes={"001": {"payoff": 9}, "003": {"kind": "meme"}}, no_ranking=True) as d:
            d.json("shorts/_used_footage.json", {"shorts": []})
            seen_ = [(d.run()["ideas"], len(d.lines("calls.txt")))]
            d.plan(**later)
            for _ in range(2):
                seen_.append((d.run(count=0)["ideas"], len(d.lines("calls.txt"))))
            out[name] = seen_
    by_score = ["001", "002", "003"]
    return out == {"then it works": [(by_score, 3), (["003", "001"], 4), (["003", "001"], 4)], "it never works": [(by_score, 3), (by_score, 4), (by_score, 4)]}, out


@check
def a_call_that_outlives_the_program_is_waited_for():
    """this program is killed while agy works: the next run waits for that same call, takes its notes and its ranking, and starts no second one"""
    with Day(slow=0.8, ranking=[idea("002")]) as d:
        os.environ["FAKE_AGY"] = str(d.fake)
        child = subprocess.Popen([sys.executable, __file__, "--child", str(d.root)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 60
        while not d.lines("opened.txt") and time.monotonic() < end:
            time.sleep(0.1)
        child.kill()
        child.wait()
        working = len(d.lines("opened.txt")) < 3
        state = d.run()
        got, ideas, opened, calls = results(state), state["ideas"], d.lines("opened.txt"), len(d.lines("calls.txt"))
    ok = working and got == {"001": "note", "002": "note", "003": "note"} and ideas == ["002"] and opened == ["001", "002", "003"] and calls == 1
    return ok, (working, got, ideas, opened, calls, d.said)


def call(**plan):
    """One call for two clips, of which the stand-in stops before it opens the second: (results, whether it said REJECTED, rows in the record)."""
    with Day(saved=(), known=False, **{"die_before": 2, **plan}) as d:
        os.environ["FAKE_AGY"] = str(d.fake)
        folder, said = d.root / "review" / "2026-12-23" / "watch", []
        (folder / "gemini" / "clips").mkdir(parents=True)
        clips = [{"clip": c, "video": P + CUT, "start_s": a, "end_s": a + 15.0, "length_s": 15.0} for c, a in (("001", 0.0), ("002", 15.0))]
        state = {"clips": clips, "batches": [], "finished": False}
        watch.watch_batch(folder, state, clips, d.root, AGY, "2026-12-23", said.append, lambda s: time.sleep(0.02))
        return results(state), any("REJECTED" in m for m in said), len(d.read("watched.json")["watched"])


@check
def a_call_that_did_what_it_may_not_is_rejected():
    """a command, the browser, a sub-agent (as a tool or as a step), a tool nobody knows, a file or a list outside its folder (straight,
    with .., as a file: address or inside another setting), a clip written over, another folder to start in, a line that can't be read:
    every note of that call is refused and it says why. The clip it opened is spent, and one that the refused tool names; the other
    stays free, unless the trace can't show what was opened (a sub-agent, another folder, a line that can't be read): then both are"""
    outside, clip = "C:\\AI\\gta\\marks.txt", "clips\\002.mp4"
    bad = {"command": [["run_command", {"CommandLine": "dir"}]], "browser": [["open_browser_url", {"Url": "https://example.com"}]],
           "new tool": [["view_everything", {"Path": "notes\\001.md"}]],
           "outside": [["read_file", {"Path": outside}]], "dots": [["read_file", {"Path": str(Path("..") / "watch.json")}]],
           "address": [["read_file", {"Path": "file:///C:/AI/gta/marks.txt"}]], "no file": [["read_file", {}]], "empty": [["read_file", {"Path": " "}]],
           "hidden": [["read_file", {"Path": "brief.md", "Also": {"list": [outside]}}]], "viewed": [["view_file", {"AbsolutePath": outside}]],
           "over": [["write_file", {"Path": "clips\\001.mp4"}]], "brief": [["edit_file", {"Path": "brief.md"}]],
           "another place": [["edit_file", {"Path": "notes\\001.md", "TargetFile": outside}]], "list": [["list_dir", {"DirectoryPath": "C:\\AI\\gta"}]],
           "list above": [["list_dir", {"DirectoryPath": ".."}]], "find": [["find_by_name", {"SearchDirectory": ".", "Pattern": "C:\\AI\\*.md"}]],
           "search": [["grep_search", {"SearchPath": "notes\\..\\..", "Query": "x"}]]}
    names_it = {"command on a clip": [["run_command", {"CommandLine": f"ffmpeg -i {clip} x.jpg"}]],
                "browser on a clip": [["open_browser_url", {"Url": "file:///C:/x/clips/002.mp4"}]]}
    unseen = {"agent": call(extra=[["invoke_subagent", {"Prompt": "help"}]]), "elsewhere": call(cwd="C:\\AI"), "agent step": call(step_type="subagent_update"),
              "half read": call(garbage=True)}
    one, two = ({"001": "rejected", "002": None}, True, 1), ({"001": "rejected", "002": "rejected"}, True, 2)
    got = {name: call(extra=extra) for name, extra in bad.items()}
    named = {name: call(extra=extra) for name, extra in names_it.items()}
    first = call(first=bad["command"], die_before=1)                                    # rejected before it opened anything: nothing is spent
    with Day(saved=(CUT,), extra=bad["command"]) as d:                                  # and once as the whole program does it
        whole = (results(d.run()), any("REJECTED" in m for m in d.said), len(d.read("watched.json")["watched"]))
    ok = all(v == one for v in got.values()) and all(v == two for v in (*named.values(), *unseen.values()))
    return ok and first == ({"001": None, "002": None}, True, 0) and whole == ({"001": "rejected"}, True, 1), (
        {k: v for k, v in got.items() if v != one}, named, unseen, first, whole)


@check
def a_harmless_step_rejects_nothing():
    """listing, searching and reading inside its own folder, the folder itself too, a plan with a path in its words, and a note's text
    that begins like a path ("~15s", "A: ...", an address): the call counts, and only the clip it opened is spent; a clip opened with
    the other reading tool is opened"""
    note = "notes\\001.md"
    fine = {"note": [["read_file", {"Path": note}]], "steps": [["update_steps", {"steps": [{"title": "see C:\\x"}]}]],
            "folder": [["read_file", {"Path": "."}]], "list": [["list_dir", {"DirectoryPath": "."}], ["list_dir", {"DirectoryPath": "clips"}], ["list_dir", {}]],
            "find": [["find_by_name", {"SearchDirectory": "clips", "Pattern": "*.mp4"}]], "search": [["grep_search", {"SearchPath": ".", "Query": "~15s"}]],
            "edit": [["edit_file", {"Path": note, "Target": "~15s", "Replacement": "A: he runs, https://x.y, ..\\z"}]],
            "write": [["write_file", {"Path": note, "FileText": "/launch\n~15s he falls"}]]}
    got = {name: call(extra=extra) for name, extra in fine.items()}
    viewed = call(unopened=["001"], extra=[["view_file", {"AbsolutePath": "clips\\001.mp4"}]])
    want = ({"001": "note", "002": None}, False, 1)
    return all(v == want for v in (*got.values(), viewed)), ({k: v for k, v in got.items() if v != want}, viewed)


@check
def a_clip_goes_into_at_most_two_calls():
    """two calls stop before they open a clip (the first one's state was written before calls were counted): it is left out and says why, it
    isn't called watched, and neither the next run nor the next day's gives it to Gemini again; calls that never reached Gemini don't
    count, and are one a run, not a loop. A call that did something counts, also when its trace shows no tool: lines that can't be read or a
    sub-agent spend the clip at once, a call that only answers in words is one of its two (when it ended with an error, the other one waits for
    the next run)"""
    with Day(saved=(CUT,), die_before=1) as d:
        got = [(results(d.run()), d.batches())]
        state = watch.read_state(d.folder)
        for b in state["batches"]:
            b.pop("steps", None)
        watch.write_state(d.folder, state)
        for now in (NOW, NOW, NOW + timedelta(days=1)):
            state = d.run(now=now)
            got.append((results(state), d.batches()))
        why, text, record = state["left_out"], (d.root / "review" / "2026-12-23" / "watch" / "ideas.html").read_text(encoding="utf-8"), d.read("watched.json")["watched"]
    dead = []
    for plan in (True, "ended", "error"):
        with Day(saved=(CUT,), dead=plan) as d:
            calls = [(results(d.run()), d.batches()) for _ in range(3)]
            d.plan()
            dead.append((calls, results(d.run())))
    paid = {}
    for plan, status in (("garbled", "ERROR"), ("subagent_update", "ERROR"), ("agent_response", "SUCCESS"), ("agent_response", "ERROR")):
        with Day(saved=(CUT,), dead=plan, status=status) as d:
            paid[plan, status] = [(results(d.run()), d.batches()) for _ in range(3)]
    ok = (got == [({"001": None}, 1), ({"001": "left out"}, 2), ({"001": "left out"}, 2), ({}, 2)] and record == []
          and "it was in 2 calls, and Gemini never opened it" in text and "given to Gemini in 2 calls already" in why[0]["why"]
          and dead == [([({"001": None}, n) for n in (1, 2, 3)], {"001": "note"})] * 3)
    ok = ok and paid == {("garbled", "ERROR"): [({"001": "rejected"}, 1)] * 3, ("subagent_update", "ERROR"): [({"001": "rejected"}, 1)] * 3,
                         ("agent_response", "SUCCESS"): [({"001": "left out"}, 2)] * 3,
                         ("agent_response", "ERROR"): [({"001": None}, 1), ({"001": "left out"}, 2), ({"001": "left out"}, 2)]}
    return ok, (paid, got, why, record, dead)


@check
@testkit.needs("gta")
def the_nine_real_traces_of_dec_22_pass():
    """the traces of the nine calls of Dec 22, which were read by hand and clean, have no problem, and all their notes are found"""
    home = Path("C:/AI/gta/review/2026-12-22/factory")
    names = {f"notes/{n:03d}.md" for n in range(1, 49)} | {"top10.md", "stranger/verdict.md"}
    got = {p.stem: watch.judge_trace(p, home, names) for p in (home / "scratch" / "agy").glob("*.jsonl")}
    notes = {n for v in got.values() for n in v["written"] if n.startswith("notes/")}
    return len(got) == 9 and not any(v["problems"] for v in got.values()) and len(notes) == 48, {k: v["problems"] for k, v in got.items()}


@check
def a_note_about_a_clip_it_never_opened_is_refused():
    """the call writes a note for the second clip without opening it: that note is refused and kept beside the trace, and the others count.
    The clip cost nothing, so it goes into one more call: opened there, its new note counts; made up again, the clip is left out, and is
    never called watched"""
    with Day(unopened=["002"]) as d:
        got, calls, kept = d.run(), d.batches(), sorted(p.name for p in (d.folder / "agy").glob("*never-opened.md"))
        record = [r["clip"][-3:] for r in d.read("watched.json")["watched"]]
        said = sum("without opening the clip" in m for m in d.said)
    with Day(unopened=["002"]) as d:
        first = results(d.run(count=3))
        d.plan()
        later = results(d.run())
    ok = (results(got) == {"001": "note", "002": "left out", "003": "note"} and "never opened it" in got["clips"][1]["why_not"] and calls == said == 2
          and kept == ["batch1-002-never-opened.md", "batch2-002-never-opened.md"] and record == ["001", "003"])
    return ok and first == {"001": "note", "002": None, "003": "note"} and later == {c: "note" for c in ("001", "002", "003")}, (got["clips"], calls, kept, record, first, later)


@check
def a_file_that_can_not_be_cut_does_not_stop_the_others():
    """one saved clip is damaged after the choice: it is left out and says why, isn't counted as watched, and the others are watched"""
    with Day(saved=(CUT, FREE)) as d:
        real = watch.cut

        def damaged(rows, *more):
            Path(rows[0]["source"]).write_bytes(b"not a video")
            return real(rows, *more)
        watch.cut = damaged
        try:
            got = d.run()
        finally:
            watch.cut = real
        record = [r["clip"][-3:] for r in d.read("watched.json")["watched"]]
    return results(got) == {"001": "left out", "002": "note"} and "couldn't be cut" in got["clips"][0]["why_not"] and record == ["002"], (got, record)


@check
def the_prompt_has_each_clips_length_and_the_laptop_stays_free():
    """the prompt names every clip with its length, never longer than the file; the brief is the owner's, byte for byte, and nothing after it
    when nothing is posted or drafted; the model and mode are Dec 22's; heavy.py's lock is not held while agy works"""
    with Day() as d:
        got = d.run()
        prompt, call, held = json.loads(d.lines("prompts.txt")[0]), d.lines("calls.txt")[0], d.lines("heavy.txt")
        brief = (d.folder / "gemini" / "brief.md").read_bytes() == watch.BRIEF.read_bytes()
        told = {c: float(s) for c, s in re.findall(r"clips.(\d{3})\.mp4: ([\d.]+) s long", prompt)}
        real = {p.stem: watch.saved_clips.duration_of(p) for p in (d.folder / "gemini" / "clips").iterdir()}
    ok = (set(told) == set(real) == {"001", "002", "003"} and all(0 <= real[c] - told[c] < 0.11 for c in told) and brief and set(held) == {"False"}
          and "--model gemini-4-carbon-high" in call and "--mode accept-edits" in call and "--output-format stream-json" in call)
    return ok, (told, real, call, held, results(got))


@check
def a_clip_posted_while_it_waited_is_not_watched():
    """the run waits for quota after its choice, and the owner posts one of the clips meanwhile: that one is left out, the others are watched"""
    with Day(die_at=1) as d:
        d.run()
        name = d.read_clip("002")["video"]
        d.json("shorts/_used_footage.json", {"shorts": [{"name": "new one", "status": "posted", "spans": [[name, 3.0, 9.0]]}]})
        d.plan()
        got = d.run()
    return results(got) == {"001": "no note", "002": "left out", "003": "note"} and "posted" in got["clips"][1]["why_not"], got["clips"]


@check
def a_note_is_read_by_its_five_lines_or_its_own_words():
    """the five fixed lines win over the words; without them Dec 22's way of writing is read; a missing score, a payoff past the clip's
    end and a kind that isn't one are faults; a story line that is missing is "unsure" """
    fixed = watch.read_note("- What happens: He runs.\n- The payoff: At 9s he falls.\nPAYOFF SECOND: 12.5\nKIND: npc\nSTOP SCORE: 6\nPAYOFF SCORE: 7\nMAIN STORY: no - a street")
    old = watch.read_note("# Clip 040\n- **What happens:** He runs.\n- **The payoff:** Starting at `31s`, he falls (22s before).\n- **Kind:** car\n"
                          "- **Stop score:** 3/10 \u2014 dark\n- **Payoff score:** 8/10\n- **Problems:** not a main-story scene")
    broken = [watch.note_fault(watch.read_note(t), 20.0) for t in (
        "- What happens: x\nPAYOFF SECOND: 25\nKIND: npc\nSTOP SCORE: 6\nPAYOFF SCORE: 7", "- What happens: x\nPAYOFF SECOND: 5\nKIND: npc\nSTOP SCORE: 6",
        "- What happens: x\nPAYOFF SECOND: 5\nKIND: great\nSTOP SCORE: 6\nPAYOFF SCORE: 7", "")]
    ok = ((fixed["payoff_s"], fixed["kind"], fixed["stop"], fixed["payoff"], fixed["story"]) == (12.5, "npc", 6, 7, "no") and watch.note_fault(fixed, 20.0) is None
          and (old["payoff_s"], old["kind"], old["stop"], old["payoff"], old["story"]) == (31.0, "car", 3, 8, "unsure")
          and "20.0 s long" in broken[0] and "payoff score" in broken[1] and "kind" in broken[2] and bool(broken[3]))
    return ok, (fixed, old, broken)


@check
def minutes_and_seconds_are_a_second_too():
    """PAYOFF SECOND: 0:31 is second 31, and 1:02.5 is 62.5; in a note without that line so is "At 0:31 he falls"; a picture's shape (9:16) is no
    time, and a time of the whole recording (12:31) is no second of a clip"""
    line = lambda s: watch.read_note(f"- What happens: x\nPAYOFF SECOND: {s}\nKIND: npc")["payoff_s"]
    words = lambda s: watch.read_note(f"- What happens: x\n- The payoff: {s}\nKIND: npc")["payoff_s"]
    got = [line(s) for s in ("0:31", "00:31", "1:02.5", "31", "18.5 s", "0:07 (7 s)", "12:31", "9:16")]
    said = [words(s) for s in ("At 0:31 he falls", "In a 9:16 crop, at 12s, he falls", "At 5s (0:05) he falls", "At 1:02s he falls", "He falls in a 9:16 crop")]
    return got == [31.0, 31.0, 62.5, 31.0, 18.5, 7.0, None, None] and said == [31.0, 12.0, 5.0, 62.0, None], (got, said)


@check
def the_brief_and_the_prompt_ask_for_what_is_read():
    """a note written word for word as docs/watch-brief.md asks is read whole: its five last lines, the viewer takeaway and "already obvious"; the
    brief's five last lines are the prompt's, with the same kinds; "already obvious" is read with or without bold, a colon or a reason, and the
    answer counts, not a "yes" in its reason; "unsure" is unsure, and a note of before Dec 23 c says nothing about it"""
    brief = watch.BRIEF.read_text(encoding="utf-8")
    asked = [line[2:].split(":")[0] for line in brief.splitlines() if line.startswith("- ") and ":" in line]
    said = {"What happens": "He runs at 3s.", "What is said or heard that matters": "\"Yes, officer: no\" (4s)", "The payoff": "At 9s the cop lets him go.",
            "Viewer takeaway": "Cops let you go if you film them.", "Already obvious?": "no \u2014 yes, players film, but not cops", "Best first frame": "6-9 s, bright",
            "First line": "Film a cop?", "Problems": "swearing: \"no\" at 5s"}
    five = lambda text: re.findall(r"^(PAYOFF SECOND|KIND|STOP SCORE|PAYOFF SCORE|MAIN STORY): <(?:one of: ([a-z, ]+))?", text, re.MULTILINE)
    end = "PAYOFF SECOND: 9.5\nKIND: npc\nSTOP SCORE: 6\nPAYOFF SCORE: 8\nMAIN STORY: no - a street"
    got = {bold: watch.read_note("".join(f"- {bold}{k}:{bold} {said.get(k, '?')}\n" for k in asked[:8]) + "\n" + end) for bold in ("", "**")}
    want = {"payoff_s": 9.5, "kind": "npc", "stop": 6, "payoff": 8, "story": "no", "story_why": "a street", "what": said["What happens"], "first_line": said["First line"],
            "problems": said["Problems"], "payoff_text": said["The payoff"], "takeaway": said["Viewer takeaway"], "obvious": "no", "obvious_why": "yes, players film, but not cops"}
    ways = ("- **Already obvious?** Yes \u2014 crashes eject you", "Already obvious?: YES", "- Already obvious? (yes or no): yes, all know", "* Already obvious?: unsure", "- Problems: already obvious to me")
    answers = [watch.read_note(w)["obvious"] for w in ways]
    ok = set(said) <= set(asked) and got[""] == got["**"] == want and len(five(brief)) == 5 and five(brief) == five(watch.BATCH_PROMPT)
    return ok and answers == ["yes", "yes", "yes", "unsure", None], (asked, got, five(brief), five(watch.BATCH_PROMPT), answers)


@check
def a_test_can_not_start_the_real_agy():
    """without a stand-in, watch.py refuses to run agy or to ask the local model while the tests' guard is on: a forgotten one would spend
    the owner's quota"""
    said = []
    for real in (watch.agy_command, lambda: watch.ask_local(watch.READ, {}, watch.SEEN)):
        try:
            said.append(real())
        except watch.WatchError as e:
            said.append(str(e))
    return said == ["a test may not start the real agy", "a test may not ask the real model"], said


# --- 3. Does the note fit the picture? ---

BEACH = {"place": "a beach", "light": "bright day", "main_person": "a man in red shorts, waving", "others": "a dog", "vehicles": "none",
         "happening": "The man falls over.", "stands_out": "the dog", "words": ["Local: Get off my beach, man!"]}
CLAIM = {"place": "a beach", "light": "bright day", "people": "a man waving", "vehicles": "none", "event": "a man falls over"}


def model(seen=BEACH, claim=CLAIM, topics=("match", "match", "unsaid", "match"), asked=None):
    """A stand-in for the local model, which keeps what it was asked."""
    def ask(name, fill, properties, jpeg=None):
        if asked is not None:
            asked.append((name, dict(fill), jpeg))
        return {watch.READ: seen, watch.CLAIM: claim}.get(name, {t: {"why": "x", "verdict": v} for t, v in zip(watch.TOPICS, topics)})
    return ask


NOTE = ("- **What happens:** Jason waves at 3s.\n- **What is said or heard:** \"Get off my beach, man\" (4s)\n- **The payoff:** At 5s he falls over.\n"
        "PAYOFF SECOND: 5\nKIND: npc\nSTOP SCORE: 6\nPAYOFF SCORE: 7\nMAIN STORY: no - none")


@check
def the_reader_never_sees_the_note():
    """the first question goes out with the picture and nothing else: no word of the note is in it, not even filled into the prompt; the
    note goes only to the second question, which gets no picture, and there Jason is "a man", as a picture shows no names"""
    asked = []
    with tempfile.TemporaryDirectory() as box:
        got = watch.check_note(NOTE, video(30), 30.0, Path(box) / "f.jpg", model(asked=asked))
        size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(Path(box) / "f.jpg")],
                              capture_output=True, text=True).stdout.strip()
    names, fills, pictures = zip(*asked)
    ok = (names == (watch.READ, watch.CLAIM, watch.COMPARE) and fills[0] == {} and pictures[0] and pictures[1] is None and pictures[2] is None
          and "a man" in fills[1]["NOTE"] and "Jason" not in fills[1]["NOTE"] and "{" not in watch.vlm.load_prompt(watch.READ)[0]
          and got["fits"] is True and size == "960,1620")
    return ok, (names, fills[0], fills[1], size, got["why"])


@check
def a_note_that_does_not_fit_its_frames_is_caught():
    """most topics clash, or too little matches, or it is day in one and night in the other: it doesn't fit; what one side says nothing
    about never counts as a match, whatever the comparer answers; words that were read in the picture and are quoted in the note
    settle it, but only 4 in a row or 3 long ones"""
    verdict = lambda text=NOTE.replace("beach", "street"), **more: watch.check_note(text, video(30), 30.0, VIDEOS / "f.jpg", model(**more))["fits"]
    night = {**BEACH, "light": "night"}
    got = {"fits": verdict(), "clash": verdict(topics=("clash", "clash", "unsaid", "match")), "one match": verdict(topics=("match", "unsaid", "unsaid", "unsaid")),
           "even": verdict(topics=("match", "clash", "unsaid", "match")), "tie": verdict(topics=("match", "clash", "clash", "match"), claim={**CLAIM, "vehicles": "a bus"},
                                                                                         seen={**BEACH, "vehicles": "a boat"}),
           "nothing said": verdict(topics=("match", "match", "match", "unsaid"), claim={**CLAIM, "people": "none"}), "night": verdict(seen=night, topics=("match", "unsaid", "unsaid", "match")),
           "same words": verdict(NOTE, topics=("clash",) * 4), "few words": verdict(NOTE.replace("Get off my beach, man", "off my"), topics=("clash",) * 4)}
    want = {"fits": True, "clash": False, "one match": False, "even": True, "tie": False, "nothing said": False, "night": True, "same words": True, "few words": False}
    return got == want, got


@check
def what_can_not_be_checked_is_never_called_right():
    """a payoff past the clip's end, a note without its fields and an answer the model can't give: "not checked", never True"""
    dead = lambda name: (lambda n, *a: None if n == name else model()(n, *a))
    with tempfile.TemporaryDirectory() as box:
        frames = Path(box) / "f.jpg"
        got = [watch.check_note(NOTE.replace("SECOND: 5", "SECOND: 35"), video(30), 30.0, frames, model()), watch.check_note("nothing here", video(30), 30.0, frames, model()),
               *(watch.check_note(NOTE, video(30), 30.0, frames, dead(n)) for n in (watch.READ, watch.CLAIM, watch.COMPARE)),
               watch.check_note(NOTE, Path(box) / "gone.mp4", 30.0, frames, model())]
    return all(g["fits"] is None and g["why"] for g in got), got


@check
def the_label_comes_from_the_measured_numbers():
    """at most 6 of 48 good notes flagged, at least 16 of 20 wrong pairs caught, and 008 caught: reliable; one short of any of them, or a
    prompt changed since the numbers were taken: not reliable yet"""
    good = {"check": watch.prompts_hash(), "good": 48, "flagged": 6, "wrong": 20, "caught": 16, "known_wrong_caught": True}
    got = [watch.reliable({**good, **more})[0] for more in ({}, {"flagged": 7}, {"caught": 15}, {"known_wrong_caught": False}, {"check": "another"}, {"good": 40, "flagged": 0})]
    return got == [True, False, False, False, False, False], got


@check
def the_proofs_wrong_pairs_are_fair():
    """the 20 pairs are the committed ones: 20 notes, 20 clips, none its own, and the same again from the same seed; the payoff second is
    inside the wrong clip"""
    day = {f"{n:03d}": (NOTE.replace("SECOND: 5", f"SECOND: {n}"), None, 30.0 + n) for n in range(1, 49)}
    first, again = watch_proof.choose_pairs(day), watch_proof.choose_pairs(day)
    kept = json.loads(watch_proof.PAIRS.read_text(encoding="utf-8"))["pairs"]
    fair = lambda pairs: len(pairs) == len({n for n, _ in pairs}) == len({c for _, c in pairs}) == 20 and all(n != c for n, c in pairs)
    return first == again and fair(first) and fair(kept) and all(int(n) + 2 <= day[c][2] for n, c in first), (first, kept)


# --- 4. Ranking and the page ---

def page_of(day):
    return (day.folder / "ideas.html").read_text(encoding="utf-8")


def idea(clip, **more):
    return {"clip": clip, "title": f"Title {clip}", "why": "w", "first_line": f"Say {clip}", "risk": "r", **more}


@check
def a_note_that_disagrees_with_its_frames_gets_a_badge():
    """four clips watched; the picture of the second doesn't fit its note, and the third couldn't be checked: both notes are ranked like the
    others and stay on the page, the one with "The picture may not match this note" and why, the other with "Not checked"; the two that
    passed have no badge. A note that can't be used at all (no payoff score) still is no idea"""
    def ask(name, fill, properties, jpeg=None):
        if name == watch.COMPARE and "liar" in fill["NOTE"]:
            return model(topics=("clash",) * 4)(name, fill, properties)
        if name == watch.CLAIM:
            return None if "clip 003" in fill["NOTE"] else {**CLAIM, "people": "liar" if "clip 002" in fill["NOTE"] else "a man"}
        return model()(name, fill, properties)
    kinds = {"001": {"kind": "test"}, "002": {"kind": "meme"}, "003": {"kind": "test"}, "004": {"kind": "meme"}}
    order = [idea("002"), idea("003"), idea("004"), idea("001")]
    with batches_of(2), Day(saved=(CUT, NEW, FREE, PART), notes=kinds, ranking=order) as d:
        state = d.run(ask=ask)
        given = sorted(p.name for p in (d.folder / "ranking").rglob("notes/*.md"))
        text = page_of(d)
    parts = {c: next(p for p in text.split("<section")[1:] if f"Title {c}" in p) for c in state["ideas"]}
    badge = {c: re.findall(r'class="badge">([^<]*)<', p) for c, p in parts.items()}
    with Day(saved=(CUT, NEW), notes={"001": {"text": "- What happens: x\nPAYOFF SECOND: 5\nKIND: npc\nSTOP SCORE: 6"}}, ranking=[idea("001"), idea("002")]) as d:
        unusable, said = d.run()["ideas"], page_of(d)
    ok = (state["ideas"] == ["002", "003", "004", "001"] and given == [f"{c}.md" for c in ("001", "002", "003", "004")]
          and len(badge["002"]) == 1 and badge["002"][0].startswith("The picture may not match this note") and "different: place, people, event" in badge["002"][0]
          and len(badge["003"]) == 1 and badge["003"][0].startswith("Not checked") and badge["004"] == badge["001"] == [])
    return ok and unusable == ["002"] and "no payoff score" in said, (state["ideas"], given, badge, unusable)


@check
def what_the_channel_told_already_is_in_the_brief_and_on_the_page():
    """after the owner's own brief, Gemini gets the names of the posted topics and the titles of the drafts (once each), when it watches and
    when it ranks, and is told to write a note for every clip all the same; an idea says on the page which of them it repeats, and by
    which words: by a topic's rule, by a title, or because Gemini's note says so; one that repeats nothing says nothing"""
    topics = [{"name": "cops forget you", "posted": "2026-11-19", "rules": [{"words": ["cops forget"]}]},
              {"name": "The Tiger In The Mansion", "posted": None, "rules": [{"category": ["crash"]}]}]
    draft = lambda title: {"title": title, "lines": [{"say": "x"}]}
    order = [idea("001", title="Cops forget your face"), idea("002", title="A bridge that opens"), idea("003", title="A dog on a roof"),
             idea("004", title="A man juggles")]
    notes = {"001": {"kind": "test"}, "002": {"kind": "meme"}, "003": {"kind": "test"}, "004": {"kind": "meme"}}
    notes["003"]["text"] = ("- What happens: A dog.\n- The payoff: At 5s it barks.\n- Problems: REPEATS The Tiger In The Mansion. Dark too.\n"
                            "PAYOFF SECOND: 5\nKIND: test\nSTOP SCORE: 6\nPAYOFF SCORE: 7\nMAIN STORY: no - none")
    with batches_of(2), Day(saved=(CUT, NEW, FREE, PART), notes=notes, ranking=order) as d:
        d.json("posted_topics.json", {"topics": topics})
        for n, title in enumerate(("This Bridge REALLY Opens", "This Bridge REALLY Opens", "the tiger in the mansion")):
            d.json(f"examples/d{n}.json", draft(title))
        d.run()
        briefs = [p.read_bytes() for p in (d.folder / "gemini" / "brief.md", d.folder / "ranking" / "1" / "brief.md")]
        text = page_of(d)
    own = watch.BRIEF.read_bytes()
    added = [b[len(own):].decode("utf-8") for b in briefs]
    parts = {c: next(p for p in text.split("<section")[1:] if f"Clip {c}" in p) for c in ("001", "002", "003", "004")}
    said = {c: re.findall(r"<dt>May repeat</dt><dd>(.*?)</dd>", p) for c, p in parts.items()}
    ok = (all(b.startswith(own) for b in briefs) and added[0] == added[1] and "cops forget you" in added[0] and added[0].count("This Bridge REALLY Opens") == 1
          and added[0].lower().count("the tiger in the mansion") == 1 and "for every clip" in added[0])
    return ok and "cops forget you" in said["001"][0] and "2026-11-19" in said["001"][0] and "This Bridge REALLY Opens" in said["002"][0] and "draft" in said["002"][0] and (
        "Gemini says" in said["003"][0] and "The Tiger In The Mansion" in said["003"][0]) and said["004"] == [], (added, said)


@check
def what_every_player_knows_is_no_idea():
    """a note that answers "already obvious: yes" is no idea, whatever its scores and the ranking say, and is listed with that reason, also when
    its score is too low as well; an idea shows its viewer takeaway and why it isn't obvious; one whose note says nothing about either stays, and the page says so"""
    notes = {"001": {"payoff": 9, "obvious": "yes \u2014 crashes throw you out.", "takeaway": "none"}, "002": {"kind": "meme", "obvious": "no \u2014 few film cops", "takeaway": "Cops <hate> cameras."},
             "003": {"kind": "test"}, "004": {"payoff": 4, "obvious": "yes: falling kills"}}
    with Day(saved=(CUT, NEW, FREE, PART), notes=notes, ranking=[idea("001"), idea("002"), idea("003")]) as d:
        ideas, text = d.run()["ideas"], page_of(d)
    parts = {c: next((p for p in text.split("<section")[1:] if f"Clip {c}" in p.split("</section>")[0]), "") for c in ("002", "003")}
    row = lambda part, name: (re.findall(rf"<dt>{name}</dt><dd>(.*?)</dd>", part) or [None])[0]
    got = {c: (row(p, "Viewer takeaway"), row(p, "Already obvious")) for c, p in parts.items()}
    listed = [next((x for x in text.split("<li>") if f"Clip {c}" in x), "") for c in ("001", "004")]
    ok = got == {"002": ("Cops &lt;hate&gt; cameras.", "no: few film cops"), "003": ("its note doesn&#x27;t say", "its note doesn&#x27;t say")}
    return ok and ideas == ["002", "003"] and "already obvious: crashes throw you out." in listed[0] and ".." not in listed[0] and "already obvious: falling kills" in listed[1], (ideas, got, listed)


@check
def the_owners_limits_hold_whatever_the_ranking_says():
    """at most 5 ideas, 1 car, 2 of a kind, and no clip twice or that isn't in the list; a payoff score of 5 is never an idea"""
    kinds = {"a": "car", "b": "car", "c": "npc", "d": "npc", "e": "npc", "f": "test", "g": "meme", "h": "story"}
    got = watch.pick(["b", "a", "zz", "c", "c", "d", "e", "f", "g", "h"], kinds)
    with Day(notes={"001": {"payoff": 5}, "002": {"kind": "car"}, "003": {"kind": "car", "payoff": 6}}, ranking=[idea("001"), idea("003"), idea("002")]) as d:
        ideas, text = d.run()["ideas"], page_of(d)
    return got == ["b", "c", "d", "f", "g"] and ideas == ["003"] and "payoff score 5 of 10" in text, (got, ideas)


@check
def no_good_idea_today_is_an_answer():
    """every payoff is 5: no ranking call is made, and the page says so; the owner can still play each clip there, and one that may be
    main story says MAYBE STORY there too"""
    with Day(notes={"001": {"payoff": 5}, "002": {"payoff": 5, "story": "yes - a cutscene"}, "003": {"payoff": 5}}) as d:
        state = d.run()
        calls, text = len(d.lines("calls.txt")), page_of(d)
    return state["ideas"] == [] and calls == 1 and "No good idea today" in text and "<section" not in text and "nothing you must do" in text and all(
        f'href="gemini/clips/{c}.mp4"' in text for c in ("001", "002", "003")) and text.count("MAYBE STORY, ask the owner (a cutscene)") == 1, (state["ideas"], calls)


@check
def without_a_ranking_the_scores_decide():
    """the ranking call used a tool it may not, or the quota is too low for it: the clips go by payoff, then stop score, and the page says so"""
    scores = {"001": {"payoff": 7}, "002": {"payoff": 9, "kind": "meme"}, "003": {"payoff": 7, "stop": 9}}
    with batches_of(2), Day(notes=scores, ranking=[idea("001")], rank_extra=[["run_command", {"CommandLine": "dir"}]]) as d:
        bad, said = d.run()["ideas"], page_of(d)
    with batches_of(2), Day(notes=scores, ranking=[idea("001")]) as d:             # the notes of two calls, then little quota is left
        d.run()
        d.plan(quota=[8, 90])
        state = watch.read_state(d.folder)
        state.pop("ranking")
        low = watch.rank(d.folder, state, watch.read_taken(d.root), AGY, {"five": 8, "week": 90}, lambda m: None), state["ranking"]["how"]
    return bad == ["002", "003", "001"] and "was rejected" in said and low[0] == ["002", "003", "001"] and "too little" in low[1], (bad, low)


@check
def one_call_watches_and_ranks():
    """the call that watches also ranks, at its end and by the owner's limits: one call in all, the ideas in Gemini's order with its titles, and
    the same command later makes no other for them. An empty list is an answer: no idea, and the page says that Gemini left the clip out.
    With clips for two calls only the first is asked to rank as well, and a third ranks all the notes"""
    order, out = [idea("002"), idea("001")], {}
    for name, ranking in (("ranked", order), ("none", [])):
        with Day(saved=(CUT, NEW), notes={"001": {"payoff": 9}}, ranking=ranking) as d:
            state, text, prompt = d.run(), page_of(d), json.loads(d.lines("prompts.txt")[0])
            again = d.run(count=1)
            out[name] = (state["ideas"], state["ranking"]["how"], again["ideas"], len(d.lines("calls.txt")), (d.folder / "ranking").exists(), text.count("Title 0"),
                         text.count("Gemini left it out of its ranking"))
    with batches_of(2), Day(saved=(CUT, NEW, REJECTED), notes={"003": {"kind": "meme", "payoff": 9}}, ranking=order) as d:
        d.json("shorts/_used_footage.json", {"shorts": []})
        two, asked = d.run()["ideas"], ["ranking.json" in p for p in d.lines("prompts.txt")]
    ok = out == {"ranked": (["002", "001"], "by Gemini", ["002", "001"], 1, False, 2, 0), "none": ([], "by Gemini", [], 1, False, 0, 2)}
    ok = ok and all(x in prompt for x in ("at most 5, at most 1 of the kind car, at most 2 of", "under 6", "already obvious", "Write only these notes and ranking.json, then stop"))
    return ok and two == ["002", "001"] and asked == [True, False, True], (out, two, asked, prompt)


@check
def a_ranking_that_is_missing_costs_no_second_call():
    """the call that watched left no ranking.json, one that isn't a list, one cut short, one that its trace doesn't show, or a list that names none
    of its clips: the scores decide, the page says so, and neither this run nor the next asks Gemini to rank them"""
    out = {}
    for name, plan in (("missing", {"no_ranking": True}), ("no list", {"rank_text": '{"clip": "002"}'}), ("cut short", {"rank_text": '[{"clip": "002"'}),
                       ("other names", {"ranking": [idea("2"), "002"]}), ("not in the trace", {"ranking": [idea("001")], "silent": True})):
        with Day(saved=(CUT, NEW), notes={"002": {"payoff": 9}}, **plan) as d:
            state = d.run()
            again = d.run(count=1) if name == "missing" else state
            out[name] = (state["ideas"], state["ranking"]["how"], again["ideas"], len(d.lines("calls.txt")), "left no ranking" in page_of(d))
    return out == dict.fromkeys(out, (["002", "001"], "by their scores: the call that watched them left no ranking", ["002", "001"], 1, True)), out


@check
def the_page_opens_offline_and_says_what_it_must():
    """every picture and video of the page is a file beside it, nothing comes from the internet, there is no button; what a note says is
    text, not code; each idea has its first line, its payoff second here and in the recording, its risk and its status"""
    script = {"title": "t", "lines": [{"say": "x", "beats": [{"file": f"marked/{P}{FREE}.mp4", "at": "0:40", "seconds": 1}]}]}
    sly = "<script>alert(1)</script>"
    with Day(notes={"002": {"story": "unsure - a mission partner", "kind": "meme"}, "003": {"kind": "test"}},
             ranking=[idea("001", title=sly), idea("003"), idea("002")]) as d:
        d.json("examples/small-draft.json", script)
        state, text = d.run(), page_of(d)
        files = re.findall(r'(?:src|poster|href)="([^"]+)"', text)
        there = all((d.folder / f).is_file() for f in files)
    first = text[text.index('id="idea-1"'):text.index('id="idea-2"')]
    ok = (len(files) == 9 and there and not re.search(r"https?://|<button|<script", text) and "&lt;script&gt;" in text
          and "draft exists: small-draft shows 1.0 s" in first and re.search(r"second 5 of this clip \(0:20\.\d in", first) and "Say 001" in first and "Biggest risk" in first
          and text.count("free: not posted, no draft") == 2 and text.count("MAYBE STORY, ask the owner (a mission partner)") == 1)
    return ok, (files, there, state["ideas"], first)


@check
def an_idea_that_was_posted_since_leaves_the_page():
    """the page is made again (--page, or by the next run) after the owner posted one of its clips: that one is gone from the ideas, the
    page says it is posted, and no new ranking call is made for it, whether the call that watched ranked them or a call of its own"""
    out = []
    for size in (8, 2):
        with batches_of(size), Day(ranking=[idea("001"), idea("002")], notes={"002": {"kind": "meme"}}) as d:
            before = d.run()["ideas"]
            name = d.read_clip("001")["video"]
            d.json("shorts/_used_footage.json", {"shorts": [{"name": "new one", "status": "posted", "spans": [[name, 40.0, 49.0]]}]})
            watch.remake_page(d.root, lambda m: None, d.root / "examples", d.root / "posted_topics.json")
            text, calls = page_of(d), len(d.lines("calls.txt"))
            d.plan(quota=[30, 90])
            after, again = d.run()["ideas"], len(d.lines("calls.txt"))
        gone = 'src="gemini/clips/001.mp4"' not in text and 'src="gemini/clips/002.mp4"' in text and "its seconds are posted now" in text
        out.append((before, gone, after, calls, again))
    return out == [(["001", "002"], True, ["002"], 1, 1), (["001", "002"], True, ["002"], 3, 3)], out


@check
def a_whole_run_changes_nothing_of_the_owners():
    """after a whole run every recording and record is as it was, byte for byte: only review and the watched record are new; a dry run
    writes nothing at all, and asks nobody"""
    mine = lambda d: {k: v for k, v in tree(d.root).items() if not k.startswith("review/") and k != "watched.json"}
    with Day(moments=[moment(1, REC, 20, 30, 25)]) as d:
        before, said = tree(d.root), []
        watch.dry_run(2, d.root, said.append)
        dry = tree(d.root) == before and not d.lines("calls.txt") and sum(m.endswith("  your saved clip") for m in said) == 2
        first = mine(d)
        state = d.run()
        same = mine(d) == first
    return dry and same and len(state["clips"]) == 4, (dry, same, said)


def main():
    if sys.argv[1:2] == ["--child"]:                     # another watch.py: --child ROOT [how many days later, or page]
        root, days = Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "0"
        given = {"log": lambda m: None, "examples": root / "examples", "posted": root / "posted_topics.json"}
        try:
            if days == "page":
                watch.remake_page(root, **given)
            else:
                watch.run(root=root, agy=AGY, now=NOW + timedelta(days=int(days)), ask=model(), **given)
        except watch.WatchError as e:
            print(e)
        return True
    return testkit.run(CHECKS)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
