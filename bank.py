"""The content bank (PR 32): every usable moment of every GTA 6 recording, in one place, so footage stops being wasted.

  .venv\\Scripts\\python.exe bank.py build                 index what is new, mine everything, label, write the bank
  .venv\\Scripts\\python.exe bank.py build --reindex-nohud-since 2026-12-01 [--dry-run]
                                                           first index again the GTA 6 recordings of that day on that
                                                           went NO-HUD, each HUD layout tried first (Dec 10: the big
                                                           minimap); --dry-run only lists what it would do
  .venv\\Scripts\\python.exe bank.py build --reindex-all-since 2026-12-01 [--dry-run]
                                                           the same for every GTA 6 recording of that day on, read
                                                           with the HUD or not (Dec 11: after a change to how a
                                                           layout reads the minimap)
  .venv\\Scripts\\python.exe bank.py build --only STEM [STEM ...] [--dry-run]
                                                           index just these new files (Dec 16), then the bank as ever
  .venv\\Scripts\\python.exe bank.py build --marked-only [--dry-run]
                                                           index just the new saved clips, then the bank as ever
  .venv\\Scripts\\python.exe bank.py posted ID --name "what it was" [--words overpass jump] [--on 2026-11-24] [--url URL]
  .venv\\Scripts\\python.exe bank.py rejected ID [--why "dull"]
  .venv\\Scripts\\python.exe bank.py page                  write bank.html again (statuses read fresh)
  .venv\\Scripts\\python.exe bank.py migrate               once: give every entry of _used_footage.json a status

ID is the moment's id on the page (1119-135610-0469: the day, the recording's time, the second it starts). posted also
takes a finished Short's folder; one whose checks said NOT READY only with --posted-anyway. Nothing here uploads, moves
or deletes anything.

Saved clips (Dec 13, saved_clips.py): build also indexes the saved clips in C:\\AI\\gta\\marked that are their own
footage (part of no recording, by the times in the file names), 15 s or more, under their own names; a clip that is a
cut of a recording is read through that recording's index. --dry-run lists every saved clip and its origin.

What it writes, in C:\\AI\\gta\\bank:
  content_bank.json   every moment: id, recording, start and end, shelf, label, how sure the label is (or "unsure"),
                      payoff, score, status
  bank.html           the review page: a shelf each, best first, 3 pictures a moment
  raw\\<recording>.json   what the mining reads, kept so it is never measured again: loudness and picture change per half
                      second (clip.py's), and the GTA 6 HUD twice a second (stars, their look, heat icons)
The vision model's answers are already kept: one per sheet in the library's index.json, the raw replies in the library's
_cache. So mining again never asks the model about a frame it has seen.

How a moment is made (code, no model):
  1. Everything the saved data can show is an event with its own seconds (events_of): a crash, explosion, jump or fall;
     the wanted stars going up or all going; the heat icons or the stars' look changing; a chase, a shootout, a loud
     peak; people reacting or fighting; an animal or a find; a mechanic the HUD shows (a warning, a prompt, "crime
     reported"); the first boat, flight, swim, chase or beach of the recordings. Nothing is invented: a kind with no
     signal in the data (a robbery that succeeds, a character switch) has no event.
  2. Events next to each other become one moment inside one clean stretch (no cutscene, menu, phone or loading):
     10-30 s for an action or proof moment, 4-10 s for a list item. What is left of the clean footage is cut into the
     miner's own windows (launch.score_window, up to 30 s, 10 s or more), every one of them: there is no "3 per 10
     minutes" limit. The calm ones rank last.
  3. Its PEAK is the loudest second round its main event (the picture's biggest change where no sound stands out).
  4. Its LABEL is what the frames at the peak show (label_of): the safety question's answer for the 4 seconds round the
     peak (a saved one where there is one, else one new look), checked against the index's own line there and the HUD.
     When they don't agree the label is "unsure" and an impact it names doesn't count. M24 (_135610, 469-489 s) was a
     "crash" because a car hit the parked pickup 4 s before the moment's peak, which is a jump off an overpass.
  5. SHELF: "action" (an impact, a shootout, a chase), "proof" (it answers an experiment or shot-list question with
     something on screen), "list" (one short fact).
  6. An ANIMAL ATTACK or an AIRCRAFT TAKEN in it (payoffs.py, the owner, Nov 25) is a payoff of 2/3 where two checks agree:
     the index's line and the safety look. It changes no label, no peak and no seconds; a long moment with one is on the
     action shelf.

STATUS (status_of) comes from _used_footage.json's spans: new; rendered (a Short was made of it and not posted: still
offered, ranked after new ones); posted (locked); rejected (never offered again). Only posted and rejected footage is
locked.

Standard library only.
"""
import argparse
import concurrent.futures
import functools
import html
import inspect
import json
import math
import os
import re
import shutil
import sys
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

import clip
import fastff
import footage_short
import heavy
import index
import launch
import library
import payoffs
import preview
import safety
import saved_clips
import vlm

BANK = Path(os.environ.get("GTA_BANK", r"C:\AI\gta\bank"))
BANK_FILE, PAGE_FILE = "content_bank.json", "bank.html"
VERSION = 1
GAME = "gta6"
STEP = launch.STEP
SHELVES = {"action": "Action clips", "proof": "\"I tested it\" proof", "list": "List items"}
STATUSES = ("new", "rendered", "posted", "rejected")

# --- Moments ---
MAIN_MIN_S, LIST_MIN_S = 10.0, 4.0       # an action or proof moment, and a list item, are at least this long
MAIN_MAX_S, LIST_MAX_S = 30.0, 10.0
LEAD_S, TAIL_S = 5.0, 5.0                # round the events of an action or proof moment
LIST_LEAD_S, LIST_TAIL_S = 0.5, 0.5
GROUP_GAP_S = 3.0                        # events this close are one moment (two sheets next to each other: 0 s)
MAIN_GAP_S = 8.0                         # ...for the big kinds, whose footage round them would overlap anyway
GROUP_MAX_S = 20.0                       # ...up to this long; a longer chase is cut into parts
LOUD_ACT = 3.0                           # clip.py's action score at a peak that stands out on its own
SOUND_STANDS_OUT = 0.5                   # the loudest half second counts as a peak when its z-score reaches this
HEARD = 2.0                              # a crash or an explosion is loud: its peak's loudness z-score is this or more (Nov
                                         # 24, looked at by hand: the 9 real crashes 2.0-3.5, 4 wrong ones 0.1-1.8)
PEAK_ROOM_S = 1.0                        # the peak is looked for in the main event's own seconds, this much wider (the
                                         # small kinds: exactly in them)
HUD_ROOM_S = 3.0                         # ...and this far from a HUD change
HUD_NEAR_S = 4.0                         # a HUD change this close to the peak is what the peak shows
AT_PEAK_S = (0.75, 2.0)                  # "at the peak": the frames from this long before it to this long after it (an
                                         # impact is heard first; the picture of it follows within a second or two)
PEAK_BEFORE_S, PEAK_AFTER_S = 1.0, 3.0   # a new look at the peak: 4 frames, a second apart
IMPACT = ("crash", "explosion", "stunt")
HUD_KINDS = ("star rise", "stars lost", "heat icons", "star look")
SMALL = ("reaction", "discovery", "mechanic", "first look")
WEIGHT = {"crash": 5.0, "explosion": 5.0, "stunt": 5.0, "fall": 5.0, "star rise": 4.0, "stars lost": 4.0,
          "heat icons": 3.5, "star look": 3.5, "shooting": 3.0, "chase": 2.0, "loud": 1.5, "first look": 1.2,
          "reaction": 1.0, "discovery": 1.0, "mechanic": 1.0, "calm": 0.0}
EXTRA_POINTS = {"stars lost": 1.0, "heat icons": 1.0, "star look": 1.0, "reaction": 0.5, "discovery": 0.5,
                "mechanic": 0.5, "first look": 0.5}
NAMES = {"crash": "crash", "explosion": "explosion", "stunt": "jump or stunt", "fall": "jump or fall (stunt)",
         "star rise": "wanted stars go up", "stars lost": "wanted stars all go", "heat icons": "the heat icons change",
         "star look": "the stars change how they look", "shooting": "shootout", "chase": "police chase",
         "loud": "loud action", "reaction": "someone reacts", "discovery": "a find or an animal",
         "mechanic": "a mechanic the HUD shows", "first look": "first look", "calm": "a calm stretch",
         "on_foot": "on foot", "driving": "driving", "boat": "on a boat", "flying": "flying", "swimming": "swimming",
         "shootout": "on foot with a gun", "other": "something else"}


def words(text):
    return re.compile(r"\b(?:" + text + r")\b")


# What a line of the model's (index.json's "notable", the safety answer's "note") must say for a kind. Read only where
# the line doesn't deny it (library.positive_text). Set on the 1,710 lines of Nov 19-20: scenery words that came up all
# the time (reef, yacht, "altitude changes slightly", people dancing at a concert) are left out on purpose.
KIND_WORDS = {
    "shooting": words(r"shoots?|shooting|fir(?:es|ing)|gunfire|aims?|aiming|shot at|shootout"),
    "fall": words(r"falls?|fell|falling|tumbles?|knocked (?:down|over|off)|jumps? off|leaps?|passes out|passed out|"
                  r"collapses?|faints?|thrown (?:off|from)"),
    "reaction": words(r"reacts?|flees?|cowers?|hands up|screams?|argues?|fights?|fighting|attacks?|attacked|shoves?|"
                      r"punch\w*|yells?|shouts?|shouting|angry|startled|takes photo|gestures|threatens?"),
    "discovery": words(r"effig(?:y|ies)|carved|statues?|strange noises|haunted|treasure|doubloons|ruins|caves?|"
                       r"skeletons?|sharks?|alligators?|gators?|snakes?|manta rays?|boars?|jellyfish|parrots?|dolphins?|"
                       r"turtles?|eels?|dogs?|mural|metal detector|hidden"),
    "mechanic": words(r"heat warning|heat cleared|wanted description|crime reported|fuel low|low fuel|security warning|"
                      r"police pursuit notification|police warning|warning about|altitude warning|hotwir\w*|lockpick\w*|"
                      r"stolen|steals?|barbell|workout|squats?|wardrobe|pay 'n' spray|outfit purchase|buying gear|"
                      r"taxi call|repairs?|wasted|busted|haircut|tattoo"),
}
# A calm stretch's label is the index's activity when the look at its peak says it too.
ACTIVITY_WORDS = {"driving": words(r"driv\w*|rides?|riding|car|truck|suv|van|motor\w*|vehicle|pickup"),
                  "on_foot": words(r"walk\w*|runs?|running|stands?|standing|man|woman|player|character|men|people|two"),
                  "boat": words(r"boat|yacht|jet ski|ship|steer\w*|navigat\w*"),
                  "flying": words(r"fl(?:y|ies|ying)|planes?|biplane|helicopter|airplane|parachut\w*"),
                  "swimming": words(r"swim\w*|div\w*|underwater|water")}
# An experiment or shot-list question counts as answered on screen only with one of these events in the moment; a
# question with no entry here asks for a look, not an answer (a drive, a walk), so nothing proves it.
NEEDS = {"wanted-system": {"star rise", "stars lost", "star look"}, "police-chase": {"chase", "star rise"},
         "combat-weapons": {"shooting"}, "exploring-map": {"discovery"}, "heist-robbery": {"star rise", "shooting"},
         "stealing-cars": {"mechanic", "star rise"}, "cops-outfit-car-change": {"stars lost", "heat icons", "star look"},
         "big-chases": {"chase"}, "f2-lose-stars-car-swap": {"stars lost", "heat icons"},
         "f2-lose-stars-outfit": {"stars lost", "heat icons"}, "f2-hide-in-water": {"stars lost", "star rise", "chase"},
         "f4-first-car": {"first look"}, "f4-first-chase": {"first look", "chase"}, "f4-first-beach": {"first look"},
         "f4-first-switch": {"first look"}, "f1-police-chase": {"chase"}, "f1-losing-the-stars": {"stars lost"},
         "f1-night-rain-drive": {"star rise", "chase", "crash", "stunt", "fall"}, "f1-shootout": {"shooting"},
         "f1-sports-car": {"crash", "stunt", "chase", "loud"}, "f3-three-things-chase": {"chase"}}
# ...and some ask for something the index's lines must say, in the moment or this many seconds before it: without it the
# stars going away answers "lose the stars", not "does a new car (or an outfit) lose them?".
MUST_SAY = {"f2-lose-stars-car-swap": (words(r"exits?|enters?|gets? (?:in|into|out)|hotwir\w*|steals?|stolen|another (?:car|truck)"), 45.0),
            "f1-night-rain-drive": (words(r"night|nighttime|rain|rainy|raining"), 0.0),     # (not "train tracks")
            "f2-lose-stars-outfit": (words(r"outfits?|cloth\w*|wardrobe|changing room|mannequins?"), 60.0),
            "stealing-cars": (words(r"steals?|stolen|hotwir\w*|lockpick\w*|carjack\w*|pulls? .* out"), 20.0),
            "heist-robbery": (words(r"stores?|shops?|bank|counter|cashier|clerk|register|vault|robs?|robbery"), 20.0)}
FIRST = ("boat", "flying", "swimming", "chase", "driving", "beach")
RENDERED_COST = 2.0      # picker: a moment a Short was already rendered from (not posted) is worth this much less
TOUCH_S = 0.1            # picker: posted or rejected footage may reach this far into a moment (rounding); more keeps it out


class BankError(Exception):
    """The bank can't go on; the text says why and what to do."""


def log_line(m):
    print(m, flush=True)


BUILD_WAIT_S = 300.0     # a build at its end waits this long for another command to finish writing: hours were spent on it


def read_lengths(shorts_dir):
    """The lengths of the files a lock can be moved onto, asked of ffprobe and kept in memory (saved_clips.duration_of) for
    footage_short.locks, which reads them again with the records held. No record is read here: read in the moment another
    program replaces it, one can't be opened, and that ended a build at its last step (review of PR 64, #2)."""
    saved_clips.known_files(Path(shorts_dir).parent)


def holds_records(what):
    """A command that reads, changes and writes the owner's records (Known #9, Dec 15): heavy.records is held from its first
    read to its last write, so nothing another program writes meanwhile is lost. The files' lengths the lock checks need
    are read before that (read_lengths): the records are held for a few seconds only."""
    def wrap(fn):
        @functools.wraps(fn)
        def run(*args, **kw):
            given = inspect.signature(fn).bind(*args, **kw).arguments
            shorts_dir = given.get("shorts_dir") or launch.SHORTS_DIR
            read_lengths(shorts_dir)
            with heavy.records(shorts_dir, what, log=given.get("log", log_line)):
                return fn(*args, **kw)
        return run
    return wrap


def read_bank(bank_dir=None):
    """The bank, or None when there is none yet. One that is there and can't be read (cut short, locked, not a bank) is never
    no bank (G37 #10: a build then gave every moment a new id and wrote over it): index.StateError, and nothing is written."""
    path = Path(bank_dir or BANK) / BANK_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise index.StateError(f"{path} can't be read ({type(e).__name__}: {e}). Nothing was changed. Close what has it open, "
                               f"or put back the newest copy in {path.parent / 'backups'}, and try again") from None
    if not isinstance(data, dict) or not isinstance(data.get("moments"), list):
        raise index.StateError(f"{path} isn't a bank (no \"moments\" list). Nothing was changed. Put back the newest copy in "
                               f"{path.parent / 'backups'} and try again")
    return data


# --- The recordings and their saved data ---

def newest_clip_run(stem, shorts_dir, bank_dir):
    """The newest finished clip.py run of a recording (a folder with timeline.csv), in any /launch run or the bank."""
    found = [p.parent for base in (Path(shorts_dir).glob("launch-*/clip_runs"), [Path(bank_dir) / "clip_runs"])
             for root in base for p in (root / stem).glob("*/timeline.csv")]
    return max(found, key=lambda p: p.name, default=None)


def series_of(run, n):
    """(action score, loudness z-score, picture-change z-score) per half second of one clip.py run; zeros without one."""
    import csv
    loud, change = [0.0] * n, [0.0] * n
    if run is not None and (Path(run) / "timeline.csv").is_file():
        with open(Path(run) / "timeline.csv", newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))[:n]
        loud = [float(r["audio_z"]) for r in rows] + [0.0] * (n - len(rows))
        change = [float(r["visual_z"]) for r in rows] + [0.0] * (n - len(rows))
    return launch.action_series(run, n), loud, change


def raw_of(idx, rec, shorts_dir, bank_dir, hud6=None, log=log_line):
    """The recording's raw measurements (raw\\<stem>.json), made once and then read: clip.py's two series and the GTA 6
    HUD's close reading over every stretch with stars. Made again only when clip.py or the HUD was read anew."""
    stem, n = rec["stem"], rec["n"]
    path = Path(bank_dir) / "raw" / f"{stem}.json"
    run = newest_clip_run(stem, shorts_dir, bank_dir)
    key = {"clip_run": str(run) if run else None, "profile": rec["profile"], "indexed": idx.get("indexed"), "n": n}
    saved = index.read_json(path)
    if saved and saved.get("key") == key:
        return saved
    if saved and run is None and dict(saved.get("key") or {}, clip_run=None) == key:
        return saved                       # the run folder it came from is gone: what was measured stays
    act, loud, change = series_of(run, n)
    stretches, series, events = [], [], []
    if rec["mode"] == "hud":
        try:
            prof = clip.load_profile(rec["profile"])
        except clip.ProfileError:
            prof = None
        if prof is not None and getattr(prof, "star_method", "outline") == "gta6":
            import proof
            read = hud6 or proof.hud6
            for a, b in clip.runs([c > 0 for c in rec["count"]]):
                if b - a < launch.STAR_STRETCH_S:
                    continue
                part = read(rec["path"], a, b, prof)
                stretches.append([a, b])
                series += [list(x) for x in part]
                events += proof.hud6_events(part)
    saved = {"key": key, "stem": stem, "act": [round(x, 3) for x in act], "loud": loud, "change": change,
             "hud6": {"stretches": stretches, "series": series, "events": events}}
    index.write_json(path, saved)
    log(f"  raw data of {stem[-14:]} kept: {n} half seconds, {len(series)} HUD readings, {len(events)} HUD changes")
    return saved


def load_recs(lib_dir=None, shorts_dir=None, bank_dir=None, stems=None, hud6=None, log=log_line, game=GAME):
    """{stem: what mining reads} of every recording of the game in the library whose file is still there, in the order
    they were played. stems: only these."""
    lib_dir, bank_dir = Path(lib_dir or index.LIBRARY), Path(bank_dir or BANK)
    shorts_dir = Path(shorts_dir or launch.SHORTS_DIR)
    lib = index.read_library(lib_dir)
    out, offset = {}, 0.0
    names = sorted(lib.get("videos") or {}, key=lambda s: (re.findall(r"\d{14}", s) or [s])[-1])
    for stem in names:
        if stems is not None and stem not in stems:
            continue
        idx = index.read_index(lib_dir / stem / "index.json")
        if not idx or not Path(idx["video"]["path"]).is_file() or index.off_limits(idx["video"]["path"]):
            continue
        stale = saved_clips.stale_own_index(idx["video"]["path"])      # a saved clip that is a cut now (Dec 14)
        if stale:
            log(f"  {stem}: its own index is left out: {stale}")
            continue
        profile = idx["profile"]["name"]
        if library.game_of(profile) != game:         # (Dec 10: gta6_bigmap is GTA 6 too)
            continue
        idx["_dir"] = str(lib_dir / stem)
        mode = "nohud" if profile.endswith("_nohud") else "hud"
        n = math.ceil(idx["video"]["duration_s"] / STEP)
        rec = launch.recording_data(stem, idx, [0.0] * n, mode, offset)
        rec["raw"] = raw_of(idx, rec, shorts_dir, bank_dir, hud6, log)
        rec["act"] = list(rec["raw"]["act"])
        out[stem] = rec
        offset += idx["video"]["duration_s"]
    return out


def first_looks(recs):
    """{(stem, second): what}: the first boat, flight, swim, chase, drive (15 s or more) and beach of the recordings."""
    out, seen = {}, set()
    for rec in recs.values():
        for s in rec["idx"]["segments"]:
            a = s["activity"]
            if not s["never_use"] and a in FIRST and a not in seen and s["duration_s"] >= (15.0 if a == "driving" else 6.0):
                seen.add(a)
                out[(rec["stem"], s["start_s"])] = a
        for s in rec["sheets"]:
            if "beach" not in seen and re.search(r"\b(beach|sand)\b", library.positive_text(s.get("notable") or "")):
                seen.add("beach")
                out[(rec["stem"], s["t"])] = "beach"
    return out


# --- 1. Events ---

def kinds_in(text):
    """The kinds a line of the model's shows."""
    low = library.positive_text(text or "")
    kinds = {k for k, rx in KIND_WORDS.items() if rx.search(low)}
    # "avoids collision" is none; a wreck or wreckage is there before or after one (a diver's, burnt cars after a fight)
    hit = re.sub(r"avoid\w*\s+(?:a\s+|the\s+)?(?:collisions?|crash\w*)|wreck\w*", " ", text or "", flags=re.I)
    kinds |= launch.event_kinds(hit) & set(IMPACT)
    return kinds


def span_at(rec, t):
    """The clean stretch (guarded at both ends) the second t lies in, or None."""
    for a, b in rec["spans"]:
        if a <= t < b:
            lo, hi = a + launch.GUARD_S, b - launch.GUARD_S
            return (lo, hi, (a, b)) if hi - lo >= LIST_MIN_S else None
    return None


def parts(a, b, longest=GROUP_MAX_S):
    """a..b in equal parts of at most `longest` seconds."""
    k = max(1, math.ceil((b - a) / longest - 1e-9))
    return [(a + (b - a) * i / k, a + (b - a) * (i + 1) / k) for i in range(k)]


def events_of(rec, firsts=None):
    """Every event the saved data shows, in time order: [{"t0", "t1", "kind", "src", "text"}]. A HUD change has t0 =
    t1."""
    out = []

    def add(t0, t1, kind, src, text=""):
        out.append({"t0": round(t0, 2), "t1": round(t1, 2), "kind": kind, "src": src, "text": text})
    for s in rec["sheets"]:
        for k in sorted(kinds_in(s.get("notable")) - {"shooting"}):     # (a shootout is an index segment, below)
            add(s["t"], min(rec["duration_s"], s["t"] + rec["every"]), k, "index line", s["notable"])
    if rec["mode"] == "hud":
        for r in rec["rises"]:
            add(r["change_s"], r["change_s"], "star rise", "HUD", f"{r['stars_before']} to {r['stars_after']} stars")
        for r in rec["rises"]:
            later = [x["change_s"] for x in rec["rises"] if x["change_s"] > r["change_s"]]
            lost = launch.stars_lost(rec, r["change_s"], later[0] if later else rec["duration_s"])
            if lost:
                add(lost, lost, "stars lost", "HUD", "no stars left")
        for e in rec.get("raw", {}).get("hud6", {}).get("events", []):
            kind = {"heat": "heat icons", "star look": "star look"}[e["kind"]]
            add(e["at_s"], e["at_s"], kind, "HUD", f"{e['before']} to {e['after']}")
    for s in rec["idx"]["segments"]:
        if s["never_use"] or s["duration_s"] < 4.0:
            continue
        if s["activity"] == "chase":
            for a, b in parts(s["start_s"], s["end_s"]):
                add(a, b, "chase", "HUD" if str(s.get("decided_by", "")).startswith("hud") else "index", "")
        if s["activity"] == "shootout":
            for a, b in parts(s["start_s"], s["end_s"]):
                add(a, b, "shooting", "index", "")
    act = rec["act"]
    for i in range(1, len(act) - 1):
        if act[i] >= LOUD_ACT and act[i] >= max(act[max(0, i - 12):i + 13]):
            add(i * STEP, i * STEP, "loud", "sound and picture", f"action score {act[i]:.1f}")
    for (stem, t), what in (firsts or {}).items():
        if stem == rec["stem"]:
            add(t, min(rec["duration_s"], t + 10.0), "first look", "index", f"the first {what} of the recordings")
    return sorted(out, key=lambda e: (e["t0"], e["t1"], e["kind"]))


# --- 2. Moments ---

def groups_of(events, rec):
    """Events next to each other, in the same clean stretch, as lists: the big ones (an impact, the HUD, a chase ...)
    together, the small kinds (a reaction, a find, a mechanic) each on its own, so none hides another."""
    out, left = [], {"no clean footage": 0}
    families = {"main": [e for e in events if e["kind"] not in SMALL]}
    for k in SMALL:
        families[k] = [e for e in events if e["kind"] == k]
    for name, evs in families.items():
        group, gap = [], MAIN_GAP_S if name == "main" else GROUP_GAP_S
        for e in evs:
            span = span_at(rec, (e["t0"] + e["t1"]) / 2)
            if span is None:
                left["no clean footage"] += 1
                continue
            if group and (span[2] != group[0]["span"][2] or e["t0"] - max(x["t1"] for x in group) > gap
                          or e["t1"] - group[0]["t0"] > GROUP_MAX_S):
                out.append((name, group))
                group = []
            group.append(dict(e, span=span))
        if group:
            out.append((name, group))
    return out, left


def peak_of(rec, main):
    """(the peak second, how it was found): the loudest half second round the main event, or the picture's biggest
    change where no sound stands out, or the action score's best."""
    room = HUD_ROOM_S if main["t0"] == main["t1"] else 0.0 if main["kind"] in SMALL else PEAK_ROOM_S
    lo, hi, _ = main["span"]
    a, b = max(lo, main["t0"] - room), min(hi, main["t1"] + room)
    i0, i1 = int(a / STEP), max(int(a / STEP) + 1, min(rec["n"], int(math.ceil(b / STEP))))
    raw = rec.get("raw") or {}
    loud, change = raw.get("loud") or [0.0] * rec["n"], raw.get("change") or [0.0] * rec["n"]
    steps = range(i0, min(i1, rec["n"])) or range(max(0, min(i0, rec["n"] - 1)), rec["n"])
    best = max(steps, key=lambda i: (loud[i], rec["act"][i]))
    if loud[best] >= SOUND_STANDS_OUT:
        return round(best * STEP, 2), "loudest"
    best = max(steps, key=lambda i: (change[i], rec["act"][i]))
    if change[best] > 0:
        return round(best * STEP, 2), "most change"
    return round(main["t0"] if main["t0"] == main["t1"] else (main["t0"] + main["t1"]) / 2, 2), "the event itself"


def moment_id(stem, start):
    """1119-135610-0469: the day and time the recording started, and the moment's first second."""
    found = re.search(r"20\d{2}(\d{4})(\d{6})", stem)
    return (f"{found.group(1)}-{found.group(2)}" if found else stem[-14:]) + f"-{int(start):04d}"


def window_of(family, group, peak):
    """(start, end) of a moment round its events, inside its clean stretch; None when that has under LIST_MIN_S."""
    lo, hi, _ = group[0]["span"]
    t0, t1 = min(e["t0"] for e in group), max(e["t1"] for e in group)
    main = family == "main" or family == "first look"
    lead, tail, longest = (LEAD_S, TAIL_S, MAIN_MAX_S) if main else (LIST_LEAD_S, LIST_TAIL_S, LIST_MAX_S)
    a, b = max(lo, t0 - lead), min(hi, t1 + tail)
    if b - a > longest:
        a = min(max(a, peak - longest * 0.5), b - longest)
        b = a + longest
    need = MAIN_MIN_S if main else LIST_MIN_S
    if b - a < need:                                          # as long as the clean footage round it allows
        a, b = max(lo, min(a, b - need)), min(hi, max(b, a + need))
    return (round(a, 2), round(b, 2)) if b - a >= LIST_MIN_S - 1e-6 else None


def apart(found):
    """Two moments of the big kinds next to each other share no footage where both keep 10 s and their peak without it."""
    main = sorted((m for m in found if m["family"] == "main"), key=lambda m: m["peak_s"])
    for p, m in zip(main, main[1:]):
        if p["end_s"] <= m["start_s"] or p["peak_s"] >= m["peak_s"]:
            continue
        cut = (max(m["start_s"], p["peak_s"] + 1.0) + min(p["end_s"], m["peak_s"] - 1.0)) / 2
        if p["peak_s"] + 1.0 <= cut <= m["peak_s"] - 1.0:
            if cut - p["start_s"] >= MAIN_MIN_S:
                p["end_s"] = round(cut, 2)
            if m["end_s"] - max(cut, p["end_s"]) >= MAIN_MIN_S and m["start_s"] < p["end_s"]:
                m["start_s"] = p["end_s"]


def calm_windows(rec, taken):
    """The rest of the clean footage as the miner's own windows (launch.score_window: best first, up to 30 s, 10 s or
    more, every 2 s), apart from each other and from the moments already taken. Every one is kept."""
    free = []
    for a, b in rec["spans"]:
        lo, hi = a + launch.GUARD_S, b - launch.GUARD_S
        for x, y in sorted(taken):
            if y <= lo or x >= hi:
                continue
            if x - lo >= MAIN_MIN_S:
                free.append((lo, x, (a, b)))
            lo = max(lo, y)
        if hi - lo >= MAIN_MIN_S:
            free.append((lo, hi, (a, b)))
    out = []
    for lo, hi, span in free:
        todo = [(lo, hi)]
        while todo:
            x, y = todo.pop()
            if y - x < MAIN_MIN_S - 1e-6:
                continue
            length = min(MAIN_MAX_S, y - x)
            # a piece under 10 s that would be left over at an end goes into the window
            starts, s = [], x
            while s + length <= y + 1e-6:
                starts.append(s)
                s += launch.WINDOW_STEP_S
            a = max(starts, key=lambda s: (launch.score_window(rec, s, s + length)[0], -s))
            out.append((round(a, 2), round(a + length, 2), span))
            todo += [(x, a), (a + length, y)]
    return sorted(out)


def same_moment(m, o):
    """How much of the longer of two moments they share, when they are of one recording and kind (family); else 0."""
    if m["video"] != o.get("video") or m["family"] != o.get("family"):
        return 0.0
    longer = max(m["end_s"] - m["start_s"], o["end_s"] - o["start_s"], 1e-6)
    return launch.overlap(m["start_s"], m["end_s"], o["start_s"], o["end_s"]) / longer


def keep_ids(moments, old):
    """Ids that stay (PR 35): a moment on the seconds of one of the last bank (half of the longer one, the same recording and
    kind) has that one's id, whatever second it starts at now. Every other one gets its own, with a letter where another
    moment has it or had it (two recordings of the same second, a moment that is gone), so no id is ever two moments."""
    olds = [o for o in (old or {}).get("moments", []) if o.get("id")]
    by_video = {}
    for o in olds:
        by_video.setdefault(o.get("video"), []).append(o)
    pairs = sorted(((same_moment(m, o), k, o["id"]) for k, m in enumerate(moments) for o in by_video.get(m["video"], [])),
                   key=lambda x: (-x[0], x[1], x[2]))
    given, kept = {}, set()
    for share, k, name in pairs:
        if share >= 0.5 and k not in given and name not in kept:
            given[k] = name
            kept.add(name)
    taken = kept | {o["id"] for o in olds}
    letters = [""] + [a + b for a in ("", *"abcdefghijklmnopqrstuvwxyz") for b in "abcdefghijklmnopqrstuvwxyz"]
    for k, m in enumerate(moments):
        m["id"] = given[k] if k in given else next(m["id"] + x for x in letters if m["id"] + x not in taken)
        taken.add(m["id"])
    return moments


def mine_all(rec, firsts=None):
    """(moments, what was left out) of one recording: every event in a moment, none dropped but those with under 4 s of
    clean footage, and the rest of the clean footage as calm windows. Moments of different families may overlap (a list
    item inside a chase); two of the big kinds next to each other are kept apart where they can be."""
    moments = []
    groups, left = groups_of(events_of(rec, firsts), rec)
    left["under 4 s of clean footage"] = 0

    def put(family, main, kinds, a, b, peak, how, span, events):
        moments.append({"id": None, "video": rec["stem"], "path": rec["path"], "profile": rec["profile"],
                        "mode": rec["mode"], "start_s": a, "end_s": b, "span": [round(span[0], 2), round(span[1], 2)],
                        "family": family, "main": main, "kinds": kinds, "peak_s": min(max(peak, a), b), "peak_by": how,
                        "events": [{k: e[k] for k in ("t0", "t1", "kind", "src", "text")} for e in events]})
    for family, group in groups:
        main = max(group, key=lambda e: (WEIGHT[e["kind"]], -e["t0"]))
        peak, how = peak_of(rec, main)
        win = window_of(family, group, peak)
        if win is None:
            left["under 4 s of clean footage"] += 1
            continue
        twin = next((m for m in moments if family in SMALL and m["family"] in SMALL and "first look" not in
                     (family, m["family"]) and (m["start_s"], m["end_s"]) == win), None)
        if twin is not None:                # a reaction and a find on the very same seconds: one list item, both kinds
            twin["kinds"] = sorted(set(twin["kinds"]) | {e["kind"] for e in group})
            twin["events"] += [{k: e[k] for k in ("t0", "t1", "kind", "src", "text")} for e in group]
            continue
        put(family, main["kind"], sorted({e["kind"] for e in group}), *win, peak, how, group[0]["span"][2], group)
    apart(moments)
    for a, b, span in calm_windows(rec, [(m["start_s"], m["end_s"]) for m in moments if m["family"] == "main"]):
        peak, how = peak_of(rec, {"t0": a, "t1": b, "kind": "calm", "span": (a, b, span)})
        put("calm", "calm", [], a, b, peak, how, span, [])
    for m in moments:
        points, terms = launch.score_window(rec, m["start_s"], m["end_s"])
        for k in m["kinds"]:
            if k in EXTRA_POINTS:
                terms[k.replace(" ", "_")] = EXTRA_POINTS[k]
        m.update(id=moment_id(rec["stem"], m["start_s"]), terms=terms,
                 session_s=round(rec["offset_s"] + (m["start_s"] + m["end_s"]) / 2, 1),
                 score=round(sum(v for v in terms.values() if isinstance(v, (int, float))), 3),
                 mined_as=launch.category_of(terms) if m["family"] in ("main", "calm") else m["main"])
    taken = {}
    for m in sorted(moments, key=lambda m: (m["start_s"], -WEIGHT[m["main"]])):     # two ids the same second: a, b ...
        k = taken.setdefault(m["id"], 0)
        taken[m["id"]] += 1
        if k:
            m["id"] += chr(ord("a") + k)
    return sorted(moments, key=lambda m: m["start_s"]), left


# --- 3. The label: what the frames at the peak show ---

def saved_answers(cache_dir, stem, version=None):
    """The safety question's saved answers of a recording: [{"from_s", "to_s", "every_s", "answer"}] (vlm.cache_save's
    files)."""
    out = []
    folder = Path(cache_dir) / stem
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        entry = index.read_json(f) or {}
        fields, record = entry.get("fields") or {}, entry.get("record") or {}
        if (fields.get("prompt_version") == (version or safety.PROMPT_VERSION) and "from_ms" in fields
                and "band" not in fields and record.get("answer")):
            out.append({"from_s": fields["from_ms"] / 1000, "to_s": fields["to_ms"] / 1000,
                        "every_s": fields["every_s"], "answer": record["answer"]})
    return sorted(out, key=lambda s: s["from_s"])


def frames_at(s, peak):
    """How many of a sheet's frames lie at the peak (AT_PEAK_S)."""
    n = max(1, round((s["to_s"] - s["from_s"]) / s["every_s"]))
    return sum(1 for k in range(n) if peak - AT_PEAK_S[0] <= s["from_s"] + k * s["every_s"] <= peak + AT_PEAK_S[1])


def answers_at(answers, peak):
    """The saved answers with frames at the peak, the ones with most of them first; [] when they hold fewer than 2 frames
    there between them, or none after it."""
    here = [(frames_at(s, peak), s) for s in answers if s["every_s"] <= 1.0]
    here = sorted([x for x in here if x[0]], key=lambda x: (-x[0], abs((x[1]["from_s"] + x[1]["to_s"]) / 2 - peak)))
    after = any(s["to_s"] - s["every_s"] >= peak + 0.5 for _, s in here)
    return [s for _, s in here] if sum(n for n, _ in here) >= 2 and after else []


def look_at(m, answers, checker, work):
    """(the answers for the frames at the moment's peak, how many times the model was asked). A saved answer is used
    where there is one; else the safety question is asked once about the 4 seconds round the peak."""
    here = answers_at(answers, m["peak_s"])
    if here or checker is None:
        return here, 0
    a = max(0.0, m["peak_s"] - PEAK_BEFORE_S)
    before = checker.calls
    sheets = checker.look(m["path"], a, a + PEAK_BEFORE_S + PEAK_AFTER_S, 1.0, work)
    new = [{"from_s": s["from_s"], "to_s": s["to_s"], "every_s": 1.0, "answer": s["answer"]} for s in sheets if s["answer"]]
    answers += new
    return new, checker.calls - before


def looked_at(answers, a, b):
    """How many of the seconds a..b the saved answers' frames cover."""
    spans = sorted((max(a, s["from_s"]), min(b, s["to_s"])) for s in answers if s["every_s"] <= 1.0 and s["from_s"] < b and a < s["to_s"])
    total, end = 0.0, a
    for x, y in spans:
        total += max(0.0, y - max(x, end))
        end = max(end, y)
    return total


def payoff_events(rec, moments, answers, checker, work):
    """(the recording's animal attacks and taken aircraft that two checks agree on: payoffs.events; how many times the model was
    asked). Where the index says one and nobody has looked at its seconds, the safety question is asked about them once, if a
    moment has them: its answer is the second check."""
    before = checker.calls if checker is not None else 0
    for a, b in payoffs.need_looks(rec["sheets"], rec["every"]) if checker is not None else []:
        b = min(b, rec["duration_s"])
        if looked_at(answers, a, b) < b - a - 0.5 and any(m["start_s"] < b and a < m["end_s"] for m in moments):
            answers += [{"from_s": s["from_s"], "to_s": s["to_s"], "every_s": 1.0, "answer": s["answer"]}
                        for s in checker.look(rec["path"], a, b, 1.0, work) if s["answer"]]
    return payoffs.events(rec["sheets"], rec["every"], answers), (checker.calls - before if checker is not None else 0)


SEEN_AS = {"crash": "crash", "explosion": "explosion", "stunt": "stunt", "shooting": "shooting"}


def label_of(m, rec, sheets):
    """What the frames at the peak show: {"kind", "text", "sure", "confidence", "why", "mined_as"}.

    sheets: the safety answers for the frames at the peak. The kind comes from them and from the HUD at the peak, never
    from what the moment was mined as:
      crash, explosion, a vehicle's jump, shooting: the safety question ticks it there AND a line says it (its own note,
      or the index's line at the peak): neither a word nor a tick alone is enough (a truck "parked in an alleyway" was
      ticked as a crash); several looks there: the ones with most of the frames; a crash and an explosion must also be
      HEARD there (PR 35: sound nobody measured is not heard);
      the stars, the heat icons: the HUD itself changes within 4 s of the peak (read by code);
      a fall, a reaction, a find, a mechanic: the safety note says it AND the index's own line there says it (two
      separate looks, different frames); a chase: the HUD shows stars at the peak while driving.
    Where none of these holds, or the note says something the other look doesn't, the label is "unsure". A crash or an
    explosion that isn't heard, or any impact that is only ticked, leaves the peak in doubt (PR 35): another impact, a fall,
    shooting or a HUD change there may still name it, nothing softer may (someone reacts, a chase, a first look)."""
    peak = m["peak_s"]
    notes = [s["answer"]["note"] for s in sheets]
    # several looks at the same seconds may disagree: what the looks with most of the frames there say counts
    weight = [(max(1, frames_at(s, peak)), s["answer"]) for s in sheets]
    seen = {k for k, q in SEEN_AS.items() if sum(w for w, a in weight if a.get(q)) * 2 >= sum(w for w, _ in weight) > 0}
    said = set().union(*[kinds_in(n) for n in notes]) if notes else set()
    lines = [s["notable"] for s in rec["sheets"] if s["t"] - 1.0 <= peak < s["t"] + rec["every"] + 1.0]
    line_kinds = set().union(*[kinds_in(x) for x in lines]) if lines else set()
    hud = {e["kind"]: e for e in m["events"] if e["kind"] in HUD_KINDS and abs(e["t0"] - peak) <= HUD_NEAR_S}
    text = notes[0] if notes else (lines[0] if lines else "")
    out = {"mined_as": m["mined_as"], "text": text, "note": notes[0] if notes else None,
           "line": lines[0] if lines else None}

    def is_(kind, confidence, why):
        return dict(out, kind=kind, name=NAMES.get(kind, kind), sure=True, confidence=confidence, why=why)
    if not sheets and not hud:
        return dict(out, kind="unsure", name="unsure", sure=False, confidence=0.0,
                    why="the frames at its peak have not been looked at yet")

    def telling(k):
        """The note of a look that shows k, else the index's line that says it, else the first note."""
        ticked = [s["answer"]["note"] for s in sheets if s["answer"].get(SEEN_AS.get(k, ""))]
        return next((n for n in ticked + notes if k in kinds_in(n)),
                    next((x for x in lines if k in kinds_in(x)), text))
    doubt, i = [], min(rec["n"] - 1, int(peak / STEP))
    loud = (rec.get("raw") or {}).get("loud") or []
    z = max(loud[max(0, i - 1):i + 2], default=0.0)
    for k in IMPACT:
        if k in seen and (k in said or k in line_kinds) and k != "stunt" and z < HEARD:
            doubt.append(f"the look at the peak and a line say {safety.SEEN[k]}, but "
                         + (f"nothing that loud is heard there (loudness {z:.1f}, a real one {HEARD:g} or more): look" if any(loud)
                            else "its sound was never measured (no clip.py run): look"))
        elif k in seen and (k in said or k in line_kinds):
            both = k in said and k in line_kinds
            return dict(is_(k, 0.95 if both else 0.85, f"the peak's frames show {safety.SEEN[k]}"
                            + (" and both lines say so" if both else "")), text=telling(k))
        elif k in seen:
            doubt.append(f"the look at the peak ticks {safety.SEEN[k]}, but its own note doesn't say so: \"{text}\"")
    if "fall" in said and "fall" in line_kinds:
        return dict(is_("fall", 0.8, "both looks at the peak (the safety note and the index's line) see a fall or a jump; no "
                                     "crash, explosion or vehicle in the air is seen there"), text=telling("fall"))
    if "shooting" in seen and ("shooting" in said or "shooting" in line_kinds):
        return dict(is_("shooting", 0.9, "the peak's frames show shooting"), text=telling("shooting"))
    for k in HUD_KINDS:
        if k in hud:
            got = is_(k, 1.0, f"the HUD changes at {launch.hms(hud[k]['t0'])} ({hud[k]['text']})")
            return dict(got, name=f"{NAMES[k]} ({hud[k]['text']})")
    if doubt:
        return dict(out, kind="unsure", name="unsure", sure=False, confidence=0.4, why=doubt[0])
    for k in ("reaction", "discovery", "mechanic"):
        if k in m["kinds"] and k in said and k in line_kinds:
            return is_(k, 0.7, "both looks at the peak say it")
    seg = next((s for s in rec["idx"]["segments"] if s["start_s"] <= peak < s["end_s"]), None)
    if seg is not None and seg["activity"] == "chase" and rec["count"][i]:
        return is_("chase", 0.9, f"the HUD shows {rec['count'][i]} star(s) at the peak while driving")
    if m["main"] == "first look" and seg is not None:
        what = m["events"][0]["text"]
        ok = seg["activity"] in what or ("beach" in what and any("beach" in x.lower() for x in notes))
        if ok:
            return is_("first look", 0.7, what)
    if m["main"] == "calm" and sheets and seg is not None:
        rx = ACTIVITY_WORDS.get(seg["activity"])
        if rx is not None and any(rx.search(library.positive_text(x)) for x in notes):
            return is_(seg["activity"], 0.6, "the index's activity there, and the look at the peak says it too")
    if not sheets:
        why = "the frames at its peak have not been looked at yet"
    elif m["main"] == "calm":
        why = f"nothing clear at its peak: \"{text}\""
    elif m["main"] in ("loud",):
        why = "loud, but the frames at the peak show no clear event"
    else:
        why = (f"it was mined as {NAMES.get(m['main'], m['main'])}, but the frames at its peak don't show that: "
               f"\"{text}\"")
    return dict(out, kind="unsure", name="unsure", sure=False, confidence=0.3 if sheets else 0.0, why=why)


def impact_of(m):
    """The impact a moment's sure label names, in the picker's words (a fall counts as a stunt), or None."""
    label = m.get("label") or {}
    kind = "stunt" if label.get("kind") == "fall" else label.get("kind")
    return kind if label.get("sure") and kind in IMPACT else None


def set_label(m, rec, sheets):
    """The moment's label from its peak, its points and its payoff with it: an impact counts only where the peak's
    frames show it; a fall both looks see counts as a stunt (as the owner posted M24)."""
    label = label_of(m, rec, sheets)
    terms = dict(m["terms"])
    for k in IMPACT:
        terms.pop(k, None)
    impact = impact_of({"label": label})
    if impact:
        terms[impact] = launch.EVENTS[impact][0]
    for e in m.get("payoff_events", []):           # an animal attack or an aircraft taken, where two checks agree
        terms[payoffs.TERM[e["kind"]]] = payoffs.POINTS
    if label["sure"] and label["kind"] in ("stars lost", "heat icons", "star look"):
        terms["hud6"] = 1.0                        # a HUD change, as the topic candidates count it
    if terms.get("activity_label") == "shootout" and not (label["sure"] and label["kind"] == "shooting"):
        terms.pop("activity", None)
        terms.pop("activity_label", None)
    if terms.get("police") and not terms.get("stars") and sheets and not any(s["answer"].get("police") for s in sheets):
        terms.pop("police")
    m["label"], m["terms"] = label, terms
    m["score"] = round(sum(v for v in terms.values() if isinstance(v, (int, float))), 3)
    m["category"] = impact or ((payoffs.kind_of(terms) or launch.category_of(terms)) if m["family"] in ("main", "calm")
                               else m["main"])
    tier, name, why = launch.payoff_strength(dict(m, point=None))
    m["payoff"] = {"tier": tier, "label": name, "why": why}
    m["subtitles"] = any(s["answer"].get("subtitles") for s in sheets)
    return m


def blocked(m, rec, sheets):
    """Why the moment can't be used at all, from the frames at its peak and the index's lines, or []: a phone, a menu, a
    cutscene, a loading screen (in frames that lie in the moment: a saved look may reach past its end); a child near
    violence, a body with blood (safety.never_shown). The whole footage is checked again before anything is picked."""
    frames = [dict(s, file="", error=None) for s in sheets]
    inside = [s for s in frames if m["start_s"] - 1.0 <= s["from_s"] and s["to_s"] - s["every_s"] <= m["end_s"]]
    inside = safety.dark_not_black(inside, rec["path"])[0]      # night gameplay isn't a loading or black screen (Dec 17)
    why = [what for _, _, what in safety.found(inside, safety.BLOCKING)]
    return list(dict.fromkeys(why)) + safety.never_shown(rec, frames, m["start_s"], m["end_s"])


# --- 4. Questions and shelves ---

def questions(recs, shotlist=None):
    """Every experiment and shot-list topic as {"id", "kind", "question", "rows": [(stem, from, to)]}: where its library
    query matches."""
    data = shotlist if shotlist is not None else library.load_shotlist()
    indexes = [r["idx"] for r in recs.values()]
    out = []

    def rows_of(query):
        try:
            rows = library.find(indexes, **query)
        except library.LibraryError:
            return []
        got = []
        for r in rows:
            hits = r.get("text_hits") or []
            got += [(r["video"], h["t"], h["t"] + 6.0) for h in hits] if hits else [(r["video"], r["start_s"], r["end_s"])]
        return got
    for t in data.get("topics", []):
        out.append({"id": t["id"], "kind": "topic", "question": t["title"],
                    "rows": [x for s in t["shots"] for x in rows_of(s["query"])]})
    for e in data.get("experiments", []):
        rows = rows_of(e["query"])
        if e["id"] == "f2-hide-in-water":            # only with stars showing: without them nobody is hiding
            rows = [r for r in rows if any(recs[r[0]]["count"][int(r[1] / STEP):int(r[2] / STEP)])]
        if e["id"].startswith("f4-first"):           # a first look is the first one only
            rows = rows[:1]
        out.append({"id": e["id"], "kind": "experiment", "question": e["try"], "rows": rows})
    return out


def answers_question(m, qs, rec):
    """The questions this moment answers on screen: the query matches its seconds (half of them, or 4 s), one of the
    question's events (NEEDS) is in it, and the lines say what it asks for (MUST_SAY). Experiments first. An impact or a
    shooting counts only where the moment's own label is sure of it, and a line that names one it isn't sure of proves
    nothing (PR 35): what it was mined as is a word nobody checked."""
    out = []
    kinds = (set(m["kinds"]) - {*IMPACT, "fall", "shooting"}) | {m["label"]["kind"]}
    for q in qs:
        need = NEEDS.get(q["id"])
        if not need or not need & kinds:
            continue
        if q["id"] in MUST_SAY:
            rx, before = MUST_SAY[q["id"]]
            if not any(rx.search(library.positive_text(s["notable"])) for s in rec["sheets"]
                       if launch.overlap(m["start_s"] - before, m["end_s"], s["t"], s["t"] + rec["every"]) > 0
                       and not launch.unverified_in(m, s, rec["every"])):
                continue
        share = max((launch.overlap(m["start_s"], m["end_s"], a, b) for v, a, b in q["rows"] if v == m["video"]), default=0.0)
        if share >= min(4.0, 0.5 * (m["end_s"] - m["start_s"])):
            out.append({"id": q["id"], "kind": q["kind"], "question": q["question"]})
    return sorted(out, key=lambda q: q["kind"])


def shelf_of(m):
    """"action" (a clear impact at the peak, an animal attack or an aircraft taken, a shootout, a chase or loud action that
    answers no question), "proof" (a question answered on screen, 10 s or more), else "list"."""
    long = m["end_s"] - m["start_s"] >= MAIN_MIN_S - 1e-6
    kind, sure = m["label"]["kind"], m["label"]["sure"]
    if m["family"] in SMALL and m["family"] != "first look":
        return "list"                              # (the impact next to a reaction or a find is a moment of its own)
    if long and (m.get("payoff_events") or sure and kind in ("crash", "explosion", "stunt", "fall", "shooting")):
        return "action"
    if m["family"] == "calm":
        return "list"
    if long and m.get("questions") and m["family"] in ("main", "first look"):
        return "proof"
    if not sure and m["main"] in (*IMPACT, "fall", "shooting"):
        return "list"                              # an impact or shooting its own peak doesn't show (PR 35): look first
    if long and m["family"] == "main" and (kind in ("chase", "star rise", "stars lost", "heat icons", "star look")
                                           or "loud" in m["kinds"] or "shooting" in m["kinds"] or "chase" in m["kinds"]
                                           or set(m["kinds"]) & (set(IMPACT) | {"fall"})):
        return "action"
    return "list"


# --- 5. Statuses ---

def status_spans(shorts_dir=None):
    """{"posted" | "rendered" | "rejected": [(stem, from, to, name)]} from _used_footage.json. An entry with no status
    counts as posted (locked): only an explicit "rendered" unlocks footage."""
    used = footage_short.locks(shorts_dir or launch.SHORTS_DIR)        # matched by gameplay time (Dec 14)
    out = {"posted": [], "rendered": [], "rejected": []}
    for s in used["shorts"]:
        key = "posted" if footage_short.locked(s) else "rendered"
        out[key] += [(v, float(a), float(b), s.get("name")) for v, a, b in s.get("spans", [])]
    for s in used.get("rejected", []):
        out["rejected"] += [(v, float(a), float(b), s.get("id")) for v, a, b in s.get("spans", [])]
    return out


def status_of(m, spans):
    """(status, the entry it comes from). Posted or rendered: half a second or more of the moment was shown. Rejected:
    half of it lies in a rejected moment (its neighbours stay free)."""
    def shared(rows):
        return [(launch.overlap(m["start_s"], m["end_s"], a, b), name) for v, a, b, name in rows if v == m["video"]]
    length = max(1e-6, m["end_s"] - m["start_s"])
    for status, least in (("posted", 0.5), ("rejected", 0.5 * length), ("rendered", 0.5)):
        rows = [(x, name) for x, name in shared(spans[status]) if x >= least]
        if rows:
            return status, max(rows, key=lambda r: r[0])[1]
    return "new", None


def refresh(bank, shorts_dir=None):
    """Every moment's status, read fresh from _used_footage.json."""
    spans = status_spans(shorts_dir)
    for m in bank["moments"]:
        m["status"], m["status_from"] = status_of(m, spans)
    bank["totals"] = totals(bank)
    return bank


# --- 6. The bank ---

def rank_key(m):
    """Best first: payoff, a sure label before an unsure one, new before rendered before the locked ones, points."""
    return (quiet(m), -m["payoff"]["tier"], not m["label"]["sure"], STATUSES.index(m.get("status", "new")), -m["score"],
            m["id"])


def covered_s(moments):
    """The seconds of recordings the moments cover, overlaps counted once."""
    total = 0.0
    for video in {m["video"] for m in moments}:
        end = -1.0
        for a, b in sorted((m["start_s"], m["end_s"]) for m in moments if m["video"] == video):
            total += max(0.0, b - max(a, end))
            end = max(end, b)
    return total


def totals(bank):
    ms = bank["moments"]
    return {"moments": len(ms), "covered_s": round(covered_s(ms), 1),
            "recorded_s": round(sum(r["duration_s"] for r in bank["recordings"]), 1),
            "shelves": {k: sum(1 for m in ms if m["shelf"] == k) for k in SHELVES},
            "calm": sum(1 for m in ms if quiet(m)), "covered_without_calm_s": round(covered_s([m for m in ms if not quiet(m)]), 1),
            "unsure": {k: sum(1 for m in ms if m["shelf"] == k and not m["label"]["sure"]) for k in SHELVES},
            "statuses": {s: sum(1 for m in ms if m.get("status") == s) for s in STATUSES}}


def frame_at(rec, t):
    """(sheet's file name, which of its 4 frames) that shows second t: the index's own pictures, so no ffmpeg."""
    every = rec["every"]
    k = max(0, min(len(rec["idx"].get("sheets", [])) - 1, int(t / every)))
    sheet = rec["idx"]["sheets"][k] if rec["idx"].get("sheets") else {"t": 0.0}
    return index.frame_name(sheet["t"]), min(3, max(0, int((t - sheet["t"]) / (every / 4))))


def quiet(m):
    """A calm stretch with nothing in it: at the bottom of the page, folded away."""
    return m["family"] == "calm" and m["shelf"] == "list"


def pictures(m, rec):
    """3 pictures: the moment's start, its peak and its end."""
    out = []
    for t in (m["start_s"] + 0.3, m["peak_s"], max(m["start_s"], m["end_s"] - 0.8)):
        name, frame = frame_at(rec, t)
        out.append({"t": round(t, 1), "sheet": name, "frame": frame})
    return out


def make_moments(recs, checker=None, cache_dir=None, work=None, shotlist=None, log=log_line):
    """(every moment of these recordings, labelled and shelved; those that may not be shown, with why; what was left out;
    model calls). Reads only saved data, but for a peak nobody has looked at (checker None: those stay unsure)."""
    cache_dir = Path(cache_dir or index.LIBRARY / "_cache")
    firsts = first_looks(recs)
    qs = questions(recs, shotlist)
    moments, dropped, left, calls, t0 = [], [], {}, 0, time.perf_counter()
    for n, rec in enumerate(recs.values(), 1):
        found, out = mine_all(rec, firsts)
        for k, v in out.items():
            left[k] = left.get(k, 0) + v
        answers = saved_answers(cache_dir, rec["stem"])
        looked = [look_at(m, answers, checker, work) for m in found]
        rec["payoff_events"], asked = payoff_events(rec, found, answers, checker, work)
        asked += sum(c for _, c in looked)
        for m, (sheets, _) in zip(found, looked):
            mine = [e for e in rec["payoff_events"] if payoffs.holds(m, e)]
            if mine:
                m["payoff_events"] = mine
            why = blocked(m, rec, sheets)
            if why:
                dropped.append({"id": m["id"], "video": m["video"], "start_s": m["start_s"], "end_s": m["end_s"],
                                "why": why})
                continue
            set_label(m, rec, sheets)
            m["questions"] = answers_question(m, qs, rec)
            m["shelf"] = shelf_of(m)
            m["pictures"] = pictures(m, rec)
            moments.append(m)
        calls += asked
        log(f"  {n}/{len(recs)} {rec['stem'][-14:]}: {len(found)} moments, {asked} new look(s) at a peak, "
            f"{time.perf_counter() - t0:.0f} s so far")
    return moments, dropped, left, calls


def build(lib_dir=None, shorts_dir=None, bank_dir=None, checker=None, shotlist=None, stems=None, hud6=None,
          recs=None, log=log_line):
    """Mine every recording, label, shelve, read the statuses, write content_bank.json and bank.html. Returns the bank."""
    lib_dir, bank_dir = Path(lib_dir or index.LIBRARY), Path(bank_dir or BANK)
    shorts_dir = Path(shorts_dir or launch.SHORTS_DIR)
    bank_dir.mkdir(parents=True, exist_ok=True)
    old = read_bank(bank_dir)                      # (first: a damaged one stops the build before any mining)
    recs = recs if recs is not None else load_recs(lib_dir, shorts_dir, bank_dir, stems, hud6, log)
    moments, dropped, left, calls = make_moments(recs, checker, lib_dir / "_cache", bank_dir / "peaks", shotlist, log)
    if not moments and (old["moments"] if old else (bank_dir / BANK_FILE).exists()):
        raise launch.LaunchError(f"no recording of the library gave any moments, so {bank_dir / BANK_FILE} was left as it is "
                                 f"({len(old['moments']) if old else 'some'} moments). Are the recordings still where they were "
                                 "indexed from?")
    keep_ids(moments, old)
    texts = [launch.moment_text(recs[m["video"]], m) for m in moments]
    bank = {"version": VERSION, "built": datetime.now().isoformat(timespec="seconds"), "library": str(lib_dir),
            "recordings": [{"stem": r["stem"], "path": r["path"], "duration_s": round(r["duration_s"], 2),
                            "mode": r["mode"], "profile": r["profile"],
                            "usable_s": round(sum(b - a for a, b in r["spans"]), 1)} for r in recs.values()],
            "moments": moments, "never_used": dropped + kept_never_used(old, recs, lib_dir, log), "left_out": left,
            "vision_calls": calls}
    read_lengths(shorts_dir)
    # The posted topics and the statuses are read and the bank written with the records held (Dec 15), and only that:
    # bank.py posted never waits for the mining above, and what it wrote meanwhile is in this bank
    with heavy.records(shorts_dir, "bank.py build", BUILD_WAIT_S, log=log):
        posted = launch.load_posted(launch.POSTED_FILE, log=log)
        for m, text in zip(moments, texts):
            m["repeats"] = launch.topic_repeats(m, posted, text)[1]
        refresh(bank, shorts_dir)
        bank["moments"].sort(key=rank_key)
        if old is not None:                        # (G37 #10) the bank it replaces is kept: bank\backups\<time>
            backup([bank_dir / BANK_FILE, bank_dir / PAGE_FILE], bank_dir)
        write(bank, bank_dir)
        log(f"Bank: {bank['totals']['moments']} moments in {bank_dir / BANK_FILE}")
        footage_short.warn_long_locks(shorts_dir, log)
    return bank


def kept_never_used(old, recs, lib_dir, log=log_line):
    """The last bank's never-shown moments (a child near guns, a body with blood ...) of the recordings that can't be mined
    now but are still in the library: their file has left input (Gemini #2, Dec 15: every build dropped them, and a saved
    clip of that recording, which the lock checks match to it by time, could then show them). Not those of a saved clip
    that is a cut now of a recording this build has mined (recs): the recording's own cover them. Those of a clip with no
    place now, or a cut of a recording with no index in this build, are kept (review of PR 64, #1)."""
    videos = index.read_library(lib_dir).get("videos") or {}
    out, covered = [], {}
    for n in (old or {}).get("never_used") or []:
        stem = n.get("video")
        if stem in recs or stem not in videos:
            continue
        path = (videos[stem] or {}).get("video")
        if stem not in covered:
            covered[stem] = bool(path and Path(path).is_file() and saved_clips.cut_of(path) in recs)
        if not covered[stem]:
            out.append(n)
    if out:
        log(f"  {len(out)} never-shown moment(s) kept of {len({n['video'] for n in out})} recording(s) or saved clip(s) this "
            "build can't mine")
    return out


@holds_records("bank.py page")
def page_command(bank_dir=None, shorts_dir=None, log=log_line):
    """bank.py page: bank.html again with today's statuses (and a WARNING for an entry that locks too much)."""
    bank = read_bank(bank_dir)
    if not bank:
        raise BankError("there is no bank yet: run bank.py build")
    log(str(write(refresh(bank, shorts_dir), bank_dir)))
    footage_short.warn_long_locks(shorts_dir or launch.SHORTS_DIR, log)


def write(bank, bank_dir=None):
    bank_dir = Path(bank_dir or BANK)
    index.write_json(bank_dir / BANK_FILE, bank)
    return index.write_text(bank_dir / PAGE_FILE, page_text(bank, bank_dir))      # whole or not at all (Dec 15)


def new_recordings(input_dir=None, lib_dir=None):
    """The GTA 6 recordings in the input folder that have no index yet, oldest first."""
    lib = index.read_library(lib_dir or index.LIBRARY)
    out = []
    for v in sorted(Path(input_dir or launch.INPUT).glob(launch.GAME_FILES[GAME] + "*")):
        if v.suffix.lower() in index.VIDEO_EXTS and v.stem not in (lib.get("videos") or {}) and not index.off_limits(v):
            out.append(v)
    return out


def gta_root(input_dir=None, root=None):
    """The folder the saved clips' marked folder is in (and whose input folder their recordings are in): root, else the
    input folder's own (C:\\AI\\gta\\input: C:\\AI\\gta), else C:\\AI\\gta."""
    import make_short
    return Path(root) if root else Path(input_dir).parent if input_dir else Path(make_short.GTA_ROOT)


def saved_clip_rows(input_dir=None, lib_dir=None, root=None):
    """saved_clips.survey of the marked folder (Dec 13): every saved clip, its origin, and whether a build indexes it."""
    import saved_clips
    return saved_clips.survey(gta_root(input_dir, root), Path(lib_dir or index.LIBRARY), launch.MIN_RECORDING_S,
                              launch.GAME_FILES[GAME])


def plain_stem(name):
    """A file's name without its video ending ("X.webm" is X)."""
    return name[:-len(Path(name).suffix)] if Path(name).suffix.lower() in index.VIDEO_EXTS else name


def to_index(input_dir=None, lib_dir=None, root=None, only=None, marked_only=False):
    """What a build indexes: ([new recordings of 15 s or more], [rows of saved_clip_rows, the saved clips of the owner's own
    footage], {stem: seconds}). only: just those files (Dec 16), by name; a BankError says why for each one that can't be
    indexed, and then none is. marked_only: just the saved clips."""
    lib_dir = Path(lib_dir or index.LIBRARY)
    new = {v.stem: v for v in new_recordings(input_dir, lib_dir)}
    wanted = None if only is None else {plain_stem(n) for n in only}
    durations = {s: launch.probe_duration(v) for s, v in new.items() if not marked_only and (wanted is None or s in wanted)}
    rows = {r["clip"]: r for r in saved_clip_rows(input_dir, lib_dir, root)}
    recs = [new[s] for s in durations if durations[s] >= launch.MIN_RECORDING_S]
    clips = [r for s, r in rows.items() if r["index"] and s not in durations and (wanted is None or s in wanted)]
    if wanted is not None:
        fine = {v.stem for v in recs} | {r["clip"] for r in clips}
        bad = [f"{s}: {why_not(s, durations.get(s), rows.get(s), input_dir, lib_dir, root)}" for s in sorted(wanted - fine)]
        if bad:
            raise BankError("--only can't index " + "; ".join(bad))
    durations.update({r["clip"]: r["duration_s"] for r in clips})
    return recs, clips, durations


def why_not(stem, seconds, row, input_dir, lib_dir, root):
    """Why --only can't index the file called stem: its length as a new recording (seconds), or its row as a saved clip."""
    if stem in (index.read_library(lib_dir).get("videos") or {}):
        return "it is already indexed"
    if seconds is not None:
        return f"it is {seconds:.1f} s long, under {launch.MIN_RECORDING_S:g} s"
    folder = Path(input_dir or launch.INPUT)
    found = [folder / f"{stem}{e}" for e in index.VIDEO_EXTS if (folder / f"{stem}{e}").is_file()]
    if not found and row:
        found = [Path(row["path"])]
    if not found:
        return f"no new recording of that name in {folder}, nor a saved clip in {gta_root(input_dir, root) / 'marked'}"
    if index.off_limits(found[0]):
        return "it is held out: never opened"
    if not found[0].name.startswith(launch.GAME_FILES[GAME]):
        return f"it is not a GTA 6 file (its name doesn't start with {launch.GAME_FILES[GAME]!r})"
    if row and row["kind"] == "cut":
        return f"it is a cut of {row['recording']} from {row['from_s']:g} s: that recording's index is used"
    if row and row["kind"] == "none":
        return f"it has no origin: {row['why']}"
    if row and row["duration_s"] is not None and row["duration_s"] < launch.MIN_RECORDING_S:
        return f"it is {row['duration_s']:.1f} s long, under {launch.MIN_RECORDING_S:g} s"
    return "its length can't be read"


def index_new(input_dir=None, lib_dir=None, bank_dir=None, log=log_line, index_video=None, clip_runner=None,
              guided_run=None, check=True, root=None, only=None, marked_only=False):
    """Index the GTA 6 recordings that have no index, the way /launch prepare does (the HUD checked against the model,
    NO-HUD where it can't be trusted), but with every HUD layout of the game tried before NO-HUD (index_layouts), with
    clip.py alongside. One under 15 s is left out. Since Dec 13 the saved clips in the marked folder that are their own
    footage (part of no recording: saved_clips) are indexed with them, the same way, under their own names; a saved clip
    that is a cut of a recording is not (its recording's index is read at the offset). only, marked_only: just those
    files, or just the saved clips (to_index, Dec 16). Returns [{"recording", "duration_s", "mode", "profile",
    "vision_calls", "seconds"}] ("saved_clip": true on a saved clip's)."""
    lib_dir, bank_dir = Path(lib_dir or index.LIBRARY), Path(bank_dir or BANK)
    recs, clips, durations = to_index(input_dir, lib_dir, root, only, marked_only)
    todo = recs + [Path(r["path"]) for r in clips]
    saved = {r["clip"] for r in clips}
    if not todo:
        log("No new saved clips to index." if marked_only else "No new recordings to index.")
        return []
    if check:
        launch.preflight(index.MODEL, log)
    choice = launch.choose_profile(GAME, GAME, todo, durations, launch.GAMES[GAME]["slots"], log, guided_run)
    log(f"Indexing {len(todo) - len(clips)} new recording(s)"
        + (f" and {len(clips)} saved clip(s) of your own footage" if clips else "")
        + f", {sum(durations[v.stem] for v in todo) / 60:.1f} min, with {choice['profile']}: {choice['why']}")
    runner = clip_runner or (lambda v, p: launch.run_clip(v, p, bank_dir / "clip_runs", bank_dir / "logs"))
    pool, out = concurrent.futures.ThreadPoolExecutor(max_workers=1), []
    try:
        # (clip.py's loudness and picture change, all the bank reads of it, don't depend on the profile it runs with)
        jobs = [pool.submit(runner, v, choice["profile"]) for v in todo]
        for v in todo:
            t = time.perf_counter()
            idx, mode, _, used = index_layouts(v, choice, GAME, index.EVERY_S, lib_dir, None,
                                               index_video or index.index_video, log)
            out.append({"recording": v.stem, "duration_s": round(durations[v.stem], 1), "mode": mode, "profile": used,
                        "vision_calls": (idx.get("timing_s") or {}).get("model_calls", 0),
                        "seconds": round(time.perf_counter() - t, 1), **({"saved_clip": True} if v.stem in saved else {})})
        for j in jobs:
            j.result()
    finally:
        pool.shutdown(wait=True)
    return out


# --- 6b. The HUD's layouts (Dec 10) ---
# From Dec 5 the owner's GTA 6 minimap is bigger and its player arrow sits elsewhere, so every recording of Dec 5-9 failed
# the HUD check with profiles/gta6.json and went NO-HUD (no star counts, labels from the vision model alone). Each layout
# of the game (library.LAYOUTS: gta6, gta6_bigmap) is now tried before NO-HUD; the owner may switch back, so both stay.

def stamp(stem):
    """The time in a PS5 recording's name (20261205120936), which orders the recordings as they were played."""
    found = re.findall(r"\d{14}", stem)
    return found[-1] if found else stem


def recorded_on(stem):
    """The day a recording was made, from the time in its name (Grand Theft Auto VI_20261205120936: 2026-12-05), or None.
    Not the day it was indexed."""
    found = re.findall(r"(20\d{2})(\d{2})(\d{2})\d{6}", stem)
    try:
        return date(*map(int, found[-1])) if found else None
    except ValueError:
        return None


def layout_order(game=GAME, lib_dir=None):
    """The game's HUD layouts in the order to try them: the one the newest recording in the library (by the time in its
    name) was indexed with goes first, as the owner's next recording most likely has it too; then the rest as
    library.LAYOUTS lists them. A recording indexed NO-HUD says nothing about the layout."""
    layouts = list(library.LAYOUTS.get(game, (game,)))
    lib = index.read_library(lib_dir or index.LIBRARY)
    used = sorted((stamp(stem), e.get("profile")) for stem, e in (lib.get("videos") or {}).items()
                  if isinstance(e, dict) and e.get("profile") in layouts)
    if used:
        layouts.remove(used[-1][1])
        layouts.insert(0, used[-1][1])
    return layouts


def index_layouts(v, choice, game, every, lib_dir, cache_dir, do_index, log=log_line):
    """One recording indexed as launch.index_recording does it (its HUD reading checked against the vision model,
    launch.hud_check; NO-HUD when it can't be trusted), but with each HUD layout of the game tried in turn (layout_order)
    before NO-HUD. Every try is a full index.py pass; the model's answers are cached by frame, not by profile, so a try
    after the first costs one decode of the video. library.json gets the recording once, with the index that is kept
    (Known #8, Dec 15: each try registered it, so a build stopped after a layout that failed its HUD check left that index
    registered, and no later build read the recording again). Returns (index, "hud" or "nohud", {layout: its HUD check}, the profile
    the index was made with). The log says which layout each recording used, or why it went NO-HUD."""
    def run(profile):
        idx = do_index(v, profile=profile, every=every, library=lib_dir, cache_dir=cache_dir, log=lambda m: log("  " + m),
                       register=False)
        idx["_dir"] = str(Path(lib_dir) / v.stem)
        return idx

    def keep(idx):
        index.update_library(Path(lib_dir), idx)
        return idx
    if choice["mode"] != "hud":
        log(f"  {v.name}: NO-HUD MODE ({choice['why']})")
        return keep(run(choice["profile"])), "nohud", {}, choice["profile"]
    layouts = layout_order(game, lib_dir) if choice["profile"] in library.LAYOUTS.get(game, ()) else [choice["profile"]]
    checks = {}
    for profile in layouts:
        idx = run(profile)
        try:
            ok, reasons, numbers = launch.hud_check(idx, library.timeline_of(idx))
        except library.LibraryError as e:
            ok, reasons, numbers = False, [str(e)], {}
        checks[profile] = {"ok": ok, "reasons": reasons, "numbers": numbers}
        log(f"  {v.name}: HUD check with {profile} {'passed' if ok else 'FAILED'} {numbers}"
            + (f": {'; '.join(reasons)}" if reasons else ""))
        if ok:
            log(f"  {v.name}: indexed with the HUD, layout {profile}")
            return keep(idx), "hud", checks, profile
    nohud = f"{game}_nohud"
    log(f"  {v.name}: NO-HUD MODE, no layout's HUD reading can be trusted ("
        + "; ".join(f"{p}: {'; '.join(c['reasons'])}" for p, c in checks.items()) + ")")
    return keep(run(nohud)), "nohud", checks, nohud


def nohud_since(since, game=GAME, lib_dir=None, every_mode=False):
    """The game's recordings in the library whose index was made NO-HUD (<game>_nohud) and that were recorded on `since`
    or later (the day in their names), whose file is still there and isn't held out, in the order they were played:
    [{"stem", "path", "recorded", "duration_s"}]. every_mode: those read with any of the game's profiles (its layouts
    and NO-HUD), for --reindex-all-since."""
    lib_dir = Path(lib_dir or index.LIBRARY)
    lib = index.read_library(lib_dir)
    out = []
    for stem in sorted(lib.get("videos") or {}, key=stamp):
        day = recorded_on(stem)
        idx = index.read_index(lib_dir / stem / "index.json") if day is not None and day >= since else None
        # (library.json's word counts too, Dec 15: a re-index a power cut stopped left the index of a layout it was trying)
        registered = (lib["videos"][stem] or {}).get("profile")
        if not idx or not (f"{game}_nohud" in (idx["profile"]["name"], registered)
                           or every_mode and library.game_of(idx["profile"]["name"]) == game):
            continue
        path = Path(idx["video"]["path"])
        if path.is_file() and not index.off_limits(path):
            out.append({"stem": stem, "path": path, "recorded": day.isoformat(),
                        "duration_s": round(idx["video"]["duration_s"], 1)})
    return out


def keep_copies(lib_dir, bank_dir, stems):
    """Before a re-index: the bank (content_bank.json, bank.html), library.json and each recording's index.json and hud.json
    copied to bank\\backups\\<time> (the library's under library\\<recording>). Returns the folder."""
    lib_dir, bank_dir = Path(lib_dir), Path(bank_dir)
    folder = backup([bank_dir / BANK_FILE, bank_dir / PAGE_FILE, lib_dir / "library.json"], bank_dir)
    for stem in stems:
        for name in ("index.json", "hud.json"):
            if (lib_dir / stem / name).is_file():
                (folder / "library" / stem).mkdir(parents=True, exist_ok=True)
                shutil.copy2(lib_dir / stem / name, folder / "library" / stem / name)
    return folder


def reindex_nohud(since, lib_dir=None, bank_dir=None, log=log_line, index_video=None, guided_run=None, check=True,
                  dry_run=False, every_mode=False):
    """bank.py build --reindex-nohud-since DAY: the GTA 6 recordings indexed NO-HUD that were recorded on DAY or later are
    indexed again, each with the HUD layouts tried first (index_layouts). First the bank and their index files are copied
    (keep_copies). Posted and rejected footage stays locked: the locks are seconds of a recording in _used_footage.json,
    which this never opens, and the build reads them fresh. dry_run: says what it would do and changes nothing (no lock,
    no copy, no index, no Ollama). Returns [{"recording", "recorded", "duration_s", "mode", "profile", "seconds"}] (dry run:
    the recordings it would index again). every_mode (bank.py build --reindex-all-since DAY): every GTA 6 recording of DAY
    on, whatever it was read with (Dec 11: gta6_bigmap's light look moved, so its saved HUD readings are made again)."""
    lib_dir, bank_dir = Path(lib_dir or index.LIBRARY), Path(bank_dir or BANK)
    todo = nohud_since(since, GAME, lib_dir, every_mode)
    minutes = sum(r["duration_s"] for r in todo) / 60
    log(f"{len(todo)} GTA 6 recording(s) recorded on {since.isoformat()} or later are indexed "
        f"{'(HUD or NO-HUD)' if every_mode else 'NO-HUD'} ({minutes:.1f} min); "
        f"the HUD layouts are tried in this order first: {', '.join(layout_order(GAME, lib_dir))}")
    for r in todo:
        log(f"  {r['stem']}  recorded {r['recorded']}  {r['duration_s'] / 60:.1f} min")
    if dry_run:
        log("Dry run: nothing was indexed, copied or changed.")
        return [{"recording": r["stem"], "recorded": r["recorded"], "duration_s": r["duration_s"]} for r in todo]
    if not todo:
        return []
    if check:
        launch.preflight(index.MODEL, log)
    choice = launch.choose_profile(GAME, GAME, [r["path"] for r in todo], {r["stem"]: r["duration_s"] for r in todo},
                                   launch.GAMES[GAME]["slots"], log, guided_run)
    if choice["mode"] != "hud":
        raise BankError(f"the recordings can't be indexed with the HUD again: {choice['why']}. Nothing was changed")
    saved = keep_copies(lib_dir, bank_dir, [r["stem"] for r in todo])
    log(f"Copies of the bank and of the {len(todo)} recordings' index files: {saved}")
    out = []
    for k, r in enumerate(todo, 1):
        t = time.perf_counter()
        log(f"Indexing again ({k}/{len(todo)}): {r['stem']}")
        try:
            _, mode, _, used = index_layouts(r["path"], choice, GAME, index.EVERY_S, lib_dir, None,
                                             index_video or index.index_video, log)
        except BaseException:              # stopped half way (Ctrl+C, no memory): the index it had, not a half-tried one
            for name in ("index.json", "hud.json"):
                if (saved / "library" / r["stem"] / name).is_file():
                    shutil.copy2(saved / "library" / r["stem"] / name, lib_dir / r["stem"] / name)
            raise
        out.append({"recording": r["stem"], "recorded": r["recorded"], "duration_s": r["duration_s"], "mode": mode,
                    "profile": used, "seconds": round(time.perf_counter() - t, 1)})
    hud = [x for x in out if x["mode"] == "hud"]
    log(f"Indexed again: {len(hud)} of {len(out)} with the HUD ("
        + ", ".join(f"{p} {sum(1 for x in hud if x['profile'] == p)}" for p in library.LAYOUTS[GAME]) + "), "
        f"{len(out) - len(hud)} NO-HUD")
    return out


# --- 7. The picker reads the bank (launch.prepare, launch.repick) ---

def topic_of(m):
    """The topic with facts a bank moment is proof of (its question's, or the HUD change it shows), or None."""
    if m["shelf"] != "proof":
        return None
    hud = {"heat icons": "heat-icons", "star look": "star-looks"}
    topic = next((q["id"] for q in m.get("questions", []) if q["id"] in launch.TOPIC_FACTS), None)
    return next((hud[k] for k in ("heat icons", "star look") if k in m["kinds"]), topic)


def type_of_moment(m):
    """The type of a Short of a bank moment in the posted list's words, as the picker will compare it: its impact, else
    the topic it is proof of (PR 35), else its category."""
    topic = topic_of(m)
    return launch.plain_type(launch.moment_type(dict(m, point=None, topic={"id": topic} if topic else None))
                             or m["label"]["kind"])


def candidates(moments, recs, spans=None, offered=("new", "rendered")):
    """The bank's action and proof moments /launch may pick from, as the picker's moments (launch.pick_step): those
    whose status is new or rendered (rendered ones cost RENDERED_COST points and rank after new ones of the same
    payoff); posted and rejected ones are never offered, and neither is one that shares any second with posted or
    rejected footage (PR 35: the page calls it new until half of it is rejected, so it failed late, at the render).
    A proof moment of a topic with facts carries its topic. spans: status_spans() (or the locked footage as of an
    older run)."""
    out = []
    for m in moments:
        rec = recs.get(m["video"])
        if rec is None or m["shelf"] not in ("action", "proof"):
            continue
        status = status_of(m, spans)[0] if spans is not None else m.get("status", "new")
        if status not in offered:
            continue
        locked = [(a, b) for v, a, b, _ in (spans or {}).get("posted", []) + (spans or {}).get("rejected", []) if v == m["video"]]
        if any(launch.overlap(m["start_s"], m["end_s"], a, b) > TOUCH_S for a, b in locked):
            continue
        lo, hi = m["span"]
        for a, b in locked:
            if lo < b and a < hi:                             # a Short may not grow into locked footage
                if b <= m["start_s"] + 0.5:
                    lo = max(lo, b)
                elif a >= m["end_s"] - 0.5:
                    hi = min(hi, a)
        p = {k: m[k] for k in ("video", "path", "profile", "mode", "start_s", "end_s", "span", "session_s", "score",
                               "category", "peak_s", "shelf", "kinds", "label")}
        p.update(bank_id=m["id"], status=status, span=[round(lo, 2), round(hi, 2)], terms=dict(m["terms"]), session_s=round(
            rec["offset_s"] + (m["start_s"] + m["end_s"]) / 2, 1), questions=m.get("questions", []))
        if m.get("payoff_events"):                          # launch.evidence reads them from the recording
            p["payoff_events"] = m["payoff_events"]
            rec["payoff_events"] = rec.get("payoff_events", []) + [e for e in m["payoff_events"] if e not in rec.get("payoff_events", [])]
        # (the HUD change nearest the peak is where a topic's proof is; launch.anchor reads topic["at_s"])
        topic = topic_of(m)
        if topic:
            at = min((e["t0"] for e in m["events"] if e["kind"] in HUD_KINDS), key=lambda t: abs(t - m["peak_s"]),
                     default=m["peak_s"])
            p["topic"] = {"id": topic, "shot": "bank", "why": m["label"]["why"], "at_s": round(at, 2),
                          "facts": launch.TOPIC_FACTS.get(topic, [])}
            p["terms"]["topic"] = launch.TOPIC_BONUS
            if {"heat icons", "star look"} & set(m["kinds"]):
                p["terms"]["hud6"] = 1.0
            p["category"] = f"topic: {topic}"
        if status == "rendered":
            p["terms"]["rendered"] = -RENDERED_COST
        p["score"] = round(sum(v for v in p["terms"].values() if isinstance(v, (int, float))), 3)
        impact = impact_of(m)
        if impact:                                          # the sheets at the peak show it, whatever words they used
            for s in rec["sheets"]:
                if s["t"] - 1.0 <= m["peak_s"] < s["t"] + rec["every"] + 1.0 and impact not in s["kinds"]:
                    s["kinds"] = sorted(set(s["kinds"]) | {impact})
        out.append(p)
    # Moments of different families may overlap in the bank; two candidates of one night may not.
    best = []
    for p in sorted(out, key=lambda p: (-launch.payoff_strength(p)[0], -p["score"], p["session_s"])):
        if not any(q["video"] == p["video"] and launch.overlap(p["start_s"], p["end_s"], q["start_s"], q["end_s"]) > 2.0
                   for q in best):
            best.append(p)
    return sorted(best, key=lambda p: (-p["score"], p["session_s"]))


def keep_what_the_peak_shows(m):
    """After the safety checks of a candidate from the bank: an impact seen somewhere else in its footage (M24's parked
    pickup, hit 4 s before the jump) doesn't name it. Of m["verified"], only the impacts seen round the peak stay, with the
    one its label is sure of; a moment whose label is unsure keeps none (PR 35): its own peak doesn't show one."""
    peak, v = m.get("peak_s"), m.get("verified")
    if peak is None or v is None:
        return m
    unsure = "label" in m and not m["label"].get("sure")
    for k in IMPACT:
        v[k] = [] if unsure else [s for s in v.get(k, []) if s[0] < peak + AT_PEAK_S[1] and peak - AT_PEAK_S[0] < s[1]]
        if not v[k]:
            v.pop(k)
    impact = impact_of(m)
    if impact:
        v.setdefault(impact, []).append([round(peak - 1.0, 2), round(peak + 1.0, 2)])
        m["terms"][impact] = launch.EVENTS[impact][0]
    return m


# --- 8. Mark a moment posted or rejected; the migration ---

def backup(paths, bank_dir=None):
    """Copies of these files in bank\\backups\\<time>, before anything is changed. Returns the folder."""
    base = Path(bank_dir or BANK) / "backups" / f"{datetime.now():%Y%m%d-%H%M%S}"
    folder, k = base, 1
    while folder.exists():
        k += 1
        folder = base.with_name(f"{base.name}-{k}")
    folder.mkdir(parents=True)
    for p in paths:
        if Path(p).is_file():
            shutil.copy2(p, folder / Path(p).name)
    return folder


def new_topics(topic, path=None):
    """(a temp file next to posted_topics.json with one topic added, to be put in its place with index.swap_in, every topic
    in it): not a byte of the ones already there is touched (its line endings too: a Windows one, CRLF, was turned into LF
    until the review of PR 64, #11), every earlier topic must still be there word for word, and the picker must be able to
    read it (launch.load_posted) before it may take the list's place. Otherwise BankError, and no temp file."""
    path = Path(path or launch.POSTED_FILE)
    before = index.read_record(path, "topics")             # (a damaged one stops here: index.StateError)
    if before is None:
        raise BankError(f"{path} isn't there: put back the copy in bank\\backups (or the repo's) and try again")
    text = path.read_bytes().decode("utf-8")               # (read_text would turn its line endings into LF)
    nl = "\r\n" if "\r\n" in text else "\n"
    if any(t.get("name") == topic["name"] for t in before["topics"]):
        raise BankError(f"posted_topics.json already has a topic called {topic['name']!r}: give another --name")
    at = text.rstrip().rfind("]")
    head, tail = text[:at].rstrip(), text[at:]
    new = head + ("," if before["topics"] else "") + nl + "  " + json.dumps(topic, ensure_ascii=False) + nl + " " + tail
    after = json.loads(new)
    if after["topics"][:-1] != before["topics"] or after["topics"][-1] != topic or after.get("about") != before.get("about"):
        raise BankError("posted_topics.json would not read back the same: nothing was written")
    tmp = index.write_temp(path, new, newline="")
    try:
        launch.load_posted(tmp, log=lambda m: None)
    except BaseException as e:                             # whatever stops it (Ctrl+C too), the temp file doesn't stay
        heavy.remove(tmp)
        if isinstance(e, launch.LaunchError):
            raise BankError(f"the topic {topic['name']!r} can't be added, so nothing was written: {e}") from None
        raise
    return tmp, after["topics"]


def add_topic(topic, path=None):
    """Append one topic to posted_topics.json (new_topics: checked before anything is replaced)."""
    path = Path(path or launch.POSTED_FILE)
    tmp, topics = new_topics(topic, path)
    index.swap_in(tmp, path)
    return topics


STOP = set("a an the and or of on in at to with near then past into over by from for is are his her their its player "
           "players character characters walks walking drives driving runs running rides stands standing man woman men "
           "people two one other others visible street streets city road while after through toward towards".split())


def topic_words(text, n=3):
    """A few telling words of a line, for a posted topic's rule."""
    out = []
    for w in re.findall(r"[a-z]{4,}", (text or "").lower()):
        if w not in STOP and w not in out:
            out.append(w)
    return out[:n]


def shows(m, shown):
    """Whether a Short's footage (its "shown" spans) has any of a moment's seconds."""
    return any(v == m["video"] and launch.overlap(m["start_s"], m["end_s"], a, b) > 0 for v, a, b in shown or [])


def shorts_of(shorts_dir, m):
    """The finished Shorts /launch made of a moment: [(entry name in _used_footage.json, what it showed, title)]. One with
    the moment's id counts only when it shows the moment's footage (PR 35): an id may have been another moment's."""
    out = []
    for f in sorted(Path(shorts_dir).glob("*/" + launch.RENDER_LOG)):
        log_ = index.read_json(f) or {}
        out += [(f"{Path(e['folder']).name}@{f.parent.name}", [list(s) for s in e["shown"]], e.get("title"))
                for e in log_.get("shorts", []) if e.get("bank_id") == m["id"] and e.get("status") == "READY"
                and shows(m, e.get("shown")) and e.get("folder") and not log_.get("dry_run")]
    return out


def type_of_short(folder, entry):
    """The type of a finished Short in the posted list's words, from its pick in the run's candidates.json, or None."""
    cand = index.read_json(Path(folder).parent / "candidates.json") or {}
    pick = next((p for p in cand.get("picks", []) if p.get("short") == entry.get("short")
                 or (entry.get("moment") and p.get("id") == entry["moment"])), None)
    return launch.plain_type(launch.moment_type(pick)) if pick else None


def narrated_entry(folder, root=None):
    """A Short make_short.py (or footage_short.py) made, which has no render.json: {"title", "shown"} from its own log.json,
    every piece of the owner's footage it put on screen in its recording's seconds, as make_short.py recorded them at
    the render (R2#1, Nov 30): a video shot (the loop tail too), each card of a compare ("halves"), the footage blurred
    behind a text card ("behind"; G#3c, Nov 29), and a cut of a recording as that recording, shifted by the
    _sources.json beside it (make_short.footage_origin; root is where the script's paths start, C:\\AI\\gta). Until R2#1
    a cut was locked under its own name at its own seconds, which no lock names, and a compare's cards not at all.
    Pictures are not footage, and neither is Rockstar's media. A piece that can't be placed (a cut _sources.json doesn't
    list, a compare from before its cards were named, a video with no seconds) is a BankError: nothing is locked from a
    guess. None when the folder has no such log (Nov 28: the robbery Short could not be marked posted)."""
    import make_short                   # imports what this module does; not at the top
    root = Path(root or make_short.GTA_ROOT)
    log_ = short_log(folder) or {}
    shown, unknown = [], []
    gameplay = lambda name: (Path(name).suffix.lower() in VIDEO_SUFFIXES and not name.replace("\\", "/").lower()
                             .startswith("rockstar/") and "/rockstar/" not in name.replace("\\", "/").lower())
    for v in log_.get("visuals") or []:
        seconds = v.get("seconds") if isinstance(v, dict) else None
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds <= 0:
            continue
        if v.get("kind") == "compare" and not v.get("halves"):
            names = [n.strip() for n in str(v.get("source", "")).replace("compare:", "", 1).split(" / ")]
            if any(gameplay(n) for n in names):
                unknown.append(f"line {v.get('line')}: a compare of {' and '.join(names)} from before Nov 30, whose log "
                               "doesn't say which seconds of each card got on screen")
            continue
        for name, a in make_short.shown_sources(v):
            if not name or not gameplay(name):
                continue
            place = make_short.footage_place(name, root)
            stem, shift, why, pad = place["recording"], place["from_s"], place["why"], place["pad_s"]
            if why:
                unknown.append(why)
            elif not isinstance(a, (int, float)) or isinstance(a, bool):
                unknown.append(f"line {v.get('line')}: {name}: its log doesn't say which seconds of it got on screen")
            else:                        # make_short.gameplay_checks' own sums, so the spans are the ones it recorded
                # (a saved clip placed by its name's time: pad wider on each side, Dec 13)
                shown.append([stem, round(a + shift - pad, 3), round(round(a + seconds, 3) + shift + pad, 3)])
    if unknown:
        raise BankError(f"{folder}: what it showed can't all be locked, so nothing was changed: " + "; ".join(
            dict.fromkeys(unknown)))
    return {"title": log_.get("title"), "shown": shown} if shown else None


VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi")      # explainer.VIDEO_EXTS


def short_log(folder):
    """A narrated Short's own log.json, or None when the folder has none. One that is there and can't be read is a BankError
    (review of PR 64, #8): what the Short showed and whether it is READY aren't known then, and nothing is guessed."""
    path = Path(folder) / "log.json"
    if not path.is_file():
        return None
    say = ("nothing was locked or added: what this Short showed isn't known. Close what has the file open, or put back a "
           "good copy, and try again")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BankError(f"{path} can't be read ({type(e).__name__}: {e}); {say}") from None
    if not isinstance(data, dict):
        raise BankError(f"{path} isn't a Short's log; {say}")
    return data


def not_ready_reasons(folder, strict=True):
    """Why a make_short.py Short isn't READY, or []: what its own checks said (log.json's "ready", Dec 15), and a NOT
    READY.txt in the folder whatever the log says (its last render stopped, or didn't pass). A log from before Dec 15
    says nothing about it, and a meme's folder has a meme.json only when every check passed. strict: a log.json that is
    there and can't be read is a BankError; not for a /launch Short, whose run's render.json says what it showed."""
    import make_short
    log_ = short_log(folder) if strict else index.read_json(Path(folder) / "log.json")
    if isinstance(log_, dict) and log_.get("ready") is False:
        return [str(why) for why in log_.get("not_ready") or []] or ["its log.json doesn't say why"]
    if (Path(folder) / make_short.NOT_READY_FILE).is_file():
        return [f"{make_short.NOT_READY_FILE} is in it: its last render stopped, or didn't pass its checks (the file says why)"]
    return []


def saved_clip_place(data, rec, root=None):
    """make_short.footage_place of the saved clip a meme was cut from (Dec 13), or None when it wasn't cut from one: the
    file it was rendered from (meme.json's "source") when that is directly in root's marked folder, else (no source
    written) the file called `rec` there. Read when the Short is posted, so the owner's _sources.json line wins, as
    everywhere."""
    import make_short
    root = Path(root or make_short.GTA_ROOT)
    marked = root / "marked"
    same = lambda a, b: os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))
    src = data.get("source") if isinstance(data, dict) else None
    if src:
        # A relative source is root's (Gemini #6, Dec 14); a cut elsewhere that the owner's _sources.json lists is
        # placed too
        p = Path(src) if Path(src).is_absolute() else root / src
        clip = p if same(p.parent, marked) or make_short.listed_in_sources(p) else None
    else:
        clip = next((marked / f"{rec}{ext}" for ext in VIDEO_SUFFIXES if (marked / f"{rec}{ext}").is_file()), None)
    return make_short.footage_place(clip, root) if clip is not None else None


def meme_entry(folder, root=None):
    """A meme Short's folder (meme_short.py: meme.json, no log.json, no render.json; G#3b, Nov 29: posting one was refused):
    {"title", "shown", "type"} from its spec: the cut's seconds, and a replay's own seconds. None with no meme.json; a
    meme.json that can't be read or has no spec is a BankError (nothing is locked from a guess). A meme cut from a saved
    clip (Dec 13) locks its recording's seconds (saved_clip_place): a cut's are shifted to the recording it is part of,
    pad wider on each side when the names placed it; a clip with no place is a BankError."""
    import meme_short                    # it imports what this module does; not at the top
    path = Path(folder) / meme_short.LOG_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise BankError(f"{path} can't be read ({type(e).__name__}: {e}); nothing was changed") from None
    spec = data.get("spec") if isinstance(data, dict) else None
    try:
        rec, a, b = spec["recording"], float(spec["from_s"]), float(spec["to_s"])
    except (TypeError, KeyError, ValueError):
        raise BankError(f"{path} has no spec with its recording and its seconds, so what it showed is not known; nothing "
                        "was changed") from None
    shown = [[rec, a, b]]
    rep = meme_short.replay_of(spec)
    if rep:
        r0 = round(float(spec["punchline_s"]) - float(rep["back_s"]), 3)
        shown.append([rec, r0, round(r0 + float(rep["for_s"]) * meme_short.REPLAY_SPEED, 3)])
    place = saved_clip_place(data, rec, root)
    if place is not None and place["why"]:
        raise BankError(f"{path}: it was cut from a saved clip whose place isn't known, so what it showed can't be locked "
                        f"and nothing was changed: {place['why']}")
    if place is not None:
        f, pad = place["from_s"], place["pad_s"]
        shown = [[place["recording"], round(x + f - pad, 3), round(y + f + pad, 3)] for _, x, y in shown]
    return {"title": spec.get("title"), "shown": shown, "type": "meme"}


def own_entry(shorts_dir, folder):
    """(name, entry or None): the entry of _used_footage.json a finished Short's folder already has. A Short in a
    subfolder is "<folder>@<parent>"; footage_short.py and make_short.py record one in the shorts folder itself under its
    bare name (G#3c, Nov 29: posting it then made a second key, "<folder>@shorts"). A new entry is "<folder>@<parent>".
    The folder's real name, however it was typed (Gemini #14, Dec 15: "." was recorded as "@")."""
    folder = Path(folder).resolve()
    names = [f"{folder.name}@{folder.parent.name}"]
    if folder.parent.resolve() == Path(shorts_dir).resolve():
        names.append(folder.name)
    have = {e.get("name"): e for e in footage_short.load_used(shorts_dir)["shorts"]}
    return next(((n, have[n]) for n in names if n in have), (names[0], None))


def recorded_already(topic, locks, shorts_dir, posted_file):
    """Whether posted_topics.json already has exactly this topic (but for when it was added) and _used_footage.json
    already has all these seconds posted on that day: the same command was run before."""
    same = lambda t: {k: v for k, v in t.items() if k != "added"}
    topics = (index.read_record(posted_file, "topics") or {"topics": []})["topics"]
    used = {e.get("name"): e for e in footage_short.load_used(shorts_dir)["shorts"]}
    return (any(isinstance(t, dict) and same(t) == same(topic) for t in topics)
            and all((used.get(n) or {}).get("status") == "posted" and used[n].get("posted") == topic["posted"]
                    and all(list(s) in used[n].get("spans", []) for s in spans) for n, spans in locks))


@holds_records("bank.py posted")
def mark_posted(what, name=None, kind=None, words_=None, on=None, url=None, shorts_dir=None, bank_dir=None,
                posted_file=None, log=log_line, root=None, anyway=False):
    """The owner posted a Short of this moment (a bank id, or a finished Short's folder): its footage is locked
    (_used_footage.json, status "posted") and its topic is added to posted_topics.json, as the M24 entry was by hand.
    By id: when /launch made a Short of the moment, all that Short showed is locked (a Short shows more than the moment:
    up to 35 s), else the moment's own seconds. By folder: a /launch Short's render.json spans, or the log.json of a
    make_short / footage_short Short (narrated_entry; its --type must be given). Both files are copied to bank\\backups
    first, and the bank; nothing already in them changes. A folder whose own checks said NOT READY is refused (Dec 15,
    Gemini #4) unless anyway (--posted-anyway): footage that really went public must always be lockable. The same command
    again, when both records have it all (it was stopped while it wrote the bank, Gemini #14), adds nothing and only
    writes the bank and its page again."""
    shorts_dir, bank_dir = Path(shorts_dir or launch.SHORTS_DIR), Path(bank_dir or BANK)
    posted_file = Path(posted_file or launch.POSTED_FILE)
    replace = False
    on = on or date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on):
        raise BankError("--on is a day: YYYY-MM-DD")
    bank = read_bank(bank_dir) or {"moments": [], "recordings": []}
    m = next((x for x in bank["moments"] if x["id"] == what), None)
    text, title = "", None
    if m is not None:
        made = shorts_of(shorts_dir, m)
        locks = [(n, s) for n, s, _ in made] or [(f"{m['id']}@bank", [[m["video"], m["start_s"], m["end_s"]]])]
        text, title = m["label"]["text"], made[-1][2] if made else name
        kind = kind or type_of_moment(m)
    else:
        folder = Path(what).resolve()                   # ("." and a short name are the folder's own name, Dec 15)
        if (folder / "NOT-POSTABLE.txt").exists():      # GR#12 (Nov 30): a review render is never posted
            raise BankError(f"{folder} is a review render (NOT-POSTABLE.txt): made only to be compared, never uploaded, so "
                            "nothing is locked or added. Post the Short you uploaded (its own folder in C:\\AI\\gta\\shorts)")
        if preview.is_preview(folder):                  # Dec 22: a preview, wherever its files were copied
            raise BankError(f"{folder} is a preview (make_short.py --preview; its log.json says so): it may show seconds and state "
                            "facts you never approved, so nothing is locked or added. Make the real Short and post that")
        log_ = index.read_json(folder.parent / launch.RENDER_LOG) or {}
        e = next((x for x in log_.get("shorts", []) if x.get("folder") and Path(x["folder"]).name == folder.name), None)
        why = not_ready_reasons(folder, strict=e is None)
        if why and not anyway:
            raise BankError(f"{folder} is NOT READY by its own checks, so nothing was locked or added:\n  - "
                            + "\n  - ".join(why) + "\nIf this Short really is on YouTube, run the same command again with "
                            "--posted-anyway: its footage is locked then")
        if why:
            log("WARNING: posted although its checks said NOT READY: " + "; ".join(why))
        if e is None:
            e = narrated_entry(folder, root) or meme_entry(folder, root)
        if e is None or not e.get("shown"):
            raise BankError(f"no moment in the bank has the id {what!r}, and it is not a finished Short's folder")
        entry_name, old = own_entry(shorts_dir, folder)
        locks = [(entry_name, [list(s) for s in e["shown"]])]
        # Its own entry becomes the posted one: an unposted render's spans are what that render showed, so they are
        # replaced by what the posted Short shows; a posted entry only gains spans (posted footage is never freed).
        replace = old is not None and not footage_short.locked(old)
        title, text = e.get("title"), e.get("title") or ""
        m = next((x for x in bank["moments"] if x["id"] == e.get("bank_id") and shows(x, e["shown"])), None)
        kind = kind or e.get("type") or (type_of_moment(m) if m else type_of_short(folder, e))
        if not kind:
            raise BankError("say what kind of Short it was: --type crash (or stunt, star rise, discovery, chase ...): the "
                            "picker doesn't follow a Short with one of the same type")
    name = name or title
    if not name:
        raise BankError("say what it was: --name \"can you survive jumping off an overpass\"")
    words_ = [w.lower() for w in (words_ or topic_words(text + " " + name))]
    if not words_:
        raise BankError("give a word or two that name it: --words overpass jump")
    rules = [{"all_words": words_}]
    if kind in launch.IMPACT_TERMS:
        rules.insert(0, {"term": [kind], "words": words_})
    topic = {"name": name, "type": kind, "posted": on, "added": datetime.now().isoformat(timespec="seconds"),
             "rules": rules}
    spans = [s for _, sp in locks for s in sp]
    if recorded_already(topic, locks, shorts_dir, posted_file):
        if bank["moments"]:
            write(refresh(bank, shorts_dir), bank_dir)
        log(f"Already recorded: {name} ({on}) and its {len(spans)} span(s). Nothing was added; the bank's statuses were "
            "written again")
        return topic, spans
    used_file = shorts_dir / footage_short.USED_FOOTAGE
    saved = backup([used_file, posted_file, bank_dir / BANK_FILE], bank_dir)
    # The topic is checked, then the footage locked, then the topic written: whatever fails, posted footage is never free.
    tmp, _ = new_topics(topic, posted_file)
    try:
        for entry_name, showed in locks:
            footage_short.set_status(shorts_dir, entry_name, showed, "posted", replace=replace, posted=on,
                                     note="posted by the owner" + (f": {url}" if url else ""))
        index.swap_in(tmp, posted_file)
    except OSError as e:
        raise BankError(f"{name!r} is not all written down yet ({type(e).__name__}: {e}); run the same command again. Copies of "
                        f"the files as they were: {saved}") from None
    finally:
        tmp.unlink(missing_ok=True)
    if bank["moments"]:
        write(refresh(bank, shorts_dir), bank_dir)
    log(f"Posted: {name} ({on}). {len(spans)} span(s) locked as {', '.join(n for n, _ in locks)}; topic added to "
        f"{posted_file.name}. Copies of the files as they were: {saved}")
    footage_short.warn_long_locks(shorts_dir, log)
    return topic, spans


@holds_records("bank.py rejected")
def mark_rejected(what, why=None, shorts_dir=None, bank_dir=None, log=log_line):
    """The owner said no to this moment: never offered again (a "rejected" list in _used_footage.json, next to the
    Shorts)."""
    shorts_dir, bank_dir = Path(shorts_dir or launch.SHORTS_DIR), Path(bank_dir or BANK)
    bank = read_bank(bank_dir) or {"moments": []}
    m = next((x for x in bank["moments"] if x["id"] == what), None)
    if m is None:
        raise BankError(f"no moment in the bank has the id {what!r}")
    used_file = shorts_dir / footage_short.USED_FOOTAGE
    saved = backup([used_file, bank_dir / BANK_FILE], bank_dir)
    used = footage_short.load_used(shorts_dir)
    spans = [[m["video"], m["start_s"], m["end_s"]]]
    used["rejected"] = [r for r in used.get("rejected", []) if r.get("spans") != spans] + [       # (PR 35: by its footage)
        {"id": what, "spans": spans, "on": date.today().isoformat(),
         "label": m["label"]["name"], **({"why": why} if why else {})}]
    footage_short.write_used(shorts_dir, used)
    write(refresh(bank, shorts_dir), bank_dir)
    log(f"Rejected: {what} ({m['label']['name']}). Copies of the files as they were: {saved}")
    return used["rejected"][-1]


# The entries of Nov 24's _used_footage.json that were posted but don't say so in a field: (a piece of the entry's name,
# the posted topic it was posted as). The rest without a posted day were rendered and not posted.
POSTED_AS = (("my-last-ride-in-gta-5", "last ride in GTA 5"), ("how-gta-6-cops-know-you-did-a-crime", "crime reported"),
             ("crash-2026-11-20@manual", "black SUV crash on the bridge"),
             ("this-gta-6-motorbike-ride-ends-badly", "motorbike crash (Short 6)"),
             ("effigy-2026-11-20@manual", "tree effigy / passing out"))


@holds_records("bank.py migrate")
def migrate(shorts_dir=None, bank_dir=None, posted_file=None, log=log_line):
    """Once: every entry of _used_footage.json gets a "status". "posted" when the entry has a posted day or is one of
    POSTED_AS (its topic has a posted day in posted_topics.json: that day is added); else "rendered". No entry, span,
    day or note is lost or changed; entries that have a status already are left alone. "rendered" frees the footage, so
    a posted_topics.json that can't be read or isn't there, or a POSTED_AS entry with no posted day in it, stops this
    before anything is written (review of PR 64, #4). Returns (before, after, backup)."""
    shorts_dir, bank_dir = Path(shorts_dir or launch.SHORTS_DIR), Path(bank_dir or BANK)
    used_file = shorts_dir / footage_short.USED_FOOTAGE
    posted_file = Path(posted_file or launch.POSTED_FILE)
    before = footage_short.load_used(shorts_dir)
    listed = index.read_record(posted_file, "topics")      # (a damaged one stops here: index.StateError)
    if listed is None:
        raise BankError(f"{posted_file} isn't there, so which Shorts were posted isn't known and nothing was changed: put back "
                        "the copy in bank\\backups (or the repo's) and try again")
    topics = {t.get("name"): t for t in listed["topics"] if isinstance(t, dict)}
    after = json.loads(json.dumps(before))
    for s in after["shorts"]:
        if s.get("status"):
            continue
        as_topic = next((topic for piece, topic in POSTED_AS if piece in s.get("name", "")), None)
        day = s.get("posted") or (topics.get(as_topic) or {}).get("posted")
        if as_topic and not day:
            raise BankError(f"{s['name']} was posted as {as_topic!r}, but {posted_file} has no such topic with a posted day, so "
                            "nothing was changed: its footage would be free again. Put back a good copy and try again")
        if day:
            s["status"], s["posted"] = "posted", day
            if as_topic and "posted" not in next(x for x in before["shorts"] if x["name"] == s["name"]):
                s["posted_as"] = as_topic
        else:
            s["status"] = "rendered"
    kept = [{k: v for k, v in s.items() if k in b} for s, b in zip(after["shorts"], before["shorts"])]
    if len(after["shorts"]) != len(before["shorts"]) or kept != before["shorts"]:
        raise BankError("the migration would change or lose an entry: nothing was written")
    saved = backup([used_file, posted_file], bank_dir)
    footage_short.write_used(shorts_dir, after)
    for s in after["shorts"]:
        log(f"  {s['status']:9s} {s.get('posted') or '':10s} {s['name']}" + (f" (posted as \"{s['posted_as']}\")"
                                                                             if s.get("posted_as") else ""))
    log(f"{len(before['shorts'])} entries before, {len(after['shorts'])} after; the files as they were: {saved}")
    return before, after, saved


# --- 9. The review page ---

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Content bank</title>
<style>
:root {{ --bg:#f6f7f8; --card:#fff; --ink:#1b1f24; --soft:#5d6773; --line:#d9dee4; --good:#1f7a4d; --warn:#9a5b00; --bad:#b3261e; --chip:#eef1f4; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#14171a; --card:#1d2125; --ink:#e8ebee; --soft:#9aa5b1; --line:#333a42; --good:#5fc48f; --warn:#e0a458; --bad:#ef8a83; --chip:#2a3037; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 "Segoe UI",system-ui,sans-serif; }}
main {{ max-width:1120px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-size:26px; margin:0 0 4px; }} h2 {{ font-size:20px; margin:36px 0 4px; }}
p, li {{ max-width:75ch; }} .soft {{ color:var(--soft); }}
.totals {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin:16px 0; }}
.totals div {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px 12px; }}
.totals b {{ display:block; font-size:22px; font-variant-numeric:tabular-nums; }}
.m {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px; margin:10px 0; }}
.m.posted, .m.rejected {{ opacity:.6; }}
.top {{ display:flex; flex-wrap:wrap; gap:6px 10px; align-items:baseline; }}
.top b {{ font-size:16px; }}
.chip {{ background:var(--chip); border-radius:5px; padding:1px 8px; font-size:13px; white-space:nowrap; }}
.chip.new {{ color:var(--good); }} .chip.rendered {{ color:var(--warn); }} .chip.posted, .chip.rejected, .chip.unsure {{ color:var(--bad); }}
.pics {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6px; margin:8px 0; max-width:780px; }}
.pics a {{ display:block; aspect-ratio:16/9; background-size:200% 200%; border-radius:5px; background-color:#000; }}
.why {{ font-size:14px; color:var(--soft); margin:2px 0; }}
code {{ font:13px Consolas,monospace; background:var(--chip); border-radius:4px; padding:1px 5px; overflow-wrap:anywhere; }}
nav a {{ margin-right:14px; }} a {{ color:inherit; }}
button {{ font:inherit; font-size:13px; border:1px solid var(--line); background:var(--chip); color:inherit; border-radius:5px; padding:2px 8px; cursor:pointer; }}
details {{ margin-top:6px; }} summary {{ cursor:pointer; color:var(--soft); font-size:14px; }}
</style></head><body><main>
<h1>Content bank</h1>
<p class="soft">Built {built} from {recordings} recordings.</p>
<div class="totals">{totals}</div>
<h2>What to do</h2>
<ol>
<li>Pick a shelf below. The best moments are at the top of each one.</li>
<li>Click a picture to play the recording from that second.</li>
<li>After you post a Short that <b>/launch made</b>: use the line under "Posted it?" on its review page. After you post one you <b>made yourself</b> from a moment here: open the moment's <b>Mark it</b> line, press <b>Copy</b> next to "Posted", change the words in quotes to what the Short was about, and paste it in PowerShell (in <code>C:\\AI\\gta-clipper</code>). That footage is then locked.</li>
<li>If you never want to see a moment again: copy the "Rejected" line instead.</li>
<li><b>unsure</b> means the pictures at the loudest second did not show what the moment was found for. Look before you use it.</li>
</ol>
<nav>{nav}</nav>
{shelves}
</main>
<script>
document.addEventListener("click", function (e) {{
  var b = e.target.closest("button[data-copy]"); if (!b) return;
  navigator.clipboard.writeText(b.getAttribute("data-copy")).then(function () {{ b.textContent = "Copied"; }});
}});
</script>
</body></html>
"""


def esc(x):
    return html.escape(str(x if x is not None else ""), quote=True)


def clock(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def rel(path, bank_dir):
    return quote(Path(os.path.relpath(path, bank_dir)).as_posix())


def tags_html(tag):
    """A moment's series candidates and the owner's marks from series_tags.json (bank.py tags, Dec 17), or ""."""
    if not tag:
        return ""
    series = "; ".join(f"{name} ({', '.join(why)})" for name, why in (tag.get("series") or {}).items())
    marks = "; ".join(tag.get("marks") or [])
    return ((f'<p class="why">Series: {esc(series)}</p>' if series else "")
            + (f'<p class="why"><b>Your mark: {esc(marks)}</b></p>' if marks else ""))


def moment_html(m, bank, bank_dir, tag=None):
    lib = Path(bank["library"])
    pos = ("0% 0%", "100% 0%", "0% 100%", "100% 100%")
    video = rel(m["path"], bank_dir)
    pics = "".join(
        f'<a href="{video}#t={p["t"]:.0f}" target="_blank" title="{clock(p["t"])}" aria-label="Play from {clock(p["t"])}" '
        f'style="background-image:url(\'{rel(lib / m["video"] / "frames" / p["sheet"], bank_dir)}\');'
        f'background-position:{pos[p["frame"]]}"></a>' for p in m["pictures"])
    label, unsure = m["label"], not m["label"]["sure"]
    py = r".\.venv\Scripts\python.exe bank.py"
    posted = f'{py} posted {m["id"]} --name "what the Short was about"'
    rejected = f"{py} rejected {m['id']}"
    qs = "".join(f'<p class="why">Answers: {esc(q["question"])} <span class="soft">({esc(q["id"])})</span></p>'
                 for q in m.get("questions", [])[:3])
    repeats = f'<p class="why">Repeats a posted topic: {esc(", ".join(m["repeats"]))}</p>' if m.get("repeats") else ""
    conf = "unsure" if unsure else f"{label['confidence']:.0%} sure"
    name = label["text"] if unsure else f"{label['name']}: {label['text']}"
    return (f'<article class="m {m["status"]}" id="{esc(m["id"])}"><div class="top"><b>{esc(name)}</b>'
            f'<span class="chip {"unsure" if unsure else ""}">{esc(conf)}</span>'
            f'<span class="chip">payoff {m["payoff"]["tier"]}/3</span>'
            f'<span class="chip">{m["end_s"] - m["start_s"]:.0f} s</span>'
            f'<span class="chip {m["status"]}">{m["status"]}</span></div>'
            f'<div class="pics">{pics}</div>'
            f'<p class="why">{esc(m["video"][-14:])} {clock(m["start_s"])}-{clock(m["end_s"])}, peak {clock(m["peak_s"])} '
            f'({esc(m["peak_by"])}) &middot; payoff: {esc(m["payoff"]["why"])} &middot; {m["score"]:.1f} points</p>'
            f'<p class="why">Label: {esc(label["why"])}</p>{qs}{repeats}{tags_html(tag)}'
            f'<details><summary>Mark it ({esc(m["id"])})</summary>'
            f'<p>Posted: <code>{esc(posted)}</code> <button data-copy="{esc(posted)}">Copy</button></p>'
            f'<p>Rejected: <code>{esc(rejected)}</code> <button data-copy="{esc(rejected)}">Copy</button></p></details>'
            f'</article>')


def page_text(bank, bank_dir):
    import series_tags                       # what bank.py tags wrote (Dec 17), shown on each moment; nothing when it hasn't run
    tags = {x["id"]: x for x in (series_tags.read(bank_dir) or {}).get("moments") or []}
    t = bank["totals"]
    cells = [(t["shelves"][k], SHELVES[k] + (f" ({t['unsure'][k]} unsure)" if t["unsure"][k] else "")) for k in SHELVES]
    cells += [(f"{t['covered_s'] / 60:.0f} of {t['recorded_s'] / 60:.0f}", "minutes of footage in the bank, of all recorded "
               f"({t['covered_without_calm_s'] / 60:.0f} without the calm stretches)"),
              (t["statuses"]["new"], "new"), (t["statuses"]["rendered"], "rendered, not posted"),
              (t["statuses"]["posted"], "posted (locked)"), (t["statuses"]["rejected"], "rejected")]
    blurb = {"action": "Crashes, jumps, shootouts, chases. 10 seconds or more.",
             "proof": "Moments that answer one of your experiments or shot-list questions on screen.",
             "list": "Short facts for \"5 things\" Shorts. Not rendered by /launch yet."}
    shelves = ""
    for k, title in SHELVES.items():
        rows = sorted((m for m in bank["moments"] if m["shelf"] == k), key=rank_key)
        calm = [m for m in rows if quiet(m)]
        shelves += (f'<section id="{k}"><h2>{esc(title)} ({len(rows)})</h2><p class="soft">{blurb[k]}</p>'
                    + ("".join(moment_html(m, bank, bank_dir, tags.get(m["id"])) for m in rows if not quiet(m))
                       or "<p>Nothing yet.</p>")
                    + (f"<details><summary>{len(calm)} calm stretches (driving, walking, boats, flying: nothing happens, "
                       "good as background)</summary>" + "".join(moment_html(m, bank, bank_dir, tags.get(m["id"])) for m in calm)
                       + "</details>"
                       if calm else "") + "</section>")
    return PAGE.format(built=esc(bank["built"].replace("T", " ")), recordings=len(bank["recordings"]),
                       totals="".join(f"<div><b>{esc(n)}</b>{esc(what)}</div>" for n, what in cells),
                       nav="".join(f'<a href="#{k}">{esc(v)}</a>' for k, v in SHELVES.items()), shelves=shelves)


# --- The command ---

def dry_run(since=None, no_index=False, input_dir=None, lib_dir=None, log=log_line, every_mode=False, root=None, only=None,
            marked_only=False):
    """bank.py build --dry-run: what a build would index, and nothing else (no lock, no copy, no index, no Ollama, no bank).
    Since Dec 13 it also lists every saved clip in the marked folder: its length, its origin (a cut of which recording
    from which second, its own footage, or none and why) and whether the build would index it; since Dec 14, the files
    the locks can't be matched on by time (saved_clips.known_files), each with a WARNING. only (Dec 16): just the files it
    names, and how many others are new. marked_only: no new recording."""
    import saved_clips
    if only is not None:
        recs, clips, durations = to_index(input_dir, lib_dir, root, only)
        left = sum(len(x) for x in to_index(input_dir, lib_dir, root)[:2]) - len(recs) - len(clips)
        log(f"{len(recs) + len(clips)} file(s) would be indexed (--only)"
            + "".join(f"\n  {v.name}  {durations[v.stem]:.1f} s  recording" for v in recs)
            + "".join(f"\n  {r['clip']}  {r['duration_s']:.1f} s  saved clip of your own footage" for r in clips)
            + f"\n{left} other new file(s) would be left for a later build")
        log("Dry run: nothing was changed.")
        return
    if since is not None:
        reindex_nohud(since, lib_dir=lib_dir, log=log, dry_run=True, every_mode=every_mode)
    if not no_index:
        new = [v for v in new_recordings(input_dir, lib_dir) if launch.probe_duration(v) >= launch.MIN_RECORDING_S]
        log(f"0 new recording(s) would be indexed (--marked-only: {len(new)} left for a later build)" if marked_only else
            f"{len(new)} new recording(s) would be indexed" + "".join(f"\n  {v.name}" for v in new))
    rows = saved_clip_rows(input_dir, lib_dir, root)
    count = {k: sum(1 for r in rows if r["kind"] == k) for k in saved_clips.KINDS}
    todo = 0 if no_index else sum(1 for r in rows if r["index"])
    log(f"{len(rows)} saved clip(s) in {gta_root(input_dir, root) / 'marked'}: {count['cut']} cut(s) of a recording, "
        f"{count['own']} of your own footage, {count['none']} with no origin; {todo} would be indexed"
        + (" (--no-index)" if no_index else ""))
    for r in rows:
        log(saved_clips.line_of(dict(r, index=r["index"] and not no_index), launch.MIN_RECORDING_S))
    # Locks by time (Dec 14): the files a lock can't be moved onto (no time in the name, no length, held out)
    files, unread = saved_clips.known_files(gta_root(input_dir, root), lib_dir or index.LIBRARY)
    log(f"Locks by time: {len(files)} file(s) placed by their names' times; {len(unread)} can't be (a lock on one stays "
        "under its own name only)" + "".join(f"\n  WARNING: {u['file']}: {u['why']}" for u in unread))
    log("Dry run: nothing was changed.")


def make_checker(log=log_line):
    """The safety question through Ollama, or None (with a note) when it isn't running: labels nobody has looked at
    stay unsure then."""
    try:
        return safety.Checker(launch.GAMES[GAME]["name"], index.LIBRARY / "_cache", log=log)
    except vlm.VlmError as e:
        log(f"Note: no new looks at peaks ({e}); labels without a saved answer stay unsure")
        return None


def main():
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="The content bank: every usable moment of your GTA 6 recordings.")
    sub = ap.add_subparsers(dest="do", required=True)
    b = sub.add_parser("build", help="index what is new, mine everything, label it, write the bank and its page")
    b.add_argument("--no-index", action="store_true", help="leave recordings without an index out")
    b.add_argument("--no-model", action="store_true", help="ask the vision model nothing (saved answers only)")
    b.add_argument("--reindex-nohud-since", metavar="YYYY-MM-DD",
                   help="first index again the GTA 6 recordings made on that day or later that were indexed NO-HUD, with "
                        "each HUD layout (gta6, gta6_bigmap) tried first; the bank and their index files are copied first")
    b.add_argument("--reindex-all-since", metavar="YYYY-MM-DD",
                   help="the same for every GTA 6 recording made on that day or later, read with the HUD or not")
    b.add_argument("--only", nargs="+", metavar="STEM",
                   help="index just these new recordings or saved clips (their file names); the bank is made as ever")
    b.add_argument("--marked-only", action="store_true", help="index just the new saved clips in marked, no recording")
    b.add_argument("--dry-run", action="store_true",
                   help="only say what would be indexed (new recordings, and again with --reindex-nohud-since) and list "
                        "every saved clip in marked with its origin; change nothing")
    sub.add_parser("page", help="write bank.html again with today's statuses")
    p = sub.add_parser("posted", help="you posted a Short of this moment: lock its footage, add its topic")
    p.add_argument("what", help="the moment's id on the page, or a finished Short's folder (/launch, make_short or footage_short)")
    p.add_argument("--name", help="what the Short was about, in a few words")
    p.add_argument("--type", help="crash, stunt, star rise, discovery ... (default: the moment's own)")
    p.add_argument("--words", nargs="+", help="words that name it, for spotting repeats (default: from its label)")
    p.add_argument("--on", help="the day it went up, YYYY-MM-DD (default today)")
    p.add_argument("--url", help="its YouTube address")
    p.add_argument("--posted-anyway", action="store_true",
                   help="lock it although its folder says NOT READY: only for a Short that really is on YouTube")
    r = sub.add_parser("rejected", help="never offer this moment again")
    r.add_argument("what", help="the moment's id on the page")
    r.add_argument("--why", help="a few words")
    sub.add_parser("migrate", help="once: give every entry of _used_footage.json a status")
    t = sub.add_parser("tags", help="read the bank and the index, write only bank\\series_tags.json: each moment's series "
                                    "candidates with reasons, how bright it is, and the PS5 screenshots in it (Dec 17)")
    t.add_argument("--screens", nargs="+", metavar="DIR", help="folders of PS5 screenshots (default: the stick's, and "
                                                               "C:\\AI\\gta\\screenshots when it is there)")
    args = ap.parse_args()
    fastff.use()
    try:
        if args.do == "build":
            since, every_mode = None, bool(args.reindex_all_since)
            if args.reindex_nohud_since and args.reindex_all_since:
                raise BankError("give --reindex-nohud-since or --reindex-all-since, not both")
            if args.reindex_nohud_since or args.reindex_all_since:
                flag = "--reindex-all-since" if every_mode else "--reindex-nohud-since"
                try:
                    since = date.fromisoformat(args.reindex_all_since or args.reindex_nohud_since)
                except ValueError:
                    raise BankError(f"{flag} is a day: YYYY-MM-DD") from None
            some = args.only is not None or args.marked_only
            if some and (args.only is not None and args.marked_only or args.no_index or since is not None):
                raise BankError("--only and --marked-only say what is indexed: give one of them, and not with --no-index or a "
                                "--reindex flag")
            if args.dry_run:
                dry_run(since, args.no_index, every_mode=every_mode, only=args.only, marked_only=args.marked_only)
                return
            if args.only is not None:
                to_index(only=args.only)              # a wrong name stops here, before the lock is asked for
            with heavy.job("bank.py build", log=log_line):
                if since is not None:
                    for row in reindex_nohud(since, every_mode=every_mode):
                        log_line(f"  indexed again: {row}")
                if not args.no_index:
                    for row in index_new(only=args.only, marked_only=args.marked_only):
                        log_line(f"  indexed: {row}")
                checker = None if args.no_model else make_checker()
                try:
                    build(checker=checker)
                finally:
                    if checker is not None:
                        vlm.unload(checker.model)
        elif args.do == "page":
            page_command()
        elif args.do == "posted":
            mark_posted(args.what, args.name, args.type, args.words, args.on, args.url, anyway=args.posted_anyway)
        elif args.do == "rejected":
            mark_rejected(args.what, args.why)
        elif args.do == "tags":
            import series_tags             # reads the bank and the index; writes series_tags.json alone (Dec 17)
            try:
                series_tags.command(BANK, index.LIBRARY, args.screens, log=log_line)
            except series_tags.TagError as e:
                raise BankError(str(e)) from None
        else:
            migrate()
    except (BankError, launch.LaunchError, index.IndexError_, safety.SafetyError, heavy.Busy) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
