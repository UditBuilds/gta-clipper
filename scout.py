"""day_scan.py scout (Dec 16): everything needed to look for Short ideas in a day's footage, made by one command, so whoever
looks (Gemini in agy, Claude, the owner) only reads.

  .\\.venv-tts\\Scripts\\python.exe day_scan.py scout --day 2026-12-12 [--every 2] [--out DIR]
  .\\.venv-tts\\Scripts\\python.exe day_scan.py scout STEM [STEM ...]

--day takes every recording in C:\\AI\\gta\\input and saved clip in C:\\AI\\gta\\marked whose PS5 name ends in that day (the time
a file ended, so what was played past midnight is the next day's). The folder (default C:\\AI\\gta\\review\\<today>\\scout\\)
gets index.md (start here) and for each file <stem>\\:

  scout.md         what the file is, its sheets with their times, what can't be used, the index's labels, what is said a
                   minute at a time, and the empty candidates part
  sheets\\NN.jpg    a frame every 2 s, 30 a sheet, its time on it, the part a Short shows between the yellow lines, and
                   under it a band for a cutscene, menu, phone or loading label and one for a lock
  transcript.json, transcript.txt    what is said (Whisper), with times
  done.json        written last: a second run skips a file that has it, unless its labels or locks changed since

Nothing else is written: no recording, owner record, index or bank is touched (docs/scout.md). cut_pack.py is the next step:
one candidate's seconds in detail. ffmpeg and Whisper are heavy jobs, so it takes heavy.py's lock. Needs .venv-tts.

Why it is fast: the PS5 writes a keyframe every half second, and a keyframe can be read without the frames before it. So
for a frame every 2 s only the keyframes are decoded (a 4 minute recording: 5 s instead of 45 s).
"""
import json
import math
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import cut_pack
import day_scan
import explainer
import fastff
import heavy
import index
import launch
import make_short
import meme_marked
import meme_short
import safety
import saved_clips
import series_tags

ROOT = cut_pack.ROOT
HEAR = None                               # what hears a whole file: None is Whisper (day_scan.heard_in)
MARK = "index.md"                         # a folder with this in it is a scout's own, so a run may go on in it
EVERY_S, EVERY_MIN, EVERY_MAX = 2.0, 1.0, 60.0
COLS, ROWS = 6, 5                         # 30 frames a sheet: a minute of footage
STAMP = 30                                # the size of the time on a frame, of 480x270
BAND_H, GAP_H = 16, 8                     # a band's height (two under each frame), and the gap under them
KEY_GAP_S = 0.6                           # keyframes at most this far apart are frames enough (the PS5's: 0.5 s)
LINE_S, SENTENCE_S = 12.0, 4.0            # a line of the transcript is never longer, and from here on ends with a sentence
EARLY_H = 6                               # what ended before 6:00 may belong to the evening before
# kind: (colour, the word on the band). The label band is the index's, the lock band the owner's records'
LABEL_BANDS = {"cutscene": ("0xFF00FF", "CUTSCENE"), "phone": ("0x00E0E0", "PHONE"), "menu_map": ("0x3070FF", "MENU"),
               "loading": ("0x909090", "LOADING"), "never_use": ("0xFF8000", "NEVER USE")}
LOCK_BANDS = {"never_shown": ("0xA050FF", "NEVER SHOWN"), "rejected": ("0xFFFFFF", "REJECTED"), "locked": ("0xFF2020", "LOCKED")}
TEMPLATE = ("m:ss-m:ss | what happens | format (info test / gag meme / dialogue meme / event meme) | the payoff | swearing or "
            "blood near it | confidence")
# (Dec 16, _20261212151858: 3:08-3:24 has at least seven subtitled lines, most of them swearing, and one was heard)
QUIET = ("By Whisper, which misses quiet and far-off voices: no line here doesn't mean nobody speaks or swears. Read the "
         "subtitles on the sheets too.")
VERSION = 1                               # what a scout folder looks like: one made by another version is made again
# What can go wrong with one file: the run goes on with the next. A damaged record of the owner's (StateError) stops it
FILE_ERRORS = (cut_pack.PackError, explainer.ScriptError, meme_short.MemeError, subprocess.CalledProcessError)


def clock(t):
    """m:ss, cut to the second, as the frames are stamped."""
    return f"{int(t + 0.0005) // 60}:{int(t + 0.0005) % 60:02d}"


def length_text(seconds):
    return f"{clock(seconds)} ({seconds:.1f} s)"


def link(stem, name):
    return f"{stem}/{name}".replace(" ", "%20")


# --- Which files ---

def pick(day=None, stems=(), root=None):
    """(files, skipped, notes): files [{"stem", "path", "length"}], oldest first, skipped [{"name", "why"}]. day: every
    recording in input and saved clip in marked whose name's time is on that day. stems: those files by name
    (cut_pack.find_file: input first). PackError when nothing is left, or the names are wrong."""
    root = Path(root or ROOT)
    if day and stems:
        raise cut_pack.PackError("give a --day or file names, not both")
    if not day and not stems:
        raise cut_pack.PackError("give --day YYYY-MM-DD, or the names of recordings or saved clips")
    where = lambda p: f"{p.parent.name}\\{p.name}"
    found, skipped, notes, early = {}, [], [], 0
    if stems:
        for stem in stems:
            stem, path = cut_pack.find_file(stem, root)
            found[stem] = path
    else:
        for path in [p for folder in cut_pack.folders_of(root) for p in saved_clips.videos_in(folder)]:
            end = meme_marked.stamp_of(path.name)
            if end and end.date() == day + timedelta(days=1) and end.hour < EARLY_H:
                early += 1
            if end is None or end.date() != day:
                continue
            if path.stem in found:
                skipped.append({"name": where(path), "why": f"the same name is in {found[path.stem].parent.name}: that one "
                                                            "is used"})
            else:
                found[path.stem] = path
        if early:
            notes.append(f"A PS5 file's name has the time it ended, so what ended past midnight is the next day's: {early} "
                         f"file{'s' if early > 1 else ''} ended before {EARLY_H}:00 on the day after ({day + timedelta(days=1)}) "
                         f"and {'are' if early > 1 else 'is'} not here; --day {day + timedelta(days=1)} takes "
                         f"{'them' if early > 1 else 'it'}")
        if not found:
            raise cut_pack.PackError(f"no recording or saved clip of {day} in "
                                     + " or ".join(str(d) for d in cut_pack.folders_of(root)))
    files = []
    for stem, path in found.items():
        held = index.off_limits(path)
        length = None if held else saved_clips.duration_of(path)
        why = (f"held out ({held}): never opened" if held else "its length can't be read (ffprobe)" if length is None else
               f"{length:.1f} s, under {launch.MIN_RECORDING_S:g} s" if length < launch.MIN_RECORDING_S else None)
        if why:
            skipped.append({"name": where(path), "why": why})
        else:
            files.append({"stem": stem, "path": path, "length": length})
    if not files:
        raise cut_pack.PackError("nothing to scout: " + "; ".join(f"{s['name']}: {s['why']}" for s in skipped))
    return sorted(files, key=by_time), skipped, notes


def by_time(row):
    """Sorts files as they were played; one with no time in its name goes last."""
    end = meme_marked.stamp_of(row["stem"])
    return (end is None, str(end), row["stem"])


# --- The sheets ---

def frame_times(path):
    """(the times of a video's frames, those of its keyframes), in its own seconds from 0, sorted, read from its packets
    (nothing is decoded)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "packet=pts_time,flags:format=start_time", "-of", "csv", str(path)], capture_output=True, text=True)
    frames, keys, start = [], [], 0.0
    for line in r.stdout.splitlines():
        row = line.strip().split(",")
        try:
            t = float(row[1])
        except (IndexError, ValueError):                      # no time on that packet
            continue
        if row[0] == "format":
            start = t
        elif row[0] == "packet":
            frames.append(t)
            if "K" in row[2]:
                keys.append(t)
    if r.returncode or not frames:
        raise cut_pack.PackError(f"{Path(path).name}: ffprobe finds no frames in it: {r.stderr.strip()[-300:]}")
    return sorted(t - start for t in frames), sorted(t - start for t in keys)


def shown(times, every):
    """The times of the frames ffmpeg's select keeps (cut_pack.every: the first at or after each step)."""
    step = lambda t: math.floor((t + 0.0005) / every)
    return [t for k, t in enumerate(times) if k == 0 or step(t) > step(times[k - 1])]


def steps(spans, every):
    """[(first, last)]: the steps (0 is the frame stamped 0:00, 1 the next) whose `every` seconds touch one of the spans
    [(from, to)], joined where they meet. By the step, not by the frame's own time: that can be half a second later (the
    first keyframe), and then a frame would be marked for what only starts at the next one (Dec 16, the first real run)."""
    out = []
    for a, b in meme_short.merged(spans):
        first, last = math.floor(max(0.0, a) / every + 1e-6), math.ceil(b / every - 1e-6) - 1
        if last < first:
            continue
        if out and first <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(last, out[-1][1]))
        else:
            out.append((first, last))
    return out


def on_steps(runs, every):
    """ffmpeg's expression for a frame in one of steps()' runs. Added up in pairs, not in a row: ffmpeg refuses a sum of
    some hundred terms (a long recording's cutscenes)."""
    terms = [f"between(floor((t+0.0005)/{every:g})\\,{a}\\,{b})" for a, b in runs]
    while len(terms) > 1:
        terms = [f"({'+'.join(terms[k:k + 2])})" for k in range(0, len(terms), 2)]
    return terms[0]


def make_sheets(visual, out, every, spans):
    """out\\01.jpg, 02.jpg ...: a frame every `every` s, COLS x ROWS a sheet, each with its time, the crop lines and its two
    bands. spans: [{"kind", "from_s", "to_s"}]; a kind with no band is left out. Returns ([{"file", "from_s", "to_s"}],
    how many frames, whether only keyframes were decoded)."""
    path, size = visual["path"], visual["size"]
    for old in [p for p in out.glob("*.jpg") if re.fullmatch(r"\d+", p.stem)]:
        old.unlink()                                          # made again: no sheet of the old ones stays
    frames, keys = frame_times(path)
    gaps = [b - a for a, b in zip([0.0, *keys], [*keys, frames[-1]])]
    only_keys = max(gaps) <= KEY_GAP_S and every >= EVERY_MIN
    times = shown(keys if only_keys else frames, every)
    w, h = cut_pack.TILE_W, round(cut_pack.TILE_W * size[1] / size[0] / 2) * 2
    chain = [cut_pack.every(every), f"scale={w}:{h}:flags=area", "setsar=1", cut_pack.crop_lines(visual["crop"], size, w, h),
             cut_pack.stamped(STAMP, tenths=False), f"pad={w}:{h + 2 * BAND_H + GAP_H}:0:0:black"]
    for n, kinds in enumerate((LABEL_BANDS, LOCK_BANDS)):
        for kind, (colour, word) in kinds.items():
            mine = steps([(s["from_s"], s["to_s"]) for s in spans if s["kind"] == kind], every)
            if mine:
                on = f"enable='{on_steps(mine, every)}'"
                chain += [f"drawbox=x=0:y={h + n * BAND_H}:w={w}:h={BAND_H}:color={colour}:t=fill:{on}",
                          f"drawtext=fontfile='{cut_pack.FONT}':fontsize={BAND_H - 2}:fontcolor=black:x=(w-tw)/2:"
                          f"y={h + n * BAND_H + 2}:text='{word}':{on}"]
    chain.append(f"tile={COLS}x{ROWS}:padding=4:margin=4")
    # In a file: a long recording's spans don't fit on a Windows command line
    with tempfile.TemporaryDirectory(prefix="scout_") as tmp:
        graph = Path(tmp) / "graph.txt"
        graph.write_text(",".join(chain), encoding="utf-8")
        explainer.ffmpeg([*(["-bsf:v", "noise=drop=not(key)"] if only_keys else []), "-i", path, "-map", "0:v:0", "-/vf", graph,
                          "-fps_mode", "passthrough", "-q:v", "4", out / "%02d.jpg"])
    per = COLS * ROWS
    sheets = [{"file": f"{k // per + 1:02d}.jpg", "from_s": round(times[k], 3), "to_s": round(times[min(k + per, len(times)) - 1], 3)}
              for k in range(0, len(times), per)]
    made = sorted(p.name for p in out.glob("*.jpg") if re.fullmatch(r"\d+", p.stem))
    if made != sorted(s["file"] for s in sheets):             # the times in scout.md would be wrong
        raise cut_pack.PackError(f"{Path(path).name}: {len(made)} sheets were made where its {len(times)} frames fill "
                                 f"{len(sheets)}: a part of it can't be decoded")
    return sheets, len(times), only_keys


# --- The words ---

def lines_of(words):
    """Whisper's words [(start, end, word)] as lines (meme_marked.lines_of), a long run with no pause cut up: after a
    sentence once a line is SENTENCE_S long, and before it is longer than LINE_S."""
    runs = [[]]
    for a, b, w in sorted(words):
        run = runs[-1]
        if run and (b - run[0][0] > LINE_S or (run[-1][1] - run[0][0] >= SENTENCE_S and run[-1][2][-1:] in ".?!")):
            runs.append(run := [])
        run.append((a, b, w))
    return [line for run in runs for line in meme_marked.lines_of(run)]


def transcript_of(path, folder, hear, log=print):
    """What is said in a file: transcript.json's contents, made once (a run after a stopped one reads it) and written with
    transcript.txt. A file with no sound has no lines."""
    st = path.stat()
    same = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    data = index.read_json(folder / "transcript.json")
    if not (isinstance(data, dict) and data.get("file") == same and isinstance(data.get("lines"), list)):
        t = time.perf_counter()
        sound = explainer.stream_of(explainer.probe(path), "audio") is not None
        lines = lines_of(hear(path)) if sound else []
        for line in lines:
            line["swear"] = bool(safety.profanity(line["text"]))
            line["text"] = meme_short.censor(line["text"])
        data = {"stem": path.stem, "file": same, "sound": sound, "lines": lines, "took_s": round(time.perf_counter() - t, 1)}
        index.write_json(folder / "transcript.json", data)
        log(f"    words: {len(lines)} lines in {data['took_s']:.0f} s")
    head = [f"WORDS heard in {path.name}, by Whisper small.en. Names and shouting are often misheard, and songs and silence "
            "give made-up lines: the subtitles on the frames decide.", QUIET, ""]
    index.write_text(folder / "transcript.txt", "\n".join(head + ([words_line(x) for x in data["lines"]] or [nothing(data)])) + "\n")
    return data


def words_line(x):
    return f"{cut_pack.stamp(x['from_s'])}-{cut_pack.stamp(x['to_s'])}  {x['text']}" + ("   <- SWEARING" if x.get("swear") else "")


def nothing(data):
    return "nothing heard" if data["sound"] else "this file has no sound"


# --- A file's scout.md ---

def marks_of(stem, path, length, place, inputs, root, lib=None):
    """What is known about a file's seconds: {"profile" (None: not indexed), "labels": one line each, "locks": one line
    each, "spans": [{"kind", "from_s", "to_s"}] for the bands}. The index is the file's own or, for a cut, its recording's
    in the cut's seconds (cut_pack.index_for); the locks are matched by gameplay time (cut_pack.lock_spans)."""
    idx = cut_pack.index_for(stem, path, place, root, lib)
    segments = [s for s in idx.get("segments") or [] if s["start_s"] < length and s["end_s"] > 0]
    locks = cut_pack.lock_spans(idx, 0.0, length, *inputs)
    labels = [{"kind": s["activity"] if s["activity"] in LABEL_BANDS else "never_use", "from_s": s["start_s"], "to_s": s["end_s"]}
              for s in segments if s.get("never_use")]
    out = {"profile": None if idx.get("segments") is None else (idx.get("profile") or {}).get("name") or "?",
           "labels": [cut_pack.label_line(s, idx.get("origin")) for s in segments],
           "locks": ([cut_pack.NO_ORIGIN] if place["kind"] == "none" else []) + [x["line"] for x in locks],
           "spans": labels + [{k: x[k] for k in ("kind", "from_s", "to_s")} for x in locks if x["kind"] in LOCK_BANDS]}
    return {**out, **tag_marks(stem, length, place, root)}


def tagged_here(tags, stem, length, place):
    """The tagged moments of series_tags.json in a file's own seconds: its own, or its recording's for a cut (shifted by where
    the cut starts), each [from_s, to_s, moment]; and its screenshots, [second, row]."""
    if not tags:
        return [], []
    rec, shift = (place.get("recording"), float(place.get("from_s") or 0)) if place.get("kind") == "cut" else (stem, 0.0)
    moments = [(m["start_s"] - shift, m["end_s"] - shift, m) for m in tags.get("moments") or []
               if m["video"] == rec and m["end_s"] - shift > 0 and m["start_s"] - shift < length and m.get("series")]
    shots = [(s["second"] - shift, s) for s in tags.get("screenshots") or [] if s.get("in") == rec and 0 <= s["second"] - shift <= length]
    return moments, shots


def tag_marks(stem, length, place, root):
    """{"owner": lines, "series": lines} from bank\\series_tags.json (bank.py tags, Dec 17): the owner's PS5 screenshots in this
    file, and each moment's series candidates with their reasons; {} when there are none (a scout made before stays done)."""
    moments, shots = tagged_here(series_tags.read(Path(root) / "bank"), stem, length, place)
    out = {}
    if shots:
        out["owner"] = [f"{clock(t)}: your PS5 screenshot ({Path(s['file']).name}): you liked these seconds" for t, s in shots]
    if moments:
        out["series"] = [f"{clock(max(a, 0))}-{clock(min(b, length))}: " + "; ".join(f"{name}: {', '.join(why)}" for name, why in
                                                                                   m["series"].items()) for a, b, m in moments]
    return out


def scout_text(path, length, place, marks, sheets, every, words):
    """scout.md."""
    stem, end = path.stem, meme_marked.stamp_of(path.name)
    band = lambda kinds: ", ".join(f"{word} ({colour_name(c)})" for c, word in kinds.values())
    pad = f" Moved from the recording's seconds, so up to {place['pad_s']:g} s off." if place["pad_s"] else ""
    rows = [f"# Scout: {path.name}", "", f"- File: {path}", f"- Kind: {place['text']}",
            f"- Length: {length_text(length)}" + (f", ended {end:%Y-%m-%d %H:%M:%S}" if end else ""),
            "- Index: " + (f"HUD profile {marks['profile']}" if marks["profile"] else
                           "NOT INDEXED: no cutscene, phone, menu or loading label is known here, so there is no label band; "
                           "look for them yourself"), "",
            "## Sheets", "",
            f"A frame every {every:g} s, left to right, top to bottom, {COLS * ROWS} a sheet. The time on it is this file's own, "
            "cut to the second. Only what is between the yellow lines is in a Short cut from the middle.",
            f"Under each frame two thin bands, for the {every:g} s from its time on. The upper one is the index's label: "
            f"{band(LABEL_BANDS)}. The lower one is the owner's records: {band(LOCK_BANDS)}. No band: nothing known against it.", ""]
    rows += [f"- [{s['file']}](sheets/{s['file']}): {clock(s['from_s'])} to {clock(s['to_s'])}" for s in sheets]
    rows += ["", "## Locked, rejected and never shown", "",
             "LOCKED, REJECTED and NEVER SHOWN seconds can't be in a Short (matched by gameplay time, whatever file they name).", ""]
    rows += [f"- {x}" for x in dict.fromkeys(marks["locks"])] or ["- none"]
    if marks.get("owner"):
        rows += ["", "## Your marks", "", "Your PS5 screenshots, placed by their time (bank.py tags):", ""]
        rows += [f"- {x}" for x in marks["owner"]]
    if marks.get("series"):
        rows += ["", "## Series candidates", "", "From bank.py tags (code rules on the bank's and the index's words, and the sheets' "
                 "brightness): a hint where to look, not a verdict.", ""]
        rows += [f"- {x}" for x in marks["series"]]
    rows += ["", "## The index's labels", "",
             "Made by the vision model and the HUD: a hint, not proof. NEVER USE: a cutscene, the phone, a menu or a loading "
             "screen." + pad, ""]
    rows += [f"- {x}" for x in marks["labels"]] or ["- NOT INDEXED"]
    rows += ["", "## What is said", "",
             QUIET, "", "Names and shouting are often misheard, and songs and silence give made-up lines: the subtitles on the "
             "frames decide. Swear words are written the channel's way and marked.", ""]
    minute = None
    for x in words["lines"]:
        if int(x["from_s"] // 60) != minute:
            minute = int(x["from_s"] // 60)
            rows += ([""] if rows[-1] else []) + [f"### {minute}:00", ""]
        rows.append(f"- {words_line(x)}")
    rows += [] if words["lines"] else [f"- {nothing(words)}"]
    rows += ["", "## Candidates", "", "Write them in candidates.md beside this file (docs/scout.md says how), one line each:", "",
             f"`{TEMPLATE}`", "", "A closer look at one, with its frames every 0.5 s, its HUD, words and locks:", "",
             f"`.\\.venv-tts\\Scripts\\python.exe cut_pack.py \"{stem}\" FROM TO`", ""]
    return "\n".join(rows)


def colour_name(colour):
    return {"0xFF00FF": "magenta", "0x00E0E0": "cyan", "0x3070FF": "blue", "0x909090": "grey", "0xFF8000": "orange",
            "0xA050FF": "purple", "0xFFFFFF": "white", "0xFF2020": "red"}[colour]


def scout_file(f, out, every, inputs, root, lib, hear, log=print):
    """One file's folder. Returns its row for index.md: done.json's contents and "did" ("made" or "done before")."""
    started = time.perf_counter()
    stem, path, folder = f["stem"], Path(f["path"]), out / f["stem"]
    place = cut_pack.place_of(path, root)
    marks = marks_of(stem, path, f["length"], place, inputs, root, lib)
    st = path.stat()
    same = {"version": VERSION, "stem": stem, "file": {"path": str(path), "size": st.st_size, "mtime_ns": st.st_mtime_ns}, "every": every,
            "kind": place["kind"], "text": place["text"], "length_s": round(f["length"], 3), "marks": marks}
    done = index.read_json(folder / "done.json")
    if isinstance(done, dict) and all(done.get(k) == v for k, v in same.items()) and (folder / "scout.md").is_file():
        return dict(done, did="done before")
    (folder / "done.json").unlink(missing_ok=True)            # from here on it isn't done
    (folder / "sheets").mkdir(parents=True, exist_ok=True)
    visual = cut_pack.picture_of(path)
    sheets, frames, only_keys = make_sheets(visual, folder / "sheets", every, marks["spans"])
    drawn = time.perf_counter()
    log(f"    sheets: {len(sheets)} of {frames} frames in {drawn - started:.0f} s"
        + ("" if only_keys else " (few keyframes: every frame was decoded)"))
    words = transcript_of(path, folder, hear, log)
    index.write_text(folder / "scout.md", scout_text(path, f["length"], place, marks, sheets, every, words))
    row = dict(same, sheets=len(sheets), frames=frames, keyframes_only=only_keys, lines=len(words["lines"]),
               sheets_s=round(drawn - started, 1), words_s=words["took_s"])
    index.write_json(folder / "done.json", row)
    return dict(row, did="made")


# --- index.md ---

def index_text(rows, waiting, skipped, notes, every, seconds=None):
    """index.md. rows: the files done or failed; waiting: those this run hasn't come to; seconds: what this run took, once it
    is over."""
    done = [r for r in rows if r["did"] != "FAILED"]
    minutes = sum(r["length_s"] for r in done) / 60
    took = sum(r["sheets_s"] + r["words_s"] for r in done) / 60
    made = sum(1 for r in rows if r["did"] == "made")
    out = ["# Scout", "", "Read each file's scout.md with its sheets, in this order, and write what you find in candidates.md "
           "beside it (docs/scout.md).", "", "## Files", ""]
    for r in rows:
        if r["did"] == "FAILED":
            out.append(f"- {r['stem']}: FAILED: {r['why']}")
        else:
            out.append(f"- [{r['stem']}]({link(r['stem'], 'scout.md')}): {r['text']}; {clock(r['length_s'])}; {r['sheets']} "
                       f"sheet{'s' if r['sheets'] != 1 else ''}; {r['lines']} lines said"
                       + ("" if r["marks"]["profile"] else "; NOT INDEXED")
                       + (f"; a frame every {r['every']:g} s" if r["every"] != every else ""))
    out += [f"- {f['stem']}: not done yet" for f in waiting]
    if skipped or notes:
        out += ["", "## Left out", ""] + [f"- {s['name']}: {s['why']}" for s in skipped] + [f"- {n}" for n in notes]
    out += ["", "## Time", "", f"- {len(done)} file{'s' if len(done) != 1 else ''}, {minutes:.1f} min of footage, a frame every "
            f"{every:g} s"]
    if minutes:
        out.append(f"- Made in {took:.1f} min: {took / minutes * 60:.1f} min an hour of footage")
    out.append(f"- This run: {made} made, {len(done) - made} done before, {len(rows) - len(done)} failed, {seconds / 60:.1f} min"
               if seconds is not None else "- This run isn't over, or was stopped: run the same command again to go on")
    return "\n".join(out) + "\n"


def run(files, out, every=EVERY_S, root=None, lib=None, hear=None, skipped=(), notes=(), log=print):
    """Scout pick's files into the folder out (cut_pack.safe_out has allowed it). Returns {"out", "rows", "seconds"}: a row a
    file in out, those of an earlier run into it too."""
    started = time.perf_counter()
    root, out = Path(root or ROOT), Path(out)
    hear = hear or HEAR or (lambda p: day_scan.heard_in(p)[0])
    mine = {f["stem"] for f in files}
    before = [index.read_json(p) for p in out.glob("*/done.json") if p.parent.name not in mine]
    before = [dict(r, did="done before") for r in before if isinstance(r, dict) and r.get("stem")]
    rows = []

    def write(waiting, seconds=None):
        all_rows = sorted(before + rows, key=by_time)
        index.write_text(out / MARK, index_text(all_rows, waiting, skipped, notes, every, seconds))
        return all_rows
    out.mkdir(parents=True, exist_ok=True)
    write(files)                                              # first: a stopped run's folder is known by it
    inputs = meme_short.lock_inputs(root=root, lib=lib or root / "library")
    for n, f in enumerate(files, 1):
        log(f"  {n}/{len(files)} {f['stem']}, {length_text(f['length'])}")
        try:
            row = scout_file(f, out, every, inputs, root, lib, hear, log)
        except FILE_ERRORS as e:
            row = {"stem": f["stem"], "did": "FAILED", "why": " ".join(str(e).split())[:400]}
        rows.append(row)
        if row["did"] != "made":
            log(f"    {row['did']}" + (f": {row['why']}" if row["did"] == "FAILED" else ""))
        write(files[n:])
    seconds = time.perf_counter() - started
    return {"out": out, "rows": write([], seconds), "seconds": round(seconds, 1)}


def by_series(files, name, root=None):
    """(the files with a moment series_tags.json tags `name`, notes on those left out). PackError with no tags or no such
    series."""
    tags = series_tags.read(Path(root or ROOT) / "bank")
    if tags is None:
        raise cut_pack.PackError("--series needs bank\\series_tags.json: run .\\.venv\\Scripts\\python.exe bank.py tags first")
    if name not in series_tags.SERIES:
        raise cut_pack.PackError(f"--series is one of {', '.join(series_tags.SERIES)}")
    keep, notes = [], []
    for f in files:
        place = cut_pack.place_of(Path(f["path"]), root or ROOT)
        moments, _ = tagged_here(tags, f["stem"], f["length"], place)
        if any(name in m["series"] for _, _, m in moments):
            keep.append(f)
        else:
            notes.append(f"{f['stem']}: no {name} moment in bank.py tags")
    return keep, notes


def command(stems, day=None, every=EVERY_S, out=None, series=None):
    """day_scan.py scout: the exit code. Everything that can be wrong with what was asked is said before the lock is taken
    and before anything is written. series (Dec 17): only the files with a moment of that series (bank.py tags)."""
    import speech
    try:
        if not EVERY_MIN <= every <= EVERY_MAX:
            raise cut_pack.PackError(f"--every is {EVERY_MIN:g} to {EVERY_MAX:g} seconds")
        try:
            day = date.fromisoformat(day) if day else None
        except ValueError:
            raise cut_pack.PackError(f"--day {day} is not a day: YYYY-MM-DD") from None
        if HEAR is None and not speech.available():
            raise cut_pack.PackError("faster-whisper isn't in this Python: run it with .\\.venv-tts\\Scripts\\python.exe")
        folder = cut_pack.safe_out(out or ROOT / "review" / date.today().isoformat() / "scout", ROOT, mark=MARK)
        fastff.use()
        files, skipped, notes = pick(day, stems, ROOT)
        if series:
            files, left = by_series(files, series)
            notes = [*notes, f"--series {series}: only files with a {series} moment (bank.py tags)", *left]
        for line in [f"left out: {s['name']}: {s['why']}" for s in skipped] + notes:
            print(f"  {line}")
        with heavy.job("day_scan.py scout"):
            got = run(files, folder, every, ROOT, skipped=skipped, notes=notes)
    except heavy.Busy as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 3
    except (cut_pack.PackError, index.StateError, make_short.ShortError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    failed = [r["stem"] for r in got["rows"] if r["did"] == "FAILED"]
    print(f"Scout: {got['out'] / MARK} ({len(files)} file(s), {got['seconds'] / 60:.1f} min)"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


# --- A set across days (Dec 17, Part C): every moment of one series on one page ---

SET_PICS = 3                              # pictures a moment: the bank's own (its peak and round it)
TILE_AT = ("0% 0%", "100% 0%", "0% 100%", "100% 100%")      # where frame 0-3 of a 2x2 sheet is (bank.moment_html)


def set_rows(tags, bank, name):
    """The moments series_tags.json gives `name`, oldest file first, each with its bank entry (for its pictures and path)."""
    by_id = {m["id"]: m for m in (bank or {}).get("moments") or []}
    rows = [(m, by_id.get(m["id"], {})) for m in tags.get("moments") or [] if name in (m.get("series") or {})]
    return sorted(rows, key=lambda r: (r[0]["video"][-14:], r[0]["start_s"]))


def set_md(name, rows, tags):
    """set.md: the set as text, for a reader (Gemini) with the page's pictures beside it."""
    out = [f"# Every {name} moment (bank.py tags of {tags.get('made')})", "", f"Rule: {tags.get('rules', {}).get(name)}.",
           "A hint where to look, not a verdict: open the file at the seconds. Statuses are the bank's (posted and rejected "
           "footage is locked).", ""]
    day = None
    for m, b in rows:
        stamp = meme_marked.stamp_of(m["video"] + ".webm")
        if stamp and stamp.date() != day:
            day = stamp.date()
            out += ["", f"## {day:%a %d %b %Y}", ""]
        light = m.get("light") or {}
        out.append(f"- `{m['video']}` {clock(m['start_s'])}-{clock(m['end_s'])} [{m.get('status')}] {m.get('label') or ''}"
                   + (f" (brightness {light['brightness']:g})" if light else "") + ": " + "; ".join(m["series"][name])
                   + "".join(f"; {x}" for x in m.get("marks") or []))
    return "\n".join(out) + "\n"


def set_html(name, rows, tags, pics):
    """index.html: a card a moment, its pictures, why it is in the set, its status."""
    esc = lambda s: (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))
    cards = []
    for m, b in rows:
        tiles = "".join(f'<div class="pic" title="{clock(p["t"])}" style="background-image:url(\'{esc(pics[k])}\');'
                        f'background-position:{TILE_AT[p.get("frame", 0) % 4]}"></div>'
                        for p in (b.get("pictures") or [])[:SET_PICS] for k in [(m["video"], p["sheet"])] if k in pics)
        others = ", ".join(s for s in m["series"] if s != name)
        cards.append(f'<article class="{esc(m.get("status"))}"><h3>{esc(m["video"][-14:])} {clock(m["start_s"])}-{clock(m["end_s"])} '
                     f'<span class="chip">{esc(m.get("status"))}</span></h3><p>{esc(m.get("label") or "")}</p>'
                     f'<div class="pics">{tiles}</div><ul>' + "".join(f"<li>{esc(x)}</li>" for x in m["series"][name])
                     + "".join(f"<li><b>{esc(x)}</b></li>" for x in m.get("marks") or []) + "</ul>"
                     + (f'<p class="soft">Also: {esc(others)}</p>' if others else "") + "</article>")
    return ("<!doctype html><meta charset=utf-8><title>" + esc(f"Every {name} moment") + "</title><style>"
            "body{font:15px system-ui;margin:20px;background:#111;color:#eee}article{border:1px solid #444;border-radius:8px;"
            "padding:10px;margin:10px 0}article.posted,article.rejected{opacity:.45}.pics{display:flex;gap:6px}"
            ".pic{width:240px;height:135px;background-size:200% 200%;border-radius:4px}.chip{font-size:12px;border:1px solid #777;"
            "border-radius:10px;padding:1px 8px;margin-left:6px}.soft{color:#999}h3{margin:0 0 6px;font-size:15px}</style>"
            f"<h1>Every {esc(name)} moment ({len(rows)})</h1><p class=soft>bank.py tags of {esc(tags.get('made'))}: "
            f"{esc(tags.get('rules', {}).get(name))}. A hint where to look, not a verdict. Faded: posted or rejected (locked).</p>"
            + "".join(cards))


def set_command(name, out=None, root=None, log=print):
    """day_scan.py set <series>: index.html and set.md of every moment of the series on every day, with the bank's pictures
    copied beside them. Reads bank\\series_tags.json and the bank; writes only its folder (cut_pack.safe_out). Exit code."""
    root = Path(root or ROOT)
    try:
        if name not in series_tags.SERIES:
            raise cut_pack.PackError(f"set: the series is one of {', '.join(series_tags.SERIES)}")
        tags = series_tags.read(root / "bank")
        if tags is None:
            raise cut_pack.PackError("set needs bank\\series_tags.json: run .\\.venv\\Scripts\\python.exe bank.py tags first")
        bank = index.read_record(root / "bank" / "content_bank.json", "moments")
        folder = cut_pack.safe_out(out or root / "review" / "sets" / name, root, mark="set.md")
        rows = set_rows(tags, bank, name)
        lib = Path((bank or {}).get("library") or root / "library")
        (folder / "pics").mkdir(parents=True, exist_ok=True)
        pics = {}
        for m, b in rows:
            for p in (b.get("pictures") or [])[:SET_PICS]:
                src = lib / m["video"] / "frames" / p["sheet"]
                name_ = f"{m['video'][-14:]}_{p['sheet']}"
                if src.is_file() and (m["video"], p["sheet"]) not in pics:
                    if not (folder / "pics" / name_).is_file():
                        (folder / "pics" / name_).write_bytes(src.read_bytes())
                    pics[(m["video"], p["sheet"])] = f"pics/{name_}"
        index.write_text(folder / "index.html", set_html(name, rows, tags, pics))
        index.write_text(folder / "set.md", set_md(name, rows, tags))
    except (cut_pack.PackError, index.StateError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    log(f"Set: {folder / 'index.html'} ({len(rows)} {name} moment(s), {len(pics)} pictures)")
    return 0
