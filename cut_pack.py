"""One folder with everything needed to check what a Short says against the footage (Dec 15): the "cut pack".

  .\\.venv-tts\\Scripts\\python.exe cut_pack.py STEM FROM TO [--note "text"] [--focus 0.42] [--out DIR]
  .\\.venv-tts\\Scripts\\python.exe cut_pack.py --script script.json [--out DIR]      one pack per shot, and lines.md

STEM is a recording in C:\\AI\\gta\\input or a saved clip in C:\\AI\\gta\\marked (its file name without .webm); FROM and TO
are the file's own seconds (19.5) or m:ss.s (0:19.5). The folder (default
C:\\AI\\gta\\review\\<today>\\cut-pack\\<STEM>_<FROM>-<TO>\\) gets:

  pack.md      start here: the file, its kind, the conflicts in one line each, the files below, an empty checklist
  sheet.jpg    a frame every 0.5 s, its time on it, the part a Short shows between the yellow lines
               (sheet_2.jpg ... past 60 s)
  edges.jpg    10 frames a second: the first second, then the last second (for the cut's edges)
  hud.jpg      the HUD and the subtitle band, zoomed 2x, one row a second (hud_2.jpg ... every 5 s)
  words.txt    what is said (Whisper), with times, swear words marked
  labels.txt   the index's labels, and every lock, rejected span and never-shown moment in the span

Nothing else is written: no recording, owner record, index or bank is touched (docs/cut-pack.md). ffmpeg and Whisper are
heavy jobs, so it takes heavy.py's lock. Needs .venv-tts for the words (and for --script: the voice times the shots).
"""
import argparse
import json
import math
import os
import sys
import time
from datetime import date
from pathlib import Path

import fastff
import heavy
import index
import library
import make_short
import meme_marked
import meme_short
import safety

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\AI\gta")
PROTECTED = ("shorts", "marked", "input", "usb-drop", "import-unsure", "heldout", "bank", "library", "facts", "backups")
SHEET_EVERY_S, SHEET_S = 0.5, 60.0        # a frame every 0.5 s; past 60 s another sheet
EDGE_S, EDGE_EVERY_S = 1.0, 0.1
HUD_EVERY_S, HUD_ROWS, HUD_ZOOM = 1.0, 5, 2
HUD_BAR = 60                              # the bar over each row of hud.jpg that holds its time, so it hides no HUD
TILE_W = 480                              # a sheet's frame, 480x270
FONT = r"C\:/Windows/Fonts/arialbd.ttf"   # inside quotes in an ffmpeg filter
LINE = "0xFFD400"                         # the crop lines
FRAME = (1920, 1080)                      # the HUD profiles' pixels
CORNER_W, CORNER_H, MAP_W, MAP_H = 480, 140, 490, 338    # what is cut of each corner, in those pixels
CHECKLIST = "line - seconds - what the frames show - OK / over-claim / unsure"


class PackError(Exception):
    """The pack can't be made: a file that isn't there, a span outside it, a folder that may not be written."""


def stamp(t):
    """m:ss.s, cut (not rounded) to the tenth, as the frames are stamped."""
    tenths = math.floor(t * 10 + 0.01)
    return f"{tenths // 600}:{tenths % 600 // 10:02d}.{tenths % 10}"


def span_text(a, b):
    return f"{stamp(a)}-{stamp(b)} ({a:g}-{b:g} s)"


# --- Where a pack may go ---

def inside(path, folder):
    path, folder = (os.path.normcase(str(Path(p).resolve())) for p in (path, folder))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def safe_out(out, root=ROOT, repo=HERE, mark="pack.md"):
    """out as a whole path when a pack may be written there, else PackError: never inside the owner's folders or the
    repo (by the real path: another case, a "..", a link), and never into a folder that holds something else."""
    out = Path(out).resolve()
    for name in PROTECTED:
        if inside(out, Path(root) / name):
            raise PackError(f"--out {out} is inside {Path(root) / name}, which a pack never writes to; use a folder in "
                            f"{Path(root) / 'review'}")
    if inside(out, repo):
        raise PackError(f"--out {out} is inside the repo ({repo}); use a folder in {Path(root) / 'review'}")
    if out.exists() and not out.is_dir():
        raise PackError(f"--out {out} is a file, not a folder")
    if out.is_dir() and any(out.iterdir()) and not (out / mark).is_file():
        raise PackError(f"--out {out} already holds other files (no {mark} in it); give a new or empty folder")
    return out


# --- The file and what it is ---

def folders_of(root):
    return (Path(root) / "input", Path(root) / "marked")


def find_file(stem, root=ROOT):
    """(stem, the video file of a recording in input or a saved clip in marked). PackError when there is none, or when it
    is held out (never opened)."""
    if Path(stem).suffix.lower() in meme_short.VIDEO_SUFFIXES:
        stem = stem[:-len(Path(stem).suffix)]
    if not stem or any(c in stem for c in "/\\:") or stem.strip(".") == "":
        raise PackError(f"{stem!r} is not a file name: give the recording's or saved clip's name, no folder")
    for folder in folders_of(root):
        for ext in meme_short.VIDEO_SUFFIXES:
            p = folder / f"{stem}{ext}"
            if p.is_file():
                return stem, p
    raise PackError(f"no file {stem} ({', '.join(meme_short.VIDEO_SUFFIXES)}) in "
                    + " or ".join(str(d) for d in folders_of(root)))


def picture_of(path, focus=None, shape=None):
    """explainer.py's own reading of a video file (its size as decoded, its length) with what a full-screen shot shows of
    it: {..., "crop": (x, y, w, h)} in the picture's pixels, by explainer.crop_box. focus: where the subject is across, a
    number or (across, down); shape: a card's (w, h), else 9:16. PackError when it can't be read."""
    import explainer
    focus = focus if isinstance(focus, (tuple, list)) else (0.5 if focus is None else float(focus), 0.5)
    try:
        visual = explainer.parse_file(Path(path), None, tuple(focus), None, 1.0, Path(path).parent, Path(path).name)
    except explainer.ScriptError as e:
        raise PackError(str(e)) from None
    if visual["kind"] != "video":
        raise PackError(f"{path} is not a video")
    if shape:
        visual["aspect"] = tuple(shape)
    visual["crop"] = explainer.crop_box(visual)[:4]
    return visual


def place_of(path, root=ROOT):
    """What the file is, by make_short.footage_place and saved_clips.kind_of: {"kind" ("recording", "own", "cut" or
    "none"), "text", "recording", "from_s", "pad_s"}."""
    import saved_clips
    place = make_short.footage_place(path, root)
    out = {"recording": place["recording"], "from_s": place["from_s"], "pad_s": place["pad_s"]}
    by = {"owner": "your _sources.json line", "names": "the times in the file names"}.get(place["by"], "")
    if place["by"] == "input":
        return dict(out, kind="recording", text="recording (in input)")
    kind = saved_clips.kind_of(place, Path(path).stem)
    if kind == "own":
        return dict(out, kind="own", text=f"own saved clip: its own footage, part of no recording (by {by})")
    if kind == "cut":
        pad = f", +/-{place['pad_s']:g} s" if place["pad_s"] else ""
        return dict(out, kind="cut", text=f"cut of {place['recording']} at {place['from_s']:g} s{pad} (by {by})")
    return dict(out, kind="none", text=f"no origin: {place.get('reason') or place['why']}")


# --- labels.txt ---

NO_ORIGIN = "NO ORIGIN: which recording this clip is from isn't known, so a lock on that recording can't be seen"


def index_for(stem, path, place, root=ROOT, lib=None):
    """The index that says what is in a file: its own or, for a cut, its recording's in the cut's seconds
    (meme_short.source_and_index). "segments" is None when there is none (and for a clip with no origin)."""
    if place["kind"] == "none":
        return {"video": {"stem": stem, "path": str(path)}, "segments": None, "sheets": []}
    try:
        return meme_short.source_and_index(stem, source=path, lib=Path(lib or Path(root) / "library"),
                                           folders=(Path(path).parent,), root=root)[1]
    except meme_short.MemeError as e:
        raise PackError(str(e)) from None


def lock_spans(idx, a, b, used, never):
    """What the owner's records say about a..b of a file, in its own seconds: [{"kind", "from_s", "to_s", "line"}], kind
    "locked", "rejected", "never_shown" or "made" (rendered, not posted: it locks nothing). used and never are
    meme_short.lock_inputs', so a span is found whatever file of that gameplay it names: under this file's own name, or
    its recording's."""
    import footage_short
    origin = idx.get("origin")
    shift = float(origin["from_s"]) if origin else 0.0
    places = meme_short.places_of(idx, a, b)

    def found(spans):
        """The spans in this file's own seconds that overlap a..b: under its own name, or its recording's."""
        got = []
        for n, (video, x, y) in enumerate(places):
            got += [(max(0.0, p - (shift if n else 0.0)), q - (shift if n else 0.0)) for _, p, q in
                    meme_short.overlap(video, x, y, [tuple(s[:3]) for s in spans])]
        return meme_short.merged(got)
    out = []
    for key in ("shorts", "rejected"):
        for e in used.get(key) or []:
            for x, y in found(e.get("spans") or []):
                who = e.get("name") or e.get("id") or "?"
                if key == "rejected":
                    kind, line = "rejected", (
                        f"REJECTED by you{' on ' + e['on'] if e.get('on') else ''}: {span_text(x, y)}, {who}"
                        + "".join(f", {e[k]}" for k in ("label", "why") if e.get(k)))
                elif footage_short.locked(e):
                    kind, line = "locked", (f"LOCKED: {span_text(x, y)} is in the {e.get('status') or 'finished'} Short {who}"
                                            + (f", {e['posted']}" if e.get("posted") else ""))
                else:
                    kind, line = "made", f"made but not posted (locks nothing): {span_text(x, y)}, {who}"
                out.append({"kind": kind, "from_s": x, "to_s": y, "line": line})
    for n in never:
        for x, y in found([(n["video"], n["start_s"], n["end_s"])]):
            out.append({"kind": "never_shown", "from_s": x, "to_s": y,
                        "line": f"NEVER SHOWN by the bank: {span_text(x, y)}, {n.get('id')}: {'; '.join(n.get('why') or [])}"})
    return out


def label_line(s, origin=None):
    """One label span of an index (a segment) in one line; origin: a cut's (its recording's own seconds are named too)."""
    shift = float(origin["from_s"]) if origin else 0.0
    there = (f" = {stamp(max(0.0, s['start_s'] + shift))}-{stamp(max(0.0, s['end_s'] + shift))} of {origin['recording']}"
             if origin else "")
    return (f"{span_text(max(0.0, s['start_s']), s['end_s'])}{there}  {s.get('activity')}  "
            f"{'NEVER USE' if s.get('never_use') else 'usable'}  up to {s.get('max_stars') or 0} star(s)"
            + ("  police in view" if s.get("police_visible") else ""))


def labels_of(stem, path, a, b, place, root=ROOT, lib=None):
    """(the index or None, labels.txt's text, the conflicts in one line each): index_for's index, and the locks and
    never-shown moments matched by gameplay time (lock_spans)."""
    import footage_short
    lib = Path(lib or Path(root) / "library")
    conflicts, out = [], [f"LABELS of {Path(path).name}, {span_text(a, b)}", f"Kind: {place['text']}", ""]
    if place["kind"] == "none":
        conflicts.append(NO_ORIGIN)
    idx = index_for(stem, path, place, root, lib)
    pad, origin = meme_short.pad_of(idx), idx.get("origin")
    shift = float(origin["from_s"]) if origin else 0.0
    if idx.get("segments") is None:
        out += ["NOT INDEXED: no index for " + (origin["recording"] if origin else stem)
                + ", so no cutscene, phone, menu or loading label is known here", ""]
        conflicts.append("NOT INDEXED: look for cutscenes, the phone, menus and loading screens yourself")
    else:
        prof = (idx.get("profile") or {}).get("name")
        out += [f"INDEX LABELS (made by the vision model and the HUD, so a hint, not proof; HUD profile {prof})"
                + (f"; the recording's labels moved to this cut's seconds, +/-{pad:g} s" if origin else ""), ""]
        for s in idx["segments"]:
            if not (s["start_s"] < b + pad and a - pad < s["end_s"]):
                continue
            out.append(label_line(s, origin))
            out += [f"    {stamp(n['t'] - shift)}  {n['text']}" for n in s.get("notable") or []
                    if a - 6.0 < n["t"] - shift < b]
            if s.get("never_use"):
                conflicts.append(f"NEVER USE: the index says {s.get('activity')} at {span_text(max(a, s['start_s']), min(b, s['end_s']))}")
        out.append("")
        if not footage_short.clean(idx, a - pad, b + pad) and not any(c.startswith("NEVER USE") for c in conflicts):
            conflicts.append(f"TOO NEAR: within {footage_short.GUARD_S + pad:g} s of the span is a cutscene, menu, phone or "
                             "loading label, or the file's own end")
    rows = []
    for x in lock_spans(idx, a, b, *meme_short.lock_inputs(used=footage_short.load_used(Path(root) / "shorts"), root=root,
                                                           lib=lib)):
        rows.append(x["line"])
        if x["kind"] != "made":
            conflicts.append(x["line"])
    out += ["LOCKS, REJECTED SPANS AND NEVER-SHOWN MOMENTS (matched by gameplay time, whatever file they name)", ""]
    out += list(dict.fromkeys(rows)) or ["none in this span"]
    return idx, "\n".join(out) + "\n", list(dict.fromkeys(conflicts))


# --- The HUD areas ---

def hud_areas(idx):
    """(note, {"map", "stars", "top_left", "bottom_right": [x, y, w, h]}, extra) in 1920x1080 pixels, from the HUD profile
    the file's index was made with. extra: money and ammo boxes when the profile has them. With no profile or a no-HUD one
    the game's standard corners, and the note says so."""
    name = ((idx or {}).get("profile") or {}).get("name") if (idx or {}).get("segments") is not None else None
    path = HERE / "profiles" / f"{name}.json"
    prof = json.loads(path.read_text(encoding="utf-8")) if name and path.is_file() else None
    corners = {"map": [0, FRAME[1] - MAP_H, MAP_W, MAP_H], "top_left": [0, 0, CORNER_W, CORNER_H],
               "stars": [FRAME[0] - CORNER_W, 0, CORNER_W, CORNER_H],
               "bottom_right": [FRAME[0] - CORNER_W, FRAME[1] - CORNER_H, CORNER_W, CORNER_H]}
    if prof is None or str(name).endswith("_nohud"):
        why = ("the file has no index, so its HUD profile isn't known" if name is None else
               f"the index's profile is {name}: NO-HUD, the index couldn't place this file's HUD" if prof else
               f"the index's profile {name} isn't in profiles\\")
        return (f"{why}. So these are the standard corners: bottom left (minimap), top left, top right (stars or money), "
                "bottom right", corners, {})
    m, s = prof["minimap"], prof["stars"]
    if m.get("centre"):                        # GTA 6: the profile's box is the player arrow alone, the map is round it
        cx, cy = m["centre"]                   # measured: the map runs from x 32 to 2*cx - 32 and 0.72*cx above the arrow
        y = max(0, round(cy - 0.74 * cx - 75))                     # 75: the turn banner above it
        areas = {"map": [0, y, min(MAP_W, round(2 * cx + 10)), min(MAP_H, FRAME[1] - y)]}
        how = "round the profile's player arrow"
    else:                                      # GTA V: the box is the bars under the map
        x, y, w, _ = m["box"]
        areas = {"map": [max(0, x - 24), max(0, y - 220), min(MAP_W, w + 48), min(MAP_H, FRAME[1] - max(0, y - 220))]}
        how = "above the profile's bars"
    missing = []
    if s.get("on"):
        x, y, w, h = s["box"]
        areas["stars"] = [FRAME[0] - CORNER_W, 0, CORNER_W, max(CORNER_H, min(190, y + h + 75))]
    else:
        missing.append("wanted stars")
    extra = {k: list(prof[k]["box"]) for k in ("money", "ammo") if isinstance(prof.get(k), dict) and prof[k].get("box")}
    missing += [k for k in ("money", "ammo") if k not in extra]
    note = (f"HUD profile {name}: the minimap ({how})" + (", the star row with what is under and beside it" if s.get("on")
                                                          else "") + "".join(f", {k}" for k in extra))
    if missing:
        note += f". Not defined in this profile: {', '.join(missing)}"
        if "money" in missing and s.get("on") and prof.get("game") == "GTA 6":
            note += " (GTA 6 shows the money in the star corner, so it is in that zoom)"
    return note, areas, extra


# --- The pictures ---

def every(step):
    """ffmpeg's select for the first frame at or after each step from the span's start."""
    return f"select='eq(n\\,0)+gt(floor((t+0.0005)/{step:g})\\,floor((prev_t+0.0005)/{step:g}))'"


def stamped(size, x=6, y=6, before="", tenths=True):
    """ffmpeg's drawtext of the frame's own time in the file, m:ss.s (m:ss without tenths), from its timestamp (setpts has
    put the file's seconds in t), so a stamp can't say another time than the frame's."""
    part = lambda expr, width="": f"%{{eif\\:{expr}\\:d{width}}}"
    n = "floor(t*10+0.01)"
    text = (before + part(f"floor({n}/600)") + "\\:" + part(f"floor(mod({n},600)/10)", "\\:2")
            + ("." + part(f"mod({n},10)") if tenths else ""))
    return (f"drawtext=fontfile='{FONT}':fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.75:boxborderw=5:"
            f"x={x}:y={y}:text='{text}'")


def crop_lines(crop, size, w, h):
    """The box a Short shows, drawn on a w x h tile of a picture of that size."""
    x, y, cw, ch = crop
    sx, sy = w / size[0], h / size[1]
    return (f"drawbox=x={round(x * sx)}:y={round(y * sy)}:w={round(cw * sx)}:h={round(ch * sy)}:color={LINE}:t=2")


def numbered(folder, name):
    """The pages name_1.jpg, name_2.jpg ... ffmpeg wrote, as name.jpg, name_2.jpg ...: their names in order."""
    (folder / f"{name}_1.jpg").replace(folder / f"{name}.jpg")
    out, n = [f"{name}.jpg"], 2
    while (folder / f"{name}_{n}.jpg").is_file():
        out.append(f"{name}_{n}.jpg")
        n += 1
    return out


def count_frames(a, b, length, step):
    """How many frames a, a + step, ... there are before b and before the file's end."""
    return max(1, math.ceil((min(b, length) - a) / step - 1e-6))


def make_pictures(visual, a, b, out, areas, extra=None, ffmpeg=None):
    """sheet.jpg, edges.jpg and hud.jpg of a..b, the span decoded once (the edges' two seconds once more). Returns the
    file names, {"sheet": [...], "edges": [...], "hud": [...]}."""
    import explainer
    ffmpeg = ffmpeg or explainer.ffmpeg
    path, size, crop = visual["path"], visual["size"], visual["crop"]
    for old in [*out.glob("sheet*.jpg"), *out.glob("edges.jpg"), *out.glob("hud*.jpg")]:
        old.unlink()                                       # a pack made again: no page of the old one stays
    th = round(TILE_W * size[1] / size[0] / 2) * 2
    n = count_frames(a, b, visual["length"], SHEET_EVERY_S)
    per = round(SHEET_S / SHEET_EVERY_S)
    cols = 6 if n <= per / 2 else 8
    rows = math.ceil(min(n, per) / cols)
    tile = f"scale={TILE_W}:{th}:flags=area,setsar=1,{crop_lines(crop, size, TILE_W, th)}"
    back = f"setpts=PTS+{a:.3f}/TB"
    sheet = f"[s]{every(SHEET_EVERY_S)},{back},{tile},{stamped(26)},tile={cols}x{rows}:padding=4:margin=4[sheet]"
    # A row of hud.jpg: the minimap corner at the left, the top corners (and the bottom right one) over the subtitle band
    z, (bx, by, bw, bh) = HUD_ZOOM, safety.SUBTITLE_BAND
    band = [round(bx * FRAME[0]), round(by * FRAME[1]), round(bw * FRAME[0] / 2) * 2, round(bh * FRAME[1] / 2) * 2]
    left, top = MAP_W * z, MAP_H * z - band[3] * z
    cell_w, cell_h = left + 8 + band[2] * z, HUD_BAR + MAP_H * z
    boxes = [(areas["map"], 0, 0), (band, left + 8, top)]
    x = left + 8
    for key in ("top_left", "stars", "bottom_right"):
        if key in areas:
            boxes.append((areas[key], x, 0))
            x += areas[key][2] * z + 8
    for box in (extra or {}).values():
        boxes.append((box, x, 0))
        x += box[2] * z + 8
    parts = [f"[h]{every(HUD_EVERY_S)},{back},scale={FRAME[0]}:{FRAME[1]}:flags=bicubic,setsar=1,"
             f"split={len(boxes) + 1}[base]" + "".join(f"[c{i}]" for i in range(len(boxes))),
             f"[base]scale={cell_w}:{cell_h},drawbox=t=fill:color=0x202020[p0]"]
    for i, ((cx, cy, cw, ch), px, py) in enumerate(boxes):
        cut = min(ch, top // z - 4) if py == 0 and i > 1 else ch
        parts.append(f"[c{i}]crop={cw}:{cut}:{cx}:{cy},scale={cw * z}:{cut * z}:flags=lanczos[z{i}]")
        parts.append(f"[p{i}][z{i}]overlay={px}:{HUD_BAR + py}[p{i + 1}]")
    seconds = count_frames(a, b, visual["length"], HUD_EVERY_S)
    parts.append(f"[p{len(boxes)}]{stamped(44, 10, 8)},tile=1x{min(seconds, HUD_ROWS)}[hud]")
    # 5 ms short of b: the frame at b itself is not in the cut (edges.jpg shows it)
    ffmpeg(["-y", "-ss", f"{a:.3f}", "-t", f"{b - a - 0.005:.3f}", "-i", path, "-an", "-filter_complex",
            f"[0:v]split=2[s][h];{sheet};" + ";".join(parts), "-map", "[sheet]", "-fps_mode", "passthrough", "-q:v", "3",
            out / "sheet_%d.jpg", "-map", "[hud]", "-fps_mode", "passthrough", "-q:v", "3", out / "hud_%d.jpg"])
    # The edges: 11 frames each, so the first frame past a one-second strip is there too
    last = max(a, min(b, visual["length"]) - EDGE_S)
    strip = lambda i, at, word: (f"[{i}:v]{every(EDGE_EVERY_S)},setpts=PTS+{at:.3f}/TB,{tile},"
                                 f"{stamped(26, before=word + ' ')},tile=6x2:padding=4:margin=4[e{i}]")
    read = ["-t", f"{EDGE_S + 0.04:.3f}"]
    ffmpeg(["-y", "-ss", f"{a:.3f}", *read, "-i", path, "-ss", f"{last:.3f}", *read, "-i", path, "-an", "-filter_complex",
            f"{strip(0, a, 'start')};{strip(1, last, 'end')};[e0][e1]vstack=inputs=2[v]", "-map", "[v]", "-frames:v", "1",
            "-q:v", "3", out / "edges.jpg"])
    return {"sheet": numbered(out, "sheet"), "edges": ["edges.jpg"], "hud": numbered(out, "hud")}


# --- words.txt ---

def words_of(stem, path, a, b, root=ROOT, hear=None):
    """(words.txt's text, the swear words as [(t, word)], whether it was transcribed). hear(stem, a, b) -> meme_short.hear's
    list."""
    import explainer
    head = f"WORDS heard in {Path(path).name}, {span_text(a, b)}\n"
    if hear is None:
        import speech
        if not speech.available():
            return (head + "NOT TRANSCRIBED: faster-whisper isn't in this Python; run cut_pack.py with "
                           ".venv-tts\\Scripts\\python.exe\n", [], False)
        # No index is read for the file: it is the one in the folder it was found in
        hear = lambda s, x, y: meme_short.hear(s, x, y, lib=Path(root) / "no-library", folders=(Path(path).parent,))
    try:
        got = hear(stem, a, b)
    except (explainer.ScriptError, meme_short.MemeError) as e:
        return head + f"NOT TRANSCRIBED: the sound can't be read ({' '.join(str(e).split())[:200]})\n", [], False
    swears = [(w["t"], w["word"]) for w in got if w.get("swear")]
    out = [head + "By Whisper small.en: names and shouted or faint words are often misheard. The game's voices and the "
                  "radio are both in it.", "", "LINES"]
    lines = meme_marked.lines_of([(w["t"], w["end"], w["word"]) for w in got])
    out += [f"{stamp(x['from_s'])}-{stamp(x['to_s'])}  {x['text']}" for x in lines] or ["nothing heard"]
    out += ["", "WORDS"] + [f"{w['t']:8.2f}-{w['end']:.2f}  {w['word']}" + ("   <- SWEAR" if w.get("swear") else "")
                            for w in got]
    return "\n".join(out) + "\n", swears, True


# --- A pack ---

def pack_text(stem, path, a, b, place, note, names, conflicts, swears, heard, visual, hud_note, what="a 9:16 full-screen shot"):
    """pack.md."""
    x, y, w, h = visual["crop"]
    pages = lambda key: ", ".join(names[key])
    rows = [f"# Cut pack: {Path(path).name}, {span_text(a, b)}", "",
            f"- File: {path}", f"- Kind: {place['text']}", f"- Span: {span_text(a, b)}, {b - a:g} s, in this file's own seconds",
            f"- Note: {note or '-'}", "", "## Conflicts", ""]
    rows += [f"- {c}" for c in conflicts]
    if swears:
        rows.append("- SWEARING heard: " + ", ".join(f"{word!r} at {stamp(t)}" for t, word in swears))
    if not conflicts and not swears:
        rows.append("- none found (the index, the locks, the never-shown list" + (", the words)" if heard else ")"))
    if not heard:
        rows.append("- NOT TRANSCRIBED: the words weren't checked; see words.txt")
    rows += ["", "## Files", "",
             f"- {pages('sheet')}: a frame every {SHEET_EVERY_S:g} s, left to right, top to bottom. Each is stamped with its "
             f"time in the file. Only what is between the yellow lines is in the Short: {what}, x {x}-{x + w}, y {y}-{y + h} "
             f"of {visual['size'][0]}x{visual['size'][1]}, centred on {visual['focus']:g} of the width",
             f"- {pages('edges')}: 10 frames a second. Top two rows (\"start\"): the first second. Bottom two (\"end\"): the last "
             "second",
             f"- {pages('hud')}: zoomed {HUD_ZOOM}x, one row a second, its time above it: the minimap corner at the left, the subtitle band at the "
             f"bottom right, the top corner(s) above it. {hud_note}",
             "- words.txt: what is said, with times; swear words are marked SWEAR",
             "- labels.txt: the index's labels, the locks, the rejected spans and the never-shown moments here", "",
             "## Checklist", "",
             "One row for each thing the Short says or writes on screen. Over-claim: the frames don't show it, or show less.",
             "", f"`{CHECKLIST}`", "", "| line | seconds | what the frames show | OK / over-claim / unsure |",
             "|---|---|---|---|", "|  |  |  |  |", "|  |  |  |  |", "|  |  |  |  |", ""]
    return "\n".join(rows)


def build(path, a, b, out, note=None, focus=None, shape=None, root=ROOT, lib=None, hear=None, log=print, what=None):
    """One pack of a..b of a video file into the folder out. Returns {"out", "files", "conflicts", "swears", "seconds",
    "kind"}."""
    started = time.perf_counter()
    path, root, out = Path(path), Path(root), Path(out)
    held = index.off_limits(path)
    if held is not None:
        raise PackError(f"{path} is held out ({held}): never opened")
    visual = picture_of(path, focus, shape)
    a, b = float(a), float(b)
    if not (math.isfinite(a) and math.isfinite(b)) or a < 0 or b <= a:
        raise PackError(f"the span {a:g}-{b:g} s is not one: FROM is 0 or more and TO comes after it")
    if b > visual["length"] + 0.05:
        raise PackError(f"the span {span_text(a, b)} runs past the end of {path.name}, which is {visual['length']:.1f} s long")
    b = min(b, visual["length"])
    if b - a < 0.2:
        raise PackError(f"the span {a:g}-{b:g} s is under 0.2 s")
    place = place_of(path, root)
    idx, labels, conflicts = labels_of(path.stem, path, a, b, place, root, lib)
    hud_note, areas, extra = hud_areas(idx)
    out.mkdir(parents=True, exist_ok=True)
    names = make_pictures(visual, a, b, out, areas, extra)
    drawn = time.perf_counter()
    words, swears, heard = words_of(path.stem, path, a, b, root, hear)
    (out / "labels.txt").write_text(labels, encoding="utf-8")
    (out / "words.txt").write_text(words, encoding="utf-8")
    (out / "pack.md").write_text(pack_text(path.stem, path, a, b, place, note, names, conflicts, swears, heard, visual,
                                           hud_note, what or "a 9:16 full-screen shot"), encoding="utf-8")
    took = time.perf_counter() - started
    log(f"  {out}: {took:.0f} s (pictures and labels {drawn - started:.0f} s, words {time.perf_counter() - drawn:.0f} s)")
    for c in conflicts:
        log(f"    {c}")
    return {"out": out, "files": [*names["sheet"], *names["edges"], *names["hud"], "words.txt", "labels.txt", "pack.md"],
            "conflicts": conflicts, "swears": swears, "seconds": round(took, 1), "kind": place["kind"]}


def default_out(root=ROOT, today=None):
    return Path(root) / "review" / (today or date.today().isoformat()) / "cut-pack"


def pack_stem(stem, a, b, out=None, root=ROOT, today=None, **more):
    """A pack of a recording or saved clip by its name (build)."""
    stem, path = find_file(stem, root)
    folder = safe_out(out or default_out(root, today) / f"{stem}_{a:g}-{b:g}", root)
    return build(path, a, b, folder, root=root, **more)


# --- --script: a pack for each shot of an info Short ---

def shots_of(script_path, root=ROOT, timing=None, log=print):
    """What an info Short's script shows, line by line, as make_short.py would render it (check_script's resolved script:
    the opening payoff flash, the closing shot it adds, the pictures it picks), each shot with its exact seconds (the
    voice is made and measured: explainer.timing). [{"line", "say", "facts", "shots": [{"shot", "what", "path", "from_s",
    "to_s", "focus", "shape"}]}]; path None for a picture or a text card. Nothing is written. PackError when explainer.py
    can't read the script; its other problems (a fact, the title) are only printed."""
    import tempfile
    import explainer
    import facts as facts_file
    import picker
    import tag_media
    script = make_short.read_script(script_path)
    try:
        used = picker.recent_files(picker.load_used(Path(root) / "shorts" / picker.USED_LOG.name), "")
        result = make_short.check_script(script, facts_file.load_facts(), tag_media.load_tags(Path(root) / "rockstar"), used, allow_stale=True,
                                         root=root)
    except (facts_file.FactsError, tag_media.TagError, picker.PickError) as e:
        raise PackError(str(e)) from None
    for p in result["problems"]:
        log(f"  NOTE, make_short.py would stop on: {p}")
    with tempfile.TemporaryDirectory(prefix="cutpack_") as tmp:
        path = Path(tmp) / "script.json"
        path.write_text(json.dumps(result["resolved"], ensure_ascii=False), encoding="utf-8")
        try:
            parsed = explainer.load_script(path, Path(root))
            lengths = (timing or explainer.timing)(path, Path(root))["lines"]
        except explainer.ScriptError as e:
            raise PackError(f"explainer.py can't read {script_path}: {e}") from None
    out, before = [], None                           # before: the shot before this one, (path, where it stops)
    for n, (line, raw) in enumerate(zip(parsed["lines"], result["resolved"]["lines"])):
        shots = []
        for i, (visual, seconds) in enumerate(zip(line["visuals"], lengths[n])):
            kind = visual["kind"]
            parts = ([(side, visual[side]) for side in ("top", "bottom")] if kind == "compare" else
                     [("behind the text card", visual["bg"])] if kind in ("card", "snippet") and visual.get("bg") else
                     [("", visual)])
            for side, v in parts:
                what = v.get("beat") or visual.get("beat") or v.get("layout") or kind
                shot = {"shot": i + 1, "what": f"{what}{', ' + side if side else ''}", "source": v["source"], "path": None,
                        "seconds": round(seconds, 2)}
                if side.startswith("behind"):          # a blurred backdrop shows nothing a line could be checked on
                    shot["why"] = "only blurred behind a text card: no pack"
                    before = (v["path"], v["start"] + seconds) if v["kind"] == "video" else None
                elif v["kind"] == "video" and seconds > 0:
                    start = v["start"]
                    if visual.get("follows") and before and before[0] == v["path"]:    # as explainer.plan_videos
                        start = max(start, before[1])
                    shot.update(path=v["path"], from_s=round(start, 3), to_s=round(min(start + seconds, v["length"]), 3),
                                focus=(v["focus"], v["focus_y"]), shape=v.get("aspect"))
                    before = (v["path"], start + seconds)
                else:
                    before = None
                shots.append(shot)
        facts = script["lines"][n].get("facts") if isinstance(script["lines"][n], dict) else None
        out.append({"line": n + 1, "say": line["say"], "facts": facts or [], "shots": shots})
    return out


def is_footage(path, root=ROOT):
    """The owner's own footage: anything but Rockstar's media (as make_short.gameplay_files)."""
    import picker
    return not inside(path, Path(root) / picker.MEDIA_PREFIX.strip("/"))


def lines_text(script_path, lines):
    """lines.md: each line's words with its shots, their packs and an empty checklist row."""
    rows = [f"# Lines of {Path(script_path).name}", "",
            "Read each line against its shots' packs (open each pack.md first). Then fill in the last column of its row.", "",
            f"`{CHECKLIST}`", ""]
    for x in lines:
        rows += [f"## Line {x['line']}", "", f"> {x['say']}", "",
                 f"Facts: {', '.join(x['facts']) or 'none listed'}", ""]
        for s in x["shots"]:
            head = f"- Shot {s['shot']} ({s['what']}), {s['seconds']:.1f} s on screen: "
            if s.get("pack"):
                rows.append(head + f"{Path(s['path']).name} {span_text(s['from_s'], s['to_s'])}, pack "
                                   f"[{s['pack']}]({s['pack'].replace(' ', '%20')}/pack.md)"
                            + "".join(f"\n  - {c}" for c in s.get("conflicts") or []))
            else:
                rows.append(head + f"{s['source']} ({s.get('why') or 'no footage: no pack'})")
        rows += ["", "| line | seconds | what the frames show | OK / over-claim / unsure |", "|---|---|---|---|",
                 f"| {x['line']} |  |  |  |", ""]
    return "\n".join(rows)


def pack_script(script_path, out=None, root=ROOT, today=None, timing=None, log=print, **more):
    """A pack for each shot of the owner's footage in a script, and lines.md. A shot of the same seconds and crop as an
    earlier one (the opening flash and its payoff) uses that one's pack. Returns {"out", "lines"}."""
    script_path = Path(script_path)
    out = safe_out(out or default_out(root, today) / script_path.stem, root, mark="lines.md")
    lines = shots_of(script_path, root, timing, log)
    made = {}
    for x in lines:
        for s in x["shots"]:
            if s["path"] is None:
                s.setdefault("why", "never on screen: its line is too short" if s["seconds"] <= 0 else None)
                continue
            if not is_footage(s["path"], root):
                s["why"] = "Rockstar's media: no pack"
                continue
            if s["to_s"] - s["from_s"] < 0.2:
                s["why"] = f"{s['to_s'] - s['from_s']:.2f} s on screen: too short for a pack"
                continue
            key = (str(s["path"]), round(s["from_s"], 1), round(s["to_s"], 1), s["focus"], s["shape"])
            if key not in made:
                name = (f"line{x['line']}-shot{s['shot']}{'-bottom' if s['what'].endswith('bottom') else ''}_"
                        f"{Path(s['path']).stem}_{s['from_s']:.1f}-{s['to_s']:.1f}")
                what = (f"a {s['shape'][0]}:{s['shape'][1]} card" if s["shape"] else "a 9:16 full-screen shot")
                got = build(s["path"], s["from_s"], s["to_s"], safe_out(out / name, root), focus=s["focus"],
                            shape=s["shape"], note=f"{script_path.name}, line {x['line']}, shot {s['shot']}: {x['say']}",
                            root=root, log=log, what=what, **more)
                made[key] = (name, got["conflicts"] + [f"SWEARING heard: {w!r} at {stamp(t)}" for t, w in got["swears"]])
            s["pack"], s["conflicts"] = made[key]
    out.mkdir(parents=True, exist_ok=True)
    (out / "lines.md").write_text(lines_text(script_path, lines), encoding="utf-8")
    return {"out": out, "lines": lines, "packs": len(made)}


def seconds_arg(text):
    got = make_short.seconds_at(text)
    if got is None:
        raise argparse.ArgumentTypeError(f"{text!r} is not a time: seconds (19.5) or m:ss.s (0:19.5)")
    return got


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="One folder with everything needed to check a cut: frames, HUD, words, labels.")
    ap.add_argument("stem", nargs="?", help="a recording in C:\\AI\\gta\\input or a saved clip in C:\\AI\\gta\\marked")
    ap.add_argument("from_s", nargs="?", type=seconds_arg, metavar="FROM", help="seconds of that file, 19.5 or 0:19.5")
    ap.add_argument("to_s", nargs="?", type=seconds_arg, metavar="TO")
    ap.add_argument("--note", help="what the cut is for; written in pack.md")
    ap.add_argument("--focus", type=float, help="where the subject is across the frame, 0-1, as a script's focus (default "
                                                "0.5, the middle)")
    ap.add_argument("--script", type=Path, help="an info Short's script.json: a pack for each of its shots, and lines.md")
    ap.add_argument("--out", help="the pack's folder (default C:\\AI\\gta\\review\\<today>\\cut-pack\\<STEM>_<FROM>-<TO>)")
    args = ap.parse_args(argv)
    if args.script and (args.stem or args.note or args.focus is not None):
        ap.error("--script takes its shots, seconds and focus from the script: give only --out with it")
    if not args.script and args.to_s is None:
        ap.error("give STEM FROM TO (or --script script.json)")
    if args.focus is not None and not 0 <= args.focus <= 1:
        ap.error("--focus is 0 (left edge) to 1 (right edge)")
    fastff.use()
    try:
        if args.script:
            make_short.read_script(args.script)        # a script that can't be read stops before the lock is taken
            t = time.perf_counter()
            with heavy.job(f"cut_pack.py --script {args.script.name}"):
                got = pack_script(args.script, args.out)
            print(f"Lines: {got['out'] / 'lines.md'} ({got['packs']} packs, {time.perf_counter() - t:.0f} s)")
            return 0
        stem, _ = find_file(args.stem)
        with heavy.job(f"cut_pack.py {stem}"):
            got = pack_stem(stem, args.from_s, args.to_s, args.out, note=args.note, focus=args.focus)
            print(f"Pack: {got['out'] / 'pack.md'} ({got['seconds']:.0f} s)")
    except heavy.Busy as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 3
    except (PackError, index.StateError, make_short.ShortError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
