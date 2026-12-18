"""Series tags (Dec 17, Part C of the build day): which series each moment of the content bank could make, and why.

  .venv\\Scripts\\python.exe bank.py tags                 read the bank and the index, write bank\\series_tags.json
  .venv\\Scripts\\python.exe bank.py tags --screens DIR   ...and the PS5 screenshots in DIR (default: the stick's
                                                         PS5\\CREATE\\Screenshots, and C:\\AI\\gta\\screenshots if it is there)

It READS content_bank.json, each recording's index (library\\<stem>\\index.json) and the sheets the index saved there
(library\\<stem>\\frames\\*.jpg: how bright each moment is), and the screenshots' names; it WRITES one new file,
bank\\series_tags.json, whole or not at all. It indexes nothing, asks no model, and changes no record: the bank, the index,
the locks and the owner's marks stay as they are. A moment can be a candidate for several series, or for none.

The rules (code, no model), each tag with the reasons that made it:
  tests    on the bank's "proof" shelf, or it answers a shot-list question, or a result shows on screen (a crash, an
           explosion, a jump, the stars going up or all going, with a payoff of 2/3 or more), or its lines say it tests
  mystery  dark (the sheets' mean brightness under NIGHT_LUMA: night, or a dark place) with a find or someone reacting; or
           its lines name a mystery's things (a cornfield, an abandoned place, a fireball, an alien ...)
  cars     its lines name a car worth showing (a sports car, a supercar, a dealership, an auction ...) or a car walked round
  npc      someone reacts (the bank's "reaction" kind), or its lines say so; subtitles on screen add a reason to those
  meme     an impact (crash, fall, jump, explosion) with a payoff of 2/3 or more, on the action shelf or as its main event
A moment holding one of the owner's PS5 screenshots says so ("marks"): the owner liked those seconds.

Dark is not black (Dec 17): a sheet whose picture is dark but has detail in it (DETAIL: the spread of its brightness) is real
gameplay at night; only one that is dark AND flat is "black" (a loading screen or a fade). series_tags.json says which for
each moment (brightness, detail, dark, black).

Standard library only (ffmpeg decodes the sheets, small and gray).
"""
import json
import math
import os
import re
import string
import subprocess
import time
from datetime import datetime
from pathlib import Path

import index

SERIES = ("tests", "mystery", "cars", "npc", "meme")
OUT_NAME = "series_tags.json"
VERSION = 1
SMALL = (64, 36)                          # each sheet is read at this size, gray: enough for how bright and how flat
NIGHT_LUMA = 40.0                         # a moment's sheets darker than this on average (0-255): night, or a dark place.
                                          # Dec 17, on the real bank: the night file's moments 18-36, dusk 35-40; at 60, 607 of
                                          # 1705 moments were "dark"
BLACK_LUMA, DETAIL = 24.0, 6.0            # a sheet darker than BLACK_LUMA AND flatter than DETAIL (the spread, 0-255) is black
IMPACT = ("crash", "explosion", "stunt", "fall")
RESULT = IMPACT + ("star rise", "stars lost")
WORDS = {
    "tests": r"tests?|testing|tried|tries|trying|experiment\w*|to see if|checks? if",
    "mystery": (r"corn ?fields?|abandoned|eerie|creepy|strange|mysterious|ghost\w*|scarecrow|ritual|cult|cave|bunker|"
                r"graveyard|cemetery|ufo|alien\w*|spacecraft|fireball|wreckage|glowing|whisper\w*|lights? in the sky"),
                                          # not "at night", "fog", "tunnel": the index writes them of plain drives (Dec 17)
    "cars": (r"super ?car|hyper ?car|classic car|muscle car|luxury car|exotic|rare car|dealership|showroom|"
             r"auction|car meet|convertible|lowrider|limo\w*|vintage car|custom car|race car|car show"),   # not "sports car": the index
                                          # writes it of nearly every drive (576 moments on Dec 17)
    "npc": (r"npcs?|pedestrians?|bystanders?|civilians?|locals? react\w*|reacts?|reacting|reaction|yells?|yelling|shouts?|"
            r"shouting|argues?|arguing|insults?|complains?|screams?|panics?|confronts?|curses?"),
}
WALK_ROUND = re.compile(r"\b(inspects?|inspecting|examines?|examining|circles?|walks? (a)?round)\b[^.]*\bcars?\b|"
                        r"\bcars?\b[^.]*\b(walk\w* (a)?round|inspect\w*|examin\w*)\b", re.IGNORECASE)
PATTERNS = {k: re.compile(r"\b(?:" + v + r")\b", re.IGNORECASE) for k, v in WORDS.items()}
RULES = {
    "tests": "the proof shelf, a shot-list question, a result on screen (impact or stars, payoff 2/3+), or words of a test",
    "mystery": f"dark (sheets under {NIGHT_LUMA:g} of 255 on average, with detail: not black) with a find or someone "
               "reacting, or a mystery's words",
    "cars": "words of a car worth showing, or a car walked round",
    "npc": "the bank's reaction kind or words of people reacting (and then subtitles on screen, as one more reason)",
    "meme": "an impact (crash, fall, jump, explosion) with a payoff of 2/3 or more",
}


class TagError(Exception):
    """What stops bank.py tags before it writes anything."""


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


# --- How bright each sheet is ---

BATCH = 300                               # sheets a ffmpeg run reads (concat of stills)


def look(raw):
    """(mean, spread) of gray bytes."""
    mean = sum(raw) / len(raw)
    return round(mean, 1), round(math.sqrt(sum((b - mean) ** 2 for b in raw) / len(raw)), 1)


def sheet_looks(paths, size=SMALL):
    """{path: (mean, spread)} of each sheet's gray picture at size, 0-255: a ffmpeg run reads BATCH of them (the concat
    demuxer, one frame each); a batch that comes back short is read one sheet at a time. A sheet ffmpeg can't read is left
    out. The list file is in the temp folder."""
    import tempfile
    out, (w, h) = {}, size
    paths = [Path(p) for p in paths]
    for k in range(0, len(paths), BATCH):
        part = paths[k:k + BATCH]
        with tempfile.TemporaryDirectory(prefix="tags_") as tmp:
            listing = Path(tmp) / "sheets.txt"
            listing.write_text("ffconcat version 1.0\n" + "".join(
                "file '" + str(p).replace("\\", "/").replace("'", "'\\''") + "'\nduration 1\n" for p in part), encoding="utf-8")
            try:
                raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-vf",
                                      f"scale={w}:{h}:flags=area,format=gray", "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                                     capture_output=True, timeout=600).stdout
            except (OSError, subprocess.SubprocessError):
                raw = b""
        if len(raw) == len(part) * w * h:
            out.update({str(p): look(raw[i * w * h:(i + 1) * w * h]) for i, p in enumerate(part)})
            continue
        for p in part:                    # one at a time
            try:
                one = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vf", f"scale={w}:{h}:flags=area,format=gray",
                                      "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            if len(one) == w * h:
                out[str(p)] = look(one)
    return out


def sheet_files(lib, stem):
    """{second: path} of a recording's saved sheets (frames\\f_<ms>.jpg: index.frame_name)."""
    folder = Path(lib) / stem / "frames"
    found = {}
    for p in folder.glob("f_*.jpg") if folder.is_dir() else []:
        m = re.fullmatch(r"f_(\d{9})", p.stem)
        if m:
            found[int(m.group(1)) / 1000] = p
    return found


def light_of(looks):
    """A moment's light from its sheets' (mean, spread): {"brightness", "detail", "dark", "black"}, or None with no sheet.
    dark: under NIGHT_LUMA; black: every sheet darker than BLACK_LUMA and flatter than DETAIL (nothing to see)."""
    if not looks:
        return None
    mean = sum(m for m, _ in looks) / len(looks)
    spread = sum(s for _, s in looks) / len(looks)
    return {"brightness": round(mean, 1), "detail": round(spread, 1), "dark": mean < NIGHT_LUMA,
            "black": all(m < BLACK_LUMA and s < DETAIL for m, s in looks)}


# --- The PS5's screenshots ---

def stick_screens():
    """The folders a PS5 stick keeps GTA screenshots in (PS5\\CREATE\\Screenshots\\<game> on any drive), and
    C:\\AI\\gta\\screenshots when it is there."""
    out = []
    for letter in string.ascii_uppercase:
        base = Path(f"{letter}:\\PS5\\CREATE\\Screenshots")
        try:
            if base.is_dir():
                out += [p for p in base.iterdir() if p.is_dir() and "Grand Theft Auto VI" in p.name]
        except OSError:
            continue
    own = Path(r"C:\AI\gta\screenshots")
    return out + ([own] if own.is_dir() else [])


def screenshots(folders, files):
    """[{"file", "stamp", "in", "second", "why"}] for each screenshot (.jpg/.png with a PS5 time in its name) in folders:
    the video of files ([(stem, end time, length s)], a PS5 name's time is when the file ENDED) whose seconds hold its time,
    and the second in it; "in" None, and why, when none does."""
    out = []
    for folder in folders:
        for p in sorted(Path(folder).iterdir()) if Path(folder).is_dir() else []:
            m = re.search(r"_(\d{14})$", p.stem)
            if p.suffix.lower() not in (".jpg", ".jpeg", ".png") or not m:
                continue
            at = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
            hits = [(stem, (at - end).total_seconds() + length) for stem, end, length in files
                    if 0 <= (at - end).total_seconds() + length <= length]
            row = {"file": str(p), "stamp": at.isoformat(), "in": None, "second": None, "why": None}
            if hits:
                stem, second = min(hits, key=lambda h: h[1])
                row.update({"in": stem, "second": round(second, 1)})
            else:
                row["why"] = "no recording or saved clip of the bank holds that time (made while not recording)"
            out.append(row)
    return out


# --- The tags ---

def lines_of(moment, idx):
    """Every line the bank and the index wrote about a moment's seconds: its label, its events, and the index's sheets and
    segments there."""
    a, b = float(moment["start_s"]), float(moment["end_s"])
    label = moment.get("label") or {}
    out = [label.get(k) for k in ("text", "line", "note")] + [e.get("text") for e in moment.get("events") or []]
    every = float((idx or {}).get("every") or 6.0)
    out += [s.get("notable") for s in (idx or {}).get("sheets") or [] if a - every < float(s.get("t", -99)) < b]
    out += [n.get("text") for s in (idx or {}).get("segments") or [] if s["start_s"] < b and a < s["end_s"]
            for n in s.get("notable") or []]
    return list(dict.fromkeys(str(x) for x in out if x))


def quote(pattern, lines):
    """The first line a pattern matches, as a reason's quote, or None."""
    for line in lines:
        m = pattern.search(line)
        if m:
            return f"{m.group(0)!r} in {line!r}"
    return None


def tags_of(moment, lines, light):
    """{series: [reasons]} for one moment."""
    kinds, shelf = set(moment.get("kinds") or []), moment.get("shelf")
    payoff = (moment.get("payoff") or {})
    tier = payoff.get("tier") or 0
    out = {s: [] for s in SERIES}
    if shelf == "proof":
        out["tests"].append(f"on the bank's proof shelf ({moment.get('category')})")
    out["tests"] += [f"answers the shot-list question {q.get('question')!r}" for q in moment.get("questions") or []
                     if q.get("kind") == "experiment"]
    if kinds & set(RESULT) and tier >= 2:
        out["tests"].append(f"a result on screen: {', '.join(sorted(kinds & set(RESULT)))} (payoff {tier}/3: {payoff.get('why')})")
    for name in ("tests", "mystery", "cars", "npc"):
        said = quote(PATTERNS[name], lines)
        if said:
            out[name].append(f"the index says {said}")
    found = kinds & {"discovery", "reaction"}
    if light and light["dark"] and not light["black"] and found:     # dark and calm alone was 296 moments (Dec 17)
        out["mystery"].append(f"dark with detail (brightness {light['brightness']:g}, detail {light['detail']:g} of 255) and "
                              f"{' and '.join('a find' if k == 'discovery' else 'someone reacts' for k in sorted(found))}")
    walked = quote(WALK_ROUND, lines)
    if walked:
        out["cars"].append(f"a car walked round: {walked}")
    if "reaction" in kinds:
        out["npc"].append("someone reacts (the bank's reaction kind)")
    if moment.get("subtitles") and out["npc"]:        # alone it is every story dialogue (814 moments on Dec 17)
        out["npc"].append("people talk: subtitles on screen")
    impact = kinds & set(IMPACT)
    if impact and tier >= 2 and (shelf == "action" or moment.get("main") in IMPACT):
        out["meme"].append(f"an impact: {', '.join(sorted(impact))} (payoff {tier}/3: {payoff.get('why')})")
    return {k: v for k, v in out.items() if v}


def build(bank_dir, lib, screen_folders=(), log=print):
    """series_tags.json's content (nothing is written here)."""
    bank = index.read_record(Path(bank_dir) / "content_bank.json", "moments")
    if not isinstance(bank, dict) or not isinstance(bank.get("moments"), list):
        raise TagError(f"{Path(bank_dir) / 'content_bank.json'} has no moments: run bank.py build first")
    indexes, sheets, looks = {}, {}, {}
    for stem in dict.fromkeys(m["video"] for m in bank["moments"]):
        path = Path(lib) / stem / "index.json"
        indexes[stem] = index.read_json(path) if path.is_file() else None
        sheets[stem] = sheet_files(lib, stem)
    started = time.perf_counter()
    of = {}
    for m in bank["moments"]:
        stem, a, b = m["video"], float(m["start_s"]), float(m["end_s"])
        times = sorted(sheets[stem])
        of[m["id"]] = [sheets[stem][t] for t in times if a - 0.01 <= t < b] or [sheets[stem][t] for t in times if t <= a][-1:]
    looks = sheet_looks(dict.fromkeys(p for mine in of.values() for p in mine))
    moments = []
    for m in bank["moments"]:
        stem, a, b = m["video"], float(m["start_s"]), float(m["end_s"])
        mine = of[m["id"]]
        light = light_of([looks[str(p)] for p in mine if str(p) in looks])
        lines = lines_of(m, indexes[stem])
        moments.append({"id": m["id"], "video": stem, "start_s": a, "end_s": b, "status": m.get("status"),
                        "label": (m.get("label") or {}).get("text"), "light": light, "series": tags_of(m, lines, light),
                        "marks": []})
    log(f"  {len(moments)} moments, {len(looks)} sheets looked at, {time.perf_counter() - started:.0f} s")
    files = []
    for r in bank.get("recordings") or []:
        m = re.search(r"_(\d{14})$", str(r.get("stem")))
        if m and r.get("duration_s"):
            files.append((r["stem"], datetime.strptime(m.group(1), "%Y%m%d%H%M%S"), float(r["duration_s"])))
    shots = screenshots(screen_folders, files)
    for s in shots:
        for m in moments:
            if s["in"] == m["video"] and m["start_s"] <= s["second"] <= m["end_s"]:
                m["marks"].append(f"your screenshot at {clock(s['second'])} ({Path(s['file']).name})")
    counts = {s: sum(1 for m in moments if s in m["series"]) for s in SERIES}
    return {"version": VERSION, "made": datetime.now().isoformat(timespec="seconds"),
            "from": {"bank": str(Path(bank_dir) / "content_bank.json"), "bank_built": bank.get("built"), "moments": len(moments),
                     "library": str(lib)},
            "rules": RULES, "light": {"night_luma": NIGHT_LUMA, "black_luma": BLACK_LUMA, "detail": DETAIL},
            "counts": counts, "screenshots": shots, "moments": moments}


def command(bank_dir, lib, screens=None, log=print):
    """bank.py tags: writes bank_dir\\series_tags.json; returns its content."""
    folders = [Path(x) for x in screens] if screens else stick_screens()
    data = build(bank_dir, lib, folders, log)
    index.write_text(Path(bank_dir) / OUT_NAME, json.dumps(data, indent=1, ensure_ascii=False))
    log(f"  Wrote {Path(bank_dir) / OUT_NAME}: " + ", ".join(f"{k} {v}" for k, v in data["counts"].items())
        + f"; {len(data['screenshots'])} screenshot(s), "
        + f"{sum(1 for s in data['screenshots'] if s['in'])} placed in a recording")
    return data


def read(bank_dir):
    """series_tags.json, or None when bank.py tags hasn't run."""
    path = Path(bank_dir) / OUT_NAME
    return index.read_json(path) if path.is_file() else None
