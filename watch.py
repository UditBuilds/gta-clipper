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
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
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
        chosen.append({"video": c["video"], "source": str(c["source"]), "start_s": a, "end_s": b, "from": c["from"], "why": c["why"], "story": hint})
        taken["spans"].append((c["video"], a, b, "chosen already"))
        log(f"  {len(chosen):>2}. {chosen_line(chosen[-1])}")
    return chosen, out


def chosen_line(row):
    return (f"{row['video']}  {make_short.clock(row['start_s'])}-{make_short.clock(row['end_s'])} ({row['end_s'] - row['start_s']:.0f} s)  {row['why']}"
            + (f"  MAYBE STORY, ask the owner ({row['story']})" if row["story"] else ""))


# --- Cutting ---

def cut(rows, folder, log=print):
    """Cuts each row's seconds to folder\\<clip>.mp4: 540p, 30 pictures a second, with sound. A file that is there is whole (it
    gets its name last), so a run that was stopped goes on. Sets each row's "length_s", measured on the cut."""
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
                raise WatchError(f"{row['video']} could not be cut at {make_short.clock(row['start_s'])}: "
                                 f"{done.stderr.strip()[-300:] or f'{got} s came out, not {seconds:.1f}'}")
            part.replace(out)
        row["length_s"] = round(saved_clips.duration_of(out), 3)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, rows))
    log(f"Cut {len(rows)} clip(s), {sum(r['length_s'] for r in rows) / 60:.1f} min, in {folder}")
