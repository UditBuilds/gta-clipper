"""Watch (Dec 23, PR 1 of docs/factory-plan.md): from footage the owner already has to a short ranked list of Short ideas.

    .\\.venv\\Scripts\\python.exe watch.py               choose, cut, let Gemini watch, check its notes, rank, write ideas.html
    .\\.venv\\Scripts\\python.exe watch.py --dry-run     only list what it would watch: nothing is cut, written or watched

docs/watch.md says how to use it, docs/watch-brief.md is what Gemini is told (the owner's to edit). Everything it makes goes in
C:\\AI\\gta\\review\\<day>\\watch\\, and one record says which seconds were watched (RECORD), so no second is paid for twice:

  gemini\\     all that Gemini gets to see: the brief, the cut clips and its own notes
  ranking\\    the same for a call that only ranks (when the notes came from more than one call): the notes that can be used
  agy\\        what agy did (its trace), and the ranking that a watching call wrote at its end
  watch.json  where the run is: after a stop, the same command goes on from there
  ideas.html  the answer

It only reads the recordings and the owner's records. Standard library only.
"""
import argparse
import base64
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import asks
import bank
import clip
import fastff
import footage_short
import heavy
import index
import make_short
import repeats
import saved_clips
import vlm

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\AI\gta")
BRIEF = HERE / "docs" / "watch-brief.md"
RECORD = "watched.json"                  # in ROOT: the seconds Gemini has watched, by file stem (one file moves between folders)
BANK_FROM_S = 15.0                       # the bank's index takes nothing shorter
MAX_S, MIN_S = 75.0, 10.0                # a clip's length; the owner's limit, and less than this shows no story
EDGE_S = 0.5                             # this much room beside a second that may not be shown
BANK_ROOM_S = 10.0                       # seconds before and after a bank moment: how it began, how it ended
DRAFT_S = 2.0                            # a draft that shows this much of a clip has told its story already
DRIVES, POLICE = re.compile(r"\b(?:driv(?:e|es|ing|en)|drove)\b", re.IGNORECASE), re.compile(r"\b(?:police|cops?|officers?|swat)\b", re.IGNORECASE)
CHASES = re.compile(r"\b(?:chas(?:e|es|ed|ing)|pursu(?:it|its|e|es|ed|ing))\b", re.IGNORECASE)
TOO_BROAD = 0.01                         # a posted topic that fits more than this share of the bank's new moments says nothing about one
FIRST, SAVES, OTHERS, LAST = 1, 2, 3, 4     # the groups of the one list, in the order they are watched (group_of)
PER_CATEGORY, PER_RECORDING = 2, 2       # clips a run, saved or not: nearly all of the best are crashes, and one car idea can be ranked
NO_SHORT = re.compile(r"\b(demo|sample|test only)\b", re.IGNORECASE)          # scripts in examples that only try something out
STORY_ROOM_S = 30.0
STORY_WORDS = re.compile(r"\b(missions?|objectives?|quests?)\b", re.IGNORECASE)
STILL = "fps=10,scale=480:270,freezedetect=n=-60dB:d=0.3"
STILL_GAP_S = 0.35                       # a frozen picture jumps a little at each of the video's keyframes: still one freeze
STILL_KEEP_S = 0.2


class WatchError(Exception):
    """The run can't go on; the message says why and what to do."""


# --- What was watched ---

def read_watched(root=ROOT):
    """The record's rows. No file yet is an empty record; one that can't be read stops everything (index.StateError): read as
    empty, every clip would be watched and paid for again."""
    return (index.read_record(Path(root) / RECORD, "watched") or {"watched": []})["watched"]


def add_watched(rows, root=ROOT):
    """Adds rows ({"video", "start_s", "end_s", "day", "clip", "result"}) to the record; one that is in it stays as it is. Returns
    how many are new."""
    with heavy.records(Path(root) / "shorts", "watch.py: what was watched"):
        have = read_watched(root)
        key = lambda r: (r["video"], r["start_s"], r["end_s"], r["clip"])
        known = {key(r) for r in have}
        new = [r for r in rows if key(r) not in known]
        if new or not (Path(root) / RECORD).is_file():
            index.write_json(Path(root) / RECORD, {
                "about": "Seconds of the recordings that Gemini has watched (watch.py). A row here is never watched again.",
                "watched": have + new})
    return len(new)


def seed(clips_json, root=ROOT):
    """Puts the clips of an earlier hand-made run (its clips.json) in the record, by file and seconds."""
    path = Path(clips_json)
    rows = index.read_json(path)
    if not isinstance(rows, list):
        raise WatchError(f"{path} isn't a list of clips")
    name = "/".join(path.resolve().parts[-4:-2])                      # 2026-12-22/factory
    return add_watched([{"video": Path(r["source"].replace("\\", "/")).stem, "start_s": float(r["start_s"]), "end_s": float(r["end_s"]),
                         "day": name.split("/")[0], "clip": f"{name}/{r['clip']}", "result": "note"} for r in rows], root)


# --- What may not be watched ---

def told(scripts, posted):
    """What the channel told already: {"posted": posted_topics.json's topics, "drafts": the scripts' titles, each once and none that is
    a posted topic's name}."""
    topics = (index.read_record(posted, "topics") or {"topics": []})["topics"]
    key = lambda text: re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()
    names, drafts = {key(t.get("name")) for t in topics}, {}
    for _, script in scripts:
        title = " ".join(str(script.get("title") or "").split())
        if title and key(title) not in names and not NO_SHORT.search(title):
            drafts.setdefault(key(title), title)
    return {"posted": topics, "drafts": list(drafts.values())}


def read_taken(root=ROOT, lib=None, examples=None, posted=None):
    """{"spans": [(stem, from_s, to_s, why)], "drafts": [(stem, from_s, to_s, name)], "topics" (told), "bank", "files"}: every second that is posted,
    rejected, never to be shown or already watched, under every file name of that gameplay (saved_clips.by_time), and the seconds
    that drafts show, as they are: a lock gets half a second more on each side, but a draft only says what was told already. Read fresh
    each time: the owner may post while a run waits."""
    root = Path(root)
    files, _ = saved_clips.known_files(root, lib)
    found = index.read_record(root / "bank" / "content_bank.json", "moments")
    if found is None or not isinstance(found.get("never_used"), list):
        raise WatchError(f"{root / 'bank' / 'content_bank.json'} isn't there or has no never-shown list: run bank.py build first")
    record = footage_short.load_used(root / "shorts")
    used = saved_clips.lock_view(record, root, files=files)
    of = lambda e: [(saved_clips.lock_stem(v), float(a), float(b)) for v, a, b in (s[:3] for s in e.get("spans", []))]
    spans = [(*s, "posted") for e in used["shorts"] if footage_short.locked(e) for s in of(e)]
    shown = [(of(e), str(e.get("name"))) for e in record["shorts"] if not footage_short.locked(e)]
    spans += [(saved_clips.lock_stem(s[0]), float(s[1]), float(s[2]), "rejected") for s in footage_short.rejected_spans(used)]
    spans += [(n["video"], float(n["start_s"]), float(n["end_s"]), "never shown")
              for n in saved_clips.never_view(found["never_used"], root, files=files)]
    seen = [(r["video"], float(r["start_s"]), float(r["end_s"])) for r in read_watched(root)]
    spans += [(*s, "already watched") for s in repeats.everywhere(seen, files)]
    for run_ in (root / "review").glob("????-??-??/watch/watch.json"):
        state = read_state(run_.parent)
        spans += [(*s, f"given to Gemini in {CALLS} calls already") for c in state["clips"] if c.get("result") == "left out" and calls_of(state, c["clip"]) >= CALLS
                  for s in under_every_name(c, c["start_s"], c["end_s"], files)]
    scripts = repeats.scripts(examples or repeats.EXAMPLES)
    shown += [([(repeats.stem_of(f), a, b) for _, f, a, b in repeats.shots(script)], path.stem) for path, script in scripts]
    drafts = [(*s, name) for own, name in shown for s in [*own, *saved_clips.by_time(own, files, pad_s=0.0)[0]]]
    return {"spans": spans, "drafts": drafts, "topics": told(scripts, posted or repeats.POSTED), "bank": found, "files": files}


def on_file(rows, stem, place=None, padded=True):
    """rows (stem, from_s, to_s, ...) that are on a file, in its own seconds. place: a saved clip's {"recording", "from_s", "pad_s"},
    so that a lock on the recording it was cut from counts too, also where only the owner's own line says so."""
    out = [(a, b, *more) for v, a, b, *more in rows if v == stem]
    if place and place.get("recording") and place["recording"] != stem:
        pad = float(place.get("pad_s") or 0.0) if padded else 0.0
        out += [(a - place["from_s"] - pad, b - place["from_s"] + pad, *more) for v, a, b, *more in rows if v == place["recording"]]
    return out


def under_every_name(c, a, b, files):
    """Seconds a-b of a candidate as [(stem, from_s, to_s)] under every name of that gameplay: the file, the recording it was cut from
    (also where only the owner's own line says so), and every other file of those minutes by the names' times."""
    own, place = [(c["video"], a, b)], c.get("place")
    if place and place.get("recording") and place["recording"] != c["video"]:
        pad = float(place.get("pad_s") or 0.0)
        own.append((place["recording"], max(0.0, a + place["from_s"] - pad), b + place["from_s"] + pad))
    return repeats.everywhere(own, files)


def reasons(held, a, b):
    """Why seconds a-b are taken, in words, each once."""
    return ", ".join(dict.fromkeys(why for x, y, why in held if x < b and a < y))


def free_parts(a, b, held):
    """The parts of a-b, MIN_S or longer, that touch none of the held seconds."""
    return [(x, y) for x, y in make_short.without([(a, b)], [(x - EDGE_S, y + EDGE_S) for x, y, _ in held]) if y - x >= MIN_S]


def drafted(taken, c, a, b):
    """{draft: how many of a clip's seconds a-b it shows}, the most first. A second counts once a draft, however many of its shots, or
    of the names of that gameplay, have it."""
    parts = {}
    for x, y, name in on_file(taken["drafts"], c["video"], c.get("place"), padded=False):
        parts.setdefault(name, []).append((max(a, x), min(b, y)))
    out = {}
    for name, rows in parts.items():
        end = a
        for x, y in sorted(rows):
            out[name] = out.get(name, 0.0) + max(0.0, y - max(x, end))
            end = max(end, y)
    return dict(sorted(((name, round(s, 2)) for name, s in out.items() if s > 0.05), key=lambda kv: -kv[1]))


# --- Choosing ---

_graphics = []


def graphics():
    """Whether this machine has the NVIDIA card that reads and writes video fast (GitHub's hasn't)."""
    if not _graphics:
        _graphics.append(clip.pick_encoder("ffmpeg")[0] == "h264_nvenc")
    return _graphics[0]


def still_from(path, length):
    """The second from which the picture stands still to the end of the file, or its length. The PS5 goes on saving after the
    game is paused: 23 of the last 75 seconds of one clip were one picture (Dec 22), and Gemini is paid for by the second. It looks at
    the end first, and further back for as long as the picture already stood still where it began to look."""
    at = start = length
    while at > 0 and start <= at + STILL_GAP_S:
        end, at = min(length, at + 1.0), max(0.0, at - MAX_S - 5.0)            # a second of the last look again, so that no freeze falls between two
        said = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *(["-hwaccel", "cuda"] if graphics() else []), "-ss", f"{at:.3f}", "-t", f"{end - at:.3f}",
                               "-i", str(path), "-an", "-vf", STILL, "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
        starts = [at + float(x) for x in re.findall(r"freeze_start: ([\d.]+)", said)]
        ends = [at + float(x) for x in re.findall(r"freeze_end: ([\d.]+)", said)]
        for a, b in reversed(list(zip(starts, ends + [end] * (len(starts) - len(ends))))):
            if start - b > STILL_GAP_S:
                break
            start = min(start, a)
    return min(length, start + STILL_KEEP_S)


def story_hint(idx, a, b):
    """The index's own words that speak of a mission near a-b, or None. No tool can tell main story from a side quest: this only
    says when to ask."""
    for s in (idx or {}).get("segments") or []:
        for n in s.get("notable") or []:
            if a - STORY_ROOM_S <= n["t"] <= b + STORY_ROOM_S and STORY_WORDS.search(n["text"]):
                return f"the index says at {make_short.clock(n['t'])}: {n['text']}"
    return None


def too_broad(moments):
    """The posted topics that the bank marks on more than TOO_BROAD of its new moments: "wanted stars" fits almost any rising star and "stand
    in the road" any road (Dec 23: 4 % and 18 %), so such a mark doesn't say that a moment repeats one."""
    new = [set(m.get("repeats") or []) for m in moments if m["status"] == "new"]
    return {t for t in set().union(*new) if sum(t in names for names in new) > TOO_BROAD * len(new)}


def group_of(m, broad=(), ask=0):
    """Where a bank moment stands in the one list of what to watch (the owner's order, Dec 24): FIRST, OTHERS or LAST; a save of his that isn't
    first or last is SAVES. LAST: it repeats a posted topic (the bank's own mark; those of broad don't count), also with police in it. FIRST: the
    text says police, cop, officer or SWAT, or the bank calls it a reaction: his best Shorts, so also where the bank calls it a plain drive.
    FIRST too (Dec 24 b): somebody offers, bets, asks, threatens or gives a choice there (ask, the points of asks.ask_near).
    LAST too: a plain crash or drive, with nothing else in it that the bank has a name for (a chase, a stunt, a fall, stars ...); plain driving
    also when only the text says that somebody drives, and the bank found no more than a mechanic or a crash."""
    kinds, plain, text = set(m.get("kinds") or []), ("crash", "driving"), str(m["label"].get("text"))
    if set(m.get("repeats") or []) - set(broad):
        return LAST
    if POLICE.search(text) or "reaction" in (m["category"], *kinds) or ask >= asks.ENOUGH:
        return FIRST
    names = m["category"] in plain or m["category"] == "action" and (m["label"].get("kind") in plain or "crash" in kinds)
    return LAST if names and not kinds - {"crash"} or DRIVES.search(text) and not kinds - {"mechanic", "crash"} else OTHERS


def talk_of(m):
    """A moment's part of the group FIRST: 0 with subtitles (somebody talks, most likely), 2 a drive or a chase without any, 1 the rest. What
    the bank calls a reaction is never a plain drive."""
    if m.get("subtitles"):
        return 0
    kinds, text, rides = m.get("kinds") or [], str(m["label"].get("text")), ("driving", "chase")
    ride = m["category"] in rides or m["label"].get("kind") in rides or "chase" in kinds or DRIVES.search(text) or CHASES.search(text)
    return 2 if ride and "reaction" not in (m["category"], *kinds) else 1


def bank_moments(root, taken):
    """Every moment of the bank, its statuses read fresh, best first ("rank": bank.rank_key), each with its group ("group"). In the group FIRST
    two lists take turns, two to one: where somebody offers, asks or threatens, the strongest talk first; and the other police and reactions, by
    talk_of. A moment of the first list starts where that talk does, or Gemini would see what came of an offer and never hear it."""
    moments = bank.refresh(taken["bank"], Path(root) / "shorts")["moments"]
    broad, places, rows = too_broad(moments), asks.heard(Path(root)), []
    for m in moments:
        ask, at = asks.ask_near(m, places)
        rows.append({**m, "group": group_of(m, broad, ask), "repeat": bool(set(m.get("repeats") or []) - set(broad)), "rank": (0, *bank.rank_key(m)),
                     "ask": ask if ask >= asks.ENOUGH else 0})
        if rows[-1]["ask"] and rows[-1]["group"] == FIRST:
            rows[-1]["start_s"] = min(m["start_s"], at)
    first = sorted((m for m in rows if m["group"] == FIRST), key=lambda m: (m["status"] != "new", -m["ask"], talk_of(m), m["rank"]))
    for asks_, step in ((True, 1), (False, 2)):
        for n, m in enumerate(m for m in first if bool(m["ask"]) == asks_):
            m["rank"] = (step * (n + 1), not asks_)
    return sorted(rows, key=lambda m: (m["group"], m["rank"]))


def moments_in(row, moments):
    """The bank's moments inside a saved clip, in the clip's own seconds: its own, and those of the recording it was cut from."""
    out = []
    for m in moments:
        at = 0.0 if m["video"] == row["clip"] else row["from_s"] if m["video"] == row["recording"] else None
        if at is not None and 0 <= m["peak_s"] - at < row["duration_s"]:
            out.append({"start_s": max(0.0, m["start_s"] - at), "end_s": min(row["duration_s"], m["end_s"] - at), "peak": m["peak_s"] - at,
                        "status": m["status"], "group": SAVES if m["group"] == OTHERS else m["group"], "rank": m["rank"], "category": m["category"],
                        "repeat": m["repeat"],
                        "why": f"your saved clip, bank {m['id']}: {m['label']['text']}"})
    return out


def saved_candidates(root, lib, taken, moments):
    """(candidates, left out) of the owner's saved clips, newest first, what is left of one that was watched in part after the
    others: what can be said without opening a video. A clip of MAX_S or less is one candidate, watched whole, and stands in the list where its
    best free moment in the bank does. A longer one has one candidate for each of its new moments, best first, of which a run takes one; one
    that the bank found no moment in has its last MAX_S."""
    known, good, out = {r["stem"] for r in taken["bank"]["recordings"]}, [], []
    for row in reversed(saved_clips.survey(root, lib, MIN_S)):
        no = lambda why: out.append({"video": row["clip"], "from": "saved", "why": why})
        if index.off_limits(row["path"]):
            no("held out: never opened")
        elif row["kind"] == "none" or not row["duration_s"]:
            no(f"where it comes from isn't known, so its locks can't be checked ({row['why']})")
        elif row["recording"] not in known:
            no("not in the bank, so what may never be shown isn't known: "
               + ("the bank takes no clip under 15 s" if row["duration_s"] < BANK_FROM_S else "run bank.py build"))
        elif row["duration_s"] < MIN_S:
            no(f"only {row['duration_s']:.1f} s long")
        else:
            clip_ = {"video": row["clip"], "source": row["path"], "length": row["duration_s"], "from": "saved", "peak": None, "best": None, "category": None, "repeat": False,
                     "place": {k: row[k] for k in ("recording", "from_s", "pad_s")}, "group": SAVES, "rank": (), "why": "your saved clip"}
            inside = moments_in(row, moments)
            if row["duration_s"] <= MAX_S:                      # watched whole: its best moment that is still free only says where it stands
                held = on_file(taken["spans"], row["clip"], clip_["place"])
                free = [m for m in inside if m["status"] == "new" and not reasons(held, m["peak"], m["peak"])]
                for m in sorted(free, key=lambda m: (m["group"], m["rank"]))[:1]:
                    clip_ = {**clip_, "best": m["peak"], **{k: m[k] for k in ("group", "rank", "category", "why")},
                             "repeat": m["group"] == LAST and any(f["repeat"] for f in free)}
                good.append(clip_)
                continue
            if inside and not any(m["status"] == "new" for m in inside):
                no(f"none of its {len(inside)} moment(s) in the bank is new")
            good += [{**clip_, **m} for m in inside if m["status"] == "new"] if inside else [clip_]
    seen = [s for s in taken["spans"] if s[3] == "already watched"]
    return sorted(good, key=lambda c: bool(reasons(on_file(seen, c["video"], c["place"]), 0.0, c["length"]))), out


def bank_candidates(taken, moments):
    """The bank's "new" moments."""
    lengths = {f["stem"]: f["length"] for f in taken["files"]}
    return [{"video": m["video"], "source": m["path"], "length": lengths.get(m["video"]), "from": "bank", "peak": float(m["peak_s"]),
             "start_s": float(m["start_s"]), "end_s": float(m["end_s"]), "category": m["category"], "place": None, "group": m["group"], "rank": m["rank"],
             "why": f"bank {m['id']}: {m['label']['text']}"} for m in moments if m["status"] == "new"]


def window_of(c, taken, still=still_from):
    """(from_s, to_s, None) of the seconds of a candidate to watch, or (None, None, why not). A moment: itself with BANK_ROOM_S around
    it, and the free part must hold its peak. A saved clip without one: its last MAX_S before the picture freezes, without the seconds
    that are taken; of what is left, the part with its best moment ("best"), or else the part nearest the end, as he pressed save right after it happened."""
    held = on_file(taken["spans"], c["video"], c["place"])
    length = c["length"]
    if c["peak"] is None:
        a, b = max(0.0, length - MAX_S), length
    else:
        a, b = max(0.0, c["start_s"] - BANK_ROOM_S), min(length, c["end_s"] + BANK_ROOM_S)
        if b - a > MAX_S:
            a = max(a, min(c["peak"] - MAX_S / 2, b - MAX_S))
            b = a + MAX_S
    pick = lambda a, b: [p for p in free_parts(a, b, held) if c["peak"] is None or p[0] <= c["peak"] < p[1]]
    if pick(a, b) and (b > length - 1.0 or c["from"] == "saved"):        # only now is the video opened
        end = still(c["source"], length)
        b = min(b, end)
        a = max(0.0, b - MAX_S) if c["peak"] is None else a
        if b - a < MIN_S or c["peak"] is not None and c["peak"] >= end:
            return None, None, f"the picture stands still from {make_short.clock(end)}: too little is left"
    parts = pick(a, b)
    if not parts:
        return None, None, reasons(held, a, b) or "too short"
    a, b = next((p for p in parts if c.get("best") is not None and p[0] <= c["best"] < p[1]), parts[-1])
    for name, s in drafted(taken, c, a, b).items():
        if s >= DRAFT_S:
            return None, None, f"a draft exists: {name} shows {s:.1f} s of it"
    return round(a, 2), round(b, 2), None


def ahead(still, candidates, at_once=3):
    """still, looking at the next saved clips at the same time: each takes seconds, and most of them are asked for."""
    rows, known = list(dict.fromkeys((c["source"], c["length"]) for c in candidates if c["from"] == "saved")), {}

    def look(source, length):
        if source not in known:
            here = next((n for n, r in enumerate(rows) if r[0] == source), None)
            some = [(source, length)] if here is None else [r for r in rows[here:here + at_once] if r[0] not in known]
            with ThreadPoolExecutor(at_once) as pool:
                known.update(zip([r[0] for r in some], pool.map(lambda r: still(*r), some)))
        return known[source]
    return look


def turn(c):
    """A candidate's place in the one list: its group; in FIRST by its rank, whether he saved it or not; in the others his saves first,
    in the order they come in (newest first), then the bank's."""
    return (c["group"], *((0, c["rank"], c["from"] != "saved") if c["group"] == FIRST else (0,) if c["from"] == "saved" else (1, c["rank"])))


def newest_saves(saved, taken):
    """The saves that may have the one place that every run keeps for his newest one (the owner, Dec 24), newest first, and each one's moments
    best first: no second of it was watched, and it doesn't repeat a posted topic. What is taken shows when its seconds are chosen (window_of)."""
    seen = [s for s in taken["spans"] if s[3] == "already watched"]
    fresh = [c for c in saved if not c["repeat"] and not reasons(on_file(seen, c["video"], c["place"]), 0.0, c["length"])]
    order = list(dict.fromkeys(c["video"] for c in fresh))
    return sorted(fresh, key=lambda c: (order.index(c["video"]), turn(c)))


def choose(count, root=ROOT, lib=None, taken=None, still=still_from, log=print):
    """(chosen, left out): up to count clips of the one list (turn, group_of): police and reactions, the owner's other saves, the bank's other
    new moments, and last what repeats a posted topic or is a plain crash or drive. One place is kept for his newest save that is free
    (newest_saves): it is chosen before the others and stands where the list has it; without one the place goes to the next in the list. At
    most PER_CATEGORY of a kind and PER_RECORDING of a recording, saved or not, that one counted. A saved clip gives one a run; its other
    moments stay free for later ones. A chosen row: {"video", "source", "start_s", "end_s", "from", "why", "story"}."""
    root, lib = Path(root), Path(lib) if lib else Path(root) / "library"
    taken = taken or read_taken(root, lib)
    moments = bank_moments(root, taken)
    saved, out = saved_candidates(root, lib, taken, moments)
    mine = {c["video"] for c in saved + out}                  # the bank has these files' moments too: a save that waits or is left out stays out
    every = sorted(saved + [c for c in bank_candidates(taken, moments) if c["video"] not in mine], key=turn)
    chosen, stands, tally, done, failed = [], [], {}, set(), {}
    newest = newest_saves(saved, taken)
    still = ahead(still, [c for c in newest + every if c["length"] and Path(c["source"]).is_file()])
    for k, c in enumerate(newest + every):
        if len(chosen) >= count:
            break
        if c["video"] in done or k < len(newest) and chosen:          # his newest save has its place: the rest is the list
            continue
        limits = [(("recording", (c["place"] or {}).get("recording") or c["video"]), PER_RECORDING, "of its recording"),
                  *([(("category", c["category"]), PER_CATEGORY, f"of its kind ({c['category']})")] if c["category"] else [])]
        full = [f"it waits: this run has {most} clips {what} already" for key, most, what in limits if tally.get(key, 0) >= most]
        if full:
            if c["from"] == "saved":
                failed.setdefault(c["video"], {})[full[0]] = True
            continue
        if c["length"] is None or not Path(c["source"]).is_file() or index.off_limits(c["source"]):
            continue                                      # a recording that has left input: the bank still lists it
        a, b, why = window_of(c, taken, still)
        if why:
            if c["from"] == "saved":
                failed.setdefault(c["video"], {})[why] = True            # every reason once: its moments may each have another one
            continue
        if c["from"] == "saved":
            done.add(c["video"])
        for key, _, _ in limits:
            tally[key] = tally.get(key, 0) + 1
        place = c["place"] or {"recording": c["video"], "from_s": 0.0}
        hint = story_hint(index.read_index(lib / place["recording"] / "index.json"), a + place["from_s"], b + place["from_s"])
        chosen.append({"video": c["video"], "source": str(c["source"]), "start_s": a, "end_s": b, "from": c["from"], "why": c["why"], "story": hint,
                       "place": c["place"]})
        stands.append(next(n for n, x in enumerate(every) if x is c))
        taken["spans"] += [(*s, "chosen already") for s in under_every_name(c, a, b, taken["files"])]
    chosen = [row for _, row in sorted(zip(stands, chosen), key=lambda x: x[0])]
    for n, row in enumerate(chosen, 1):
        log(f"  {n:>2}. {chosen_line(row)}")
    return chosen, out + [{"video": v, "from": "saved", "why": "; ".join(whys)} for v, whys in failed.items() if v not in done]


def chosen_line(row):
    return (f"{row['video']}  {make_short.clock(row['start_s'])}-{make_short.clock(row['end_s'])} ({row['end_s'] - row['start_s']:.0f} s)  {row['why']}"
            + (f"  MAYBE STORY, ask the owner ({row['story']})" if row["story"] else ""))


# --- Cutting ---

def cut(rows, folder, log=print):
    """Cuts each row's seconds to folder\\<clip>.mp4: 540p, 30 pictures a second, with sound. A file that is there is whole (it
    gets its name last), so a run that was stopped goes on. Sets each row's "length_s", measured on the cut; one that can't be
    cut is left out and says why."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fast = graphics()
    codec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "27"] if fast else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27"]

    def one(row):
        out, part = folder / f"{row['clip']}.mp4", folder / f"{row['clip']}.part.mp4"
        if not out.is_file():
            seconds = row["end_s"] - row["start_s"]
            done = subprocess.run(["ffmpeg", "-v", "error", "-y", *(["-hwaccel", "cuda"] if fast else []), "-ss", f"{row['start_s']:.3f}",
                                   "-i", row["source"], "-t", f"{seconds:.3f}", "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=960:540", "-r", "30",
                                   *codec, "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(part)],
                                  capture_output=True, text=True, errors="replace")
            got = saved_clips.duration_of(part) if done.returncode == 0 else None
            if got is None or not -1.0 < got - seconds < 0.5:
                part.unlink(missing_ok=True)
                row["result"], row["why_not"] = "left out", f"it couldn't be cut: {done.stderr.strip()[-200:] or f'{got} s came out, not {seconds:.1f}'}"
                return
            part.replace(out)
        row["length_s"] = round(saved_clips.duration_of(out), 3)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, rows))
    for r in rows:
        if r.get("result"):
            log(f"  {r['clip']} ({r['video']}): left out, {r['why_not']}")
    good = [r["length_s"] for r in rows if "length_s" in r]
    log(f"Cut {len(good)} clip(s), {sum(good) / 60:.1f} min, in {folder}")


# --- Gemini's quota ---
# Measured on Dec 22 (48 clips, 7 calls) and Dec 23: a clip cost 2.6-4.4 % of the 5-hour quota and 0.6-1.1 % of the week, ranking 48
# notes 10 % and 2 %, ranking 6 notes 12 % and 3 %. The dearest numbers are used.

A_DAY, BATCH = 10, 8                     # clips; the owner's limit a day, and what one call took in 10-12 minutes
START_AT = 40                            # % of the 5-hour quota: no batch starts under it (the owner; one cost 35)
CLIP_5H, CLIP_WEEK, RANK_5H, RANK_WEEK = 4.4, 1.1, 12.0, 3.0


def read_quota(text):
    """{"five", "week" (% left), "week_reset" (a UTC time, or None)} from "agy usage", its Gemini lines only (Claude's have their
    own). Anything it can't read is a WatchError: no call starts on a guess."""
    got = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("\t")]
        if cells[0] == "Gemini Models" and len(cells) >= 3 and re.fullmatch(r"\d{1,3}%", cells[2]):
            name = {"Five Hour Limit Remaining": "five", "Weekly Limit Remaining": "week"}.get(cells[1])
            if name:
                got[name] = int(cells[2][:-1])
                if name == "week" and len(cells) > 3 and cells[3]:
                    try:
                        got["week_reset"] = datetime.fromisoformat(cells[3].replace("Z", "+00:00"))
                    except ValueError:
                        got.pop("week")
    if "five" not in got or "week" not in got:
        raise WatchError(f"agy usage doesn't say how much Gemini quota is left, so nothing was started. It said: {text.strip()[:300] or 'nothing'}")
    return {"week_reset": None, **got}


def may_watch(quota, today, now):
    """(how many clips may be watched now, why not more). today: the clips watched since midnight. What is left of the week is spread
    over the days to its reset, today's clips put back first, so a second run on one day gets no second share."""
    days = max(1, math.ceil((quota["week_reset"] - now).total_seconds() / 86400)) if quota["week_reset"] else 7
    share = (quota["week"] + today * CLIP_WEEK) / days
    if quota["five"] < START_AT:
        return 0, f"{quota['five']} % of the 5-hour quota is left, and nothing starts under {START_AT} %"
    limits = [(A_DAY - today, f"{A_DAY} clips a day at most, {today} watched today"),
              (int((share - RANK_WEEK) / CLIP_WEEK) - today, f"{quota['week']} % of the week is left for {days} day(s), {today} watched today"),
              (int((quota["five"] - RANK_5H) / CLIP_5H), f"{quota['five']} % of the 5-hour quota is left")]
    n, why = min(limits, key=lambda x: x[0])
    return max(0, n), why


# --- Calling agy ---

MODEL = "gemini-4-carbon-high"
WRITES = ("write_file", "edit_file")
LISTS = ("list_dir", "find_by_name", "grep_search")                      # agy says it has these; no real trace has shown one yet (Dec 23)
TOOLS = ("read_file", "view_file", *LISTS, *WRITES, "update_steps")      # the ten real traces used four of them; anything else is refused
NO_WORK = ("user_input", "error_message")                                # the trace's steps that Gemini had no part in: our prompt, an error
CALLS = 2                                                                # a clip goes into no more calls than this, opened or not
WAIT_S, WAIT_CLIP_S = 900, 300                                           # 8 clips took 12.6 minutes: this only ends a call that hangs
PATHLIKE = re.compile(r"^(?:[A-Za-z]:|~|\.\.|[\\/]|\w{2,}://)|[\\/]\.\.(?:[\\/]|$)")
PATH_KEY = re.compile(r"(?:path|dir|directory|folder|uri|url|root|cwd|file|file_?name)$", re.IGNORECASE)    # a setting that names a place
A_CLIP = re.compile(r"clips[\\/]+(\w+)\.mp4", re.IGNORECASE)
KINDS = ("test", "mystery", "npc", "story", "meme", "car")
BATCH_PROMPT = """Read brief.md in this folder first. Then watch these {n} clip(s), in this order:
{clips}
Watch each in full, with sound. Any start or end that you ask for must be inside the clip's length given here. After each clip save its
note, notes\\<number>.md, before you open the next clip. End every note with exactly these five lines:
PAYOFF SECOND: <one number, such as 31>
KIND: <one of: test, mystery, npc, story, meme, car>
STOP SCORE: <1-10>
PAYOFF SCORE: <1-10>
MAIN STORY: <yes, no or unsure> - <what you saw: an instruction line such as "Return to the truck", a mission partner, a cutscene>
{then}"""
NOTES_ONLY = """Work alone: no sub-agents, no commands, no browser, nothing outside this folder. Write only these notes. After the last note, stop."""
BEST_FIRST = """best first: at most {top}, at most {cars} of the kind car, at most {kind} of
any one kind. Fewer is fine, and so is none. Judge by the brief, not by the scores alone.
Write ranking.json in this folder, a JSON list and nothing else:
[{{"clip": "001", "title": "<the idea in at most 8 plain words>", "why": "<one short sentence: why a stranger would stay>",
   "first_line": "<the first line of voice, or the caption>", "risk": "<the biggest risk, one short sentence>"}}]
"""
NOTES_AND_RANKING = """After the last note, choose from these clips the ones that would make the best Shorts for this channel, """ + BEST_FIRST + """Leave out a clip
with a payoff score under {least}, and one that is already obvious.
Work alone: no sub-agents, no commands, no browser, nothing outside this folder. Write only these notes and ranking.json, then stop."""


def agy_command():
    """The real agy. While the tests' guard is on it is refused: a check that forgot its stand-in would spend the owner's quota."""
    if os.environ.get("GTA_TEST_GUARD"):
        raise WatchError("a test may not start the real agy")
    here = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    found = str(here) if here.is_file() else shutil.which("agy")
    if not found:
        raise WatchError("agy isn't installed, so Gemini can't be asked")
    return [found]


def quota_now(agy):
    try:
        done = subprocess.run([*agy, "usage"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise WatchError(f"agy usage gave no answer ({type(e).__name__}), so nothing was started") from None
    return read_quota(done.stdout)


def settings(node, key=""):
    """(the setting's name, its text) of every text in what a tool was given."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from settings(v, str(k))
    elif isinstance(node, list):
        for v in node:
            yield from settings(v, key)
    elif isinstance(node, str) and node.strip():
        yield key, node


def places(tool, given):
    """The texts in a tool's settings that name a place. What it writes, replaces or searches for is text, whatever it looks like: a note may
    begin with "~15s". Of a tool that reads or lists, any other setting that looks like a path is one."""
    return [t for k, t in settings(given) if PATH_KEY.search(k) or tool not in WRITES and k.lower() != "query" and PATHLIKE.search(t)]


def judge_trace(path, folder, may_write):
    """What agy did, from its own trace: {"problems", "unseen", "opened" {file: step}, "started", "written" {file: step}, "ended", "failed", "steps"};
    files as "clips/001.mp4". A problem is a tool that isn't in TOOLS, a sub-agent's step, a file outside its folder, a file written that it
    wasn't asked for, or a trace that can't be read or was made somewhere else: then nothing the call wrote can be trusted. "unseen": the
    trace can't show which clips were opened (a sub-agent's own steps aren't in it, a line can't be read, or it is of another folder). A
    clip that a refused tool names counts as begun. A last line cut short is a stopped call, no problem. "failed": the word it ended with when
    that isn't SUCCESS; no problem either, what it wrote before counts (Dec 22: a call that saved seven notes ended with ERROR). "steps": every line but the start,
    the end and NO_WORK, one that can't be read too: 0 only when the call never reached Gemini, and so cost nothing."""
    home = os.path.normcase(os.path.realpath(folder))
    out = {"problems": [], "unseen": False, "opened": {}, "started": {}, "written": {}, "ended": False, "failed": None, "steps": 0}

    def bad(what, unseen=False):
        out["unseen"] |= unseen
        if what not in out["problems"]:
            out["problems"].append(what)

    def inside(text):
        """A path of the trace as a file of the folder ("." is the folder itself), or None."""
        if "://" in text:
            return None
        full = os.path.normcase(os.path.realpath(os.path.join(folder, text)))
        return os.path.relpath(full, home).replace("\\", "/") if full == home or full.startswith(home + os.sep) else None
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    events = []
    for n, line in enumerate(lines):
        try:
            events.append(json.loads(line))
            if not isinstance(events[-1], dict):
                raise ValueError
        except ValueError:
            out["steps"] += 1
            if n < len(lines) - 1:
                bad(f"line {n + 1} of its trace can't be read", unseen=True)
    events = [e for e in events if isinstance(e, dict)]
    started = next((e.get("init") or {} for e in events if e.get("event") == "init"), None)
    if started is None:
        bad("it left no trace that says where it started", unseen=True)
    elif os.path.normcase(os.path.realpath(str(started.get("cwd")))) != home:
        bad(f"it started in {started.get('cwd')}, not in its folder", unseen=True)
    for n, e in enumerate(events):
        if e.get("event") == "result":
            status = (e.get("result") or {}).get("status")
            out["ended"], out["failed"] = True, None if status in (None, "SUCCESS") else str(status)
        step = e.get("step_update") or {}
        kind = str(step.get("step_type"))
        out["steps"] += e.get("event") not in ("init", "result") and kind not in NO_WORK
        if kind != "tool" and not step.get("tool_name"):
            if kind != "agent_response" and re.search("agent|command|browser", kind):
                bad(f"it did a step of the kind {kind}", unseen="agent" in kind)
            continue
        tool, given = str(step.get("tool_name")), (step.get("tool_info") or {}).get("parameters") or {}
        if tool not in TOOLS:
            bad(f"it used the tool {tool}", unseen=bool(re.search("agent|workflow", tool)))
            for clip in (c for _, text in settings(given) for c in A_CLIP.findall(text)):
                out["started"].setdefault(f"clips/{clip}.mp4", n)
            continue
        if tool == "update_steps":
            continue
        named = places(tool, given)
        if not named and tool not in LISTS:
            bad(f"it used {tool} on no file it names")
        for text in named:
            name, done = inside(text), step.get("state") == "DONE"
            if name is None:
                bad(f"it used {tool} on {text}, outside its folder")
            elif tool in WRITES:
                if name not in may_write:
                    bad(f"it wrote {name}, which it wasn't asked for")
                elif done:
                    out["written"].setdefault(name, n)
            elif tool not in LISTS:
                out["opened" if done else "started"].setdefault(name, n)
    return out


def started_of(verdict):
    """The clips a call opened, or had begun to open when it stopped: their quota is spent."""
    names = {*verdict["opened"], *verdict["started"]}
    return {Path(n).stem for n in names if n and n.startswith("clips/")}


def run_agy(agy, prompt, folder, trace, limit_s, on_start=lambda pid: None, watch=lambda: None, sleep=time.sleep):
    """One headless call from folder, its trace written straight to a file, so it is there whatever happens to this program. Not
    under heavy.py's lock: the laptop is free while Google works."""
    trace = Path(trace)
    trace.parent.mkdir(parents=True, exist_ok=True)
    args = [*agy, "-p", prompt, "--mode", "accept-edits", "--model", MODEL, "--output-format", "stream-json"]
    with open(trace, "wb") as out, open(trace.with_suffix(".err"), "wb") as err:
        child = subprocess.Popen(args, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        try:
            on_start(child.pid)
            end = time.monotonic() + limit_s
            while child.poll() is None:
                if time.monotonic() > end:
                    break
                watch()
                sleep(1.0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    return child.returncode


# --- Notes ---

CLOCK = r"0?[01]:[0-5]\d(?:\.\d+)?"          # 0:31 or 1:02.5: a clip is 75 s at most (MAX_S), so 9:16 (a picture's shape) is none
SECOND = rf"({CLOCK}|\d+(?:\.\d+)?(?![\d.]*:\d))"


def seconds_of(text):
    """31, 31.5, 0:31 or 1:02.5 as seconds."""
    minutes, _, rest = text.rpartition(":")
    return 60.0 * int(minutes or 0) + float(rest)


def read_note(text):
    """{"payoff_s", "kind", "stop", "payoff", "story" ("yes", "no", "unsure"), "story_why", "what", "first_line", "problems",
    "payoff_text", "takeaway", "obvious" ("yes", "no", "unsure", or None: it doesn't say), "obvious_why"}. The five fixed lines count; where
    one is missing, the same thing in the note's own words (Dec 22's notes have no fixed lines). A number it can't find is None, and MAIN
    STORY it can't find is "unsure"."""
    plain = re.sub(r"[*`]", "", text)
    last = lambda pattern: (re.findall(pattern, plain, re.IGNORECASE | re.MULTILINE) or [None])[-1]
    part = lambda name: next((" ".join(m.split()) for m in re.findall(rf"^[-\s]*{name}[^:\n]*:[ \t]*(.*(?:\n[ \t]+[-\w].*)*)", plain, re.IGNORECASE | re.MULTILINE)
                              if m.strip()), "")
    payoff_text = part("(?:the )?payoff(?! sco| sec)")
    second = last(rf"^[-\s]*payoff second:\s*{SECOND}")
    if second is None:
        found = re.search(rf"payoff second:?\s*{SECOND}|\b{SECOND}(?:\s*s?\s*[-\u2013]\s*[\d.]+)?\s*s\b|\b({CLOCK})\b", payoff_text, re.IGNORECASE)
        second = next((g for g in found.groups() if g), None) if found else None
    kind = str(last(r"^[-\s]*kind:\s*([a-z]+)") or "").lower()
    score = lambda name: (lambda s: int(s) if s and 1 <= int(s) <= 10 else None)(last(rf"^[-\s]*{name} score[^:\n]*:\s*(\d+)"))
    story = last(r"^[-\s]*main story:\s*(yes|no|unsure)\b[ \t]*[-\u2013\u2014:.,]*[ \t]*(.*)$") or ("unsure", "its note doesn't say")
    obvious = last(r"^[-\s]*already obvious\b(?:[?: \t\u2013\u2014-]*|[^:\n]*:[ \t]*)\b(yes|no|unsure)\b[ \t]*[-\u2013\u2014:.,;]*[ \t]*(.*)$") or (None, "")
    return {"payoff_s": seconds_of(second) if second is not None else None, "kind": kind if kind in KINDS else None, "stop": score("stop"),
            "payoff": score("payoff"), "story": story[0].lower(), "story_why": story[1].strip(), "what": part("what happens"),
            "first_line": part("first line"), "problems": part("problems"), "payoff_text": payoff_text, "takeaway": part("viewer takeaway"),
            "obvious": obvious[0] and obvious[0].lower(), "obvious_why": obvious[1].strip().rstrip(".")}


def note_fault(note, length_s):
    """Why a note can't be used, or None."""
    missing = [name for key, name in (("payoff_s", "payoff second"), ("kind", "kind"), ("stop", "stop score"), ("payoff", "payoff score"),
                                      ("what", "what happens")) if note[key] in (None, "")]
    if missing:
        return f"its note has no {' and no '.join(missing)}"
    if not 0 <= note["payoff_s"] <= length_s:
        return f"its note puts the payoff at {note['payoff_s']:g} s, but the clip is {length_s:.1f} s long"
    return None


# --- A day's run ---

def day_folder(root, now):
    """The folder to work in: the newest one whose run isn't finished, else today's. A run that stopped before midnight goes on."""
    for path in sorted((Path(root) / "review").glob("????-??-??/watch/watch.json"), reverse=True):
        if not read_state(path.parent).get("finished"):
            return path.parent
    return Path(root) / "review" / now.astimezone().strftime("%Y-%m-%d") / "watch"


def read_state(folder):
    path = Path(folder) / "watch.json"
    if not path.is_file():
        return {"clips": [], "batches": [], "finished": True}
    got = index.read_json(path)
    if not isinstance(got, dict) or not isinstance(got.get("clips"), list) or not isinstance(got.get("batches"), list):
        raise WatchError(f"{path} can't be read, so what was watched in that run isn't known. Nothing was started")
    return got


def write_state(folder, state):
    index.write_json(Path(folder) / "watch.json", state)


def pending(state):
    """The clips that Gemini hasn't opened yet."""
    return [c for c in state["clips"] if not c.get("result")]


def drop_taken(state, taken, log=print):
    """A clip that waited (for quota, or since a stop) while the owner posted or rejected its seconds is not watched any more."""
    for c in pending(state):
        why = reasons(on_file(taken["spans"], c["video"], c.get("place")), c["start_s"], c["end_s"])
        if why:
            c["result"], c["why_not"] = "left out", f"its seconds are {why} now"
            log(f"  {c['clip']}: left out, {c['why_not']}")


def calls_of(state, clip):
    """How many calls a clip was in. One that did no step at all (no internet, not signed in) never reached Gemini, and doesn't count."""
    return sum(clip in b["clips"] and b.get("steps") != 0 for b in state["batches"])


def harvest(folder, state, batch, root, today, log=print):
    """Takes in what a call left, whether it ended or was stopped: its trace first, then the notes. Every clip it opened is watched,
    and goes in the record before anything else, so it is never asked for again: "note" (a note it wrote after opening the clip),
    "no note" (it stopped half way) or "rejected". A clip it never opened cost nothing: it waits for one more call, and after CALLS
    of them it is left out. Only when the trace can't show what was opened are all of that call's clips spent."""
    folder = Path(folder)
    home = folder / "gemini"
    may_write = {f"notes/{c}.md" for c in batch["clips"]} | ({"ranking.json"} if batch.get("ranks") else set())
    verdict = judge_trace(folder / "agy" / f"{batch['name']}.jsonl", home, may_write)
    batch["steps"] = verdict["steps"]
    if (home / "ranking.json").is_file():                # kept beside the trace: the next call finds none, and none is taken for its own
        kept = folder / "agy" / f"{batch['name']}-ranking.json"
        (home / "ranking.json").replace(kept)
        if batch.get("ranks") and "ranking.json" in verdict["written"] and not verdict["problems"]:
            batch["ranking"] = read_ranking(kept, batch["clips"])
    opened, rows = started_of(verdict), []
    for c in state["clips"]:
        if c["clip"] not in batch["clips"] or c.get("result"):
            continue
        note, name = home / "notes" / f"{c['clip']}.md", f"notes/{c['clip']}.md"
        if c["clip"] not in opened and not (verdict["unseen"] and verdict["steps"]):
            if note.is_file():                           # made up: kept beside the trace, where the next call can't take it for done
                note.replace(folder / "agy" / f"{batch['name']}-{c['clip']}-never-opened.md")
                log(f"  {c['clip']}: Gemini wrote a note without opening the clip. It isn't used")
            if calls_of(state, c["clip"]) >= CALLS:
                c["result"], c["why_not"] = "left out", f"it was in {CALLS} calls, and Gemini never opened it"
            continue
        read_at, wrote_at = verdict["opened"].get(f"clips/{c['clip']}.mp4"), verdict["written"].get(name)
        if verdict["problems"]:
            c["result"], c["why_not"] = "rejected", "the call was rejected: " + "; ".join(verdict["problems"][:3])
        elif not note.is_file() or wrote_at is None:
            c["result"], c["why_not"] = "no note", "Gemini opened it, but stopped before its note was saved"
        elif read_at is None or wrote_at < read_at:
            c["result"], c["why_not"] = "rejected", "its note was written before Gemini had seen the clip"
        else:
            c["result"] = "note"
        rows.append({"video": c["video"], "start_s": c["start_s"], "end_s": c["end_s"], "day": today, "clip": f"{folder.parent.name}/watch/{c['clip']}",
                     "result": c["result"]})
    add_watched(rows, root)
    batch.update(open=False, problems=verdict["problems"], ended=verdict["ended"])
    write_state(folder, state)
    done = [r["clip"][-3:] for r in rows if r["result"] == "note"]
    log(f"  {batch['name']}: {len(done)} note(s) ({', '.join(done) or 'none'})" + ("" if verdict["ended"] else "; the call stopped before its end"))
    for p in verdict["problems"]:
        log(f"  REJECTED {batch['name']}: {p}. None of its notes is used.")
    return verdict


def finish_open(folder, state, root, today, alive=heavy.process_created, sleep=time.sleep, log=print):
    """A run that was stopped may have left a call that still works: it is waited for, never started again."""
    for batch in [b for b in state["batches"] if b.get("open")]:
        told, end = False, time.monotonic() + WAIT_S + WAIT_CLIP_S * len(batch["clips"])
        while batch.get("pid") and same_process(batch, alive) and time.monotonic() < end:
            if not told:
                log(f"{batch['name']} from the run before still works (process {batch['pid']}): waiting for it")
                told = True
            sleep(1.0)
        harvest(folder, state, batch, root, today, log)


def same_process(batch, alive):
    created = alive(batch["pid"])
    return created is not None and abs(created - (batch.get("created") or created)) < 2.0


def write_brief(path, topics=None):
    """The owner's brief as it is, and after it what the channel told already."""
    posted, drafts = [f"- {t.get('name')}" for t in (topics or {}).get("posted") or []], [f"- {t}" for t in (topics or {}).get("drafts") or []]
    more = "\n\nWhat this channel told already\n" + "\n".join(["Posted:"] * bool(posted) + posted + ["Drafts and scripts:"] * bool(drafts) + drafts) + (
        "\nWrite your note for every clip all the same. If a clip tells one of these again, begin its Problems line with REPEATS and that name. "
        "When you choose ideas, one of these again is worth less than something new.\n") if posted or drafts else ""
    Path(path).write_bytes(BRIEF.read_bytes() + more.encode("utf-8"))


def watch_batch(folder, state, clips, root, agy, today, log=print, sleep=time.sleep, topics=None):
    """One call for these clips. The state says it is open before it starts, so a stop at any moment is seen by the next run. While no clip has a
    note yet it is asked to rank its clips too ("ranks"): when no other call has to follow, that is the ranking, for next to nothing (a call
    that only ranks cost 12 % of the 5 hours, as much as three clips)."""
    folder = Path(folder)
    home = folder / "gemini"
    (home / "notes").mkdir(parents=True, exist_ok=True)
    write_brief(home / "brief.md", topics)
    batch = {"name": f"batch{len(state['batches']) + 1}", "clips": [c["clip"] for c in clips], "open": True, "pid": None,
             "ranks": not any(c.get("result") == "note" for c in state["clips"])}
    state["batches"].append(batch)
    write_state(folder, state)
    lines = "\n".join(f"clips\\{c['clip']}.mp4: {math.floor(c['length_s'] * 10) / 10:.1f} s long" for c in clips)
    log(f"Gemini watches {len(clips)} clip(s), about {max(1, round(1.4 * len(clips)))} minutes ({batch['name']})")
    saved = set()

    def on_start(pid):
        batch.update(pid=pid, created=heavy.process_created(pid))
        write_state(folder, state)

    def look():
        for c in clips:
            if c["clip"] not in saved and (home / "notes" / f"{c['clip']}.md").is_file():
                saved.add(c["clip"])
                log(f"  note {c['clip']} saved ({len(saved)} of {len(clips)})")
    then = NOTES_AND_RANKING.format(top=TOP, cars=CARS, kind=A_KIND, least=PAYOFF_FROM) if batch["ranks"] else NOTES_ONLY
    run_agy(agy, BATCH_PROMPT.format(n=len(clips), clips=lines, then=then), home, folder / "agy" / f"{batch['name']}.jsonl", WAIT_S + WAIT_CLIP_S * len(clips),
            on_start, look, sleep)
    return harvest(folder, state, batch, root, today, log)


@contextmanager
def alone(root):
    """One watch.py at a time, whatever the day: two would pay for the same clips. (A lock in each day's folder let a second one start just
    after midnight.)"""
    lock = Path(root) / "review" / "_watch_running.json"
    try:
        token = heavy.acquire("watch.py", lock, env={})
    except heavy.Busy as e:
        raise WatchError(f"watch.py is running already (process {(e.held or {}).get('pid', '?')}): wait for it to end") from None
    try:
        yield
    finally:
        heavy.release(token, lock, env={})


# --- Does the note fit the picture? ---
# On Dec 22 one of 49 notes described another clip altogether (008): Gemini can mix two up. So a local model says what 3 frames
# around the payoff show, without the note; a second question, without the frames, says what the note claims for those seconds;
# a third compares the two, topic by topic; and the rule below decides, in code. The model is never asked "is this note right?".

READER = index.MODEL
READ, CLAIM, COMPARE = "watch_read_v1", "watch_claim_v1", "watch_compare_v1"         # prompts/<name>.txt
PROOF = HERE / "prompts" / "watch_check_proof.json"                                 # how well this did on Dec 22's notes (watch_proof.py)
FRAMES_AT = (-1.0, 0.5, 2.0)             # seconds from the payoff
TOPICS = ("place", "people", "vehicles", "event")
MIN_MATCHES, MIN_SCORE = 2, 1            # topics that match, and matches less clashes
SAME_WORDS, LONG_WORDS, LONG_LETTERS = 4, 3, 15       # words in a row, read in the picture and quoted in the note: the same moment
LIGHTS = ["bright day", "cloudy day", "sunset or dawn", "night", "indoors", "unclear"]
LINE = {"type": "string"}
SEEN = {"place": LINE, "light": {"type": "string", "enum": LIGHTS}, "main_person": LINE, "others": LINE, "vehicles": LINE, "happening": LINE,
        "stands_out": LINE, "words": {"type": "array", "items": LINE, "maxItems": 8}}
CLAIMED = {"place": LINE, "light": SEEN["light"], "people": LINE, "vehicles": LINE, "event": LINE}
TOPIC = {"type": "object", "properties": {"why": LINE, "verdict": {"type": "string", "enum": ["match", "clash", "unsaid"]}}, "required": ["why", "verdict"]}
NOTHING = {"", "none", "unclear", "nothing", "n/a", "no one", "nobody"}


def ask_local(name, fill, properties, jpeg=None):
    """One question to the local model (prompts/<name>.txt, its {PLACES} filled in), with a picture or without. The answer as a
    dict with every one of properties, or None after two answers that can't be used."""
    if os.environ.get("GTA_TEST_GUARD"):
        raise WatchError("a test may not ask the real model")
    text = vlm.load_prompt(name)[0]
    for k, v in fill.items():
        text = text.replace("{" + k + "}", v)
    schema = {"type": "object", "properties": properties, "required": list(properties)}
    for seed in (42, 43):
        body = index.build_request(READER, text, base64.b64encode(Path(jpeg).read_bytes()).decode("ascii") if jpeg else None, [], schema,
                                   {"temperature": 0, "seed": seed, "num_ctx": 6144, "num_predict": 500})
        if not jpeg:
            del body["messages"][0]["images"]
        try:
            said = vlm.http_json(vlm.OLLAMA_URL + "/api/chat", body, timeout=index.CALL_TIMEOUT)
        except OSError as e:
            raise WatchError(f"Ollama stopped answering ({e}). Start it and run the same command again: nothing is lost") from None
        try:
            got = json.loads(said["message"]["content"])
            if isinstance(got, dict) and set(properties) <= set(got):
                return got
        except (KeyError, TypeError, ValueError):
            pass
    return None


def payoff_frames(mp4, payoff_s, length_s, out):
    """3 frames of the cut clip around its payoff, one above the other."""
    times = [max(0.0, min(length_s - 0.15, payoff_s + d)) for d in FRAMES_AT]
    inputs = [x for t in times for x in ("-ss", f"{t:.3f}", "-i", str(mp4))]
    each = "".join(f"[{n}:v]trim=end_frame=1,scale=960:540[f{n}];" for n in range(len(times)))
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", each + "[f0][f1][f2]vstack=3", "-frames:v", "1", "-q:v", "3", str(out)],
                          capture_output=True, text=True, errors="replace")
    return Path(out) if done.returncode == 0 and Path(out).is_file() else None


def nothing(text):
    return str(text).strip().lower().strip(". ") in NOTHING


def seen_side(seen):
    """What the reader saw, in the topics of the comparison."""
    main = "" if "vehicle" in seen["main_person"].lower()[:16] else seen["main_person"]
    people = "; ".join(x for x in (main, seen["others"]) if not nothing(x))
    return {"place": seen["place"], "people": people or "none", "vehicles": seen["vehicles"], "event": f"{seen['happening']} {seen['stands_out']}"}


def plain_words(text):
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("\u2019", "'")).split()


def quoted_words(seen, note_text):
    """A run of words that the reader read in the picture (a subtitle, a sign) and the note quotes too, or None."""
    note = " " + " ".join(plain_words(note_text)) + " "
    for line in seen["words"]:
        words = plain_words(line)
        for size in range(len(words), LONG_WORDS - 1, -1):
            for n in range(len(words) - size + 1):
                run = " ".join(words[n:n + size])
                if (size >= SAME_WORDS or len(run.replace(" ", "")) >= LONG_LETTERS) and f" {run} " in note:
                    return run
    return None


def fits(claim, seen, topics, note_text):
    """(whether the note and the picture can be the same moment, why). topics: the comparer's {topic: {"why", "verdict"}}; a topic that
    one side says nothing about never counts."""
    words = quoted_words(seen, note_text)
    if words:
        return True, f'both have the words "{words}"'
    side = seen_side(seen)
    said = {t: "unsaid" if nothing(claim[t]) or nothing(side[t]) else topics[t]["verdict"] for t in TOPICS}
    day = ("bright day", "cloudy day")
    dark = claim["light"] in day and seen["light"] == "night" or claim["light"] == "night" and seen["light"] in day
    match, clash = [t for t in TOPICS if said[t] == "match"], [t for t in TOPICS if said[t] == "clash"] + ["day or night"] * dark
    ok = len(match) >= MIN_MATCHES and len(match) - len(clash) >= MIN_SCORE
    return ok, f"the same: {', '.join(match) or 'nothing'}; different: {', '.join(clash) or 'nothing'}"


def check_note(text, mp4, length_s, sheet, ask=ask_local):
    """{"fits": True, False, or None when it couldn't be checked, "why", "seen", "claim", "topics"} for one note and its clip. The
    reader is asked first, and gets nothing of the note but the second to look at."""
    note = read_note(text)
    out = {"fits": None, "why": note_fault(note, length_s), "seen": None, "claim": None, "topics": None}
    if out["why"]:
        return out
    picture = payoff_frames(mp4, note["payoff_s"], length_s, sheet)
    out["seen"] = picture and ask(READ, {}, SEEN, picture)
    told = f"{note['what']}\nTHE BIG MOMENT: {note['payoff_text']}"
    told = re.sub(r"\bJason\b", "the player (a man)", re.sub(r"\bLucia\b", "the player (a woman)", told))       # a picture shows no names
    out["claim"] = out["seen"] and ask(CLAIM, {"NOTE": told, "SECOND": f"{note['payoff_s']:g}"}, CLAIMED)
    if out["claim"]:
        table = lambda side: "\n".join(f"{t}: {side[t]}" for t in TOPICS)
        out["topics"] = ask(COMPARE, {"NOTE": table(out["claim"]), "FRAMES": table(seen_side(out["seen"]))}, dict.fromkeys(TOPICS, TOPIC))
    if not out["topics"]:
        out["why"] = "the local model gave no usable answer"
        return out
    out["fits"], out["why"] = fits(out["claim"], out["seen"], out["topics"], text)
    return out


def reader_ready():
    """Stops the run before any quota is spent when the local model can't be asked: then no idea could say whether its note was checked."""
    try:
        vlm.check_ollama(READER)
    except vlm.VlmError as e:
        raise WatchError(f"{e}. Nothing was started: without it no note can be checked. Start Ollama and run the same command again") from None


def room_for_reader(log=print):
    """Lets the model go when memory runs low, and stops when that doesn't help (index.py's limits)."""
    free = index.free_ram_gb()
    if free is not None and free < index.MIN_FREE_RAM_GB:
        vlm.unload(READER)
        free = index.free_ram_gb()
        if free is not None and free < index.MIN_FREE_RAM_GB:
            raise WatchError(f"only {free:.1f} GB of memory is free. Close something and run the same command again: nothing is lost")
        log("  memory was low: the local model was let go, and loads again")


def check_notes(folder, state, ask=ask_local, log=print):
    """Checks each new note against its clip's frames, and keeps what came out with the clip."""
    folder = Path(folder)
    (folder / "frames").mkdir(exist_ok=True)
    for c in state["clips"]:
        if c.get("result") != "note" or c.get("check"):
            continue
        if ask is ask_local:
            room_for_reader(log)
        text = (folder / "gemini" / "notes" / f"{c['clip']}.md").read_text(encoding="utf-8", errors="replace")
        c["check"] = check_note(text, folder / "gemini" / "clips" / f"{c['clip']}.mp4", c["length_s"], folder / "frames" / f"{c['clip']}.jpg", ask)
        write_state(folder, state)
        log(f"  {c['clip']}: " + {True: "the frames fit the note", False: "THE FRAMES DON'T FIT THE NOTE", None: "NOT CHECKED"}[c["check"]["fits"]] + f" ({c['check']['why']})")


def prompts_hash():
    """What the check is made of: another prompt or rule is another check, whose results nobody has measured."""
    rule = [READER, FRAMES_AT, TOPICS, MIN_MATCHES, MIN_SCORE, SAME_WORDS, LONG_WORDS, LONG_LETTERS]
    return hashlib.sha256(json.dumps([*(vlm.load_prompt(n)[1] for n in (READ, CLAIM, COMPARE)), rule]).encode()).hexdigest()[:16]


def reliable(proof=None):
    """(whether the check may be trusted, its numbers in words). The owner's bar, on Dec 22's notes: at most 6 of 48 good notes flagged, at
    least 16 of 20 wrong pairs caught, and the note that really was wrong (008) caught."""
    got = proof or index.read_json(PROOF)
    if not isinstance(got, dict) or got.get("check") != prompts_hash():
        return False, "this version of the check was never measured"
    ok = got["flagged"] <= 6 and got["good"] == 48 and got["caught"] >= 16 and got["wrong"] == 20 and got["known_wrong_caught"] is True
    return ok, (f"it flagged {got['flagged']} of {got['good']} good notes and caught {got['caught']} of {got['wrong']} wrong ones"
                + ("" if got["known_wrong_caught"] else ", and missed the one real wrong note"))


# --- Ranking ---
# Gemini has no tool that lists a folder (Dec 23: it guessed file names for 8 minutes): a prompt names every file it needs.

TOP, CARS, A_KIND, PAYOFF_FROM = 5, 1, 2, 6        # ideas on the page, of them cars, of one kind; the lowest payoff score
UNSAID = "its note doesn't say"
RANK_PROMPT = """Read brief.md in this folder first, then these {n} notes, and no other file: {notes}.
Each note is about one clip that somebody watched; its number is its file name.
Choose the clips that would make the best Shorts for this channel, """ + BEST_FIRST + """Work alone: no sub-agents, no commands, no browser, nothing outside this folder. Write only ranking.json, then stop."""


def note_of(folder, c):
    return read_note((Path(folder) / "gemini" / "notes" / f"{c['clip']}.md").read_text(encoding="utf-8", errors="replace"))


def why_not(folder, c, taken):
    """Why a clip is no idea, in plain words, or None. Asked anew each time the page is made: the owner may have posted since."""
    if c.get("result") != "note":
        return {None: "not watched yet"}.get(c.get("result")) or c.get("why_not") or c["result"]
    held = reasons(on_file(taken["spans"], c["video"], c.get("place")), c["start_s"], c["end_s"]).replace("already watched", "").strip(", ")
    note = note_of(folder, c)
    if held:
        return f"its seconds are {held} now"
    if note_fault(note, c["length_s"]):
        return f"its note can't be used: {note_fault(note, c['length_s'])}"
    if note["obvious"] == "yes":                         # before the score: the brief caps such a clip at 4, and that isn't why
        return f"already obvious: {note['obvious_why'] or 'nearly every GTA player knows it'}"
    if note["payoff"] < PAYOFF_FROM:
        return f"payoff score {note['payoff']} of 10: nothing under {PAYOFF_FROM} is an idea"
    return None


def badge_of(c):
    """What to say on an idea whose note the frame check doesn't stand behind, or None. The check only warns: on Dec 22 it flagged 8 of 48
    good notes, and the owner sees in two seconds of video what it can't."""
    check = c.get("check") or {}
    if check.get("fits") is True:
        return None
    if check.get("fits") is False:
        return f"The picture may not match this note. Watch the clip before you believe its text. (The check found {check['why']}.)"
    return f"Not checked: nobody compared this note with the picture ({check.get('why') or 'the check was not done yet'}). Watch the clip before you believe its text."


def pick(order, kinds):
    """The first clips of order that keep the owner's limits: TOP in all, CARS cars, A_KIND of one kind. kinds: {clip: kind} of the
    clips that may be ideas at all; any other name, or one twice, is passed over."""
    out = []
    for clip in order:
        kind = kinds.get(clip)
        same = sum(1 for c in out if kinds[c] == kind)
        if kind and clip not in out and len(out) < TOP and same < (CARS if kind == "car" else A_KIND):
            out.append(clip)
    return out


def read_ranking(path, clips):
    """{clip: its row}, best first, of a ranking.json about these clips; {} when it chose none of them, and None when it says nothing: it isn't
    there, isn't a list, or names none of them."""
    got = index.read_json(path) if Path(path).is_file() else None
    if not isinstance(got, list):
        return None
    rows = {r["clip"]: {k: str(r.get(k) or "") for k in ("title", "why", "first_line", "risk")} for r in got if isinstance(r, dict) and r.get("clip") in list(clips)}
    return rows if rows or not got else None


def rank(folder, state, taken, agy, quota, log=print, sleep=time.sleep, may_call=True):
    """Sets state["ideas"], best first, from the notes that can be used. Gemini puts them in order: at the end of the call that watched them, when
    all are of one call, and otherwise in a call of its own, from the notes alone. Their own scores do when that one call left no ranking (it
    is never asked again), with fewer than two notes, without quota, after a call that failed (may_call), or when the call that ranks fails or
    did something it may not. What the scores decided is looked at again by the next run: the same notes go into CALLS ranking calls at most."""
    folder = Path(folder)
    notes = {c["clip"]: note_of(folder, c) for c in state["clips"] if why_not(folder, c, taken) is None}
    by_score, kinds = sorted(notes, key=lambda c: (-notes[c]["payoff"], -notes[c]["stop"], c)), {c: n["kind"] for c, n in notes.items()}
    last = state.get("ranking") or {}
    of, one = sorted(notes), next((b for b in reversed(state["batches"]) if b.get("ranks") and set(notes) <= set(b["clips"])), None)
    tried = sum(set(notes) <= set(r) for r in state.get("rankings", []))
    if last and set(notes) <= set(last["of"]) and last["how"] == "by Gemini":            # a clip less needs no new call
        of, ranked, how = last["of"], last["rows"], last["how"]
    elif one:
        ranked, how = one.get("ranking"), "by Gemini"
        if ranked is None:
            ranked, how = {}, "by their scores: the call that watched them left no ranking"
    elif len(notes) < 2 or not may_call or tried >= CALLS or quota["five"] < RANK_5H or quota["week"] < RANK_WEEK:
        ranked, how = {}, "by their scores" + ("" if len(notes) < 2 else f": the ranking call failed {tried} times" if tried >= CALLS else
                                               ": the last call failed, so none was made to rank them" if not may_call else ": too little Gemini quota was left to rank them")
    else:
        home = folder / "ranking" / f"{len(state.get('rankings', [])) + 1}"
        (home / "notes").mkdir(parents=True, exist_ok=True)
        write_brief(home / "brief.md", taken["topics"])
        for c in notes:
            shutil.copyfile(folder / "gemini" / "notes" / f"{c}.md", home / "notes" / f"{c}.md")
        state.setdefault("rankings", []).append(sorted(notes))
        write_state(folder, state)
        log(f"Gemini ranks {len(notes)} note(s), about 4 minutes")
        trace = folder / "agy" / f"ranking{home.name}.jsonl"
        run_agy(agy, RANK_PROMPT.format(n=len(notes), notes=", ".join(f"notes\\{c}.md" for c in sorted(notes)), top=TOP, cars=CARS, kind=A_KIND), home, trace, WAIT_S, sleep=sleep)
        verdict, ranked, how = judge_trace(trace, home, {"ranking.json"}), read_ranking(home / "ranking.json", notes), "by Gemini"
        if verdict["problems"] or ranked is None:
            ranked, how = {}, "by their scores: the ranking call " + (f"was rejected ({verdict['problems'][0]})" if verdict["problems"] else "failed")
            log(f"  {how}. Run the same command again later: it asks once more" if tried + 1 < CALLS else f"  {how}")
    state["ranking"] = {"of": of, "rows": ranked, "how": how}
    state["ideas"] = pick(list(ranked) if how == "by Gemini" else by_score, kinds)
    write_state(folder, state)
    return state["ideas"]


# --- The page ---

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Short ideas, {day}</title>
<style>
:root {{ color-scheme: light dark; --line: #8886; --soft: #8881; }}
body {{ font: 17px/1.5 system-ui, sans-serif; max-width: 860px; margin: 0 auto; padding: 24px 16px 64px; }}
h1 {{ font-size: 28px; margin: 0 0 4px; }} h2 {{ font-size: 22px; margin: 0 0 12px; }}
.idea {{ border-top: 1px solid var(--line); padding: 28px 0; }}
.media {{ display: flex; gap: 12px; flex-wrap: wrap; }} .media > * {{ flex: 1 1 360px; min-width: 0; }}
video, img {{ width: 100%; aspect-ratio: 16/9; border-radius: 6px; background: #000; display: block; }}
figure {{ margin: 0; }} figcaption {{ font-size: 14px; opacity: .75; margin-top: 4px; }}
dl {{ display: grid; grid-template-columns: 130px 1fr; gap: 8px 16px; margin: 16px 0 0; }} dt {{ font-weight: 600; }} dd {{ margin: 0; }}
.status {{ font-weight: 700; }} .warn, .badge {{ border: 2px solid #c60; padding: 10px 14px; border-radius: 6px; }} .badge {{ font-weight: 700; margin: 0 0 12px; }}
li {{ margin: 6px 0; }} .small {{ font-size: 15px; }} @media (max-width: 520px) {{ dl {{ grid-template-columns: 1fr; gap: 2px; }} dd {{ margin-bottom: 10px; }} }}
</style></head><body>
<h1>{title}</h1>
<p>{summary}</p>
{warning}
<ol class="small">{steps}<li>Nothing here is posted, rendered or locked, and no recording was changed.</li></ol>
{ideas}
<h2>Watched, but no idea</h2>
{others}
<h2>Your saved clips that weren't watched</h2>
{left_out}
</body></html>
"""


def still_of(folder, c, payoff_s):
    out = Path(folder) / "stills" / f"{c['clip']}.jpg"
    out.parent.mkdir(exist_ok=True)
    if not out.is_file():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, min(payoff_s, c['length_s'] - 0.15)):.3f}", "-i",
                        str(Path(folder) / "gemini" / "clips" / f"{c['clip']}.mp4"), "-frames:v", "1", "-q:v", "3", str(out)], capture_output=True)
    return out


def status_of(c, note, taken):
    """free, a draft that shows some of it, and MAYBE STORY, in words."""
    out = [f"draft exists: {name} shows {s:.1f} s of this clip" for name, s in drafted(taken, c, c["start_s"], c["end_s"]).items()] or ["free: not posted, no draft"]
    if note["story"] != "no" or c.get("story"):
        out.append(f"MAYBE STORY, ask the owner ({'; '.join(x for x in (note['story_why'] if note['story'] != 'no' else '', c.get('story')) if x)})")
    return out


def repeated(row, note, topics):
    """What an idea may tell again, in words: a posted topic by its rule's words or its name, a draft by its title (repeats.py), and what
    Gemini's note says itself. Words can't tell meaning, so each comes with the words it was found by."""
    titles = [t for t in (row.get("title"), row.get("first_line"), note["first_line"]) if t]
    script = {"title": (titles or [""])[0], "lines": [{"say": s} for s in (note["first_line"], note["what"], note["payoff_text"])]}
    alike = lambda name: next((w for w in (repeats.same_title(t, name) for t in titles) if w), None)
    out = []
    for t in topics["posted"]:
        words = next((w for w in (repeats.rule_words(r, script) for r in t.get("rules") or []) if w), None) or alike(t.get("name"))
        if words:
            out.append(f"your Short \"{t.get('name')}\"{' of ' + t['posted'] if t.get('posted') else ''} (both have: {', '.join(words)})")
    out += [f'your draft or script "{name}" (both have: {", ".join(alike(name))})' for name in topics["drafts"] if alike(name)]
    said = re.search(r"\bREPEATS\b[\s:]*([^.\n]+)", note["problems"])
    return out + ([f"Gemini says: {said.group(1).strip()}"] if said else [])


def tidy(text):
    return html.escape(" ".join(re.sub(r"[*`]", "", str(text)).split()))


def write_page(folder, state, taken, quota=None):
    """ideas.html, from what is in the folder: it opens without the internet, as every path in it is inside the folder."""
    folder, day, ideas = Path(folder), Path(folder).parent.name, []
    by = {c["clip"]: c for c in state["clips"]}
    chosen = [c for c in state.get("ideas") or [] if why_not(folder, by[c], taken) is None]
    quota = quota or dict(zip(("five", "week"), (state.get("quota") or [[None, None, None]])[-1][1:]))
    said = (state.get("ranking") or {}).get("rows") or {}
    for n, clip in enumerate(chosen, 1):
        c, note = by[clip], note_of(folder, by[clip])
        row, status = said.get(clip) or {}, status_of(c, note, taken)
        still_of(folder, c, note["payoff_s"])
        at = make_short.clock(c["start_s"] + note["payoff_s"])
        obvious = f"{note['obvious']}{': ' if note['obvious_why'] else ''}{note['obvious_why']}" if note["obvious"] else UNSAID
        facts = [("What happens", note["what"]), ("Viewer takeaway", note["takeaway"] or UNSAID), ("Already obvious", obvious), ("May repeat", "; ".join(repeated(row, note, taken["topics"]))), ("Why it could work", row.get("why")), ("First line", row.get("first_line") or note["first_line"]),
                 ("Payoff", f"second {note['payoff_s']:g} of this clip ({at} in {c['video']}): {note['payoff_text']}"),
                 ("Biggest risk", row.get("risk") or note["problems"]), ("Kind", f"{note['kind']}; payoff {note['payoff']} of 10, stop scrolling {note['stop']} of 10")]
        badge = badge_of(c)
        ideas.append(f'<section class="idea" id="idea-{n}"><h2>{n}. {tidy(row.get("title") or note["first_line"] or "Idea " + clip)}</h2>\n'
                     + (f'<p class="badge">{tidy(badge)}</p>\n' if badge else "") + '<div class="media">'
                     f'<figure><video controls preload="metadata" poster="stills/{clip}.jpg" src="gemini/clips/{clip}.mp4"></video><figcaption>Clip {clip}</figcaption></figure>'
                     f'<figure><img src="stills/{clip}.jpg" alt="The payoff, second {note["payoff_s"]:g}"><figcaption>The payoff, second {note["payoff_s"]:g}</figcaption></figure></div>\n<dl>'
                     + "".join(f"<dt>{k}</dt><dd>{tidy(v)}</dd>" for k, v in facts if v)
                     + f'<dt>Status</dt><dd class="status">{"<br>".join(tidy(s) for s in status)}</dd></dl></section>')
    trusted, numbers = reliable()
    items = lambda rows: "<ul class=\"small\">" + "".join(f"<li>{r}</li>" for r in rows) + "</ul>" if rows else "<p class=\"small\">None.</p>"

    def other(c):
        """A clip that is no idea: why, a link that plays it, and what Gemini called its payoff. The owner may see more in it."""
        ranked = (state.get("ranking") or {}).get("how") == "by Gemini"
        left = "Gemini left it out of its ranking" if ranked and c["clip"] not in said else "the better ones or the limit of a kind came first"
        why = why_not(folder, c, taken) or f"good enough by its scores, but {left}"
        name = f'<a href="gemini/clips/{c["clip"]}.mp4">Clip {c["clip"]}</a>' if (folder / "gemini" / "clips" / f"{c['clip']}.mp4").is_file() else f"Clip {c['clip']}"
        line = f"{name} ({tidy(c['video'])} at {make_short.clock(c['start_s'])}): {tidy(why)}."
        if c.get("result") == "note":
            note = note_of(folder, c)
            story = [f"<b>{tidy(x)}</b>" for x in status_of(c, note, taken) if x.startswith("MAYBE STORY")]
            line += "".join(f"<br>{x}" for x in [f"Its payoff, as Gemini saw it: {tidy(note['payoff_text'])}" if note["payoff_text"] else "", *story] if x)
        return line
    others = [other(c) for c in state["clips"] if c["clip"] not in chosen]
    steps = ("<li>Play each clip.</li><li>If you like one, tell Claude its number and this page's date.</li>" if chosen else
             "<li>There is nothing you must do today.</li><li>If you think Gemini missed something, play a clip below and tell Claude its number.</li>")
    watched = sum(1 for c in state["clips"] if c.get("result") in ("note", "no note", "rejected"))
    left = f" Gemini quota left: {quota['five']} % of the 5 hours, {quota['week']} % of the week, when this run ended." if quota.get("five") is not None else ""
    page = PAGE.format(day=day, title=f"{len(chosen)} Short idea{'s' * (len(chosen) != 1)}, {day}" if chosen else f"No good idea today, {day}",
                       summary=tidy(f"Gemini watched {watched} clip(s)." + (f" Ranked {state['ranking']['how']}." if chosen else "") + left),
                       warning="" if trusted else f'<p class="warn">The check of the notes against the picture is <b>not reliable yet</b>: {tidy(numbers)}. Watch each clip yourself before you believe its text.</p>',
                       ideas="\n".join(ideas), others=items(others), left_out=items([tidy(f"{r['video']}: {r['why']}") for r in state.get("left_out") or []]), steps=steps)
    part = folder / "ideas.html.part"
    part.write_text(page, encoding="utf-8", newline="\n")
    part.replace(folder / "ideas.html")
    return folder / "ideas.html"


# --- The command ---

def run(count=None, root=ROOT, agy=None, now=None, still=still_from, sleep=time.sleep, log=print, examples=None, ask=ask_local, posted=None):
    """The whole run, or the rest of one that was stopped. Returns the day's folder; its ideas.html is made anew each time."""
    root, now = Path(root), now or datetime.now(timezone.utc)
    today, agy = now.astimezone().strftime("%Y-%m-%d"), agy or agy_command()
    with alone(root):
        folder = day_folder(root, now)
        folder.mkdir(parents=True, exist_ok=True)
        state, stopped = read_state(folder), False
        finish_open(folder, state, root, today, sleep=sleep, log=log)
        if ask is ask_local:
            reader_ready()
        seen_today = lambda: sum(1 for r in read_watched(root) if r["day"] == today)
        quota = quota_now(agy)
        state.setdefault("quota", []).append([datetime.now().strftime("%H:%M"), quota["five"], quota["week"]])
        n, why = may_watch(quota, seen_today(), now)
        n = min(n, A_DAY if count is None else count)
        log(f"Gemini quota: {quota['five']} % of the 5 hours, {quota['week']} % of the week. Up to {n} clip(s) now{'' if n else ': ' + why}.")
        if state["finished"] and n:
            chosen, out = choose(n, root, taken=read_taken(root, examples=examples, posted=posted), still=still, log=log)
            for k, c in enumerate(chosen, len(state["clips"]) + 1):
                c["clip"] = f"{k:03d}"
            state.update(clips=state["clips"] + chosen, left_out=out, finished=not chosen)
            write_state(folder, state)
        todo = [c for c in pending(state) if "length_s" not in c]
        if todo and n:
            with heavy.job("watch.py: cut the clips", log=None):
                cut(todo, folder / "gemini" / "clips", log)
            write_state(folder, state)
        while pending(state) and n:
            taken = read_taken(root, examples=examples, posted=posted)
            drop_taken(state, taken, log)
            batch = pending(state)[:min(n, BATCH)]
            if not batch:
                break
            verdict = watch_batch(folder, state, batch, root, agy, today, log, sleep, taken["topics"])
            quota = quota_now(agy)
            state["quota"].append([datetime.now().strftime("%H:%M"), quota["five"], quota["week"]])
            log(f"Gemini quota: {quota['five']} % of the 5 hours, {quota['week']} % of the week.")
            stopped = verdict["problems"] or not verdict["ended"] or verdict["failed"] or not verdict["steps"]
            if stopped:
                why = ("the last call was rejected" if verdict["problems"] else "the last call stopped" if not verdict["ended"] else
                       f"the last call failed: {verdict['failed']}" if verdict["failed"] else "the last call did nothing")
                break
            left, why = may_watch(quota, seen_today(), now)
            n = min(n - len(batch), left)
        if any(c.get("result") == "note" and not c.get("check") for c in state["clips"]):
            log("Checking the notes against the picture:")
            with heavy.job("watch.py: the frame check", log=None):
                try:
                    check_notes(folder, state, ask, log)
                finally:
                    if ask is ask_local:
                        vlm.unload(READER)
        taken = read_taken(root, examples=examples, posted=posted)
        if state["clips"]:
            rank(folder, state, taken, agy, quota, log, sleep, may_call=not stopped)
            quota = quota_now(agy)
            state["quota"].append([datetime.now().strftime("%H:%M"), quota["five"], quota["week"]])
        page = write_page(folder, state, taken, quota)
        if pending(state):
            log(f"{len(pending(state))} clip(s) still wait ({why}). Run the same command again later: it goes on from there.")
        state["finished"] = not pending(state)
        write_state(folder, state)
        log(f"{len(state.get('ideas') or [])} idea(s). Open {page}")
    return folder


def remake_page(root=ROOT, log=print, examples=None, posted=None):
    """The newest run's page once more, with today's locks and drafts and the check's latest numbers. No call, no choice."""
    with alone(root):
        folder = max((p.parent for p in (Path(root) / "review").glob("????-??-??/watch/watch.json")), default=None)
        if not folder:
            raise WatchError("there is no run yet, so there is no page")
        log(f"Open {write_page(folder, read_state(folder), read_taken(root, examples=examples, posted=posted))}")


def dry_run(count, root=ROOT, log=print):
    """Lists what a run would watch. Nothing is cut, written, or asked of Gemini or the local model."""
    folder, now = day_folder(root, datetime.now(timezone.utc)), datetime.now(timezone.utc)
    state = read_state(folder)
    if not state["finished"]:
        log(f"A run isn't finished: {folder}. The next one goes on with it:")
        for c in pending(state):
            log(f"  {c['clip']}  {chosen_line(c)}")
        return
    try:
        quota = quota_now(agy_command())
        n, why = may_watch(quota, sum(1 for r in read_watched(root) if r["day"] == now.astimezone().strftime("%Y-%m-%d")), now)
        log(f"Gemini quota: {quota['five']} % of the 5 hours, {quota['week']} % of the week: up to {n} clip(s) now ({why}).")
    except WatchError as e:
        n = A_DAY
        log(f"The Gemini quota isn't known ({e}). This lists {n}.")
    chosen, out = choose(min(n or A_DAY, count or A_DAY), root, log=log)
    log(f"{len(chosen)} clip(s), {sum(c['end_s'] - c['start_s'] for c in chosen) / 60:.1f} min. Left out of your saved clips:")
    for r in out:
        log(f"  {r['video']}: {r['why']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="From footage on disk to a short ranked list of Short ideas (docs/watch.md).")
    ap.add_argument("--dry-run", action="store_true", help="only list what it would watch: nothing is cut, written or watched")
    ap.add_argument("--clips", type=int, metavar="N", help=f"watch at most N clips now (never more than {A_DAY} a day)")
    ap.add_argument("--page", action="store_true", help="only make the last run's ideas.html again: what you posted since leaves it")
    ap.add_argument("--seed", metavar="CLIPS_JSON", help="put an earlier hand-made run's clips in the watched record, and stop")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace", line_buffering=True)
    fastff.use()
    try:
        if args.clips is not None and args.clips < 1:
            raise WatchError("--clips needs a number from 1 up")
        if args.seed:
            print(f"{seed(args.seed)} clip(s) added to {ROOT / RECORD}")
        elif args.page:
            remake_page()
        elif args.dry_run:
            dry_run(args.clips)
        else:
            run(args.clips)
        return 0
    except heavy.Busy as e:
        print(f"ERROR: {e}\nRun the same command again when that is done: nothing is lost.")
    except (WatchError, index.StateError) as e:
        print(f"ERROR: {e}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
