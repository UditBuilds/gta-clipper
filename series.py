"""Series templates (Dec 16): the settings a kind of Short starts from, so a script doesn't repeat them.

series.json holds one entry per series ("tests", "mystery", "cars", "npc"). A script names one:

  "series": "mystery"

and gets that entry's value for every setting it doesn't give itself: the script wins, then the series, then the tool's own
default. make_short.py prints each setting and which of the three it came from. A script that names no series and uses none
of the new settings is not touched at all (uses_new_settings).

The settings, under the names a script uses for them:

  top_banner        {"text": "TESTED IN GTA 6", "until_s": 8}: explainer.py's title pill; null in a script means none
  music             a file or a folder of the music folder, "auto", or null for none
  music_volume      1 is normal, up to 2
  length_s          [18, 45]: how long the Short may be, inside 18-60 s; outside it the Short is NOT READY
  payoff_flash_s    how long the payoff shows at 0:00, 1.5-2.5 s
  closing_line      the words the last line may end on: a line's "say" uses them by writing "{closing_line}"
  caption_style     word, phrase or v4
  game_music        "duck" or "cut": what the music does under a game-audio shot (explainer.py); a shot may say its own
  game_shot_volume  how loud a game-audio shot's own sound is: 1 is normal, up to 1.5 (Dec 17; it was 2)
  line_payoff_full  true: each line's last shot, its payoff, is full screen or a lock-on, never a card (Dec 17 b)
  one_story         true: --check says how many events the shots come from and whether the story runs forward after the
                    opening payoff, and warns when not (Dec 18: make_short.story_report)
  open_on           "line1": the Short opens on line 1's own shot (the default since Dec 19); "payoff": it opens on 2 s of
                    the shot marked "payoff": true (make_short.payoff_plan), as every payoff-marked Short did before Dec 19

A top_banner's text and a closing_line may hold {n}: the script's "part". The filled words are checked like any others, so
the number needs a confirmed fact behind it, as "Part 1" and "Part 2" had (facts.py).

Standard library only.
"""
import copy
import json
import re
from pathlib import Path

SERIES_FILE = Path(__file__).resolve().parent / "series.json"
LENGTH_S = (18, 60)                       # explainer.MIN_TOTAL_S, MAX_TOTAL_S: a series may only be tighter
FLASH_S = (1.5, 2.5)                      # make_short.PAYOFF_FLASH_RANGE
MAX_VOLUME = 2.0                          # explainer.MAX_MUSIC_VOLUME
MAX_GAME_SHOT_VOLUME = 1.5                # explainer.MAX_GAME_SHOT_VOLUME (Dec 17: one loud shot turned the whole mix down)
CAPTION_STYLES = ("word", "phrase", "v4") # explainer.CAPTION_STYLES
GAME_MUSIC = ("duck", "cut")              # explainer.GAME_MUSIC
# Each setting's value when neither the script nor its series gives one: what the tools did before there were series
DEFAULTS = {"top_banner": None, "music": None, "music_volume": 1.0, "length_s": list(LENGTH_S), "payoff_flash_s": 2.0,
            "closing_line": None, "caption_style": "word", "game_music": "duck", "game_shot_volume": 1.0,
            "line_payoff_full": False, "one_story": False, "open_on": "line1"}
ABOUT = "about"                           # a series's own line on what it is for; not a setting
CLOSING = "{closing_line}"                # in a line's "say": the closing line's words go here
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
NEW_SCRIPT_KEYS = ("series", "part", "length_s", "closing_line", "game_music", "game_shot_volume", "line_payoff_full",
                   "one_story", "open_on")
OPEN_ON = ("line1", "payoff")             # make_short.OPEN_ON (Dec 19)
NEW_SHOT_KEYS = ("audio", "game_music", "caption")


class SeriesError(Exception):
    """The series or one of its settings can't be used. The text says which and why."""


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def setting_problem(key, value):
    """What is wrong with a setting's value, or None. A null switches off what can be off."""
    if key == "top_banner":
        good = value is None or (isinstance(value, dict) and isinstance(value.get("text"), str) and value["text"].strip()
                                 and not set(value) - {"text", "until_s"})
        return None if good else "is {\"text\": \"1-5 words\", \"until_s\": 2-10}, or null for none"
    if key == "music":
        return None if value is None or value is False or (isinstance(value, str) and value.strip()) else (
            "is a file or a folder in the music folder, \"auto\", or null for none")
    if key in ("music_volume", "game_shot_volume"):
        most = MAX_VOLUME if key == "music_volume" else MAX_GAME_SHOT_VOLUME
        return None if is_number(value) and 0 < value <= most else f"is a number above 0 and up to {most:g}"
    if key == "length_s":
        good = (isinstance(value, list) and len(value) == 2 and all(map(is_number, value))
                and LENGTH_S[0] <= value[0] < value[1] <= LENGTH_S[1])
        return None if good else f"is [shortest, longest] in seconds, inside {LENGTH_S[0]}-{LENGTH_S[1]}"
    if key == "payoff_flash_s":
        return None if is_number(value) and FLASH_S[0] <= value <= FLASH_S[1] else f"is {FLASH_S[0]:g}-{FLASH_S[1]:g} s"
    if key == "closing_line":
        return None if value is None or (isinstance(value, str) and value.strip()) else "is the words, or null for none"
    if key == "caption_style":
        return None if value in CAPTION_STYLES else f"is {', '.join(CAPTION_STYLES)}"
    if key == "game_music":
        return None if value in GAME_MUSIC else f"is {' or '.join(GAME_MUSIC)}"
    if key == "line_payoff_full":
        return None if isinstance(value, bool) else "is true (each line's last shot is full screen or a lock-on) or false"
    if key == "one_story":
        return None if isinstance(value, bool) else "is true (--check warns when the shots are more than one event or go back) or false"
    if key == "open_on":
        return None if value in OPEN_ON else ("is \"line1\" (open on line 1's own shot) or \"payoff\" (open on 2 s of the shot "
                                              "marked \"payoff\": true)")
    return f"is not a setting; the settings are {', '.join(DEFAULTS)}"


def load_series(name, path=None):
    """One series's entry from series.json, every setting of it checked. SeriesError for a file that can't be read, a
    series it doesn't have, or a setting that isn't one or has a wrong value."""
    path = Path(path or SERIES_FILE)
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        raise SeriesError(f"can't read {path.name}: {e}") from None
    if not isinstance(data, dict):
        raise SeriesError(f"{path.name} must hold one object, a series's name to its settings")
    if not isinstance(name, str) or name not in data:
        raise SeriesError(f"there is no series {name!r} in {path.name}; it has {', '.join(data) or 'none'}")
    entry = data[name]
    if not isinstance(entry, dict):
        raise SeriesError(f"{path.name}: {name} must hold its settings")
    wrong = [f"{key} {why}" for key, value in entry.items() if key != ABOUT for why in [setting_problem(key, value)] if why]
    if wrong:
        raise SeriesError(f"{path.name}: {name}: " + "; ".join(wrong))
    return entry


def shots_of(script):
    for line in script.get("lines") if isinstance(script.get("lines"), list) else []:
        raws = line.get("beats", line.get("visuals")) if isinstance(line, dict) else None
        for shot in raws if isinstance(raws, list) else []:
            if isinstance(shot, dict):
                yield shot


def says_of(script):
    return [line["say"] for line in (script.get("lines") if isinstance(script.get("lines"), list) else [])
            if isinstance(line, dict) and isinstance(line.get("say"), str)]


def uses_new_settings(script):
    """Whether a script uses anything of Dec 16: a series, one of the new settings, a game-audio shot, or a map approval.
    Every other script is made, and --check prints, exactly as before."""
    approved = script.get("approved") if isinstance(script.get("approved"), list) else []
    return (any(k in script for k in NEW_SCRIPT_KEYS) or any(k in shot for shot in shots_of(script) for k in NEW_SHOT_KEYS)
            or any(CLOSING in say for say in says_of(script)) or any(isinstance(a, dict) and "map" in a for a in approved))


def filled(text, part, what):
    """A pattern with its {n} filled in. SeriesError for another name in braces, or {n} with no "part" in the script."""
    names = PLACEHOLDER.findall(text)
    unknown = sorted(set(names) - {"n"})
    if unknown:
        raise SeriesError(f"{what} has {', '.join('{' + u + '}' for u in unknown)}; only {{n}} (the script's \"part\") can be "
                          "filled in")
    if names and part is None:
        raise SeriesError(f"{what} is {text!r}, so the script needs its number: \"part\": 3")
    return text.replace("{n}", str(part))


def apply(script, path=None):
    """(the script with its series's settings in it, how each setting was chosen). The second is None, and the script the
    same object, when it uses nothing new; else {"series", "about", "settings": {name: {"value", "from"}}, "closing_used"},
    from being "script", "series" or "default". SeriesError when something can't be used. The script given isn't changed."""
    if not uses_new_settings(script):
        return script, None
    name = script.get("series")
    entry = load_series(name, path) if "series" in script else {}
    part = script.get("part")
    if "part" in script and (isinstance(part, bool) or not isinstance(part, int) or not 1 <= part <= 999):
        raise SeriesError("part is this Short's number in its series: 1, 2, 3 ...")
    out, settings = copy.deepcopy(script), {}
    for key, default in DEFAULTS.items():
        origin = "script" if key in script else "series" if key in entry else "default"
        value = copy.deepcopy(script[key] if origin == "script" else entry[key] if origin == "series" else default)
        why = setting_problem(key, value) if origin == "script" and key in NEW_SCRIPT_KEYS else None
        if why:                           # the older settings' own checks (explainer.py, make_short.py) say it for the rest
            raise SeriesError(f"{key} {why}")
        if key == "top_banner" and isinstance(value, dict) and isinstance(value.get("text"), str):
            value["text"] = filled(value["text"], part, "top_banner's text")
        if key == "closing_line" and value:
            value = filled(value, part, "closing_line")
        settings[key] = {"value": value, "from": origin}
        if origin != "default":
            out[key] = value
    closing, used = settings["closing_line"]["value"], False
    for line in out.get("lines") if isinstance(out.get("lines"), list) else []:
        if isinstance(line, dict) and isinstance(line.get("say"), str) and CLOSING in line["say"]:
            if not closing:
                raise SeriesError(f"a line says {CLOSING}, and neither the script nor its series has a closing_line")
            line["say"], used = line["say"].replace(CLOSING, closing), True
    return out, {"series": name, "about": entry.get(ABOUT), "settings": settings, "closing_used": used}


def report_lines(report):
    """What --check prints about the settings: each one, its value and where it came from."""
    name = report["series"]
    head = f"  Series: {name}" + (f" ({report['about']})" if report.get("about") else "") if name else "  Series: none"
    width = max(len(key) for key in report["settings"])
    lines = [head] + [f"    {key:<{width}}  {json.dumps(s['value'], ensure_ascii=False)}  (from: {s['from']})"
                      for key, s in report["settings"].items()]
    if report["settings"]["closing_line"]["value"] and not report["closing_used"]:
        lines.append(f"    Note: no line says the closing line; write {CLOSING} in the last line's \"say\" to use it")
    return lines
