"""Checks for the content bank (PR 32: bank.py, and what launch.py and footage_short.py do with it): everything mined and
kept, labels from the peak, shelves, statuses, footage locked only when it is posted, the migration, the review page and
the picker. No Ollama: the indexes, the vision model's answers and the sounds are made up here (launchtest's made-up
recording), or copied from the real M24.

  .venv\\Scripts\\python.exe banktest.py
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import bank
import clip
import footage_short
import index
import indextest
import launch
import launchtest as lt
import library
import safety
import testkit
import truth
from footagetest import made_up_index, made_up_timeline, seg

HERE = Path(__file__).resolve().parent
CHECKS = []
# The owner's posted list as it was on Nov 23 (a copy): the next posted Short must change no check here.
launch.POSTED_FILE = HERE / "testdata" / "posted_topics_2026-11-23.json"


def check(fn):
    CHECKS.append(fn)
    return fn


def quiet(*_):
    return None


# --- Made-up recordings ---

def sheets_of(duration, lines=(), activity="driving"):
    """A sheet every 6 s; lines: {second: (text, activity)} or (text, activity, vehicle)."""
    lines = dict(lines)
    out = []
    for k in range(int(duration // 6)):
        t = k * 6.0
        text, act, *vehicle = lines.get(t, (f"Player drives down a city street", activity))
        out.append({"t": t, "file": f"frames/{index.frame_name(t)}", "error": None, "notable": text, "activity": act,
                    "vehicle": vehicle[0] if vehicle else "car", "police_visible": False, "confidence": 0.9, "hud_stars": 0})
    return out


def made_up(stem="GTA_20261119120000", duration=600.0, lines=(), segs=None, counts=None, loud=(), change=(), hud6=(),
            mode="hud"):
    """What bank.load_recs gives for one recording. loud, change: {second: z-score}."""
    segs = segs or [seg(0, duration, "driving")]
    for s in segs:
        s.setdefault("decided_by", "model")
    n = int(duration * 2)
    counts = counts or [0] * n
    idx = made_up_index(stem, segs, duration, made_up_timeline(counts))
    idx["sheets"] = sheets_of(duration, lines)
    idx["profile"] = {"name": "gta6" if mode == "hud" else "gta6_nohud"}
    if mode == "nohud":
        idx.pop("_timeline")
    act = [0.0] * n
    rec = launch.recording_data(stem, idx, act, mode, 0.0)
    L, C = [0.0] * n, [0.0] * n
    for t, v in dict(loud).items():
        L[int(t * 2)] = v
    for t, v in dict(change).items():
        C[int(t * 2)] = v
    rec["raw"] = {"act": act, "loud": L, "change": C, "hud6": {"events": list(hud6)}}
    return rec


def answer(note, **yes):
    return {"note": note, **{k: False for k in safety.WHAT}, **{k: False for k in safety.SEEN}, **yes}


def look(a, b, note, every=1.0, **yes):
    """One saved answer of the safety question for the frames a..b."""
    return {"from_s": a, "to_s": b, "every_s": every, "answer": answer(note, **yes)}


def one(rec, t):
    """The moment of the big kinds whose events hold second t."""
    ms, _ = bank.mine_all(rec)
    return next(m for m in ms if m["family"] == "main" and any(e["t0"] <= t <= e["t1"] for e in m["events"]))


def labelled(rec, t, answers):
    m = one(rec, t)
    sheets, _ = bank.look_at(m, list(answers), None, None)
    bank.set_label(m, rec, sheets)
    m["questions"] = []
    m["shelf"] = bank.shelf_of(m)
    return m


class StandIn:
    """A vision model that answers the safety question with one note, counting how often it is asked. cache_dir: it keeps
    its answers there the way vlm does. only: the stretches it says that about (a plain street elsewhere)."""

    def __init__(self, note="Player drives down a city street", cache_dir=None, only=None, **yes):
        self.calls, self.cached, self.note, self.yes, self.cache_dir, self.model = 0, 0, note, yes, cache_dir, "made up"
        self.only = only

    def look(self, path, a, b, every, work):
        out = []
        for f0, f1, _ in safety.sheet_times(a, b, every):
            self.calls += 1
            here = self.only is None or any(f0 < y and x < f1 for x, y in self.only)
            said = answer(self.note, **self.yes) if here else answer("Player drives down a city street")
            out.append({"from_s": f0, "to_s": f1, "file": "", "answer": said, "error": None})
            if self.cache_dir:
                d = Path(self.cache_dir) / Path(path).stem
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{Path(path).stem}_{f0:.1f}.json").write_text(json.dumps(
                    {"fields": {"video": Path(path).name, "from_ms": round(f0 * 1000), "to_ms": round(f1 * 1000),
                                "every_s": every, "prompt_version": safety.PROMPT_VERSION},
                     "record": {"answer": out[-1]["answer"]}}), encoding="utf-8")
        return out

    def __call__(self, m, rec, folder):
        m["verified"] = {}
        return True, []


# --- 4b. Everything is mined, nothing is capped ---

@check
def every_event_becomes_a_moment_and_nothing_is_capped():
    """12 crashes in a 10-minute recording (the old miner kept at most 4 windows): every event is inside a moment, each
    crash has its own, action moments are 10-30 s, and the calm footage between them is kept too: the moments cover
    nearly all the clean footage, the old mine() a fifth of it"""
    crashes = {30.0 + 48 * k: ("Player's car crashes into a van", "driving") for k in range(12)}
    rec = made_up(lines=crashes)
    ms, left = bank.mine_all(rec)
    main = [m for m in ms if m["family"] == "main"]
    events = bank.events_of(rec)
    inside = all(any(m["start_s"] <= (e["t0"] + e["t1"]) / 2 <= m["end_s"] for m in main) for e in events)
    old = launch.mine(rec)
    return (len(main) == 12 and inside and all(10.0 <= m["end_s"] - m["start_s"] <= 30.0 for m in main)
            and bank.covered_s(ms) > 0.9 * 600 and bank.covered_s(old) < 0.25 * 600 and len(old) == 4
            and all(m["end_s"] - m["start_s"] >= 10.0 - 1e-6 for m in ms if m["family"] == "calm")
            and not any(a is not b and a["video"] == b["video"] and launch.overlap(a["start_s"], a["end_s"], b["start_s"],
                                                                                   b["end_s"]) > 0.01
                        for a in ms for b in ms if a["family"] in ("main", "calm") and b["family"] in ("main", "calm")))


@check
def short_clean_footage_gives_short_moments():
    """a crash in 14 s of clean footage between two cutscenes is a 10-second action moment (the old miner needed 15 s); a
    prompt in 7 s of it a list item of 4 s or more; 3 s of clean footage gives nothing, and that is counted"""
    segs = [seg(0, 100, "cutscene"), seg(100, 114, "driving"), seg(114, 200, "cutscene"), seg(200, 207, "on_foot"),
            seg(207, 300, "cutscene"), seg(300, 303, "driving"), seg(303, 400, "cutscene")]
    rec = made_up(duration=400.0, segs=segs, lines={102.0 + 0: ("x", "driving")})
    rec["sheets"] = [{"t": t, "notable": text, "activity": a, "kinds": sorted(launch.event_kinds(text)),
                      "police_visible": False, "confidence": 0.9}
                     for t, text, a in ((102.0, "Player's car crashes into a wall", "driving"),
                                        (200.0, "Player runs past a workout bench, then buys a tattoo", "on_foot"),
                                        (299.0, "Player's car crashes into a wall", "driving"))]
    ms, left = bank.mine_all(rec)
    crash = [m for m in ms if m["main"] == "crash"]
    small = [m for m in ms if m["main"] == "mechanic"]
    old = launch.windows(rec)
    return (old == [] and len(crash) == 1 and 10.0 - 1e-6 <= crash[0]["end_s"] - crash[0]["start_s"] <= 13.0 + 1e-6
            and len(small) == 1 and 4.0 <= small[0]["end_s"] - small[0]["start_s"] <= 10.0
            and left["no clean footage"] >= 1)


@check
def a_reaction_and_a_find_on_the_same_seconds_are_one_list_item():
    """"Player attacked by a wild boar" is a reaction and a find on the same 6 s: one list item with both kinds, next to the
    fall's own moment; on different seconds they stay two"""
    boar = made_up(lines={300.0: ("Player falls in grass after being attacked by a wild boar.", "on_foot")})
    small = [m for m in bank.mine_all(boar)[0] if m["family"] in bank.SMALL]
    two = made_up(lines={300.0: ("Player argues with a man", "on_foot"), 360.0: ("Player sees a shark", "on_foot")})
    apart = [m for m in bank.mine_all(two)[0] if m["family"] in bank.SMALL]
    return (len(small) == 1 and small[0]["kinds"] == ["discovery", "reaction"] and len(small[0]["events"]) == 2
            and len(apart) == 2 and any(m["main"] == "fall" for m in bank.mine_all(boar)[0]))


@check
def the_new_kinds_come_only_from_what_the_data_shows():
    """a fall, people reacting, a find, a mechanic are read from the lines that say so and not from lines that deny it or
    from scenery; "avoids collision" and a diver's "wreck" are no crash; wanted stars going up, all going, and the heat
    icons changing come from the HUD's own readings, and a NO-HUD recording has none of them; a chase and a shootout from
    the index's segments; nothing has a kind outside the list"""
    k = bank.kinds_in
    words_ok = (k("Men play beach ball, one falls") == {"fall"} and k("Player argues with bar patron") == {"reaction"}
                and k("Player swims with giant manta rays underwater") == {"discovery"}
                and k("Player drives truck with crime reported") == {"mechanic"}
                and k("Player drives, no one falls or fights") == set()
                and k("Blue biplane flies over city at dusk, altitude changing slightly") == set()
                and k("People dance at bar with band performing on stage") == set()
                and "crash" not in k("Player drives pickup, turns left, avoids collision with truck."))
    counts = [0] * 200 + [1] * 60 + [0] * 340 + [0] * 600
    segs = [seg(0, 100, "driving"), seg(100, 130, "chase", stars=1), seg(130, 200, "driving"), seg(200, 220, "shootout"),
            seg(220, 600, "on_foot")]
    wreck = {420.0: ("Diver explores near a wreck", "swimming")}
    icons = [{"kind": "heat", "at_s": 115.0, "before": 2, "after": 1}]
    rec = made_up(segs=segs, counts=counts, lines=wreck, hud6=icons)
    got = {e["kind"] for e in bank.events_of(rec)}
    none = {e["kind"] for e in bank.events_of(made_up(segs=segs, lines=wreck, mode="nohud"))}
    lost = next(e for e in bank.events_of(rec) if e["kind"] == "stars lost")
    return (words_ok and got == {"star rise", "stars lost", "heat icons", "chase", "shooting"} and lost["t0"] == 130.0
            and not none & set(bank.HUD_KINDS) and set(bank.WEIGHT) >= got | set(bank.SMALL) | set(bank.IMPACT)), (got, none)


@check
def the_peak_is_the_loudest_second_round_the_main_event():
    """the loudest half second in the event's own seconds (a louder one elsewhere doesn't count); the picture's biggest
    change where no sound stands out; a HUD change's peak lies within 3 s of it"""
    lines = {300.0: ("Player's car crashes into a wall", "driving")}
    loud = one(made_up(lines=lines, loud={303.5: 1.4, 302.0: 0.6, 320.0: 9.0}), 301)
    seen = one(made_up(lines=lines, loud={302.0: 0.2}, change={304.0: 2.0, 301.0: 1.0}), 301)
    counts = [0] * 400 + [2] * 100 + [0] * 700
    segs = [seg(0, 600, "on_foot")]
    hud = one(made_up(segs=segs, counts=counts, loud={201.5: 1.0, 215.0: 5.0}), 200)
    return ((loud["peak_s"], loud["peak_by"]) == (303.5, "loudest") and (seen["peak_s"], seen["peak_by"]) == (304.0, "most change")
            and hud["main"] == "star rise" and hud["peak_s"] == 201.5)


# --- 4c. Labels from the peak ---

# M24 (_135610, 469-489 s) as it was saved: the index's lines, the safety answers, the loudness and change there.
M24_LINES = {450.0: ("Player drives truck on highway, crashes into debris.", "driving"),
             456.0: ("Player drives truck on highway bridge at sunset.", "driving"),
             468.0: ("Player exits truck, runs away from vehicle on highway bridge.", "on_foot"),
             474.0: ("Player falls and lies on ground after a crash near restaurant.", "on_foot"),
             480.0: ("Player runs past a restaurant with a chicken logo.", "on_foot"),
             486.0: ("Player runs toward and enters a PeeWee's restaurant.", "on_foot")}
M24_LOOKS = [look(461.5, 465.5, "Player drives pickup truck on highway at sunset."),
             look(465.5, 469.5, "Player drives pickup truck on highway with minimap."),
             look(469.5, 473.5, "Player in white pickup truck on bridge with cargo.", crash=True),
             look(473.5, 477.5, "Player runs, jumps, falls, and lies on ground near restaurant."),
             look(477.5, 481.5, "Player character runs past a fallen body near a restaurant."),
             look(481.5, 485.5, "Player runs past a restaurant in sunny outdoor setting.")]
M24_LOUD = {470.0: 0.037, 470.5: 0.121, 471.0: 0.044, 471.5: 0.415, 476.5: 0.623}
M24_CHANGE = {471.0: 1.533, 471.5: 1.257, 472.0: 1.223, 472.5: 1.723, 476.5: 2.453, 477.0: 2.101, 478.0: 3.486,
              478.5: 3.0, 479.5: 6.0}


def m24():
    return made_up("Grand Theft Auto VI_20261119135610", 938.0, M24_LINES, [seg(0, 468, "driving"), seg(468, 938, "on_foot")],
                   loud=M24_LOUD, change=M24_CHANGE)


@check
def m24_is_a_jump_or_fall_never_a_truck_crash():
    """M24 with its saved answers: the old way (verify_terms) keeps "crash", because a car hit the parked pickup at
    472.5 s; the peak is the landing at 476.5 s, whose frames show a jump and a fall and no crash, so its label is "jump
    or fall (stunt)", sure, with no crash and no truck in it, its type is stunt (as the owner posted it), payoff 3/3"""
    rec = m24()
    old = next(m for m in launch.mine(rec) if m["start_s"] <= 474 <= m["end_s"])
    old["verified"] = safety.seen_spans(M24_LOOKS)
    launch.verify_terms(rec, old)
    m = labelled(rec, 476, M24_LOOKS)
    said = (m["label"]["name"] + " " + m["label"]["text"]).lower()
    return (old["category"] == "crash" and "crash" in old["terms"] and m["peak_s"] == 476.5 and m["label"]["kind"] == "fall"
            and m["label"]["sure"] and "truck" not in said and "crash" not in said and "crash" not in m["terms"]
            and m["category"] == "stunt" and launch.moment_type(m) == "stunt" and m["payoff"]["tier"] == 3
            and m["shelf"] == "action" and m["mined_as"] == "crash"), (old["category"], m["label"], m["terms"])


@check
@testkit.needs("gta")
def the_real_m24_is_not_a_truck_crash():
    """the owner's own index, sounds and saved answers of _135610: the moment at 469-489 s is a jump or fall (stunt)"""
    if not (index.LIBRARY / "Grand Theft Auto VI_20261119135610" / "index.json").is_file():
        raise AssertionError("no index of _135610 in the library")
    with tempfile.TemporaryDirectory() as tmp:
        recs = bank.load_recs(bank_dir=tmp, stems={"Grand Theft Auto VI_20261119135610"}, hud6=lambda *a, **k: [], log=quiet)
        ms, _, _, calls = bank.make_moments(recs, None, log=quiet)
    m = next(m for m in ms if m["family"] == "main" and m["start_s"] <= 476 <= m["end_s"])
    return (calls == 0 and m["label"]["kind"] == "fall" and m["label"]["sure"] and "truck" not in m["label"]["name"]
            and "crash" not in m["label"]["name"] and m["category"] == "stunt"), m["label"]


@check
def a_label_the_peak_does_not_show_is_unsure_and_counts_for_nothing():
    """mined as a crash: where the peak's frames show plain driving it is "unsure", with no impact points and a payoff
    under 3; a tick with no line that says it (a truck "parked in an alleyway") is unsure too; so is a moment nobody has
    looked at yet; a fall only the index saw is unsure"""
    lines = {300.0: ("Player's car crashes into a wall", "driving")}
    drive = labelled(made_up(lines=lines, loud={303.0: 2.0}), 301, [look(301, 305, "Player drives down a quiet street")])
    calm = {300.0: ("Player parks in an alleyway", "driving")}
    rec = made_up(lines=calm)
    m = next(x for x in bank.mine_all(rec)[0] if x["family"] == "calm" and x["start_s"] <= 303 <= x["end_s"])
    m["peak_s"] = 303.0
    bank.set_label(m, rec, [look(302, 306, "Red truck parked in alleyway with characters nearby", crash=True)])
    nobody = labelled(made_up(lines=lines, loud={303.0: 2.0}), 301, [])
    fall = {300.0: ("A man falls in the street", "on_foot")}
    only = labelled(made_up(lines=fall, loud={303.0: 2.0}), 301, [look(301, 305, "Player walks along a street")])
    return (all(x["label"]["kind"] == "unsure" and not x["label"]["sure"] for x in (drive, m, nobody, only))
            and "crash" not in drive["terms"] and all(x["payoff"]["tier"] < 3 for x in (drive, m, nobody, only))
            and "don't show that" in drive["label"]["why"] and "ticks a crash" in m["label"]["why"]
            and "not been looked at" in nobody["label"]["why"] and nobody["label"]["confidence"] == 0.0)


@check
def when_looks_disagree_the_ones_with_most_frames_count():
    """the real bush scrape (_023422, 7:19): one look of 2 frames ticks a crash, four looks with 9 frames don't: unsure; the
    crash into a tree (_164843, 24:12): 3 of 5 frames: a crash; a moment whose peak shows a crash is filed under it though
    its stars go up too (its category, so its type and what it repeats)"""
    lines = {300.0: ("Car drives, then crashes into bushes, causing smoke and debris.", "driving")}
    rec = made_up(lines=lines, loud={301.5: 2.336})
    no = "Black car drives on scenic road with trees and grass."
    scrape = labelled(rec, 301, [look(300.0, 304.0, no), look(301.4, 305.4, no), look(302.0, 306.0, no), look(298.0, 302.0, no),
                                 look(301.0, 302.0, "Car drives down street", every=0.5, crash=True)])
    tree = labelled(made_up(lines=lines, loud={301.5: 3.0}), 301, [look(300.5, 304.5, "street scenes", crash=True),
                                                                   look(299.0, 303.0, "Car drives through streets")])
    counts = [0] * 596 + [1] * 100 + [0] * 504
    both = made_up(lines=lines, loud={301.5: 2.5}, counts=counts, segs=[seg(0, 600, "driving")])
    m = labelled(both, 301, [look(300.5, 304.5, "A car crashes", crash=True)])
    return (scrape["label"]["kind"] == "unsure" and tree["label"]["kind"] == "crash" and "star rise" in m["kinds"]
            and m["terms"].get("star_rise") and m["category"] == "crash" and bank.impact_of(m) == "crash"
            and bank.impact_of(scrape) is None), (scrape["label"], tree["label"], m["category"])


@check
def a_crash_must_be_heard_and_a_wreck_is_not_one():
    """wrong crashes of the first real build (looked at by hand): a truck that turns round (tick and line, but loudness
    1.8), a drift (1.1) and burnt cars after a fight ("wreckage", 0.1) are unsure and no impact; the same tick and
    line with a real crash's sound (2.0) is a crash; where no sound was measured it is unsure too (PR 35: it was a crash)"""
    look_ = [look(302.0, 306.0, "Red Mustang drives and crashes on highway.", crash=True)]
    lines = {300.0: ("Red sports car stuck on road after crash with barrier", "driving")}
    turn = labelled(made_up(lines=lines, loud={303.0: 1.812}), 301, look_)
    drift = labelled(made_up(lines=lines, loud={303.0: 1.143}), 301, look_)
    heard = labelled(made_up(lines=lines, loud={303.0: 2.0}), 301, look_)
    unmeasured = labelled(made_up(lines=lines), 301, [look(302.0, 306.0, "A car crashes on highway.", crash=True)])
    wreck = made_up(lines={300.0: ("Player exits police SUV near wrecked cars and bodies.", "on_foot")}, loud={303.0: 2.5})
    m = next(x for x in bank.mine_all(wreck)[0] if x["start_s"] <= 303 <= x["end_s"])
    m["peak_s"] = 303.0
    bank.set_label(m, wreck, [look(302.0, 306.0, "Player exits vehicle near wreckage in rural setting.", crash=True)])
    return (all(x["label"]["kind"] == "unsure" and x["payoff"]["tier"] < 3 and "crash" not in x["terms"] for x in (turn, drift, m))
            and "nothing that loud" in turn["label"]["why"] and heard["label"]["kind"] == "crash" and heard["payoff"]["tier"] == 3
            and unmeasured["label"]["kind"] == "unsure" and bank.kinds_in("Diver searches wreck, finds treasure") == {"discovery"})


@check
def a_crash_heard_at_the_peak_and_seen_a_second_later_stays_a_crash():
    """the Nov 20 motorbike crash: its sound peaks at 460.5 s; the frames up to 460 show riding, the look from 460.5 s
    shows the crash: "crash", sure (a look that ends before the peak doesn't decide); HUD changes at the peak are sure by
    the HUD, whatever the frames say"""
    lines = {456.0: ("Motorcyclist rides through city streets, crashes into car.", "driving")}
    looks = [look(456.5, 460.5, "Player rides motorcycle through sunny urban streets."),
             look(459.0, 461.0, "Player rides motorcycle through sunny urban streets.", every=0.5),
             look(460.5, 464.5, "Player crashes motorcycle, lies on street, police nearby.", crash=True, police=True)]
    m = labelled(made_up(lines=lines, loud={460.0: 1.978, 460.5: 2.035, 461.0: 1.075}), 458, looks)
    counts = [0] * 400 + [2] * 100 + [0] * 700
    hud = labelled(made_up(segs=[seg(0, 600, "on_foot")], counts=counts), 200, [look(199, 203, "Player walks on a beach")])
    return (m["label"]["kind"] == "crash" and m["label"]["sure"] and m["label"]["confidence"] == 0.95
            and m["payoff"]["tier"] == 3 and "crashes motorcycle" in m["label"]["text"]
            and hud["label"]["kind"] == "star rise" and hud["label"]["confidence"] == 1.0
            and "0 to 2 stars" in hud["label"]["name"])


@check
def a_saved_look_is_used_and_at_most_one_new_one_is_asked():
    """a peak with saved frames round it asks nothing; one without is asked about once, 4 frames from a second before it;
    saved frames that all end before the peak don't count as a look; without the model nothing is asked"""
    m = one(made_up(lines={300.0: ("Player's car crashes into a wall", "driving")}, loud={303.0: 2.0}), 301)
    ai = StandIn()
    saved, c0 = bank.look_at(m, [look(301, 305, "x")], ai, None)
    fresh, c1 = bank.look_at(m, [], ai, None)
    before, c2 = bank.look_at(m, [look(298, 302, "x")], ai, None)
    none, c3 = bank.look_at(m, [], None, None)
    return ((c0, c1, c2, c3) == (0, 1, 1, 0) and len(saved) == len(fresh) == 1 and none == []
            and fresh[0]["from_s"] == 302.0 and fresh[0]["to_s"] == 306.0 and ai.calls == 2)


# --- 4d. Shelves and questions ---

@check
def each_moment_is_on_one_shelf():
    """a crash its peak shows: action; stars that go up and all go, matching the wanted-system topic and the "lose the
    stars" experiment: proof, with the questions it answers (experiments first); the same stars without a question:
    action; a find: a list item; a calm stretch: a list item; a question whose event isn't in the moment is not answered"""
    counts = [0] * 200 + [2] * 40 + [0] * 960
    segs = [seg(0, 100, "driving"), seg(100, 120, "chase", stars=2), seg(120, 600, "driving")]
    lines = {300.0: ("Player's car crashes into a wall", "driving"), 408.0: ("Player swims near a shark", "driving"),
             }
    rec = made_up(segs=segs, counts=counts, lines=lines, loud={303.0: 2.0})
    shotlist = {"topics": [{"id": "wanted-system", "title": "Wanted system", "status": library.SHOT_STATUS,
                            "shots": [{"id": "s", "want": "x", "query": {"activity": ["chase"], "min_stars": 1}}]},
                           {"id": "driving-vehicles", "title": "Driving", "status": library.SHOT_STATUS,
                            "shots": [{"id": "d", "want": "x", "query": {"activity": ["driving"]}}]}],
                "experiments": [{"id": "f1-losing-the-stars", "format": "F1", "try": "Lose a wanted level", "proof": "x",
                                 "query": {"activity": ["chase", "driving"], "min_len": 6}}]}
    with tempfile.TemporaryDirectory() as tmp:
        ai = StandIn("Player's car crashes into a wall", only=[(300, 310)], crash=True)
        ms, _, _, _ = bank.make_moments({rec["stem"]: rec}, ai, tmp, tmp, shotlist, quiet)
        bare, _, _, _ = bank.make_moments({rec["stem"]: rec}, ai, tmp, tmp, {"topics": []}, quiet)
    crash = next(m for m in ms if m["main"] == "crash")
    stars = next(m for m in ms if m["main"] == "star rise")
    find = next(m for m in ms if m["main"] == "discovery")
    calm = [m for m in ms if m["family"] == "calm" and m["label"]["kind"] != "crash"]
    stars_bare = next(m for m in bare if m["main"] == "star rise")
    return (all(m["shelf"] in bank.SHELVES for m in ms) and crash["shelf"] == "action" and stars["shelf"] == "proof"
            and [q["id"] for q in stars["questions"]] == ["f1-losing-the-stars", "wanted-system"]
            and stars_bare["shelf"] == "action" and find["shelf"] == "list" and all(m["shelf"] == "list" for m in calm)
            and not any(q["id"] == "driving-vehicles" for m in ms for q in m["questions"])
            and stars["end_s"] - stars["start_s"] >= 10.0), (stars["questions"], stars["shelf"])


@check
def a_question_needs_what_it_asks_about_on_screen():
    """stars that all go after a chase answer "lose the stars"; they answer "does a new car lose them?" only where the
    index saw a car change in the 45 s before, and "does a new outfit?" only where it saw clothes; a star rise answers the
    robbery topic only in a shop, and the night drive only at night or in the rain (not next to train tracks)"""
    counts = [0] * 200 + [2] * 40 + [0] * 960
    segs = [seg(0, 100, "driving"), seg(100, 120, "chase", stars=2), seg(120, 600, "driving")]
    row = [("GTA_20261119120000", 60.0, 200.0)]
    qs = [{"id": i, "kind": "experiment", "question": "x", "rows": row}
          for i in ("f1-losing-the-stars", "f2-lose-stars-car-swap", "f2-lose-stars-outfit", "heist-robbery",
                    "f1-night-rain-drive")]

    def ids(lines):
        rec = made_up(segs=segs, counts=counts, lines=lines)
        m = one(rec, 120)
        m["label"] = {"kind": "stars lost"}
        return {q["id"] for q in bank.answers_question(m, qs, rec)}
    return (ids({}) == {"f1-losing-the-stars"}
            and ids({90.0: ("Player exits the car and enters a van", "driving")}) == {"f1-losing-the-stars", "f2-lose-stars-car-swap"}
            and ids({90.0: ("Player browses outfits", "on_foot")}) == {"f1-losing-the-stars", "f2-lose-stars-outfit"}
            and ids({90.0: ("Clerk stands behind the counter of a store", "on_foot")}) == {"f1-losing-the-stars", "heist-robbery"}
            and ids({30.0: ("Player exits the car and enters a van", "driving")}) == {"f1-losing-the-stars"}
            and ids({120.0: ("Player drives SUV near train tracks at sunset", "driving")}) == {"f1-losing-the-stars"}
            and ids({120.0: ("Player drives in the rain at night", "driving")}) == {"f1-losing-the-stars", "f1-night-rain-drive"})


@check
def a_moment_that_may_not_be_shown_never_reaches_a_shelf():
    """a phone or a menu at the peak, and a child near shooting (the owner's rule), leave the moment out with the reason,
    in "never_used"; nothing is silently lost"""
    lines = {300.0: ("Player's car crashes into a wall", "driving"), 420.0: ("Player aims gun near a child", "on_foot"),
             426.0: ("A man falls in the street", "on_foot")}
    rec = made_up(lines=lines, loud={303.0: 2.0, 428.0: 2.0})

    class Phone(StandIn):
        def look(self, path, a, b, every, work):
            out = super().look(path, a, b, every, work)
            if a < 310:
                out[0]["answer"]["phone_screen"] = True
            return out
    with tempfile.TemporaryDirectory() as tmp:
        ms, dropped, _, _ = bank.make_moments({rec["stem"]: rec}, Phone(), tmp, tmp, {"topics": []}, quiet)
    why = " | ".join(w for d in dropped for w in d["why"])
    found = bank.mine_all(rec, bank.first_looks({rec["stem"]: rec}))[0]
    return (len(ms) + len(dropped) == len(found) and "phone on screen" in why and "a child is seen" in why
            and not any(m["main"] in ("crash", "fall") for m in ms))


# --- 4a. Raw data, and no second look ---

def clip_run(shorts, stem):
    """What clip.py leaves for a recording: a run folder whose sound has a loud half second every 100 s (3.5, 103.5 ...)."""
    run = Path(shorts) / "launch-2026-11-19" / "clip_runs" / stem / "20261119-120000"
    run.mkdir(parents=True)
    rows = ["time_s,audio_z,visual_z"] + [f"{i * 0.5},{2.0 if (i * 0.5) % 100 == 3.5 else 0.0},0.0" for i in range(1200)]
    (run / "timeline.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return run


def bank_of(tmp, recs_lines, used=None, counts=None):
    """A library, shorts folder and bank folder in tmp with these recordings ({stem: lines})."""
    tmp = Path(tmp)
    lib, shorts = tmp / "library", tmp / "shorts"
    (lib / "_cache").mkdir(parents=True)
    shorts.mkdir()
    videos = {}
    for stem, lines in recs_lines.items():
        video = tmp / f"{stem}.webm"
        video.write_bytes(b"x")
        rec = made_up(stem, lines=lines, counts=counts)
        idx = rec["idx"]
        idx["video"]["path"], idx["video"]["name"] = str(video), video.name
        idx["indexed"] = "2026-11-24T10:00:00"
        (lib / stem).mkdir()
        (lib / stem / "index.json").write_text(json.dumps(idx), encoding="utf-8")
        videos[stem] = {"index": f"{stem}/index.json", "duration_s": 600.0}
        clip_run(shorts, stem)
    (lib / "library.json").write_text(json.dumps({"videos": videos}), encoding="utf-8")
    if used is not None:
        (shorts / footage_short.USED_FOOTAGE).write_text(json.dumps(used), encoding="utf-8")
    return lib, shorts, tmp / "bank"


CRASHES = [(102, 108), (204, 212), (300, 308), (402, 412)]     # where the stand-in model sees one


def crash_at(*seconds):
    return {float(t): ("Player's car crashes into a wall", "driving") for t in seconds}


def build(lib, shorts, bdir, ai):
    return bank.build(lib, shorts, bdir, ai, {"topics": []}, hud6=lambda *a, **k: [], log=quiet)


@check
def raw_data_is_kept_and_mining_again_asks_nothing():
    """the loudness, change and HUD readings of each recording are in bank\\raw; the second build reads them (no HUD is
    read again), finds every peak's answer saved, asks the model nothing and gives the same moments; with the old run
    folders gone, what was measured stays"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, counts=[0] * 100 + [2] * 60 + [0] * 1040)
        ai, read = StandIn("Player's car crashes into a wall", cache_dir=lib / "_cache", crash=True), []

        def hud6(path, a, b, prof, **k):
            read.append((a, b))
            return [(a + 0.5 * k, 2, "red" if k < 20 else "red outline", 1) for k in range(40)]
        first = bank.build(lib, shorts, bdir, ai, {"topics": []}, hud6=hud6, log=quiet)
        asked = ai.calls
        raw = json.loads((bdir / "raw" / "GTA_20261119120000.json").read_text(encoding="utf-8"))

        def again(*a, **k):
            raise AssertionError("the HUD was read again")
        second = bank.build(lib, shorts, bdir, ai, {"topics": []}, hud6=again, log=quiet)
        same = [(m["id"], m["label"]["kind"]) for m in first["moments"]] == [(m["id"], m["label"]["kind"]) for m in second["moments"]]
        shutil.rmtree(shorts / "launch-2026-11-19")
        third = bank.build(lib, shorts, bdir, ai, {"topics": []}, hud6=again, log=quiet)
        same = same and [(m["id"], m["peak_s"]) for m in first["moments"]] == [(m["id"], m["peak_s"]) for m in third["moments"]]
    return (asked == first["vision_calls"] > 0 and ai.calls == asked and second["vision_calls"] == 0 and same
            and len(raw["loud"]) == len(raw["act"]) == 1200 and max(raw["loud"]) == 2.0 and read == [(50.0, 80.0)]
            and len(raw["hud6"]["series"]) == 40 and any("star look" in m["kinds"] for m in second["moments"]))


@check
def only_recordings_without_an_index_are_indexed_prepares_way():
    """index_new: a GTA 6 recording already in the library, a GTA 5 one, a 10 s one and held-out footage are left alone;
    a new one is indexed with the profile, its HUD checked as prepare checks it (one that disagrees is indexed again with
    GTA 6's other HUD layout, Dec 10, then without HUD), clip.py runs alongside; a second call does nothing"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        inp, lib, held = tmp / "input", tmp / "library", tmp / "input" / "heldout"
        for d in (inp, lib, held):
            d.mkdir(exist_ok=True)
        (lib / "library.json").write_text(json.dumps({"videos": {"Grand Theft Auto VI_20261119010000": {}}}), encoding="utf-8")
        for name in ("Grand Theft Auto VI_20261119010000", "Grand Theft Auto VI_20261121020000", "Grand Theft Auto V_20261026160754",
                     "Grand Theft Auto VI_20261121030000", "Grand Theft Auto VI_20261121040000"):
            (inp / f"{name}.webm").write_bytes(b"x")
        asked, clips = [], []

        def index_video(video, profile, every, library, cache_dir, log, register=True):
            asked.append((Path(video).stem[-6:], profile))
            rec = with_facts(lt.made_up_idx(Path(video).stem, video), profile)
            if Path(video).stem.endswith("040000") and not profile.endswith("_nohud"):
                blind = made_up_timeline(lt.made_up_counts(), no_minimap=((0, 1200),))
                blind["on"] = True
                rec["_timeline"] = blind
            rec["timing_s"] = {"model_calls": 100}
            return rec
        old, launch.probe_duration = launch.probe_duration, lambda v: 10.0 if "030000" in str(v) else 600.0
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: {"profile": "gta6", "mode": "hud", "why": "x"}
        try:
            kw = {"index_video": index_video, "clip_runner": lambda v, p: clips.append(v.stem[-6:]), "check": False, "log": quiet}
            rows = bank.index_new(inp, lib, tmp / "bank", **kw)
            again = bank.index_new(inp, lib, tmp / "bank", **kw)
        finally:
            launch.probe_duration, launch.choose_profile = old, choose
    return (asked == [("020000", "gta6"), ("040000", "gta6"), ("040000", "gta6_bigmap"), ("040000", "gta6_nohud")]
            and clips == ["020000", "040000"] and [r["mode"] for r in rows] == ["hud", "nohud"]
            and [r["profile"] for r in rows] == ["gta6", "gta6_nohud"] and [r["vision_calls"] for r in rows] == [100, 100]
            and again == [])


def with_facts(idx, profile, game="GTA 6"):
    """A made-up index with what index.update_library writes down about it (index_layouts registers it, Dec 15)."""
    idx.update(profile={"name": profile, "game": game}, indexed="2026-12-10T10:00:00", model={"name": "made up"})
    return idx


# --- 4c. Saved clips (Dec 13): indexed when they are their own footage ---

class Lengths:
    """A stand-in for saved_clips.duration_of over made-up files: their lengths by file name (None: can't be read)."""

    def __init__(self, lengths):
        self.lengths = lengths

    def __enter__(self):
        import saved_clips
        self.real, saved_clips.duration_of = saved_clips.duration_of, lambda p: self.lengths.get(Path(p).name)
        return self

    def __exit__(self, *exc):
        import saved_clips
        saved_clips.duration_of = self.real


SAVED = {"own": "Grand Theft Auto VI_20261205120000", "short": "Grand Theft Auto VI_20261205110000",
         "done": "Grand Theft Auto VI_20261205100000", "owner_self": "Grand Theft Auto VI_20261205090000",
         "cut": "Grand Theft Auto VI_20261205125500", "part": "Grand Theft Auto VI_20261205130100"}
SAVED_REC = "Grand Theft Auto VI_20261205130000"           # 12:50-13:00: the cut is 12:52-12:55 in it, part 12:58-13:01
SAVED_LENGTHS = {f"{SAVED_REC}.webm": 600.0, f"{SAVED['own']}.webm": 30.0, f"{SAVED['short']}.webm": 14.9,
                 f"{SAVED['done']}.webm": 60.0, f"{SAVED['owner_self']}.webm": 60.0, f"{SAVED['cut']}.webm": 180.0,
                 f"{SAVED['part']}.webm": 180.0}


def saved_clip_folders(tmp):
    """root (input with one recording, already indexed; marked with a saved clip of each kind: its own footage, one of
    14.9 s, one already indexed, one the owner's _sources.json line names as itself, a cut of the recording, one that
    overlaps it in part) and the library."""
    root, lib = Path(tmp) / "gta", Path(tmp) / "gta" / "library"
    for d in (root / "input", root / "marked", lib):
        d.mkdir(parents=True, exist_ok=True)
    (root / "input" / f"{SAVED_REC}.webm").write_bytes(b"x")
    for name in SAVED.values():
        (root / "marked" / f"{name}.webm").write_bytes(b"x")
    (root / "marked" / "_sources.json").write_text(json.dumps(
        {f"{SAVED['owner_self']}.webm": {"recording": SAVED["owner_self"], "from_s": 0}}), encoding="utf-8")
    (lib / "library.json").write_text(json.dumps({"videos": {s: {"index": f"{s}/index.json"} for s in (
        SAVED_REC, SAVED["done"])}}), encoding="utf-8")      # (as index.update_library writes them: every entry names its index)
    return root, lib


def files_under(folder):
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in Path(folder).rglob("*")}


@check
def the_dry_run_lists_every_saved_clip_and_writes_nothing():
    """Dec 13: bank.py build --dry-run lists every saved clip in marked\\: its length, its origin (a cut of the recording
    from its second there, its own footage, the owner's line, or none and why) and whether the build would index it (its
    own footage of 15 s or more, not indexed yet). It writes nothing: no file under the folders is added or changed"""
    said = []
    with tempfile.TemporaryDirectory() as tmp, Lengths(SAVED_LENGTHS):
        root, lib = saved_clip_folders(tmp)
        before = files_under(tmp)
        old, launch.probe_duration = launch.probe_duration, lambda v: 600.0
        try:
            bank.dry_run(input_dir=root / "input", lib_dir=lib, log=said.append)
        finally:
            launch.probe_duration = old
        after = files_under(tmp)
    text = "\n".join(said)
    line = lambda k: next((x for x in said if SAVED[k] in x), "")
    return (before == after and "0 new recording(s) would be indexed" in text
            and "6 saved clip(s) in" in text and "1 cut(s) of a recording, 4 of your own footage, 1 with no origin; 2 would "
                                                 "be indexed" in text
            and "30.0 s  own footage; WOULD BE INDEXED" in line("own")
            and "own footage (your _sources.json line); WOULD BE INDEXED" in line("owner_self")
            and "not indexed: under 15 s" in line("short") and "already indexed" in line("done")
            and f"cut of {SAVED_REC} at 120 s (+/-0.5 s)" in line("cut") and "no origin: it overlaps a recording in part"
            in line("part") and text.endswith("Dry run: nothing was changed.")), text


@check
def the_build_indexes_saved_clips_of_their_own_footage_only():
    """Dec 13: bank.py build's indexing (index_new) indexes the saved clips that are their own footage, 15 s or more and
    not indexed yet, the way it indexes a recording (the profile, the HUD layouts, clip.py alongside), under their own
    names: the plain one and the one the owner's line names as itself. A cut of a recording, a clip with no origin, one
    of 14.9 s and one already indexed are not; a second build indexes nothing"""
    asked, clips = [], []
    with tempfile.TemporaryDirectory() as tmp, Lengths(SAVED_LENGTHS):
        root, lib = saved_clip_folders(tmp)

        def index_video(video, profile, every, library, cache_dir, log, register=True):
            asked.append((Path(video).parent.name, Path(video).stem, profile))
            return dict(with_facts(lt.made_up_idx(Path(video).stem, video), profile), timing_s={"model_calls": 7})
        old, launch.probe_duration = launch.probe_duration, lambda v: 600.0
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: {"profile": "gta6_nohud", "mode": "nohud",
                                                                                "why": "x"}
        try:
            kw = {"index_video": index_video, "clip_runner": lambda v, p: clips.append(v.stem), "check": False, "log": quiet}
            rows = bank.index_new(root / "input", lib, Path(tmp) / "bank", **kw)
            again = bank.index_new(root / "input", lib, Path(tmp) / "bank", **kw)
        finally:
            launch.probe_duration, launch.choose_profile = old, choose
    want = [SAVED["owner_self"], SAVED["own"]]
    return (asked == [("marked", s, "gta6_nohud") for s in want] and clips == want
            and [(r["recording"], r.get("saved_clip"), r["duration_s"]) for r in rows] == [(want[0], True, 60.0),
                                                                                           (want[1], True, 30.0)]
            and again == []), (asked, clips, rows, again)


# --- 4c b. Only some of what is new (Dec 16) ---

NEW_RECS = ("Grand Theft Auto VI_20261207100000", "Grand Theft Auto VI_20261208100000")
TOO_SHORT, GTA5_REC = "Grand Theft Auto VI_20261209100000", "Grand Theft Auto V_20261209110000"


def what_is_new(tmp, do):
    """do(root, lib, kw) on saved_clip_folders with two new recordings, a 10 s one and a GTA 5 one in input: kw for
    bank.index_new. Returns (what do returned, the (stem, profile) indexed, clip.py's stems)."""
    asked, clips = [], []
    names = {f"{n}.webm": 600.0 for n in (*NEW_RECS, GTA5_REC)} | {f"{TOO_SHORT}.webm": 10.0}

    def index_video(video, profile, every, library, cache_dir, log, register=True):
        asked.append(Path(video).stem)
        return dict(with_facts(lt.made_up_idx(Path(video).stem, video), profile), timing_s={"model_calls": 7})
    with Lengths({**SAVED_LENGTHS, **names}):
        root, lib = saved_clip_folders(tmp)
        for n in (*NEW_RECS, TOO_SHORT, GTA5_REC):
            (root / "input" / f"{n}.webm").write_bytes(b"x")
        old, launch.probe_duration = launch.probe_duration, lambda v: {**SAVED_LENGTHS, **names}[Path(v).name]
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: {"profile": "gta6_nohud", "mode": "nohud",
                                                                                "why": "x"}
        try:
            got = do(root, lib, {"index_video": index_video, "clip_runner": lambda v, p: clips.append(v.stem), "check": False,
                                 "log": quiet})
        finally:
            launch.probe_duration, launch.choose_profile = old, choose
    return got, asked, clips


@check
def only_indexes_just_the_files_it_names():
    """Dec 16: bank.py build --only indexes the new recording and the new saved clip it names (with or without the file
    ending) and nothing else that is new; the library's other entries stay as they were; a later plain build indexes
    the rest"""
    def do(root, lib, kw):
        before = json.loads((lib / "library.json").read_text(encoding="utf-8"))["videos"]
        rows = bank.index_new(root / "input", lib, root / "bank", only=[NEW_RECS[1], f"{SAVED['own']}.webm"], **kw)
        after = json.loads((lib / "library.json").read_text(encoding="utf-8"))["videos"]
        rest = bank.index_new(root / "input", lib, root / "bank", **kw)
        return before, after, [r["recording"] for r in rows], [r["recording"] for r in rest]
    with tempfile.TemporaryDirectory() as tmp:
        (before, after, rows, rest), asked, clips = what_is_new(tmp, do)
    want, left = [NEW_RECS[1], SAVED["own"]], [NEW_RECS[0], SAVED["owner_self"]]
    return (rows == want and rest == left and asked == clips == want + left and set(after) - set(before) == set(want)
            and all(after[s] == e for s, e in before.items())), (rows, rest, asked, sorted(after))


@check
def marked_only_indexes_just_the_new_saved_clips():
    """Dec 16: bank.py build --marked-only indexes the new saved clips of the owner's own footage and no new recording; with
    none left it indexes nothing"""
    def do(root, lib, kw):
        return [[r["recording"] for r in bank.index_new(root / "input", lib, root / "bank", marked_only=True, **kw)]
                for _ in range(2)]
    with tempfile.TemporaryDirectory() as tmp:
        (rows, again), asked, clips = what_is_new(tmp, do)
    want = [SAVED["owner_self"], SAVED["own"]]
    return rows == want and again == [] and asked == clips == want, (rows, again, asked)


@check
def only_says_why_a_file_cant_be_indexed():
    """Dec 16: --only with a name that is nowhere, one already indexed (a recording, a saved clip), a saved clip that is a cut
    or has no origin, one under 15 s, a GTA 5 recording or a held-out file: a plain error with the reason for each, in
    a build and a dry run alike, and nothing is indexed, not even a good name beside it"""
    held = "Grand Theft Auto VI_20261210100000"

    def do(root, lib, kw):
        (root / "input" / f"{held}.webm").write_bytes(b"x")
        tries = [("nowhere", "no new"), (SAVED_REC, "already indexed"), (SAVED["done"], "already indexed"),
                 (SAVED["cut"], f"cut of {SAVED_REC}"), (SAVED["part"], "no origin"), (SAVED["short"], "under 15 s"),
                 (TOO_SHORT, "under 15 s"), (GTA5_REC, "not a GTA 6"), (held, "held out")]
        off = index.off_limits
        index.off_limits = lambda v: Path("heldout") if held in str(v) else off(v)
        out = []
        try:
            for name, want in tries:
                for call in (lambda n: bank.index_new(root / "input", lib, root / "bank", only=n, **kw),
                             lambda n: bank.dry_run(input_dir=root / "input", lib_dir=lib, log=quiet, only=n)):
                    try:
                        call([NEW_RECS[0], name])
                        out.append((name, want, None))
                    except bank.BankError as e:
                        out.append((name, want, str(e)))
        finally:
            index.off_limits = off
        return out
    with tempfile.TemporaryDirectory() as tmp:
        said, asked, _ = what_is_new(tmp, do)
    return (len(said) == 18 and all(got and want in got and name in got and NEW_RECS[0] not in got for name, want, got in said)
            and not asked), (said, asked)


@check
def the_dry_run_says_what_only_and_marked_only_would_index():
    """Dec 16: --dry-run with --only names the files it would index and counts the new ones it would leave alone; with
    --marked-only no new recording, with how many are left; neither writes anything"""
    def do(root, lib, kw):
        before, out = files_under(tmp), []
        for how in ({"only": [NEW_RECS[0]]}, {"marked_only": True}):
            said = []
            bank.dry_run(input_dir=root / "input", lib_dir=lib, log=said.append, **how)
            out.append("\n".join(said))
        return out, before == files_under(tmp)
    with tempfile.TemporaryDirectory() as tmp:
        ((only, marked), same), asked, _ = what_is_new(tmp, do)
    return (same and not asked and f"1 file(s) would be indexed (--only)\n  {NEW_RECS[0]}" in only
            and "3 other new file(s) would be left for a later build" in only and NEW_RECS[1] not in only
            and "0 new recording(s) would be indexed (--marked-only: 2 left for a later build)" in marked
            and "2 would be indexed" in marked and all(f"{SAVED[k]}  " in marked for k in SAVED)
            and only.endswith("Dry run: nothing was changed.") and marked.endswith("Dry run: nothing was changed.")), (only, marked)


@check
def the_build_command_passes_them_on_and_mines_as_ever():
    """Dec 16: bank.py build --only A B and --marked-only reach the indexing as given, and the bank pass after it is the plain
    build's; a wrong --only name stops before the lock and before the bank pass (exit 2); together, or with --no-index or
    a --reindex flag, they are refused"""
    import contextlib
    import heavy
    import io
    calls, keep = [], (bank.index_new, bank.build, bank.make_checker, bank.to_index, bank.fastff.use, heavy.job, sys.argv,
                       bank.reindex_nohud, bank.dry_run)

    @contextlib.contextmanager
    def job(what, **k):
        calls.append(("lock",))
        yield
    bank.index_new = lambda **k: calls.append(("index", k)) or []
    bank.build = lambda **k: calls.append(("build", k))
    # Stand-ins too for what a refused command must never reach: without them, a break in the refusal ran a real re-index of
    # the owner's library from this check (Dec 15)
    bank.reindex_nohud = lambda *a, **k: calls.append(("REINDEX",)) or []
    bank.dry_run = lambda *a, **k: calls.append(("dry run",))
    bank.make_checker, bank.fastff.use, heavy.job = lambda *a: None, lambda *a, **k: None, job

    def to_index(**k):
        if "wrong" in (k.get("only") or ()):
            raise bank.BankError("wrong: no such file")
        return [], [], {}
    bank.to_index = to_index

    def say(*flags):
        calls.clear()
        sys.argv, code = ["bank.py", "build", *flags], 0
        said = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            try:
                bank.main()
            except SystemExit as e:
                code = e.code
        return code, list(calls)
    try:
        plain, only, marked, wrong = say(), say("--only", "A", "B"), say("--marked-only"), say("--only", "A", "wrong")
        bad = [say("--only", "A", "--marked-only"), say("--only", "A", "--no-index"), say("--marked-only", "--no-index"),
               say("--only", "A", "--reindex-all-since", "2026-12-01"), say("--marked-only", "--reindex-nohud-since", "2026-12-01")]
    finally:
        (bank.index_new, bank.build, bank.make_checker, bank.to_index, bank.fastff.use, heavy.job, sys.argv, bank.reindex_nohud,
         bank.dry_run) = keep
    mined = ("build", {"checker": None})
    same = lambda got, only, marked_only: got == (0, [("lock",), ("index", {"only": only, "marked_only": marked_only}), mined])
    return (same(plain, None, False) and same(only, ["A", "B"], False) and same(marked, None, True) and wrong == (2, [])
            and bad == [(2, [])] * 5), (plain, only, marked, wrong, bad)


# --- 4d. The HUD's layouts (Dec 10: the big minimap) ---

def reader(pictures, asked):
    """A stand-in for index.index_video on made-up recordings ({stem: a picture, indextest.arrow_picture, or None: no
    minimap at all}): each is read with the profile asked for the way index.py reads it (index.minimap_seen on that
    profile's crop of the picture, index.hud_timeline, its samples kept), but for 160-200 s, a cutscene with no minimap.
    The model's labels are launchtest's. Written to the library as index.py writes it (index.json; library.json unless
    register is False)."""
    seen = {}

    def index_video(video, profile, every, library, cache_dir, log, register=True):
        stem = Path(video).stem
        asked.append((stem[-6:], profile))
        idx = lt.made_up_idx(stem, video)
        with_facts(idx, profile)["timing_s"] = {"model_calls": 100}
        idx["video"]["name"] = Path(video).name
        idx.pop("_timeline")
        if not profile.endswith("_nohud"):
            prof = clip.load_profile(profile)
            if (stem, profile) not in seen:
                pic = pictures.get(stem)
                seen[(stem, profile)] = pic is not None and index.minimap_seen(indextest.hud_of(pic, prof), prof)
            samples = [(i * 0.5, 0.0, seen[(stem, profile)] and not 160 <= i * 0.5 < 200, False, 0) for i in range(1200)]
            idx["_timeline"] = dict(index.hud_timeline(samples, 600.0, prof), samples=samples)
        (Path(library) / stem).mkdir(parents=True, exist_ok=True)
        (Path(library) / stem / "index.json").write_text(json.dumps(idx), encoding="utf-8")
        if register:
            data = json.loads((Path(library) / "library.json").read_text(encoding="utf-8"))
            data["videos"][stem] = {"video": str(video), "index": f"{stem}/index.json", "duration_s": 600.0, "profile": profile}
            (Path(library) / "library.json").write_text(json.dumps(data), encoding="utf-8")
        return json.loads(json.dumps(idx))
    return index_video


BIG = indextest.arrow_picture(indextest.BIG_CENTRE, indextest.BIG_SCALE)
BIG_LIGHT = indextest.arrow_picture(indextest.BIG_LIGHT_CENTRE, indextest.BIG_SCALE, "light")   # (Dec 11: where it is)
SMALL = indextest.arrow_picture(indextest.SMALL_CENTRE)
HUD = {"profile": "gta6", "mode": "hud", "stars": True, "why": "profiles/gta6.json already exists", "attempts": []}


@check
def each_layout_is_tried_before_no_hud():
    """index_layouts: a made-up recording with the big minimap's arrow (Dec 5 on), in either look, fails gta6's HUD check
    and passes gta6_bigmap's, and is indexed with it; one with the small minimap passes gta6's and nothing else is
    tried; one with neither still goes NO-HUD, after both, and the log says why for each layout; a run that is NO-HUD from
    the start (a failed calibration) tries no layout"""
    with tempfile.TemporaryDirectory() as tmp:
        lib = Path(tmp)
        (lib / "library.json").write_text(json.dumps({"videos": {}}), encoding="utf-8")
        pics = {"Grand Theft Auto VI_20261206010000": BIG, "Grand Theft Auto VI_20261206020000": BIG_LIGHT,
                "Grand Theft Auto VI_20261130030000": SMALL, "Grand Theft Auto VI_20261206040000": None}
        out, said = {}, []
        for stem in pics:
            asked = []
            (lib / "library.json").write_text(json.dumps({"videos": {}}), encoding="utf-8")   # (the order: the table's)
            idx, mode, checks, used = bank.index_layouts(lib / f"{stem}.webm", HUD, "gta6", 6.0, lib, None,
                                                         reader(pics, asked), said.append)
            out[stem[-6:]] = (asked, mode, used, idx["profile"]["name"], {k: c["ok"] for k, c in checks.items()})
        asked = []
        nohud = bank.index_layouts(lib / "Grand Theft Auto VI_20261206010000.webm", dict(HUD, profile="gta6_nohud",
                                   mode="nohud", why="guided calibration FAIL"), "gta6", 6.0, lib, None, reader(pics, asked),
                                   said.append)
    text = "\n".join(said)
    big = [("010000", "gta6"), ("010000", "gta6_bigmap")]
    return (out["010000"] == (big, "hud", "gta6_bigmap", "gta6_bigmap", {"gta6": False, "gta6_bigmap": True})
            and out["020000"][1:3] == ("hud", "gta6_bigmap") and [p for _, p in out["020000"][0]] == ["gta6", "gta6_bigmap"]
            and out["030000"] == ([("030000", "gta6")], "hud", "gta6", "gta6", {"gta6": True})
            and out["040000"][:3] == ([("040000", "gta6"), ("040000", "gta6_bigmap"), ("040000", "gta6_nohud")], "nohud",
                                      "gta6_nohud")
            and nohud[1:] == ("nohud", {}, "gta6_nohud") and asked == [("010000", "gta6_nohud")]
            and "Grand Theft Auto VI_20261206010000.webm: HUD check with gta6 FAILED" in text
            and "Grand Theft Auto VI_20261206010000.webm: indexed with the HUD, layout gta6_bigmap" in text
            and re.search(r"20261206040000\.webm: NO-HUD MODE, no layout's HUD reading can be trusted \(gta6: the minimap "
                          r"was found in only 0% of the recording[^\n]*; gta6_bigmap: the minimap was found in only 0%", text)
            and "NO-HUD MODE (guided calibration FAIL)" in text), (out, text[-600:])


@check
def the_layout_the_newest_recording_used_is_tried_first():
    """layout_order: the layout of the newest recording in the library (by the time in its name, not when it was indexed)
    goes first; a NO-HUD one says nothing about the layout; an empty library keeps the table's order. index_new over two
    new big-minimap recordings: the first tries gta6, then gta6_bigmap; the second, gta6_bigmap at once"""
    def order(videos):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "library.json").write_text(json.dumps({"videos": videos}), encoding="utf-8")
            return bank.layout_order("gta6", tmp)
    v = lambda p: {"profile": p}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        inp, lib = tmp / "input", tmp / "library"
        inp.mkdir()
        lib.mkdir()
        (lib / "library.json").write_text(json.dumps({"videos": {"Grand Theft Auto VI_20261130010000": v("gta6")}}),
                                          encoding="utf-8")
        names = ("Grand Theft Auto VI_20261206010000", "Grand Theft Auto VI_20261206020000")
        for name in names:
            (inp / f"{name}.webm").write_bytes(b"x")
        asked = []
        old, launch.probe_duration = launch.probe_duration, lambda v: 600.0
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: HUD
        try:
            rows = bank.index_new(inp, lib, tmp / "bank", log=quiet, index_video=reader({n: BIG for n in names}, asked),
                                  clip_runner=lambda v, p: None, check=False)
        finally:
            launch.probe_duration, launch.choose_profile = old, choose
    return (order({}) == ["gta6", "gta6_bigmap"]
            and order({"Grand Theft Auto VI_20261206010000": v("gta6_bigmap"), "Grand Theft Auto VI_20261130010000": v("gta6")})
            == ["gta6_bigmap", "gta6"]
            and order({"Grand Theft Auto VI_20261206010000": v("gta6_bigmap"), "Grand Theft Auto VI_20261215010000": v("gta6")})
            == ["gta6", "gta6_bigmap"]
            and order({"Grand Theft Auto VI_20261206010000": v("gta6_bigmap"),
                       "Grand Theft Auto VI_20261209010000": v("gta6_nohud")}) == ["gta6_bigmap", "gta6"]
            and asked == [("010000", "gta6"), ("010000", "gta6_bigmap"), ("020000", "gta6_bigmap")]
            and [(r["mode"], r["profile"]) for r in rows] == [("hud", "gta6_bigmap")] * 2), (asked, rows)


@check
def a_reindex_keeps_every_lock_and_copies_the_bank_first():
    """bank.py build --reindex-nohud-since: a Dec 6 recording indexed NO-HUD (the big minimap before Dec 10) is indexed again
    and read with gta6_bigmap; one from before that day and one already read with the HUD are left alone. The dry run lists
    it and changes nothing (no index, no copy, no file touched). The real one first copies the bank, library.json and its
    index files to bank\\backups; _used_footage.json is never written; after the build the recording is in the bank with
    the HUD (gta6_bigmap is GTA 6), and every moment on posted or rejected footage is still posted or rejected"""
    dec, nov = "Grand Theft Auto VI_20261206010000", "Grand Theft Auto VI_20261128010000"
    hud_one = "Grand Theft Auto VI_20261207010000"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = tmp / "library", tmp / "shorts", tmp / "bank"
        (lib / "_cache").mkdir(parents=True)
        shorts.mkdir()
        (lib / "library.json").write_text(json.dumps({"videos": {}}), encoding="utf-8")
        asked = []
        read = reader({dec: BIG, nov: BIG, hud_one: SMALL}, asked)
        for stem, profile in ((dec, "gta6_nohud"), (nov, "gta6_nohud"), (hud_one, "gta6")):
            (tmp / f"{stem}.webm").write_bytes(b"x")
            read(tmp / f"{stem}.webm", profile, 6.0, lib, None, quiet)
            clip_run(shorts, stem)
        used = {"shorts": [{"name": "posted-one", "spans": [[dec, 120.0, 140.0]], "status": "posted"}],
                "rejected": [{"id": "x", "spans": [[dec, 430.0, 600.0]], "on": "2026-12-09", "label": "dull"}]}
        used_file = shorts / footage_short.USED_FOOTAGE
        used_file.write_text(json.dumps(used), encoding="utf-8")
        ai = StandIn("Player drives down a city street", cache_dir=lib / "_cache")
        first = build(lib, shorts, bdir, ai)
        files = [bdir / bank.BANK_FILE, bdir / bank.PAGE_FILE, lib / "library.json", lib / dec / "index.json",
                 used_file]
        before = {f: f.read_bytes() for f in files}
        asked.clear()
        listed = bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=read, check=False, dry_run=True)
        dry_ok = (listed == [{"recording": dec, "recorded": "2026-12-06", "duration_s": 600.0}] and asked == []
                  and {f: f.read_bytes() for f in files} == before and not (bdir / "backups").exists())
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: HUD
        try:
            rows = bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=read, check=False)
        finally:
            launch.choose_profile = choose
        copies = sorted((bdir / "backups").iterdir())
        kept = copies[0] if len(copies) == 1 else None
        copied = kept is not None and all(
            (kept / name).read_bytes() == before[f] for name, f in ((bank.BANK_FILE, files[0]), (bank.PAGE_FILE, files[1]),
                                                                    ("library.json", files[2]),
                                                                    (Path("library") / dec / "index.json", files[3])))
        last = build(lib, shorts, bdir, ai)
        spans = bank.status_spans(shorts)
        status_right = all(m["status"] == bank.status_of(m, spans)[0] for m in last["moments"])
        locked = [m for m in last["moments"] if m["video"] == dec and m["status"] in ("posted", "rejected")]
        recs = {r["stem"]: (r["mode"], r["profile"]) for r in last["recordings"]}
        used_same = used_file.read_bytes() == before[used_file]
    return (dry_ok and asked == [("010000", "gta6"), ("010000", "gta6_bigmap")]
            and [(r["recording"], r["mode"], r["profile"]) for r in rows] == [(dec, "hud", "gta6_bigmap")]
            and copied and used_same and status_right
            and {m["status"] for m in locked} == {"posted", "rejected"}
            and all(m["status"] == "posted" for m in last["moments"] if m["video"] == dec
                    and launch.overlap(m["start_s"], m["end_s"], 120.0, 140.0) >= 0.5)
            and {m["status"] for m in first["moments"] if m["video"] == dec} >= {"posted", "rejected"}
            and recs == {dec: ("hud", "gta6_bigmap"), nov: ("nohud", "gta6_nohud"), hud_one: ("hud", "gta6")}), (
        dry_ok, asked, rows, copied, recs, sorted({m["status"] for m in locked}))


@check
def a_reindex_of_every_mode_also_reads_hud_recordings_again():
    """Dec 11, bank.py build --reindex-all-since: every GTA 6 recording of that day on is indexed again, the one read with
    the HUD (Dec 7, gta6) as well as the NO-HUD one (after a change to how a layout reads the minimap its saved readings
    are made again); one from before that day is left alone. The dry run lists both and changes nothing; the real run
    copies both recordings' index files first and never writes _used_footage.json. --reindex-nohud-since still lists only
    the NO-HUD one"""
    dec, nov = "Grand Theft Auto VI_20261206010000", "Grand Theft Auto VI_20261128010000"
    hud_one = "Grand Theft Auto VI_20261207010000"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = tmp / "library", tmp / "shorts", tmp / "bank"
        (lib / "_cache").mkdir(parents=True)
        shorts.mkdir()
        (lib / "library.json").write_text(json.dumps({"videos": {}}), encoding="utf-8")
        asked = []
        read = reader({dec: BIG, nov: BIG, hud_one: SMALL}, asked)
        for stem, profile in ((dec, "gta6_nohud"), (nov, "gta6_nohud"), (hud_one, "gta6")):
            (tmp / f"{stem}.webm").write_bytes(b"x")
            read(tmp / f"{stem}.webm", profile, 6.0, lib, None, quiet)
            clip_run(shorts, stem)
        used_file = shorts / footage_short.USED_FOOTAGE
        used_file.write_text(json.dumps({"shorts": [{"name": "posted-one", "spans": [[hud_one, 120.0, 140.0]],
                                                     "status": "posted"}]}), encoding="utf-8")
        build(lib, shorts, bdir, StandIn("Player drives down a city street", cache_dir=lib / "_cache"))
        files = [lib / "library.json", lib / dec / "index.json", lib / hud_one / "index.json", used_file]
        before = {f: f.read_bytes() for f in files}
        asked.clear()
        nohud_only = [r["recording"] for r in bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=read,
                                                                  check=False, dry_run=True)]
        listed = bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=read, check=False, dry_run=True,
                                    every_mode=True)
        dry_ok = ([r["recording"] for r in listed] == [dec, hud_one] and asked == [] and nohud_only == [dec]
                  and {f: f.read_bytes() for f in files} == before and not (bdir / "backups").exists())
        choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: HUD
        try:
            rows = bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=read, check=False, every_mode=True)
        finally:
            launch.choose_profile = choose
        copies = sorted((bdir / "backups").iterdir())
        kept = copies[0] if len(copies) == 1 else None
        copied = kept is not None and all((kept / "library" / s / "index.json").read_bytes() == before[f]
                                          for s, f in ((dec, files[1]), (hud_one, files[2])))
        nov_left = index.read_json(lib / nov / "index.json")["profile"]["name"] == "gta6_nohud"
        used_same = used_file.read_bytes() == before[used_file]
    return (dry_ok and copied and used_same and nov_left and {s for s, _ in asked} == {"010000"}
            and sorted((r["recording"], r["mode"]) for r in rows) == [(dec, "hud"), (hud_one, "hud")]), (
        dry_ok, copied, used_same, nov_left, asked, rows)


# --- 4e. Statuses: footage is locked when it is posted, not when it is rendered ---

def moment(a, b, video="rec_a"):
    return {"video": video, "start_s": float(a), "end_s": float(b)}


@check
def a_rendered_short_locks_nothing_and_a_posted_one_does():
    """save_used(status "rendered"): its footage is free for the next run but not for the other Shorts of the same run; an
    entry with no status (from before) and a posted one stay locked; rendering a posted Short again keeps it posted with
    all it showed; a status from before is never lowered"""
    with tempfile.TemporaryDirectory() as tmp:
        footage_short.save_used(tmp, "old", [["rec_a", 0.0, 10.0]])
        footage_short.save_used(tmp, "1-a@launch-x", [["rec_a", 20.0, 30.0]], "rendered")
        footage_short.set_status(tmp, "2-b@launch-y", [["rec_a", 40.0, 50.0]], "posted", posted="2026-11-24")
        free = launch.all_used_spans(tmp)
        same_run = launch.used_by_others(tmp, "2-z@launch-x", "launch-x")
        other_run = launch.used_by_others(tmp, "2-z@launch-w", "launch-w")
        footage_short.save_used(tmp, "2-b@launch-y", [["rec_a", 41.0, 55.0]], "rendered")
        footage_short.save_used(tmp, "old", [["rec_a", 0.0, 12.0]], "rendered")
        entries = {s["name"]: s for s in footage_short.load_used(tmp)["shorts"]}
        now = launch.all_used_spans(tmp)
    return (free == [("rec_a", 0.0, 10.0), ("rec_a", 40.0, 50.0)] and ("rec_a", 20.0, 30.0) in same_run
            and ("rec_a", 20.0, 30.0) not in other_run and entries["2-b@launch-y"]["status"] == "posted"
            and entries["2-b@launch-y"]["posted"] == "2026-11-24" and ("rec_a", 40.0, 50.0) in now
            and ("rec_a", 41.0, 55.0) in now and "status" not in entries["old"] and ("rec_a", 0.0, 12.0) in now)


@check
@lt.stand_in_v4
@lt.nothing_heard
def a_ready_render_is_rendered_not_posted():
    """launch.render, engine v4 stood in (launchtest.stand_in_v4; until Nov 29 engine v1's stand-in voice): a READY
    Short's footage is logged with status "rendered" and is not locked, so a later run may offer it again"""
    pick = dict(lt.chase_pick(), bank_id="1119-120000-0100")
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = lt.run_folder_with(tmp, [pick], [lt.good_narrated(pick)])
        data = launch.render(folder, shorts_dir=shorts, today=lt.TODAY, log=quiet, facts=lt.FACTS, checker=None,
                             indexes=[lt.made_up_idx()])
        used = footage_short.load_used(shorts)["shorts"]
        locked = launch.all_used_spans(shorts)
        status, name = bank.status_of(moment(110, 130), bank.status_spans(shorts))
    e = data["shorts"][0]
    return (e["status"] == "READY" and e["bank_id"] == "1119-120000-0100" and [s["status"] for s in used] == ["rendered"]
            and used[0]["spans"] and locked == [] and status == "rendered" and name == used[0]["name"])


@check
def a_moments_status_comes_from_the_spans():
    """new; rendered and posted: half a second or more of it was shown (posted wins); rejected: half of it lies in a
    rejected moment, so its neighbours stay free; an entry with no status counts as posted"""
    spans = {"posted": [("rec_a", 100.0, 110.0, "p")], "rendered": [("rec_a", 105.0, 140.0, "r")],
             "rejected": [("rec_a", 200.0, 212.0, "x")]}
    s = lambda a, b, v="rec_a": bank.status_of(moment(a, b, v), spans)[0]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / footage_short.USED_FOOTAGE).write_text(json.dumps({"shorts": [
            {"name": "before", "spans": [["rec_a", 1.0, 2.0]]}, {"name": "r", "spans": [["rec_a", 5.0, 6.0]], "status": "rendered"}],
            "rejected": [{"id": "x", "spans": [["rec_a", 9.0, 10.0]]}]}), encoding="utf-8")
        read = bank.status_spans(tmp)
    return ([s(0, 20), s(95, 108), s(112, 130), s(199, 211), s(208, 230), s(95, 100.2), s(100, 110, "rec_b")]
            == ["new", "posted", "rendered", "rejected", "new", "new", "new"]
            and [len(read[k]) for k in ("posted", "rendered", "rejected")] == [1, 1, 1] and read["posted"][0][3] == "before")


@check
def marking_a_moment_posted_locks_it_and_adds_its_topic():
    """bank.py posted ID: the moment's seconds go into _used_footage.json as posted, its topic into posted_topics.json
    (type, day, rules) with every topic that was there unchanged to the byte, both files are copied first, the bank's
    status changes; the same name twice, a day that isn't one, an unknown id and a moment with no name are refused and
    change nothing. A finished Short's folder works too: its render's own spans"""
    fixture = (HERE / "testdata" / "posted_topics_2026-11-23.json").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        posted = Path(tmp) / "posted_topics.json"
        posted.write_text(fixture, encoding="utf-8", newline="")
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        m = next(x for x in b["moments"] if x["main"] == "crash")
        kw = {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet}
        topic, spans = bank.mark_posted(m["id"], "car into a wall", on="2026-11-24", url="https://example.com/x", **kw)
        text = posted.read_text(encoding="utf-8")
        head = fixture.rstrip().rsplit("]", 1)[0].rstrip()
        used = footage_short.load_used(shorts)["shorts"]
        after = next(x for x in bank.read_bank(bdir)["moments"] if x["id"] == m["id"])
        kept = sorted((bdir / "backups").glob("*/posted_topics.json"))
        same = kept[0].read_text(encoding="utf-8") == fixture
        refused = []
        state = (posted.read_bytes(), (shorts / footage_short.USED_FOOTAGE).read_bytes())
        for args in (((m["id"], "car into a wall"), {}), ((m["id"], "y"), {"on": "soon"}), (("nope", "y"), {}), ((m["id"], None), {})):
            try:
                bank.mark_posted(*args[0], **args[1], **kw)
            except bank.BankError as e:
                refused.append(str(e))
        unchanged = state == (posted.read_bytes(), (shorts / footage_short.USED_FOOTAGE).read_bytes())
        run = shorts / "launch-2026-11-24"
        (run / "1-a-short").mkdir(parents=True)
        (run / "render.json").write_text(json.dumps({"shorts": [{"short": 1, "folder": str(run / "1-a-short"), "title": "A short",
                                                                 "shown": [["GTA_20261119120000", 450.0, 460.0]]}]}), encoding="utf-8")
        footage_short.save_used(shorts, "1-a-short@launch-2026-11-24", [["GTA_20261119120000", 450.0, 460.0]], "rendered")
        bank.mark_posted(str(run / "1-a-short"), "a whole short", kind="crash", words_=["whole"], on="2026-11-24", **kw)
        short = next(s for s in footage_short.load_used(shorts)["shorts"] if s["name"] == "1-a-short@launch-2026-11-24")
        topics = launch.load_posted(posted, log=quiet)
    return (text.startswith(head) and topic["posted"] == "2026-11-24" and topic["type"] == "crash"
            and topic["rules"][0]["term"] == ["crash"] and spans == [["GTA_20261119120000", m["start_s"], m["end_s"]]]
            and used[0]["status"] == "posted" and "example.com" in used[0]["note"] and after["status"] == "posted" and same
            and len(refused) == 4 and unchanged and short["status"] == "posted" and len(short["spans"]) == 1
            and len(topics) == 17 and topics[-1]["name"] == "a whole short"), refused


@check
def marking_by_id_locks_all_the_short_showed():
    """/launch made a Short of the moment that showed more than it (its window starts 15 s earlier): marking the moment's id
    posted turns that Short's own entry to posted, all it showed is locked and no second entry is made; a dry run's render
    of it doesn't count; a moment no Short was made of locks its own seconds"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(102, 300)}, used={"shorts": []})
        posted = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", only=CRASHES, crash=True))
        first, second = sorted((x for x in b["moments"] if x["main"] == "crash"), key=lambda x: x["start_s"])
        for run, dry in (("launch-2026-11-24", False), ("trial", True)):
            (shorts / run / "1-a-short").mkdir(parents=True)
            (shorts / run / "render.json").write_text(json.dumps({"dry_run": dry, "shorts": [
                {"short": 1, "status": "READY", "bank_id": second["id"], "folder": str(shorts / run / "1-a-short"),
                 "title": "Car into a wall", "shown": [["GTA_20261119120000", 280.0, 296.0], ["GTA_20261119120000", 296.0, 312.0]]}]}),
                encoding="utf-8")
        footage_short.save_used(shorts, "1-a-short@launch-2026-11-24", [["GTA_20261119120000", 280.0, 296.0]], "rendered")
        kw = {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet, "on": "2026-11-24"}
        bank.mark_posted(second["id"], "car into a wall", **kw)
        one_ = footage_short.load_used(shorts)["shorts"]
        locked = launch.all_used_spans(shorts)
        bank.mark_posted(first["id"], "another wall", **kw)
        two = footage_short.load_used(shorts)["shorts"]
    return (second["start_s"] > 285 and [s["name"] for s in one_] == ["1-a-short@launch-2026-11-24"]
            and one_[0]["status"] == "posted" and ("GTA_20261119120000", 280.0, 296.0) in locked
            and ("GTA_20261119120000", 296.0, 312.0) in locked and [s["name"] for s in two][1] == f"{first['id']}@bank"
            and two[1]["spans"] == [["GTA_20261119120000", first["start_s"], first["end_s"]]]), (one_, two)


@check
def a_posted_shorts_type_is_never_guessed():
    """a Short from before the bank, marked by its folder: its type comes from its pick in that run's candidates.json (the
    six wanted stars: star rise); with no pick there it is refused, nothing changes, and --type says it"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shorts, bdir, posted = tmp / "shorts", tmp / "bank", tmp / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        run = shorts / "launch-2026-11-19-part3"
        (run / "2-six-stars").mkdir(parents=True)
        e = {"short": 2, "moment": "M4", "status": "READY", "folder": str(run / "2-six-stars"), "title": "GTA 6 has SIX wanted stars",
             "shown": [["rec_a", 60.0, 62.0]]}
        (run / "render.json").write_text(json.dumps({"shorts": [e]}), encoding="utf-8")
        kw = {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet, "on": "2026-11-24"}
        before = posted.read_bytes()
        refused = None
        try:
            bank.mark_posted(str(run / "2-six-stars"), **kw)
        except bank.BankError as err:
            refused = str(err)
        untouched = posted.read_bytes() == before and not (shorts / footage_short.USED_FOOTAGE).exists()
        (run / "candidates.json").write_text(json.dumps({"picks": [{"short": 2, "id": "M4", "category": "star rise",
                                                                    "terms": {"star_rise": 2.5}}]}), encoding="utf-8")
        topic, _ = bank.mark_posted(str(run / "2-six-stars"), **kw)
        said, _ = bank.mark_posted(str(run / "2-six-stars"), name="the same again", kind="discovery", **kw)
    return refused and "--type" in refused and untouched and topic["type"] == "star rise" and said["type"] == "discovery"


@check
def a_narrated_shorts_folder_is_marked_posted_by_its_render_log():
    """Nov 28: the robbery Short was made by make_short.py, which writes no render.json, so `bank.py posted <its folder>`
    was refused. Its own log.json lists every video piece it showed (source, source_start_s, seconds, the loop tail
    too): those spans are locked as posted, per recording, under "<folder>@<parent>"; pictures are not footage; the name
    comes from the log's title unless --name is given; --type must be said (nothing to read it from); nothing in the
    files that was there changes"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shorts, bdir, posted = tmp / "shorts", tmp / "bank", tmp / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        folder = shorts / "drafts-2026-11-28" / "10b-a-robbery"
        folder.mkdir(parents=True)
        v = lambda src, at, secs, tail=False: {"kind": "video", "source": f"input/{src}.webm@0:00.0, focus 0.5",
                                               "source_start_s": at, "seconds": secs, "loop_tail": tail, "fill": "play"}
        (folder / "log.json").write_text(json.dumps({"title": "Rob a Pawn Shop With ZERO Stars", "visuals": [
            v("rec_a", 8.5, 2.433), v("rec_b", 38.5, 1.4), {"kind": "image", "source": "pictures/x.jpg", "seconds": 2.0},
            v("rec_a", 7.0, 1.5, tail=True)]}), encoding="utf-8")
        kw = {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet, "on": "2026-11-28"}
        before = posted.read_bytes()
        refused = None
        try:
            bank.mark_posted(str(folder), **kw)
        except bank.BankError as err:
            refused = str(err)
        untouched = posted.read_bytes() == before and not (shorts / footage_short.USED_FOOTAGE).exists()
        topic, spans = bank.mark_posted(str(folder), kind="robbery", words_=["pawn", "shop"],
                                        url="https://youtube.com/shorts/x", **kw)
        used = footage_short.load_used(shorts)["shorts"]
        topics = launch.load_posted(posted, log=quiet)
        old = before.decode("utf-8").replace("\r\n", "\n")
        kept_head = posted.read_text(encoding="utf-8").startswith(old.rstrip().rsplit("]", 1)[0].rstrip())
    want = [["rec_a", 8.5, 10.933], ["rec_b", 38.5, 39.9], ["rec_a", 7.0, 8.5]]
    return (refused is not None and "--type" in refused and untouched
            and [s["name"] for s in used] == ["10b-a-robbery@drafts-2026-11-28"] and used[0]["status"] == "posted"
            and sorted(map(tuple, used[0]["spans"])) == sorted(map(tuple, want)) and "shorts/x" in used[0]["note"]
            and sorted(map(tuple, spans)) == sorted(map(tuple, want))
            and topic["name"] == "Rob a Pawn Shop With ZERO Stars" and topic["type"] == "robbery"
            and topics[-1]["rules"] == [{"all_words": ["pawn", "shop"]}] and kept_head), \
        (refused, used, topic)


def posting_setup(tmp):
    tmp = Path(tmp)
    shorts, bdir, posted = tmp / "shorts", tmp / "bank", tmp / "posted_topics.json"
    shutil.copyfile(launch.POSTED_FILE, posted)
    return shorts, {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet, "on": "2026-11-30"}


@check
def a_meme_folder_is_marked_posted_by_its_meme_json():
    """G#3b (Nov 29): `bank.py posted <a meme Short's folder>` was refused: a meme folder has meme.json, not log.json or a
    render.json, so a posted meme locked nothing. Its spec says what it showed: the cut (from_s-to_s) and a replay's
    seconds; those are locked as posted under "<folder>@<parent>", the topic is named after its title and is of type
    "meme" unless --type says otherwise. A meme.json with no spec in it is refused and nothing is written"""
    import meme_short
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        day = shorts / "drafts-2026-11-28"
        plain, replay, broken = day / "5-the-bridge-was-up", day / "6-a-replay", day / "7-broken"
        for folder, edit in ((plain, None), (replay, {"type": "replay", "back_s": 1.0, "for_s": 3.0}), (broken, "x")):
            folder.mkdir(parents=True)
            spec = {"recording": "rec_a", "from_s": 65.7, "to_s": 72.7, "punchline_s": 71.7, "edit": edit,
                    "title": f"Jason did not wait for the bridge {folder.name[0]}"}
            (folder / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", **({"spec": spec} if edit != "x" else {})}),
                                                      encoding="utf-8")
        topic, spans = bank.mark_posted(str(plain), **kw)
        topic2, spans2 = bank.mark_posted(str(replay), kind="stunt", **kw)
        before = (shorts / footage_short.USED_FOOTAGE).read_bytes()
        refused = None
        try:
            bank.mark_posted(str(broken), **kw)
        except bank.BankError as e:
            refused = str(e)
        unchanged = (shorts / footage_short.USED_FOOTAGE).read_bytes() == before
        used = footage_short.load_used(shorts)["shorts"]
    back = round(71.7 - 1.0, 3)
    return (spans == [["rec_a", 65.7, 72.7]] and topic["type"] == "meme" and topic["name"] == "Jason did not wait for the bridge 5"
            and topic["posted"] == "2026-11-30" and topic2["type"] == "stunt"
            and sorted(map(tuple, spans2)) == [("rec_a", 65.7, 72.7), ("rec_a", back, round(back + 3.0 * meme_short.REPLAY_SPEED, 3))]
            and [(e["name"], e["status"]) for e in used] == [("5-the-bridge-was-up@drafts-2026-11-28", "posted"),
                                                             ("6-a-replay@drafts-2026-11-28", "posted")]
            and refused is not None and unchanged), (spans, spans2, topic, used, refused)


@check
def gr12_a_review_render_is_never_marked_posted():
    """GR#12 (Gemini, Nov 30): `bank.py posted <folder>` took any finished Short's folder, a review render's too
    (make_short.py --review: NOT-POSTABLE.txt, made only to be compared). Posting one would lock footage and add a topic
    for a Short that was never uploaded. A folder with NOT-POSTABLE.txt is refused, and nothing is written"""
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        folder = Path(tmp) / "review" / "2026-11-30" / "payoff-first" / "gym-after"
        folder.mkdir(parents=True)
        (folder / "log.json").write_text(json.dumps({"title": "A gym Short", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 8.0, "seconds": 2.0}]}), encoding="utf-8")
        (folder / "NOT-POSTABLE.txt").write_text("NOT POSTABLE: a review render", encoding="utf-8")
        topics_before = Path(kw["posted_file"]).read_bytes()
        refused = None
        try:
            bank.mark_posted(str(folder), kind="discovery", **kw)
        except bank.BankError as e:
            refused = str(e)
        untouched = (not (shorts / footage_short.USED_FOOTAGE).exists()
                     and Path(kw["posted_file"]).read_bytes() == topics_before)
    return refused is not None and "NOT-POSTABLE" in refused and untouched, (refused, untouched)


@check
def a_narrated_short_locks_the_gameplay_behind_its_cards_and_never_rockstar_loops():
    """G#3c: narrated_entry kept only "video" pieces, so the owner's footage blurred behind a text card (kind "card",
    behind "<recording>@<t>", its own source_start_s) was never locked when the Short was posted; and a Rockstar video
    loop (rockstar/....mp4) was locked as if it were a recording. Cards over gameplay count now, Rockstar's media never"""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "2026-11-18-a-ride"
        folder.mkdir()
        (folder / "log.json").write_text(json.dumps({"title": "A ride", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@0:08.5, focus 0.5", "source_start_s": 8.5, "seconds": 2.4},
            {"kind": "card", "source": "card:13 YEARS", "behind": "C:\\AI\\gta\\input\\rec_c.webm@950.000",
             "source_start_s": 950.0, "seconds": 1.9},
            {"kind": "card", "source": "card:19 NOV", "behind": "rockstar/GTAVI_Screenshots/x.jpg@0.5,0.3",
             "source_start_s": None, "seconds": 1.5},
            {"kind": "video", "source": "rockstar/GTAVI_Trailers/trailer_2.mp4@12.0", "source_start_s": 12.0, "seconds": 2.0},
            {"kind": "card", "source": "card:VICE CITY", "behind": "rockstar/GTAVI_Trailers/trailer_2.mp4@3.0",
             "source_start_s": 3.0, "seconds": 1.2}]}), encoding="utf-8")
        got = bank.narrated_entry(folder)
    return got is not None and sorted(map(tuple, got["shown"])) == [("rec_a", 8.5, 10.9), ("rec_c", 950.0, 951.9)], got


@check
def r2_1_posting_a_narrated_short_locks_every_piece_it_showed_as_its_recording():
    """R2#1 (Gemini's second review, Nov 30): posting a make_short.py Short replaced its "rendered" entry (make_short saved
    every piece in its recording's seconds, a cut's shifted by _sources.json) with what narrated_entry read from log.json:
    a cut under its own stem at its own seconds ("cut" 1.6-4.033, which no lock names) and nothing of a compare's two
    cards. So the posted footage stayed free. Every piece on screen is now locked as the recording it is from: a cut
    through make_short.footage_origin, each card of a compare ("halves"), the footage behind a text card; never Rockstar's
    media. A piece that can't be placed (a cut _sources.json doesn't list, a compare from before its cards were named)
    stops the posting before anything is written"""
    rec = "Grand Theft Auto VI_20261101120000"
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        cuts = Path(tmp) / "gta" / "shorts" / "_samples" / "heat"
        cuts.mkdir(parents=True)
        (cuts / "_sources.json").write_text(json.dumps({"cut.mp4": {"recording": rec, "from_s": 390.0}}), encoding="utf-8")
        cut, other = str(cuts / "cut.mp4"), str(cuts / "not_listed.mp4")
        visuals = [
            {"line": 1, "kind": "video", "source": f"input/{rec}.webm@0:10.0, focus 0.5", "source_start_s": 10.0,
             "seconds": 1.6},
            {"line": 2, "kind": "video", "source": f"{cut}@1.6", "source_start_s": 1.6, "seconds": 2.433},
            {"line": 3, "kind": "compare", "source": "compare: GTAV.jpg / cut.mp4", "source_start_s": None,
             "seconds": 2.0, "halves": [{"source": "rockstar/x/GTAV.jpg", "start_s": None},
                                        {"source": f"{cut}@4.0", "start_s": 4.0}]},
            {"line": 4, "kind": "compare", "source": f"compare: {rec}.webm / cut.mp4", "source_start_s": 20.0,
             "seconds": 1.5, "halves": [{"source": f"input/{rec}.webm@20.0", "start_s": 20.0},
                                        {"source": f"{cut}@0.5", "start_s": 0.5}]},
            {"line": 5, "kind": "card", "source": "card:STARS", "behind": f"{cut}@6.0", "source_start_s": 6.0,
             "seconds": 1.0},
            {"line": 6, "kind": "video", "source": "rockstar/GTAVI_Trailers/t.mp4@1.0", "source_start_s": 1.0,
             "seconds": 2.0}]
        expect = sorted([[rec, 10.0, 11.6], [rec, 391.6, 394.033], [rec, 394.0, 396.0], [rec, 20.0, 21.5],
                         [rec, 390.5, 392.0], [rec, 396.0, 397.0]])
        folder = shorts / "2026-11-30-a-cops-short"
        folder.mkdir(parents=True)
        (folder / "log.json").write_text(json.dumps({"title": "A cops Short", "visuals": visuals}), encoding="utf-8")
        footage_short.save_used(shorts, folder.name, expect, "rendered")      # what make_short recorded at its render
        bank.mark_posted(str(folder), kind="discovery", **kw)
        posted = next(e for e in footage_short.load_used(shorts)["shorts"] if e["name"] == folder.name)
        refused = {}
        for case, bad in (("unlisted cut", {"line": 7, "kind": "video", "source": f"{other}@1.0", "source_start_s": 1.0,
                                            "seconds": 1.0}),
                          ("old compare", {"line": 7, "kind": "compare", "source": "compare: GTAV.jpg / cut.mp4",
                                           "source_start_s": None, "seconds": 1.0})):
            late = shorts / f"2026-11-30-{case.replace(' ', '-')}"
            late.mkdir()
            (late / "log.json").write_text(json.dumps({"title": f"A Short {case}", "visuals": visuals[:1] + [bad]}),
                                           encoding="utf-8")
            files = [shorts / footage_short.USED_FOOTAGE, Path(kw["posted_file"])]
            before = [f.read_bytes() for f in files]
            try:
                bank.mark_posted(str(late), kind="discovery", **kw)
                refused[case] = "posted"
            except bank.BankError as e:
                refused[case] = str(e)
            refused[case + " untouched"] = [f.read_bytes() for f in files] == before
    return (posted["status"] == "posted" and sorted(posted["spans"]) == expect
            and "_sources.json" in refused["unlisted cut"] and "compare" in refused["old compare"]
            and refused["unlisted cut untouched"] and refused["old compare untouched"]), (posted, refused)


@check
def posting_a_folder_turns_its_own_entry_posted_and_adds_no_second_key():
    """G#3c: footage_short.py and make_short.py record a READY Short as "rendered" under its folder's name, but posting the
    folder wrote a new "<folder>@shorts" entry, so the same Short had two keys. Posting now turns its own entry (the bare
    name for a folder in the shorts folder, "<folder>@<parent>" in a subfolder) into the posted one: one key, its spans
    what the posted Short shows (an earlier render's seconds that it no longer shows are not locked). An entry that is
    already posted only gains spans: posted footage is never freed"""
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        log_ = lambda at: json.dumps({"title": "A gym Short", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": at, "seconds": 2.0}]})
        top, sub = shorts / "2026-11-29-a-gym-short", shorts / "drafts-2026-11-29" / "1b-a-gym-short"
        for folder in (top, sub):
            folder.mkdir(parents=True)
            (folder / "log.json").write_text(log_(8.0), encoding="utf-8")
        footage_short.save_used(shorts, "2026-11-29-a-gym-short", [["rec_a", 1.0, 3.0]], "rendered")
        footage_short.save_used(shorts, "1b-a-gym-short@drafts-2026-11-29", [["rec_a", 8.0, 10.0]], "rendered")
        bank.mark_posted(str(top), kind="discovery", **kw)
        bank.mark_posted(str(sub), name="a gym short again", kind="discovery", **kw)
        (top / "log.json").write_text(log_(20.0), encoding="utf-8")
        bank.mark_posted(str(top), name="posted twice", kind="discovery", **kw)
        used = footage_short.load_used(shorts)["shorts"]
    by = {e["name"]: e for e in used}
    return (sorted(by) == ["1b-a-gym-short@drafts-2026-11-29", "2026-11-29-a-gym-short"]
            and all(e["status"] == "posted" for e in used)
            and by["2026-11-29-a-gym-short"]["spans"] == [["rec_a", 8.0, 10.0], ["rec_a", 20.0, 22.0]]
            and by["1b-a-gym-short@drafts-2026-11-29"]["spans"] == [["rec_a", 8.0, 10.0]]), used


@check
def marking_a_moment_rejected_takes_only_that_moment_out():
    """bank.py rejected ID: the moment is never offered again and its footage counts as locked; the Shorts of
    _used_footage.json stay as they are, the other moments stay new, the file is copied first"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(102, 300)},
                                    used={"shorts": [{"name": "s", "spans": [["z", 1.0, 2.0]], "status": "posted"}]})
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", only=CRASHES, crash=True))
        ms = [x for x in b["moments"] if x["main"] == "crash"]
        bank.mark_rejected(ms[0]["id"], "dull", shorts, bdir, quiet)
        used = footage_short.load_used(shorts)
        now = {x["id"]: x["status"] for x in bank.read_bank(bdir)["moments"]}
        recs = bank.load_recs(lib, shorts, bdir, hud6=lambda *a, **k: [], log=quiet)
        offered = {p["bank_id"] for p in bank.candidates(b["moments"], recs, bank.status_spans(shorts))}
        copies = list((bdir / "backups").glob("*/_used_footage.json"))
        footage_short.save_used(shorts, "later", [["z", 3.0, 4.0]], "rendered")
        still = footage_short.load_used(shorts)["rejected"]
    return (len(ms) == 2 and now[ms[0]["id"]] == "rejected" and now[ms[1]["id"]] == "new" and ms[0]["id"] not in offered
            and ms[1]["id"] in offered and used["shorts"] == [{"name": "s", "spans": [["z", 1.0, 2.0]], "status": "posted"}]
            and used["rejected"][0]["why"] == "dull" and ("GTA_20261119120000", ms[0]["start_s"], ms[0]["end_s"]) in launch_spans(used)
            and copies and len(still) == 1)


class Lengths:
    """A stand-in for saved_clips.duration_of over made-up files: their lengths by file name (None: can't be read)."""

    def __init__(self, lengths):
        self.lengths = lengths

    def __enter__(self):
        import saved_clips
        self.real, saved_clips.duration_of = saved_clips.duration_of, lambda p: self.lengths.get(Path(p).name)
        return self

    def __exit__(self, *exc):
        import saved_clips
        saved_clips.duration_of = self.real


BY_TIME_REC, BY_TIME_CLIP = "Grand Theft Auto VI_20261205130000", "Grand Theft Auto VI_20261205125500"  # 12:50-13:00,
BY_TIME_LENGTHS = {f"{BY_TIME_REC}.webm": 600.0, f"{BY_TIME_CLIP}.webm": 180.0}                         # 12:52-12:55


def by_time_root(tmp, used):
    """tmp as C:\\AI\\gta: a recording in input, a saved clip of it in marked (from 120 s), _used_footage.json."""
    root = Path(tmp)
    for d in ("input", "marked", "shorts"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "input" / f"{BY_TIME_REC}.webm").write_bytes(b"x")
    (root / "marked" / f"{BY_TIME_CLIP}.webm").write_bytes(b"x")
    (root / "shorts" / footage_short.USED_FOOTAGE).write_text(json.dumps(used), encoding="utf-8")
    return root / "shorts"


@check
def bank_statuses_match_locks_by_gameplay_time():
    """Dec 14 (Gemini #3): the bank's statuses (status_spans, which the page, the picker's candidates and refresh read)
    match a lock by gameplay time: a moment of the recording whose seconds were posted, rendered or rejected under a
    saved clip's own name (the clip's 105-106 s are the recording's 225-226 s) has that status, and a moment elsewhere
    stays new"""
    used = {"shorts": [{"name": "p", "status": "posted", "spans": [[BY_TIME_CLIP, 105.0, 106.0]]},
                       {"name": "r", "status": "rendered", "spans": [[BY_TIME_CLIP, 135.0, 136.0]]}],
            "rejected": [{"id": "x", "spans": [[BY_TIME_CLIP, 160.0, 162.0]]}]}
    with tempfile.TemporaryDirectory() as tmp, Lengths(BY_TIME_LENGTHS):
        spans = bank.status_spans(by_time_root(tmp, used))
    at = lambda a, b: bank.status_of({"video": BY_TIME_REC, "start_s": a, "end_s": b}, spans)[0]
    got = {"posted": at(224.0, 227.0), "rendered": at(254.0, 257.0), "rejected": at(280.0, 282.0), "new": at(400.0, 403.0)}
    return got == {"posted": "posted", "rendered": "rendered", "rejected": "rejected", "new": "new"}, got


@check
def translated_locks_are_never_written_to_used_footage():
    """Dec 14: the lock checks read _used_footage.json with every span also moved by gameplay time onto the other files
    (footage_short.locks); that view is never written. Every writer (save_used, set_status: a render and bank.py posted;
    bank.py rejected; bank.py migrate) reads the raw file and writes back exactly what was there plus its own change, and
    write_used refuses the view itself"""
    raw = {"shorts": [{"name": "p", "status": "posted", "spans": [[BY_TIME_CLIP, 105.0, 106.0]]}],
           "rejected": [{"id": "x", "spans": [[BY_TIME_REC, 300.0, 302.0]]}]}
    with tempfile.TemporaryDirectory() as tmp, Lengths(BY_TIME_LENGTHS):
        shorts = by_time_root(tmp, raw)
        bdir = Path(tmp) / "bank"
        index.write_json(bdir / bank.BANK_FILE, {"moments": [{"id": "m9", "video": BY_TIME_REC, "start_s": 500.0,
                                                              "end_s": 506.0, "label": {"name": "crash"}}]})
        view = footage_short.locks(shorts)
        footage_short.save_used(shorts, "new", [[BY_TIME_REC, 1.0, 2.0]], "rendered")
        footage_short.set_status(shorts, "post", [[BY_TIME_REC, 3.0, 4.0]], "posted", posted="2026-12-14")
        real = bank.refresh, bank.write          # the bank's own page and statuses are not the point here
        bank.refresh, bank.write = (lambda b, shorts_dir=None: b), (lambda *a, **k: None)
        try:
            bank.mark_rejected("m9", "dull", shorts, bdir, quiet)
        finally:
            bank.refresh, bank.write = real
        file_ = json.loads((shorts / footage_short.USED_FOOTAGE).read_text(encoding="utf-8"))
        try:
            footage_short.write_used(shorts, view)
            refused = False
        except index.StateError:
            refused = True
        after = (shorts / footage_short.USED_FOOTAGE).read_bytes()
        unchanged = json.loads(after) == file_
    want = {"shorts": raw["shorts"] + [{"name": "new", "spans": [[BY_TIME_REC, 1.0, 2.0]], "status": "rendered"},
                                       {"name": "post", "spans": [[BY_TIME_REC, 3.0, 4.0]], "status": "posted",
                                        "posted": "2026-12-14"}],
            "rejected": raw["rejected"]}
    rej = file_.get("rejected", [])
    moved = [s for e in view["shorts"] for s in e["spans"] if s[0] == BY_TIME_REC]
    return (moved == [[BY_TIME_REC, 224.5, 226.5]] and file_["shorts"] == want["shorts"] and len(rej) == 2
            and rej[0] == raw["rejected"][0] and rej[1]["spans"] == [[BY_TIME_REC, 500.0, 506.0]]
            and refused and unchanged), (view, file_)


@check
def a_saved_clip_indexed_as_its_own_footage_that_is_now_a_cut_gives_no_second_copy():
    """Dec 14 (Gemini #3, part 2): bank.py build indexed a saved clip of its own footage under its own name; once its
    recording is in input (or the owner's _sources.json places it), it is a cut, and its own index would give the bank,
    the meme finder and the library a second copy of the recording's moments. bank.load_recs, meme_short.gta6_indexes
    and library.load_library leave such an index out (and one with no place now); a clip still of its own footage keeps
    its index"""
    import meme_short
    rec, cut, own = BY_TIME_REC, BY_TIME_CLIP, "Grand Theft Auto VI_20261205120000"      # own: 11:59-12:00
    with tempfile.TemporaryDirectory() as tmp, Lengths(dict(BY_TIME_LENGTHS, **{f"{own}.webm": 60.0})):
        lib, shorts, bdir = bank_of(tmp, {rec: crash_at(102), cut: crash_at(102), own: crash_at(30)})
        for stem, folder in ((rec, "input"), (cut, "marked"), (own, "marked")):
            (Path(tmp) / folder).mkdir(exist_ok=True)
            moved = Path(tmp) / folder / f"{stem}.webm"
            (Path(tmp) / f"{stem}.webm").replace(moved)
            idx = json.loads((lib / stem / "index.json").read_text(encoding="utf-8"))
            idx["video"]["path"] = str(moved)
            (lib / stem / "index.json").write_text(json.dumps(idx), encoding="utf-8")
        recs = sorted(bank.load_recs(lib, shorts, bdir, hud6=lambda *a, **k: [], log=quiet))
        real = index.LIBRARY
        index.LIBRARY = lib
        try:
            finder = sorted(meme_short.gta6_indexes())
        finally:
            index.LIBRARY = real
        listed = sorted(i["video"]["stem"] for i in library.load_library(lib))
    want = sorted([rec, own])
    return recs == want and finder == want and listed == want, {"recs": recs, "finder": finder, "library": listed}


@check
def a_saved_clips_own_index_is_never_a_recording_that_left_input():
    """Dec 14 b: after the owner's first real bank.py build, 32 saved clips it had indexed as their own footage were "cut
    of Grand Theft Auto VI_<its own stem> at 0 s" in the dry run, and the bank left them all out: saved_clips.left_input
    took every library.json entry whose file isn't in input for a recording that has left input, the clips' own entries
    too (their files are in marked), so each clip was inside itself. With the entries as the build writes them
    (index.update_library: the indexed file's path, no "saved_clip" key), a clip and one inside it (11:50-12:00 and
    11:58-11:59) both stay their own footage: origin says so, the dry run says "already indexed", stale_own_index is
    None, and bank.load_recs, meme_short.gta6_indexes and library.load_library keep both indexes. A cut of the recording
    in input that has an index of its own is still a cut, left out, and the lock checks' files list each clip once"""
    import meme_short
    import saved_clips
    rec, cut = BY_TIME_REC, BY_TIME_CLIP                                       # 12:50-13:00 in input; 12:52-12:55
    outer, inner = "Grand Theft Auto VI_20261205120000", "Grand Theft Auto VI_20261205115900"  # 11:50-12:00; 11:58-11:59
    said = []
    with tempfile.TemporaryDirectory() as tmp, Lengths(dict(BY_TIME_LENGTHS, **{f"{outer}.webm": 600.0,
                                                                                 f"{inner}.webm": 60.0})):
        lib, shorts, bdir = bank_of(tmp, {rec: crash_at(102), cut: crash_at(102), outer: crash_at(30),
                                          inner: crash_at(30)})
        root = Path(tmp)                                     # as C:\\AI\\gta: its library is root\\library
        for stem, folder in ((rec, "input"), (cut, "marked"), (outer, "marked"), (inner, "marked")):
            (root / folder).mkdir(exist_ok=True)
            moved = root / folder / f"{stem}.webm"
            (root / f"{stem}.webm").replace(moved)
            idx = json.loads((lib / stem / "index.json").read_text(encoding="utf-8"))
            idx["video"]["path"] = str(moved.resolve())      # as index.index_video writes it
            (lib / stem / "index.json").write_text(json.dumps(idx), encoding="utf-8")
            index.update_library(lib, dict(idx, profile=dict(idx["profile"], game="GTA 6"), model={"name": "made-up"}))
        entries = json.loads((lib / "library.json").read_text(encoding="utf-8"))["videos"]
        clip = lambda s: root / "marked" / f"{s}.webm"
        origins = {s: saved_clips.origin(clip(s), root / "input", lib) for s in (outer, inner, cut)}
        stale = {s: saved_clips.stale_own_index(clip(s)) for s in (outer, inner, cut)}
        old, launch.probe_duration = launch.probe_duration, lambda v: 600.0
        try:
            bank.dry_run(input_dir=root / "input", lib_dir=lib, log=said.append)
        finally:
            launch.probe_duration = old
        recs = sorted(bank.load_recs(lib, shorts, bdir, hud6=lambda *a, **k: [], log=quiet))
        real = index.LIBRARY
        index.LIBRARY = lib
        try:
            finder = sorted(meme_short.gta6_indexes())
        finally:
            index.LIBRARY = real
        listed = sorted(i["video"]["stem"] for i in library.load_library(lib))
        files, _ = saved_clips.known_files(root, lib, held_out=())
    text = "\n".join(said)
    line = lambda s: next((x for x in said if x.startswith(f"  {s}  ")), "")
    kinds = {s: (o["kind"], o["recording"], o["from_s"]) for s, o in origins.items()}
    want = sorted([rec, outer, inner])
    return (all(isinstance(e.get("video"), str) and "saved_clip" not in e for e in entries.values())   # the real shape
            and kinds == {outer: ("own", outer, 0.0), inner: ("own", inner, 0.0), cut: ("cut", rec, 120.0)}
            and stale[outer] is None and stale[inner] is None and f"cut of {rec}" in (stale[cut] or "")
            and "1 cut(s) of a recording, 2 of your own footage, 0 with no origin; 0 would be indexed" in text
            and "own footage; already indexed" in line(outer) and "own footage; already indexed" in line(inner)
            and f"cut of {rec} at 120 s (+/-0.5 s)" in line(cut)
            and recs == want and finder == want and listed == want
            and sorted(f["stem"] for f in files) == sorted([rec, cut, outer, inner])), {
        "origins": kinds, "stale": stale, "dry run": said, "recs": recs, "finder": finder, "library": listed,
        "files": sorted(f["stem"] for f in files)}


@check
def the_dry_run_warns_of_files_the_locks_cant_be_matched_on_by_time():
    """Dec 14: bank.py build --dry-run lists, each with a WARNING, the files a lock can't be matched on by gameplay time
    (saved_clips.known_files): no PS5 time in the name, or a length that can't be read. A lock on one of them stays
    under its own name only"""
    odd = "Grand Theft Auto VI_20261205140000"
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{BY_TIME_REC}.webm": 600.0}):      # odd's length: unread
        root = Path(tmp)
        for d in ("input", "marked"):
            (root / d).mkdir()
        for rel in (f"input/{BY_TIME_REC}.webm", "input/test1.webm", f"marked/{odd}.webm"):
            (root / rel).write_bytes(b"x")
        said = []
        bank.dry_run(no_index=True, input_dir=root / "input", lib_dir=root / "library", log=said.append)
    text = "\n".join(said)
    return ("1 file(s) placed by their names' times; 2 can't be" in text
            and "WARNING: input\\test1.webm: no PS5 time" in text
            and f"WARNING: marked\\{odd}.webm: its length can't be read" in text), text


def launch_spans(used):
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / footage_short.USED_FOOTAGE).write_text(json.dumps(used), encoding="utf-8")
        return launch.all_used_spans(tmp)


@check
def the_migration_loses_no_entry():
    """the owner's real _used_footage.json of Nov 23 (a copy): all 11 entries stay, with every span, day and note; the 8
    posted ones are posted (3 said so; 5 are posted topics with a posted day), the 3 rendered and never posted (six stars,
    the bridge jam, the witness) are free; the files are copied first; a second run changes nothing; a file it would
    damage is not written"""
    src = HERE / "testdata" / "used_footage_2026-11-23.json"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copyfile(src, tmp / footage_short.USED_FOOTAGE)
        before, after, saved = bank.migrate(tmp, tmp / "bank", HERE / "testdata" / "posted_topics_2026-11-23.json", quiet)
        file_ = json.loads((tmp / footage_short.USED_FOOTAGE).read_text(encoding="utf-8"))
        copied = (saved / footage_short.USED_FOOTAGE).read_bytes() == src.read_bytes()
        free = {s["name"].split("@")[0][:22] for s in file_["shorts"] if s["status"] == "rendered"}
        first = (tmp / footage_short.USED_FOOTAGE).read_bytes()
        bank.migrate(tmp, tmp / "bank", HERE / "testdata" / "posted_topics_2026-11-23.json", quiet)
        twice = (tmp / footage_short.USED_FOOTAGE).read_bytes() == first
        locked = len(launch.all_used_spans(tmp))
    old = json.loads(src.read_text(encoding="utf-8"))
    kept = all(a["name"] == b["name"] and a["spans"] == b["spans"] and (b.get("posted") in (None, a.get("posted")))
               and b.get("note") == a.get("note") for a, b in zip(file_["shorts"], old["shorts"]))
    unlocked = sum(len(s["spans"]) for s in file_["shorts"] if s["status"] == "rendered")
    return (len(old["shorts"]) == len(file_["shorts"]) == 11 and kept and copied and twice and before == old
            and sum(s["status"] == "posted" for s in file_["shorts"]) == 8
            and free == {"2-gta-6-has-six-wanted", "4-gta-6-bridge-jam-jus", "3-why-gta-6-cops-neede"}
            and all(s.get("posted") for s in file_["shorts"] if s["status"] == "posted")
            and locked == sum(len(s["spans"]) for s in old["shorts"]) - unlocked), (free, locked)


# --- 4g. The picker ---

@check
def the_picker_is_never_offered_posted_or_rejected_footage():
    """bank.candidates and pick_step: new and rendered moments only; the posted and the rejected crash are in no pool and
    no pick, the list items and calm stretches aren't offered for a Short; a rendered one ranks after a new one of the
    same payoff even with more points; the payoff bar is still 2/3"""
    with tempfile.TemporaryDirectory() as tmp:
        every = crash_at(102, 204, 300, 402)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": every, "GTA_20261119130000": every})
        ai = StandIn("Player's car crashes into a wall", only=CRASHES, crash=True)
        b = build(lib, shorts, bdir, ai)
        ms = sorted((m for m in b["moments"] if m["main"] == "crash"), key=lambda m: (m["video"], m["start_s"]))
        posted, rejected, rendered, *new = ms
        (shorts / footage_short.USED_FOOTAGE).write_text(json.dumps({"shorts": [
            {"name": "p", "spans": [[posted["video"], posted["start_s"], posted["end_s"]]], "status": "posted"},
            {"name": "r", "spans": [[rendered["video"], rendered["start_s"], rendered["end_s"]]], "status": "rendered"}],
            "rejected": [{"id": rejected["id"], "spans": [[rejected["video"], rejected["start_s"], rejected["end_s"]]]}]}), encoding="utf-8")
        recs = bank.load_recs(lib, shorts, bdir, hud6=lambda *a, **k: [], log=quiet)
        cands = bank.candidates(b["moments"], recs, bank.status_spans(shorts))
        offered = {c["bank_id"] for c in cands}

        def safe(m, rec, folder):
            m["verified"] = {"crash": [[m["peak_s"] - 1.0, m["peak_s"] + 1.0]]}
            return True, []
        moments, picks, _, pool = launch.pick_step(recs, [Path(r["path"]) for r in recs.values()], (), [], safe, tmp, "gta6", 3,
                                                   False, True, quiet, lambda *a, **k: [], [], cands)
        a = {"id": "new", "video": "v1", "start_s": 0.0, "end_s": 20.0, "session_s": 1.0, "score": 2.0, "category": "crash",
             "terms": {"crash": 1.5}, "status": "new"}
        old = dict(a, id="rendered", video="v2", score=9.0, status="rendered")
        first = launch.pick_varied([dict(old), dict(a)], 1, log=quiet)[0]["id"]
        weak = launch.pick_varied([dict(a, terms={"activity": 2.0})], 1, log=quiet)
        rescored = next(c for c in cands if c["bank_id"] == rendered["id"])
    ids = {m["bank_id"] for m in pool} | {m["bank_id"] for m in picks}
    return (len(ms) == 8 and offered == {rendered["id"], *(m["id"] for m in new)} and ids <= offered and picks
            and all(c["shelf"] != "list" for c in cands) and first == "new" and weak == []
            and rescored["terms"]["rendered"] == -bank.RENDERED_COST and len(moments) == 6), (offered, ids)


@check
def two_candidates_of_a_night_never_show_the_same_seconds():
    """moments of different kinds may overlap in the bank (a find inside a shootout), but the picker is offered only the
    best of the ones that share more than 2 s; a small kind (a reaction, a find, a mechanic) is a list item whatever its
    peak shows, never an action clip"""
    lines = {204.0: ("Player aims gun at a shark", "shootout")}
    segs = [seg(0, 200, "driving"), seg(200, 215, "shootout"), seg(215, 600, "driving")]
    rec = made_up(lines=lines, segs=segs, loud={206.0: 2.0})
    recs = {rec["stem"]: rec}
    with tempfile.TemporaryDirectory() as tmp:
        ms, _, _, _ = bank.make_moments(recs, StandIn("Player aims gun at a shark", only=[(200, 215)], shooting=True), tmp, tmp,
                                        {"topics": []}, quiet)
    find = next(m for m in ms if m["main"] == "discovery")
    shoot = next(m for m in ms if m["main"] == "shooting")
    twice = [dict(shoot, id="a", status="new"), dict(shoot, id="b", status="new", score=shoot["score"] - 1)]
    offered = [c["bank_id"] for c in bank.candidates(ms, recs)]
    return (find["shelf"] == "list" and find["label"]["kind"] == "shooting" and shoot["shelf"] == "action"
            and launch.overlap(find["start_s"], find["end_s"], shoot["start_s"], shoot["end_s"]) > 2.0
            and offered == [shoot["id"]] and [c["bank_id"] for c in bank.candidates(twice, recs)] == ["a"])


@check
def a_short_may_not_grow_into_locked_footage():
    """a moment next to posted footage: the stretch its Short may use ends where the posted footage begins (and starts
    where it ends), so its window never shows a posted second; a moment far from it keeps its whole stretch"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": [
            {"name": "p", "spans": [["GTA_20261119120000", 260.0, 290.0], ["GTA_20261119120000", 330.0, 340.0]], "status": "posted"}]})
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        recs = bank.load_recs(lib, shorts, bdir, hud6=lambda *a, **k: [], log=quiet)
        c = next(c for c in bank.candidates(b["moments"], recs, bank.status_spans(shorts)) if c["kinds"] == ["crash"])
        w = launch.type_options(recs[c["video"]], c)
        free = next(c for c in bank.candidates(b["moments"], recs, {"posted": [], "rendered": [], "rejected": []}) if c["kinds"] == ["crash"])
    windows = [o["window"] for k, o in w.items() if isinstance(o, dict)]
    return (c["span"] == [290.0, 330.0] and windows and all(290.0 <= a and b <= 330.0 for a, b in windows)
            and free["span"] == [0.0, 600.0]), (c["span"], windows, free["span"])


@check
def an_impact_elsewhere_in_the_footage_does_not_name_the_moment():
    """a candidate after its safety checks: a crash seen 4 s before the peak (M24's pickup) is dropped, the jump at the
    peak counts as a stunt, so its category, its payoff and its evidence say stunt and not crash; a crash at the peak
    stays"""
    rec = m24()
    m = labelled(rec, 476, M24_LOOKS)
    recs = {rec["stem"]: rec}
    c = bank.candidates([dict(m, status="new")], recs)[0]
    c["id"] = "M1"
    c["verified"] = safety.seen_spans(M24_LOOKS)
    bank.keep_what_the_peak_shows(c)
    launch.verify_terms(rec, c)
    good, why = launch.story_gate(rec, c, "gta6", False)
    bike = {"peak_s": 460.5, "label": {"kind": "crash", "sure": True}, "terms": {"crash": 1.5},
            "verified": {"crash": [[460.5, 464.5]], "police": [[460.5, 464.5]]}}
    bank.keep_what_the_peak_shows(bike)
    values = {e["value"] for o in c["point"]["action_payoff"] for e in [{"value": o}]}
    return bool(good and "crash" not in c["terms"] and c["category"] == "stunt" and launch.moment_type(c) == "stunt"
                and values == {"stunt"} and launch.payoff_strength(c)[0] == 3 and c["verified"].get("crash") is None
                and [460.5, 464.5] in bike["verified"]["crash"] and bike["verified"]["police"]), (c["terms"], c["point"])


@check
def prepare_picks_from_the_bank_and_needs_no_new_recording():
    """launch.prepare with a bank: one new recording is indexed and joins the bank; the picks come from every recording,
    the old one included, none of them posted footage; candidates.json lists the new recording and those of its picks,
    with the bank's ids and labels; a second /launch with nothing new still picks; without a bank it stops as before"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(102, 300)})
        inp = tmp / "input"
        inp.mkdir()
        new = inp / "Grand Theft Auto VI_20261121010000.webm"
        new.write_bytes(b"x")
        footage_short.set_status(shorts, "p", [["GTA_20261119120000", 95.0, 115.0]], "posted", posted="2026-11-20")

        def index_video(video, profile, every, library, cache_dir, log, register=True):
            rec = made_up(Path(video).stem, lines=crash_at(204))
            idx = dict(with_facts(rec["idx"], profile), indexed="2026-11-24T11:00:00")
            idx["video"] = dict(idx["video"], path=str(video), name=Path(video).name)
            (lib / Path(video).stem).mkdir(exist_ok=True)
            (lib / Path(video).stem / "index.json").write_text(json.dumps(idx), encoding="utf-8")
            if register:                  # as index.py does unless bank.py says no (/launch never does)
                index.update_library(lib, idx)
            return idx

        class Safe(StandIn):
            def __call__(self, m, rec, folder):
                m["verified"] = {"crash": [[m["peak_s"] - 1.0, m["peak_s"] + 1.0]]}
                return True, []
        keep = launch.probe_duration, launch.choose_profile, launch.POSTED_FILE
        launch.probe_duration = lambda v: 600.0
        launch.choose_profile = lambda *a, **k: {"profile": "gta6", "mode": "hud", "stars": True, "why": "x", "attempts": []}
        launch.POSTED_FILE = tmp / "none.json"
        kw = {"input_dir": inp, "shorts_dir": shorts, "library_dir": lib, "log": quiet, "index_video": index_video,
              "clip_runner": lambda v, p: clip_run(shorts, v.stem), "check": False, "sheets": False, "posted_file": tmp / "none.json",
              "safety": Safe("Player's car crashes into a wall", only=CRASHES, crash=True), "hud6": lambda *a, **k: []}
        try:
            folder = launch.prepare("gta6", day="2026-11-24", bank_dir=bdir, **kw)
            data = json.loads((folder / "candidates.json").read_text(encoding="utf-8"))
            in_bank = {m["video"] for m in bank.read_bank(bdir)["moments"]}
            again = launch.prepare("gta6", day="2026-11-25", bank_dir=bdir, **kw)
            data2 = json.loads((again / "candidates.json").read_text(encoding="utf-8"))
            stopped = None
            try:
                launch.prepare("gta6", day="2026-11-26", **kw)
            except launch.LaunchError as e:
                stopped = str(e)
            # a night on which nothing passes says so and is not carried on by the next one
            (inp / "Grand Theft Auto VI_20261127010000.webm").write_bytes(b"x")
            footage_short.set_status(shorts, "all", [[v, 0.0, 600.0] for v in (
                "GTA_20261119120000", "Grand Theft Auto VI_20261121010000", "Grand Theft Auto VI_20261127010000")], "posted",
                posted="2026-11-24")
            nothing = None
            try:
                launch.prepare("gta6", day="2026-11-27", bank_dir=bdir, **kw)
            except launch.LaunchError as e:
                nothing = str(e)
            (inp / "Grand Theft Auto VI_20261128010000.webm").write_bytes(b"x")
            left, _ = launch.find_recordings(inp, lib, launch.load_runs(shorts))
        finally:
            launch.probe_duration, launch.choose_profile, launch.POSTED_FILE = keep
    picks = data["picks"]
    hit = [p for p in picks if p["video"] == "GTA_20261119120000" and launch.overlap(p["window"][0], p["window"][1], 95.0, 115.0) > 0]
    return (in_bank == {"GTA_20261119120000", "Grand Theft Auto VI_20261121010000"} and {p["video"] for p in picks} == in_bank and not hit
            and all(p["bank_id"] and p["label"]["kind"] == "crash" for p in picks)
            and {r["stem"] for r in data["recordings"]} == in_bank and data2["picks"] and folder != again
            and stopped and "no new recordings" in stopped and nothing and "no moment passed" in nothing
            and [v.name for v in left] == ["Grand Theft Auto VI_20261128010000.webm"]), ([(p["video"], p["window"]) for p in picks], stopped)


@check
def launch_run_as_a_program_shares_its_module_with_the_bank():
    """python launch.py ... --bank: bank.py's "import launch" is the running program, so an error the bank raises stops it
    with a plain ERROR line and exit code 2, not a traceback"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)})
        run = shorts / "launch-2026-11-20"
        run.mkdir()
        (run / "candidates.json").write_text(json.dumps({"game": "gta6", "created": "2026-11-20T15:00:00", "recordings": [
            {"stem": "GTA_20261119120000", "path": "x", "mode": "hud", "clip_run": None, "session_offset_s": 0.0}],
            "settings": {"library": str(lib)}, "picks": []}), encoding="utf-8")
        code = chr(10).join([f"HERE, RUN, LAUNCH = {str(HERE)!r}, {str(run)!r}, {str(HERE / 'launch.py')!r}",
                          'import runpy, sys',
                          "sys.path.insert(0, HERE); sys.argv = ['launch.py', 'repick', '--run', RUN, '--bank']",
                          'import bank, safety',
                          'def broken(*a, **k):',
                          '    import launch',
                          "    raise launch.LaunchError('made up')",
                          'bank.load_recs = broken',
                          'safety.Checker = lambda *a, **k: None',
                          "del sys.modules['launch']",
                          "runpy.run_path(LAUNCH, run_name='__main__')"])
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=HERE,
                              env=dict(os.environ, GTA_HEAVY_LOCK=str(tmp / "lock.json")))
    return done.returncode == 2 and "ERROR: made up" in done.stderr and "Traceback" not in done.stderr, done.stderr[-600:]


@check
def repick_can_use_the_banks_labels():
    """launch.repick(bank_dir): the run's recordings' moments labelled from their peaks, with the footage locked then; the
    run folder stays as it is; without bank_dir it picks as it always did"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)})
        run = shorts / "launch-2026-11-20"
        run.mkdir()
        cand = {"game": "gta6", "dry_run": True, "count": 1, "created": "2026-11-20T15:06:03", "settings": {"library": str(lib)},
                "recordings": [{"stem": "GTA_20261119120000", "path": str(tmp / "GTA_20261119120000.webm"), "mode": "hud",
                                "clip_run": None, "session_offset_s": 0.0}],
                "picks": [{"id": "M1", "video": "GTA_20261119120000", "start_s": 100.0, "end_s": 130.0, "score": 5.0,
                           "category": "crash", "terms": {"crash": 1.5}}]}
        (run / "candidates.json").write_text(json.dumps(cand), encoding="utf-8")
        before = hashlib.sha1((run / "candidates.json").read_bytes()).hexdigest()

        class Safe(StandIn):
            def __call__(self, m, rec, folder):
                m["verified"] = {"crash": [[m["peak_s"] - 1.0, m["peak_s"] + 1.0]]} if m.get("peak_s") else {}
                return True, []
        data = launch.repick(run, shorts_dir=shorts, safety=Safe("Player's car crashes into a wall", crash=True), log=quiet,
                             hud6=lambda *a, **k: [], bank_dir=bdir, out=tmp / "out")
        same = hashlib.sha1((run / "candidates.json").read_bytes()).hexdigest() == before
    p = data["new_picks"][0]
    return same and p["bank_id"] and p["label"]["kind"] == "crash" and p["payoff_strength"]["tier"] == 3


# --- 4f. The bank file and its page ---

@check
def the_bank_file_and_its_page_show_every_shelf():
    """content_bank.json: every moment has its id, recording, start, end, shelf, label, how sure it is, payoff, status; ids
    are unique. bank.html: the three shelves with their totals, minutes covered of all recorded, best first, 3 pictures a
    moment from the index's own frames, the commands to mark it, calm stretches folded away; text is escaped"""
    with tempfile.TemporaryDirectory() as tmp:
        lines = {**crash_at(300), 408.0: ("Player swims near a <b>shark</b>", "driving")}
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": lines})
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall, sees a <b>shark</b>", only=CRASHES, crash=True))
        saved = json.loads((bdir / bank.BANK_FILE).read_text(encoding="utf-8"))
        page = (bdir / bank.PAGE_FILE).read_text(encoding="utf-8")
    need = ("id", "video", "start_s", "end_s", "shelf", "label", "payoff", "score", "status")
    ids = [m["id"] for m in saved["moments"]]
    t = saved["totals"]
    articles = re.findall(r'<article class="m (\w+)" id="([^"]+)"', page)
    shown = [m["payoff"]["tier"] for m in saved["moments"] if m["shelf"] == "action"]
    return (all(k in m for m in saved["moments"] for k in need) and len(set(ids)) == len(ids) == len(articles)
            and all("sure" in m["label"] and "confidence" in m["label"] for m in saved["moments"])
            and t["recorded_s"] == 600.0 and 500 < t["covered_s"] <= 600 and t["covered_without_calm_s"] < t["covered_s"]
            and sum(t["shelves"].values()) == len(ids) and all(f'id="{k}"' in page for k in bank.SHELVES)
            and page.count('class="pics"') == len(ids) and all(len(m["pictures"]) == 3 for m in saved["moments"])
            and "library/GTA_20261119120000/frames/f_" in page and f"posted {ids[0]}" in page and f"rejected {ids[0]}" in page
            and "<b>shark</b>" not in page and "&lt;b&gt;shark" in page and "<details>" in page
            and shown == sorted(shown, reverse=True) and "of 10" in page)


@check
def the_saved_answers_are_read_from_the_index_cache():
    """saved_answers reads the safety question's own cache files (this prompt's version, whole frames), skips the
    subtitle band, the index's sheets, other prompts and broken files"""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "rec"
        d.mkdir()
        good = {"fields": {"from_ms": 1000, "to_ms": 5000, "every_s": 1.0, "prompt_version": safety.PROMPT_VERSION},
                "record": {"answer": answer("ok")}}
        files = {"a": good, "b": dict(good, fields=dict(good["fields"], band=[0, 0, 1, 1])),
                 "c": {"fields": {"t_ms": 0, "prompt_version": "index_v1"}, "record": {"answer": {"notable": "x"}}},
                 "d": dict(good, fields=dict(good["fields"], prompt_version="safety_v2")),
                 "e": dict(good, record={"answer": None})}
        for k, v in files.items():
            (d / f"{k}.json").write_text(json.dumps(v), encoding="utf-8")
        (d / "f.json").write_text("not json", encoding="utf-8")
        got = bank.saved_answers(tmp, "rec")
        none = bank.saved_answers(tmp, "other")
    return [(s["from_s"], s["to_s"], s["answer"]["note"]) for s in got] == [(1.0, 5.0, "ok")] and none == []


# --- PR 35: the outside review's findings (docs/breaks-pr35.md says which of these failed on main) ---

def stops(act, *words_):
    """Whether act() stops with one of the errors the programs print as a plain ERROR line, naming these words."""
    try:
        act()
    except (bank.BankError, launch.LaunchError, index.IndexError_) as e:
        return all(w in str(e) for w in words_)
    return False


@check
def a_damaged_record_stops_everything_and_keeps_every_byte():
    """B1: _used_footage.json cut short, locked (a folder in its place) or of the wrong shape was read as empty, and the
    next save wrote that, unlocking every posted second. Reading it, adding a Short, marking one and listing what is
    locked now stop with its name and change nothing; posted_topics.json and _launch_runs.json the same; only a file that
    isn't there counts as empty"""
    good = json.dumps({"shorts": [{"name": "p", "status": "posted", "spans": [["rec_a", 1.0, 2.0]]}]})
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        used, topics, runs = tmp / footage_short.USED_FOOTAGE, tmp / "posted_topics.json", tmp / launch.RUNS_LOG
        acts = (lambda: footage_short.load_used(tmp), lambda: footage_short.save_used(tmp, "n", [["rec_a", 5.0, 6.0]], "rendered"),
                lambda: footage_short.set_status(tmp, "n", [["rec_a", 5.0, 6.0]], "posted"), lambda: bank.status_spans(tmp),
                lambda: launch.all_used_spans(tmp))
        empty = footage_short.load_used(tmp) == {"shorts": []} and launch.load_posted(topics, log=quiet) == []
        empty = empty and launch.load_runs(tmp) == {"runs": []} and stops(lambda: bank.add_topic({"name": "n"}, topics), "isn't there")
        for text in (good[:40], "", "[]", '{"shorts": {}}'):
            used.write_text(text, encoding="utf-8")
            out += [stops(act, footage_short.USED_FOOTAGE) for act in acts]
            out.append(used.read_text(encoding="utf-8") == text)
        for text in ('{"topics": [{', "[]", '{"topics": {}}', "{}"):
            topics.write_text(text, encoding="utf-8")
            out.append(stops(lambda: launch.load_posted(topics, log=quiet), "posted_topics.json"))
            out.append(stops(lambda: bank.add_topic({"name": "n", "rules": []}, topics), "posted_topics.json"))
            out.append(topics.read_text(encoding="utf-8") == text)
        runs.write_text('{"runs": [', encoding="utf-8")
        out.append(stops(lambda: launch.note_run(tmp, tmp / "x", [], "prepared"), launch.RUNS_LOG))
        out.append(runs.read_text(encoding="utf-8") == '{"runs": [')
        used.unlink()
        used.mkdir()                                      # what can't be opened at all
        out += [stops(act, footage_short.USED_FOOTAGE) for act in acts]
    return empty and all(out), out


@check
def a_topic_is_checked_before_the_list_is_replaced():
    """B2: add_topic put the new posted_topics.json in place and read it back afterwards, so a topic the picker can't read
    (a rule it doesn't know, a day that isn't one) stopped every later /launch. Now it is refused before anything is
    replaced: every byte stays, no temp file is left, and a good topic is still added"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, path)
        before = path.read_bytes()
        bad = [{"name": "a", "rules": [{"nope": ["x"]}]}, {"name": "b", "rules": "x"}, {"name": "c", "rules": [], "posted": "soon"}]
        refused = [stops(lambda t=t: bank.add_topic(t, path), t["name"]) for t in bad]
        same = path.read_bytes() == before and [p.name for p in Path(tmp).iterdir()] == ["posted_topics.json"]
        bank.add_topic({"name": "d", "type": "crash", "posted": "2026-11-24", "rules": [{"words": ["x"]}]}, path)
        added = launch.load_posted(path, log=quiet)[-1]["name"]
    return refused == [True] * 3 and same and added == "d", (refused, same)


@check
def posting_locks_the_footage_before_it_writes_the_topic():
    """B2: mark_posted wrote the topic first, so when locking the footage failed, the Short counted as posted and its
    footage stayed free. Now the footage is locked first: when that fails nothing is added to posted_topics.json, and when
    the topic can't be written the footage is locked already; run again, it finishes"""
    import stat
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        posted = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        m = next(x for x in build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))["moments"]
                 if x["main"] == "crash")
        kw = {"shorts_dir": shorts, "bank_dir": bdir, "posted_file": posted, "log": quiet, "on": "2026-11-24"}
        before, real = posted.read_bytes(), footage_short.set_status

        def broken(*a, **k):
            raise OSError("the disk is full")
        footage_short.set_status = broken
        try:
            bank.mark_posted(m["id"], "car into a wall", **kw)
            failed = False
        except (OSError, bank.BankError):
            failed = True
        finally:
            footage_short.set_status = real
        nothing = posted.read_bytes() == before and launch.all_used_spans(shorts) == []
        os.chmod(posted, stat.S_IREAD)                    # the topic can't be written now
        try:
            bank.mark_posted(m["id"], "car into a wall", **kw)
            refused = False
        except (OSError, bank.BankError):
            refused = True
        finally:
            os.chmod(posted, stat.S_IWRITE | stat.S_IREAD)
        locked = launch.all_used_spans(shorts) == [(m["video"], m["start_s"], m["end_s"])]
        untouched = posted.read_bytes() == before
        bank.mark_posted(m["id"], "car into a wall", **kw)
        done = launch.load_posted(posted, log=quiet)[-1]["name"] == "car into a wall"
        left = [p.name for p in Path(tmp).glob("posted_topics*")]
    return failed and nothing and refused and locked and untouched and done and left == ["posted_topics.json"], (
        failed, nothing, refused, locked, untouched, done, left)


def unsure_crash():
    """(recording, moment): mined as a crash; the peak's look ticks one and both lines say it, but nothing loud is heard."""
    rec = made_up(lines={300.0: ("Player's car crashes into a wall", "driving")}, loud={303.0: 1.2})
    m = labelled(rec, 301, [look(302, 306, "A car crashes into a wall", crash=True)])
    return rec, m


@check
def an_unsure_crash_is_no_crash_to_the_picker_or_the_words():
    """B3: a moment whose label is "unsure" kept the crash the safety answers saw at its peak: the evidence had a crash
    event, the quality gate a crash payoff (tier 3) and the words "crash" passed. Now an unsure label keeps no impact: no
    event, no payoff, the word refused; a sure crash is as it was"""
    rec, m = unsure_crash()
    sure = dict(m, label=dict(m["label"], kind="crash", sure=True))
    out = []
    for x in (m, sure):
        c = dict(x, bank_id=x["id"], id="M1", terms=dict(x["terms"]), verified={"crash": [[302.0, 306.0]], "police": [[302.0, 306.0]]})
        bank.keep_what_the_peak_shows(c)
        launch.verify_terms(rec, c)
        launch.story_gate(rec, c, "gta6", False)
        items = launch.evidence(rec, c["start_s"], c["end_s"], verified=c["verified"])
        out.append((m["label"]["kind"] == "unsure", "crash" in c["verified"], [e["value"] for e in items if e["kind"] == "event"],
                    c["point"]["action_payoff"], launch.payoff_strength(c)[0], launch.moment_type(c) == "crash",
                    bool(truth.word_problems("That crash was huge", items, False, "x")), "police" in c["verified"]))
    unsure_, sure_ = out
    return (unsure_[1:] == (False, [], [], unsure_[4], False, True, True) and unsure_[4] < 3
            and sure_[1:] == (True, ["crash"], ["crash"], 3, True, False, True)), out


@check
def an_unsure_impact_is_not_on_the_action_shelf():
    """B3: 9 of the 14 unsure moments on the real action shelf were impacts their own peak doesn't show (crash, explosion,
    fall). An unsure impact or shootout is a list item; a sure one, an unsure chase and loud action stay action clips"""
    _, m = unsure_crash()
    sure = dict(m, label=dict(m["label"], kind="crash", sure=True))
    chase = dict(m, main="chase", kinds=["chase"])
    loud = dict(m, main="loud", kinds=["loud"])
    both = dict(m, main="explosion", kinds=["explosion", "loud"])
    shelves = [bank.shelf_of(dict(x, questions=[])) for x in (m, sure, chase, loud, both, dict(m, main="fall", kinds=["fall"]),
                                                              dict(m, main="shooting", kinds=["shooting"]))]
    return shelves == ["list", "action", "action", "action", "list", "list", "list"], shelves


GUN_LINE = "Player aims gun, shooting at a man near a bridge"


@check
def gun_words_need_shooting_the_frames_show():
    """B4: launch.EVENTS has no shooting, so a line like "Player aims gun, shooting at a man" let a script say "shoot", "gun"
    and "shootout" though the vision check saw no shooting. Now those words need shooting seen in the frames; a line that
    only names a gun marks it not seen; where shooting is seen they are fine; without the vision check nothing changes"""
    rec = made_up(lines={300.0: (GUN_LINE, "on_foot")}, segs=[seg(0, 600, "on_foot")])
    unseen = launch.evidence(rec, 295.0, 310.0, verified={})
    seen = launch.evidence(rec, 295.0, 310.0, verified={"shooting": [[301.0, 305.0]]})
    plain = launch.evidence(rec, 295.0, 310.0)
    said = ("Watch the shootout", "You shoot first", "A gun comes out", "They start firing")
    blocked = [bool(truth.word_problems(s, unseen, False, "x")) for s in said]
    free = [bool(truth.word_problems(s, e, False, "x")) for s in said[:3] for e in (seen, plain)]
    marked = [e.get("not_seen") for e in unseen if e["kind"] == "seen" and "gun" in e["value"]]
    return all(blocked) and not any(free) and marked == [["shootout"]], (blocked, free, marked)


@check
def words_nobody_verified_name_no_topic():
    """B4: what a moment repeats, and the questions it answers, were read from lines the frames didn't confirm. A line that
    names a crash, jump, explosion, shooting or police the safety answers (or, in the bank, the moment's own label) didn't
    see is left out; the same line confirmed counts"""
    rec = made_up(lines={300.0: ("Player's car crashes into a wall near an overpass", "driving"),
                         306.0: ("Player drives past a beach", "driving")}, loud={303.0: 1.2})
    base = {"start_s": 296.0, "end_s": 314.0, "video": rec["stem"]}
    texts = [launch.moment_text(rec, dict(base, **x)) for x in (
        {"verified": {}}, {"verified": {"crash": [[301.0, 305.0]]}}, {"label": {"kind": "unsure", "sure": False}},
        {"label": {"kind": "crash", "sure": True}}, {})]
    qs = [{"id": "f1-sports-car", "kind": "experiment", "question": "x", "rows": [(rec["stem"], 290.0, 320.0)]},
          {"id": "f1-night-rain-drive", "kind": "experiment", "question": "x", "rows": [(rec["stem"], 290.0, 320.0)]}]
    rec2, m = unsure_crash()
    rec2["sheets"][51]["notable"] = "Car crashes in the rain at night"
    ids = [[q["id"] for q in bank.answers_question(x, qs, rec2)] for x in (
        m, dict(m, label=dict(m["label"], kind="crash", sure=True)),
        dict(m, kinds=["crash", "star rise"], label={"kind": "star rise", "sure": True}))]   # (the rain is only in the crash's line)
    cop = made_up(lines={300.0: ("Police chase the player", "driving"), 306.0: ("Player drives past a beach", "driving")})
    topics = []
    for seen in ({}, {"police": [[300.0, 306.0]]}):
        asked = []
        launch.story_gate(cop, {"start_s": 296.0, "end_s": 326.0, "span": [0.0, 600.0], "terms": {}, "video": cop["stem"],
                                "verified": seen}, "gta6", False, lambda t, labels, words: asked.append(t[0]))
        topics.append(asked)
    return (["overpass" in t for t in texts] == [False, True, False, True, True] and all("beach" in t for t in texts)
            and [sorted(x) for x in ids] == [[], ["f1-night-rain-drive", "f1-sports-car"], []]
            and topics == [["the beach"], ["the beach", "police chases"]]), (texts, ids, topics)


@check
def footage_that_overlaps_posted_or_rejected_is_never_offered():
    """B8: a moment 27 % inside a rejected span, or with a third of a second of posted footage in its middle, was "new" and
    was offered (its neighbours are only trimmed at the edges), so it failed late, at the render. Now any overlap of more
    than a frame or two keeps it out; footage next to it still only shortens its stretch; a status on the page is as before"""
    rec, m = unsure_crash()
    m = dict(m, label=dict(m["label"], kind="crash", sure=True), shelf="action", id="x", status="new")
    a, b = m["start_s"], m["end_s"]
    def offered(**spans):
        full = {"posted": [], "rendered": [], "rejected": [], **spans}
        got = bank.candidates([m], {rec["stem"]: rec}, {k: [(rec["stem"], *s, "n") for s in v] for k, v in full.items()})
        return got[0]["span"] if got else None
    return (offered() == [0.0, 600.0] and offered(rejected=[(a + 4, a + 7)]) is None and offered(posted=[(a + 5, a + 5.3)]) is None
            and offered(posted=[(a - 10, a + 0.4)]) is None and offered(rejected=[(b - 0.4, b + 9)]) is None
            and offered(posted=[(a - 10, a)], rejected=[(b, b + 5)]) == [round(a, 2), round(b, 2)]
            and offered(rendered=[(a, b)]) == [0.0, 600.0]
            and bank.status_of(m, {"posted": [], "rendered": [], "rejected": [(rec["stem"], a + 4, a + 7, "n")]})[0] == "new")


@check
def a_proof_short_keeps_its_topic_as_its_type():
    """B9: verify_terms rewrote a topic candidate's category ("topic: heat-icons") from its points, so "no Short of the same
    type as one of the last 2 posted" never saw a heat-icons Short after a heat-icons Short. The category stays; the picker
    takes the other type; a proof moment marked posted is written down as its topic"""
    rec = made_up()
    m = {"id": "A", "video": rec["stem"], "path": rec["path"], "start_s": 100.0, "end_s": 130.0, "span": [0.0, 600.0],
         "session_s": 115.0, "score": 9.0, "terms": {"star_rise": 4.0, "police": 0.5, "topic": 1.5, "hud6": 1.0},
         "category": "topic: heat-icons", "topic": {"id": "heat-icons", "why": "x", "at_s": 115.0, "facts": []},
         "verified": {"police": [[100.0, 130.0]]}}
    other = dict(m, id="B", category="star rise", score=2.0, terms={"star_rise": 2.5, "police": 0.5}, start_s=400.0, end_s=420.0,
                 verified={"police": [[400.0, 420.0]]})
    other.pop("topic")
    for x in (m, other):
        launch.verify_terms(rec, x)
    posted = [{"name": "cops forget you", "type": "heat-icons", "posted": "2026-11-23", "rules": [{"words": ["zzz"]}]}]
    stars = [{"name": "stars", "type": "star rise", "posted": "2026-11-23", "rules": [{"words": ["zzz"]}]}]
    picks = [launch.pick_varied([dict(m, score=9.0), dict(other)], 1, p, lambda x: "", quiet)[0]["id"] for p in ([], posted, stars)]
    wanted = launch.moment_type({"topic": {"id": "wanted-system"}, "terms": {"star_rise": 4.0}, "category": "topic: wanted-system"})
    bank_m = {"label": {"kind": "star rise", "sure": True}, "kinds": ["heat icons", "star rise"], "shelf": "proof", "questions": [],
              "category": "star rise", "terms": {"star_rise": 4.0}}
    return (m["category"] == "topic: heat-icons" and launch.moment_type(m) == "heat-icons" and other["category"] == "star rise"
            and picks == ["A", "B", "A"] and wanted == "star rise" and bank.type_of_moment(bank_m) == "heat-icons"
            and bank.type_of_moment(dict(bank_m, shelf="action")) == "star rise"), (m["category"], picks)


@check
def rejecting_a_moment_keeps_every_earlier_rejection():
    """B10: mark_rejected threw out an earlier rejection that had the same id, though it was another recording's or, after a
    rebuild, another moment's: that footage was offered again. Both stay; the same moment rejected twice is one entry"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        m = next(x for x in b["moments"] if x["main"] == "crash")
        old = [{"id": m["id"], "spans": [["rec_other", 10.0, 20.0]], "on": "2026-11-20", "label": "crash"},
               {"id": m["id"], "spans": [[m["video"], 500.0, 510.0]], "on": "2026-11-21", "label": "crash"}]
        (shorts / footage_short.USED_FOOTAGE).write_text(json.dumps({"shorts": [], "rejected": old}), encoding="utf-8")
        for why in ("dull", "still dull"):
            bank.mark_rejected(m["id"], why, shorts, bdir, quiet)
        rows = footage_short.load_used(shorts)["rejected"]
        locked = launch.all_used_spans(shorts)
    return (rows[:2] == old and len(rows) == 3 and rows[2]["why"] == "still dull" and ("rec_other", 10.0, 20.0) in locked
            and (m["video"], m["start_s"], m["end_s"]) in locked), rows


@check
def ids_are_unique_and_stay_with_their_moment_on_a_rebuild():
    """B10: an id is the second a moment starts, so a rebuild whose moment starts a little earlier gave it another id (its
    rendered Short was lost to it), a new moment could take an old one's id, and two recordings of the same second shared
    theirs. Rebuilt, a moment keeps the id of the old one on its seconds; every id in the bank is one of a kind"""
    stems = ("GTA_20261119120000", "PS5_20261119120000")
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {s: crash_at(102, 300) for s in stems}, used={"shorts": []})
        ai = StandIn("Player's car crashes into a wall", only=CRASHES, crash=True)
        first = build(lib, shorts, bdir, ai)
        ids = [m["id"] for m in first["moments"]]
        m = next(x for x in first["moments"] if x["main"] == "crash" and x["video"] == stems[0] and x["start_s"] > 200)
        other = next(x for x in first["moments"] if x["main"] == "crash" and x["video"] == stems[0] and x["start_s"] < 200)
        # the last build saw it start 1.4 s earlier, under another id; the other crash's id was a moment's that is gone
        saved = bank.read_bank(bdir)
        for x in saved["moments"]:
            if x["id"] == m["id"]:
                x.update(id="1119-120000-was", start_s=x["start_s"] - 1.4)
            elif x["id"] == other["id"]:
                x.update(family="gone", start_s=550.0, end_s=560.0)
        index.write_json(bdir / bank.BANK_FILE, saved)
        second = build(lib, shorts, bdir, ai)
        now, new = (next(x for x in second["moments"] if x["video"] == stems[0] and x["start_s"] == y["start_s"] and x["main"] == "crash")
                    for y in (m, other))
        ids2 = [x["id"] for x in second["moments"]]
        third = build(lib, shorts, bdir, ai)
    return (len(set(ids)) == len(ids) and len(set(ids2)) == len(ids2) and now["id"] == "1119-120000-was" and m["id"] not in ids2
            and new["id"].startswith(other["id"]) and other["id"] not in ids2
            and [x["id"] for x in third["moments"]] == ids2), (now["id"], new["id"], m["id"] in ids2)


@check
def a_rendered_short_belongs_to_the_moment_it_shows():
    """B10: a Short's bank_id was trusted on its own, so after a rebuild that gave the id to another moment, marking that
    moment posted locked the wrong footage. A Short counts for a moment only when it shows some of its seconds"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        m = next(x for x in build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))["moments"]
                 if x["main"] == "crash")
        for run, span in (("launch-a", [["GTA_20261119120000", 20.0, 35.0]]), ("launch-b", [["GTA_20261119120000", 296.0, 312.0]])):
            (shorts / run).mkdir()
            (shorts / run / "render.json").write_text(json.dumps({"shorts": [
                {"short": 1, "status": "READY", "bank_id": m["id"], "folder": str(shorts / run / "1-x"), "title": "x", "shown": span}]}),
                encoding="utf-8")
        got = [name for name, _, _ in bank.shorts_of(shorts, m)]
    return got == ["1-x@launch-b"], got


@check
def a_crash_nobody_measured_the_sound_of_is_unsure():
    """B11: with no loudness (an empty list, or all zeros: clip.py never ran on it) the loudness check was skipped, so a tick
    and a line were a sure crash. Not measured is not heard: unsure, and it says so; an explosion the same"""
    say = [look(302.0, 306.0, "A car crashes on highway, then an explosion.", crash=True, explosion=True)]
    out = []
    for loud in ([], [0.0] * 1200):
        rec = made_up(lines={300.0: ("Red car crashes, then an explosion", "driving")}, loud={303.0: 3.0})
        m = one(rec, 301)
        rec["raw"]["loud"] = list(loud)
        out.append(bank.label_of(m, rec, say))
    rec = made_up(lines={300.0: ("Red car crashes, then an explosion", "driving")}, loud={303.0: 3.0})
    heard = bank.label_of(one(rec, 301), rec, say)
    return (all(x["kind"] == "unsure" and "sound" in x["why"] and "measured" in x["why"] for x in out)
            and heard["kind"] == "crash" and heard["sure"]), [(x["kind"], x["why"]) for x in out + [heard]]


@check
def a_quiet_crash_does_not_hide_what_else_the_peak_shows():
    """B11: a crash nothing loud is heard of was "unsure" at once, before the jump, the fall, the shooting or the HUD change
    at the same peak was looked at. Those are the label where they hold; with nothing else there it stays unsure, with why"""
    def label(note, line, counts=None, **yes):
        rec = made_up(lines={300.0: (line, "driving")}, loud={303.0: 1.2}, counts=counts)
        return bank.label_of(one(rec, 301), rec, [look(302.0, 306.0, note, crash=True, **yes)])
    quiet_ = label("A car crashes", "Player's car crashes")
    jump = label("A car crashes after a jump off a ramp", "Car jumps off a ramp and crashes", stunt=True)
    fall = label("A man falls as a car crashes", "A car crashes and a man falls")
    shots = label("A car crashes, man shooting", "Car crashes while shooting", shooting=True)
    stars = label("A car crashes", "Player's car crashes", counts=[0] * 606 + [2] * 60 + [0] * 534)
    kinds = [x["kind"] for x in (quiet_, jump, fall, shots, stars)]
    return (kinds == ["unsure", "stunt", "fall", "shooting", "star rise"] and "loud" in quiet_["why"]
            and all(x["sure"] for x in (jump, fall, shots, stars))), kinds


@check
def a_crash_that_is_only_ticked_names_nothing_else():
    """B11: a crash the look ticks but no line says fell through to softer labels: "someone reacts", "police chase", "first
    look" or "driving", sure. It is unsure: nobody knows what that peak shows; a HUD change there is still the HUD's"""
    def label(line, note, t=301, segs=None, counts=None, kinds=None, main=None):
        rec = made_up(lines={300.0: (line, "driving")}, loud={303.0: 2.5}, segs=segs, counts=counts)
        ms = bank.mine_all(rec)[0]
        m = next(x for x in ms if x["start_s"] <= 303 <= x["end_s"] and (kinds is None or x["family"] in kinds))
        m["peak_s"] = 303.0
        return bank.label_of(m, rec, [look(302.0, 306.0, note, crash=True)])
    reaction = label("A man argues with the player", "A man argues with the player", kinds=("reaction",))
    chase = label("Player drives fast", "Player drives fast in traffic", segs=[seg(0, 290, "driving"), seg(290, 320, "chase", stars=2),
                                                                                seg(320, 600, "driving")], counts=[2] * 1200)
    calm = label("Player drives down a street", "Player drives a car down a street", kinds=("calm",))
    hud = label("Player drives", "Player drives a car", counts=[0] * 606 + [2] * 60 + [0] * 534)
    return ([x["kind"] for x in (reaction, chase, calm)] == ["unsure"] * 3 and all("ticks a crash" in x["why"] for x in (reaction, chase, calm))
            and hud["kind"] == "star rise"), [x["kind"] for x in (reaction, chase, calm, hud)]


@check
def an_empty_build_never_replaces_a_full_bank():
    """B12: with every recording of the library gone (a drive not plugged in), prepare built a bank of nothing and wrote it
    over the real one. It stops with a plain error and content_bank.json and bank.html keep every byte; a first, empty bank
    may be written"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        before = [(bdir / f).read_bytes() for f in (bank.BANK_FILE, bank.PAGE_FILE)]
        (tmp / "GTA_20261119120000.webm").unlink()
        inp = tmp / "input"
        inp.mkdir()
        keep, launch.POSTED_FILE = launch.POSTED_FILE, tmp / "none.json"
        try:
            stopped = stops(lambda: launch.prepare("gta6", day="2026-11-24", bank_dir=bdir, input_dir=inp, shorts_dir=shorts,
                                                   library_dir=lib, log=quiet, check=False, sheets=False, safety=None,
                                                   posted_file=tmp / "none.json"), "moments")
        finally:
            launch.POSTED_FILE = keep
        same = [(bdir / f).read_bytes() for f in (bank.BANK_FILE, bank.PAGE_FILE)] == before
        fresh = bank.build(lib, shorts, tmp / "new", None, {"topics": []}, hud6=lambda *a, **k: [], log=quiet)
    return stopped and same and fresh["moments"] == [], (stopped, same)


# --- One Short that locks too much (Nov 26: a hand-made [0.0, 400.0] entry locked 35+ moments of _014828) ---

def long_lock_record():
    """Six entries: three lock more than 45 s, three don't (overlaps count once; 45 s is not more; rendered is free)."""
    return {"shorts": [
        {"name": "big", "spans": [["A", 0.0, 400.0]], "status": "posted"},
        {"name": "overlapping", "spans": [["A", 500.0, 530.0], ["A", 510.0, 540.0]], "status": "posted"},
        {"name": "two recordings", "spans": [["A", 600.0, 625.0], ["B", 0.0, 25.0]], "status": "posted"},
        {"name": "rendered only", "spans": [["A", 0.0, 100.0]], "status": "rendered"},
        {"name": "no status", "spans": [["C", 0.0, 46.0]]},
        {"name": "exactly 45", "spans": [["D", 0.0, 20.0], ["D", 30.0, 55.0]], "status": "posted"}]}


@check
def a_short_that_locks_more_than_45_s_is_named():
    """footage_short.long_locks: the entries whose locked seconds, overlaps counted once and every recording added up,
    are more than 45 s (a Short is 15-39 s): [0, 400] (400 s), 25 s of two recordings (50 s) and an old entry with no
    status (locked, 46 s). Not: two overlapping spans (40 s, though they add up to 60), exactly 45 s, or 100 s that were
    only rendered (free)"""
    got = footage_short.long_locks(long_lock_record())
    return got == [("big", 400.0), ("two recordings", 50.0), ("no status", 46.0)], got


@check
def building_the_bank_or_posting_warns_about_a_long_lock():
    """the warning is printed where the owner sees it: bank.build, bank.py page and bank.py posted (mark_posted) each say
    WARNING with the entry's name and its seconds; with no long lock they say nothing about it"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used=long_lock_record())
        posted = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        said = []
        b = bank.build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True), {"topics": []},
                       hud6=lambda *a, **k: [], log=said.append)
        built = [s for s in said if s.startswith("WARNING") and "45 s" in s]
        said.clear()
        m = next(x for x in b["moments"] if x["main"] == "crash")
        bank.mark_posted(m["id"], "car into a wall", shorts_dir=shorts, bank_dir=bdir, posted_file=posted, log=said.append,
                         on="2026-11-24")
        on_post = [s for s in said if s.startswith("WARNING") and "45 s" in s]
        said.clear()
        bank.page_command(bdir, shorts, log=said.append)
        on_page = [s for s in said if s.startswith("WARNING") and "45 s" in s]
        index.write_json(shorts / footage_short.USED_FOOTAGE, {"shorts": [long_lock_record()["shorts"][1]]})
        said.clear()
        bank.page_command(bdir, shorts, log=said.append)
        none = [s for s in said if "WARNING" in s]
    names = all(len(w) == 3 and "'big'" in w[0] and "400" in w[0] and "'two recordings'" in w[1] and "'no status'" in w[2]
                for w in (built, on_post, on_page))
    return names and none == [], (built, on_post, on_page, none)


# --- 10. Payoffs that are neither an impact nor the HUD (the owner, Nov 25): an animal attack, an aircraft taken ---
# The lines and the notes are the vision model's own, word for word, from _143644 (the gator) and _135610 (the airport).

GATOR_LINES = {72.0: ("Player aims rifle at deer near water with crocodile nearby", "shootout", "none"),
               78.0: ("Player aims gun at alligator, then gets attacked and falls", "shootout", "none"),
               84.0: ("Player survives crocodile attack, then walks away with gun drawn.", "on_foot", "none"),
               90.0: ("Player aims gun at gator, then walks away on dirt path", "shootout", "none"),
               96.0: ("Player runs past alligator, then steps on it, then walks away.", "on_foot", "none"),
               102.0: ("Player walks past alligator, then runs down dirt path.", "on_foot", "none")}
GATOR_SEGS = [(0, 72, "on_foot"), (72, 84, "shootout"), (84, 90, "on_foot"), (90, 96, "shootout"), (96, 600, "on_foot")]
FIGHT = look(81.0, 85.0, "Player fights alligator on dirt path.", blood_or_gore=True)
GATOR_LOOKS = [look(69.0, 73.0, "Player walks through grassy area near water."),
               look(73.0, 77.0, "Player approaches alligator in grassy area."),
               look(77.0, 81.0, "Player aims gun at alligator in grassy wetland area.", shooting=True),
               look(78.0, 82.0, "Player shoots crocodile in grassy wetland area.", shooting=True), FIGHT,
               look(85.0, 89.0, "Player encounters alligator on dirt path.", blood_or_gore=True),
               look(89.0, 93.0, "Player aims gun at gator in swampy environment.", shooting=True),
               look(93.0, 97.0, "Player walks through swampy area with alligator."),
               look(97.0, 101.0, "Player interacts with alligator in grassy outdoor area."),
               look(101.0, 105.0, "Player walks near water with alligator.")]
NO_FIGHT = [s for s in GATOR_LOOKS if s is not FIGHT] + [look(81.0, 85.0, "Player encounters alligator on dirt path.")]
JET_LINES = {702.0: ("Player drives a black SUV on airport tarmac at dusk.", "driving", "car"),
             708.0: ("Black SUV drives on airport tarmac near planes at dusk.", "driving", "car"),
             714.0: ("Player approaches airplane, opens door, walks up stairs", "on_foot", "none"),
             720.0: ("Player approaches plane, then views airport from above.", "on_foot", "none"),
             726.0: ("Plane flying low over airport at sunset with altitude warning.", "flying", "plane"),
             732.0: ("Player flies low over airport with aircraft on ground.", "flying", "plane"),
             738.0: ("Plane damaged on tarmac, player running near bus", "on_foot", "none"),
             780.0: ("Man runs near airplane and truck on airport tarmac.", "on_foot", "none"),
             786.0: ("Player climbs stairs to a pink airplane at airport.", "on_foot", "plane"),
             792.0: ("Player walks through airport terminal with no visible threats or action.", "on_foot", "none")}
JET_SEGS = [(0, 20, "driving"), (20, 30, "shootout"), (30, 645, "driving"), (645, 714, "chase"), (714, 726, "on_foot"), (726, 738, "chase"), (738, 840, "on_foot")]
IN_JET = look(730.5, 734.5, "Player flies low over airport with aircraft on ground.", subtitles=True)
JET_LOOKS = [look(722.5, 726.5, "Airport scene with planes and sunset lighting."),
             look(726.5, 730.5, "Airplane flying low over airport runway at dusk.", subtitles=True),
             look(726.5, 728.5, "Airplane on runway with HUD and text overlay.", every=0.5, subtitles=True), IN_JET,
             look(734.5, 738.5, "Airplane flying low over airport at dusk with HUD elements."),
             look(738.5, 742.5, "Airplane on tarmac at dusk with HUD elements."),
             look(781.0, 785.0, "Player runs near airplane at airport tarmac."),
             look(785.0, 789.0, "Player runs toward airplane on tarmac at airport."),
             look(789.0, 793.0, "Player approaches airplane at airport terminal."),
             look(793.0, 797.0, "Player runs through airport terminal area.")]
NOT_IN_JET = [s for s in JET_LOOKS if s is not IN_JET]


def gator(lines=None, stem="Grand Theft Auto VI_20261119143644"):
    """The gator attack as the index has it, its loudest second the gunshot (79.0 s) before the bite."""
    return made_up(stem, 600.0, GATOR_LINES if lines is None else lines, [seg(*s) for s in GATOR_SEGS], loud={79.0: 3.0})


def jet(lines=None, stem="Grand Theft Auto VI_20261119135610"):
    """The airliner as the index has it: 3 stars, the heat icons change as he gets in, the 4th star at 727."""
    counts = [0] * 1290 + [3] * 164 + [4] * 226
    return made_up(stem, 840.0, JET_LINES if lines is None else lines, [seg(*s) for s in JET_SEGS], counts, loud={727.0: 3.0},
                   hud6=[{"kind": "heat", "at_s": 721.5, "before": 2, "after": 3}])


def save_looks(cache, stem, looks):
    """Saved answers of the safety question, as vlm keeps them."""
    d = Path(cache) / stem
    d.mkdir(parents=True, exist_ok=True)
    for k, s in enumerate(looks):
        (d / f"{stem}_{s['from_s']:.1f}_{k}.json").write_text(json.dumps(
            {"fields": {"from_ms": round(s["from_s"] * 1000), "to_ms": round(s["to_s"] * 1000), "every_s": s["every_s"],
                        "prompt_version": safety.PROMPT_VERSION}, "record": {"answer": s["answer"]}}), encoding="utf-8")


def made(rec, looks, checker=None):
    """(every moment of one recording with these saved looks, model calls)."""
    with tempfile.TemporaryDirectory() as tmp:
        save_looks(tmp, rec["stem"], looks)
        ms, _, _, calls = bank.make_moments({rec["stem"]: rec}, checker, tmp, tmp, {"topics": []}, quiet)
    return ms, calls


def held(ms, t):
    """The moment of the big kinds that holds second t."""
    return next(m for m in ms if m["family"] == "main" and m["start_s"] <= t <= m["end_s"])


def new_payoffs(ms):
    """{(kind, the moment's first second)} of every moment with one of the new payoffs."""
    return {(e["kind"], int(m["start_s"])) for m in ms for e in m.get("payoff_events", [])}


@check
def an_animal_attack_two_checks_see_meets_the_payoff_bar():
    """the gator: the index's line says it attacks ("gets attacked and falls", an alligator in it) and the safety question's
    note on the same seconds sees them fight: payoff 2/3, type and category "animal attack", on the action shelf, both lines
    kept as the proof. Its label (the shot at its loudest second), its peak and its seconds stay as they were"""
    ms, calls = made(gator(), GATOR_LOOKS)
    m, old = held(ms, 80), held(made(gator(), NO_FIGHT)[0], 80)
    proof = " | ".join(c["text"] for e in m["payoff_events"] for c in e["checks"])
    same = all(m[k] == old[k] for k in ("id", "start_s", "end_s", "peak_s", "kinds", "main", "label"))
    return (calls == 0 and same and m["label"]["kind"] == "shooting" and m["label"]["sure"] and m["peak_s"] == 79.0
            and m["payoff"]["tier"] == 2 and "animal attack" in m["payoff"]["why"] and m["category"] == "animal attack"
            and launch.moment_type(m) == "animal attack" and m["shelf"] == "action" and "gets attacked" in proof
            and "fights alligator" in proof and old["payoff"]["tier"] == 1 and "payoff_events" not in old), (m["payoff"], proof)


@check
def one_check_alone_is_no_animal_attack():
    """below the bar and no event where only the index says it, only the note says it, nobody looked, the two are of different
    seconds or different animals, both only see a fight (he may be hunting it), or the same check says it twice"""
    def tier(lines=None, looks=()):
        m = held(made(gator(lines), looks)[0], 80)
        return m["payoff"]["tier"], "payoff_events" in m
    calm = {**GATOR_LINES, 78.0: ("Player aims gun at alligator near water", "shootout", "none"),
            84.0: ("Player walks away with gun drawn.", "on_foot", "none")}
    fights = {**calm, 78.0: ("Player fights alligator on dirt path", "shootout", "none")}
    cases = {"index only": tier(looks=NO_FIGHT), "nobody looked": tier(), "note only": tier(calm, GATOR_LOOKS),
             "other seconds": tier(looks=NO_FIGHT + [look(120.0, 124.0, "Player fights alligator on dirt path.")]),
             "other animal": tier(looks=NO_FIGHT + [look(81.0, 85.0, "Player fights dog on dirt path.")]),
             "a fight twice": tier(fights, GATOR_LOOKS),
             "the same check twice": tier(calm, NO_FIGHT + [look(81.0, 85.0, "Alligator attacks the player."), FIGHT])}
    return all(n < launch.PAYOFF_BAR and not event for n, event in cases.values()), cases


@check
def an_animal_on_screen_is_no_attack():
    """the index's own lines with an animal and no attack (walks past, aims at it, shoots it, a dog on the beach, sharks and a
    spear gun, a snake in a tank, a quoted line of dialogue, a denial, a man who attacks), and the player attacking the
    animal, are no attack; the real attack lines are. And in the bank: a gator he only walks past, aims at and shoots, with a
    look that sees them fight, is no payoff"""
    import payoffs
    no = ["Player aims rifle at deer near water with crocodile nearby", "Player aims gun at gator, then walks away on dirt path",
          "Player runs past alligator, then steps on it, then walks away.", "Player walks past alligator, then runs down dirt path.",
          "Player aims gun at gators near dock with American flag.", "Player shoots crocodile in grassy wetland area.",
          "Diver defends bachelor party from sharks with spear gun", "Diver aims spear gun at shark underwater",
          "Player interacts with dog on beach near ambulance.", "Player explores house, sees snake in tank, then meets woman.",
          "Group on boat, dialogue about sharks and eels", "Diver swims near boat, text: 'I was attacked by a shark back there.'",
          "Protesters block truck with lock, demanding animal rights.", "Player attacks alligator with a knife",
          "Player walks past a gator, no attack", "Player with dog gets attacked by a man", "A man attacks the player near a dog",
          "Player near alligator attacks a man", "Player hiding in tall grass near a pig and red vehicle.",
          "Diver encounters jellyfish underwater in coral reef environment", "Player on jet ski in ocean with police pursuit",
          "Player gets attacked and falls", "Player bites into a hot dog, then falls", "Player is never attacked by the gator",
          "Group on boat, dialogue about a shark attack", "Diver near boat, subtitles read attacked by a shark"]
    yes = ["Player aims gun at alligator, then gets attacked and falls", "Player survives crocodile attack, then walks away with gun drawn.",
           "Player falls in grass after being attacked by a wild boar.", "Alligator lunges and bites the player", "A shark bites the diver"]
    wrong = [x for x in no if payoffs.attack_in(x)[0]] + [x for x in yes if not payoffs.attack_in(x)[0]]
    calm = {**GATOR_LINES, 78.0: ("Player shoots crocodile in grassy wetland area.", "shootout", "none"),
            84.0: ("Player walks past alligator, then runs down dirt path.", "on_foot", "none")}
    ms, _ = made(gator(calm), GATOR_LOOKS)
    return not wrong and not new_payoffs(ms) and not any(m["category"] == "animal attack" for m in ms), wrong


@check
def taking_an_aircraft_two_checks_see_meets_the_payoff_bar():
    """the airliner: the index goes from on foot at the plane (it opens the door, walks up the stairs) to flying it, and the
    safety question's note there says the player is in control ("Player flies ..."): payoff 2/3, type and category "aircraft
    taken", on the action shelf (its payoff is the plane, not the star), also where it answers a question on screen or nothing else was
    mined there, 10 s or more. The star rise is still its label; a moment that starts after he is in it doesn't get it"""
    import payoffs
    ms, calls = made(jet(), JET_LOOKS)
    m, old = held(ms, 727), held(made(jet(), NOT_IN_JET)[0], 727)
    proof = " | ".join(c["text"] for e in m["payoff_events"] for c in e["checks"])
    late = dict(m, start_s=725.5, end_s=732.5)
    asks = [{"id": "wanted-system", "kind": "topic", "question": "x"}]       # it answers a question on screen, like the real one
    shelves = [bank.shelf_of(x) for x in (dict(m, questions=asks), dict(old, questions=asks), dict(m, family="calm", main="calm"),
                                          dict(m, end_s=m["start_s"] + 9.0))]
    return (calls == 0 and m["payoff"]["tier"] == 2 and "aircraft" in m["payoff"]["why"] and m["category"] == "aircraft taken"
            and launch.moment_type(m) == "aircraft taken" and m["shelf"] == "action" and m["label"]["kind"] == "star rise"
            and all(m[k] == old[k] for k in ("id", "start_s", "end_s", "peak_s", "label")) and old["payoff"]["tier"] == 1
            and "opens door" in proof and "Player flies" in proof and "payoff_events" not in old
            and shelves == ["action", "proof", "action", "list"] and not any(payoffs.holds(late, e) for e in m["payoff_events"])
            and new_payoffs(ms) == {("aircraft taken", int(m["start_s"]))}), (m["payoff"], m["category"], proof, new_payoffs(ms))


@check
def near_a_plane_is_not_taking_it():
    """the pink jet (_135610, 13:02-13:13: he climbs its stairs, stands at its door and walks away) has no payoff, though the index
    says vehicle "plane" for one sheet: he is on foot there and never flies; not even where a note says he does. A plane flying
    over while he runs or drives past one is none either (the note must see the PLAYER in it), nor an index that shows him in it
    with no look that does, nor a look 30 s away"""
    lines = {t: v for t, v in JET_LINES.items() if t < 714 or t >= 738}
    pink, _ = made(jet(lines), JET_LOOKS + [look(786.0, 790.0, "Player flies a pink airplane.")])
    over = {**JET_LINES, 714.0: ("Player runs near airplane and truck on airport tarmac.", "on_foot", "none"),
            720.0: ("Man runs near airplane and truck on airport tarmac.", "on_foot", "none"),
            726.0: ("Plane flying low over airport at sunset with altitude warning.", "on_foot", "none"),
            732.0: ("Van drives on airport tarmac at dusk with helicopter overhead.", "driving", "van")}
    passing, _ = made(jet(over), JET_LOOKS)
    driving = {**JET_LINES, 714.0: ("Player drives van near airport at night with planes visible.", "driving", "van"),
               720.0: ("Black SUV drives on airport tarmac near planes at dusk.", "driving", "car")}
    drove, _ = made(jet(driving), JET_LOOKS)
    alone, _ = made(jet(), NOT_IN_JET)
    far, _ = made(jet(), NOT_IN_JET + [look(768.0, 772.0, IN_JET["answer"]["note"])])
    # the pink jet again, walked up to first: vehicle "plane" on foot is not in it; an SUV that drives up to a plane is not on foot
    door = {**lines, 780.0: ("Player approaches pink airplane at airport.", "on_foot", "none")}
    stairs, _ = made(jet(door), JET_LOOKS + [look(786.0, 790.0, "Player flies a pink airplane.")])
    parks = {**JET_LINES, 714.0: ("Player's SUV approaches a parked airplane", "driving", "car"),
             720.0: ("Black SUV approaches plane on airport tarmac", "driving", "car")}
    parked, _ = made(jet(parks), JET_LOOKS)
    got = [new_payoffs(x) for x in (pink, passing, drove, alone, far, stairs, parked)]
    return got == [set()] * 7, got


@check
def already_flying_is_not_taking_an_aircraft():
    """a biplane (_165142) already in the air as the recording starts, and again after the map screen, is nothing taken; nor is
    getting out of one, nor a jet ski, nor a plane he walks up to a minute before the index sees one fly"""
    air = ("Blue biplane flies over hills at dusk with minimal light.", "flying", "plane")
    lines = {float(t): air for t in range(0, 126, 6)} | {126.0: ("Player views map with multiple counties.", "menu_map", "none"),
                                                         132.0: ("Player views map of towns near a plane.", "menu_map", "none")}
    lines |= {float(t): ("Player flies blue biplane over hills and coastal towns at dusk.", "flying", "plane") for t in range(138, 300, 6)}
    lines |= {300.0: ("Player exits biplane and walks on a dirt field", "on_foot", "none"),
              306.0: ("Player approaches jet ski on the beach", "on_foot", "none"), 312.0: ("Player rides jet ski", "boat", "boat"),
              400.0 - 4: ("Player approaches plane on a dirt field", "on_foot", "none")}
    lines |= {float(t): ("Player walks on a dirt field", "on_foot", "none") for t in range(402, 462, 6)} | {462.0: air, 468.0: air}
    segs = [seg(0, 126, "flying"), seg(126, 138, "menu_map", never=True), seg(138, 300, "flying"), seg(300, 600, "on_foot")]
    rec = made_up("Grand Theft Auto VI_20261119165142", 600.0, lines, segs, loud={60.0: 3.0, 150.0: 3.0, 465.0: 3.0})
    ms, _ = made(rec, [look(float(t), t + 4.0, "Player flies biplane over hills at dusk with city lights below.") for t in range(0, 600, 4)])
    return len(ms) > 3 and not new_payoffs(ms), new_payoffs(ms)


@check
def the_new_payoffs_go_all_the_way_to_a_pick():
    """bank -> candidates -> safety and labels -> the quality gate -> pick -> type: the gator is an ACTION clip whose payoff is "animal
    attack" (the gate said "no clear point" and dropped it), the jet is picked too, each with its event in its evidence; with one
    check gone neither is picked: the gate drops the gator and the bar keeps the jet out"""
    def night(gator_looks, jet_looks):
        recs = {r["stem"]: r for r in (jet(), gator())}
        looks = {jet()["stem"]: jet_looks, gator()["stem"]: gator_looks}
        with tempfile.TemporaryDirectory() as tmp:
            for stem, x in looks.items():
                save_looks(tmp, stem, x)
            ms, _, _, _ = bank.make_moments(recs, None, tmp, tmp, {"topics": []}, quiet)

            def safe(m, rec, folder):
                m["verified"] = safety.seen_spans([dict(s, error=None) for s in looks[rec["stem"]]])
                return True, []
            cands = [c for c in bank.candidates(ms, recs)]
            _, picks, rejected, pool = launch.pick_step(recs, [Path(r["path"]) for r in recs.values()], (), [], safe, tmp, "gta6", 3,
                                                        False, True, quiet, lambda *a, **k: [], [], cands)
        return {launch.moment_type(p): p for p in picks}, rejected, pool
    picks, _, _ = night(GATOR_LOOKS, JET_LOOKS)
    none, rejected, pool = night(NO_FIGHT, NOT_IN_JET)
    g, j = picks.get("animal attack"), picks.get("aircraft taken")
    if not (g and j):
        return False, sorted(picks)
    events = [{e["value"] for e in p["evidence"] if e["kind"] == "event"} for p in (g, j)]
    return (g["type"] == "action" and g["point"]["action_payoff"] == ["animal attack"] and g["payoff_strength"]["tier"] == 2
            and "animal attack" in events[0] and "aircraft taken" in events[1] and j["payoff_strength"]["tier"] == 2
            and (g["category"], j["category"]) == ("animal attack", "aircraft taken") and not {"animal attack", "aircraft taken"} & set(none) and any("no clear point" in w for r in rejected for w in r["why"])
            and any("below the minimum" in str((m.get("checked") or {}).get("not_picked")) for m in pool)), (
                g["type"], g["point"], events, sorted(none), [r["why"] for r in rejected])


@check
def a_new_look_is_asked_only_where_the_index_says_it():
    """nobody has looked at the attack's seconds: the safety question is asked about them (its answer is the second check); where
    they are covered by saved answers, or the index says no attack, nothing more is asked than before the rule"""
    class Asked(StandIn):
        def look(self, path, a, b, every, work):
            self.asked = getattr(self, "asked", []) + [(a, b)]
            return super().look(path, a, b, every, work)

    def counted(lines, looks, ai):
        ms, calls = made(gator(lines), looks, ai)
        return ms, [(a, b) for a, b in ai.asked if b - a > 4.0] if calls else []       # (a peak's look is 4 s)
    calm = {t: v for t, v in GATOR_LINES.items() if t not in (78.0, 84.0)}
    ms, more = counted(None, [], Asked("Player fights alligator on dirt path.", only=[(82.5, 86.0)]))
    _, more_calm = counted(calm, [], Asked("Player walks near water."))
    _, more_saved = counted(None, [look(float(t), t + 4.0, "Player walks near water.") for t in range(0, 600, 4)],
                            Asked("Player walks near water."))
    return (held(ms, 80)["payoff"]["tier"] == 2 and 0 < len(more) <= 2 and all(78.0 <= a and b <= 92.0 for a, b in more)
            and more_calm == [] and more_saved == []), (held(ms, 80)["payoff"], more, more_calm, more_saved)


@check
def an_impact_still_outranks_the_new_payoffs_and_nothing_else_changes():
    """payoff_strength: a crash with an attack in it stays 3/3 "impact"; an attack or an aircraft alone is 2/3; a star rise with police
    2/3, without 1/3, a chase 1/3, as before; the impact kinds are the same three, and the type is the impact's, else the new payoff's,
    whatever the category says. A recording with no animal and no aircraft gives moments with no payoff_events and no new key in their
    terms"""
    s = launch.payoff_strength
    tiers = [s({"terms": t})[0] for t in ({"crash": 1.5, "animal_attack": 1.0}, {"animal_attack": 1.0, "activity": 2.0},
                                          {"aircraft_taken": 1.0, "star_rise": 2.5}, {"star_rise": 2.5, "police": 0.5},
                                          {"star_rise": 2.5}, {"activity": 2.0, "activity_label": "chase"}, {"action": 3.0})]
    rec = made_up(lines=crash_at(300), loud={303.0: 2.0})
    ms, _ = made(rec, [look(302.0, 306.0, "Player's car crashes into a wall", crash=True)])
    crash = held(ms, 303)
    types = [launch.moment_type({"terms": t, "category": "star rise"}) for t in ({"crash": 1.5, "animal_attack": 1.0}, {"aircraft_taken": 1.0},
                                                                                 {"animal_attack": 1.0}, {"star_rise": 2.5})]
    return (tiers == [3, 2, 2, 2, 1, 1, 0] and types == ["crash", "aircraft taken", "animal attack", "star rise"] and launch.IMPACT_TERMS == ("crash", "explosion", "stunt") and crash["payoff"]["tier"] == 3
            and not any("payoff_events" in m or {"animal_attack", "aircraft_taken"} & set(m["terms"]) for m in ms)), (tiers, types)


@check
@testkit.needs("gta")
def the_real_recordings_have_one_attack_and_one_aircraft():
    """the owner's own indexes and saved answers (0 model calls): of _143644, _135610 and _165142 the only moments with a new payoff
    are the gator's (1:09-1:27, and the list items on the same seconds) and the airliner's (11:58-12:25); the boar (posted) keeps
    its 3/3; the pink jet, the swamp after the gator and the biplane have none"""
    stems = {f"Grand Theft Auto VI_{x}" for x in ("20261119143644", "20261119135610", "20261119165142")}
    with tempfile.TemporaryDirectory() as tmp:
        recs = bank.load_recs(bank_dir=tmp, stems=stems, hud6=lambda *a, **k: [], log=quiet)
        ms, _, _, calls = bank.make_moments(recs, None, log=quiet)
    got = {}
    for m in ms:
        for e in m.get("payoff_events", []):
            got.setdefault((m["video"][-6:], e["kind"]), []).append((m["family"] == "main", m["start_s"], m["end_s"], m["payoff"]["tier"]))
    boar = next(m for m in ms if m["video"].endswith("143644") and m["family"] == "main" and m["start_s"] <= 422 <= m["end_s"])
    gator_, jet_ = got.get(("143644", "animal attack"), []), got.get(("135610", "aircraft taken"), [])
    return (calls == 0 and set(got) == {("143644", "animal attack"), ("135610", "aircraft taken")}
            and all(60 <= a and b <= 92 for _, a, b, _ in gator_) and [t for main, _, _, t in gator_ if main] == [2]
            and [(main, t) for main, _, _, t in jet_] == [(True, 2)] and jet_[0][1] <= 721.0 and jet_[0][2] >= 732.0
            and boar["payoff"]["tier"] == 3 and boar["label"]["kind"] == "fall"), got


# --- 11. The review of PR 37 (Nov 27): wordings that wrongly counted or wrongly missed, and the bank's own file ---

@check
def an_attack_that_only_nearly_happens_or_is_on_a_picture_is_none():
    """G37: an attack he avoids, nearly has, that is tried or would come ("before it can attack"), one on a billboard, poster
    or TV, in curly quotes or talked about, an animal that is the one attacked ("Alligator is attacked with a knife"), a chase
    with no contact, a hot dog or a bear statue: no attack. The ones the first version missed are attacks: "alligator that
    attacks him", "as it attacks", "bit by a dog", "snaps at", "pounces"; a near miss in one part of a line leaves the
    attack in the next ("nearly dies after an alligator attack")"""
    import payoffs
    no = ["Player narrowly avoids being bitten by an alligator", "Player is almost attacked by a gator", "Player dodges a shark attack",
          "Alligator tries to bite the player", "Player shoots the alligator before it can attack", "Alligator stays still instead of attacking",
          "Alligator is attacked with a knife", "Player chased by a dog down the street", "Billboard showing a shark attack near the highway",
          "Sign reading 'gator attack' near the swamp", "NPC shouts “gator attack!” at the player",
          "Player walks past a poster of a crocodile attack", "TV shows a shark attack in the bar",
          "Player talks about a shark attack with a woman", "Player didn’t get attacked by the gator",
          "Player gets attacked near a bear statue", "Player bites into a hot dog and gets knocked down", "No alligator attack, player walks on"]
    yes = ["Player shoots alligator that attacks him", "Player aims at the alligator as it attacks", "Player gets bit by a dog",
           "Alligator snaps at the player and drags him", "Cougar pounces on the player", "Player gets attacked and falls near an alligator",
           "Player nearly dies after an alligator attack", "Player talks to a woman, then gets bitten by a dog",
           "Player aims gun at alligator, then gets attacked and falls", "Player survives crocodile attack, then walks away with gun drawn."]
    wrong = [x for x in no if payoffs.attack_in(x)[0]] + [x for x in yes if not payoffs.attack_in(x)[0]]
    return not wrong, wrong


@check
def watching_an_aircraft_or_walking_near_one_is_not_taking_it():
    """G37: the safety note must see the PLAYER fly it or get in it: not "Player watches a plane flying low", "talks to pilots",
    "flies off his motorcycle", "watches the pilot enter the helicopter", a helicopter pad. The index's line must have him go AT
    the aircraft (it is what "approaches", "runs to" is about): not "runs to his car as a plane flies overhead", "walks toward
    the hangar near a plane", "approaches a car with a helicopter overhead", nor a line that drives up to it"""
    import payoffs
    in_no = ["Player watches a plane flying low over the airport", "Player talks to pilots at the hangar",
             "Player flies off his motorcycle after a crash", "Player flies through the windshield", "Player watches the pilot enter the helicopter",
             "Player stands near a plane that is flying overhead", "Player enters a helicopter pad area", "Player boards an aircraft carrier"]
    in_yes = ["Player flies low over airport with aircraft on ground.", "Player is flying a helicopter over the city",
              "Player takes control of the plane", "Player boards the jet", "Player in the cockpit of a jet"]
    on = lambda t: {"activity": "on_foot", "vehicle": "none", "notable": t}
    at_no = ["Player runs to his car as a plane flies overhead", "Player walks toward the hangar near a plane",
             "Player approaches a car with a helicopter overhead", "Player drives up to the plane and approaches it on foot",
             "Player's SUV approaches a parked airplane"]
    at_yes = ["Player approaches airplane, opens door, walks up stairs", "Player runs toward the helicopter", "Player boards the plane",
              "Player climbs stairs to a pink airplane at airport."]
    wrong = ([x for x in in_no if payoffs.in_it(x)] + [x for x in in_yes if not payoffs.in_it(x)]
             + [x for x in at_no if payoffs.at_aircraft(on(x))] + [x for x in at_yes if not payoffs.at_aircraft(on(x))])
    return not wrong, wrong


@check
def two_animals_seconds_apart_are_two_attacks_never_one():
    """G37: a gator attack the two checks agree on and a dog 6 s later are two events (the first version made them one and
    gave the gator's event the dog's checks); a gator line with a dog's note on the same seconds is none"""
    import payoffs
    sheets = [{"t": float(t), "notable": "Player walks on a dirt path", "activity": "on_foot", "vehicle": "none"} for t in range(0, 60, 6)]
    sheets[3]["notable"], sheets[4]["notable"] = "Alligator attacks the player", "A dog bites the player"
    two = payoffs.events(sheets, 6.0, [look(19.0, 23.0, "Player fights alligator."), look(25.0, 29.0, "Player fights a dog.")])
    crossed = payoffs.events(sheets[:4], 6.0, [look(19.0, 23.0, "Player fights a dog.")])
    texts = [{c["text"] for c in e["checks"]} for e in two]
    return (len(two) == 2 and all("animals" not in e for e in two) and not crossed
            and texts == [{"Alligator attacks the player", "Player fights alligator."}, {"A dog bites the player", "Player fights a dog."}]), (two, crossed)


@check
def the_bank_counts_none_of_the_reviewed_wordings():
    """G37, in the bank: the gator with a line that only nearly has it ("narrowly avoids being bitten") or where the gator is
    the one attacked, with a look that sees them fight, is no payoff; the airliner with on-foot lines that don't go at the plane,
    or a note that only watches one fly, is no payoff; the real lines still are"""
    near = {**GATOR_LINES, 78.0: ("Player narrowly avoids being bitten by an alligator", "shootout", "none"),
            84.0: ("Player walks away with gun drawn.", "on_foot", "none")}
    victim = {**near, 78.0: ("Alligator is attacked with a knife", "shootout", "none")}
    away = {**JET_LINES, 714.0: ("Player runs to his car as a plane flies overhead", "on_foot", "none"),
            720.0: ("Player walks toward the hangar near a plane", "on_foot", "none")}
    watching = NOT_IN_JET + [look(730.5, 734.5, "Player watches a plane flying low over the airport.")]
    got = [new_payoffs(made(gator(near), GATOR_LOOKS)[0]), new_payoffs(made(gator(victim), GATOR_LOOKS)[0]),
           new_payoffs(made(jet(away), JET_LOOKS)[0]), new_payoffs(made(jet(), watching)[0])]
    real = [new_payoffs(made(gator(), GATOR_LOOKS)[0]), new_payoffs(made(jet(), JET_LOOKS)[0])]
    return got == [set()] * 4 and all(real), (got, real)


@check
def a_damaged_or_locked_bank_is_never_read_as_empty():
    """G37 #10: content_bank.json cut short, locked or not a bank was read as no bank, so a build gave every moment a new id and
    wrote over it with no copy kept. Now build, posted, rejected and page stop with a plain ERROR and every byte stays; a
    missing bank is still a first one"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        good = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        path, used = bdir / bank.BANK_FILE, shorts / footage_short.USED_FOOTAGE
        results = {}
        for name, data in (("cut short", path.read_bytes()[:200]), ("not a bank", b'{"version": 3}')):
            path.write_bytes(data)
            keep = used.read_bytes() if used.exists() else None
            results[name] = (stops(lambda: build(lib, shorts, bdir, None), "content_bank.json"),
                             stops(lambda: bank.mark_rejected(good["moments"][0]["id"], shorts_dir=shorts, bank_dir=bdir, log=quiet),
                                   "content_bank.json"),
                             stops(lambda: bank.mark_posted(good["moments"][0]["id"], shorts_dir=shorts, bank_dir=bdir,
                                                            posted_file=tmp / "posted.json", log=quiet), "content_bank.json"),
                             path.read_bytes() == data, (used.read_bytes() if used.exists() else None) == keep)
        path.write_bytes(json.dumps(good).encode("utf-8"))
        real_read = Path.read_text

        def locked(self, *a, **k):
            if self.name == bank.BANK_FILE:
                raise PermissionError(13, "The process cannot access the file because it is being used by another process")
            return real_read(self, *a, **k)
        Path.read_text = locked
        try:
            results["locked"] = (stops(lambda: bank.read_bank(bdir), "content_bank.json"),)
        finally:
            Path.read_text = real_read
        first = bank.read_bank(tmp / "nowhere")
    return all(all(v) for v in results.values()) and first is None, results


@check
def a_build_copies_the_old_bank_before_writing_over_it():
    """G37 #10: before a build writes content_bank.json and bank.html it copies the old ones to bank\\backups\\<time>, byte for
    byte; the first build has nothing to copy"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        first = sorted((bdir / "backups").glob("*/*")) if (bdir / "backups").exists() else []
        before = {f: (bdir / f).read_bytes() for f in (bank.BANK_FILE, bank.PAGE_FILE)}
        build(lib, shorts, bdir, None)
        copies = sorted((bdir / "backups").glob("*/*"))
        same = {c.name: c.read_bytes() == before.get(c.name) for c in copies}
    return first == [] and same == {bank.BANK_FILE: True, bank.PAGE_FILE: True}, (first, same)


@check
def a_different_payoff_40_s_on_is_not_kept_out_of_the_pool():
    """G37 #16: the runway's star rise (1119-135610-0678, 11:18-11:35, it ranks higher) kept the airliner taken (11:58-12:25, 40 s
    after its start, no second shared) out of /launch's pool, so it was never checked. Both are in it now (the old rule had one:
    that must fail); a candidate of the same kind 40 s on, or of another kind that shares seconds, is still kept out"""
    def m(name, a, b, score, category):
        return {"id": name, "video": "v", "start_s": a, "end_s": b, "score": score, "category": category, "session_s": a}
    runway, jet_ = m("0678", 678.38, 694.94, 11.65, "star rise"), m("0722", 718.75, 745.5, 11.0, "aircraft taken")
    both = [p["id"] for p in launch.pool_of([runway, jet_], 10)]
    same = [p["id"] for p in launch.pool_of([runway, dict(jet_, category="star rise")], 10)]
    shared = [p["id"] for p in launch.pool_of([runway, dict(jet_, start_s=690.0, session_s=690.0)], 10)]
    return both == ["0678", "0722"] and same == ["0678"] and shared == ["0678"], (both, same, shared)


# --- Dec 15 b: the owner's records (Gemini's audit) ---

@check
def dec15_a_recording_is_registered_once_with_the_index_that_is_kept():
    """Known #8: each layout's try put the recording in library.json before its HUD check, so a build stopped after one that
    failed left that index registered and no later build read the recording again. Now it is registered once, with the
    layout that passed, or with NO-HUD when none did. A build stopped between two layouts leaves it out of library.json, so
    the next build finds it as new and finishes it; a re-index stopped there puts the index it had back, and the same
    command lists it again, after a power cut too (nothing is put back then: library.json still says NO-HUD)"""
    stem, other = "Grand Theft Auto VI_20261206010000", "Grand Theft Auto VI_20261206040000"
    got, updates, real = {}, [], index.update_library
    index.update_library = lambda lib_dir, idx: (updates.append((idx["video"]["stem"][-6:], idx["profile"]["name"])),
                                                 real(lib_dir, idx))[1]
    probe, launch.probe_duration = launch.probe_duration, lambda v: 600.0
    choose, launch.choose_profile = launch.choose_profile, lambda *a, **k: HUD
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inp, lib, bdir = tmp / "input", tmp / "library", tmp / "bank"
            inp.mkdir()
            lib.mkdir()
            (lib / "library.json").write_text(json.dumps({"videos": {}}), encoding="utf-8")
            for s in (stem, other):
                (inp / f"{s}.webm").write_bytes(b"x")
            asked = []
            read = reader({stem: BIG, other: None}, asked)

            def stopped(video, profile, **kw):
                if profile == "gta6_bigmap":
                    raise KeyboardInterrupt
                return read(video, profile, **kw)
            kw = {"clip_runner": lambda v, p: None, "check": False, "log": quiet}
            names = lambda: sorted(s[-6:] for s in index.read_library(lib).get("videos") or {})
            try:
                bank.index_new(inp, lib, bdir, index_video=stopped, **kw)
            except KeyboardInterrupt:
                got["stopped"] = (names(), [v.stem[-6:] for v in bank.new_recordings(inp, lib)], list(updates))
            rows = bank.index_new(inp, lib, bdir, index_video=read, **kw)
            got["finished"] = ([(r["recording"][-6:], r["profile"]) for r in rows], names(), list(updates),
                               {s[-6:]: v["profile"] for s, v in index.read_library(lib)["videos"].items()})
            had = (lib / other / "index.json").read_bytes()
            try:
                bank.reindex_nohud(date(2026, 12, 1), lib, bdir, quiet, index_video=stopped, check=False)
            except KeyboardInterrupt:
                got["re-index stopped"] = ((lib / other / "index.json").read_bytes() == had,
                                           [r["stem"][-6:] for r in bank.nohud_since(date(2026, 12, 1), lib_dir=lib)])
            read(inp / f"{other}.webm", "gta6", 6.0, lib, None, quiet, register=False)     # a power cut: nothing put back
            got["power cut"] = [r["stem"][-6:] for r in bank.nohud_since(date(2026, 12, 1), lib_dir=lib)]
    finally:
        index.update_library, launch.probe_duration, launch.choose_profile = real, probe, choose
    once = [("010000", "gta6_bigmap"), ("040000", "gta6_nohud")]
    return (got.get("stopped") == ([], ["010000", "040000"], []) and got.get("finished") == (
        once, ["010000", "040000"], once, dict(once)) and got.get("re-index stopped") == (True, ["040000"])
            and got.get("power cut") == ["040000"]), got


@check
def dec15_the_never_shown_moments_of_a_recording_that_left_input_are_kept():
    """Gemini #2: a build wrote "never_used" from the recordings it could mine alone, so once a recording's file left input
    its never-shown moments (here a child near a gun) were gone from the bank, and a saved clip of it could show them. They
    are kept, build after build, while the library still has the recording; mined afresh, not doubled, when its file is back;
    and gone with its library entry"""
    gone, here = "GTA_20261119120000", "GTA_20261120120000"
    child = {420.0: ("Player aims gun near a child", "on_foot"), 426.0: ("A man falls in the street", "on_foot")}
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {gone: child, here: crash_at(300)})
        video, away = Path(tmp) / f"{gone}.webm", Path(tmp) / "away.webm"
        ai = StandIn("Player drives down a city street", cache_dir=lib / "_cache")
        ids = lambda: sorted((n["id"], n["start_s"], n["end_s"]) for n in build(lib, shorts, bdir, ai)["never_used"]
                             if n["video"] == gone)
        first = ids()
        video.rename(away)
        got["left"], got["left, again"] = ids(), ids()
        got["in the file"] = sorted(n["id"] for n in bank.read_bank(bdir)["never_used"]) == sorted(i for i, _, _ in first)
        away.rename(video)
        got["back"] = ids()
        video.unlink()
        data = json.loads((lib / "library.json").read_text(encoding="utf-8"))
        del data["videos"][gone]
        (lib / "library.json").write_text(json.dumps(data), encoding="utf-8")
        got["not in the library"] = ids()
    return (len(first) > 0 and got == {"left": first, "left, again": first, "in the file": True, "back": first,
                                       "not in the library": []}), (first, got)


@check
def dec15_the_same_posted_command_again_adds_nothing_and_finishes_the_bank():
    """Gemini #14: bank.py posted stopped while it wrote the bank (both records were written by then), and the same command
    again was refused ("already has a topic called ..."), so the bank and its page kept the old status. Now it adds
    nothing, says so, and writes the bank and its page again; the first run's copies have content_bank.json too. Another
    day, or other words, under the same name is still refused. Review #12: the same for a moment /launch made two Shorts
    of, where both entries must be posted before it counts as recorded"""
    got = [same_posted_again(made) for made in (0, 2)]
    return all(ok for ok, _ in got), [why for _, why in got]


def same_posted_again(made):
    """(passed, what it got) of the check above for a moment of which /launch made this many Shorts."""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        posted = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        m = next(x for x in b["moments"] if x["main"] == "crash")
        want = two_shorts_of(shorts, m) if made else [["GTA_20261119120000", m["start_s"], m["end_s"]]]
        said = []
        post = lambda **kw: bank.mark_posted(m["id"], "car into a wall", shorts_dir=shorts, bank_dir=bdir, posted_file=posted,
                                             log=said.append, **{"on": "2026-12-15", **kw})
        status = lambda: next(x for x in bank.read_bank(bdir)["moments"] if x["id"] == m["id"])["status"]
        records = lambda: (posted.read_bytes(), (shorts / footage_short.USED_FOOTAGE).read_bytes())
        real, had = bank.write, (bdir / bank.BANK_FILE).read_bytes()

        def stops(*a, **k):
            raise KeyboardInterrupt
        bank.write = stops
        try:
            post()
        except KeyboardInterrupt:
            pass
        finally:
            bank.write = real
        left, once = status(), records()
        copies = [(p / bank.BANK_FILE).read_bytes() == had for p in (bdir / "backups").iterdir() if (p / "posted_topics.json").is_file()
                  and (p / bank.BANK_FILE).is_file()]
        try:
            again = post()[1]
        except bank.BankError as e:
            again = str(e)
        same, now, n_copies = records() == once, status(), len(list((bdir / "backups").iterdir()))
        refused = []
        for other in ({"on": "2026-12-14"}, {"words_": ["bus"]}):
            try:
                post(**other)
            except bank.BankError as e:
                refused.append("already has a topic" in str(e))
        same = same and records() == once
        entries = [(e["status"], e["spans"]) for e in footage_short.load_used(shorts)["shorts"]]
        if made:                                         # one of the two not posted (a run stopped between them): not recorded
            used = footage_short.load_used(shorts)
            used["shorts"][1].update(status="rendered")
            footage_short.write_used(shorts, used)
            try:
                post()
                refused.append("went on")
            except bank.BankError as e:
                refused[1] = refused[1] and "already has a topic" in str(e)
    return (left == "new" and copies == [True] and again == want and entries == [("posted", [s]) for s in want] and same
            and now == "posted" and n_copies == 1 and refused == [True, True] and any("Already recorded" in s for s in said)), (
        left, copies, again, same, now, n_copies, refused, said[-1:])


@check
def dec15_posting_the_folder_you_are_in_uses_its_name_and_the_page_is_written_whole():
    """Gemini #14: `bank.py posted .` recorded the footage under "@", a name no later command finds; it is the folder's own
    name now. And bank.html was written in place: a write that breaks off leaves the last whole page"""
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        folder = shorts / "2026-12-15-a-short"
        folder.mkdir(parents=True)
        (folder / "log.json").write_text(json.dumps({"title": "A Short", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 8.0, "seconds": 2.0}]}), encoding="utf-8")
        was = os.getcwd()
        os.chdir(folder)
        try:
            bank.mark_posted(".", kind="discovery", **kw)
        finally:
            os.chdir(was)
        names = [e["name"] for e in footage_short.load_used(shorts)["shorts"]]
        lib, shorts2, bdir = bank_of(Path(tmp) / "b", {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        build(lib, shorts2, bdir, StandIn("Player's car crashes into a wall", crash=True))
        whole = (bdir / bank.PAGE_FILE).read_bytes()
        with testkit.half_written(bank.PAGE_FILE) as broke:
            try:
                bank.page_command(bdir, shorts2, quiet)
                how = "no error"
            except OSError as e:
                how = str(e)
        kept = (bdir / bank.PAGE_FILE).read_bytes() == whole
    return names == ["2026-12-15-a-short@shorts"] and len(broke) == 1 and how == "the disk is full" and kept, (names, how, kept)


def record_lock(shorts):
    """Where heavy.records keeps its lock for these records."""
    return Path(shorts) / "_records_lock.json"


def another_program(lock, what="bank.py build", pid=None):
    """The records' lock as another live program (this one's parent process) holds it."""
    import time
    lock.write_text(json.dumps({"pid": pid or os.getppid(), "what": what, "token": "another", "started": "now",
                                "created": time.time()}), encoding="utf-8")


@check
def dec15_every_record_is_read_and_written_with_the_records_held_and_the_mining_is_not():
    """Known #9: bank.py posted, rejected, page and migrate, a build's end, and the writers of _used_footage.json and
    _used_media.json took no lock, so one could write over what another had just written (a build that read the statuses,
    then bank.py posted, then the build's write). Each now holds the records from reading the statuses to its last write,
    and frees them; a build asks the model and mines without them, so bank.py posted never waits for that; a heavy job's
    own lock (GTA_HEAVY_JOB) is left as it is"""
    import heavy
    import picker
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(102, 300)}, used={"shorts": []})
        posted = Path(tmp) / "posted_topics.json"
        shutil.copyfile(launch.POSTED_FILE, posted)
        held = lambda: (heavy.holder(record_lock(shorts)) or {}).get("what")
        seen, now = {}, [None]
        note = lambda name: seen.setdefault(now[0], []).append((name, held()))
        ai = StandIn("Player's car crashes into a wall", only=CRASHES, crash=True)
        look, swap, write_json, status = ai.look, getattr(index, "swap_in", None), index.write_json, bank.status_spans
        ai.look = lambda *a, **k: (note("the model"), look(*a, **k))[1]
        index.swap_in = lambda t, path: (note(Path(path).name), swap(t, path))[1]
        bank.status_spans = lambda *a, **k: (note("the statuses"), status(*a, **k))[1]
        before, os.environ[heavy.ENV] = os.environ.get(heavy.ENV), "a heavy job's own"
        try:
            now[0] = "build"
            b = build(lib, shorts, bdir, ai)
            ids = [m["id"] for m in b["moments"] if m["main"] == "crash"]
            for name, run in (("posted", lambda: bank.mark_posted(ids[0], "car into a wall", shorts_dir=shorts, bank_dir=bdir,
                                                                  posted_file=posted, log=quiet, on="2026-12-15")),
                              ("rejected", lambda: bank.mark_rejected(ids[1], "dull", shorts, bdir, quiet)),
                              ("page", lambda: bank.page_command(bdir, shorts, quiet)),
                              ("migrate", lambda: bank.migrate(shorts, bdir, posted, quiet)),
                              ("a render's footage", lambda: footage_short.save_used(shorts, "x", [["v", 1.0, 2.0]], "rendered")),
                              ("a render's pictures", lambda: picker.save_used("x", ["a.jpg"], shorts / "_used_media.json"))):
                now[0] = name
                run()
            same_env = os.environ.get(heavy.ENV) == "a heavy job's own"
        finally:
            index.swap_in, bank.status_spans = swap, status
            os.environ.pop(heavy.ENV) if before is None else os.environ.update({heavy.ENV: before})
        free = not record_lock(shorts).exists()
    records = {bank.BANK_FILE, bank.PAGE_FILE, footage_short.USED_FOOTAGE, "_used_media.json", "posted_topics.json",
               "the statuses"}
    wrong = [(k, n, w) for k, rows in seen.items() for n, w in rows if (w is None) == (n in records)]
    wrote = {k: {n for n, _ in rows} & records for k, rows in seen.items()}
    return (wrong == [] and free and same_env and ("the model", None) in seen["build"]
            and wrote["posted"] == records - {"_used_media.json"}
            and all(wrote[k] for k in ("build", "rejected", "page", "migrate", "a render's footage", "a render's pictures"))), (
        wrong[:6], free, same_env, wrote)


@check
def dec15_a_short_whose_checks_said_not_ready_is_only_marked_posted_anyway():
    """Gemini #4: `bank.py posted <folder>` took a Short whose own checks had said NOT READY. Its log.json says so now
    ("ready": false): posting it is refused with the reasons and nothing is written; --posted-anyway locks its footage as
    any other's (what really went public must be lockable), with a warning. A READY one, and a log from before Dec 15 that
    says nothing about it, are posted as before"""
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        said, got = [], {}
        kw["log"] = said.append
        for n, (case, extra) in enumerate((("not ready", {"ready": False, "not_ready": ["it is 70 s long", "a cutscene is in it"]}),
                                           ("ready", {"ready": True, "not_ready": []}), ("old log", {}))):
            folder = shorts / f"2026-12-15-{case.replace(' ', '-')}"
            folder.mkdir(parents=True)
            (folder / "log.json").write_text(json.dumps({"title": f"A {case} Short", **extra, "visuals": [
                {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 10.0 * n, "seconds": 2.0}]}),
                encoding="utf-8")
            topics = Path(kw["posted_file"]).read_bytes()
            try:
                bank.mark_posted(str(folder), kind="discovery", **kw)
                got[case] = "posted"
            except bank.BankError as e:
                got[case] = str(e)
                got["untouched"] = (Path(kw["posted_file"]).read_bytes() == topics
                                    and not (shorts / footage_short.USED_FOOTAGE).exists())
        bank.mark_posted(str(shorts / "2026-12-15-not-ready"), kind="discovery", anyway=True, **kw)
        used = {e["name"]: (e["status"], e["spans"]) for e in footage_short.load_used(shorts)["shorts"]}
    sent = []
    keep = bank.mark_posted, bank.fastff.use, sys.argv
    bank.mark_posted, bank.fastff.use = lambda *a, **k: sent.append((a[0], k.get("anyway"))), lambda: None
    try:
        for flag in ([], ["--posted-anyway"]):
            sys.argv = ["bank.py", "posted", "X", *flag]
            bank.main()
    finally:
        bank.mark_posted, bank.fastff.use, sys.argv = keep
    warned = [s for s in said if s.startswith("WARNING") and "a cutscene is in it" in s]
    return ("it is 70 s long" in got["not ready"] and "a cutscene is in it" in got["not ready"]
            and "--posted-anyway" in got["not ready"] and got["untouched"] and got["ready"] == got["old log"] == "posted"
            and used.get("2026-12-15-not-ready@shorts") == ("posted", [["rec_a", 0.0, 2.0]]) and len(used) == 3
            and len(warned) == 1 and sent == [("X", False), ("X", True)]), (got, used, warned, sent)


@check
def dec15_a_library_that_cant_be_read_stops_every_reader_and_is_never_an_empty_one():
    """Known #7 and Gemini #3: library.json cut short, locked by another program or not a library was read as an empty one
    by bank.py's readers (every recording was new, no recording in the bank) and by saved_clips' (a clip of a recording
    that left input was its own footage, and the locks on that recording didn't count). Each reader now stops with
    index.StateError; so does one that meets a registered index.json it can't read. No library.json at all is still an
    empty library, and a file with no PS5 time in its name (test1) is still only listed, never an error. Review #12: the
    meme finder (gta6_indexes), the library search's strict reading (library.load_library) and a build's never-shown
    moments (kept_never_used) too"""
    import meme_short
    import saved_clips
    gone, got = "Grand Theft Auto VI_20261201100000", {}
    real_read = Path.read_text

    def locked(self, *a, **k):
        if self.name == "library.json":
            raise PermissionError(13, "locked by another program")
        return real_read(self, *a, **k)
    with tempfile.TemporaryDirectory() as tmp, Lengths(SAVED_LENGTHS):
        root, lib = saved_clip_folders(tmp)
        (root / "heldout").mkdir()
        (root / "heldout" / "test1.webm").write_bytes(b"x")
        since = date(2026, 12, 1)
        readers = {"survey": lambda: bank.saved_clip_rows(root / "input", lib),
                   "left_input": lambda: saved_clips.left_input(root / "input", lib),
                   "known_files": lambda: saved_clips.known_files(root, lib, held_out=()),
                   "locks": lambda: footage_short.locks(root / "shorts", root, lib),
                   "new_recordings": lambda: bank.new_recordings(root / "input", lib),
                   "load_recs": lambda: bank.load_recs(lib, root / "shorts", Path(tmp) / "bank", log=quiet),
                   "layout_order": lambda: bank.layout_order("gta6", lib),
                   "nohud_since": lambda: bank.nohud_since(since, "gta6", lib),
                   "gta6_indexes": lambda: meme_short.gta6_indexes(lib),
                   "load_library": lambda: library.load_library(lib, strict=True),
                   "kept_never_used": lambda: bank.kept_never_used({"never_used": [{"id": "n", "video": gone}]}, {}, lib, quiet)}

        def run(case, names=tuple(readers)):
            for name in names:
                try:
                    readers[name]()
                    got[case, name] = "read"
                except index.StateError as e:
                    got[case, name] = "stopped" if "can't be read" in str(e) or "isn't a library" in str(e) else str(e)
                except Exception as e:
                    got[case, name] = f"{type(e).__name__}: {e}"
        good = (lib / "library.json").read_bytes()
        (lib / "library.json").write_bytes(good[:len(good) // 2])
        run("cut short")
        (lib / "library.json").write_bytes(b'{"videos": [1, 2]}')
        run("not a library")
        (lib / "library.json").write_bytes(good)
        Path.read_text = locked
        try:
            run("locked")
        finally:
            Path.read_text = real_read
        run("good")
        (lib / gone).mkdir()
        (lib / gone / "index.json").write_bytes(b'{"video": {"stem"')
        (lib / "library.json").write_text(json.dumps({"videos": {gone: {
            "video": str(root / "input" / f"{gone}.webm"), "index": f"{gone}/index.json", "duration_s": 600.0}}}),
            encoding="utf-8")
        with_index = ("left_input", "known_files", "locks", "load_recs", "nohud_since", "gta6_indexes", "load_library")
        run("an index cut short", with_index)
        (lib / "library.json").unlink()
        run("none")
        unread = [u["file"] for u in saved_clips.known_files(root, lib, held_out=())[1]]
    stopped = [k for k, v in got.items() if k[0] in ("cut short", "not a library", "locked", "an index cut short")]
    # (the search says in words that there is no library: a LibraryError, as it always has, and no StateError)
    no_library = got.pop(("none", "load_library"))
    return (no_library.startswith("LibraryError: no library at") and len(stopped) == 3 * len(readers) + len(with_index) and all(got[k] == "stopped" for k in stopped)
            and all(v == "read" for k, v in got.items() if k not in stopped) and unread == ["heldout\\test1.webm"]), (
        {k: v for k, v in got.items() if v != ("stopped" if k in stopped else "read")}, unread)


@check
def dec15_a_command_waits_for_the_records_then_says_who_has_them_and_changes_nothing():
    """Known #9: while another program writes the records, bank.py posted waits (and says for whom); when that one is done
    it goes on; when it still isn't after RECORDS_WAIT_S it stops with the program's name and its process, and nothing is
    changed. The lock of a program that is gone doesn't count"""
    import heavy
    import threading
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        folder = shorts / "2026-12-15-a-short"
        folder.mkdir(parents=True)
        (folder / "log.json").write_text(json.dumps({"title": "A Short", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 8.0, "seconds": 2.0}]}), encoding="utf-8")
        said, got, lock = [], {}, record_lock(shorts)
        post = lambda name: bank.mark_posted(str(folder), name, kind="discovery", **dict(kw, log=said.append))
        old, heavy.RECORDS_WAIT_S = getattr(heavy, "RECORDS_WAIT_S", None), 0.5
        try:
            another_program(lock)
            topics = Path(kw["posted_file"]).read_bytes()
            try:
                post("first")
                got["busy"] = "went on"
            except heavy.Busy as e:
                got["busy"] = str(e)
            got["untouched"] = (not (shorts / footage_short.USED_FOOTAGE).exists()
                                and Path(kw["posted_file"]).read_bytes() == topics and lock.exists())
            heavy.RECORDS_WAIT_S = 20.0
            # (freed as heavy.release does: one plain delete is refused when the waiting command is reading the lock just then)
            timer = threading.Timer(0.6, heavy.remove, (lock,))
            timer.start()
            post("second")
            timer.join()
            got["waited"] = any("Waiting for bank.py build" in s for s in said)
            another_program(lock, pid=2 ** 31 - 8)            # no such process
            heavy.RECORDS_WAIT_S = 0.5
            post("third")
            got["names"] = [t["name"] for t in launch.load_posted(Path(kw["posted_file"]), log=quiet)][-2:]
        finally:
            heavy.RECORDS_WAIT_S = old
        got["free"] = not lock.exists()
    return ("bank.py build" in got["busy"] and str(os.getppid()) in got["busy"] and "nothing was changed" in got["busy"]
            and got["untouched"] and got["waited"] and got["names"] == ["second", "third"] and got["free"]), got


# --- Dec 15 c: the review of PR 64 (Gemini) ---

@check
def dec15c_a_saved_clips_never_shown_moments_go_only_when_its_recordings_own_cover_them():
    """Review #1: the last bank's never-shown moments of a saved clip were dropped whenever its own index wasn't used any
    more: also for a clip with no place now (it overlaps a recording in part), and for a cut of a recording whose index
    isn't in this build, so nothing in the bank said that footage may not be shown. They are dropped only for a cut of a
    recording this build has mined: its own never-shown moments cover them"""
    rec, cut, part = BY_TIME_REC, BY_TIME_CLIP, SAVED["part"]     # 12:50-13:00 in input; 12:52-12:55; 12:58-13:01
    other, got = "Grand Theft Auto VI_20261204120000", {}
    with tempfile.TemporaryDirectory() as tmp, Lengths(dict(SAVED_LENGTHS, **BY_TIME_LENGTHS, **{f"{other}.webm": 600.0})):
        root = Path(tmp)
        lib, shorts, bdir = bank_of(tmp, {s: crash_at(102) for s in (rec, cut, part, other)}, used={"shorts": []})
        for stem, folder in ((rec, "input"), (other, "input"), (cut, "marked"), (part, "marked")):
            (root / folder).mkdir(exist_ok=True)
            moved = root / folder / f"{stem}.webm"
            (root / f"{stem}.webm").replace(moved)
            idx = json.loads((lib / stem / "index.json").read_text(encoding="utf-8"))
            idx["video"]["path"] = str(moved)
            index.write_json(lib / stem / "index.json", idx)
            index.update_library(lib, dict(idx, profile=dict(idx["profile"], game="GTA 6"), model={"name": "made-up"}))
        never = [{"id": f"n-{s[-6:]}", "video": s, "start_s": 10.0, "end_s": 14.0, "why": ["a child is seen"]} for s in (cut, part)]
        for case, stems in (("the recording is mined", {rec, other}), ("the recording isn't mined", {other})):
            index.write_json(bdir / bank.BANK_FILE, {"moments": [], "recordings": [], "never_used": never})
            b = bank.build(lib, shorts, bdir, None, {"topics": []}, stems=stems, hud6=lambda *a, **k: [], log=quiet)
            got[case] = (sorted(r["stem"] for r in b["recordings"]), [n for n in b["never_used"] if n in never])
    return got == {"the recording is mined": ([other, rec], never[1:]), "the recording isn't mined": ([other], never)}, got


@check
def dec15c_the_records_are_read_only_while_they_are_held():
    """Review #2: a build read posted_topics.json before it held the records, so what a bank.py posted it then waited for had
    added was no repeat in the new bank; and the build and every command read _used_footage.json unheld to learn the files'
    lengths: a read in the moment another program replaces the file fails, and ended a 2-hour build at its last step. Here
    any read of the two records without the hold fails, and a topic is posted while the build waits for the records: the
    build and each command go through, and the moment repeats that topic. The files' lengths (ffprobe) are still asked for
    before the records are held"""
    import heavy
    import saved_clips
    from contextlib import contextmanager
    topic = {"name": "posted meanwhile", "type": "crash", "posted": "2026-12-15", "rules": [{"all_words": ["crashes"]}]}
    loose, probes, got, now = [], {}, {}, [None]
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(102, 300)}, used={"shorts": []})
        (Path(tmp) / "input").mkdir()
        (Path(tmp) / "input" / f"{BY_TIME_REC}.webm").write_bytes(b"x")
        posted, lock = Path(tmp) / "posted_topics.json", record_lock(shorts)
        posted.write_text(json.dumps({"topics": []}), encoding="utf-8")
        real = index.read_record, heavy.records, launch.POSTED_FILE, saved_clips.duration_of

        def read(path, key):
            if Path(path).name in (footage_short.USED_FOOTAGE, posted.name) and heavy.holder(lock) is None:
                loose.append((now[0], Path(path).name))
                raise index.StateError(f"{path} can't be read: another program is replacing it")
            return real[0](path, key)

        @contextmanager
        def records(folder, what, *a, **k):
            if what == "bank.py build":                  # bank.py posted had them, and is done now
                posted.write_text(json.dumps({"topics": [topic]}), encoding="utf-8")
            with real[1](folder, what, *a, **k) as token:
                yield token

        def length(path):
            probes.setdefault(now[0], heavy.holder(lock) is None)
            return 600.0

        def run(name, act):
            now[0] = name
            try:
                got[name] = act()
            except Exception as e:
                got[name] = e
        index.read_record, heavy.records, launch.POSTED_FILE, saved_clips.duration_of = read, records, posted, length
        try:
            run("build", lambda: build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", only=CRASHES, crash=True)))
            bank_ = bank.read_bank(bdir) or {"moments": []}
            ids = [m["id"] for m in bank_["moments"] if m["main"] == "crash"] + ["none", "none"]
            repeats = [m["repeats"] for m in bank_["moments"] if m["main"] == "crash"]
            run("posted", lambda: bank.mark_posted(ids[0], "car into a wall", shorts_dir=shorts, bank_dir=bdir,
                                                   posted_file=posted, log=quiet, on="2026-12-15"))
            run("rejected", lambda: bank.mark_rejected(ids[1], "dull", shorts, bdir, quiet))
            run("page", lambda: bank.page_command(bdir, shorts, quiet))
            run("migrate", lambda: bank.migrate(shorts, bdir, posted, quiet))
        finally:
            index.read_record, heavy.records, launch.POSTED_FILE, saved_clips.duration_of = real
    failed = {k: f"{type(v).__name__}: {v}"[:200] for k, v in got.items() if isinstance(v, Exception)}
    return (loose == [] and failed == {} and repeats == [["posted meanwhile"]] * 2 and len(got) == 5
            and probes == {k: True for k in got}), (loose, failed, repeats, probes)


@check
def dec15c_migrate_never_frees_posted_footage_because_the_topics_cant_be_read():
    """Review #4: bank.py migrate read a damaged posted_topics.json as an empty one, so the five entries of Nov 23 that were
    posted but say so only there became "rendered": their footage was free to show again. It stops now, before any copy or
    write, when the list is cut short, isn't a list of topics or isn't there, and when an entry known to be posted
    (POSTED_AS) has no posted day in it"""
    src, topics = HERE / "testdata" / "used_footage_2026-11-23.json", HERE / "testdata" / "posted_topics_2026-11-23.json"
    good, got = topics.read_bytes(), {}
    lost = json.loads(good)
    lost["topics"] = [t for t in lost["topics"] if t["name"] != bank.POSTED_AS[0][1]]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        used, posted = tmp / footage_short.USED_FOOTAGE, tmp / "posted_topics.json"
        for case, data, why in (("cut short", good[:len(good) // 2], "can't be read"), ("not a list", b'{"topics": {}}', "isn't"),
                                ("not there", None, "isn't there"),
                                ("a posted one is missing", json.dumps(lost).encode("utf-8"), bank.POSTED_AS[0][1])):
            shutil.copyfile(src, used)
            posted.unlink(missing_ok=True)
            if data is not None:
                posted.write_bytes(data)
            try:
                _, after, _ = bank.migrate(tmp, tmp / "bank", posted, quiet)
                got[case] = f"went on: {sum(s['status'] == 'posted' for s in after['shorts'])} posted"
            except (bank.BankError, index.StateError) as e:
                got[case] = ("stopped" if why in str(e) else str(e)) + ("" if used.read_bytes() == src.read_bytes()
                                                                        and not (tmp / "bank").exists() else ", but wrote")
    return set(got.values()) == {"stopped"} and len(got) == 4, got


def two_shorts_of(shorts, m):
    """Two finished /launch Shorts of the moment m, each in its own run and showing other seconds of it: their spans."""
    shown = []
    for k, run in enumerate(("launch-2026-12-14", "launch-2026-12-15")):
        folder, span = shorts / run / f"{k + 1}-a-short", [m["video"], m["start_s"] - 2.0 + k, m["start_s"] + 3.0 + k]
        folder.mkdir(parents=True)
        (shorts / run / "render.json").write_text(json.dumps({"shorts": [
            {"short": k + 1, "status": "READY", "bank_id": m["id"], "folder": str(folder), "title": "Car into a wall",
             "shown": [span]}]}), encoding="utf-8")
        shown.append(span)
    return shown


@check
def dec15c_posting_a_moment_with_two_shorts_says_all_it_locked():
    """Review #5: when /launch had made two Shorts of a moment, bank.py posted ID locked what both showed but said and
    returned only the last one's spans ("1 span(s) locked as A, B"): the loop over the entries wrote over the list of all
    of them. It says and returns every span it locked, and so does the same command again"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        posted, said = Path(tmp) / "posted_topics.json", []
        shutil.copyfile(launch.POSTED_FILE, posted)
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        m = next(x for x in b["moments"] if x["main"] == "crash")
        shown = two_shorts_of(shorts, m)
        post = lambda: bank.mark_posted(m["id"], "car into a wall", shorts_dir=shorts, bank_dir=bdir, posted_file=posted,
                                        log=said.append, on="2026-12-15")[1]
        first, again = post(), post()
        used = {e["name"]: (e["status"], e["spans"]) for e in footage_short.load_used(shorts)["shorts"]}
    names = ["1-a-short@launch-2026-12-14", "2-a-short@launch-2026-12-15"]
    return (first == again == shown and used == {n: ("posted", [s]) for n, s in zip(names, shown)}
            and any(s.startswith("Posted:") and "2 span(s) locked as " + ", ".join(names) in s for s in said)
            and any(s.startswith("Already recorded") and "its 2 span(s)" in s for s in said)), (first, again, used, said)


@check
def dec15c_a_damaged_log_or_a_not_ready_note_is_never_passed_over():
    """Review #8: bank.py posted read a folder's log.json loosely: one that couldn't be read said nothing about READY and then
    "it is not a finished Short's folder"; and a NOT READY.txt left in the folder was never looked at. A log.json that is
    there and can't be read is a BankError that names it, with --posted-anyway too (what the Short showed isn't known); a
    folder with NOT READY.txt in it is not ready, whatever its log.json says, and --posted-anyway still locks it. A /launch
    Short (its run's render.json says what it showed, its log.json was never asked) is posted as before"""
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        good = json.dumps({"title": "A Short", "ready": True, "not_ready": [], "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 10.0, "seconds": 2.0}]})
        got, said = {}, []
        state = lambda: (Path(kw["posted_file"]).read_bytes(), (shorts / footage_short.USED_FOOTAGE).read_bytes()
                         if (shorts / footage_short.USED_FOOTAGE).exists() else None)
        for case, log, note in (("cut short", good[:60], False), ("a list", "[1, 2]", False), ("a note", good, True),
                                ("a note, no log", None, True), ("ready", good, False)):
            folder = shorts / f"2026-12-15-{case.replace(' ', '-').replace(',', '')}"
            folder.mkdir(parents=True)
            if log is not None:
                (folder / "log.json").write_text(log, encoding="utf-8")
            if note:
                (folder / "NOT READY.txt").write_text("NOT READY: don't upload short.mp4. Why:\n\n- UNFINISHED\n", encoding="utf-8")
            for anyway in (False, True):
                before = state()
                try:
                    bank.mark_posted(str(folder), f"{case} {anyway}", kind="discovery", anyway=anyway, **dict(kw, log=said.append))
                    got[case, anyway] = "posted"
                except bank.BankError as e:
                    got[case, anyway] = str(e) if state() == before else f"changed something: {e}"
                except Exception as e:                   # (a traceback, for the owner)
                    got[case, anyway] = f"{type(e).__name__}: {e}"
        run = shorts / "launch-2026-11-20"
        (run / "1-a-clip").mkdir(parents=True)
        (run / "1-a-clip" / "log.json").write_text(good[:60], encoding="utf-8")
        (run / "render.json").write_text(json.dumps({"shorts": [{"short": 1, "folder": str(run / "1-a-clip"), "title": "A clip",
                                                                 "shown": [["rec_b", 4.0, 9.0]]}]}), encoding="utf-8")
        bank.mark_posted(str(run / "1-a-clip"), "a /launch clip", kind="crash", **kw)
        used = {e["name"]: e["status"] for e in footage_short.load_used(shorts)["shorts"]}
    damaged = [got[c, a] for c in ("cut short", "a list") for a in (False, True)]
    return (all("log.json" in d and "nothing was" in d and "not a finished Short" not in d for d in damaged)
            and "can't be read" in got["cut short", False] and got["ready", False] == "posted"
            and all("NOT READY" in got[c, False] and "--posted-anyway" in got[c, False] for c in ("a note", "a note, no log"))
            and got["a note", True] == "posted" and "not a finished Short's folder" in got["a note, no log", True]
            and any(s.startswith("WARNING") and "NOT READY.txt" in s for s in said)
            and used == {"2026-12-15-a-note@shorts": "posted", "2026-12-15-ready@shorts": "posted",
                         "1-a-clip@launch-2026-11-20": "posted"}), (got, used)


@check
def dec15c_a_topic_that_cant_be_checked_leaves_no_temp_file():
    """Review #9: new_topics wrote posted_topics.json's next version beside it and took it away again only when the picker
    couldn't read a rule of it: a temp file that couldn't be opened (an index.StateError), any other error, or Ctrl+C left
    it there, through add_topic and bank.py posted alike. It is gone after any of them, and the list is as it was"""
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        shorts, kw = posting_setup(tmp)
        folder, posted = shorts / "2026-12-15-a-short", Path(kw["posted_file"])
        folder.mkdir(parents=True)
        (folder / "log.json").write_text(json.dumps({"title": "A Short", "visuals": [
            {"kind": "video", "source": "input/rec_a.webm@x", "source_start_s": 8.0, "seconds": 2.0}]}), encoding="utf-8")
        before, real = posted.read_bytes(), launch.load_posted
        topic = {"name": "a", "type": "crash", "posted": "2026-12-15", "rules": [{"all_words": ["car"]}]}
        for error in (launch.LaunchError("a bad rule"), index.StateError("it can't be read"), KeyboardInterrupt(), MemoryError()):
            for how, act in (("add_topic", lambda: bank.add_topic(topic, posted)),
                             ("posted", lambda: bank.mark_posted(str(folder), kind="discovery", **kw))):
                def breaks(path, *a, **k):
                    raise error
                launch.load_posted = breaks
                try:
                    act()
                    what = "no error"
                except BaseException as e:
                    what = type(e).__name__
                finally:
                    launch.load_posted = real
                left = [p.name for p in Path(tmp).iterdir() if p.name.endswith(".tmp")]
                got[type(error).__name__, how] = (what, left, posted.read_bytes() == before)
                for name in left:
                    (Path(tmp) / name).unlink()
    want = {"LaunchError": "BankError"}
    return (len(got) == 8 and all(v == (want.get(k[0], k[0]), [], True) for k, v in got.items())
            and not (shorts / footage_short.USED_FOOTAGE).exists()), got


@check
def dec15c_rejecting_a_moment_copies_the_bank_first_too():
    """Review #10: bank.py rejected writes _used_footage.json and the bank (and its page) but copied only the first. Both are
    in bank\\backups\\<time> now, byte for byte as they were, as bank.py posted does; and one that is refused copies nothing"""
    with tempfile.TemporaryDirectory() as tmp:
        lib, shorts, bdir = bank_of(tmp, {"GTA_20261119120000": crash_at(300)}, used={"shorts": []})
        b = build(lib, shorts, bdir, StandIn("Player's car crashes into a wall", crash=True))
        files = {footage_short.USED_FOOTAGE: shorts / footage_short.USED_FOOTAGE, bank.BANK_FILE: bdir / bank.BANK_FILE}
        before = {n: p.read_bytes() for n, p in files.items()}
        refused = stops(lambda: bank.mark_rejected("nope", "dull", shorts, bdir, quiet), "nope") and not (bdir / "backups").exists()
        bank.mark_rejected(b["moments"][0]["id"], "dull", shorts, bdir, quiet)
        changed = all(p.read_bytes() != before[n] for n, p in files.items())
        copies = {p.name: p.read_bytes() for p in (bdir / "backups").glob("*/*")}
    return refused and changed and copies == before, (refused, changed, sorted(copies))


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
