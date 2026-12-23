"""Watch (Dec 23, PR 1 of docs/factory-plan.md): from footage the owner already has to a short ranked list of Short ideas.

    .\\.venv\\Scripts\\python.exe watch.py               choose, cut, let Gemini watch, check its notes, rank, write ideas.html
    .\\.venv\\Scripts\\python.exe watch.py --dry-run     only list what it would watch: nothing is cut, written or watched

docs/watch.md says how to use it, docs/watch-brief.md is what Gemini is told (the owner's to edit). Everything it makes goes in
C:\\AI\\gta\\review\\<day>\\watch\\, and one record says which seconds were watched (RECORD), so no second is paid for twice:

  gemini\\     all that Gemini gets to see: the brief, the cut clips and its own notes
  ranking\\    the same for the call that ranks: only the notes that passed
  agy\\        what agy did (its trace) and the quota after each call
  watch.json  where the run is: after a stop, the same command goes on from there
  ideas.html  the answer

It only reads the recordings and the owner's records. Standard library only.
"""
import json
import math
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import bank
import clip
import footage_short
import heavy
import index
import make_short
import repeats
import saved_clips

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\AI\gta")
BRIEF = HERE / "docs" / "watch-brief.md"
RECORD = "watched.json"                  # in ROOT: the seconds Gemini has watched, by file stem (one file moves between folders)
MAX_S, MIN_S = 75.0, 10.0                # a clip's length; the owner's limit, and less than this shows no story
EDGE_S = 0.5                             # this much room beside a second that may not be shown
BANK_ROOM_S = 10.0                       # seconds before and after a bank moment: how it began, how it ended
DRAFT_S = 2.0                            # a draft that shows this much of a clip has told its story already
PER_CATEGORY, PER_RECORDING = 2, 2       # bank moments a run: nearly all of the best are crashes, and one car idea can be ranked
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

def read_taken(root=ROOT, lib=None, examples=None):
    """{"spans": [(stem, from_s, to_s, why)], "drafts": [(stem, from_s, to_s, name)], "bank", "files"}: every second that is posted,
    rejected, never to be shown or already watched, under every file name of that gameplay (saved_clips.by_time), and the seconds
    that drafts show. Read fresh each time: the owner may post while a run waits."""
    root = Path(root)
    files, _ = saved_clips.known_files(root, lib)
    found = index.read_record(root / "bank" / "content_bank.json", "moments")
    if found is None or not isinstance(found.get("never_used"), list):
        raise WatchError(f"{root / 'bank' / 'content_bank.json'} isn't there or has no never-shown list: run bank.py build first")
    used = saved_clips.lock_view(footage_short.load_used(root / "shorts"), root, files=files)
    spans, drafts = [], []
    for e in used["shorts"]:
        locked = footage_short.locked(e)
        for v, a, b in (s[:3] for s in e.get("spans", [])):
            (spans if locked else drafts).append((saved_clips.lock_stem(v), float(a), float(b), "posted" if locked else str(e.get("name"))))
    spans += [(saved_clips.lock_stem(s[0]), float(s[1]), float(s[2]), "rejected") for s in footage_short.rejected_spans(used)]
    spans += [(n["video"], float(n["start_s"]), float(n["end_s"]), "never shown")
              for n in saved_clips.never_view(found["never_used"], root, files=files)]
    seen = [(r["video"], float(r["start_s"]), float(r["end_s"])) for r in read_watched(root)]
    spans += [(*s, "already watched") for s in repeats.everywhere(seen, files)]
    for path, script in repeats.scripts(examples or repeats.EXAMPLES):
        shown = [(repeats.stem_of(f), a, b) for _, f, a, b in repeats.shots(script)]
        drafts += [(*s, path.stem) for s in repeats.everywhere(shown, files)]
    return {"spans": spans, "drafts": drafts, "bank": found, "files": files}


def on_file(rows, stem, place=None):
    """rows (stem, from_s, to_s, ...) that are on a file, in its own seconds. place: a saved clip's {"recording", "from_s", "pad_s"},
    so that a lock on the recording it was cut from counts too, also where only the owner's own line says so."""
    out = [(a, b, *more) for v, a, b, *more in rows if v == stem]
    if place and place.get("recording") and place["recording"] != stem:
        pad = float(place.get("pad_s") or 0.0)
        out += [(a - place["from_s"] - pad, b - place["from_s"] + pad, *more) for v, a, b, *more in rows if v == place["recording"]]
    return out


def reasons(held, a, b):
    """Why seconds a-b are taken, in words, each once."""
    return ", ".join(dict.fromkeys(why for x, y, why in held if x < b and a < y))


def free_parts(a, b, held):
    """The parts of a-b, MIN_S or longer, that touch none of the held seconds."""
    return [(x, y) for x, y in make_short.without([(a, b)], [(x - EDGE_S, y + EDGE_S) for x, y, _ in held]) if y - x >= MIN_S]


def drafted(drafts, a, b):
    """The draft that shows most of a-b, when that is DRAFT_S or more: (name, seconds), or None."""
    shown = {}
    for x, y, name in drafts:
        shown[name] = shown.get(name, 0.0) + max(0.0, min(b, y) - max(a, x))
    best = max(shown.items(), key=lambda kv: kv[1], default=(None, 0.0))
    return best if best[1] >= DRAFT_S else None


# --- Choosing ---

_graphics = []


def graphics():
    """Whether this machine has the NVIDIA card that reads and writes video fast (GitHub's hasn't)."""
    if not _graphics:
        _graphics.append(clip.pick_encoder("ffmpeg")[0] == "h264_nvenc")
    return _graphics[0]


def still_from(path, length):
    """The second from which the picture stands still to the end of the file, or its length. The PS5 goes on saving after the
    game is paused: 23 of the last 75 seconds of one clip were one picture (Dec 22), and Gemini is paid for by the second."""
    at = max(0.0, length - MAX_S - 5.0)
    said = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *(["-hwaccel", "cuda"] if graphics() else []), "-ss", f"{at:.3f}", "-i", str(path),
                           "-an", "-vf", STILL, "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    starts = [at + float(x) for x in re.findall(r"freeze_start: ([\d.]+)", said)]
    ends = [at + float(x) for x in re.findall(r"freeze_end: ([\d.]+)", said)]
    start = length
    for a, b in reversed(list(zip(starts, ends + [length] * (len(starts) - len(ends))))):
        if start - b > STILL_GAP_S:
            break
        start = a
    return min(length, start + STILL_KEEP_S)


def story_hint(idx, a, b):
    """The index's own words that speak of a mission near a-b, or None. No tool can tell main story from a side quest: this only
    says when to ask."""
    for s in (idx or {}).get("segments") or []:
        for n in s.get("notable") or []:
            if a - STORY_ROOM_S <= n["t"] <= b + STORY_ROOM_S and STORY_WORDS.search(n["text"]):
                return f"the index says at {make_short.clock(n['t'])}: {n['text']}"
    return None


def saved_candidates(root, lib, taken):
    """(candidates, left out) of the owner's saved clips, newest first, what is left of one that was watched in part after the
    others: what can be said without opening a video."""
    known, good, out = {r["stem"] for r in taken["bank"]["recordings"]}, [], []
    for row in reversed(saved_clips.survey(root, lib, MIN_S)):
        no = lambda why: out.append({"video": row["clip"], "from": "saved", "why": why})
        if index.off_limits(row["path"]):
            no("held out: never opened")
        elif row["kind"] == "none" or not row["duration_s"]:
            no(f"where it comes from isn't known, so its locks can't be checked ({row['why']})")
        elif row["recording"] not in known:
            no("not in the bank yet, so what may never be shown isn't known: run bank.py build (it takes clips of 15 s or more)")
        elif row["duration_s"] < MIN_S:
            no(f"only {row['duration_s']:.1f} s long")
        else:
            good.append({"video": row["clip"], "source": row["path"], "length": row["duration_s"], "from": "saved", "peak": None,
                         "place": {k: row[k] for k in ("recording", "from_s", "pad_s")}, "why": "your saved clip"})
    seen = [s for s in taken["spans"] if s[3] == "already watched"]
    return sorted(good, key=lambda c: bool(reasons(on_file(seen, c["video"], c["place"]), c["length"] - MAX_S, c["length"]))), out


def bank_candidates(root, taken):
    """The bank's "new" moments, best first (bank.rank_key), with their statuses read fresh."""
    found = bank.refresh(taken["bank"], Path(root) / "shorts")
    lengths = {f["stem"]: f["length"] for f in taken["files"]}
    return [{"video": m["video"], "source": m["path"], "length": lengths.get(m["video"]), "from": "bank", "peak": float(m["peak_s"]),
             "start_s": float(m["start_s"]), "end_s": float(m["end_s"]), "category": m["category"], "place": None,
             "why": f"bank {m['id']}: {m['label']['text']}"} for m in sorted(found["moments"], key=bank.rank_key) if m["status"] == "new"]


def window_of(c, taken, still=still_from):
    """(from_s, to_s, None) of the seconds of a candidate to watch, or (None, None, why not). A saved clip: its last MAX_S before
    the picture freezes, without the seconds that are taken; of what is left, the part nearest the end, as he pressed save
    right after it happened. A bank moment: itself with BANK_ROOM_S around it, and the free part must hold its peak."""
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
    if pick(a, b) and b > length - 1.0:                  # only now is the video opened
        b = min(b, still(c["source"], length))
        a = max(0.0, b - MAX_S) if c["peak"] is None else a
        if b - a < MIN_S:
            return None, None, f"the picture stands still from {make_short.clock(b)}: too little is left"
    parts = pick(a, b)
    if not parts:
        return None, None, reasons(held, a, b) or "too short"
    a, b = parts[-1]
    draft = drafted(on_file(taken["drafts"], c["video"], c["place"]), a, b)
    if draft:
        return None, None, f"a draft exists: {draft[0]} shows {draft[1]:.0f} s of it"
    return round(a, 2), round(b, 2), None


def ahead(still, candidates, at_once=3):
    """still, looking at the next saved clips at the same time: each takes seconds, and most of them are asked for."""
    rows, known = [(c["source"], c["length"]) for c in candidates if c["from"] == "saved"], {}

    def look(source, length):
        if source not in known:
            here = next((n for n, r in enumerate(rows) if r[0] == source), None)
            some = [(source, length)] if here is None else [r for r in rows[here:here + at_once] if r[0] not in known]
            with ThreadPoolExecutor(at_once) as pool:
                known.update(zip([r[0] for r in some], pool.map(lambda r: still(*r), some)))
        return known[source]
    return look


def choose(count, root=ROOT, lib=None, taken=None, still=still_from, log=print):
    """(chosen, left out): up to count clips, the owner's saved ones first, then the bank's best new moments. A chosen row:
    {"video", "source", "start_s", "end_s", "from", "why", "story"}."""
    root, lib = Path(root), Path(lib) if lib else Path(root) / "library"
    taken = taken or read_taken(root, lib)
    saved, out = saved_candidates(root, lib, taken)
    chosen, tally, every = [], {}, saved + bank_candidates(root, taken)
    still = ahead(still, [c for c in every if c["length"] and Path(c["source"]).is_file()])
    for c in every:
        if len(chosen) >= count:
            break
        key = [("recording", c["video"]), ("category", c.get("category"))]
        if c["from"] == "bank" and (tally.get(key[0], 0) >= PER_RECORDING or tally.get(key[1], 0) >= PER_CATEGORY):
            continue
        if c["length"] is None or not Path(c["source"]).is_file() or index.off_limits(c["source"]):
            continue                                      # a recording that has left input: the bank still lists it
        a, b, why = window_of(c, taken, still)
        if why:
            if c["from"] == "saved":
                out.append({"video": c["video"], "from": "saved", "why": why})
            continue
        for k in key if c["from"] == "bank" else ():
            tally[k] = tally.get(k, 0) + 1
        place = c["place"] or {"recording": c["video"], "from_s": 0.0}
        hint = story_hint(index.read_index(lib / place["recording"] / "index.json"), a + place["from_s"], b + place["from_s"])
        chosen.append({"video": c["video"], "source": str(c["source"]), "start_s": a, "end_s": b, "from": c["from"], "why": c["why"], "story": hint,
                       "place": c["place"]})
        taken["spans"].append((c["video"], a, b, "chosen already"))
        log(f"  {len(chosen):>2}. {chosen_line(chosen[-1])}")
    return chosen, out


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
# Measured on Dec 22 (48 clips, 7 calls): a clip cost 2.6-4.4 % of the 5-hour quota and 0.6-1.1 % of the week, ranking all 48 notes
# 10 % and 2 %. The dearest numbers are used.

A_DAY, BATCH = 10, 8                     # clips; the owner's limit a day, and what one call took in 10-12 minutes
START_AT = 40                            # % of the 5-hour quota: no batch starts under it (the owner; one cost 35)
CLIP_5H, CLIP_WEEK, RANK_5H, RANK_WEEK = 4.4, 1.1, 10.0, 2.0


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
TOOLS = ("read_file", "write_file", "edit_file", "update_steps")        # all that Dec 22's nine traces used; anything else is refused
WAIT_S, WAIT_CLIP_S = 900, 300                                           # 8 clips took 12.6 minutes: this only ends a call that hangs
PATHLIKE = re.compile(r"^(?:[A-Za-z]:|~|\.\.|[\\/]|\w{2,}://)|[\\/]\.\.(?:[\\/]|$)")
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
Work alone: no sub-agents, no commands, no browser, nothing outside this folder. Write only these notes. After the last note, stop."""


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


def strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, str):
        yield node


def judge_trace(path, folder, may_write):
    """What agy did, from its own trace: {"problems", "opened" {file: step}, "written" {file: step}, "ended"}; files as "clips/001.mp4".
    A problem is a tool that isn't in TOOLS, a sub-agent's step, a file outside its folder, a file written that it wasn't asked for, or
    a trace that can't be read or was made somewhere else: then nothing the call wrote can be trusted. A last line cut short is a
    stopped call, no problem."""
    home = os.path.normcase(os.path.realpath(folder))
    out = {"problems": [], "opened": {}, "started": {}, "written": {}, "ended": False, "steps": 0}
    bad = lambda what: out["problems"].append(what) if what not in out["problems"] else None

    def inside(text):
        """A path of the trace as a file of the folder, or None."""
        if "://" in text:
            return None
        full = os.path.normcase(os.path.realpath(os.path.join(folder, text)))
        return os.path.relpath(full, home).replace("\\", "/") if full.startswith(home + os.sep) else None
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
            if n < len(lines) - 1:
                bad(f"line {n + 1} of its trace can't be read")
    events = [e for e in events if isinstance(e, dict)]
    started = next((e.get("init") or {} for e in events if e.get("event") == "init"), None)
    if started is None:
        bad("it left no trace that says where it started")
    elif os.path.normcase(os.path.realpath(str(started.get("cwd")))) != home:
        bad(f"it started in {started.get('cwd')}, not in its folder")
    for n, e in enumerate(events):
        out["ended"] |= e.get("event") == "result"
        step = e.get("step_update") or {}
        kind = str(step.get("step_type"))
        if kind != "tool" and not step.get("tool_name"):
            if kind != "agent_response" and re.search("agent|command|browser", kind):
                bad(f"it did a step of the kind {kind}")
            continue
        out["steps"] += 1
        tool, given = str(step.get("tool_name")), (step.get("tool_info") or {}).get("parameters") or {}
        if tool not in TOOLS:
            bad(f"it used the tool {tool}")
            continue
        if tool == "update_steps":
            continue
        for text in [str(given.get("Path") or "")] + [s for k, v in given.items() if k != "Path" for s in strings(v) if PATHLIKE.search(s)]:
            name = inside(text) if text else None
            if name is None:
                bad(f"it used {tool} on {text or 'no file it names'}, outside its folder")
            elif tool == "read_file":
                if step.get("state") == "DONE":
                    out["opened"].setdefault(name, n)
            elif name not in may_write:
                bad(f"it wrote {name}, which it wasn't asked for")
            elif step.get("state") == "DONE":
                out["written"].setdefault(name, n)
        if tool == "read_file" and step.get("state") != "DONE":
            out["started"].setdefault(inside(str(given.get("Path") or "")), n)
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

SECOND = r"(\d+(?:\.\d+)?)"


def read_note(text):
    """{"payoff_s", "kind", "stop", "payoff", "story" ("yes", "no", "unsure"), "story_why", "what", "first_line", "problems",
    "payoff_text"}. The five fixed lines count; where one is missing, the same thing in the note's own words (Dec 22's notes have
    no fixed lines). A number it can't find is None, and MAIN STORY it can't find is "unsure"."""
    plain = re.sub(r"[*`]", "", text)
    last = lambda pattern: (re.findall(pattern, plain, re.IGNORECASE | re.MULTILINE) or [None])[-1]
    part = lambda name: next((" ".join(m.split()) for m in re.findall(rf"^[-\s]*{name}[^:\n]*:[ \t]*(.*(?:\n[ \t]+[-\w].*)*)", plain, re.IGNORECASE | re.MULTILINE)
                              if m.strip()), "")
    payoff_text = part("(?:the )?payoff(?! sco| sec)")
    second = last(rf"^[-\s]*payoff second:\s*{SECOND}")
    if second is None:
        found = re.search(rf"payoff second:?\s*{SECOND}|\b{SECOND}(?:\s*s?\s*[-\u2013]\s*[\d.]+)?\s*s\b", payoff_text, re.IGNORECASE)
        second = next((g for g in found.groups() if g), None) if found else None
    kind = str(last(r"^[-\s]*kind:\s*([a-z]+)") or "").lower()
    score = lambda name: (lambda s: int(s) if s and 1 <= int(s) <= 10 else None)(last(rf"^[-\s]*{name} score[^:\n]*:\s*(\d+)"))
    story = last(r"^[-\s]*main story:\s*(yes|no|unsure)\b[ \t]*[-\u2013\u2014:.,]*[ \t]*(.*)$") or ("unsure", "its note doesn't say")
    return {"payoff_s": float(second) if second is not None else None, "kind": kind if kind in KINDS else None, "stop": score("stop"),
            "payoff": score("payoff"), "story": story[0].lower(), "story_why": story[1].strip(), "what": part("what happens"),
            "first_line": part("first line"), "problems": part("problems"), "payoff_text": payoff_text}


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


def harvest(folder, state, batch, root, today, log=print):
    """Takes in what a call left, whether it ended or was stopped: its trace first, then the notes. Every clip it opened is watched,
    and goes in the record before anything else, so it is never asked for again: "note" (a note it wrote after opening the clip),
    "no note" (it stopped half way) or "rejected". The others wait for the next call, except after a trace that shows something
    it may not do: what else it saw can't be known, so all of that call's clips are spent."""
    folder = Path(folder)
    home = folder / "gemini"
    verdict = judge_trace(folder / "agy" / f"{batch['name']}.jsonl", home, {f"notes/{c}.md" for c in batch["clips"]})
    opened, rows = started_of(verdict), []
    for c in state["clips"]:
        if c["clip"] not in batch["clips"] or c.get("result"):
            continue
        note, name = home / "notes" / f"{c['clip']}.md", f"notes/{c['clip']}.md"
        spoiled = verdict["problems"] and verdict["steps"]
        if c["clip"] not in opened and not note.is_file() and not spoiled:
            continue
        read_at, wrote_at = verdict["opened"].get(f"clips/{c['clip']}.mp4"), verdict["written"].get(name)
        if verdict["problems"]:
            c["result"], c["why_not"] = "rejected", "the call was rejected: " + "; ".join(verdict["problems"][:3])
        elif not note.is_file() or wrote_at is None and c["clip"] in opened:
            c["result"], c["why_not"] = "no note", "Gemini opened it, but stopped before its note was saved"
        elif read_at is None or wrote_at is None or wrote_at < read_at:
            c["result"], c["why_not"] = "rejected", "its note was written without opening the clip"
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


def watch_batch(folder, state, clips, root, agy, today, log=print, sleep=time.sleep):
    """One call for these clips. The state says it is open before it starts, so a stop at any moment is seen by the next run."""
    folder = Path(folder)
    home = folder / "gemini"
    (home / "notes").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BRIEF, home / "brief.md")
    batch = {"name": f"batch{len(state['batches']) + 1}", "clips": [c["clip"] for c in clips], "open": True, "pid": None}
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
    run_agy(agy, BATCH_PROMPT.format(n=len(clips), clips=lines), home, folder / "agy" / f"{batch['name']}.jsonl", WAIT_S + WAIT_CLIP_S * len(clips),
            on_start, look, sleep)
    return harvest(folder, state, batch, root, today, log)


@contextmanager
def alone(folder):
    """One watch.py at a time: two would pay for the same clips."""
    lock = Path(folder) / "_running.json"
    try:
        token = heavy.acquire("watch.py", lock, env={})
    except heavy.Busy as e:
        raise WatchError(f"watch.py is running already (process {(e.held or {}).get('pid', '?')}): wait for it to end") from None
    try:
        yield
    finally:
        heavy.release(token, lock, env={})


def run(count=None, root=ROOT, agy=None, now=None, still=still_from, sleep=time.sleep, log=print, examples=None):
    """The whole run, or the rest of one that was stopped. Returns the day's folder."""
    root, now = Path(root), now or datetime.now(timezone.utc)
    today, agy = now.astimezone().strftime("%Y-%m-%d"), agy or agy_command()
    folder = day_folder(root, now)
    folder.mkdir(parents=True, exist_ok=True)
    with alone(folder):
        state = read_state(folder)
        finish_open(folder, state, root, today, sleep=sleep, log=log)
        seen_today = lambda: sum(1 for r in read_watched(root) if r["day"] == today)
        quota = quota_now(agy)
        n, why = may_watch(quota, seen_today(), now)
        n = min(n, A_DAY if count is None else count)
        log(f"Gemini quota: {quota['five']} % of the 5 hours, {quota['week']} % of the week. Up to {n} clip(s) now.")
        if state["finished"] and n:
            chosen, out = choose(n, root, taken=read_taken(root, examples=examples), still=still, log=log)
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
            drop_taken(state, read_taken(root, examples=examples), log)
            batch = pending(state)[:min(n, BATCH)]
            if not batch:
                break
            verdict = watch_batch(folder, state, batch, root, agy, today, log, sleep)
            quota = quota_now(agy)
            log(f"Gemini quota: {quota['five']} % of the 5 hours, {quota['week']} % of the week.")
            if verdict["problems"] or not verdict["ended"]:
                break
            n = min(n - len(batch), may_watch(quota, seen_today(), now)[0])
        if pending(state):
            log(f"{len(pending(state))} clip(s) still wait: {why if not n else 'the last call stopped'}. Run the same command again later.")
        state["finished"] = not pending(state)
        write_state(folder, state)
    return folder
