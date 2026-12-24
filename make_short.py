"""Turn one script into a finished, checked explainer Short.

  .venv-tts\\Scripts\\python.exe make_short.py script.json            check, pick pictures, render, write the files
  .venv-tts\\Scripts\\python.exe make_short.py script.json --check    only check and show the picks; render nothing.
                                                                        It runs nothing heavy, so it works during a
                                                                        render or a bank build too (Dec 15)
  .venv-tts\\Scripts\\python.exe make_short.py script.json --allow-stale    render even with a fact that needs re-checking

The script is an explainer.py script with a few more settings:

  "title"        the upload title: 32-46 characters, 1-2 words in ALL CAPS, no hashtags
  "description"  the upload description, without hashtags
  "hashtags"     3 to 5 of them, such as ["#GTA6", "#GTAVI", "#Shorts"]
  "topic", "topic_score": {"score": 1-5, "why": "..."}   how much the topic matters to every player (under 3 warns)
  each line:  "facts": ["release-date"]   the facts.json IDs that line states, or [] for none
  each shot:  "query": "swamp airboat", "region": "Grassrivers"   instead of "file" (see picker.py)
  "series"       "tests", "mystery", "cars" or "npc": series.json's settings for that kind of Short, where the script
                 doesn't give its own (Dec 16, series.py, docs/series.md)
  "approved"     [{"file": "input/....webm", "from_s": 148, "to_s": 161, "why": "my crash in the crash cam"}]: seconds of
                 your recording you watched whose index label "cutscene" or "phone" is wrong. Inside them only, those two
                 labels, and the safety question's phone and cutscene answers (Dec 1 b), are let through as flags; a menu,
                 map or loading screen never is, and every other check still runs (Dec 1). With "map": true in it as well
                 (Dec 16) the game's full-screen map is let through there too, where the index's own line calls it a map

What it does, in order, stopping at the first step that finds a problem:
  1. checks the title, description, hashtags and word count, and every line's facts against facts.json (facts.py);
     a fact that can change from day to day ("time_sensitive") and was checked more than 3 days ago stops it here,
     with a list of those facts, unless --allow-stale is given (the owner's choice, never Claude's);
  2. picks a picture for every shot that asks for one (picker.py);
  3. renders with explainer.py and runs its pacing check;
  4. writes to C:\\AI\\gta\\shorts\\<date>-<slug>\\:
       short.mp4    the Short
       script.json  the script as you gave it (script_resolved.json is what was rendered, every query now a file)
       upload.txt   the title and the description with its hashtags
       claims.txt   every line with its fact IDs, their status and their sources
       picks.jpg    each shot's words next to the picture chosen for it, and how long it is on screen
       pacing.txt   the pacing check
The Short is READY when its length is 18-60 s (18-39 until Dec 6, 25-39 until Dec 1, 34-39 until Nov 28), the pacing check has no warning and every picture
on picks.jpg gets on screen. Otherwise the files are still written, the last line says NOT READY and why, and the exit code is 1.
Nothing is ever uploaded.

--check (Dec 15) also says what would be NOT READY and needs no video: footage that is posted, rejected or never shown, the
index's cutscene, menu, phone and loading labels your "approved" list doesn't cover (gameplay_checks, as a render runs it),
each shot's seconds estimated from its line's words; and the Short's estimated length against 18-60 s. Then its last line is
NOT READY and the exit code 1. For a script with a "series" or another setting of Dec 16 (or with --opening) it also prints
what the first 1.5 s show, which stops nothing. What needs the render stays with it: the pacing, the safety question and Whisper.

Needs .venv-tts (it renders with explainer.py); the checks themselves are standard library only.
"""

import argparse
import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from datetime import date
from pathlib import Path

import facts as facts_file
import fastff
import picker
import preview
import stops
import series
import tag_media

GTA_ROOT = Path(r"C:\AI\gta")
SHORTS_DIR = GTA_ROOT / "shorts"
TITLE_CHARS = (32, 46)
CAPS_WORDS = (1, 2)
# Words that are always written in capitals and so are not emphasis.
ACRONYMS = {"GTA", "VI", "PS", "PC", "GB", "TB", "AM", "PM", "TV", "UK", "US", "USA", "NPC", "AI", "DLC", "RP", "HUD",
            "FPS", "XP", "ESRB", "PEGI", "GMT", "HDR", "SSD", "ID", "OK"}
HASHTAGS = (3, 5)
HASH_MARKS = ("#", "＃", "﹟")   # #, full-width ＃ and small ﹟: none of them ever goes in a title
WORDS_TARGET = (55, 200)                  # outside it warns; since Dec 6 the same as WORDS_LIMIT (the owner: no warning
                                          # on word count alone; it was 95-105, what fills 34-39 s)
WORDS_LIMIT = (55, 200)                   # outside it nothing renders (Dec 6, the owner: from 115, for 18-60 s Shorts;
                                          # Dec 1: from 85). Since Dec 22 the game's captioned words count too (game_words)
SPEAKER_RE = re.compile(r"^\s*[A-Z][A-Z .'-]*:\s*")      # "COP: " in front of what a caption quotes
OWN_KEYS = ("topic", "topic_score", "description", "hashtags", "payoff_flash_s",
            "closing_s", "approved",      # settings explainer.py doesn't know
            "series", "part", "length_s", "closing_line",             # ...and the series's (series.py, Dec 16)
            "line_payoff_full",                                        # (Dec 17 b)
            "one_story",                                               # (Dec 18)
            "open_on",                                                 # (Dec 19)
            "stop_override")                                           # stops.py's (Dec 22)
MIN_TOPIC_SCORE = 3
# Payoff first (Nov 30; the owner's rule after Gemini's review of Nov 29: open on the action). A beat marked "payoff": true
# is the shot that shows the result the Short promises (the "+11%" notice, the stars gone); "payoff_at" is when in the
# footage the result is on screen, if later than the beat's "at". The Short opens at 0:00 on PAYOFF_FLASH_S of it, with
# the hook line spoken over it, then line 1's own shots and the how-to beats in order; the full payoff stays where the
# script has it, near the end. No loop ending: it would repeat the payoff's lead-in straight after the full payoff, with
# the flash straight after that on the loop. So the loop must run from a closing shot into the flash, never from the
# payoff into the payoff: when the script ends on the payoff, the tool adds that closing shot itself (D2, the owner, Nov
# 30; before, the script had to): CLOSING_S of the same recording right after the payoff, after the flash's seconds too.
PAYOFF_FLASH_S, PAYOFF_FLASH_RANGE = 2.0, (1.5, 2.5)
CLOSING_S, CLOSING_RANGE = 1.5, (1.0, 2.0)
HOOK_VOICE_BY_S = 0.3                     # the hook's first word, at the latest, in a payoff-first Short
BEAT_OWN_KEYS = ("payoff", "payoff_at", "payoff_focus")   # make_short.py's own beat settings, out before explainer.py
NO_PAYOFF = ("NO PAYOFF BEAT: no shot is marked \"payoff\": true, so nothing checks that the result the Short promises is on "
             "screen for 1 s or more. Mark the shot that shows the result (and add \"open_on\": \"payoff\" to open on it)")
# Dec 19 (the owner's numbers: the three Shorts that kept the most viewers, 72-83 %, open on one unbroken 3 s shot from behind a
# moving car, before the result, with no payoff flash; with the flash 51-60 %): a marked payoff no longer opens the Short by
# itself. open_on (a script's or its series's, series.py) is "line1", the default: the Short opens on line 1's own shot and the
# payoff plays where the script has it (its 1 s on screen still checked, Dec 1); or "payoff": the flash at 0:00, as before.
OPEN_ON = ("line1", "payoff")             # series.OPEN_ON
OPENS_ON_LINE1 = ("the Short opens on line 1's own shot (open_on \"line1\", the default since Dec 19); the payoff, {where}, "
                  "plays where the script has it, and none of it is shown at 0:00 (\"open_on\": \"payoff\" opens on 2 s of it)")
# ...and --check and every render WARN (never NOT READY) when the first picture cuts before OPENING_UNBROKEN_S. Shots of one file
# whose seconds join (to JOIN_S) and that look the same (full screen, or the same card) are one picture.
OPENING_UNBROKEN_S, JOIN_S, ONE_FRAME_S = 3.0, 0.1, 1 / 30
FONT = "C\\:/Windows/Fonts/arial.ttf"     # escaped for an ffmpeg filter
ROW_W, ROW_H, THUMB_W, THUMB_H = 1500, 300, 330, 280


class ShortError(Exception):
    """The script can't be made into a Short as it is. The text lists every problem."""


# --- The checks that need no picture and no render ---

def title_problems(title):
    """What is wrong with an upload title, as a list. The rules come from a top GTA 6 Shorts channel."""
    if not isinstance(title, str) or not title.strip():
        return ["title is missing"]
    title = title.strip()
    problems = []
    if not TITLE_CHARS[0] <= len(title) <= TITLE_CHARS[1]:
        problems.append(f"title is {len(title)} characters; it must be {TITLE_CHARS[0]}-{TITLE_CHARS[1]}: {title!r}")
    if any(c in title for c in HASH_MARKS):
        problems.append("title has a hashtag; hashtags go in \"hashtags\"")
    words = re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", title)
    caps = [w for w in words if sum(c.isalpha() for c in w) >= 2 and w.upper() == w and w.strip("-'") not in ACRONYMS]
    if not CAPS_WORDS[0] <= len(caps) <= CAPS_WORDS[1]:
        problems.append(f"title has {len(caps)} word(s) in ALL CAPS ({', '.join(caps) or 'none'}); it must be "
                        f"{CAPS_WORDS[0]}-{CAPS_WORDS[1]} (names like GTA and PS5 don't count)")
    return problems


def upload_problems(script):
    """What is wrong with the description, the hashtags and the topic score."""
    problems = []
    description = script.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append("description is missing: one or two plain sentences for the upload")
    elif "#" in description:
        problems.append("description has a hashtag in it; put hashtags in \"hashtags\"")
    tags = script.get("hashtags")
    if (not isinstance(tags, list) or not HASHTAGS[0] <= len(tags) <= HASHTAGS[1]
            or not all(isinstance(t, str) and re.fullmatch(r"#[A-Za-z0-9_]+", t) for t in tags)
            or len({t.lower() for t in tags}) != len(tags)):
        problems.append(f"hashtags must be {HASHTAGS[0]}-{HASHTAGS[1]} different tags such as "
                        "[\"#GTA6\", \"#GTAVI\", \"#Shorts\"]")
    score = script.get("topic_score")
    if score is not None:
        good = (isinstance(score, dict) and isinstance(score.get("score"), int) and not isinstance(score["score"], bool)
                and 1 <= score["score"] <= 5 and isinstance(score.get("why"), str) and score["why"].strip())
        if not good:
            problems.append("topic_score is {\"score\": 1-5, \"why\": \"one line\"}")
    return problems


def spoken_words(script):
    """How many words the voice says, counted as explainer.py counts them."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    return sum(1 for line in lines if isinstance(line, dict) and isinstance(line.get("say"), str)
               for token in line["say"].split() if any(c.isalnum() for c in token))


def game_words(script):
    """How many words the game says in the captions of the Short's game-audio shots (Dec 22, the owner): they count towards
    WORDS_LIMIT with the voice's own. A speaker's name in capitals before a colon ("COP:") is no spoken word."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    said = [SPEAKER_RE.sub("", b["caption"].replace("*", "")) for line in lines for b in beats_of(line)
            if isinstance(b, dict) and b.get("audio") == "game" and isinstance(b.get("caption"), str)]
    return sum(1 for caption in said for token in caption.replace("|", " ").split() if any(c.isalnum() for c in token))


def game_audio_s(script):
    """How many seconds of the Short are game-audio shots ("audio": "game", Dec 16): its voice is silent for that long."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    return float(sum(b["seconds"] for line in lines for b in beats_of(line) if isinstance(b, dict) and b.get("audio") == "game"
                     and isinstance(b.get("seconds"), (int, float)) and not isinstance(b["seconds"], bool)))


def beats_of(line):
    raws = line.get("beats", line.get("visuals")) if isinstance(line, dict) else None
    return raws if isinstance(raws, list) else []


# --- Named HUD regions and line_payoff_full (Dec 17 b, Part B: payoffs people can see on a phone) ---

HUD_REGIONS = Path(__file__).resolve().parent / "hud_regions.json"
REGION_ZOOM_MAX = 3.0                     # explainer.LOCK_DEEP_MAX: a named region is zoomed to as deep as a lock-on may go
BIG_MINIMAP_FROM = "20261205"             # library.LAYOUTS: gta6 (the small minimap) to Dec 4, gta6_bigmap from Dec 5


def hud_regions():
    """hud_regions.json: {"frame": [w, h], <layout>: {<name>: [x, y, w, h]}}. ShortError when it can't be read."""
    try:
        data = json.loads(HUD_REGIONS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ShortError(f"can't read {HUD_REGIONS.name}: {e}") from None
    return data


def layout_of(file, root):
    """The HUD layout (profile name) of a footage file's recording: its index's, or, with no index, by its date (gta6 to Dec 4,
    gta6_bigmap from Dec 5)."""
    place = footage_place(file, root)
    idx = read_index(Path(root) / "library" / place["recording"] / "index.json") if place["recording"] else None
    if idx is not None:
        return str((idx.get("profile") or {}).get("name"))
    day = re.search(r"_(\d{8})\d{6}", place["recording"] or Path(str(file)).stem)   # the recording's (Gemini on #71, f)
    return None if not day else "gta6" if day.group(1) < BIG_MINIMAP_FROM else "gta6_bigmap"


def video_size(path):
    """(width, height) of a video's picture as explainer.parse_file reads it (the container's Frame Cropping taken off: a
    PS5 .webm is 1920x1080, not the 1920x1088 it is stored as; Gemini on #71, a), or None."""
    import explainer
    try:
        picture = explainer.stream_of(explainer.probe(Path(path)), "video")
        return explainer.shown_size(picture) if picture else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


HUD_KEY = "hud"                           # a lock-on's named part of the HUD ("region" is the picker's: "Vice City")


def resolve_regions(script, root):
    """(the script with each lock-on's "hud" turned into its "box", problems). "hud": "stars" names a part of GTA 6's HUD
    (hud_regions.json) instead of pixels: the box of the recording's own layout, scaled from the regions' frame to the video's
    size, and "zoom_max" REGION_ZOOM_MAX unless the beat gives its own. The script given is not changed; one with no "hud"
    comes back as the very same object. A shot's "region" is the picker's (a picture's place, such as "Vice City")."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    if not any(isinstance(b, dict) and HUD_KEY in b for line in lines for b in beats_of(line)):
        return script, []
    script, problems, data = copy.deepcopy(script), [], hud_regions()
    frame = data.get("frame") or [1920, 1080]
    for n, line in enumerate(script["lines"]):
        beats = beats_of(line)
        for i, beat in enumerate(beats):
            if not isinstance(beat, dict) or HUD_KEY not in beat:
                continue
            where, name, file = f"line {n + 1}, shot {i + 1}", beat[HUD_KEY], beat.get("file")
            if beat.get("beat") != "lockon":
                problems.append(f"{where}: hud names a part of the HUD for a lock-on (\"beat\": \"lockon\") to zoom to")
                continue
            if "box" in beat:
                problems.append(f"{where}: a lock-on takes a hud part or a box, not both")
                continue
            if not isinstance(name, str):                 # Gemini on #71, e: a list or a number crashed the lookup
                problems.append(f"{where}: hud is the name of one part of the HUD, such as \"stars\" or \"notification\", "
                                f"not {json.dumps(name)}")
                continue
            path = footage_path(file, root)
            layout = layout_of(file, root) if path else None
            regions = data.get(layout) if layout else None
            if not isinstance(regions, dict):
                have = ", ".join(k for k, v in data.items() if isinstance(v, dict))
                problems.append(f"{where}: {Path(str(file)).name} is read as {layout or 'no layout'}, which has no HUD regions in "
                                f"{HUD_REGIONS.name} ({have} have)")
                continue
            if name not in regions:
                problems.append(f"{where}: there is no HUD region {name!r}; {layout} has {', '.join(regions)}")
                continue
            size = video_size(path)
            if size is None:
                problems.append(f"{where}: {Path(str(file)).name} can't be read for its size")
                continue
            scale = (size[0] / frame[0], size[1] / frame[1])
            box = [round(v * scale[k % 2]) for k, v in enumerate(regions[name])]
            beats[i] = {**{k: v for k, v in beat.items() if k != HUD_KEY}, "box": box,
                        "zoom_max": beat.get("zoom_max", REGION_ZOOM_MAX)}
    return script, problems


def payoff_shape(beat):
    """What a line's last shot is when it is not full screen or a lock-on (line_payoff_full), or None."""
    if isinstance(beat, dict) and (beat.get("beat") in ("full", "lockon") or ("beat" not in beat and beat.get("layout") == "full")):
        return None
    if isinstance(beat, dict):
        kind = beat.get("beat") or ("a text card" if "card" in beat else "a framed picture")
        aspect = f" {beat['card_aspect']}" if beat.get("card_aspect") else ""
        return f"a{aspect} {kind}" if beat.get("beat") else kind
    return "a text card" if isinstance(beat, str) and beat.startswith("card:") else "a picked picture"


def beat_start(beats, root=None):
    """Where the last of a line's beats starts in its file (seconds), or None: its "at", or, when it "follows" the beat before
    it in the same file (explainer.plan_videos), where that one stops if its "at" and "seconds" say so (Dec 18, #4 of
    Gemini's review of PR 69: the closing jump check read a follower's own "at")."""
    if not beats or not isinstance(beats[-1], dict) or beats[-1].get("at") is None:
        return None
    last, at = beats[-1], seconds_at(beats[-1]["at"])
    before = beats[-2] if len(beats) > 1 and isinstance(beats[-2], dict) else None
    if (at is not None and last.get("follows") and before and isinstance(before.get("seconds"), (int, float))
            and footage_path(before.get("file"), root) == footage_path(last.get("file"), root)):
        start = beat_start(beats[:-1], root)
        if start is not None:
            return max(at, start + float(before["seconds"]))
    return at


def line_payoff_problems(script, settings):
    """With line_payoff_full on (the script's or its series's), each line's last shot is its payoff: full screen or a lock-on,
    never a card a phone shrinks (Part 3, Dec 16: the stars in a 4:5 card)."""
    chosen = ((settings or {}).get("settings") or {}).get("line_payoff_full") or {}
    if chosen.get("value") is not True:
        return []
    out = []
    for n, line in enumerate(script.get("lines") if isinstance(script.get("lines"), list) else [], 1):
        beats = beats_of(line)
        shape = payoff_shape(beats[-1]) if beats else "no shot"
        if shape:
            out.append(f"line {n}: its last shot (its payoff) is {shape}; line_payoff_full is on (from: {chosen.get('from')}): end "
                       "the line on a full-screen shot (\"beat\": \"full\") or a lock-on")
    return out


def lock_focus(beat, root):
    """Where a lock-on's box (or its named HUD part's) is across its picture, 0-1, or None (Gemini on #71, d)."""
    if HUD_KEY in beat and "box" not in beat:
        beat = resolve_regions({"lines": [{"beats": [beat]}]}, root)[0]["lines"][0]["beats"][0]
    box, path = beat.get("box"), footage_path(beat.get("file"), root)
    size = video_size(path) if path else None
    if (not size or not isinstance(box, list) or len(box) != 4
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)):
        return None
    return round(min(max((box[0] + box[2] / 2) / size[0], 0.0), 1.0), 4)


def payoff_plan(script, root=GTA_ROOT):
    """How the Short opens (payoff first, Nov 30): {"used", "why", "problems", and when used: "line", "shot", "file",
    "at", "at_s", "flash_s", "flash" (the beat put first in line 1)}. Not used when no beat is marked "payoff": true (the
    old opening, with NO_PAYOFF as a warning) or when the marking breaks a rule (problems, which stop the Short)."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    shots = [(n, i, b) for n, line in enumerate(lines) for i, b in enumerate(beats_of(line)) if isinstance(b, dict)]
    marked = [(n, i, b) for n, i, b in shots if "payoff" in b]
    problems = [f"line {n + 1}, shot {i + 1}: payoff is true (this shot shows the result) or left out"
                for n, i, b in marked if b["payoff"] is not True]
    problems += [f"line {n + 1}, shot {i + 1}: {k} goes with \"payoff\": true" for n, i, b in shots
                 for k in ("payoff_at", "payoff_focus") if k in b and b.get("payoff") is not True]
    marked = [(n, i, b) for n, i, b in marked if b["payoff"] is True]
    flash_s = script.get("payoff_flash_s", PAYOFF_FLASH_S)
    if (isinstance(flash_s, bool) or not isinstance(flash_s, (int, float))
            or not PAYOFF_FLASH_RANGE[0] <= flash_s <= PAYOFF_FLASH_RANGE[1]):
        problems.append(f"payoff_flash_s is how long the payoff shows at 0:00, {PAYOFF_FLASH_RANGE[0]:g}-"
                        f"{PAYOFF_FLASH_RANGE[1]:g} s")
    if not marked:
        if script.get("open_on") == "payoff":        # Dec 19: asked for the flash, and there is nothing to flash
            problems.append("open_on is \"payoff\", and no shot is marked \"payoff\": true: mark the shot that shows the result, "
                            "or leave open_on out (line 1's own shot opens the Short)")
        return {"used": False, "why": NO_PAYOFF, "problems": problems}
    if len(marked) > 1:
        problems.append(f"{len(marked)} shots are marked \"payoff\": true ("
                        + ", ".join(f"line {n + 1} shot {i + 1}" for n, i, _ in marked)
                        + "); mark only the one that shows the result")
        return {"used": False, "why": "more than one payoff", "problems": problems}
    n, i, beat = marked[0]
    where = f"line {n + 1}, shot {i + 1}"
    file = beat.get("file")
    if not isinstance(file, str) or Path(file).suffix.lower() not in VIDEO_EXTS or "card" in beat:
        problems.append(f"{where}: the payoff must be footage that shows the result (a video \"file\"), not a picture or "
                        "a text card")
    if n == 0:
        problems.append(f"{where}: the payoff is in line 1, the hook; mark the shot of the result in a later line (it "
                        "opens the Short as a flash and shows in full where it is)")
    # The payoff as the Short's last shot is no longer refused (D2, Nov 30): the tool adds the closing shot itself
    closing_s = script.get("closing_s", CLOSING_S)
    if (isinstance(closing_s, bool) or not isinstance(closing_s, (int, float))
            or not CLOSING_RANGE[0] <= closing_s <= CLOSING_RANGE[1]):
        problems.append(f"closing_s is how long the closing shot after the payoff is, {CLOSING_RANGE[0]:g}-"
                        f"{CLOSING_RANGE[1]:g} s")
    at = beat.get("payoff_at", beat.get("at"))
    at_s = seconds_at(at) if at is not None else None
    if at_s is None:
        problems.append(f"{where}: the payoff needs its time in the footage, \"at\" (or \"payoff_at\" when the result "
                        "shows later in the shot), such as \"18:26.5\"")
    focus = beat.get("payoff_focus", beat.get("focus"))   # where the result is across the frame (a notice at the side)
    if "payoff_focus" in beat and (isinstance(focus, bool) or not isinstance(focus, (int, float)) or not 0 <= focus <= 1):
        problems.append(f"{where}: payoff_focus is where the result is across the frame, 0 (left edge) to 1 (right edge)")
    if problems:
        return {"used": False, "why": "the payoff marking breaks a rule", "problems": problems}
    if focus is None and beat.get("beat") == "lockon":     # framed on its box, not the middle (Gemini on #71, d)
        focus = lock_focus(beat, root)
    if beat.get("beat") == "card" and "payoff_focus" not in beat:
        # A payoff shown as a card flashes as that card, the whole picture framed (GR#11, Nov 30: the cops Short's 16:9
        # close-up was cropped to the middle of the frame for the flash, and its stars, at the right, were cut off)
        flash = {"beat": "card", "file": file, "at": str(at), "seconds": float(flash_s),
                 **({"card_aspect": beat["card_aspect"]} if "card_aspect" in beat else {})}
    else:
        flash = {"beat": "full", "file": file, "at": str(at), "seconds": float(flash_s)}
    if focus is not None:
        flash["focus"] = focus
    if beat.get("sound") is True or beat.get("audio") == "game":     # under the hook line, as any flash's own sound is
        flash["sound"] = True
    if beat.get("hide_subtitles") is True:      # Dec 18: the flash shows the payoff's seconds, with its subtitles hidden too
        flash["hide_subtitles"] = True
    plan = {"used": True, "why": f"{where} shows the result: {Path(file).name} at {at}", "problems": [],
            "line": n + 1, "shot": i + 1, "file": file, "at": str(at), "at_s": at_s, "flash_s": float(flash_s),
            "flash": flash, "beat_at_s": seconds_at(beat.get("at")) if beat.get("at") is not None else at_s,
            "closing_s": float(closing_s), "beat": beat}
    if script.get("open_on", OPEN_ON[0]) != "payoff":       # Dec 19: the flash only when asked
        return {**plan, "used": False, "marked": True, "flash": None,
                "why": OPENS_ON_LINE1.format(where=f"{where} ({Path(file).name} at {beat.get('at', at)})")}
    return plan


def closing_shot(script, plan, root=None):
    """The closing shot the tool adds when the script ends on the payoff (D2, the owner, Nov 30), or None. The script ends
    on the payoff when its last shot is the marked payoff, or footage of the same file that starts inside the payoff:
    from the payoff shot's own "at" to the end of the flash's seconds (the gym's last shot, 18:28.6, is the notice
    itself). The closing shot is plan["closing_s"] (1.0-2.0 s) of the same recording, running on from where that last
    shot stops ("follows") and never before the flash's seconds end, so the loop runs from it into the flash. Its seconds
    are checked after the render like every other shot's (closing_problems, gameplay_checks). root: where the script's
    paths start, so one recording spelled two ways is one file (R2#13, Nov 30: "input/..." and its whole path were two,
    and no closing shot was added)."""
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    beats = beats_of(lines[-1]) if lines else []
    last = beats[-1] if beats and isinstance(beats[-1], dict) else None
    if last is None or footage_path(last.get("file"), root) != footage_path(plan["file"], root):
        return None
    at = seconds_at(last.get("at")) if last.get("at") is not None else None
    if last is not plan["beat"] and not (at is not None and plan["beat_at_s"] - 0.05 <= at < plan["at_s"] + plan["flash_s"]):
        return None
    # min_seconds (R2#3): it gives back time down to 1.0 s when the last line's own shots would otherwise get too little
    shot = {"beat": "card" if last.get("beat") == "card" else "full", "file": plan["file"],
            "at": f"{plan['at_s'] + plan['flash_s']:.3f}", "follows": True, "seconds": plan["closing_s"],
            "min_seconds": CLOSING_RANGE[0]}
    for key in ("focus", "card_aspect"):
        if key in last and (key != "card_aspect" or shot["beat"] == "card"):
            shot[key] = last[key]
    if last.get("hide_subtitles") is True:      # Dec 18: it runs on from the payoff's seconds
        shot["hide_subtitles"] = True
    if last.get("audio") == "game":       # after a game-audio shot it runs on with its sound, and no voice (Dec 16)
        shot.pop("min_seconds")
        shot.update(audio="game", **({"game_music": last["game_music"]} if "game_music" in last else {}))
    return shot


def closing_problems(run_log, plan, root=None):
    """NOT READY reasons for the closing shot the tool added (D2): it must be the Short's last shot, of the payoff's
    recording, CLOSING_RANGE long, after the flash's seconds, and the recording must not run out under it (explainer.py
    then holds its last frame: there is no such shot)."""
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    last = visuals[-1] if visuals else {}
    a, seconds = last.get("source_start_s"), last.get("seconds")
    name = Path(plan["file"]).name
    if (footage_path(last.get("source"), root) != footage_path(plan["file"], root)
            or not isinstance(a, (int, float)) or not isinstance(seconds, (int, float))):
        return [f"payoff first: the closing shot the tool added after the payoff ({name}) is not the Short's last shot; "
                f"the last is {last.get('source', 'nothing')}"]
    out = []
    if not CLOSING_RANGE[0] - 0.05 <= seconds <= CLOSING_RANGE[1] + 0.05:
        out.append(f"payoff first: the closing shot is up {seconds:.2f} s; it must be {CLOSING_RANGE[0]:g}-"
                   f"{CLOSING_RANGE[1]:g} s (the last line is too short for it: give it more words)")
    if a < plan["at_s"] + plan["flash_s"] - 0.05:
        out.append(f"payoff first: the closing shot starts at {a:.1f} s of {name}, inside the opening flash's seconds")
    if last.get("fill") not in (None, "play"):
        out.append(f"payoff first: there is no closing shot after the payoff: {name} ends before {a + seconds:.1f} s, so "
                   f"no {CLOSING_RANGE[0]:g}-{CLOSING_RANGE[1]:g} s of it follows the payoff (end the script on another "
                   "shot)")
    return out


def last_line_problems(run_log, resolved, closing=True):
    """NOT READY when any of the last line's own shots got no frames: with the closing shot the tool added (D2), which
    left them off screen (R2#3, Nov 30: explainer.py gives a fixed shot its frames first; the closing shot gives back
    time down to CLOSING_RANGE[0] ("min_seconds") so the others get MIN_SHOWN_FRAMES (1.0 s) each, and a last line
    shorter than that still drops a shot: a payoff shot that never shows at the end, while the Short said READY), or
    without one (closing False; Dec 1). How long each shown shot is up is on_screen_problems'."""
    lines = resolved.get("lines") if isinstance(resolved.get("lines"), list) else []
    want = len(beats_of(lines[-1])) if lines else 0
    shown = [v for v in run_log.get("visuals") or [] if v.get("line") == len(lines) and not v.get("loop_tail")]
    if len(shown) >= want:
        return []
    line_s = sum(v["seconds"] for v in shown if isinstance(v.get("seconds"), (int, float)))
    if not closing:
        return [f"payoff first: {len(shown)} of the last line's {want} shot(s) got on screen (the last line is up "
                f"{line_s:.1f} s); every one must be up {MIN_ON_SCREEN_S:.1f} s or more. Give the last line more words "
                "or fewer shots"]
    return [f"payoff first: the last line has {want - 1} shot(s) of its own and the closing shot the tool added, and "
            f"{len(shown)} of the {want} got on screen: the last line is up {line_s:.1f} s and the closing shot needs "
            f"{CLOSING_RANGE[0]:g} s of it. Give the last line more words or fewer shots"]


MIN_ON_SCREEN_S = 1.0     # Dec 1 (the owner): the payoff shot and every shot of the last line are up this long or more


def on_screen_problems(run_log, resolved, plan, root=None, flash=True):
    """NOT READY reasons (Dec 1, the owner) when the payoff shot (the full payoff where the script has it, not the
    opening flash) never gets on screen or is up under MIN_ON_SCREEN_S, or a shot of the last line is up under it.
    Until then one frame counted: last_line_problems counted the last line's shots, and the payoff shot wasn't measured.
    The payoff shot is the log's shot of the payoff's line from the payoff's file and its own "at" (beat_at_s)."""
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    lines = resolved.get("lines") if isinstance(resolved.get("lines"), list) else []
    payoff, name = footage_path(plan["file"], root), Path(plan["file"]).name
    seconds = lambda v: v["seconds"] if isinstance(v.get("seconds"), (int, float)) else 0.0
    short = lambda v: round(seconds(v), 3) < MIN_ON_SCREEN_S - 0.0005
    mine = [v for v in (visuals[1:] if flash else visuals) if v.get("line") == plan["line"]   # flash: Dec 19
            and footage_path(v.get("source"), root) == payoff
            and isinstance(v.get("source_start_s"), (int, float)) and abs(v["source_start_s"] - plan["beat_at_s"]) <= 0.05]
    where = f"line {plan['line']}, {name} at {plan['beat'].get('at', plan['at'])}"
    out = []
    if not mine:
        out.append(f"payoff first: the payoff shot ({where}) never gets on screen; it must be up {MIN_ON_SCREEN_S:.1f} s "
                   f"or more. Give line {plan['line']} more words or fewer shots")
    elif short(mine[0]):
        out.append(f"payoff first: the payoff shot ({where}) is up {seconds(mine[0]):.2f} s; it must be up "
                   f"{MIN_ON_SCREEN_S:.1f} s or more. Give line {plan['line']} more words or fewer shots")
    for v in visuals:
        if v.get("line") == len(lines) and short(v) and not (mine and v is mine[0]):
            out.append(f"payoff first: the last line's {v.get('source')} is up {seconds(v):.2f} s; every shot of the "
                       f"last line must be up {MIN_ON_SCREEN_S:.1f} s or more. Give the last line more words or fewer shots")
    return out


def footage_path(text, root=None):
    """The footage file a log entry names ("<path>@<at>, focus x", or a bare path) as one normalised path, so two
    spellings of the same file match and two files whose names end alike don't (GR#6). None for a card or a picture."""
    name = str(text or "").split("@")[0].strip()
    if not name or Path(name).suffix.lower() not in VIDEO_EXTS:
        return None
    path = Path(name)
    if not path.is_absolute() and root is not None:
        path = Path(root) / path
    return os.path.normcase(os.path.normpath(str(path)))


def shown_sources(visual):
    """[(name, start_s)] of the footage one log entry put on screen, each name as the log spells it (its "@<at>" left
    off): its own, each card of a compare (log.json's "halves", GR#6), or the footage blurred behind a text card. The
    names keep their spelling, so a lock's stem is never taken from footage_path's lower-cased one (R2#1)."""
    if visual.get("halves"):
        return [(str(h.get("source") or "").split("@")[0].strip(), h.get("start_s")) for h in visual["halves"]]
    own = str(visual.get("source") or "").split("@")[0].strip()
    if Path(own).suffix.lower() not in VIDEO_EXTS and visual.get("behind"):
        return [(str(visual["behind"]).split("@")[0].strip(), visual.get("source_start_s"))]
    return [(own, visual.get("source_start_s"))]


def shown_pieces(visual, root=None):
    """[(path, start_s)] of the footage one log entry put on screen (shown_sources), each path normalised by
    footage_path: for matching only."""
    return [(footage_path(name, root), a) for name, a in shown_sources(visual)]


def opening_problems(run_log, plan, root=None):
    """What a payoff-first render must show, from its log.json: the payoff flash first, at 0:00, from the payoff's own
    second and 1.5-2.5 s long, the hook's first word by HOOK_VOICE_BY_S, and no loop ending. A list of NOT READY reasons.
    Files are matched by their whole path (GR#6, Nov 30: a piece of the name matched, so another recording whose name
    ends the same counted, and only a compare's top card was read)."""
    out = []
    visuals = run_log.get("visuals") if isinstance(run_log.get("visuals"), list) else []
    first = visuals[0] if visuals else {}
    name, payoff = Path(plan["file"]).name, footage_path(plan["file"], root)
    if (footage_path(first.get("source"), root) != payoff or not isinstance(first.get("source_start_s"), (int, float))
            or abs(first["source_start_s"] - plan["at_s"]) > 0.05 or first.get("start_s", 0.0) > 0.01):
        out.append(f"payoff first: the Short doesn't open on the payoff ({name} at {plan['at']}); its first shot is "
                   f"{first.get('source', 'nothing')}")
    elif not PAYOFF_FLASH_RANGE[0] - 0.05 <= float(first.get("seconds") or 0) <= PAYOFF_FLASH_RANGE[1] + 0.05:
        out.append(f"payoff first: the opening payoff is up {first.get('seconds')} s; it must be "
                   f"{PAYOFF_FLASH_RANGE[0]:g}-{PAYOFF_FLASH_RANGE[1]:g} s")
    words = run_log.get("word_times") if isinstance(run_log.get("word_times"), list) else []
    if not words or not isinstance(words[0].get("start_s"), (int, float)) or words[0]["start_s"] > HOOK_VOICE_BY_S:
        out.append(f"payoff first: the hook's first word starts at "
                   f"{words[0].get('start_s') if words else 'no word'} s; it must start by {HOOK_VOICE_BY_S:g} s")
    if any(v.get("loop_tail") for v in visuals):
        out.append("payoff first: the Short has a loop ending, which repeats the opening payoff at the end")
    own = [v for v in visuals if not v.get("loop_tail")]
    last = own[-1] if len(own) > 1 else {}
    seconds = last.get("seconds")
    for path, a in shown_pieces(last, root) if isinstance(seconds, (int, float)) else []:
        if (path == payoff and isinstance(a, (int, float)) and a < plan["at_s"] + plan["flash_s"]
                and plan["at_s"] < a + seconds):
            out.append(f"payoff first: the last shot ({last.get('source')}, {a:.1f}-{a + seconds:.1f} s of {name}) shows "
                       "the opening payoff's seconds again, so on the loop the payoff runs straight into the payoff: end "
                       "on another shot")
            break
    return out


def hook_line_problems(run_log, resolved, plan):
    """NOT READY reasons when line 1's own shots didn't all get on screen after the flash (GR#5, Nov 30). explainer.py
    gives the flash its seconds first and line 1's other shots share what is left of the hook line; when the hook line
    is no longer than the flash, they get no frames and are left out of the render without a word."""
    lines = resolved.get("lines") if isinstance(resolved.get("lines"), list) else []
    own = len(beats_of(lines[0])) - 1 if lines else 0
    shown = [v for v in run_log.get("visuals") or [] if v.get("line") == 1 and not v.get("loop_tail")]
    got = max(0, len(shown) - 1)
    if got >= own:
        return []
    hook_s = sum(v["seconds"] for v in shown if isinstance(v.get("seconds"), (int, float)))
    return [f"payoff first: line 1 has {own} shot(s) of its own after the flash, and {got} got on screen: the hook line "
            f"is up {hook_s:.1f} s and the flash takes {plan['flash_s']:g} s of it. Give line 1 more words, fewer shots, "
            "or a shorter flash (payoff_flash_s)"]


def opening_cut_s(visuals, root=None):
    """How long the Short's first picture is up before the picture first cuts, in seconds (Dec 19), or None with no shots. Shots
    of one footage file whose seconds join (to JOIN_S) and that look the same (full screen, or the same card) are one picture:
    the showroom's flash (0:45.8, 2.0 s) runs on into line 1's 0:47.8, 4.03 s unbroken. The loop ending's repeat is left out."""
    shown = [v for v in visuals or [] if isinstance(v, dict) and not v.get("loop_tail")]
    look = lambda v: (v.get("layout") or "full", None if (v.get("layout") or "full") == "full" else v.get("card_aspect"))
    total, last = 0.0, None
    for v in shown:
        if not isinstance(v.get("seconds"), (int, float)):
            break
        if last is not None:
            path, a, was, b = (footage_path(v.get("source"), root), v.get("source_start_s"),
                               footage_path(last.get("source"), root), last.get("source_start_s"))
            if not (path is not None and path == was and isinstance(a, (int, float)) and isinstance(b, (int, float))
                    and abs(b + last["seconds"] - a) <= JOIN_S and look(v) == look(last)):
                break
        total, last = total + v["seconds"], v
    return round(total, 3) if last is not None else None


def opening_cut_warning(visuals, root=None):
    """The warning (Dec 19; never a NOT READY) when the first picture cuts before OPENING_UNBROKEN_S, or None."""
    cut = opening_cut_s(visuals, root)
    if cut is None or cut >= OPENING_UNBROKEN_S - ONE_FRAME_S:
        return None
    return (f"opening: the picture cuts at {cut:.1f} s, before {OPENING_UNBROKEN_S:g} s. The Shorts that kept the most viewers "
            f"open on one unbroken {OPENING_UNBROKEN_S:g} s shot (shots of one file whose seconds join count as one). It stops "
            "nothing")


SQUEEZED_S = 1.0                          # a hook-line shot shorter than this after the flash is warned about


def squeezed_by_flash(run_log):
    """Warnings (not NOT READY) for line 1's own shots that the opening flash left under SQUEEZED_S (the gym's hook line
    is 3.25 s: after a 2 s flash its bench shot and its card get about 0.6 s each, too short to read a card)."""
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    own = [v for v in visuals[1:] if v.get("line") == 1]
    return [f"payoff first: line 1's {v.get('source')} is up only {v['seconds']:.1f} s after the flash; give the hook "
            "line fewer shots" for v in own if isinstance(v.get("seconds"), (int, float)) and v["seconds"] < SQUEEZED_S]


def check_script(script, facts, tags, recent=None, allow_weak=False, today=None, allow_stale=False, root=None):
    """Every check that needs no render. Returns a dict: problems, warnings, claims, picks, resolved (the script
    explainer.py gets: its own settings and nothing else, every query now a file), stale (the time-sensitive facts it
    uses that were checked more than 3 days before today: a problem, or only a warning with allow_stale), script (the
    script with its series's settings in it, the same object when it uses none) and settings (how each was chosen, or
    None: series.apply, Dec 16). A series or a setting that can't be used is a ShortError."""
    try:
        script, settings = series.apply(script)
    except series.SeriesError as e:
        raise ShortError(f"series: {e}") from None
    script, region_problems = resolve_regions(script, root or GTA_ROOT)        # Dec 17 b
    problems = (title_problems(script.get("title")) + upload_problems(script) + region_problems
                + line_payoff_problems(script, settings))
    warnings = []
    words, from_game = spoken_words(script), game_words(script)
    count = f"{words} spoken words" + (f" and {from_game} the game says in captions" if from_game else "")
    if not WORDS_LIMIT[0] <= words + from_game <= WORDS_LIMIT[1]:
        problems.append(f"the script has {count}; outside {WORDS_LIMIT[0]}-{WORDS_LIMIT[1]} it can't fit the 18-60 s bar")
    elif not WORDS_TARGET[0] <= words + from_game <= WORDS_TARGET[1]:
        warnings.append(f"the script has {count}; about {WORDS_TARGET[0]}-{WORDS_TARGET[1]} fills 18-60 s")
    score = script.get("topic_score")
    if isinstance(score, dict) and isinstance(score.get("score"), int) and score["score"] < MIN_TOPIC_SCORE:
        warnings.append(f"topic score {score['score']} of 5: this topic doesn't matter to most players on day one "
                        f"({score.get('why', '')})")
    fact_problems, fact_warnings, claims = facts_file.check_script(script, facts)
    stale = facts_file.stale_facts(claims, today)
    if stale and allow_stale:
        fact_warnings.append("--allow-stale: rendering with " + ", ".join(
            f"{s['fact']['id']} (checked {s['fact'].get('checked_on') or 'never'})" for s in stale)
            + ", which should have been checked again first")
    elif stale:
        fact_problems.append(facts_file.stale_text(stale, today))
    resolved, picks, pick_problems, pick_warnings = picker.resolve_script(script, tags, recent, allow_weak=allow_weak)
    for key in OWN_KEYS:
        resolved.pop(key, None)
    for line in resolved.get("lines") if isinstance(resolved.get("lines"), list) else []:
        if isinstance(line, dict):
            line.pop("facts", None)
            for beat in beats_of(line):
                if isinstance(beat, dict):
                    for key in BEAT_OWN_KEYS:
                        beat.pop(key, None)
    approved, approval_problems = approvals_of(script, root)       # the owner's approved seconds (Dec 1)
    override, override_problems = stops.override_of(script)        # one stop on the picture, let through with a reason (Dec 22)
    payoff = payoff_plan(script, root)
    if payoff["used"]:                   # the payoff flash first in line 1, and no loop ending
        lines = resolved.get("lines") if isinstance(resolved.get("lines"), list) else []
        first = lines[0] if lines and isinstance(lines[0], dict) else {}
        key = "beats" if "beats" in first else "visuals"
        if isinstance(first.get(key), list):
            first[key] = [dict(payoff["flash"])] + list(first[key])
            resolved["loop_ending"] = False
            closing = closing_shot(script, payoff, root)  # the script ends on the payoff: the tool closes it (D2)
            tail = lines[-1] if isinstance(lines[-1], dict) else {}
            tail_key = "beats" if "beats" in tail else "visuals"
            last = (beats_of(script["lines"][-1]) or [None])[-1] if isinstance(script.get("lines"), list) and script["lines"] else None
            if closing and closing.get("audio") == "game" and isinstance(last, dict):
                # Dec 17 (#7): the closing shot starts after the flash's seconds, so a game-audio payoff shorter than the
                # flash would leave a jump in the game's sound before it
                at, seconds = beat_start(beats_of(script["lines"][-1]), root), last.get("seconds")     # Dec 18 (#4)
                if (isinstance(seconds, (int, float)) and at is not None
                        and at + seconds < payoff["at_s"] + payoff["flash_s"] - 0.05):
                    payoff["problems"].append(
                        f"the Short ends on its game-audio payoff ({Path(str(last.get('file'))).name} at {last.get('at')}), "
                        f"{seconds:g} s long, shorter than payoff_flash_s ({payoff['flash_s']:g} s): the closing shot the tool adds "
                        f"after it starts where the flash's seconds end, so the game's sound would jump "
                        f"{payoff['at_s'] + payoff['flash_s'] - at - seconds:.1f} s there; make it {payoff['flash_s']:g} s or "
                        "longer, or end on another shot")
            if closing and isinstance(tail.get(tail_key), list):
                tail[tail_key] = list(tail[tail_key]) + [closing]
                payoff["closing"] = closing
                warnings.append(f"the script ends on the payoff, so the tool adds a closing shot: {closing['seconds']:g} "
                                f"s of {Path(closing['file']).name} right after it (from {closing['at']} s at the "
                                "earliest)")
        else:                            # GR#7 (Nov 30): was a KeyError or a TypeError, not a reason
            payoff["problems"].append("line 1 has no list of shots (\"beats\"): the payoff flash goes first in line "
                                      "1's shots, so give line 1 its \"beats\"")
    elif not payoff["problems"] and not payoff.get("marked"):
        warnings.append(NO_PAYOFF)
    return {"problems": problems + fact_problems + pick_problems + payoff["problems"] + approval_problems
            + override_problems,
            "override": override, "warnings": warnings + fact_warnings + pick_warnings, "claims": claims, "picks": picks, "resolved": resolved,
            "words": words, "stale": stale, "payoff": payoff, "approved": approved, "script": script, "settings": settings}


def upload_text(script):
    """upload.txt: the title, then the description with its hashtags under it."""
    return (f"TITLE\n{script['title'].strip()}\n\nDESCRIPTION\n{script['description'].strip()}\n\n"
            f"{' '.join(script['hashtags'])}\n")


def write_upload(out, script):
    """upload.txt (upload_text, as before) and title.txt: the checked title alone on one line, the text to paste into
    YouTube's title box (Nov 28: the robbery Short went up with hashtags in its title; meme mode already wrote
    title.txt). A title with a hashtag mark is refused here too, so it is never written even past the checks."""
    title = script["title"].strip()
    if any(c in title for c in HASH_MARKS):
        raise ShortError(f"title has a hashtag, not written: {title!r}")
    (Path(out) / "upload.txt").write_text(upload_text(script), encoding="utf-8")
    (Path(out) / "title.txt").write_text(title + "\n", encoding="utf-8")


def slug_of(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


# --- picks.jpg ---

def crop_box(size, focus, aspect):
    """The largest box of that width/height aspect inside a picture, centred on the focus as far as it fits:
    (x, y, width, height) in pixels. This is about what the viewer sees of the picture."""
    width, height = size
    w, h = (width, width / aspect) if width / height < aspect else (height * aspect, height)
    fx, fy = focus if isinstance(focus, (list, tuple)) else ((focus if isinstance(focus, (int, float)) else 0.5), 0.5)
    x = min(max(fx * width - w / 2, 0), width - w)
    y = min(max(fy * height - h / 2, 0), height - h)
    return tuple(int(round(v)) for v in (x, y, w, h))


def pick_view(pick, entry, size):
    """The part of the picture a shot shows, as a crop box: a lock-on's own box, a 9:16 cut for a full-screen shot,
    16:9 for a compare, a square for a card."""
    if pick.get("box") and pick.get("beat") == "lockon":
        x, y, w, h = pick["box"]
        pad = 0.15                                  # a little of what is around the box
        x0, y0 = max(0, x - w * pad), max(0, y - h * pad)
        return tuple(int(v) for v in (x0, y0, min(size[0] - x0, w * (1 + 2 * pad)), min(size[1] - y0, h * (1 + 2 * pad))))
    names = {"left": 1 / 6, "center": 0.5, "centre": 0.5, "right": 5 / 6, "top": 1 / 6, "middle": 0.5, "bottom": 5 / 6}
    focus = pick.get("focus") or (entry or {}).get("focus") or [0.5, 0.5]
    focus = [names.get(f, f) if isinstance(f, str) else f for f in (focus if isinstance(focus, list) else [focus, 0.5])]
    focus = [f if isinstance(f, (int, float)) else 0.5 for f in (focus + [0.5])[:2]]
    aspect = {"full": 9 / 16, "banner": 9 / 16, "behind": 9 / 16}.get(pick.get("side") or pick.get("beat"), None)
    if pick.get("side") in ("top", "bottom"):
        aspect = 16 / 9
    if aspect is None:
        aspect = 1.0 if pick.get("beat") == "card" or size[0] > size[1] else 9 / 16
    return crop_box(size, focus, aspect)


def pick_row_text(pick, entry):
    """The words beside a picture on picks.jpg."""
    where = f"Line {pick['line']}, shot {pick['shot']}" + (f" ({pick['side']})" if pick.get("side") else "")
    how = (f"PICKED for \"{pick['query']}\"" if pick["picked"] else "NAMED in the script")
    lines = [f"{where}   |   {pick.get('beat') or 'shot'}   |   {how}" + ("   |   WEAK MATCH" if pick.get("weak") else "")
             + ("   |   NOT SHOWN: it never gets on screen" if pick.get("shown") is False else
                f"   |   {pick['seconds']:.1f} s on screen" if pick.get("seconds") else
                f"   |   {pick['behind_s']:.1f} s behind a text card" if pick.get("behind_s") else "")]
    lines += textwrap.wrap("SAYS: " + pick["say"], 104)[:3]
    shown = [re.sub(r"[~*|]+", " ", t).strip() for t in pick.get("text", []) if t and t.strip()]
    lines.append("ON SCREEN: " + (" / ".join(shown) if shown else "(no words on this picture)"))
    name = Path(pick.get("file") or pick.get("path") or "?").name
    if entry:
        lines.append(f"FILE: {name}   ({entry.get('region') or entry.get('folder', '').split('/')[-1]}, "
                     f"{entry.get('type')}, {entry.get('shape')})")
        lines += textwrap.wrap(f"TAGS: {entry.get('main_subject')}: {', '.join(entry.get('subjects', []))}", 104)[:2]
    else:
        lines.append(f"FILE: {name}   (not tagged)")
    return "\n".join(lines)


def seconds_at(text):
    """'42', '0:42.5' or '1:02:03' in seconds (a beat's "at"), or None."""
    if not isinstance(text, (str, int, float)) or not re.fullmatch(r"\d+(\.\d+)?(:\d+(\.\d+)?){0,2}", str(text)):
        return None
    seconds = 0.0
    for part in str(text).split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def pick_visuals(pick, visuals):
    """The pieces of the render (log.json's visuals, loop tail left out) that are this pick's picture. A shot that names
    its time ("at") is only the pieces cut from there (Nov 29: two shots of one recording each counted both)."""
    name = Path(pick.get("path") or pick.get("file") or "?").name
    # Its own shots are only in its own line (R2#3, Nov 30: the payoff flash, line 1's first shot, is the payoff shot's
    # file from the same second, and it stood in for a payoff shot that never got on screen at the end). A picture
    # blurred behind a text card may be behind another line's card (explainer.py picks a nearby picture for it).
    mine = [v for v in visuals if name in str(v.get("source", "")) and v.get("line") == pick.get("line")
            or name in str(v.get("behind") or "")]
    at = seconds_at(pick.get("at"))
    if at is None:
        return mine
    # A compare's cards each have their own start (log.json's "halves", Nov 30): its bottom card was read by the top
    # card's start, so it never "got on screen" (the cops Short's hud_2icons.mp4)
    return [v for v in mine if isinstance(v.get("source_start_s"), (int, float)) and abs(v["source_start_s"] - at) < 0.05
            or any(name in str(h.get("source", "")) and isinstance(h.get("start_s"), (int, float))
                   and abs(h["start_s"] - at) < 0.05 for h in v.get("halves") or [])
            or name not in str(v.get("source", ""))]


def build_picks_sheet(picks, tags, out, root=GTA_ROOT):
    """picks.jpg: one row per picture in the Short, the part of it the viewer sees on the left and the line's words on
    the right. A green edge is a picked picture, blue one the script named, red a weak match, grey one that never
    gets on screen (which makes the Short NOT READY)."""
    rows = [p for p in picks if p.get("path") or p.get("file")]
    if not rows:
        return None
    with tempfile.TemporaryDirectory(prefix="picks_") as tmp:
        tmp = Path(tmp)
        for n, pick in enumerate(rows):
            entry = tags.get(pick.get("file")) if pick.get("file") else None
            source = Path(root) / (pick.get("path") or picker.MEDIA_PREFIX + pick["file"])
            size = (entry or {}).get("size")
            if not size and source.is_file():
                size = list(tag_media.probe_media(source)[:2])
            (tmp / f"row_{n}.txt").write_text(pick_row_text(pick, entry), encoding="utf-8", newline="\n")
            colour = ("0x999999" if pick.get("shown") is False else "0xD92B2B" if pick.get("weak") else
                      "0x1E9E55" if pick["picked"] else "0x2B6CD9")
            base = (f"drawbox=x=0:y=0:w=10:h={ROW_H}:color={colour}:t=fill,"
                    f"drawbox=x=0:y={ROW_H - 2}:w={ROW_W}:h=2:color=0xCCCCCC:t=fill,"
                    f"drawtext=fontfile='{FONT}':textfile=row_{n}.txt:expansion=none:x={THUMB_W + 40}:y=18:"
                    f"fontsize=22:line_spacing=9:fontcolor=0x111111")
            canvas = ["-f", "lavfi", "-i", f"color=white:s={ROW_W}x{ROW_H}"]
            if size and source.is_file():
                x, y, w, h = pick_view(pick, entry, size)
                start = seconds_at(pick.get("at"))       # a named shot's own time (Nov 29: it showed 0 s for all)
                start = start if start is not None else (entry or {}).get("start_s") or 0
                at = ["-ss", str(start)] if source.suffix.lower() in tag_media.VIDEO_EXTS else []
                # Clamped to the decoded frame (Nov 28): a PS5 VP9 recording is coded 1920x1088 and its container crops it
                # to 1080, so the probed size can be a few rows taller than the frames ffmpeg hands the filter.
                graph = (f"[1:v]setpts=PTS-STARTPTS,crop=w='min({w},iw)':h='min({h},ih)':x='min({x},iw-ow)':y='min({y},ih-oh)',"
                         f"scale={THUMB_W}:{THUMB_H}:force_original_aspect_ratio=decrease[p];"
                         f"[0:v][p]overlay=20+({THUMB_W}-w)/2:({ROW_H}-h)/2,{base}")
                args = [*canvas, *at, "-i", str(source), "-filter_complex", graph]
            else:
                args = [*canvas, "-vf", base]
            done = subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-frames:v", "1", f"row_{n:03d}.png"],
                                  cwd=tmp, capture_output=True, text=True)
            if done.returncode:
                raise ShortError(f"picks.jpg: ffmpeg failed on {source.name}: {done.stderr.strip()[:300]}")
        columns = 1 if len(rows) <= 12 else 2
        per_column = -(-len(rows) // columns)
        done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "1", "-i", "row_%03d.png", "-vf",
                               f"tile={columns}x{per_column}:color=white", "-frames:v", "1", "-q:v", "3", str(out)],
                              cwd=tmp, capture_output=True, text=True)
        if done.returncode:
            raise ShortError(f"picks.jpg: ffmpeg failed to join the rows: {done.stderr.strip()[:300]}")
    return out


# --- The owner's own gameplay in a Short (G#1b, Nov 29) ---
# A shot may name one of the owner's PS5 recordings ("file": "input/Grand Theft Auto VI_....webm", "at": "1:01.0"). Until
# Nov 29 nothing checked that footage here. Now what of it gets on screen is checked as footage_short.py checks its own
# (clean in the index, never posted or rejected) and as /launch checks a candidate (safety.check_moment: the safety
# question's blocking answers, never shown, blood or subtitle swearing in the first 7 s, a swear heard in the first 7 s),
# and a READY Short records it as footage_short.py does: "rendered", which locks nothing (only posting locks footage).

LIBRARY = GTA_ROOT / "library"                            # index.LIBRARY
BANK_FILE = GTA_ROOT / "bank" / "content_bank.json"       # bank.BANK / bank.BANK_FILE
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi")      # explainer.VIDEO_EXTS
FIRST_S = 7.0                                             # safety.FIRST_S: nothing bad in a Short's first 7 s


def gameplay_files(script):
    """Every video file the script names that is not Rockstar's media (picker.MEDIA_PREFIX), as the script spells it.
    Every value of every line is looked at (beats, compare halves, a card's "bg", old "shots"), so no kind of beat is
    missed: what can't be told apart from gameplay is checked as gameplay."""
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            name = x.split("@")[0].strip()
            if (Path(name).suffix.lower() in VIDEO_EXTS
                    and not name.replace("\\", "/").lower().startswith(picker.MEDIA_PREFIX)):
                found.add(name)
    walk(script.get("lines"))
    return sorted(found)


def first_stretches(run_log, files, first_s=FIRST_S, root=None):
    """[(file, from_s, to_s)]: the stretches of the recordings on screen in the Short's first first_s seconds, every
    piece (shown_sources: footage behind a text card and each card of a compare too) matched by its whole path, the
    file as files spell it (R2#16, Nov 30: a piece of the name in "source" alone, so footage behind a card or on a
    compare's card in the first 7 s was never asked about)."""
    want = {}
    for f in files:
        want.setdefault(footage_path(f, root), f)
    out = []
    for v in run_log.get("visuals") or []:
        at, seconds = v.get("start_s"), v.get("seconds")
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
            continue
        if not isinstance(at, (int, float)):
            at = 0.0                     # where in the Short isn't known: counted as the first seconds
        if at >= first_s:
            continue
        for name, start in shown_sources(v):
            f = want.get(footage_path(name, root))
            if f is not None and isinstance(start, (int, float)) and not isinstance(start, bool):
                out.append((f, float(start), round(float(start) + min(float(seconds), first_s - at), 3)))
    return out


CUT_SOURCES = "_sources.json"             # beside clips cut from a recording: {"<file>": {"recording", "from_s"}}


def footage_origin(f, root=GTA_ROOT):
    """Which recording a footage file's seconds are, and from where (GR#11, Nov 30): (stem, from_s, None) for a recording
    itself (from_s 0), a cut listed in the _sources.json beside it, or a saved clip placed by its name's time (Dec 13);
    (None, None, why) for anything else. footage_place() has the whole answer (the pad a saved clip's lock checks get)."""
    place = footage_place(f, root)
    return place["recording"], place["from_s"], place["why"]


def sources_line(side, name):
    """The line of a _sources.json (side) for the file called name, or None. Read as UTF-8 with or without a byte-order
    mark (Notepad writes one), and the file's name matched whatever its case, as Windows does (Gemini #14, Dec 14).
    FileNotFoundError when there is no such file; ValueError when it isn't JSON, or holds two different lines for the
    name; AttributeError when it isn't a {file: line} object."""
    data = json.loads(Path(side).read_text(encoding="utf-8-sig"))
    if name in data:
        return data[name]
    lines = [v for k, v in data.items() if isinstance(k, str) and os.path.normcase(k) == os.path.normcase(name)]
    if len({json.dumps(v, sort_keys=True) for v in lines}) > 1:
        raise ValueError(f"two lines for {name} (its name in other cases)")
    return lines[0] if lines else None


def listed_in_sources(f):
    """Whether the _sources.json beside a file has a line for it (Gemini #6, Dec 14: a cut outside marked that the
    owner placed is placed wherever it is). One that can't be read counts as listed, so footage_place says why."""
    p = Path(str(f))
    try:
        return sources_line(p.parent / CUT_SOURCES, p.name) is not None
    except FileNotFoundError:
        return False
    except (OSError, ValueError, AttributeError):
        return True


def footage_place(f, root=GTA_ROOT):
    """Where a footage file's seconds are: {"recording" (stem), "from_s", "pad_s", "by", "why", "duration_s"}. Until
    Nov 30 a cut (shorts\\_samples\\heat-zoom\\hud_stars_go.mp4) was checked under its own name, which no lock names, so
    posted footage in it passed (GR#11).

    A recording is a file directly in root's input folder, whatever the spelling (by "input"; R2#8, Nov 30: any name
    ending in _<14 digits>, or any folder called "input", was taken as a whole recording from 0 s). Else the line in the
    _sources.json beside it, which always wins (by "owner"): "recording" is the recording's file name in input (a ".webm"
    or other video ending is taken off; a folder or ".." is refused) and "from_s" a real second from 0 up; anything else is
    not a place (R2#8: written with ".webm", a folder, a negative or NaN second, every lock check missed it). Else a saved
    clip directly in root's marked folder is placed by the times in the file names (by "names", saved_clips.origin, Dec
    13): a cut of the one recording it is inside, from the second it starts there, its lock checks pad_s wider on each
    side (the names' measured error); or its own footage (its own stem from 0). Anything else has no place: recording and
    from_s None, and why says what to write in _sources.json."""
    p = Path(str(f))
    full = p if p.is_absolute() else Path(root) / p
    same = lambda a, b: os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))
    out = {"recording": None, "from_s": None, "pad_s": 0.0, "by": None, "why": None, "duration_s": None}
    if same(full.parent, Path(root) / "input"):
        return dict(out, recording=p.stem, from_s=0.0, by="input")
    side = full.parent / CUT_SOURCES
    how = (f"add it to {side} as {{\"{p.name}\": {{\"recording\": \"<the recording's file name in input, no folder>\", "
           "\"from_s\": <the recording's second where the cut starts>}}")
    try:
        listed = sources_line(side, p.name)
    except FileNotFoundError:
        listed = None
    except (OSError, ValueError, AttributeError) as e:
        return dict(out, why=f"{f}: {side} can't be read ({type(e).__name__}), so which recording it was cut from isn't "
                             "known")
    if listed is None and same(full.parent, Path(root) / "marked"):
        import saved_clips                # a saved clip: its place from the times in the file names (Dec 13)
        got = saved_clips.origin(full, Path(root) / "input", Path(root) / "library",
                                 (Path(root) / "import-unsure", Path(root) / "heldout"))
        if got["kind"] != "none":
            return dict(out, recording=got["recording"], from_s=got["from_s"], pad_s=got["pad_s"], by="names",
                        duration_s=got["duration_s"], kind=got["kind"])
        return dict(out, duration_s=got["duration_s"], reason=got["why"], why=(
            f"{f} is a saved clip that can't be placed by its name's time ({got['why']}), so the footage locks (posted or "
            f"rejected), the index and the bank's never-shown list can't be checked on it: {how}"))
    if listed is None:
        return dict(out, why=(f"{f} is not one of your recordings in {Path(root) / 'input'}, and which recording it was "
                              f"cut from isn't written down, so the footage locks (posted or rejected), the index and the "
                              f"bank's never-shown list can't be checked on it: {how}"))
    rec = listed.get("recording") if isinstance(listed, dict) else None
    from_s = listed.get("from_s") if isinstance(listed, dict) else None
    name = rec.strip() if isinstance(rec, str) else ""
    if Path(name).suffix.lower() in VIDEO_EXTS:
        name = name[:-len(Path(name).suffix)]
    if (not name or any(c in name for c in "/\\:") or name.strip(".") == ""
            or isinstance(from_s, bool) or not isinstance(from_s, (int, float)) or not math.isfinite(from_s)
            or from_s < 0):
        return dict(out, why=(f"{f}: {side} lists it as {json.dumps(listed)}, which isn't a place in a recording, so its "
                              f"footage locks can't be checked: {how}, a second from 0 up"))
    return dict(out, recording=name, from_s=float(from_s), by="owner")


# --- Seconds the owner approved (Dec 1) ---
# The index labels seconds "cutscene" or "phone" from the HUD and the vision model, and a Short may not show them. Some
# are neither: a crash in the game's crash cam, the Scooter Bros repair app. A script may list seconds the owner watched
# ("approved"): inside them only, those two labels are let through, as meme mode's approved_side_encounter lets the index's
# "cutscene" through (Nov 28). Since Dec 1 b (the owner), the safety question's own "phone on screen" and "cutscene"
# answers there are flags too, on a sheet wholly inside the approval. A menu or map and a loading screen never are, and
# everything else still runs: the safety question's other answers (a sheet with no usable answer too), the footage locks,
# the bank's never-shown list (a child near harm, a body with blood), blood and swearing.
APPROVED_KEYS = ("file", "from_s", "to_s", "why")
APPROVED_LABELS = ("cutscene", "phone")
APPROVED_SAFETY = ("phone_screen", "cutscene")       # the safety question's answers that are flags inside (Dec 1 b)
APPROVED_ONLY = ("only the index's \"cutscene\" and \"phone\" labels and the safety question's phone and cutscene "
                 "answers are let through (as flags), in these seconds only; menus, maps, loading screens, the safety "
                 "question's other answers, the footage locks, the never-shown rules and the blood and swearing checks "
                 "still run")
# "map": true on an approval (Dec 16): the seconds show the game's full-screen map (where a rare car is). The index has one
# label, menu_map, for maps, menus, shops and the weapon wheel alike, and the safety question one answer ("menu or map"), so
# the label alone can't say which: a menu is never let through by it. What tells them apart is the model's own words: the
# index's line for those seconds, and the safety answer's note, must speak of a map and of nothing in NOT_A_MAP. Of the
# index's 121 menu_map stretches on Dec 16, 37 hold seconds that pass; the rest are menus, shops and the weapon wheel.
# The safety question's note passed on 8 of 9 looks at real maps (one had the story list open over it) and on 0 of 4 at menus.
MAP_LABEL, MAP_ANSWER = "menu_map", "menu_or_map"
# Dec 17 (#8 of the review of PR 69): "mini-map" and "mini map" are the HUD's corner, not the full-screen map; the weapon wheel
# is a menu over the game
MAP_WORD = re.compile(r"(?<![\w-])(?<!mini )maps?\b", re.IGNORECASE)
NOT_A_MAP = re.compile(r"\b(menus?|paus\w+|studio|settings?|inventory|wardrobe|sav(e|es|ed|ing)|load(s|ed|ing)?|weapons?\s+wheel|"
                       r"wheel)\b", re.IGNORECASE)
APPROVED_MAP = ("in these seconds only, the index's \"cutscene\" and \"phone\" labels and the safety question's phone and cutscene "
                "answers are let through (as flags), and so is the game's map, where the index's own line and the safety "
                "question's note call it a map; menus, loading screens, the safety question's other answers, the footage "
                "locks, the never-shown rules and the blood and swearing checks still run")

# "blood": true on an approval (Dec 24, the owner: a man's red tattoo sleeve was taken for blood, and with him lying on the grass that
# made "a body and blood", which no approval could lift). It says one thing only: what looks like blood in these seconds isn't. Only that
# pair is let through by it, and only where every look that saw blood lies wholly inside the seconds. It gives none of the other approvals.
APPROVED_BLOOD = ("in these seconds only, what the safety question calls blood is not blood, so \"a body and blood\" is let through there (as "
                  "a flag) where every look that saw it lies wholly inside them; everything else still stops the Short: the cutscene, phone, "
                  "menu and loading labels and answers, a child near harm, blood in the first 7 s, the footage locks, the bank's never-shown "
                  "list and swearing")


def reads_as_map(text):
    """Whether the model's words for some seconds say they show the game's map, and no menu."""
    return bool(MAP_WORD.search(str(text or ""))) and not NOT_A_MAP.search(str(text or ""))


def clock(seconds):
    """m:ss.s, as a script's "at" writes it."""
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def approval_line(x):
    return (f"{x['file']} {clock(x['from_s'])}-{clock(x['to_s'])} ({x['from_s']:g}-{x['to_s']:g} s"
            + (", a map" if x.get("map") else "") + (", not blood" if x.get("blood") else "") + f"): {x['why']}")


def approval_means(x):
    """What an approval lets through, in words."""
    return APPROVED_BLOOD if x.get("blood") else APPROVED_MAP if x.get("map") else APPROVED_ONLY


def approvals_of(script, root=None):
    """(approvals, problems) of the script's "approved" list. Each approval is {"file", "from_s", "to_s", "why"}, with
    "map": true when its seconds show the game's map (Dec 16) or "blood": true when what looks like blood in them isn't (Dec 24), and
    nothing else (never a bare true): a footage file the script shows, its seconds (148 or "2:28"), from_s before to_s,
    and why in words. Returned as {file, from_s, to_s (floats), why, path (footage_path, for matching)}. A problem stops
    the Short before anything renders."""
    raw = script.get("approved")
    if raw is None:
        return [], []
    how = "{\"file\", \"from_s\", \"to_s\", \"why\"}: seconds of your recording you watched whose index label is wrong"
    if not isinstance(raw, list) or not raw:
        return [], [f"approved is a list of {how}"]
    shown = {footage_path(f, root) for f in gameplay_files(script)}
    out, problems = [], []
    for n, a in enumerate(raw, 1):
        where = f"approved[{n}]"
        if isinstance(a, dict) and "map" in a and a["map"] is not True:
            problems.append(f"{where}: map is true (these seconds show the game's full-screen map) or left out")
            continue
        if isinstance(a, dict) and "blood" in a and (a["blood"] is not True or "map" in a):
            problems.append(f"{where}: blood is true (what looks like blood in these seconds isn't) or left out, and never with map: "
                            "give each an entry of its own in approved")
            continue
        if not isinstance(a, dict) or set(a) - {"map", "blood"} != set(APPROVED_KEYS):
            problems.append(f"{where} must be {how}, and nothing else: {json.dumps(a, ensure_ascii=False)[:160]}")
            continue
        file, why = a["file"], a["why"]
        lo, hi = seconds_at(a["from_s"]), seconds_at(a["to_s"])
        bad = []
        if not isinstance(file, str) or footage_path(file, root) is None:
            bad.append("file is a video file of your footage")
        elif footage_path(file, root) not in shown:
            bad.append(f"{file} is not footage this script shows")
        if lo is None or hi is None:
            bad.append("from_s and to_s are seconds of the recording, such as 148 or \"2:28\"")
        elif hi <= lo:
            bad.append(f"from_s ({a['from_s']}) must come before to_s ({a['to_s']})")
        if not isinstance(why, str) or not why.strip():
            bad.append("why says what you saw in those seconds")
        elif preview.SAID_PRETENDED.match(why):          # Dec 22: a pretended approval (--preview) is never one in a script
            bad.append(f"why says it is only pretended ({why.strip()[:60]!r}): an approval is the owner's, for seconds they watched")
        if bad:
            problems += [f"{where}: {b}" for b in bad]
            continue
        out.append({"file": file, "from_s": float(lo), "to_s": float(hi), "why": why.strip(),
                    "path": footage_path(file, root), **{k: True for k in ("map", "blood") if k in a}})
    return out, problems


def approvals_text(approved):
    """claims.txt's part on the owner's approvals ("" when there are none)."""
    if not approved:
        return ""
    return "".join(f"\nAPPROVED BY YOU ({means})\n" + "".join(f"  {approval_line(x)}\n" for x in approved if approval_means(x) == means)
                   for means in dict.fromkeys(map(approval_means, approved)))


def map_lines(idx, segment, a, b):
    """What the index's model wrote about the part a..b of a menu_map segment: its sheets' lines there, or the segment's own
    when it has none. A sheet that calls those seconds something else no Short may show is said as that label. Every sheet
    counts (Dec 17, #8): one of another label whose line names a menu (NOT_A_MAP) is said as its line, so it stops them too;
    until then only sheets of a never-used label were read."""
    import index
    every = float(idx.get("every") or (idx.get("settings") or {}).get("every_s") or 6.0)
    there = [s for s in idx.get("sheets") or [] if float(s["t"]) < b - 1e-6 and a + 1e-6 < float(s["t"]) + every]
    lines = []
    for s in there:
        label, line = s.get("activity", MAP_LABEL), str(s.get("notable") or "")
        if label == MAP_LABEL or (label not in index.NEVER_USE and NOT_A_MAP.search(line)):
            lines.append(line)
        elif label in index.NEVER_USE:
            lines.append(f"({label})")
    if there:                            # Dec 18 (#2): the index's sheets for those seconds say what they are
        return lines
    return [str(n.get("text") or "") for n in segment.get("notable") or []          # ...and with none, the segment's
            if isinstance(n.get("t"), (int, float)) and float(n["t"]) < b - 1e-6 and a + 1e-6 < float(n["t"]) + every]


def approved_index(idx, spans, maps=()):
    """A copy of a recording's index in which the parts of its "cutscene" and "phone" segments inside spans ([(from_s,
    to_s)], the recording's seconds) count as usable. Nothing else changes: a menu or loading screen is never usable, and
    footage_short.clean() keeps its 0.5 s guard wherever a label goes on past a span's edge.
    maps (Dec 16): the spans approved with "map": true. Inside them a menu_map segment is usable where every line of the
    index for those seconds reads as a map (map_lines, reads_as_map), sheet by sheet; a menu in between stays never usable."""
    edges = sorted({t for span in spans for t in span})
    sheets = {float(s["t"]) for s in idx.get("sheets") or []} if maps else set()
    segments = []
    for s in idx.get("segments") or []:
        as_map = bool(maps) and s.get("activity") == MAP_LABEL
        if not (s.get("never_use") and (s.get("activity") in APPROVED_LABELS or as_map)):
            segments.append(s)
            continue
        cuts = [s["start_s"]] + [t for t in (sorted({*edges, *sheets}) if as_map else edges)
                                 if s["start_s"] < t < s["end_s"]] + [s["end_s"]]
        for x, y in zip(cuts, cuts[1:]):
            inside = any(a - 1e-6 <= x and y <= b + 1e-6 for a, b in (maps if as_map else spans))
            if as_map and inside:
                lines = map_lines(idx, s, x, y)
                inside = bool(lines) and all(map(reads_as_map, lines))
            segments.append(dict(s, start_s=x, end_s=y, never_use=not inside, **({"approved": True} if inside else {})))
    return dict(idx, segments=segments)


def read_index(path):
    """A recording's index, or None when it has none. One that is there and can't be read is an index.StateError: read as
    none, its cutscene and phone labels would not be checked."""
    import index
    return index.read_index(path)


def hidden_subtitles(run_log, spelled, root):
    """{file: [(from_s, to_s)]}: the seconds of each file shown by a shot with "hide_subtitles" (Dec 18), whose game subtitles
    are blurred in the Short, so the safety's subtitle reading skips them. spelled: a file's whole path to its spelling."""
    out = {}
    for v in run_log.get("visuals") or []:
        seconds = v.get("seconds")
        if not v.get("hide_subtitles") or not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
            continue
        for name, at in shown_sources(v):
            f = spelled.get(footage_path(name, root))
            if f is not None and isinstance(at, (int, float)) and not isinstance(at, bool):
                out.setdefault(f, []).append((float(at), float(at) + float(seconds)))
    return out


def without(spans, holes):
    """spans with the holes' seconds taken out: [(from_s, to_s)]."""
    out = []
    for a, b in spans:
        parts = [(a, b)]
        for x, y in holes:
            parts = [q for c, d in parts for q in ((c, min(d, x)), (max(c, y), d)) if q[1] - q[0] > 1e-6]
        out += parts
    return out


ONLY_HERE = "let through in this preview only"


def let_through(by):
    """How a flag about seconds an approval let through starts: the owner's approval, or a preview's pretended one (Dec 22)."""
    return "NEEDS YOUR APPROVAL" if by and all(x.get("pretended") for x in by) else "APPROVED"


def pretend_labels(idx, spans, shift, pad, approvals, pretend):
    """For a preview: pretend(...) an approval of every shot the index's labels would stop and an approval could let through (its
    cutscene and phone labels, or its map with "map": true). approvals(): those there are so far, in the recording's seconds."""
    import footage_short
    import library
    room = footage_short.GUARD_S + pad

    def clean(a, b, extra=None):
        by = [(lo, hi, x) for lo, hi, x in approvals()] + ([extra] if extra else [])
        return footage_short.clean(approved_index(idx, [(lo, hi) for lo, hi, _ in by], [(lo, hi) for lo, hi, x in by if x.get("map")]),
                                   a - pad, b + pad)
    for s in spans:
        a, b = float(s["start_s"]) + shift, float(s["end_s"]) + shift
        if clean(a, b):
            continue
        for as_map in (False, True):
            x = preview.span(s["video"], float(s["start_s"]), float(s["end_s"]), room, as_map)
            if clean(a, b, (x["from_s"] + shift, x["to_s"] + shift, x)):
                there = [y for y in idx.get("segments") or [] if y.get("never_use") and y["start_s"] < b + room and a - room < y["end_s"]]
                pretend(s, room, "the index calls " + " and ".join(
                    f"{library.hms(y['start_s'])}-{library.hms(y['end_s'])} {'a map' if y.get('activity') == MAP_LABEL else y.get('activity')}"
                    for y in there), as_map)
                break


def gameplay_checks(run_log, files, short, root=GTA_ROOT, shorts_dir=SHORTS_DIR, name=None, checker=None, hear=None,
                    library_dir=None, bank_file=None, log=print, approved=(), light=False, pretended=None):
    """What the owner's gameplay in a rendered Short may not have: (not_ready, flags, spans). spans: what of it got on
    screen, [[recording stem, from_s, to_s]], to record when the Short is READY. checker(game): the safety question
    (default safety.Checker over the library's cache, so the bank's saved answers are used again); hear(short): what
    Whisper hears ({"early": [(t, word)], "later": [...]}, speech.swearing), or None where it can't listen. Nothing that
    can't be checked passes: footage the log can't place, a recording that isn't there, a safety question that can't
    run. No faster-whisper is /launch's "listen once" flag. approved: approvals_of()'s list (Dec 1): inside those
    seconds of their file only, the index's "cutscene" and "phone" labels are let through (approved_index), and flagged;
    so are the safety question's "phone on screen" and "cutscene" answers on a sheet wholly inside one (Dec 1 b).
    light (Dec 15, --check): the index, the locks and the never-shown list alone, on an estimated log (planned_log); the
    safety question and Whisper, which need the render or a model, are not asked, and no spans are returned.
    pretended (Dec 22, --preview): a list. What only an approval of the owner's could let through is let through as a flag
    (NEEDS YOUR APPROVAL), and the seconds that would need it are added to the list (preview.py); nothing else changes."""
    import footage_short
    import index
    import library
    import safety
    library_dir = Path(library_dir or LIBRARY)
    # One spelling per file (R2#2): two spellings of one recording are one file, matched by its whole path
    spelled = {}
    for f in files:
        spelled.setdefault(footage_path(f, root), f)
    files = list(spelled.values())
    unplaced = []
    shown = footage_short.shown_spans(run_log, files, root, unplaced)
    hidden = hidden_subtitles(run_log, spelled, root)          # Dec 18: seconds whose game subtitles a shot blurs
    # Every piece of footage on screen is checked, each card of a compare too, not every file once (R2#2, Nov 30: a
    # compare's cards were never found, and a recording also shown in another shot passed): a piece the log can't place
    # is NOT READY
    not_ready, flags = list(unplaced), []
    for f in files:
        if not any(s["video"] == f for s in shown):
            not_ready.append(f"{f}: by the estimate no second of it gets on screen: its line is too short" if light else
                             f"{f}: the render's log doesn't say which seconds of it got on screen, so they can't be "
                             "checked (take the shot out or give it an \"at\")")
    if not shown:
        return not_ready, flags, []
    # The locks and the never-shown list matched by gameplay time (Dec 14): a lock under a saved clip's name blocks its
    # recording, and the reverse, also once the recording has left input (saved_clips.lock_view)
    import saved_clips
    known, _ = saved_clips.known_files(root, library_dir)
    used = saved_clips.lock_view(footage_short.load_used(shorts_dir), root, files=known)
    taken = ([tuple(s) for e in used["shorts"] if footage_short.locked(e) and e.get("name") != name
              for s in e.get("spans", [])] + footage_short.rejected_spans(used))
    safety_what = {"phone_screen": "phone on screen", "cutscene": "cutscene"}   # safety.WHAT's, for the never-shown list
    # Dec 24: an approval of what looks like blood is that alone; it is none of the label approvals below
    not_blood, approved = [x for x in approved if x.get("blood")], [x for x in approved if not x.get("blood")]

    def pretend(s, room, reason, as_map=False):
        """Approve one shot's seconds, with `room` more on each side, for this preview only, and write down that it is needed."""
        x = preview.span(s["video"], float(s["start_s"]), float(s["end_s"]), room, as_map)
        pretended.append({**x, "line": s["line"], "reason": reason})
        x = {**x, "why": preview.PRETEND_WHY, "path": footage_path(s["video"], root), "pretended": True}
        approved.append(x)
        return x
    never = saved_clips.never_view((index.read_record(bank_file or BANK_FILE, "moments") or {}).get("never_used", []),
                                   root, files=known)
    first = first_stretches(run_log, files, root=root)
    # moved: file -> (recording stem, from_s) or None
    checkers, work, moved = {}, None if light else Path(short).parent / "safety", {}
    for f in sorted({s["video"] for s in shown}):
        spans = [s for s in shown if s["video"] == f]
        path = Path(root) / f
        if not path.is_file():
            not_ready.append(f"{f} is not in {root}, so nothing of it could be checked")
            continue
        # A cut of a recording is checked as that recording, at its seconds there (GR#11); one whose recording isn't
        # written down is NOT READY, and gets the safety question alone. A saved clip placed by its name's time (Dec 13)
        # is checked pad wider on each side, as the names may be that far off
        place = footage_place(f, root)
        stem, shift, unknown, pad = place["recording"], place["from_s"], place["why"], place["pad_s"]
        if unknown:
            not_ready.append(unknown)
        moved[f] = (stem, shift, pad) if stem else None
        idx = read_index(library_dir / stem / "index.json") if stem else None
        if stem and idx is None:
            flags.append(f"NOT INDEXED: {stem} has no index, so its cutscene, menu, phone and loading labels could not "
                         f"be checked in {path.name}; the safety question "
                         + ("looks at every second of it when it is rendered" if light else
                            "looked at every second of it instead"))
        # The index's lines are in the recording's seconds and the safety looks in the file's: a cut's lines are moved back
        # by its place in the recording, as meme_short.cut_view does (Gemini #6, Dec 15: they were left out, so blood or a
        # child the index saw in a saved clip's first 7 s was only caught when the safety question saw it too)
        rec = {"sheets": [dict(s, t=round(float(s["t"]) - (shift or 0.0), 3)) for s in (idx or {}).get("sheets") or []],
               "every": float((idx or {}).get("every") or ((idx or {}).get("settings") or {}).get("every_s") or 6.0)}
        # The owner's approvals of this file, in the recording's seconds (a cut's shifted like its spans)
        of_file = lambda by: [(x["from_s"] + by, x["to_s"] + by, x) for x in approved if x["path"] == footage_path(f, root)]
        if pretended is not None and idx is not None:
            pretend_labels(idx, spans, shift, pad, lambda: of_file(shift), pretend)
        mine = of_file(shift) if stem else []
        maps = [(lo, hi) for lo, hi, x in mine if x.get("map")]
        view = approved_index(idx, [(lo, hi) for lo, hi, _ in mine], maps) if idx is not None and mine else idx
        labels = "cutscene, phone and map" if maps else "cutscene and phone"
        told = lambda a, b: "" if not maps else "".join(
            f"; the index says of {library.hms(max(s['start_s'], a))}-{library.hms(min(s['end_s'], b))}: "
            + " / ".join(map(repr, map_lines(idx, s, max(s["start_s"], a), min(s["end_s"], b)))) + ", and only what reads as a map is let "
            "through" for s in idx.get("segments") or [] if s.get("activity") == MAP_LABEL and s["start_s"] < b and a < s["end_s"])
        for s in spans if stem else []:
            a, b = float(s["start_s"]) + shift, float(s["end_s"]) + shift
            where = (f"line {s['line']}: {stem if shift else path.name} {library.hms(a)}-{library.hms(b)} ({s['what']}"
                     + (f", in the cut {path.name})" if stem != path.stem else ")"))
            if idx is not None and not footage_short.clean(view, a - pad, b + pad):
                not_ready.append(f"{where} is not clean footage in the index: a cutscene, menu, phone call or loading "
                                 f"screen is in it or within {footage_short.GUARD_S:g} s"
                                 + (f"; your approval lets only the {labels} labels through, inside its seconds "
                                    "only (" + "; ".join(approval_line(x) for _, _, x in mine if not x.get("pretended")) + ")"
                                    if any(not x.get("pretended") for _, _, x in mine) else "")
                                 + told(a - pad, b + pad))
            elif view is not idx and not footage_short.clean(idx, a - pad, b + pad):
                # the same pad as the clean check (Gemini #11, Dec 14): a label let through inside the pad is flagged too
                g = footage_short.GUARD_S + pad
                by = [x for lo, hi, x in mine if lo < b + g and a - g < hi]
                flags.append(f"{let_through(by)}: {where} has the index's {labels.replace(' and ', ' or ')} label in it or within {g:g} s, "
                             + ("let through in this preview only: " if let_through(by) != "APPROVED" else "let through by your approval: ")
                             + "; ".join(approval_line(x) for x in by))
            # ...and a cut's own name at its own seconds too: a lock written under a saved clip's name before Dec 13
            hit = [(x, y) for v, x, y in taken if (v == stem and a - pad < y and x < b + pad)
                   or (v == path.stem != stem and float(s["start_s"]) < y and x < float(s["end_s"]))]
            if hit:
                not_ready.append(f"{where} shows posted or rejected footage ({hit[0][0]:.1f}-{hit[0][1]:.1f} s)")
            # ...and under a cut's own name at its own seconds (Gemini #11, Dec 14): a cut a _sources.json places
            # outside marked has no time in its name, so the never-shown list can't be matched on it by time
            for n in never:
                if ((n.get("video") == stem and a - pad < n["end_s"] and n["start_s"] < b + pad)
                        or (n.get("video") == path.stem != stem and float(s["start_s"]) < n["end_s"]
                            and n["start_s"] < float(s["end_s"]))):
                    # Dec 17: its reasons are the bank's saved safety answers; only cutscene and phone, with the whole shot
                    # inside seconds the owner approved, are a flag there, as the safety question's own answer is (Dec 1 b)
                    why, by = n.get("why") or [], [x for lo, hi, x in mine if lo - 1e-6 <= a and b <= hi + 1e-6]
                    may = bool(why) and set(why) <= {safety_what[k] for k in APPROVED_SAFETY}
                    if may and pretended is not None and not any(not x.get("pretended") for x in by):
                        by = [*by, pretend(s, footage_short.GUARD_S + pad, f"the bank never shows {n.get('id')}: the safety question "
                                                                           f"saw {' and '.join(why)} there")]
                    if may and by:
                        flags.append(f"{let_through(by)}: {where}: the bank never shows {n.get('id')} ({'; '.join(why)}: the safety "
                                     f"question's answer), {'inside seconds you approved' if let_through(by) == 'APPROVED' else ONLY_HERE}"
                                     ", so a flag, not a block: "
                                     + "; ".join(approval_line(x) for x in by) + ". Look at it")
                        continue
                    not_ready.append(f"{where}: the bank never shows {n.get('id')}: {'; '.join(n.get('why', []))}")
        if light:
            continue
        # The game the safety question is asked about: the recording's (a cut's own name has no "VI_": it was asked as
        # GTA V, GR#11); a cut whose recording isn't known is the owner's GTA 6 footage, all of it since Nov 19
        # (Dec 10: an index's own profile, whatever it is called: gta6, gta6_bigmap or gta6_nohud)
        game = "GTA 6" if unknown or library.game_name(idx, stem) == "GTA 6" or "VI_" in (stem or "") else "GTA V"
        try:
            if game not in checkers:
                checkers[game] = (checker or (lambda g: safety.Checker(g, library_dir / "_cache", log=log)))(game)
            ck = checkers[game]
            # The owner's approvals of this file in its own seconds, as the safety sheets are (Dec 1 b)
            for s in spans:
                a, b = float(s["start_s"]), float(s["end_s"])
                where = f"line {s['line']}: {path.name} {library.hms(a)}-{library.hms(b)}"
                sheets = ck.look(str(path), a, b, safety.EVERY_S, work)
                for x in sheets if pretended is not None else []:       # what a yes of the safety question would need (Dec 22)
                    said = x.get("answer") or {}
                    saw = [k for k in APPROVED_SAFETY if said.get(k)]
                    a_map = bool(said.get(MAP_ANSWER)) and reads_as_map(said.get("note"))
                    given = [y for lo, hi, y in of_file(0.0) if lo - 1e-6 <= x["from_s"] and x["to_s"] <= hi + 1e-6
                             and not y.get("pretended")]
                    if (saw and not given) or (a_map and not any(y.get("map") for y in given)):
                        pretend(s, footage_short.GUARD_S + pad, "the safety question saw " + " and ".join(
                            [safety.WHAT[k] for k in saw] + (["the game's map"] if a_map else [])), a_map)
                here = of_file(0.0)
                # A sheet with an answer, wholly inside an approval: its phone and cutscene answers are flags; a sheet
                # reaching outside, or with no usable answer, blocks as before
                ok = [(x, [y for lo, hi, y in here if lo - 1e-6 <= x["from_s"] and x["to_s"] <= hi + 1e-6])
                      for x in sheets if x.get("answer") is not None]
                ok = [(x, by) for x, by in ok if by]
                inside = [x for x, _ in ok]
                rest = [x for x in sheets if not any(x is y for y in inside)]
                rest, dark = safety.dark_not_black(rest, path)       # night gameplay isn't a black screen (Dec 17)
                flags += [f"{where}: {d}" for d in dark]
                not_ready += [f"{where}: {w}" for w in safety.fmt(safety.found(rest, safety.BLOCKING))]
                # A sheet inside a map approval whose own note reads as a map: "menu or map" is a flag there too (Dec 16)
                shows_map = [x for x, by in ok if any(y.get("map") for y in by) and reads_as_map(x["answer"].get("note"))]
                not_ready += [f"{where}: {w}" for w in safety.fmt(safety.found(
                    [x for x in inside if not any(x is y for y in shows_map)],
                    tuple(k for k in safety.BLOCKING if k not in APPROVED_SAFETY)))]
                not_ready += [f"{where}: {w}" for w in safety.fmt(safety.found(
                    shows_map, tuple(k for k in safety.BLOCKING if k not in (*APPROVED_SAFETY, MAP_ANSWER))))]
                flags += [f"{let_through(by)}: {where}: the safety question saw {what} at {library.hms(x['from_s'])}-"
                          f"{library.hms(x['to_s'])}, {'inside seconds you approved' if let_through(by) == 'APPROVED' else ONLY_HERE}, "
                          "so a flag, not a block: "
                          + "; ".join(approval_line(y) for y in by) + ". Look at it"
                          for x, by in ok for _, _, what in safety.found([x], (*APPROVED_SAFETY, *(
                              [MAP_ANSWER] if any(x is y for y in shows_map) else [])))]
                watched = [x for x in not_blood if x["path"] == footage_path(f, root) and x["from_s"] < b and a < x["to_s"]]
                never_ok = safety.never_shown(rec, sheets, a, b)
                stops = safety.never_shown(rec, sheets, a, b, [(x["from_s"], x["to_s"]) for x in watched]) if watched else never_ok
                not_ready += [f"{where}: never shown: {w}" for w in stops]
                if len(stops) < len(never_ok):            # only the pair "a body and blood", the last one, can go
                    flags.append(f"APPROVED: {where}: never shown but for your word: {never_ok[-1]}; you say it isn't blood, so a flag, "
                                 "not a block: " + "; ".join(approval_line(x) for x in watched) + ". Look at it")
                flags += [f"BLOOD at {path.name} {library.hms(x)}-{library.hms(y)}: look at it"
                          for x, y, _ in safety.found(sheets, ("blood_or_gore",))]
                subs = without([(max(a, x), min(b, y)) for x, y, _ in safety.found(sheets, ("subtitles",))], hidden.get(f, []))
                flags += [f"PROFANITY at {path.name} {library.hms(x)}: {what}"
                          for x, y, what in safety.swearing_in(ck, str(path), subs, work)]
            early = [(a, b) for g, a, b in first if g == f]
            if early:
                # Dec 18: a shot that hides the game's subtitles has nothing to read there; its blood is still looked for
                bad = (safety.bad_start(ck, rec, str(path), early, work) if not hidden.get(f) else
                       safety.gore_in(ck, rec, str(path), early, work)
                       + safety.swearing_in(ck, str(path), without(early, hidden[f]), work))
                not_ready += [f"{path.name}: in the Short's first 7 s: {w}" for w in safety.fmt(bad)]
        except Exception as e:           # no Ollama, no memory, a broken answer: unchecked footage is not safe footage
            not_ready.append(f"{path.name}: the safety question could not run ({type(e).__name__}: {e}); start the Ollama "
                             "app and make the Short again")
    if light:
        return list(dict.fromkeys(not_ready)), list(dict.fromkeys(flags)), []
    for ck in checkers.values():         # one heavy job at a time: the model leaves memory before Whisper
        if getattr(ck, "calls", 0):
            ck.unload(ck.model)
    if hear is None:
        import speech
        hear = speech.swearing if speech.available() else (lambda p: None)
    try:
        heard = hear(short)
    except Exception as e:               # as /launch: a broken speech check keeps the "listen once" flag
        log(f"  Note: the speech check failed ({e})")
        heard = None
    if heard is None:
        flags.append("SOUND: spoken swearing is NOT checked (no speech-to-text): listen once before uploading")
    else:
        if heard.get("early"):
            not_ready.append("spoken swearing in the first 7 s (speech check): "
                             + ", ".join(f"{w!r} at {t:.1f} s" for t, w in heard["early"]))
        flags += [f"SWEARING: {w!r} is said at {t:.1f} s (speech check); cut it or mute that part"
                  for t, w in heard.get("later", [])]
    flags += listen_flags(listen_spans(run_log), heard)       # every second of the game's own sound (Dec 17, #1)
    # What got on screen, in the recordings' own seconds (a cut's shifted to its recording: that is what a lock names;
    # a saved clip placed by its name's time, pad wider on each side)
    spans = sorted({(moved[s["video"]][0], round(s["start_s"] + moved[s["video"]][1] - moved[s["video"]][2], 3),
                     round(s["end_s"] + moved[s["video"]][1] + moved[s["video"]][2], 3)) if moved.get(s["video"])
                    else (Path(s["video"]).stem, s["start_s"], s["end_s"]) for s in shown})
    return list(dict.fromkeys(not_ready)), list(dict.fromkeys(flags)), [list(s) for s in spans]


# --- What --check says without a render (Dec 15) ---
# Until then these showed only after a whole render: footage already posted, a cutscene label nobody approved, a Short that
# is too long.

# Spoken words a second of the finished Shorts in shorts\\<date>-<title> by the voice's speed (log.json: pacing's words /
# length_s, read Dec 15): (slowest, usual, fastest). Speed 1.0: 7 Shorts, 2.93 to 3.82, the three made in December
# 3.70-3.82; 1.1: 4, 2.72 to 3.02 (Nov 11-17, full of dates and numbers, which take longer to say); 1.2: 4, 3.73 to 4.11.
WORD_RATES = {1.0: (2.93, 3.71, 3.82), 1.1: (2.72, 2.84, 3.02), 1.2: (3.73, 3.90, 4.11)}
ESTIMATE_OFF_S = (1.0, 0.8)   # how much sooner and later than planned_log's estimate a shot may stop: the most in the 7
                              # Shorts of Nov 28 to Dec 11 was 0.97 and 0.77 s (116 shots; 9 in 10 within 0.5 s)


def word_rate(speed):
    """(slowest, usual, fastest, the speed measured): spoken words a second at a voice speed. At a speed no finished Short
    has, the nearest measured one's, scaled by the speed."""
    near = min(WORD_RATES, key=lambda s: (abs(s - speed), s))
    return (*(r * speed / near for r in WORD_RATES[near]), near)


def length_check(words, speed, limits, game_s=0.0):
    """(problems, warnings, what to print) on how long a script of so many spoken words is, estimated. NOT READY only when
    even the measured rate that suits it best puts it outside the limits (a render of it can't be READY); a warning when
    only some do. game_s: the seconds of its game-audio shots, with no voice over them (Dec 16)."""
    slow, usual, fast, near = word_rate(speed)
    lo, hi = words / fast + game_s, words / slow + game_s
    how = (f"{words} spoken words at speed {speed:g}, measured at {slow:.2f}-{fast:.2f} words a second" if speed == near else
           f"{words} spoken words at speed {speed:g}: {slow:.2f}-{fast:.2f} words a second, scaled from speed {near:g}, not "
           "measured")
    how += f"; and {game_s:g} s of game audio with no voice" if game_s else ""
    text = f"about {words / usual + game_s:.0f} s ({lo:.0f}-{hi:.0f} s; {how}); the limits are {limits[0]}-{limits[1]} s"
    if lo > limits[1] or hi < limits[0]:
        return [f"the Short is too {'long' if lo > limits[1] else 'short'} by its word count: {text}"], [], text
    over, under = hi > limits[1], lo < limits[0]
    return [], [f"the Short may be too {'long' if over else 'short'} by its word count: {text}"] if over or under else [], text


def length_limits(settings):
    """(shortest, longest) seconds of a Short whose script or series says so ("length_s", Dec 16), or None."""
    chosen = (settings or {}).get("settings", {}).get("length_s")
    return tuple(chosen["value"]) if chosen else None


def planned_log(resolved, root, rate):
    """What a render's log.json would say is on screen, estimated without the voice: {"visuals": [...]} with the keys
    gameplay_checks reads. Each line is as long as its words at `rate` words a second; the rest is explainer.py's own plan
    (plan_slots, plan_videos), so a shot's start in the footage is exact, and so is the length of one with "seconds"; only
    where the others stop is estimated. Game-audio shots (Dec 16) stand where the render puts them, with what
    game_audio_checks reads (game_shot_keys)."""
    import explainer
    with tempfile.TemporaryDirectory(prefix="check_") as tmp:
        path = Path(tmp) / "script.json"
        path.write_text(json.dumps(resolved, ensure_ascii=False), encoding="utf-8")
        script = explainer.load_script(path, Path(root))
    starts, at = [], 0.0
    for line in script["lines"]:
        starts.append(at)
        at += spoken_words({"lines": [line]}) / rate
        at += sum(map(explainer.game_seconds, explainer.split_game(line["visuals"])[::2]))       # the voice waits for them
    total = round(at * explainer.FPS)
    slots = explainer.plan_slots(script["lines"], starts, total, script["loop_ending"])
    explainer.plan_videos(slots)
    faults = explainer.game_shot_faults(slots)
    if script["top_banner"]:              # the render's own check of what reaches under the banner (Dec 17, #9)
        drawn = copy.deepcopy(slots)
        explainer.assign_motions(drawn, script["slug"])
        explainer.assign_backgrounds(drawn)
        pill = copy.deepcopy(script.get("end_pill"))
        if pill:
            explainer.place_end_pill(pill, drawn, total)
        faults += explainer.top_banner_problems(script["lines"], drawn, script["top_banner"], pill, total)
    return {"visuals": [{"line": s["line"] + 1, "source": s["visual"]["source"], "start_s": round(s["start"] / explainer.FPS, 3),
                         "seconds": round(s["frames"] / explainer.FPS, 3), "loop_tail": bool(s.get("loop_tail")),
                         "source_start_s": round(s["start_s"], 3) if "start_s" in s else None,
                         "behind": s["visual"]["bg"]["source"] if "bg" in s["visual"] else None,
                         "halves": explainer.halves_of(s["visual"]),
                         "estimated": not s.get("loop_tail")
                         and s["frames"] != round((s["visual"].get("seconds") or 0) * explainer.FPS),
                         "follows": bool(s["visual"].get("follows")), "sound": bool(s["visual"].get("sound")),
                         "kind": s["visual"]["kind"], "layout": s["visual"].get("layout") or s["visual"]["kind"],
                         "card_aspect": s["visual"].get("card_aspect") if s["visual"].get("layout") == "framed" else None,
                         **shown_crop(s["visual"]),
                         **({"hide_subtitles": True} if s["visual"].get("hide_subtitles") else {}),
                         **({"tighter": s["visual"]["tighter"]} if s["visual"].get("tighter") else {}),          # Dec 22: as a finished log says it
                         **explainer.inset_key(s["visual"]),                                        # Dec 24
                         **({"min_seconds": True} if s["visual"].get("min_seconds") else {}),       # Dec 18 (#5)
                         **explainer.game_shot_keys(s)} for s in slots],
            "faults": faults, "locks": [r for line in script["lines"] for v in line["visuals"] for r in [explainer.lock_report(v)] if r]}


def shown_crop(visual):
    """{"crop", "size"}: the part of a video a shot shows (explainer.crop_box, in its own pixels), or {} for anything else."""
    import explainer
    if visual.get("kind") != "video" or "size" not in visual:
        return {}
    try:
        return {"crop": list(explainer.crop_box(visual)[:4]), "size": list(visual["size"])}
    except (KeyError, TypeError):
        return {}


def follows_problems(run_log):
    """Game-audio shots of the estimated log that run on ("follows": true) from a shot of the same file whose length is only
    estimated (Dec 17, #4 of the review of PR 69): where their footage starts is then known only after the render, so their
    sound, subtitles, labels and locks can't be checked before it. Refused: give that shot its "seconds", or this one its own
    "at" without "follows"."""
    problems, visuals = [], [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    for before, v in zip(visuals, visuals[1:]):
        # Dec 18 (#5): the same file however it is spelled, a text card's background (explainer.plan_videos runs on from it),
        # and a shot whose "min_seconds" lets its length change at the render
        shown = footage_path(before.get("behind") or footage_name(before))
        if (v.get("audio") == "game" and v.get("follows") and (before.get("estimated") or before.get("min_seconds"))
                and shown is not None and shown == footage_path(footage_name(v))):
            problems.append(f"line {v['line']}: {Path(footage_name(v)).name}: this game-audio shot \"follows\" the shot before it, "
                            "whose length is only estimated, so where its footage starts isn't known before the render: give "
                            "the shot before it its \"seconds\", or this one its own \"at\" without \"follows\"")
    return problems


GAME_QUIET_DB = -36.0         # a game-audio shot whose loudest 0.1 s is under this stays faint at the most it is raised


def game_audio_checks(run_log, root):
    """(problems, warnings) of a Short's game-audio shots (Dec 16), from the estimated log (--check, and before a render) or
    the render's own: one with no sound, or none for half a second of it, stops the Short (explainer.silent_stretch); so
    does one whose crop cuts the game's own subtitles (subtitle_crop.py). It reads only those shots' few seconds."""
    import explainer
    import subtitle_crop
    problems, warnings = [], []
    for v in run_log.get("visuals") or []:
        if v.get("audio") != "game" or v.get("loop_tail"):
            continue
        name, at, seconds = footage_name(v), float(v["source_start_s"]), float(v["seconds"])
        where = f"line {v['line']}: {Path(name).name} {clock(at)}-{clock(at + seconds)}"
        levels = explainer.sound_levels(Path(root) / name, at, seconds)
        quiet = explainer.silent_stretch(levels)
        if quiet:
            problems.append(f"{where}: a game-audio shot with no sound: {clock(at + quiet[0])}-{clock(at + quiet[1])} of the "
                            "recording is silent")
        elif max(levels) < GAME_QUIET_DB:
            warnings.append(f"{where}: its sound is faint (its loudest moment is {max(levels):.0f} dB); it is raised by "
                            f"{explainer.GAME_SHOT_MAX_GAIN_DB:g} dB at most, so listen to it")
        if seconds > explainer.MAX_GAP_S and not v.get("marks"):
            warnings.append(f"{where}: nothing changes on screen for {seconds:g} s, and the pacing check stops a Short at "
                            f"{explainer.MAX_GAP_S:g} s: split it in two framings, the second with \"follows\": true")
        if v.get("hide_subtitles"):          # Dec 18: blurred in the picture, so no crop can cut them
            continue
        try:
            cut = subtitle_crop.cut_by(Path(root) / name, at, seconds, v["crop"], v["size"])
        except subtitle_crop.SubtitleError as e:          # Dec 17 (#2): what can't be looked at is no pass
            problems.append(f"{where}: the subtitle check could not run, so it can't say the crop keeps the game's subtitles: {e}")
            continue
        if cut and not (cut.crop_left <= cut.left - subtitle_crop.PAD and cut.right + subtitle_crop.PAD <= cut.crop_right):
            problems.append(f"{where}: the game's subtitles reach from {cut[0]:.0%} to {cut[1]:.0%} of the frame's width, and "
                            f"this shot shows {cut[2]:.0%} to {cut[3]:.0%}: use a card with \"card_aspect\": \"16:9\"")
        elif cut:
            problems.append(f"{where}: the game's subtitles are at {cut.top:.0%} to {cut.bottom:.0%} of the frame's height, and "
                            f"this shot shows {cut.crop_top:.0%} to {cut.crop_bottom:.0%} of it: show the bottom of the frame, or use a "
                            "card with \"card_aspect\": \"16:9\"")
    return problems, warnings


# --- Listen to it (Dec 17, #1 of the review of PR 69): Whisper misses a lot of game speech, so every second of the game's own
# sound is flagged for the owner's ears, and "no words heard" never reads as clean ---

def listen_spans(run_log):
    """[(where, from_s, to_s, kind)] of the seconds of a Short where the game's own sound is what you hear: each game-audio shot
    ("game"), and the payoff flash when it plays its sound under the hook line ("flash"). Seconds of the Short."""
    out = []
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    flash = bool((run_log.get("payoff_first") or {}).get("used")) and visuals and visuals[0].get("sound")
    for k, v in enumerate(visuals):
        kind = "game" if v.get("audio") == "game" else "flash" if k == 0 and flash else None
        if kind is None:
            continue
        a, seconds = float(v["start_s"]), float(v["seconds"])
        at = v.get("source_start_s")
        what = (f"{Path(footage_name(v)).name} {clock(float(at))}-{clock(float(at) + seconds)}" if isinstance(at, (int, float))
                else str(v.get("source")))
        out.append(((f"line {v['line']}: " if kind == "game" else "the opening flash: ") + what, a, a + seconds, kind))
    return out


def listen_flags(spans, heard=None, light=False):
    """One flag for each of listen_spans: "listen to it", with what Whisper heard there when it ran (heard: speech.swearing's
    answer with its "heard" word times), and never as if no word heard meant clean. light: --check, which runs no Whisper."""
    flags = []
    times = heard.get("heard") if isinstance(heard, dict) else None
    for where, a, b, kind in spans:
        head = f"LISTEN: {where}, {a:.1f}-{b:.1f} s of the Short"
        if kind == "flash":
            flags.append(f"{head}: the game's own sound plays under the hook line, and the voice speaks over it, so no word "
                         "count can say what the game says there: listen to it")
        elif light:
            flags.append(f"{head}: the game's own sound, with no voice: listen to it (--check runs no Whisper, so nothing is "
                         "known yet of what is said there)")
        elif times is None:
            flags.append(f"{head}: the game's own sound; speech-to-text did not run here, so what is said there is not "
                         "checked: listen to it")
        else:
            said = [w for t0, t1, w in times if t0 < b and a < t1]
            flags.append(f"{head}: Whisper heard " + (f"{len(said)} word{'s' if len(said) != 1 else ''} there ("
                                                      + repr(" ".join(said)) + "); it misses much game speech: listen to it"
                                                      if said else "no words there, which is not the same as clean (it "
                                                      "misses much game speech): listen to it"))
    return flags


def footage_name(visual):
    """The file a log entry shows, as the script spells it."""
    return str(visual.get("source") or "").split("@")[0].strip()


# --- The opening report (Dec 16): what a viewer gets in the first 1.5 s, printed by --check for a script that uses a series or
# another setting of Dec 16, or with --opening. It stops nothing: its rules come later ---
OPENING_S = 1.5
FIRST_WORD_S = (0.03, 0.11)               # when the voice's first word starts in the 16 finished info Shorts to Dec 15 (log.json)


OPENED_ON = (5.8, 10.1)                   # opening_report's own movement number for the info Shorts posted Dec 7, 10, 11 and 15


def index_says(name, at, seconds, root, library_dir):
    """What the index calls those seconds of a footage file, in a few words."""
    place = footage_place(name, root)
    if place["recording"] is None:
        return "not placed in a recording, so not in the index"
    idx = read_index(Path(library_dir or LIBRARY) / place["recording"] / "index.json")
    if idx is None:
        return "not indexed"
    a = at + place["from_s"]
    there = [s for s in idx.get("segments") or [] if s["start_s"] < a + seconds and a < s["end_s"]]
    return " then ".join(s["activity"] + (f", {s['max_stars']} stars" if s.get("max_stars") else "")
                         + (" (never shown unless you approve it)" if s.get("never_use") else "") for s in there) or "nothing"


def text_at_start(resolved):
    """The words our own drawings have on screen in the very first frame, each with what it is ([] when there are none)."""
    first = next(iter(beats_of((resolved.get("lines") or [{}])[0])), None)
    out = []
    if resolved.get("open_card"):
        out.append(("the open card", resolved["open_card"]))
    if isinstance(resolved.get("top_banner"), dict):
        out.append(("the top banner", resolved["top_banner"].get("text")))
    if isinstance(first, str) and first.startswith("card:"):
        out.append(("a text card", first[5:]))
    if isinstance(first, dict):
        label = first.get("label") or (first.get("top") or {}).get("label")
        label = label.get("text") if isinstance(label, dict) else label
        out += [(what, text) for what, text in (("a text card", first.get("card")), ("a snippet", first.get("text") if first.get("beat")
                == "snippet" else None), ("the game-audio shot's caption", first.get("caption")),
                ("the first shot's label", None if resolved.get("open_card") else label)) if text]
    return out


def opening_report(run_log, resolved, root, library_dir=None):
    """The lines --check prints about 0.0-1.5 s, from the estimated log: what is on screen (file, second, the index's label),
    how much its picture moves, whether words are on screen in the first frame, and when the first word is said. The
    movement is meme mode's rule 2 measure (meme_short.start_series: the mean change between frames of a small gray copy,
    0-255) on those seconds of the recording, the whole frame. Rule 2's verdict isn't used: it compares the first second
    with the rest of the finished cut, and --check has made none (a --review render has it, in opening.json)."""
    import meme_short
    out, busiest, unmeasured = [f"  Opening report, 0.0-{OPENING_S:g} s (it stops nothing):"], None, []
    for v in run_log.get("visuals") or []:
        start = float(v["start_s"])
        seconds = min(float(v["seconds"]), OPENING_S - start)
        if v.get("loop_tail") or seconds < 0.05:
            continue
        for name, at in shown_sources(v):
            what = f"    {start:.1f}-{start + seconds:.1f} s: "
            if not isinstance(at, (int, float)) or Path(name).suffix.lower() not in VIDEO_EXTS:
                out.append(what + f"{v.get('source')}: a still picture, so only our slow zoom moves it")
                continue
            behind = " (blurred behind a text card)" if v.get("behind") else ""
            out.append(what + f"{Path(name).name} at {clock(at)}-{clock(at + seconds)}{behind}; the index says: "
                       + (index_says(name, at, seconds, root, library_dir) if name in gameplay_files(resolved) else "(Rockstar's)"))
            try:
                moves = meme_short.start_series(Path(root) / name, at, seconds)[0]
            except (OSError, subprocess.CalledProcessError):
                unmeasured.append(Path(name).name)
                continue
            for i in range(len(moves) - 1):
                pair = ((moves[i] + moves[i + 1]) / 2, start + (i + 1) * meme_short.STEP_S)
                busiest = pair if busiest is None or pair[0] > busiest[0] else busiest
    if busiest:
        out.append(f"    Movement: its busiest 0.2 s changes {busiest[0]:.2f} of 255, at {busiest[1]:.1f} s (a frozen picture is 0; "
                   f"the info Shorts of Dec 7 to 15 opened on {OPENED_ON[0]:g}-{OPENED_ON[1]:g})")
        if busiest[0] < meme_short.START_PIC_FLOOR:
            out.append(f"    WARNING: the opening hardly moves (under {meme_short.START_PIC_FLOOR:g}, meme rule 2's floor)")
    if unmeasured:
        out.append(f"    Movement: not measured in {', '.join(unmeasured)} (the measure needs a file with picture and sound)")
    first = next((v for v in run_log.get("visuals") or [] if not v.get("loop_tail") and float(v["start_s"]) < 0.05), None)
    if first and (first.get("layout") == "framed" or first.get("kind") in ("card", "snippet", "compare", "count")):
        shape = f" ({first['card_aspect']})" if first.get("card_aspect") else ""
        out.append(f"    WARNING: the first shot is a card{shape}, not full screen: a phone shows it small (Dec 18: a payoff "
                   "is full screen or a lock-on)")

    def crop_of(v):
        shown = [(n, at) for n, at in shown_sources(v) if isinstance(at, (int, float)) and Path(n).suffix.lower() in VIDEO_EXTS]
        return (Path(root) / shown[0][0], float(shown[0][1]), v["crop"]) if shown and v.get("crop") else None
    light, measured = opening_light(run_log.get("visuals") or [], root, crop_of)
    if light is not None:
        out.append(f"    Light: {light:.1f} of 255, the recording's gray level under each shot's crop ({measured:.1f} s of the "
                   f"opening); the darkest opening you posted is {OPENING_DARK:g}")
        if light < OPENING_DARK:
            out.append(f"    WARNING: the opening is darker than any Short you posted ({light:.1f}; the darkest opened on "
                       f"{OPENING_DARK:g}): pick a brighter first shot")
    words = text_at_start(resolved)
    lead = sum(float(b.get("seconds") or 0) for b in leading_game_shots(resolved))
    low, high = (lead + x for x in FIRST_WORD_S)
    said = next(iter(str((resolved.get("lines") or [{}])[0].get("say") or "").split()), "")
    out.append("    Words on screen at 0.0 s: " + (", ".join(f"{what} {str(text).strip()!r}" for what, text in words) if words else
               f"none; the first caption comes with the first word, by about {high:.2f} s"))
    if not words:
        out.append("    WARNING: no words on screen in the first frame")
    out.append(f"    First spoken word: {said!r} at about {low:.2f}-{high:.2f} s"
               + (f", after {lead:g} s of game audio" if lead else "") + " (where it starts in every finished Short)")
    if high > HOOK_VOICE_BY_S:
        out.append(f"    WARNING: nobody speaks in the first {HOOK_VOICE_BY_S:g} s")
    return out


# --- B (Dec 18): the opening's card and light. "Light" is the recording's own gray level (0-255, the Y plane, as ffmpeg's gray
# reads it) under each shot's crop, 4 frames a second over the opening, averaged by how long each shot is up: what --check can
# measure before anything is rendered. OPENING_DARK is the darkest opening of the owner's posted Shorts measured so
# (posted_opening_lights; 10 of the 22 posted have a log.json naming their opening footage, Dec 18): 10b, "Rob a GTA 6 pawn
# shop with zero stars" (drafts-2026-11-28). safety.dark_not_black (Dec 17) is no such limit: it only decides whether the
# safety question's "loading or black screen" is a real black screen or night gameplay ---
OPENING_DARK = 51.0
LIGHT_FPS = 4


def picture_light(path, at, seconds, crop):
    """The mean gray (0-255) of a video's frames at..at+seconds under crop (x, y, width, height in its own pixels; the crop
    keeps the frame's whole height, as every full shot and card of a 16:9 recording does), LIGHT_FPS a second; None when no
    frame could be read."""
    import numpy as np
    x, _, w, _ = (int(round(n)) for n in crop)
    done = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(float(at), 0):.3f}", "-i", str(path), "-t", f"{seconds:.3f}",
                           "-an", "-vf", f"fps={LIGHT_FPS},crop={w}:ih:{x}:0,scale=36:64:flags=area,format=gray", "-f", "rawvideo",
                           "-"], capture_output=True)
    frames = np.frombuffer(done.stdout[:len(done.stdout) // 2304 * 2304], np.uint8).reshape(-1, 64, 36)
    return float(frames.mean()) if len(frames) else None


def opening_light(visuals, root, crop_of):
    """(light, how many seconds were measured) of the opening's footage, OPENING_S from 0:00: each shot under its crop
    (crop_of(visual) -> (path, crop) or None for one that can't be measured), weighted by its seconds in the opening."""
    total = weight = 0.0
    for v in visuals:
        start, seconds = float(v.get("start_s") or 0.0), float(v.get("seconds") or 0.0)
        seconds = min(seconds, OPENING_S - start)
        if v.get("loop_tail") or seconds < 0.05:
            continue
        got = crop_of(v)
        if not got:
            continue
        path, at, crop = got
        light = picture_light(path, at, seconds, crop)
        if light is not None:
            total, weight = total + light * seconds, weight + seconds
    return (total / weight if weight else None), weight


def posted_opening_lights(shorts_dir=SHORTS_DIR, root=GTA_ROOT):
    """[(name, light)] of every Short _used_footage.json says the owner posted: its opening measured as --check measures one,
    from its log.json (each shot's file, second, focus and card shape) on the recording; light None where the log names no
    footage it can find. It only reads."""
    import explainer
    import footage_short
    used = footage_short.load_used(shorts_dir).get("shorts") or []
    out = []
    for entry in used:
        if entry.get("status") != "posted":
            continue
        name = str(entry.get("name") or "")
        stem, _, where = name.partition("@")
        where = where.split(" ")[0]
        folders = [Path(shorts_dir) / stem] if where in ("", "shorts") else [Path(shorts_dir) / where / stem,
                                                                             Path(shorts_dir) / where, Path(shorts_dir) / stem]
        folder = next((f for f in folders if (f / "log.json").is_file()), None)
        if folder is None:
            out.append((name, None))
            continue
        try:
            log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append((name, None))
            continue

        def crop_of(v):
            m = re.match(r"(.+?\.(?:webm|mp4|mkv|mov))@", str(v.get("source") or ""), re.I)
            at = v.get("source_start_s")
            if not m or not isinstance(at, (int, float)):
                return None
            path = Path(m.group(1))
            path = path if path.is_absolute() else Path(root) / path
            if not path.is_file():
                return None
            video = explainer.stream_of(explainer.probe(str(path)), "video") or {}
            size = (int(video.get("width") or 0), int(video.get("height") or 0))
            if not all(size):
                return None
            focus = v.get("focus")
            fx, fy = (focus[0], focus[1]) if isinstance(focus, list) else (focus if isinstance(focus, (int, float)) else 0.5, 0.5)
            framed = v.get("layout") == "framed" or v.get("beat") == "card"
            aspect = explainer.CARD_ASPECTS.get(v.get("card_aspect")) if framed else None
            return path, float(at), explainer.crop_box({"size": size, "focus": fx, "focus_y": fy,
                                                         "aspect": aspect or (explainer.W, explainer.H)})[:4]
        out.append((name, opening_light(log.get("visuals") or [], root, crop_of)[0]))
    return out


# --- One story (Dec 18, Part 2 A): the owner rejected Part 4 (Dec 18): its line 1 started the security car's story and then
# jumped to other things. A Short of the "story" series (one_story on) tells one event, in order after its opening payoff.
# --check says so, or warns; it never stops a Short ---
STORY_GAP_S = 90.0          # one event's shots may be this far apart in the recording: Short 3's drive from the red light to the
                            # burning field (_20261217165506, 1:54 to 3:00) is 66 s of one event
STORY_BACK_S = 0.25         # a shot that starts this much earlier in the recording than the one before it goes back


def story_shots(run_log, root, payoff_used):
    """The footage shots after the opening payoff, in the Short's order: [{line, rec, a, b, name, at}], a and b in the
    recording's own seconds (a saved clip placed in its recording by its name's time, footage_place)."""
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    if payoff_used and visuals:
        visuals = visuals[1:]                         # the flash at 0:00 shows the payoff ahead of the story
    out = []
    for v in visuals:
        for name, start in shown_sources(v):
            if not isinstance(start, (int, float)) or isinstance(start, bool) or Path(name).suffix.lower() not in VIDEO_EXTS:
                continue
            place = footage_place(name, root)
            rec, shift = (place["recording"], place["from_s"] or 0.0) if place["recording"] else (Path(name).stem, 0.0)
            a = float(start) + shift
            out.append({"line": v["line"], "rec": rec, "a": a, "b": a + float(v["seconds"]), "name": Path(name).name,
                        "at": float(start)})
    return out


def story_report(run_log, root, payoff_used):
    """What --check prints for a one_story script: a line saying how many events its shots come from and whether they run in
    order after the opening, and a WARNING for more than one event (shots of two recordings, or of one further apart than
    STORY_GAP_S) and for each shot that goes back in its recording."""
    shots = story_shots(run_log, root, payoff_used)
    if not shots:
        return ["  One story: no footage after the opening, so nothing to say"]
    events = []
    for rec in dict.fromkeys(s["rec"] for s in shots):
        mine = sorted((s for s in shots if s["rec"] == rec), key=lambda s: s["a"])
        group = [mine[0]]
        for s in mine[1:]:
            if s["a"] - max(x["b"] for x in group) > STORY_GAP_S:
                events.append((rec, group))
                group = []
            group.append(s)
        events.append((rec, group))

    def said(rec, group):
        lines = sorted({s["line"] for s in group})
        return (f"{rec} {clock(min(s['a'] for s in group))}-{clock(max(s['b'] for s in group))} "
                f"(line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines))})")
    out, back, last = [], [], {}
    for s in shots:
        before = last.get(s["rec"])
        if before is not None and s["a"] < before["a"] - STORY_BACK_S:
            back.append(f"  WARNING: one story: line {s['line']} goes back in the recording: {s['name']} {clock(s['at'])} comes "
                        f"after {clock(before['at'])} (line {before['line']}); after the opening payoff the story runs forward")
        last[s["rec"]] = s
    out.append(f"  One story: {len(events)} event{'s' if len(events) != 1 else ''} ("
               + "; ".join(said(rec, g) for rec, g in events) + "), "
               + ("in order after the opening" if not back else f"{len(back)} step{'s' if len(back) != 1 else ''} back"))
    if len(events) > 1:
        out.append(f"  WARNING: one story: the shots come from {len(events)} events: "
                   + "; ".join(said(rec, g) for rec, g in events)
                   + f" (one event is one recording, its shots no more than {STORY_GAP_S:g} s apart); tell one in a Short")
    return out + back


def leading_game_shots(resolved):
    """Line 1's game-audio shots that stand before its words."""
    out = []
    for beat in beats_of((resolved.get("lines") or [{}])[0]):
        if not isinstance(beat, dict) or beat.get("audio") != "game":
            break
        out.append(beat)
    return out


def light_checks(result, root, shorts_dir, name, library_dir=None, bank_file=None, log=print, opening=False, pretended=None):
    """The NOT READY reasons that need no video, for --check: the length by the word count (length_check), and the owner's
    footage by gameplay_checks itself, light, on planned_log's shots. Nothing heavy runs and nothing is written.
    opening (Dec 16): print opening_report too. pretended (Dec 22): a preview's list, as gameplay_checks fills it."""
    try:
        import explainer
    except ImportError as e:                        # the plan is explainer.py's; what can't be checked is never a pass
        return [f"the length and the footage's locks and labels could not be checked ({e}): run it with "
                ".venv-tts\\Scripts\\python.exe"]
    resolved = result["resolved"]
    speed = float(resolved.get("speed", explainer.DEFAULT_SPEED))
    bad, warnings, text = length_check(result["words"], speed, length_limits(result["settings"])
                                       or (explainer.MIN_TOTAL_S, explainer.MAX_TOTAL_S), game_audio_s(resolved))
    log(f"  Length, estimated: {text}")
    for warning in warnings:
        log(f"  WARNING: {warning}")
    files = gameplay_files(resolved)
    payoff = result.get("payoff") or {}
    flash_sound = bool(payoff.get("used")) and bool((payoff.get("flash") or {}).get("sound"))     # Dec 18 (#6)
    if not files and not game_audio_s(resolved) and not opening and not resolved.get("top_banner") and not flash_sound:
        return bad
    run_log = planned_log(resolved, root, word_rate(speed)[1])
    cut_warning = opening_cut_warning(run_log["visuals"], root)          # Dec 19: a warning, never NOT READY
    if cut_warning:
        log(f"  WARNING: {cut_warning} (estimated: a shot with no \"seconds\" may stop a little sooner or later)")
    for warning in stops.warnings(run_log):              # a blurred band the finished picture may show (Dec 22)
        log(f"  WARNING: {warning}")
    for line in opening_report(run_log, resolved, root, library_dir) if opening else []:
        log(line)
    for line in run_log["locks"]:                         # Dec 17 b: how sharp a deep lock-on can be
        log(f"  Lock-on, deep: {line}")
    heard, unsure = game_audio_checks(run_log, root)      # reads nothing when there is no game-audio shot (Dec 16)
    bad += run_log["faults"] + follows_problems(run_log) + heard
    for warning in unsure:
        log(f"  WARNING: {warning}")
    payoff = result.get("payoff") or {}
    for flag in listen_flags(listen_spans({**run_log, "payoff_first": {"used": bool(payoff.get("used"))}}), light=True):
        log(f"FLAG: {flag}")                              # every second of the game's own sound (Dec 17, #1)
    if not files:
        return bad
    for v in run_log["visuals"]:
        for source, start in shown_sources(v):
            if source in files and isinstance(start, (int, float)):
                log(f"  Footage, estimated: line {v['line']}: {Path(source).name} {clock(start)}-{clock(start + v['seconds'])}"
                    + (" (the loop ending)" if v["loop_tail"] else " (behind a text card)" if v["behind"] else ""))
    if (((result.get("settings") or {}).get("settings") or {}).get("one_story") or {}).get("value") is True:
        for line in story_report(run_log, root, bool(payoff.get("used"))):     # Dec 18: one event, in order
            log(line)

    def check(off):
        """gameplay_checks with every estimated shot `off` seconds longer (or shorter)."""
        shown = [dict(v, seconds=round(max(0.1, v["seconds"] + off), 3)) if v["estimated"] else v for v in run_log["visuals"]]
        return gameplay_checks({"visuals": shown}, files, None, root, shorts_dir, name, library_dir=library_dir,
                               bank_file=bank_file, log=log, approved=result["approved"], light=True, pretended=pretended)[:2]
    # A reason is what the seconds sure to be shown run into, so a render of it can't be READY; what only a longer shot
    # would run into is a warning
    sooner, later = ESTIMATE_OFF_S
    (wrong, _), (maybe, flags) = check(-sooner), check(later)
    for flag in flags:
        log(f"FLAG: {flag}")
    plain = lambda text: re.sub(r"\d+:\d\d-\d+:\d\d", "", text)      # a message without its shot's seconds
    for text in maybe:
        if plain(text) not in {plain(w) for w in wrong}:
            log(f"  WARNING: near where a shot is estimated to stop (up to {sooner:g} s off; \"seconds\" fixes a shot's "
                f"length): {text}")
    return bad + wrong


# --- The whole run ---

def read_script(path):
    try:
        script = json.loads(Path(path).read_bytes().decode("utf-8-sig"))
    except OSError as e:
        raise ShortError(f"can't read the script: {e}") from None
    except ValueError as e:
        raise ShortError(f"{path} is not valid JSON: {e}") from None
    if not isinstance(script, dict):
        raise ShortError(f"{path} must hold one JSON object")
    return script


def explainer_problems(resolved, root, log=print):
    """What explainer.py itself says is wrong with the script it would get (a bad beat, a label too wide, a tag that
    isn't in the line), or None. It reads the script the way a render does, without rendering."""
    try:
        import explainer
    except ImportError as e:                        # the checks run anywhere; explainer.py needs .venv-tts
        log(f"  Note: explainer.py's own check was skipped ({e}); run with .venv-tts to include it")
        return None
    with tempfile.TemporaryDirectory(prefix="check_") as tmp:
        path = Path(tmp) / "script.json"
        path.write_text(json.dumps(resolved, ensure_ascii=False), encoding="utf-8")
        try:
            explainer.load_script(path, root)
        except explainer.ScriptError as e:
            return str(e)
    return None


REVIEW_ROOT = GTA_ROOT / "review"
NOT_POSTABLE = """NOT POSTABLE: a review render (make_short.py --review), made to be compared, never uploaded.

It ran every check a real render runs (the facts, the pictures, the pacing, and on the owner's footage the index, the
footage locks, the safety question and Whisper), and its verdict is in the last line it printed and in safety.txt. A
re-render of a posted Short shows posted footage, so it is NOT READY for that reason alone.
It recorded nothing: no footage lock, no _used_footage.json, no _used_media.json, no posted_topics.json and nothing in
the bank. Its safety answers are cached in _safety_cache here, not in the library's cache. Outside this folder it
wrote only temporary files (deleted when it ended) and heavy.py's lock.
"""


NOT_READY_FILE = "NOT READY.txt"          # beside a short.mp4 that isn't to be uploaded, with the reasons
UNFINISHED = "the checks after the render did not finish: make it again"
STARTED = "UNFINISHED: the last render of this folder stopped before its checks were done: make it again"


def write_note(out, not_ready):
    """NOT READY.txt in a Short's folder, with the reasons."""
    import index
    index.write_text(Path(out) / NOT_READY_FILE, "NOT READY: don't upload short.mp4. Why:\n\n"
                     + "".join(f"- {why}\n" for why in not_ready)
                     + "\nFix it and make the Short again: this file goes away when it is READY.\n")


def start_render(out):
    """Before a render writes anything else in the Short's folder: it is not ready until write_verdict says so (review of
    PR 64, #7: a run that stopped left no note, and one over a READY Short left that one's READY log.json beside the new
    upload.txt). NOT READY.txt says so, and so does the log.json an earlier render left (its short.mp4 stays, and what
    it showed). A log.json that can't be read says nothing: bank.py posted refuses it."""
    import index
    write_note(out, [STARTED])
    log_file = Path(out) / "log.json"
    old = index.read_json(log_file)
    if isinstance(old, dict):
        old["ready"], old["not_ready"] = False, [STARTED, *(w for w in old.get("not_ready") or [] if w != STARTED)]
        index.write_text(log_file, json.dumps(old, indent=2, ensure_ascii=False))


def write_verdict(out, run_log, not_ready):
    """Whether the Short in this folder is READY, where bank.py posted and the owner see it (Dec 15, Gemini #4: a NOT READY
    render left short.mp4 and upload.txt with nothing that said so, and it could be marked posted): log.json's "ready" and
    "not_ready", and NOT READY.txt with the reasons (there since start_render), gone when it is READY. False when the note
    couldn't be taken away (open in another program for longer than heavy.remove tries), else True."""
    import heavy
    import index
    run_log["ready"], run_log["not_ready"] = not not_ready, list(not_ready)
    note = Path(out) / NOT_READY_FILE
    if not_ready:
        write_note(out, not_ready)
    index.write_text(Path(out) / "log.json", json.dumps(run_log, indent=2, ensure_ascii=False))
    return bool(not_ready) or heavy.remove(note)


def review_folder(path, review_root=REVIEW_ROOT):
    """The folder a review render goes to: it must be inside C:\\AI\\gta\\review (review_root), so a review render can
    never write a Short where real ones go. ShortError otherwise."""
    folder, top = Path(path).resolve(), Path(review_root).resolve()
    if folder == top or top not in folder.parents:
        raise ShortError(f"--review and --preview write only inside {top}: {folder} is not")
    return folder


def preview_folder(path, review_root=REVIEW_ROOT):
    """The folder a preview goes to (Dec 22): review_folder's, and never one that holds something else."""
    folder = review_folder(path, review_root)
    why = preview.may_use(folder)
    if why:
        raise ShortError(f"--preview: {why}")
    return folder


def opening_numbers(short, run_log, payoff_file=None, payoff_at_s=None, root=None):
    """How a rendered Short opens, for the before/after comparison: its first shot and how long it is up, the first
    spoken word, when the payoff (payoff_file at payoff_at_s) is first on screen, when the picture first moves as much
    as half its busy level (meme rule 2's measure over the whole Short), and rule 2 measured on its first second."""
    visuals = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
    words = run_log.get("word_times") or []
    out = {"first_shot": visuals[0].get("source") if visuals else None,
           "first_shot_s": visuals[0].get("seconds") if visuals else None,
           "first_word_s": words[0].get("start_s") if words else None, "payoff_on_screen_s": None,
           "loop_ending": any(v.get("loop_tail") for v in run_log.get("visuals") or [])}
    if payoff_file and payoff_at_s is not None:
        # Every piece, matched by its whole path (R2#16, Nov 30: a piece of the name in "source" alone, so a compare's
        # card was missed and a file whose name ends the same counted)
        payoff = footage_path(payoff_file, root)
        for v in sorted(visuals, key=lambda v: v.get("start_s") or 0.0):
            seconds = v.get("seconds")
            hit = next((a for path, a in shown_pieces(v, root) if path == payoff and isinstance(a, (int, float))
                        and isinstance(seconds, (int, float)) and a - 0.05 <= payoff_at_s < a + seconds), None)
            if hit is not None:
                out["payoff_on_screen_s"] = round(float(v.get("start_s") or 0.0) + payoff_at_s - hit, 2)
                break
    if Path(short).is_file():
        import meme_short                 # its measures need ffmpeg; the checks above don't
        info = meme_short.ex.probe(short)
        seconds = float(info["format"]["duration"])
        picture, sound = meme_short.start_series(short, 0.0, seconds)
        busy = meme_short.percentile(picture, meme_short.START_PCT)
        moving = next((i for i, v in enumerate(picture) if v >= meme_short.START_PIC_SHARE * busy), None)
        out["first_motion_s"] = round(moving * meme_short.STEP_S, 1) if moving is not None else None
        out["first_second"], stop = meme_short.start_verdict(picture, sound)
        out["first_second_passes"] = not stop
        out["length_s"] = round(seconds, 2)
    return out


def make_short(script_path, check_only=False, allow_weak=False, shorts_dir=SHORTS_DIR, root=GTA_ROOT, today=None,
               facts=None, tags=None, render=None, log=print, allow_stale=False, folder_date=None, checker=None,
               hear=None, library_dir=None, bank_file=None, review_dir=None, review_root=REVIEW_ROOT, measure=True,
               opening=False, preview_dir=None, look=None, repeats_from=None, pack=None):
    """Check a script and make its Short. Returns (folder or None, ready). ShortError lists what stops it.
    today is the day facts are judged stale against, and the date in the folder's name unless folder_date gives
    another (to render an existing Short's folder again). facts, tags and render are swapped for stand-ins by the
    tests, and so are checker, hear, library_dir and bank_file (gameplay_checks: the owner's own footage).
    review_dir (Nov 30): a review render into that folder, which must be inside review_root (C:\\AI\\gta\\review): every
    check runs as for a real one, NOT-POSTABLE.txt and opening.json are written, and nothing is ever recorded (no
    footage lock, no _used_footage.json, no _used_media.json). measure: opening.json measures the finished file.
    opening (Dec 16): --check prints opening_report for a script that uses nothing of Dec 16 too.
    preview_dir (Dec 22): a review render that may state unconfirmed facts and show seconds the owner hasn't approved, both
    only pretended, in memory (preview.py), and listed in needs.json there; every other check stops it as it stops a real
    one. ready is then whether nothing else stops it; its log.json always says "ready": false.
    look (Dec 22): what looks at the finished picture (stops.look; a stand-in render's is only looked at when one is given).
    repeats_from (Dec 22): {"examples", "posted"}, the scripts and the posted topics repeats.py compares with (the repo's own; with
    a stand-in render only when given). pack (Dec 22): what makes a preview's check pack (checkpack.build, the same way)."""
    script = read_script(script_path)
    if review_dir and preview_dir:
        raise ShortError("give --review or --preview, not both")
    pre = preview_dir is not None
    review = preview_folder(preview_dir, review_root) if pre else review_folder(review_dir, review_root) if review_dir else None
    pretended, facts_needed = [] if pre else None, []        # the seconds and the facts a preview pretends (Dec 22)
    try:
        facts = facts if facts is not None else facts_file.load_facts()
        tags = tags if tags is not None else tag_media.load_tags()
        used_log = Path(shorts_dir) / picker.USED_LOG.name
        today = today or date.today().isoformat()
        name = f"{folder_date or today}-{slug_of(str(script.get('title', '')))}"
        real_facts = facts
        if pre:                                    # a copy: facts.json and the facts given stay as they are
            facts, facts_needed = preview.pretend_facts(script, facts, today)
        result = check_script(script, facts, tags, picker.recent_files(picker.load_used(used_log), name), allow_weak,
                              today, allow_stale, root)
    except (facts_file.FactsError, tag_media.TagError, picker.PickError) as e:
        raise ShortError(str(e)) from None
    given, script = script, result["script"]       # with its series's settings in it (Dec 16); script.json keeps the given
    settings = result["settings"]
    for line in series.report_lines(settings) if settings else []:
        log(line)
    if not tags:
        result["warnings"].append("no pictures are tagged yet: run tag_media.py so shots can ask for pictures")
    for pick in result["picks"]:
        how = f"picked for \"{pick['query']}\"" if pick["picked"] else "named in the script"
        log(f"  line {pick['line']}, shot {pick['shot']}{' ' + pick['side'] if pick.get('side') else ''}: "
            f"{Path(pick.get('file') or pick.get('path') or '?').name}  ({how})")
    for warning in result["warnings"]:
        log(f"  WARNING: {warning}")
    if result["problems"]:
        raise ShortError("the script needs fixing before it can be made:\n  " + "\n  ".join(result["problems"]))
    if render is None:
        wrong = explainer_problems(result["resolved"], root, log)
        if wrong:
            raise ShortError(f"explainer.py can't render it: {wrong}")
    log(f"  Checks passed: {result['words']} spoken words, {len({f['id'] for c in result['claims'] for f in c['facts']})} "
        f"facts used, {sum(1 for p in result['picks'] if p['picked'])} pictures picked")
    for x in result["approved"]:          # the owner's approved seconds, before anything renders (Dec 1)
        means = approval_means(x)
        log(f"  APPROVED by you: {approval_line(x)}. {means[0].upper()}{means[1:]}")
    repeated = []                         # the same seconds or idea as another Short's (Dec 22): only ever a warning
    if render is None or repeats_from is not None:
        import repeats
        repeated = repeats.find(given, script_path, root, shorts_dir, name, library_dir=library_dir, **(repeats_from or {}))
    for warning in repeated:
        log(f"  WARNING: {warning}")
    payoff = result["payoff"]
    log(f"  Opening: payoff first, {payoff['flash_s']:g} s of {Path(payoff['file']).name} at {payoff['at']} at 0:00, "
        "no loop ending" if payoff["used"] else f"  Opening: line 1's own shot: {payoff['why']}" if payoff.get("marked")
        else "  Opening: the old one (line 1's own shots); see the NO PAYOFF BEAT warning above")
    if check_only:
        # With a stand-in for the render (the tests) there is no explainer.py run to plan, as for explainer_problems
        why = light_checks(result, root, shorts_dir, name, library_dir, bank_file, log,
                           opening=opening or settings is not None, pretended=pretended) if render is None else []
        for line in preview.lines(preview.needs(given, facts_needed, pretended, repeats=repeated)) if pre else []:
            log(line)
        log("NOT READY (--check, nothing rendered): " + "; ".join(why) if why else
            "CHECK OK: nothing found that stops it. Rendering it still checks the pacing, the frames and the sound")
        return None, not why

    if render is None and game_audio_s(result["resolved"]):
        # A game-audio shot --check would stop is stopped here too (Dec 16), before the Short's folder is made or written
        # (Dec 17, #5 of the review of PR 69: it was made first, and left behind)
        import explainer
        planned = planned_log(result["resolved"], root, word_rate(float(result["resolved"].get("speed", explainer.DEFAULT_SPEED)))[1])
        wrong, unsure = game_audio_checks(planned, root)
        wrong = planned["faults"] + follows_problems(planned) + wrong
        for warning in unsure:
            log(f"  WARNING: {warning}")
        if wrong:
            raise ShortError("a game-audio shot can't be used: " + "; ".join(wrong))
    out = review if review else Path(shorts_dir) / name
    out.mkdir(parents=True, exist_ok=True)
    if review:
        (out / "NOT-POSTABLE.txt").write_text(preview.NOT_POSTABLE if pre else NOT_POSTABLE, encoding="utf-8")
        if pre:                           # the list of an earlier preview here is gone before anything else is written
            preview.write(out, preview.needs(given, facts_needed, [], finished=False))
            start_render(out)
            if render is None:
                import checkpack
                checkpack.unfinished(out / "check")          # an earlier preview's pack isn't about this one
    else:
        start_render(out)
    (out / "script.json").write_text(json.dumps(given, indent=2, ensure_ascii=False), encoding="utf-8")
    resolved_path = out / "script_resolved.json"
    resolved_path.write_text(json.dumps(result["resolved"], indent=2, ensure_ascii=False), encoding="utf-8")
    write_upload(out, script)
    (out / "claims.txt").write_text(facts_file.claims_text(script, preview.real_claims(result["claims"], real_facts), real_facts)
                                    + approvals_text(result["approved"]), encoding="utf-8")
    build_picks_sheet(result["picks"], tags, out / "picks.jpg", root)

    def note_opening(run_log):
        # How it opens, in log.json for every Short (Nov 30): payoff first, or the old opening and why (never silently)
        run_log["payoff_first"] = ({k: payoff[k] for k in ("used", "why", "line", "shot", "file", "at", "at_s", "flash_s")}
                                   if payoff["used"] else {"used": False, "why": payoff["why"]})
        squeezed = squeezed_by_flash(run_log) if payoff["used"] else []
        if squeezed:
            run_log["payoff_first"]["squeezed"] = squeezed
        if payoff.get("closing"):             # the closing shot the tool added (D2), and what it showed
            own = [v for v in run_log.get("visuals") or [] if not v.get("loop_tail")]
            run_log["payoff_first"]["closing"] = {**payoff["closing"], "shown_from_s": (own[-1] if own else {}).get(
                "source_start_s"), "shown_s": (own[-1] if own else {}).get("seconds")}
        if result["approved"]:                # the owner's approved seconds (Dec 1), in the one log.json
            run_log["approved"] = [{**{k: x[k] for k in APPROVED_KEYS}, "labels": ["blood"] if x.get("blood") else
                                    [*APPROVED_LABELS, *([MAP_LABEL] if x.get("map") else [])]}
                                   for x in result["approved"]]
        if repeated:
            run_log["repeats"] = repeated
        if settings:                          # the series and every setting's value and origin (Dec 16)
            run_log["series"] = {"name": settings["series"], "settings": settings["settings"]}
        # How long the first picture is up before it cuts (Dec 19): in the one log.json written before short.mp4 is swapped in
        run_log["opening_unbroken_s"] = opening_cut_s(run_log.get("visuals"), root)
        # Not ready until every check below has passed (Dec 15): a run that stops in between leaves no Short that looks
        # ready (write_verdict writes what the checks said)
        run_log["ready"], run_log["not_ready"] = False, [UNFINISHED]
        if pre:                               # bank.py posted refuses a log.json with this in it, whatever its folder (Dec 22)
            run_log["preview"] = {"needs": preview.NEEDS_FILE, "ok": False}
        return run_log

    import index                          # whole or not at all: bank.py posted reads log.json to lock the footage (GR#10)
    if render is None:
        import explainer                              # needs .venv-tts; the checks above don't
        try:
            # The note goes into explainer's one log.json, written before short.mp4 is swapped in (Dec 1). Written again
            # here after the render, a stop in between left the new short.mp4 with a log.json that wasn't finished
            explainer.render(resolved_path, root, shorts_dir, run_dir=out, amend_log=note_opening)
        except explainer.ScriptError as e:
            raise ShortError(f"explainer.py can't render it: {e}") from None
        pacing_lines = explainer.pacing_lines
        run_log = json.loads((out / "log.json").read_text(encoding="utf-8"))
    else:                                 # a stand-in render (the tests): its log.json gets the same note
        pacing_lines = render(resolved_path, out)
        run_log = note_opening(json.loads((out / "log.json").read_text(encoding="utf-8")))
        index.write_text(out / "log.json", json.dumps(run_log, indent=2, ensure_ascii=False))
    squeezed = run_log["payoff_first"].get("squeezed", [])
    pacing = run_log["pacing"]
    notes = [w for w in run_log.get("warnings", [])]
    (out / "pacing.txt").write_text("\n".join([*pacing_lines(pacing), *(f"  WARNING: {w}" for w in notes)]) + "\n",
                                    encoding="utf-8")
    not_ready = []
    if not pacing["length_ok"]:
        not_ready.append(f"it is {pacing['length_s']:.1f} s long; the target is {pacing['target_s'][0]}-"
                         f"{pacing['target_s'][1]} s (cut or add words, or change the speed, 1.1 at most)")
    game_notes = []
    if game_audio_s(result["resolved"]) and render is None:          # ...and where the render really put them
        wrong, game_notes = game_audio_checks(run_log, root)
        not_ready += wrong                    # Dec 17 (#1): the warnings (a faint shot, one over 3 s) are kept as flags
        game_notes = [f"GAME AUDIO: {w}" for w in game_notes]
    limits = length_limits(settings)
    if limits and pacing["length_ok"] and not limits[0] <= pacing["length_s"] <= limits[1]:     # its own range (Dec 16)
        not_ready.append(f"it is {pacing['length_s']:.1f} s long; its length_s is {limits[0]:g}-{limits[1]:g} s (from: "
                         f"{settings['settings']['length_s']['from']})")
    not_ready += pacing["warnings"]
    if payoff["used"]:
        not_ready += opening_problems(run_log, payoff, root) + hook_line_problems(run_log, result["resolved"], payoff)
        if payoff.get("closing"):
            not_ready += closing_problems(run_log, payoff, root)
        not_ready += (last_line_problems(run_log, result["resolved"], closing=bool(payoff.get("closing")))
                      + on_screen_problems(run_log, result["resolved"], payoff, root))
    elif payoff.get("marked"):            # Dec 19: no flash, so no closing shot (it kept the loop from running into the flash)
        not_ready += (last_line_problems(run_log, result["resolved"], closing=False)
                      + on_screen_problems(run_log, result["resolved"], payoff, root, flash=False))
    cut_warning = opening_cut_warning(run_log.get("visuals"), root)      # Dec 19: a warning, never NOT READY
    if cut_warning:
        with open(out / "pacing.txt", "a", encoding="utf-8") as f:
            f.write(f"  WARNING: {cut_warning}\n")
    # Every picture on picks.jpg must get on screen. explainer.py gives each shot its time even when the loop ending
    # squeezes the last line (plan_slots), so a picture with none is a fault: the sheet marks it, the Short is NOT
    # READY, and the picture doesn't count as used. The loop ending's repeat of the first shot is not counted.
    if isinstance(run_log.get("visuals"), list):
        own = [v for v in run_log["visuals"] if not v.get("loop_tail")]
        for pick in result["picks"]:
            file_name = Path(pick.get("path") or pick.get("file") or "?").name
            mine = pick_visuals(pick, own)
            pick["shown"] = bool(mine)
            if mine and all(isinstance(v.get("seconds"), (int, float)) for v in mine):
                # Its own shots, and apart from them the time it is only the blurred picture behind a text card.
                shots = [v["seconds"] for v in mine if file_name in str(v.get("source", ""))]
                pick["seconds"] = round(sum(shots), 2)
                pick["behind_s"] = round(sum(v["seconds"] for v in mine) - sum(shots), 2)
            if not mine:
                not_ready.append(f"line {pick['line']}, shot {pick['shot']}: {file_name} never gets on screen (it is grey on "
                                 "picks.jpg); take the shot out or give its line more time")
        build_picks_sheet(result["picks"], tags, out / "picks.jpg", root)
    files = gameplay_files(result["resolved"])
    game_spans, game_flags = [], list(game_notes)
    if review and checker is None:       # a review render's safety answers stay in its folder, not the library's cache
        def checker(game):
            import safety
            return safety.Checker(game, out / "_safety_cache", log=log)
    if files:                            # the owner's own recordings: checked, then recorded (never locked) when READY
        bad, flags, game_spans = gameplay_checks(run_log, files, out / "short.mp4", root, shorts_dir, name, checker,
                                                 hear, library_dir, bank_file, log, approved=result["approved"],
                                                 pretended=pretended)
        game_flags += flags
        not_ready += bad
    elif listen_spans(run_log):           # game sound of footage that isn't the owner's: Whisper didn't run on it here
        game_flags += listen_flags(listen_spans(run_log))
    if files or game_flags:
        (out / "safety.txt").write_text("".join(f"NOT READY: {b}\n" for b in (bad if files else []))
                                        + "".join(f"FLAG: {f}\n" for f in game_flags)
                                        + "".join(f"ON SCREEN: {s[0]} {s[1]:.2f}-{s[2]:.2f} s\n" for s in game_spans),
                                        encoding="utf-8")
        for f in game_flags:
            log(f"FLAG: {f}")
    if render is None or look is not None:             # the four stops on the finished picture (Dec 22)
        try:
            found = (look or stops.look)(out / "short.mp4", run_log.get("visuals"))
            seen, picture_flags = stops.verdict(found, result["override"])
        except (stops.StopsError, OSError) as e:
            found, seen, picture_flags = None, [f"PICTURE: the finished video could not be looked at: {e}"], []
        if found != [] or result["override"]:          # other logs stay as before
            run_log["stops"] = {"found": found, "override": result["override"]}
        not_ready += seen
        for flag in picture_flags:
            log(f"FLAG: {flag}")
        with open(out / "safety.txt", "a", encoding="utf-8") as f:
            f.write("".join(f"NOT READY: {b}\n" for b in seen) + "".join(f"FLAG: {x}\n" for x in picture_flags))
    if game_notes or any(v.get("audio") == "game" for v in run_log.get("visuals") or []):    # Dec 17 (#1); other logs as before
        run_log["game_audio_flags"] = [f for f in game_flags if f.startswith(("LISTEN", "GAME AUDIO"))]
    ready = not not_ready
    if ready and not review:             # a review render records nothing, READY or not (Nov 30)
        import heavy
        try:                             # both records in one hold (Dec 15): bank.py posted may be writing them now
            with heavy.records(shorts_dir, "make_short.py", log=log):
                picker.save_used(name, [p["file"] for p in result["picks"] if p.get("file") and p.get("shown") is not False],
                                 used_log)
                if game_spans:
                    import footage_short     # imports this module: not at the top
                    footage_short.save_used(shorts_dir, name, game_spans, "rendered")
        except heavy.Busy as e:
            ready = False
            not_ready.append(f"the pictures and the footage it used could not be written down: {e}")
    if pre:
        run_log["preview"]["ok"] = ready
        got = preview.needs(given, facts_needed, pretended, not_ready, repeats=repeated)
        preview.write(out, got)
    if not write_verdict(out, run_log, [preview.ONLY_A_PREVIEW, *not_ready] if pre else not_ready):
        log(f"WARNING: {out / NOT_READY_FILE} is out of date and couldn't be deleted (is it open?): delete it yourself, or "
            "bank.py posted refuses this Short")
    if review:
        numbers = opening_numbers(out / "short.mp4" if measure else out / "-", run_log,
                                  payoff.get("file"), payoff.get("at_s"), root)
        numbers.update({"payoff_first": run_log["payoff_first"], "ready": ready, "not_ready": not_ready,
                        "opening_unbroken_s": run_log["opening_unbroken_s"]})
        index.write_text(out / "opening.json", json.dumps(numbers, indent=1, ensure_ascii=False, default=str))
    for v in run_log.get("visuals") or []:          # Dec 17 b: how sharp each deep lock-on came out
        lock = v.get("lock") or {}
        if lock.get("deep"):
            log(f"  Lock-on, deep: line {v['line']}: {v.get('source')}: zoom {lock['zoom']}x; at its end the screen shows "
                f"{lock['source_px'][0]}x{lock['source_px'][1]} px of the recording, each {lock['px_per_source_px']} screen px")
    log(f"Folder: {out}")
    for item in ("short.mp4", "script.json", "title.txt", "upload.txt", "claims.txt", "picks.jpg", "pacing.txt"):
        log(f"  {out / item}")
    if not payoff["used"] and not payoff.get("marked"):
        log(f"WARNING: {NO_PAYOFF}")
    if cut_warning:
        log(f"WARNING: {cut_warning}")
    for warning in squeezed:
        log(f"WARNING: {warning}")
    if pre:
        if render is None or pack is not None:               # what a fresh checker gets (Dec 22); it never changes the verdict
            import checkpack
            try:
                log(f"  Check pack, for someone who hasn't seen how it was made: {(pack or checkpack.build)(out, out / 'check', root=root)}")
            except checkpack.PackError as e:
                log(f"WARNING: no check pack: {e}")
        for line in preview.lines(got):
            log(line)
        log(f"PREVIEW ONLY ({preview.MARK}): nothing recorded. " + (
            f"Nothing else stops it: watch short.mp4, then confirm and approve what {preview.NEEDS_FILE} lists and make it for real"
            if ready else "NOT READY, whatever you confirm or approve: " + "; ".join(not_ready)))
        return out, ready
    log(("REVIEW ONLY (NOT-POSTABLE.txt): nothing recorded. " if review else "")
        + ("READY: look at picks.jpg and claims.txt, then upload short.mp4 yourself. Title: title.txt word for word, "
           "no hashtags added; the description and hashtags: upload.txt." if ready else
           "NOT READY: " + "; ".join(not_ready)))
    return out, ready


def review_json(path, need):
    """A JSON object --compare reads (opening.json, log.json), or a ShortError that names the file and what it needs
    (Dec 1: a folder without one ended in a FileNotFoundError traceback, a broken one in a JSONDecodeError)."""
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ShortError(f"{Path(path).parent} has no {Path(path).name}: {need}") from None
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise ShortError(f"can't read {path} ({e}): {need}") from None
    if not isinstance(got, dict):
        raise ShortError(f"{path} isn't a {Path(path).name} (not a JSON object): {need}")
    return got


def compare_openings(before, after, review_root=REVIEW_ROOT):
    """The two review renders' openings side by side (opening.json, and the before's log.json read again with the
    after's payoff, which the before's script doesn't mark), written to opening-compare.txt next to them. Both folders
    must be inside C:\\AI\\gta\\review (review_root), read by their real paths, as --review's must (GR#12, Nov 30: any
    two folders were taken, and the text was written next to the second, wherever that was)."""
    import index
    before, after = review_folder(before, review_root), review_folder(after, review_root)
    late = review_json(after / "opening.json", "the after folder must be a review render (make_short.py <script> "
                                               "--review <folder>) that finished")
    mark = late.get("payoff_first") or {}
    early = opening_numbers(before / "short.mp4", review_json(before / "log.json", "the before folder must be a render "
                                                              "that finished (make_short.py <script> --review <folder>)"),
                            mark.get("file"), mark.get("at_s"))
    rows = [("payoff on screen at (s)", "payoff_on_screen_s"), ("first visible motion at (s)", "first_motion_s"),
            ("first spoken word at (s)", "first_word_s"), ("first shot", "first_shot"), ("first shot up (s)", "first_shot_s"),
            ("loop ending", "loop_ending"), ("length (s)", "length_s"), ("first second passes rule 2", "first_second_passes")]
    lines = [f"Opening: {before.name} -> {after.name}", f"payoff: {mark.get('file')} at {mark.get('at')}", ""]
    lines += [f"{label}: {early.get(key)} -> {late.get(key)}" for label, key in rows]
    first = lambda got: got.get("first_second") or {}
    for key in ("picture_first_s", "picture_need", "picture_rest_busy", "sound_first_db", "sound_need_db", "alive_by"):
        lines.append(f"first second {key}: {first(early).get(key)} -> {first(late).get(key)}")
    lines += ["", f"READY (as a review render): {late.get('ready')}; NOT READY reasons of the after render: "
              + ("; ".join(late.get("not_ready") or []) or "none")]
    text = "\n".join(lines) + "\n"
    index.write_text(after.parent / f"{after.name.rsplit('-', 1)[0]}-opening-compare.txt", text)   # GR#10
    return text


def main():
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="Check a script and turn it into a finished Short.")
    parser.add_argument("script", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true",
                        help="only check the script, show its picks and say what would be NOT READY (posted footage, labels "
                             "you didn't approve, the estimated length); render nothing, and wait for no other job")
    parser.add_argument("--opening", action="store_true",
                        help="with --check: say what is in the first 1.5 s (the footage and its index label, how much it moves, "
                             "the words on screen, the first spoken word); a script with a \"series\" gets it without asking")
    parser.add_argument("--allow-weak", action="store_true",
                        help="when nothing matches a query well, use the closest picture (it is marked on picks.jpg)")
    parser.add_argument("--allow-stale", action="store_true",
                        help="render even if the script uses a fact that changes from day to day and was checked "
                             "more than 3 days ago (for the owner; the facts are listed as a warning)")
    parser.add_argument("--folder-date", metavar="YYYY-MM-DD",
                        help="the date in the Short's folder name, to render an existing Short's folder again "
                             "(default: today); facts are still judged stale against today")
    parser.add_argument("--review", metavar="FOLDER",
                        help="a review render into FOLDER, inside C:\\AI\\gta\\review: every check runs, nothing is "
                             "recorded (no footage lock, no _used_footage.json), NOT-POSTABLE.txt and opening.json are "
                             "written")
    parser.add_argument("--preview", metavar="FOLDER",
                        help="a preview into FOLDER, inside C:\\AI\\gta\\review, before you confirmed its facts or approved its "
                             "seconds: both are only pretended, needs.json lists them, and it can never be posted; with --check "
                             "it renders and writes nothing and prints the list")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"),
                        help="compare two review renders' openings (the script argument is not read); writes "
                             "opening-compare.txt next to them")
    args = parser.parse_args()
    fastff.use()
    if args.compare:
        try:
            print(compare_openings(*args.compare))
        except ShortError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)
        sys.exit(0)
    if args.script is None:
        parser.error("give the script (or --compare BEFORE AFTER)")
    if args.preview and args.review:
        parser.error("give --review or --preview, not both")
    if args.folder_date and facts_file.day_of(args.folder_date) is None:
        parser.error("--folder-date must be a day written as YYYY-MM-DD")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("ERROR: ffmpeg and ffprobe must be on PATH", file=sys.stderr)
        sys.exit(2)
    import index
    try:
        _, ready = make_short(args.script, args.check, args.allow_weak, allow_stale=args.allow_stale,
                              folder_date=args.folder_date, review_dir=args.review, opening=args.opening, preview_dir=args.preview)
    except (ShortError, index.StateError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)
    sys.exit(0 if ready else 1)


def only_checks(argv):
    """Whether a run only checks (--check). It starts nothing heavy (no encode, voice, Ollama or Whisper: checktest.py), so
    it doesn't take heavy.py's lock and works while a bank build or a render runs (Dec 15). --compare measures videos."""
    return "--check" in argv and "--compare" not in argv


if __name__ == "__main__":
    import heavy                          # one heavy job at a time: a render, the safety question, Whisper (G#1b)
    if not only_checks(sys.argv[1:]):
        heavy.main_guard("make_short.py")
    main()
