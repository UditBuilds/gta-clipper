"""Checks for the series templates and what came with them (Dec 16): series.json's settings and where each came from, the
game-audio shots, the owner's map approvals, and --check's opening report.

Everything is made up: tiny videos and tones from ffmpeg in a temporary folder, a made-up index, bank and footage record. No
Ollama, no Whisper, nothing under C:\\AI\\gta; only the checks tagged "kokoro" use the voice.

Usage:  .venv-tts\\Scripts\\python.exe seriestest.py
"""
import contextlib
import copy
import functools
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import checktest
import explainer
import facts as facts_file
import heavy
import make_short
import series
import shorttest
import subtitle_crop
import testkit

CHECKS = []
HERE = Path(make_short.__file__).resolve().parent
SERIES = {"about": "a made-up one", "top_banner": {"text": "I TESTED THIS", "until_s": 5}, "music": None, "music_volume": 0.7,
          "length_s": [18, 30], "payoff_flash_s": 1.5, "closing_line": "Comment what I should test next.",
          "caption_style": "v4", "game_music": "cut"}                      # no game_shot_volume: the tool's default


def check(fn):
    CHECKS.append(fn)
    return fn


@contextlib.contextmanager
def series_file(**entries):
    """series.json is a made-up one while this is on."""
    old = series.SERIES_FILE
    with tempfile.TemporaryDirectory() as tmp:
        series.SERIES_FILE = Path(tmp) / "series.json"
        series.SERIES_FILE.write_text(json.dumps(entries), encoding="utf-8")
        try:
            yield
        finally:
            series.SERIES_FILE = old


def plain(**changes):
    """checktest's example (a posted Short's script) without the settings a series gives."""
    script = checktest.example()
    for key in series.DEFAULTS:
        script.pop(key, None)
    return {**script, **changes}


# A made-up recording: 30 s, 1280x720, a tone to 20 s and dead silence after it, a subtitle 0.6 of the frame wide from 8 to
# 12 s and a short one from 14 to 17 s, both centred at the bottom as GTA 6 writes them.
REC, TONE_HZ = checktest.REC, 13500
FILE = f"input/{REC}.webm"
LONG_SUB, SHORT_SUB = (8.0, 12.0), (14.0, 17.0)
_WORLDS = tempfile.TemporaryDirectory()


@functools.cache
def recording():
    font = str(explainer.CHUNKY_FILE).replace("\\", "/").replace(":", "\\:")
    text = lambda words, a, b: (f"drawtext=fontfile='{font}':text='{words}':fontcolor=0xE6E6E6:borderw=2:bordercolor=black:"
                                f"fontsize=28:x=(w-text_w)/2:y=h*0.85:enable='between(t,{a},{b})'")
    path = Path(_WORLDS.name) / "recording.mkv"
    graph = ("[0:v]" + text("Locals - I bet you are not even going to offer to pay for that", *LONG_SUB) + ","
             + text("Local - Not cool", *SHORT_SUB) + "[v]")
    explainer.ffmpeg(["-f", "lavfi", "-i", "gradients=s=1280x720:r=30:d=30:c0=0x203040:c1=0x406050:speed=0.02", "-f", "lavfi", "-i",
                      f"sine=f={TONE_HZ}:r=48000:d=30,volume='if(lt(t,19.95),0.8,0)':eval=frame", "-filter_complex", graph, "-map", "[v]",
                      "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-g", "30", "-c:a", "pcm_s16le", "-t",
                      "30", path])
    return path


@functools.cache
def moving_piece():
    """recording() with a square that gets brighter inside PIECE's box, so a piece that stands still would show."""
    path = Path(_WORLDS.name) / "moving.mkv"
    explainer.ffmpeg(["-i", recording(), "-an", "-vf", "geq=lum='if(between(X,100,219)*between(Y,500,539),min(235,16+(T-8)*110),lum(X,Y))':"
                      "cb='cb(X,Y)':cr='cr(X,Y)'", "-t", "12", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-g", "30", path])
    return path


def game_world(tmp, segments=(("on_foot", 0.0, 30.0),), **index_fields):
    """A made-up C:\\AI\\gta with recording() as the owner's recording, and its index."""
    root = Path(tmp) / "gta"
    for folder in ("input", "marked", "shorts", "bank", "music"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / FILE).write_bytes(recording().read_bytes())
    lib = root / "library" / REC
    lib.mkdir(parents=True, exist_ok=True)
    segs = [s if isinstance(s, dict) else {"activity": s[0], "start_s": s[1], "end_s": s[2]} for s in segments]
    (lib / "index.json").write_text(json.dumps({
        "video": {"stem": REC, "path": str(root / FILE), "duration_s": 30.0}, "profile": {"name": "gta6_bigmap", "game": "GTA 6"},
        "every": 6.0, "sheets": [], **index_fields,
        "segments": [{**s, "never_use": s["activity"] in ("cutscene", "menu_map", "loading", "phone")} for s in segs]}),
        encoding="utf-8")
    (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": []}), encoding="utf-8")
    (root / "bank" / "content_bank.json").write_text(json.dumps({"moments": [], "never_used": []}), encoding="utf-8")
    return root


def shot(at, seconds=None, **more):
    return {"beat": "full", "file": FILE, "at": str(at), **({"seconds": seconds} if seconds else {}), **more}


def heard(at, seconds=2.0, **more):
    """A game-audio shot, as a 16:9 card (which shows the frame's whole width)."""
    return {"beat": "card", "card_aspect": "16:9", "file": FILE, "at": str(at), "seconds": seconds, "audio": "game", **more}


WORDS = "These plain words only fill the time of this line, and they state nothing at all."      # 16 words


def game_script(*lines, **changes):
    """A script make_short takes, every line WORDS over the shots given for it."""
    base = checktest.example()
    keep = {k: base[k] for k in ("title", "topic", "topic_score", "description", "hashtags")}
    return {**keep, "voice": "am_puck", "speed": 1.0, "loop_ending": False,
            "lines": [{"say": WORDS, "facts": [], "beats": list(beats)} for beats in lines], **changes}


@contextlib.contextmanager
def only_light(seen):
    """checktest.no_heavy, but ffmpeg may also read a real file when it writes none and encodes nothing (its output is "-"):
    what --check does for a script with a game-audio shot or a series."""
    with checktest.no_heavy(seen):
        strict = subprocess.Popen
        real = strict.__mro__[1]

        class Popen(strict):
            def __init__(self, args, *a, **k):
                words = [str(x) for x in args] if isinstance(args, (list, tuple)) else str(args).split()
                if Path(words[0]).stem.lower() == "ffmpeg" and words[-1] == "-" and not {"-c:v", "-c:a"} & set(words):
                    seen.append("ffmpeg reading")
                    real.__init__(self, args, *a, **k)
                else:
                    super().__init__(args, *a, **k)
        subprocess.Popen = Popen
        try:
            yield
        finally:
            subprocess.Popen = strict


def game_check(root, script, **more):
    """make_short.py's --check on a script in a made-up C:\\AI\\gta, with everything heavy raising."""
    path = root.parent / "script.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    lines, seen, ready, error = [], [], False, None
    with only_light(seen):
        try:
            _, ready = make_short.make_short(path, check_only=True, shorts_dir=root / "shorts", root=root, today=checktest.TODAY,
                                             tags={}, log=lines.append, library_dir=root / "library",
                                             bank_file=root / "bank" / "content_bank.json", **more)
        except make_short.ShortError as e:
            error = str(e)
    return {"ready": ready, "error": error, "text": "\n".join(lines), "last": error or lines[-1], "seen": seen}


# --- Step 1: the series ---

@check
def every_series_of_the_repo_is_usable():
    """series.json has tests, mystery, cars, npc and story (Dec 18); each gives every setting, with a value that is allowed, a banner
    explainer.py takes and words the facts check has no number to refuse in; series.py's own limits are explainer.py's and
    make_short.py's (it can't import them: it is standard library only)"""
    names = list(json.loads(series.SERIES_FILE.read_text(encoding="utf-8")))
    entries = {n: series.load_series(n) for n in names}
    banners = {n: explainer.parse_top_banner(e["top_banner"])[1] for n, e in entries.items()}
    numbers = {n: facts_file.numbers_in((e["top_banner"] or {}).get("text") or "") + facts_file.numbers_in(e["closing_line"] or "")
               for n, e in entries.items()}                 # story (Dec 18) has no banner and no closing line
    return (names == ["tests", "mystery", "cars", "npc", "story"] and not any(banners.values()) and not any(numbers.values())
            and all(set(e) == set(series.DEFAULTS) | {"about"} for e in entries.values())
            and series.LENGTH_S == (explainer.MIN_TOTAL_S, explainer.MAX_TOTAL_S)
            and series.FLASH_S == make_short.PAYOFF_FLASH_RANGE and series.CAPTION_STYLES == explainer.CAPTION_STYLES
            and series.MAX_VOLUME == explainer.MAX_MUSIC_VOLUME and series.GAME_MUSIC == explainer.GAME_MUSIC
            and series.DEFAULTS["payoff_flash_s"] == make_short.PAYOFF_FLASH_S), (names, banners, numbers)


@check
def a_script_with_nothing_new_is_left_alone():
    """every script in examples\\ comes back from series.apply as the very same object, with no settings report; --check on a
    real one prints no series, no settings and no opening report, and starts ffprobe and ffmpeg's letter measuring only"""
    scripts = [json.loads(p.read_text(encoding="utf-8")) for folder in ("examples", "examples/shorts", "examples/payoff-first")
               for p in sorted((HERE / folder).glob("*.json"))]
    same = [series.apply(s) for s in scripts]
    with tempfile.TemporaryDirectory() as tmp:
        got = checktest.run_check(checktest.world(tmp))
    return (len(scripts) > 15 and all(a is s and b is None for s, (a, b) in zip(scripts, same)) and got["ready"] is True
            and not any(w in got["text"] for w in ("Series:", "(from:", "Opening report"))), (len(scripts), got["text"][:300])


@check
def check_prints_every_setting_and_where_it_came_from():
    """a script of a made-up series that gives its own music_volume and length_s: --check prints all twelve settings, each with
    its value and script, series or default; the made-up script that asked for nothing new gets none of it"""
    script = plain(series="mine", music_volume=1.3, length_s=[18, 40])
    with series_file(mine=SERIES), tempfile.TemporaryDirectory() as tmp:
        got = game_check(checktest.world(tmp), script)
    lines = [x.strip() for x in got["text"].splitlines()]
    want = {"top_banner": ('"I TESTED THIS"', "series"), "music": ("null", "series"), "music_volume": ("1.3", "script"),
            "length_s": ("[18, 40]", "script"), "payoff_flash_s": ("1.5", "series"),
            "closing_line": ('"Comment what I should test next."', "series"), "caption_style": ('"v4"', "series"),
            "game_music": ('"cut"', "series"), "game_shot_volume": ("1.0", "default"),
            "line_payoff_full": ("false", "default"),           # Dec 17 b: the tenth setting
            "one_story": ("false", "default"),                  # Dec 18: the eleventh
            "open_on": ('"line1"', "default")}                  # Dec 19: the twelfth
    found = {k: [x for x in lines if x.startswith(k + " ")] for k in want}
    return (got["ready"] is True and "Series: mine (a made-up one)" in lines
            and set(want) == set(series.DEFAULTS)
            and all(len(found[k]) == 1 and v in found[k][0] and found[k][0].endswith(f"(from: {origin})")
                    for k, (v, origin) in want.items())
            and any("no line says the closing line" in x for x in lines)), (got["last"], got["error"], found)


@check
def an_unknown_series_or_setting_stops_the_check():
    """--check stops, with the name of what is wrong, on: a series series.json hasn't got, a setting that isn't one, a wrong
    value (a range past 60 s, a flash of 4 s, music_volume 5), {car} or {n} with no "part", a closing line nobody gave, and
    a broken series.json; a mistake in another series doesn't stop this one"""
    cases = {"unknown series": (dict(series="mystry"), {}, "mystry"),
             "unknown setting": (dict(series="mine"), dict(banner="X"), "banner is not a setting"),
             "range": (dict(series="mine"), dict(length_s=[18, 90]), "length_s is"),
             "flash": (dict(series="mine"), dict(payoff_flash_s=4), "payoff_flash_s is"),
             "volume": (dict(series="mine"), dict(music_volume=5), "music_volume is"),
             "script range": (dict(series="mine", length_s=[10, 30]), {}, "length_s is"),
             "placeholder": (dict(series="mine"), dict(closing_line="Find the {car}."), "{car}"),
             "no part": (dict(series="mine"), dict(closing_line="Comment a test for Part {n}."), "\"part\": 3"),
             "bad part": (dict(series="mine", part="three"), {}, "part is this Short's number")}
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = checktest.world(tmp)
        for name, (script, entry, _) in cases.items():
            with series_file(mine={**SERIES, **entry}):
                got[name] = game_check(root, plain(**script))
        ends = plain(length_s=[18, 60])
        ends["lines"][-1] = dict(ends["lines"][-1], say="And that is it. {closing_line}")
        got["no closing"] = game_check(root, ends)
        with series_file(mine=SERIES, other={"nonsense": 1}):
            fine = game_check(root, plain(series="mine"))
        with series_file(mine=SERIES):
            series.SERIES_FILE.write_text("{", encoding="utf-8")
            got["broken"] = game_check(root, plain(series="mine"))
    say = {**{k: w for k, (_, _, w) in cases.items()}, "no closing": "has a closing_line", "broken": "can't read series.json"}
    return (fine["ready"] is True and set(got) == set(say)
            and all(g["ready"] is False and say[k] in (g["error"] or "") for k, g in got.items())), (
        fine["last"], {k: g["error"] or g["last"] for k, g in got.items()})


@check
def the_series_words_go_through_the_facts_check():
    """a closing line "Comment a test for Part {n}." with "part": 3 is spoken as Part 3, and refused like any other number no
    confirmed fact of its line has; so is a banner's. With a confirmed fact that says 3 both pass, and claims.txt's words are
    the filled ones"""
    entry = {**SERIES, "closing_line": "Comment a test for Part {n}.", "top_banner": {"text": "TESTED: PART {n}", "until_s": 5}}
    script = plain(series="mine", part=3)
    script["lines"][-1] = dict(script["lines"][-1], say="That is all. {closing_line}")
    facts = facts_file.load_facts()
    extra = {"id": "part-three", "claim": "\"Part 3\" is the owner's name for this Short.", "safe_wording": "part 3",
             "status": "confirmed", "time_sensitive": False, "checked_on": "2026-12-16"}
    with series_file(mine=entry):
        bare = make_short.check_script(script, facts, {}, today=checktest.TODAY)
        script["lines"][-1]["facts"] = [*script["lines"][-1]["facts"], "part-three"]
        good = make_short.check_script(script, {**facts, "part-three": extra}, {}, today=checktest.TODAY)
    wrong = [p for p in bare["problems"] if "number 3" in p]
    return (len(wrong) == 2 and any(p.startswith("top_banner") for p in wrong)
            and not [p for p in good["problems"] if "number" in p]
            and good["claims"][-1]["say"].endswith("Comment a test for Part 3.")
            and good["resolved"]["top_banner"]["text"] == "TESTED: PART 3"), (bare["problems"], good["problems"])


@check
def a_series_length_range_only_makes_it_tighter():
    """length_s [18, 25]: a 30 s render is NOT READY and says whose range it is, a 24 s one isn't stopped by it, and one over
    60 s keeps the old reason alone; --check measures its estimate against the same range (the example is about 19 s: fine
    for [18, 25], too short for [40, 60])"""
    with series_file(short={**SERIES, "length_s": [18, 25]}, long={**SERIES, "length_s": [40, 60]}), \
            tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runs = {s: shorttest.short_run(tmp, shorttest.short_script(series="short"),
                                       pacing={"length_s": s, "length_ok": s <= 60, "target_s": [18, 60]}) for s in (24.0, 30.0, 70.0)}
        why = {s: r["lines"][-1] for s, r in runs.items()}
        root = checktest.world(tmp / "world")
        fits, short = (game_check(root, plain(series=n)) for n in ("short", "long"))
    return (runs[24.0]["ready"] is True and "30.0 s long; its length_s is 18-25 s (from: series)" in why[30.0]
            and why[70.0].startswith("NOT READY") and "length_s" not in why[70.0] and "18-60 s" in why[70.0]
            and fits["ready"] is True and "the limits are 18-25 s" in fits["text"]
            and short["ready"] is False and "too short" in short["last"]), (why, fits["last"], short["last"])


@check
def the_render_gets_the_series_settings_and_the_folder_says_so():
    """a render of a series's script: explainer.py's script has the series's banner, music_volume, caption style and game
    settings and none of make_short's own keys; script.json is the script as given; log.json names the series and where each
    setting came from; the closing line is what is said"""
    script = shorttest.short_script(series="mine", music_volume=0.9)
    script["lines"][-1] = dict(script["lines"][-1], say=script["lines"][-1]["say"] + " {closing_line}")
    with series_file(mine=SERIES), tempfile.TemporaryDirectory() as tmp:
        run = shorttest.short_run(tmp, script, pacing={"length_s": 24.0})
        kept = json.loads((run["out"] / "script.json").read_text(encoding="utf-8"))
        log = json.loads((run["out"] / "log.json").read_text(encoding="utf-8"))
        claims = (run["out"] / "claims.txt").read_text(encoding="utf-8")
    got = run["rendered"][0]
    return (run["ready"] is True and kept == script and got["top_banner"] == SERIES["top_banner"] and got["music"] is None
            and (got["music_volume"], got["caption_style"], got["game_music"]) == (0.9, "v4", "cut")
            and not set(got) & {"series", "part", "length_s", "closing_line", "payoff_flash_s"}
            and "game_shot_volume" not in got
            and log["series"]["name"] == "mine" and log["series"]["settings"]["music_volume"] == {"value": 0.9, "from": "script"}
            and got["lines"][-1]["say"].endswith("Comment what I should test next.") and "I TESTED THIS" in claims), (
        run["error"], run["lines"][-1:], got, log.get("series"))


@check
def music_may_name_a_folder():
    """"music": a folder of the music folder: one of its tracks is picked, the same one each time for a title, never a track
    from outside it; a folder with no audio and a name that is neither are problems; a file and "auto" are picked as before"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("a.wav", "creepy/low.wav", "creepy/drone.wav"):
            (root / "music" / name).parent.mkdir(parents=True, exist_ok=True)
            explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=200:d=1", root / "music" / name])
        (root / "music" / "empty").mkdir()
        folder, wrong = explainer.parse_music("creepy", root)
        picks = {explainer.pick_music(folder, root, 5, seed)[0].name for seed in "abcdefgh"}
        again = {explainer.pick_music(folder, root, 5, "a")[0].name for _ in range(3)}
        empty, gone = explainer.parse_music("empty", root)[1], explainer.parse_music("nope", root)[1]
        named = explainer.pick_music(explainer.parse_music("a.wav", root)[0], root, 5, "x")
        auto = explainer.pick_music("auto", root, 5, "x")
        none = explainer.pick_music(None, root, 5, "x")
    return (wrong is None and picks == {"low.wav", "drone.wav"} and len(again) == 1 and "no audio files" in empty
            and "music file not found" in gone and named[0].name == "a.wav" and named[1] == "named in the script"
            and auto[0].name == "a.wav" and none == (None, None)), (picks, again, empty, gone, named, auto, none)


# --- Step 2: game-audio shots ---

def loaded(script, root):
    """explainer.py's reading of a make_short script."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "s.json"
        path.write_text(json.dumps(make_short.check_script(script, facts_file.load_facts(), {}, root=root)["resolved"]), encoding="utf-8")
        return explainer.load_script(path, root)


def fake_voice(lines, rate=24000):
    """What synthesize() gives for lines, made up: every word 0.25 s of a tone, GAP_S between lines."""
    audio, words, starts, at = [], [], [], 0
    for line in lines:
        if audio:
            audio.append(np.zeros(int(explainer.GAP_S * rate), np.float32))
            at += len(audio[-1])
        starts.append(at / rate if starts else 0.0)
        for token in explainer.spoken_tokens(line["say"]):
            words.append({"text": token, "start": at / rate, "end": at / rate + 0.25, "sentence": len(starts)})
            audio.append(np.full(int(0.25 * rate), 0.5, np.float32))
            at += len(audio[-1])
    return np.concatenate(audio), rate, words, starts


def timeline(script):
    """(slots, voice, rate, words) of a loaded script with fake_voice, opened up and planned as a render does."""
    audio, rate, words, starts = fake_voice(script["lines"])
    audio, words, starts = explainer.make_room(audio, rate, words, starts, script["lines"])
    slots = explainer.plan_slots(script["lines"], starts, round(len(audio) / rate * explainer.FPS), script["loop_ending"])
    explainer.plan_videos(slots)
    return slots, audio, rate, words


@check
def the_voice_is_silent_for_exactly_the_game_audio_shots():
    """game-audio shots after line 1's words (two, one running on from the other), before line 2's and after the last line's:
    each is up for exactly its seconds, on silence in the voice (every sample 0), and no word is said over any of them; all
    the words are still there in order, the line's other shots fill its words' time, and the shots leave no gap"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        script = loaded(game_script([shot(1), heard(5, 2.0), heard(7, 1.5, follows=True)], [heard(3, 1.0), shot(6), shot(9, 1.2)],
                                    [shot(2)], [shot(4), heard(16, 3.0)]), root)
        slots, audio, rate, words = timeline(script)
    up = [(s["start"] / 30, s["end"] / 30, s["start_s"]) for s in slots if explainer.is_game_audio(s["visual"])]
    # Dec 17 (#3, #11 of the review of PR 69): every sample of every game-audio frame, not all but one frame at each end
    quiet = all(not audio[round(a * rate):round(b * rate)].any() for a, b, _ in up)
    said = [w for w in words for a, b, _ in up if w["start"] < b and a < w["end"]]
    joined = all(x["end"] == y["start"] for x, y in zip(slots, slots[1:])) and slots[0]["start"] == 0
    # The voice's own 16.36 s (64 words, 3 gaps between lines) and GAP_S after its last word, up to a whole frame, then the
    # 7.5 s of game audio: 16.5 + 7.5 s (until Dec 17 16.48 + 7.5, within 0.01)
    spoken = math.ceil(round((64 * 0.25 + 4 * 0.12) * 30, 6)) / 30
    return ([round(b - a, 4) for a, b, _ in up] == [2.0, 1.5, 1.0, 3.0] and [s for *_, s in up] == [5.0, 7.0, 3.0, 16.0]
            and quiet and not said and joined and len(words) == 64 and len(slots) == 9
            and all(x["end"] <= y["start"] + 1e-9 for x, y in zip(words, words[1:]))
            and abs(len(audio) / rate - (spoken + 7.5)) < 1e-9 and len(audio) % (rate // 30) == 0
            and explainer.game_shot_faults(slots) == []), (up, quiet, said[:3], joined, len(words), len(slots), len(audio) / rate)


@check
def without_a_game_audio_shot_the_voice_and_the_timeline_are_the_same():
    """make_room gives back the very same samples, words and starts for a script with no game-audio shot; its shots' frames are
    those of plan_slots' rules before Dec 16, written out here again, for shots with and without fixed seconds"""
    def before(line, n, a, b):             # plan_slots' inside for one line, as it was
        weights, out = [v.get("weight", 1.0) for v in line["visuals"]], []
        fixed = [min(round(v["seconds"] * 30), b - a) if v.get("seconds") else None for v in line["visuals"]]
        room, free = max(0, (b - a) - sum(f for f in fixed if f)), sum(w for w, f in zip(weights, fixed) if f is None)
        edge, share, used = a, 0.0, 0
        for w, f in zip(weights, fixed):
            if f is None:
                share += w
                upto = int(room * share / free + 1e-9)
                f, used = upto - used, upto
            start, end = edge, min(edge + f, b)
            edge = end
            if end > start:
                out.append((n, start, end))
        if edge < b and out:
            out[-1] = (n, out[-1][1], b)
        return out
    with tempfile.TemporaryDirectory() as tmp:
        script = loaded(game_script([shot(1), shot(5, 1.4)], [shot(3, weight=2.0), shot(6), shot(9)], [shot(2, 1.0)], [shot(4)]),
                        game_world(tmp))
    audio, rate, words, starts = fake_voice(script["lines"])
    got = explainer.make_room(audio, rate, words, starts, script["lines"])
    slots = explainer.plan_slots(script["lines"], starts, 500, False)
    edges = [round(s * 30) for s in starts] + [500]
    want = [x for n, line in enumerate(script["lines"]) for x in before(line, n, edges[n], edges[n + 1])]
    return (got[0] is audio and got[1] is words and got[2] is starts
            and [(s["line"], s["start"], s["end"]) for s in slots] == want and len(want) == 7), (want, len(slots))


@check
def a_game_audio_shot_that_cannot_work_stops_the_script():
    """refused, each with its reason: audio that isn't "game", a picture, no seconds, 0.5 s or 6 s of it, sound or min_seconds
    with it, game_music or caption without it, a game_music that isn't one, a caption of 3 lines, one too long to read or with
    a bottom label, a video with no sound track, one that ends too soon, a shot in the middle of its line, a line with no other
    shot, and one the loop ending would cover"""
    fine = [shot(2)]
    with_beat = lambda beat, **change: [shot(1), {k: v for k, v in {**beat, **change}.items() if v is not None}]
    cases = [('audio is "game"', with_beat(heard(5), audio="voice")), ("is not a video", with_beat(heard(5), file="input/p.png")),
             ('needs its "seconds"', with_beat(heard(5), seconds=None)), ('needs its "seconds"', with_beat(heard(5), seconds=0.5)),
             ('needs its "seconds"', with_beat(heard(5), seconds=6.0)), ("use one of the two", with_beat(heard(5), sound=True)),
             ("takes no min_seconds", with_beat(heard(5), min_seconds=1.0)), ('go with "audio"', with_beat(shot(5, 2.0), game_music="cut")),
             ('go with "audio"', with_beat(shot(5, 2.0), caption="HI")), ("game_music is duck or cut", with_beat(heard(5), game_music="off")),
             ("2 lines at most", with_beat(heard(5), caption="A|B|C")), ("too long to read", with_beat(heard(5), caption="WORDS " * 30)),
             ("cover each other", with_beat(heard(5), caption="HI", label={"text": "HERE", "pos": "bottom"})),
             ("this file has none", with_beat(heard(5), file="input/mute.mp4")), ("the video ends at 30.0 s", with_beat(heard(28.5))),
             ("before or after all", [shot(1), heard(5), shot(8)]), ("a shot of their own", [heard(5)])]
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc=s=320x180:d=10:r=10", root / "input" / "mute.mp4"])
        explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc=s=320x180:r=1", "-frames:v", "1", root / "input" / "p.png"])

        def refusal(script):
            try:
                loaded(script, root)
            except explainer.ScriptError as e:
                return str(e)
            return "nothing"
        got = [(why, refusal(game_script(beats, fine, fine, fine))) for why, beats in cases]
        loop = refusal(game_script(fine, fine, fine, [shot(1), heard(5)], loop_ending=True))
        good = refusal(game_script([shot(1), heard(5)], [heard(8), shot(2)], fine, fine, loop_ending=True))
    wrong = [(why, g) for why, g in got if why not in g]
    return len(got) == 17 and not wrong and "the loop ending would cover" in loop and good == "nothing", (wrong, loop, good)


def tone_db(x, hz, rate=explainer.RATE):
    """How loud one pitch is in a stretch of sound, in dB under a full-scale sine (the mean of its 0.1 s pieces' power)."""
    x = np.asarray(x, float).mean(1) if np.ndim(x) == 2 else np.asarray(x, float)
    k = rate // 10
    x = x[:len(x) // k * k].reshape(-1, k)
    wave = np.exp(-2j * np.pi * hz * np.arange(k) / rate)
    return float(10 * np.log10(max(((abs(x @ wave) * 2 / k) ** 2).mean(), 1e-12)))


def music_bed_before(music, voice, volume, work):
    """explainer.music_bed as it was on main before Dec 16, written out here again (Dec 17, #13 of the review of PR 69: the check
    compared the new code with itself)"""
    from explainer import (F32, GAP_LIFT_DB, MUSIC_FADE_IN_S, MUSIC_FADE_OUT_S, MUSIC_LUFS, MUSIC_PRESENCE, RATE, duck_curve, fade,
                           ffmpeg, measure_loudness)
    import math
    raw = work / "music.f32"
    seconds = len(voice) / RATE
    ffmpeg(["-stream_loop", "-1", "-i", music, "-t", f"{seconds:.3f}", "-vn", "-af", f"aresample={RATE},{MUSIC_PRESENCE}",
            *F32, raw])
    level = measure_loudness(raw, F32)[0]
    track = np.zeros((len(voice), 2), dtype=np.float32)
    decoded = np.fromfile(raw, np.float32).reshape(-1, 2)[:len(voice)]
    track[:len(decoded)] = decoded
    gain_db = (MUSIC_LUFS - level if math.isfinite(level) else 0.0) + 20 * math.log10(volume)
    curve = duck_curve(voice[:, 0])
    lift = np.interp(np.arange(len(voice)) / RATE, (np.arange(len(curve)) + 0.5) * 0.01, curve)
    gain = 10 ** ((gain_db + lift) / 20) * fade(len(voice), MUSIC_FADE_IN_S) * fade(len(voice), MUSIC_FADE_OUT_S)[::-1]
    lifted = float((curve > GAP_LIFT_DB / 2).sum() * 0.01)
    return track * gain[:, None].astype(np.float32), {"music_lufs": round(level, 1), "gain_db": round(gain_db, 2),
                                                      "lifted_s": round(lifted, 2)}


@check
def the_music_ducks_or_stops_under_a_game_audio_shot():
    """the music under a game-audio shot of 4-6 s: "duck" leaves it 8 dB under where it sits under the voice (it would rise 4 dB
    in any other pause of the voice), "cut" leaves nothing; before and after it is the same, sample for sample, as without
    the shot, from 0.16 s off its edges; with no such shot music_bed gives exactly what main's music_bed did (music_bed_before),
    samples and numbers, with no spans and with an empty list of them"""
    rate = explainer.RATE
    voice = np.zeros((10 * rate, 2), np.float32)
    say = np.sin(np.arange(4 * rate) * 0.05).astype(np.float32)[:, None] * 0.5
    voice[:4 * rate], voice[6 * rate:] = say, say
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=900:r=48000:d=10", tmp / "m.wav"])
        for how in ("none", "plain", "duck", "cut"):
            extra = {} if how == "none" else {"spans": () if how == "plain" else [(4.0, 6.0, how)]}
            got[how] = explainer.music_bed(tmp / "m.wav", voice, 1.0, tmp, **extra)
        got["before"] = music_bed_before(tmp / "m.wav", voice, 1.0, tmp)
    bed = {k: v[0] for k, v in got.items()}
    level = lambda how, a, b: tone_db(bed[how][int(a * rate):int(b * rate)], 900)
    said = level("none", 2, 3)
    edge = int(0.16 * rate)
    same = all(np.array_equal(bed["none"][:4 * rate - edge], bed[k][:4 * rate - edge])
               and np.array_equal(bed["none"][6 * rate + edge:], bed[k][6 * rate + edge:]) for k in ("duck", "cut"))
    return (all(np.array_equal(bed["before"], bed[k]) and got[k][1] == got["before"][1] for k in ("none", "plain")) and same
            and abs(level("none", 4.5, 5.5) - said - explainer.GAP_LIFT_DB) < 0.3
            and abs(level("duck", 4.1, 5.9) - said - explainer.GAME_DUCK_DB) < 0.3
            and not bed["cut"][int(4.01 * rate):int(5.99 * rate)].any()), (
        said, level("none", 4.5, 5.5), level("duck", 4.1, 5.9), level("cut", 4.1, 5.9), same)


@check
def the_games_own_sound_fills_the_shot_and_nothing_else():
    """the sound of two game-audio shots that run on from one another is one piece: no dip at the cut between them, -16 LUFS,
    and not a sample outside them; game_shot_volume 0.5 is 6 dB less; a faint recording is raised 20 dB and no more; seconds
    with no sound stop the render with the place in the video"""
    with tempfile.TemporaryDirectory() as tmp:
        root, work = game_world(tmp), Path(tmp)
        script = loaded(game_script([shot(1), heard(5, 2.0), heard(7, 1.5, follows=True, focus=0.3)], [shot(6)], [shot(2)], [shot(4)]), root)
        slots, audio, rate, _ = timeline(script)
        n = round(len(audio) / rate * explainer.RATE)
        track, pieces = explainer.game_shots_bed(slots, n, 1.0, work)
        half, _ = explainer.game_shots_bed(slots, n, 0.5, work)
        faint = root / "input" / "faint.mkv"
        explainer.ffmpeg(["-i", root / FILE, "-af", "volume=-35dB", "-c:v", "copy", "-c:a", "pcm_s16le", faint])
        explainer.probe.cache_clear()
        quiet = copy.deepcopy(slots)
        for s in quiet:
            s["visual"]["path"] = faint
        _, raised = explainer.game_shots_bed(quiet, n, 1.0, work)
        for s in quiet:
            s["start_s"], s["visual"]["path"] = 19.5 + s["start_s"] - 5.0, root / FILE
        try:
            stopped = f"it went on: {explainer.game_shots_bed(quiet, n, 1.0, work)[1]}"
        except explainer.ScriptError as e:
            stopped = str(e)
    a, b = (round(x * explainer.RATE) for x in (slots[1]["start"] / 30, slots[2]["end"] / 30))
    cut = round(slots[2]["start"] / 30 * explainer.RATE)
    rms = lambda x: float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9))
    return (len(pieces) == 1 and pieces[0]["shots"] == 2 and pieces[0]["seconds"] == 3.5
            and not track[:a].any() and not track[b:].any()
            and abs(rms(track[cut - 480:cut + 480]) - rms(track[a + 9600:b - 9600])) < 0.2
            and abs(pieces[0]["lufs"] + pieces[0]["gain_db"] - explainer.GAME_SHOT_LUFS) < 0.1
            and abs(rms(track[a:b]) - rms(half[a:b]) - 6.02) < 0.05 and raised[0]["gain_db"] == explainer.GAME_SHOT_MAX_GAIN_DB
            and "a game-audio shot with no sound: 20.0-23.0 s" in stopped), (pieces, raised, stopped)


@check
def captions_pause_over_a_game_audio_shot_but_for_its_own():
    """the spoken captions end where a game-audio shot starts, in the word and the phrase style; its own "caption" is up for
    exactly the shot, and once, not twice, over two shots in a row that say the same; a shot without one shows none"""
    with tempfile.TemporaryDirectory() as tmp:
        script = loaded(game_script([shot(1), heard(5, 2.0, caption="irresponsible!"), heard(7, 1.5, follows=True, caption="irresponsible!")],
                                    [shot(6), heard(16, 1.0)], [shot(2)], [shot(4)]), game_world(tmp))
    slots, audio, rate, words = timeline(script)
    spans = explainer.game_spans(slots)
    hidden = explainer.caption_gaps(slots, "word")
    for w in words:
        w.update(pause=False, colour=None, tag=None)
    total = len(audio) / rate

    def seconds(text):
        h, m, s = text.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    when = lambda event: tuple(seconds(x) for x in event.split(",")[1:3])
    spoken = {"word": explainer.word_events(words, total, hidden), "phrase": explainer.caption_events(words, total, hidden)}
    over = {k: [e for e in events if any(when(e)[0] < b - 0.02 and a + 0.02 < when(e)[1] for a, b, _ in spans)]
            for k, events in spoken.items()}
    own = explainer.game_caption_events(slots)
    a, b = slots[1]["start"] / 30, slots[2]["end"] / 30
    return (not any(over.values()) and all(len(e) >= 16 for e in spoken.values()) and len(own) == 1 and "IRRESPONSIBLE!" in own[0]
            and abs(when(own[0])[0] - a) < 0.03 and abs(when(own[0])[1] - b) < 0.03), (over, own, a, b)


@check
def no_effect_of_ours_on_a_cut_to_the_games_sound():
    """plan_sfx puts no whoosh and no hit on a game-audio shot, not even when its line starts on it; the other lines keep theirs,
    and "lines+hit" too"""
    with tempfile.TemporaryDirectory() as tmp:
        script = loaded(game_script([shot(1)], [heard(5, 2.0), shot(6)], [shot(2)], [shot(4), heard(8, 1.0)]), game_world(tmp))
    slots = timeline(script)[0]
    games = [a for a, _, _ in explainer.game_spans(slots)]
    starts = {s["line"]: s["start"] / 30 for s in reversed(slots)}
    plain_fx, hits = explainer.plan_sfx(slots), explainer.plan_sfx(slots, line_hits=True)
    return ([round(e["at_s"], 2) for e in plain_fx] == [round(starts[2], 2), round(starts[3], 2)] and len(hits) == 4
            and not [e for e in plain_fx + hits if any(abs(e["at_s"] - g) < 0.05 for g in games)]), (plain_fx, hits, games, starts)


@check
def subtitles_are_found_where_they_are():
    """subtitle_crop on the made-up recording: the long subtitle's two ends within 2 % of the frame's width of where they were
    drawn, the short one found too, and nothing where there is none; a full-screen crop cuts the long one and keeps the short
    one, and a crop as wide as the frame is never looked into"""
    path = recording()
    long, short, none = (subtitle_crop.text_spread(path, a, 2.0) for a in (9.0, 14.5, 3.0))
    full = (437, 0, 405, 720)
    cut, kept = subtitle_crop.cut_by(path, 9.0, 2.0, full, (1280, 720)), subtitle_crop.cut_by(path, 14.5, 2.0, full, (1280, 720))
    whole = subtitle_crop.cut_by("no such file", 9.0, 2.0, (0, 0, 1280, 720), (1280, 720))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "9", "-i", str(path), "-frames:v", "1", "-vf",
                          "crop=iw:ih*0.2:0:ih*0.8,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    drawn = np.flatnonzero((np.frombuffer(raw, np.uint8).reshape(-1, 1280) > 200).any(0)) / 1280
    return bool(long is not None and short is not None and none is None and abs(long[0] - drawn[0]) < 0.02
                and abs(long[1] - drawn[-1]) < 0.02 and long[1] - long[0] > 0.4 and short[1] - short[0] < 0.3
                and cut is not None and cut[:2] == long and kept is None and whole is None), (
        long, (drawn[0], drawn[-1]), short, none, cut, kept)


@check
def check_stops_a_game_audio_shot_with_no_sound_or_cut_subtitles():
    """--check, with nothing heavy started: a game-audio shot on the recording's silent end, or whose sound stops half way, is NOT
    READY and says where; so is a full-screen one whose crop cuts the game's subtitle; the same one as a 16:9 card, and a
    full-screen one over the short subtitle, pass; one shot of 4 s is warned about (the pacing check's 3 s); a render stops on
    the silent one too, before the voice is made"""
    rest = [[shot(2), shot(4)], [shot(6)], [shot(13)]]
    screen = lambda at: {**shot(at, 2.0), "audio": "game"}
    scripts = {"silent": heard(24), "half": heard(18.5, 3.0), "cut": screen(9), "card": heard(9), "short": screen(14.5), "slow": heard(3, 4.0)}
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        for name, beat in scripts.items():
            got[name] = game_check(root, game_script([shot(1), beat], *rest))
        path = Path(tmp) / "render.json"
        path.write_text(json.dumps(game_script([shot(1), scripts["silent"]], *rest)), encoding="utf-8")
        real, explainer.render = explainer.render, lambda *a, **k: 1 / 0
        try:
            make_short.make_short(path, shorts_dir=root / "shorts", root=root, today=checktest.TODAY, tags={}, log=lambda *a: None)
            stopped = "it went on"
        except (make_short.ShortError, ZeroDivisionError) as e:
            stopped = f"{type(e).__name__}: {e}"
        finally:
            explainer.render = real
    last = {k: g["last"] for k, g in got.items()}
    return ([g["ready"] for g in got.values()] == [False, False, False, True, True, True]
            and "with no sound: 0:24.0-0:26.0" in last["silent"] and "with no sound: 0:20.0-0:21.5" in last["half"]
            and "the game's subtitles reach from" in last["cut"] and "card_aspect" in last["cut"]
            and "pacing check stops a Short at 3 s" in got["slow"]["text"] and "pacing check stops" not in got["card"]["text"]
            and "ffmpeg reading" in got["card"]["seen"] and stopped.startswith("ShortError: a game-audio shot can't be used")
            and "with no sound: 0:24.0-0:26.0" in stopped), (last, stopped)


@check
def the_estimate_counts_the_seconds_nobody_speaks():
    """64 words at speed 1 are about 17 s; with 5 s of game audio --check says about 22 s and says why, and puts the shots after it
    where the voice comes back; a caption's number is checked against the facts like any other word on screen"""
    rest = [[shot(2), shot(4)], [shot(6)], [shot(13)]]
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        got = game_check(root, game_script([shot(1), heard(5, 2.5), heard(7.5, 2.5, follows=True)], *rest))
        number = game_check(root, game_script([shot(1), heard(5, 2.5, caption="7 TIMES")], *rest))
        resolved = make_short.check_script(game_script([shot(1), heard(5, 2.5)], *rest), facts_file.load_facts(), {}, root=root)["resolved"]
        plan = make_short.planned_log(resolved, root, 4.0)["visuals"]
    return (got["ready"] is True and "about 22 s" in got["text"] and "5 s of game audio with no voice" in got["text"]
            and number["ready"] is False and "it shows the number 7" in number["last"]
            and [(v["start_s"], v["seconds"]) for v in plan[:3]] == [(0.0, 4.0), (4.0, 2.5), (6.5, 2.0)]
            and plan[1]["audio"] == "game" and "audio" not in plan[0] and plan[1]["crop"] == [0, 0, 1280, 720]), (
        got["text"][-900:], number["last"], plan[:3])


@check
def a_payoff_with_the_games_sound_opens_and_closes_the_short():
    """a payoff shot that is a game-audio one: the flash at 0:00 plays its sound under the hook line, as a "sound": true payoff's
    does, and is no game-audio shot itself; when the script ends on it, the closing shot the tool adds runs on with the game's
    sound, so no words are needed there, and the plan holds together"""
    # Dec 17: the payoff is 2 s, as long as the flash; 1.5 s left a 0.5 s jump before the closing shot (its ends were 16.0-17.5
    # and 18.0), which #7 of the review now refuses (a_last_game_audio_payoff_shorter_than_the_flash_is_refused)
    script = game_script([shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13), heard(16, 2.0, payoff=True)],
                         open_on="payoff")                     # Dec 19: the flash only when asked
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        got = make_short.check_script(script, facts_file.load_facts(), {}, root=root)
        first, last = got["resolved"]["lines"][0]["beats"][0], got["resolved"]["lines"][-1]["beats"][-1]
        slots = timeline(loaded(script, root))[0]
    ends = [(round(s["start_s"], 2), round(s["frames"] / 30, 2)) for s in slots[-2:]]
    return (got["problems"] == [] and first["sound"] is True and "audio" not in first and first["seconds"] == 2.0
            and last["audio"] == "game" and last["follows"] is True and "min_seconds" not in last
            and ends == [(16.0, 2.0), (18.0, 1.5)] and explainer.game_shot_faults(slots) == []), (got["problems"], first, last, ends)


@check
@testkit.full
@testkit.needs("kokoro")
def a_real_render_lets_the_game_speak():
    """a real render (Kokoro, ffmpeg) with 3 s of game audio after line 1 and a caption of its own: in the finished file the
    recording's tone is loud for those 3 s and gone from the rest, no word is timed inside them, the caption is on screen then
    and the spoken ones are not, log.json says which seconds and what the music did, and the file is as long as the voice"""
    script = game_script([shot(1), shot(3), heard(5, 3.0, caption="*SAY IT*")], [shot(6)], [shot(2)], [shot(13)],
                         music="m.wav", speed=1.2, game_music="cut", game_shot_volume=0.5)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        root = game_world(tmp)
        explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=3000:r=48000:d=4", root / "music" / "m.wav"])
        path = tmp / "resolved.json"
        path.write_text(json.dumps(make_short.check_script(script, facts_file.load_facts(), {}, root=root)["resolved"]), encoding="utf-8")
        explainer.render(path, root, tmp / "out", run_dir=tmp / "run")
        log = json.loads((tmp / "run" / "log.json").read_text(encoding="utf-8"))
        short = str(tmp / "run" / "short.mp4")
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", short, "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                             capture_output=True).stdout
        sound = np.frombuffer(raw, np.float32)
        piece = log["game_shots"]["pieces"][0]
        a, b = piece["at_s"], piece["at_s"] + piece["seconds"]

        def cyan(t):                      # how much of the caption band is the caption's colour
            frame = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", short, "-frames:v", "1", "-vf",
                                    "crop=1080:200:0:1160,scale=270:50,format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
            x = np.frombuffer(frame, np.uint8).reshape(-1, 3).astype(int)
            return float(((x[:, 0] < 90) & (x[:, 1] > 180) & (x[:, 2] > 200)).mean())
        seen = [round(cyan(t), 3) for t in (a - 0.6, a + 1.0, b - 0.3, b + 0.6)]
        voice = explainer.read_wav(tmp / "run" / "voice.wav")         # Dec 17 (#11): the voice itself, not the mix
    hush = voice[round(a * 48000):round(b * 48000)]
    spoken = voice[round(0.1 * 48000):round((a - 0.2) * 48000)]
    cut = lambda x, y: sound[int(x * 48000):int(y * 48000)]
    tone = [round(tone_db(cut(x, y), TONE_HZ), 1) for x, y in ((a + 0.2, b - 0.2), (0.1, a - 0.2), (b + 0.2, len(sound) / 48000 - 0.2))]
    music = [round(tone_db(cut(x, y), 3000), 1) for x, y in ((a + 0.2, b - 0.2), (0.6, a - 0.2))]
    inside = [w for w in log["word_times"] if w["start_s"] < b - 0.04 and a + 0.04 < w["end_s"]]
    return (piece["seconds"] == 3.0 and tone[0] > max(tone[1:]) + 25
            and abs(piece["lufs"] + piece["gain_db"] - explainer.GAME_SHOT_LUFS + 6.02) < 0.1 and music[0] < music[1] - 15 and not inside
            and seen[1] > 0.02 and seen[2] > 0.02 and seen[0] < 0.005 and seen[3] < 0.005
            and log["game_shots"]["music"] == ["cut"] and log["game_shots"]["seconds"] == 3.0
            and [v.get("audio") for v in log["visuals"]].count("game") == 1
            and len(hush) == 3 * 48000 and not hush.any() and np.abs(spoken).max() > 0.1
            and abs(log["durations"]["video_s"] - log["durations"]["voice_s"]) < 0.1), (
        piece, tone, music, inside, seen, log["game_shots"], float(np.abs(hush).max()) if len(hush) else None)


# --- Step 3: the owner's map approvals ---

MAP_LINE, MENU_LINE = "Player views map with location markers and shop info.", "Player views weapon stats in inventory menu."
WHY_MAP = "I opened the map to show where the car is"


def sheet(t, line, activity="menu_map"):
    return {"t": t, "notable": line, "activity": activity}


def map_world(tmp, sheets=(sheet(6.0, MAP_LINE), sheet(12.0, MAP_LINE)), label="menu_map", notable=()):
    """game_world whose index calls 6-18 s a menu_map (or another label), with these sheets there."""
    return game_world(tmp, segments=[("on_foot", 0.0, 6.0), {"activity": label, "start_s": 6.0, "end_s": 18.0, "notable": [
        {"t": 6.0, "text": t} for t in notable]}, ("on_foot", 18.0, 30.0)], sheets=list(sheets))


def map_script(at=8.0, seconds=2.0, spans=((6.0, 18.0),), **more):
    """A script whose second line shows the map at `at`, with an approval of each span (more: its other keys)."""
    approved = [{"file": FILE, "from_s": a, "to_s": b, "why": WHY_MAP, **more} for a, b in spans]
    return game_script([shot(1), shot(3)], [shot(at, seconds), shot(21)], [shot(23)], [shot(25)], **({"approved": approved} if approved else {}))


@check
def a_map_is_shown_only_where_the_owner_approved_it_as_one():
    """the index calls 6-18 s menu_map and its lines say it is a map. --check on a shot at 8-10 s: NOT READY with no approval
    and with one that doesn't say map; with "map": true over 6-18 s it passes, and says so (APPROVED by you, and a FLAG); over
    6-9.5 s, which ends inside the shot, or 6-10.2 s, under half a second after it, it is NOT READY"""
    cases = {"none": dict(spans=()), "plain": {}, "map": dict(map=True), "short": dict(map=True, spans=((6.0, 9.5),)),
             "close": dict(map=True, spans=((6.0, 10.2),))}
    with tempfile.TemporaryDirectory() as tmp:
        root = map_world(tmp)
        got = {k: game_check(root, map_script(**how)) for k, how in cases.items()}
    return ([k for k, g in got.items() if g["ready"]] == ["map"]
            and all("is not clean footage in the index" in got[k]["last"] and "line 2" in got[k]["last"] for k in ("none", "plain", "short", "close"))
            and "your approval lets only the cutscene and phone labels through" in got["plain"]["last"]
            and "your approval lets only the cutscene, phone and map labels through" in got["short"]["last"]
            and "FLAG: APPROVED: line 2" in got["map"]["text"] and "cutscene, phone or map label" in got["map"]["text"]
            and "APPROVED by you" in got["map"]["text"] and "a map): " + WHY_MAP in got["map"]["text"]
            and "menus, loading screens" in got["map"]["text"]), {k: g["last"] for k, g in got.items()}


@check
def a_menu_or_a_loading_screen_is_never_let_through_as_a_map():
    """all of it under an approval with "map": true over the whole 6-18 s, each NOT READY: the weapon menu, the pause menu's map
    tab, a menu whose line doesn't say what it is, no line at all, a loading screen (the label, or a sheet of the stretch), a shot
    that runs from the map into the menu after it, and one that stops 0.3 s before that menu. The reason quotes the index's
    line. A shot on the map part alone passes, and so does a stretch with no sheets whose own line says map"""
    two = lambda second: (sheet(6.0, MAP_LINE), sheet(12.0, second))
    worlds = {"weapons": dict(sheets=two(MAP_LINE)[:0] + (sheet(6.0, MENU_LINE), sheet(12.0, MENU_LINE))),
              "pause": dict(sheets=(sheet(6.0, "Mission pause menu with map and mission options visible"),)),
              "unsaid": dict(sheets=(sheet(6.0, "Player stands near parked cars."),)), "no line": dict(sheets=()),
              "loading": dict(label="loading"), "loading sheet": dict(sheets=(sheet(6.0, MAP_LINE), sheet(6.0, "A black screen.", "loading"))),
              "into": dict(sheets=two(MENU_LINE)), "near": dict(sheets=two(MENU_LINE)), "map part": dict(sheets=two(MENU_LINE)),
              "own line": dict(sheets=(), notable=[MAP_LINE])}
    at = {"into": 11.0, "near": 9.7}
    got = {}
    for name, how in worlds.items():
        with tempfile.TemporaryDirectory() as tmp:
            got[name] = game_check(map_world(tmp, **how), map_script(at.get(name, 8.0), map=True))
    bad = [k for k in worlds if k not in ("map part", "own line")]
    return (all(got[k]["ready"] is False and "line 2: " in got[k]["last"] and "is not clean footage in the index" in got[k]["last"] for k in bad)
            and got["map part"]["ready"] is True and got["own line"]["ready"] is True
            and repr(MENU_LINE) in got["weapons"]["last"] and repr(MENU_LINE) in got["into"]["last"] and "'(loading)'" in got["loading sheet"]["last"]), (
        {k: g["last"] for k, g in got.items()})


@check
def the_words_that_tell_a_map_from_a_menu_hold_on_real_lines():
    """reads_as_map on lines the index really wrote (Dec 16): the maps pass; the weapon wheel, the wardrobe, the shops, the save
    screen, the photo studio, the pause menu and a map tab picked in a menu don't"""
    maps = ("Player views map with tattoo parlor marker highlighted.", "Player navigates map with mission options and delivery tasks.",
            "Player views map of Vice-Dale County and surrounding islands.", "Player sets destination on map near VCIA waterway.",
            "Player views map with locations and options for style and thrift shops.", "Player views map with mission markers and a security alert.")
    menus = ("Player changes outfits in wardrobe menu.", "Player switches longarms in weapon menu, no action taken.",
             "Player in Photo Studio viewing map with blurred game background.", "Menu screen with map selected, blurred gameplay background",
             "Mission pause menu with map and mission options visible", "Player reviews dialogue and maps in pause menu.",
             "Game save menu displayed with multiple save slots and mission summaries.", "Player views gun skins in a shop menu with price and stats.",
             "Game paused at mission end with menu options visible", "Player views collectible cards at pawn shop with staff present.",
             "Player in menu, selecting Map option in VI game interface.", "", None)
    return (all(map(make_short.reads_as_map, maps)) and not any(map(make_short.reads_as_map, menus))), (
        [m for m in maps if not make_short.reads_as_map(m)], [m for m in menus if make_short.reads_as_map(m)])


@check
def map_is_true_or_left_out():
    """an approval's "map" that is false, "yes" or 1, or any key but map beyond the four, stops the Short; "map": true still needs its
    why and its seconds; an approval without it is read exactly as before"""
    read = lambda **change: make_short.approvals_of(map_script(**change))
    wrong = {repr(v): read(map=v) for v in (False, "yes", 1, None)}
    other = read(map=True, by="owner")
    no_why = make_short.approvals_of({**map_script(), "approved": [{"file": FILE, "from_s": 6, "to_s": 18, "why": " ", "map": True}]})
    good, plain_one = read(map=True), read()
    return (all(got == [] and "map is true" in why[0] for got, why in wrong.values()) and other[0] == [] and "nothing else" in other[1][0]
            and no_why[0] == [] and "why says" in no_why[1][0] and good[1] == [] and good[0][0]["map"] is True
            and plain_one[1] == [] and set(plain_one[0][0]) == {"file", "from_s", "to_s", "why", "path"}), (wrong, other, no_why, good, plain_one)


@check
def the_render_lets_a_map_through_by_the_same_rule():
    """gameplay_checks of a render, with a stand-in for the safety question that says "menu or map" over the shot: inside a map
    approval it is a flag when its note says map, and blocks when the note says menu, when it also sees a loading screen or a
    cutscene outside the approval's word, or under an approval without map; posted footage under a map approval still blocks, and
    log.json and claims.txt say what was let through"""
    run_log = {"visuals": [{"line": 2, "source": f"{FILE}@8", "start_s": 9.0, "seconds": 2.0, "source_start_s": 8.0}]}
    says = lambda note, **more: {s: {"note": note, "menu_or_map": True, **more} for s in (8.0, 9.0)}
    cases = {"map": (says(MAP_LINE), True, None), "menu": (says(MENU_LINE), True, None), "loading": (says(MAP_LINE, loading_or_black=True), True, None),
             "plain": (says(MAP_LINE), False, None), "posted": (says(MAP_LINE), True, checktest.lock(8.5, 9.0))}
    got = {}
    for name, (answers, as_map, used) in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            root = map_world(tmp)
            if used:
                (root / "shorts" / "_used_footage.json").write_text(json.dumps(used), encoding="utf-8")
            approved = make_short.approvals_of(map_script(**({"map": True} if as_map else {})), root)[0]
            got[name] = make_short.gameplay_checks(
                copy.deepcopy(run_log), [FILE], Path(tmp) / "short.mp4", root, root / "shorts", "me", library_dir=root / "library",
                bank_file=root / "bank" / "content_bank.json", log=lambda *a: None, approved=approved,
                checker=lambda game: shorttest.GameChecker(answers), hear=lambda p: {"early": [], "later": []})
    stop = {k: " ".join(g[0]) for k, g in got.items()}
    flags = " ".join(got["map"][1])
    text = make_short.approvals_text(make_short.approvals_of(map_script(map=True))[0])
    return (stop["map"] == "" and "the safety question saw menu or map" in flags and "menu or map" in stop["menu"]
            and "loading or black screen" in stop["loading"] and "menu or map" in stop["plain"] and "not clean" in stop["plain"]
            and "posted or rejected" in stop["posted"] and "(" + make_short.APPROVED_MAP + ")" in text and WHY_MAP in text
            and make_short.APPROVED_ONLY not in text), (stop, flags, text)


# --- Step 4: the opening report ---

def report_of(got):
    """The opening report's lines in a --check's output."""
    lines = got["text"].splitlines()
    at = next((i for i, x in enumerate(lines) if "Opening report" in x), None)
    if at is None:
        return []
    end = next((i for i in range(at + 1, len(lines)) if not lines[i].startswith("    ")), len(lines))
    return [x.strip() for x in lines[at + 1:end]]


@check
def the_opening_report_says_what_the_first_seconds_are():
    """--check on a script with a payoff at 16 s and a banner: the report has the flash's file and second and the index's label
    there (on_foot, 2 stars), the banner's words at 0.0 s, the first word said and when; without a payoff, banner or label it says
    line 1's own shot, no words on screen (a warning) and where the caption comes; a line 1 that starts on 2 s of game audio
    says the first word comes after it (a warning), and its caption is on screen at 0.0 s"""
    rest = [[shot(2), shot(4)], [shot(6)], [shot(13), shot(16, payoff=True), shot(25)]]
    banner = {"top_banner": {"text": "I tested this", "until_s": 5}}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp, segments=[{"activity": "driving", "start_s": 0.0, "end_s": 12.0},
                                         {"activity": "on_foot", "start_s": 12.0, "end_s": 30.0, "max_stars": 2}])
        paid = game_check(root, game_script([shot(1)], *rest, length_s=[18, 60], open_on="payoff", **banner))   # Dec 19
        bare = game_check(root, game_script([shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13)], length_s=[18, 60]))
        sound = game_check(root, game_script([heard(3, 2.0, caption="listen"), shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13)]))
    a, b, c = map(report_of, (paid, bare, sound))
    has = lambda report, *words: any(all(w in x for w in words) for x in report)
    return (paid["ready"] is True and has(a, "0.0-1.5 s:", f"{REC}.webm at 0:16.0-0:17.5", "the index says: on_foot, 2 stars")
            and has(a, "Words on screen at 0.0 s: the top banner 'I tested this'") and has(a, "First spoken word: 'These' at about 0.03-0.11 s")
            and not has(a, "WARNING: no words") and has(b, f"{REC}.webm at 0:01.0-0:02.5", "driving")
            and has(b, "Words on screen at 0.0 s: none", "0.11 s") and has(b, "WARNING: no words on screen in the first frame")
            and bare["ready"] is True and has(c, "at 0:03.0-0:04.5") and has(c, "the game-audio shot's caption 'listen'")
            and has(c, "2.03-2.11 s, after 2 s of game audio") and has(c, "WARNING: nobody speaks in the first 0.3 s")
            and sound["ready"] is True), (paid["last"], a, b, c, sound["last"])


@check
def the_report_measures_the_movement_and_stops_nothing():
    """the movement is meme_short's own measure of those seconds: a still recording reads under rule 2's floor, with a warning, a
    moving one far over it, and each number is the busiest 0.2 s of meme_short.start_series there; a file with no sound can't be
    measured and the report says so; none of these changes READY"""
    import meme_short
    got, want = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        sources = {"still": "color=c=0x406050:s=640x360:r=30:d=30", "moving": "testsrc2=s=640x360:r=30:d=30", "mute": "testsrc2=s=640x360:r=30:d=30"}
        for name, source in sources.items():
            (root / FILE).unlink()
            sound = [] if name == "mute" else ["-f", "lavfi", "-i", "sine=f=300:d=30"]
            explainer.ffmpeg(["-f", "lavfi", "-i", source, *sound, "-c:v", "libx264", "-preset", "ultrafast", "-f", "matroska", root / FILE])
            explainer.probe.cache_clear()
            got[name] = game_check(root, game_script([shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13)], length_s=[18, 60]))
            if name != "mute":
                series_ = meme_short.start_series(root / FILE, 1.0, 1.5)[0]
                want[name] = max((x + y) / 2 for x, y in zip(series_, series_[1:]))
    lines = {k: [x for x in report_of(g) if "ovement" in x or "moves" in x] for k, g in got.items()}
    explainer.probe.cache_clear()
    return (all(g["ready"] is True for g in got.values()) and f"changes {want['still']:.2f} of 255" in lines["still"][0]
            and f"changes {want['moving']:.2f} of 255" in lines["moving"][0] and want["moving"] > 1.5 and want["still"] < 0.1
            and any("WARNING: the opening hardly moves" in x for x in lines["still"]) and len(lines["moving"]) == 1
            and lines["mute"] and "not measured" in lines["mute"][0]), (want, lines, {k: g["last"] for k, g in got.items()})


@check
def the_report_is_there_for_any_script_that_asks():
    """a script that uses nothing new prints no report (nor reads any footage: checktest's traps); with --opening it does, and its
    other lines are word for word the same; make_short.py's command line has the flag"""
    script = game_script([shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13)])
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        bare, asked = game_check(root, script), game_check(root, script, opening=True)
        strict = checktest.run_check(root, script)
    said = subprocess.run([sys.executable, str(HERE / "make_short.py"), "--help", "--check"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout
    report = report_of(asked)
    left = [x for x in asked["text"].splitlines() if "Opening report" not in x and x.strip() not in report]
    return (report and not report_of(bare) and left == bare["text"].splitlines() and "ffmpeg reading" not in bare["seen"]
            and "ffmpeg reading" in asked["seen"] and strict["text"] == bare["text"] and "--opening" in said), (
        report, bare["seen"], left[:3], strict["last"])


# --- The review of PR 69 (Dec 17): Gemini's findings, each a check that failed on the code of Dec 16 ---

PACING = {"length_s": 24.0, "length_ok": True, "target_s": [18, 60], "warnings": [], "target_per_10_s": [4, 6],
          "longest_gap_at_s": [0.0, 2.0], "changes": 10, "per_10_s": 4.2, "longest_gap_s": 2.0, "max_gap_s": 3.0, "words": 64}
REST = [[shot(2), shot(4)], [shot(6)], [shot(13)]]


@contextlib.contextmanager
def stand_in_render(made=None):
    """explainer.render swapped for one that writes what make_short reads after a real one: log.json with planned_log's shots
    (where a render would put them, at 4 words a second) and a pacing report, through make_short's amend_log, and a short.mp4
    that isn't a video. made gets each resolved script it was given."""
    real = explainer.render

    def render(script_path, root, out_root, run_dir=None, amend_log=None):
        resolved = json.loads(Path(script_path).read_text(encoding="utf-8"))
        if made is not None:
            made.append(resolved)
        planned = make_short.planned_log(resolved, root, 4.0)
        log = {"pacing": dict(PACING), "warnings": [], "word_times": [], "visuals": planned["visuals"]}
        log = amend_log(log) if amend_log else log
        (Path(run_dir) / "short.mp4").write_bytes(b"not a real video")
        (Path(run_dir) / "log.json").write_text(json.dumps(log), encoding="utf-8")
    explainer.render = render
    try:
        yield
    finally:
        explainer.render = real


def game_render(root, script, hear=lambda p: {"early": [], "later": [], "words": 0, "heard": []}, **more):
    """make_short's render of a script in a made-up C:\\AI\\gta, with stand_in_render, a safety question that sees nothing and
    hear for Whisper: {"ready", "error", "text", "out", "safety"}."""
    path = root.parent / "script.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    lines, out, ready, error = [], None, False, None
    with stand_in_render():
        try:
            out, ready = make_short.make_short(path, shorts_dir=root / "shorts", root=root, today=checktest.TODAY, tags={},
                                               log=lines.append, library_dir=root / "library", hear=hear,
                                               bank_file=root / "bank" / "content_bank.json",
                                               checker=lambda game: shorttest.GameChecker(), **more)
        except make_short.ShortError as e:
            error = str(e)
    safety_txt = (out / "safety.txt").read_text(encoding="utf-8") if out and (out / "safety.txt").is_file() else ""
    return {"ready": ready, "error": error, "text": "\n".join(lines), "out": out, "safety": safety_txt}


def listen_lines(text):
    return [x.strip() for x in text.splitlines() if "LISTEN" in x]


@check
def check_flags_every_game_audio_shot_and_a_flash_with_sound_listen_to_it():
    """#1: --check prints a FLAG for each game-audio shot (two here) and for a payoff flash that plays its sound, each saying
    "listen to it" and that --check heard nothing (it runs no Whisper); a script with neither gets no such line"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        two = game_check(root, game_script([shot(1), heard(5, 2.0)], [heard(9, 1.5), shot(6)], *REST[1:]))
        flash = game_check(root, game_script([shot(1)], *REST[:2], [shot(13), shot(16, payoff=True, sound=True), shot(25)],
                                             open_on="payoff"))           # Dec 19: the flash only when asked
        none = game_check(root, game_script([shot(1)], *REST))
    a, b, c = (listen_lines(g["text"]) for g in (two, flash, none))
    return (len(a) == 2 and all(x.startswith("FLAG: LISTEN") and "listen to it" in x and "no Whisper" in x for x in a)
            and "line 1" in a[0] and "0:05.0-0:07.0" in a[0] and "line 2" in a[1]
            and len(b) == 1 and "opening flash" in b[0] and "listen to it" in b[0] and not c and two["ready"] is True), (a, b, c, two["last"])


@check
def the_render_says_what_whisper_heard_in_each_game_audio_shot():
    """#1: after a render, a FLAG for each game-audio shot says how many words Whisper heard inside its seconds of the Short and
    which; none heard says it is not the same as clean; no speech-to-text (hear gives None, or an answer without word times)
    says nothing was checked there; every one says "listen to it"; the payoff flash's says the voice speaks over it"""
    run_log = {"payoff_first": {"used": True}, "visuals": [
        {"line": 1, "source": f"{FILE}@16", "start_s": 0.0, "seconds": 2.0, "source_start_s": 16.0, "sound": True},
        {"line": 1, "source": f"{FILE}@1", "start_s": 2.0, "seconds": 2.0, "source_start_s": 1.0},
        {"line": 1, "source": f"{FILE}@5", "start_s": 4.0, "seconds": 2.0, "source_start_s": 5.0, "audio": "game"},
        {"line": 2, "source": f"{FILE}@9", "start_s": 6.0, "seconds": 1.5, "source_start_s": 9.0, "audio": "game"},
        {"line": 2, "source": f"{FILE}@3", "start_s": 7.5, "seconds": 3.0, "source_start_s": 3.0}]}
    words = [(1.0, 1.3, "watch"), (4.2, 4.5, "hey"), (4.6, 5.0, "you"), (8.0, 8.3, "then")]
    answers = {"words": {"early": [], "later": [], "words": 4, "heard": words}, "silent": {"early": [], "later": [], "words": 0, "heard": []},
               "old": {"early": [], "later": []}, "none": None}
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        for name, answer in answers.items():
            got[name] = make_short.gameplay_checks(
                copy.deepcopy(run_log), [FILE], Path(tmp) / "short.mp4", root, root / "shorts", "me", library_dir=root / "library",
                bank_file=root / "bank" / "content_bank.json", log=lambda *a: None, checker=lambda game: shorttest.GameChecker(),
                hear=lambda p, answer=answer: answer)
    flags = {k: [f for f in g[1] if f.startswith("LISTEN")] for k, g in got.items()}
    w = flags["words"]
    return (all(len(f) == 3 and all("listen to it" in x for x in f) for f in flags.values())
            and "2 words" in w[1] and "'hey you'" in w[1] and "no words" in w[2] and "not the same as clean" in w[2]
            and all("opening flash" in f[0] and "speaks over it" in f[0] for f in flags.values())
            and all("no words" in f[1] and "not the same as clean" in f[1] for f in (flags["silent"],))
            and all("not checked" in x for k in ("old", "none") for x in flags[k][1:])
            and not any(g[0] for g in got.values())), flags


@check
def a_render_keeps_the_game_audio_warnings_and_the_listen_flags_in_safety_txt():
    """#1: a render (explainer.render a stand-in) of a script with a faint game-audio shot of 4 s: safety.txt and the printed
    lines keep game_audio_checks' warnings (faint, nothing changes for 4 s) as flags, beside the LISTEN flag with Whisper's count"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        faint = root / "input" / "faint.mkv"
        explainer.ffmpeg(["-i", root / FILE, "-af", "volume=-30dB", "-c:v", "copy", "-c:a", "pcm_s16le", faint])   # -53 dB: faint
        explainer.probe.cache_clear()
        beat = {**heard(3, 4.0), "file": "input/faint.mkv"}
        got = game_render(root, game_script([shot(1), beat], *REST))
    lines = got["safety"].splitlines()
    return (got["error"] is None and any(x.startswith("FLAG: LISTEN") and "no words" in x for x in lines)
            and any(x.startswith("FLAG: GAME AUDIO") and "faint" in x for x in lines)
            and any(x.startswith("FLAG: GAME AUDIO") and "nothing changes on screen for 4 s" in x for x in lines)
            and "FLAG: GAME AUDIO" in got["text"]), (got["error"], lines, got["text"][-600:])


@check
def a_subtitle_look_that_cant_read_its_frames_stops_the_shot():
    """#2: subtitle_crop raises SubtitleError when ffmpeg fails (no such file, a file with no picture) or gives fewer than 2 looks
    (seconds past the end), never "no subtitles"; game_audio_checks turns that into a reason the shot is stopped; a crop of
    the whole frame is still never looked into"""
    full = (437, 0, 405, 720)
    errors = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sound_only = tmp / "sound.mkv"
        explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=500:d=10", "-c:a", "pcm_s16le", sound_only])
        for name, (path, at) in {"missing": ("no such file", 9.0), "no picture": (sound_only, 2.0), "past the end": (recording(), 29.9)}.items():
            try:
                errors[name] = f"it went on: {subtitle_crop.cut_by(path, at, 2.0, full, (1280, 720))}"
            except subtitle_crop.SubtitleError as e:
                errors[name] = f"SubtitleError: {e}"
        whole = subtitle_crop.cut_by("no such file", 9.0, 2.0, (0, 0, 1280, 720), (1280, 720))
        run_log = {"visuals": [{"line": 2, "source": str(sound_only), "start_s": 4.0, "seconds": 2.0, "source_start_s": 2.0,
                                "audio": "game", "crop": list(full), "size": [1280, 720], "marks": 0}]}
        problems = make_short.game_audio_checks(run_log, tmp)[0]
    return (all(e.startswith("SubtitleError") for e in errors.values()) and whole is None and len(problems) == 1
            and "subtitle check could not run" in problems[0] and "line 2" in problems[0]), (errors, whole, problems)


@check
def a_crop_that_cuts_the_subtitles_from_above_or_below_is_found():
    """#2: cut_by looks at the rows as well: a crop of the whole width that stops above the subtitle, or starts below its top,
    cuts it; one that keeps its rows (and the frame's whole height) doesn't; game_audio_checks says it is the height"""
    path = recording()
    crops = {"above": (0, 0, 1280, 560), "inside": (0, 0, 1280, 615), "below": (0, 640, 1280, 80), "rows kept": (0, 200, 1280, 520),
             "whole": (0, 0, 1280, 720)}
    got = {k: subtitle_crop.cut_by(path, 9.0, 2.0, c, (1280, 720)) for k, c in crops.items()}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        run_log = {"visuals": [{"line": 2, "source": FILE, "start_s": 4.0, "seconds": 2.0, "source_start_s": 9.0, "audio": "game",
                                "crop": list(crops["above"]), "size": [1280, 720], "marks": 0}]}
        problems = make_short.game_audio_checks(run_log, root)[0]
    return (all(got[k] is not None for k in ("above", "inside", "below")) and got["rows kept"] is None and got["whole"] is None
            and len(problems) == 1 and "height" in problems[0]), (got, problems)


@check
def a_game_audio_shot_that_follows_an_estimated_shot_is_refused():
    """#4: a game-audio shot with "follows": true after a shot whose length is only estimated (it runs on from wherever that one
    stops) is NOT READY in --check and stopped before a render, with the reason; one that follows another game-audio shot (its
    seconds are fixed), and the closing shot the tool adds after a game-audio payoff, still pass"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        bad = game_script([shot(1), heard(2, 2.0, follows=True)], *REST)
        refused = game_check(root, bad)
        fine = game_check(root, game_script([shot(1), heard(5, 2.0), heard(7, 1.5, follows=True)], *REST))
        closing = game_check(root, game_script([shot(1)], *REST[:2], [shot(13), shot(10), heard(16, 2.0, payoff=True)],
                                               open_on="payoff"))         # Dec 19: the closing shot comes with the flash
        rendered = game_render(root, bad)
    return (refused["ready"] is False and "follows" in refused["last"] and "estimated" in refused["last"]
            and fine["ready"] is True and closing["ready"] is True
            and rendered["error"] is not None and "follows" in rendered["error"]), (refused["last"], fine["last"], closing["last"], rendered["error"])


@check
def a_game_audio_shot_that_cant_be_used_leaves_no_folder():
    """#5: a render whose game-audio shot is silent stops before make_short makes or writes the Short's folder: shorts holds
    what it held before"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        before = sorted(p.name for p in (root / "shorts").iterdir())
        got = game_render(root, game_script([shot(1), heard(24)], *REST))
        after = sorted(p.name for p in (root / "shorts").iterdir())
    return (got["error"] is not None and "with no sound" in got["error"] and before == after), (got["error"], before, after)


def onset_voice(lines, rate=24000):
    """fake_voice with what Kokoro's sentences have round their words: 0.05 s of sound before the first word starts and
    0.06 s after the last one ends (both counted in no word's time), GAP_S of zeros between sentences."""
    audio, words, starts, at = [], [], [], 0
    for line in lines:
        if audio:
            audio.append(np.zeros(int(explainer.GAP_S * rate), np.float32))
            at += len(audio[-1])
        audio.append(np.full(int(0.05 * rate), 0.2, np.float32))
        at += len(audio[-1])
        starts.append(at / rate if starts else 0.0)
        for token in explainer.spoken_tokens(line["say"]):
            words.append({"text": token, "start": at / rate, "end": at / rate + 0.25, "sentence": len(starts)})
            audio.append(np.full(int(0.25 * rate), 0.5, np.float32))
            at += len(audio[-1])
        audio.append(np.full(int(0.06 * rate), 0.1, np.float32))
        at += len(audio[-1])
    return np.concatenate(audio), rate, words, starts


@check
def the_voice_is_silent_over_every_game_frame_round_kokoros_own_sound():
    """#3: with a voice whose sentences have sound before their first word and after their last (as Kokoro's do), every sample
    under every game-audio shot (after a line's words, before them, at the very start and at the very end) is 0, the cuts
    stand on whole frames (the starts of the lines a game-audio shot stands before), and not one sample of the voice is lost
    or moved inside another"""
    with tempfile.TemporaryDirectory() as tmp:
        script = loaded(game_script([heard(20, 1.0), shot(1), heard(5, 2.0)], [heard(3, 1.0), shot(6)], [shot(2), heard(12, 1.5)],
                                    [shot(4), heard(16, 3.0)]), game_world(tmp))
    raw, rate, words, starts = onset_voice(script["lines"])
    audio, words, starts = explainer.make_room(raw, rate, words, starts, script["lines"])
    slots = explainer.plan_slots(script["lines"], starts, round(len(audio) / rate * explainer.FPS), script["loop_ending"])
    up = [(s["start"], s["end"]) for s in slots if explainer.is_game_audio(s["visual"])]
    loud = [(a, b, float(np.abs(audio[a * 800:b * 800]).max())) for a, b in up if audio[a * 800:b * 800].any()]
    whole = all(abs(starts[n] * explainer.FPS - round(starts[n] * explainer.FPS)) < 1e-6 for n in (0, 1, 3))
    kept = np.array_equal(audio[audio != 0], raw[raw != 0])
    return (len(up) == 5 and not loud and whole and kept and len(audio) % 800 == 0
            and [round((b - a) / 30, 3) for a, b in up] == [1.0, 2.0, 1.0, 1.5, 3.0]), (up, loud, starts, kept)


@check
def one_loud_crash_cant_turn_the_narrator_down():
    """#10: game_shot_volume is 1.5 at most (the series and explainer.py refuse 1.6; music_volume keeps its 2); a game-audio shot
    with a crash in it (30 ms near full scale in a quiet recording) is peak-limited before the mix: its track peaks under
    GAME_SHOT_PEAK_DB, and 0.1 s or more from the crash it is the recording times the gain game_shots_bed reports, untouched;
    the narrator in the finished mix is as loud as beside a shot with no crash (a guard: the mix's own limiter kept that on
    Dec 16 too)"""
    vol = (series.setting_problem("game_shot_volume", 1.6), series.setting_problem("game_shot_volume", 1.5),
           series.setting_problem("music_volume", 2.0))
    tracks, mixes, pieces = {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        tmp = Path(tmp)
        try:
            loaded(game_script([shot(1), heard(5, 2.0)], *REST, game_shot_volume=1.6), root)
            refused = "it went on"
        except (explainer.ScriptError, make_short.ShortError) as e:      # the series' own check says it first
            refused = str(e)
        for name, crash in (("crash", "+if(between(t\\,5.90\\,5.93)\\,0.98*sin(2*PI*1000*t)\\,0)"), ("calm", "")):
            explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=10", "-f", "lavfi", "-i",
                              f"aevalsrc=0.003*sin(2*PI*300*t){crash}:s=48000:d=10", "-c:v", "libx264", "-preset", "ultrafast",
                              "-c:a", "pcm_s16le", "-shortest", root / "input" / f"{name}.mkv"])
        explainer.probe.cache_clear()
        for name in ("crash", "calm"):
            script = loaded(game_script([shot(1), {**heard(5, 2.0), "file": f"input/{name}.mkv"}], *REST), root)
            slots, audio, rate, _ = timeline(script)
            spans = explainer.game_spans(slots)
            for a, b, _ in spans:
                audio[round(a * rate):round(b * rate)] = 0
            voice = (0.3 * np.sign(audio) * np.sin(np.arange(len(audio)) * 0.3)).astype(np.float32)
            explainer.save_wav(tmp / f"v_{name}.wav", voice, rate)
            explainer.normalise_voice(tmp / f"v_{name}.wav", tmp / f"vn_{name}.wav")
            n = len(explainer.read_wav(tmp / f"vn_{name}.wav"))
            tracks[name], pieces[name] = explainer.game_shots_bed(slots, n, 1.5, tmp)
            path, _ = explainer.mix_audio(tmp / f"vn_{name}.wav", None, 1.0, [], tmp, shot_slots=slots, shot_volume=1.5)
            mixes[name] = explainer.read_wav(path).copy()
        game = next(s for s in slots if explainer.is_game_audio(s["visual"]))
        raw = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{game['start_s']:.3f}", "-t", "2", "-i",
                                            str(root / "input" / "crash.mkv"), "-vn", "-af", "aresample=48000:first_pts=0",
                                            "-ac", "2", "-f", "f32le", "-"], capture_output=True).stdout, np.float32).reshape(-1, 2)
    a, b = (round(x * 48000) for x in spans[0][:2])
    peak = float(np.abs(tracks["crash"]).max())
    want = raw * 10 ** (pieces["crash"][0]["gain_db"] / 20)
    away = [(0.1, 0.8), (1.03, 1.9)]                              # the crash is 0.90-0.93 s into the shot
    untouched = all(np.allclose(tracks["crash"][a + round(x * 48000):a + round(y * 48000)], want[round(x * 48000):round(y * 48000)],
                                atol=2e-4) for x, y in away)
    level = lambda x: float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-12))
    narrator = {k: level(m[b + 48000:b + 5 * 48000]) for k, m in mixes.items()}
    return (vol[0] is not None and vol[1] is None and vol[2] is None and "game_shot_volume" in refused
            and getattr(series, "MAX_GAME_SHOT_VOLUME", None) == getattr(explainer, "MAX_GAME_SHOT_VOLUME", None) == 1.5
            and peak <= 10 ** (getattr(explainer, "GAME_SHOT_PEAK_DB", -99) / 20) + 1e-4 and untouched
            and abs(narrator["crash"] - narrator["calm"]) < 0.3), (vol, refused, peak, untouched, narrator, pieces)


@check
def check_finds_what_reaches_under_the_top_banner():
    """#9: --check runs the render's own top_banner_problems on the planned shots: a label at the top of line 1's first shot while
    the banner is up is NOT READY with the render's words; the same script with the label at the bottom, or without a banner,
    passes"""
    banner = {"top_banner": {"text": "I TESTED THIS", "until_s": 5}}
    top = lambda pos: [shot(1, label={"text": "LOOK HERE", "pos": pos}), shot(3)]
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        clash = game_check(root, game_script(top("top"), *REST, **banner))
        low = game_check(root, game_script(top("bottom"), *REST, **banner))
        bare = game_check(root, game_script(top("top"), *REST))
    return (clash["ready"] is False and "top_banner:" in clash["last"] and "LOOK HERE" in clash["last"]
            and low["ready"] is True and bare["ready"] is True), (clash["last"], low["last"], bare["last"])


@check
def a_last_game_audio_payoff_shorter_than_the_flash_is_refused():
    """#7: a game-audio payoff that ends the script is followed by the closing shot the tool adds, which runs on from it; under the
    flash's seconds (2.0 s here) it would start inside them, so 1.0 s is a problem before the render; 2.0 s, and 1.0 s that isn't
    the last shot, aren't"""
    end = lambda *beats: game_script([shot(1)], *REST[:2], [shot(13), *beats], open_on="payoff")     # Dec 19
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        got = {k: make_short.check_script(s, facts_file.load_facts(), {}, root=root)["problems"] for k, s in {
            "short": end(heard(16, 1.0, payoff=True)), "long": end(heard(16, 2.0, payoff=True)),
            "not last": end(heard(16, 1.0, payoff=True), shot(25))}.items()}
    return (len(got["short"]) == 1 and "payoff_flash_s" in got["short"][0] and "2 s" in got["short"][0]
            and got["long"] == [] and not [p for p in got["not last"] if "payoff_flash_s" in p]), got


@check
def mini_maps_and_the_weapon_wheel_are_no_map_and_every_sheet_counts():
    """#8: "mini-map" and "mini map" don't read as a map, nor anything that names the weapon wheel; inside a map approval a sheet of
    another label whose line names a menu stops the seconds it covers, while one whose line names none doesn't"""
    lines = ("Player drives with mini-map visible in corner.", "Player checks the mini map while driving.",
             "Weapon wheel open over the map.", "Player selects pistol on weapon wheel with map behind.")
    sheets = lambda line: (sheet(3.0, line, "on_foot"), sheet(6.0, MAP_LINE), sheet(12.0, MAP_LINE))
    got = {}
    for name, line in (("menu", "Player opens the pause menu."), ("walk", "Player walks to the car.")):
        with tempfile.TemporaryDirectory() as tmp:
            got[name] = game_check(map_world(tmp, sheets=sheets(line)), map_script(7.0, map=True))
    return (not any(map(make_short.reads_as_map, lines)) and make_short.reads_as_map(MAP_LINE)
            and got["menu"]["ready"] is False and "pause menu" in got["menu"]["last"] and got["walk"]["ready"] is True), (
        [x for x in lines if make_short.reads_as_map(x)], got["menu"]["last"], got["walk"]["last"])


@check
def a_caption_with_nothing_to_draw_is_a_script_error():
    """#6: a game-audio shot's caption of emoji alone (or other signs the caption font can't draw) is a ScriptError that says so,
    not a crash or boxes on screen; one with words and an emoji is refused the same way, and plain words pass"""
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        for name, caption in (("emoji", "\U0001F525\U0001F525"), ("mixed", "WOW \U0001F525"), ("plain", "WOW")):
            try:
                loaded(game_script([shot(1), heard(5, 2.0, caption=caption)], *REST), root)
                got[name] = "nothing"
            except explainer.ScriptError as e:
                got[name] = f"ScriptError: {e}"
            except Exception as e:
                got[name] = f"{type(e).__name__}: {e}"
    return (got["emoji"].startswith("ScriptError") and "draw" in got["emoji"] and got["mixed"].startswith("ScriptError")
            and got["plain"] == "nothing"), got


@check
def a_cutscene_outside_a_map_approval_still_stops_the_shot():
    """#12: under an approval with "map": true over 6-18 s, a shot of 17-19 s whose last second the index calls a cutscene is NOT
    READY for the cutscene; inside the approval a cutscene is let through, as any approval lets it"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp, segments=[("on_foot", 0.0, 6.0), {"activity": "menu_map", "start_s": 6.0, "end_s": 18.0},
                                         {"activity": "cutscene", "start_s": 18.0, "end_s": 21.0}, ("on_foot", 21.0, 30.0)],
                          sheets=[sheet(6.0, MAP_LINE), sheet(12.0, MAP_LINE)])
        outside = game_check(root, map_script(17.0, map=True))
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp, segments=[("on_foot", 0.0, 6.0), {"activity": "menu_map", "start_s": 6.0, "end_s": 12.0},
                                         {"activity": "cutscene", "start_s": 12.0, "end_s": 18.0}, ("on_foot", 18.0, 30.0)],
                          sheets=[sheet(6.0, MAP_LINE)])
        inside = game_check(root, map_script(13.0, map=True))
    return (outside["ready"] is False and "cutscene" in outside["last"] and inside["ready"] is True), (outside["last"], inside["last"])


@check
def log_json_on_disk_says_what_the_owner_approved():
    """#12: a render's log.json, as written in the Short's folder, has the approvals: file, seconds, why, and the labels each lets
    through (menu_map too for "map": true)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = map_world(tmp)
        got = game_render(root, map_script(map=True))
        log = json.loads((got["out"] / "log.json").read_text(encoding="utf-8")) if got["out"] else {}
    approved = log.get("approved") or [{}]
    return (got["error"] is None and len(approved) == 1 and approved[0].get("why") == WHY_MAP
            and approved[0].get("labels") == ["cutscene", "phone", "menu_map"]
            and (approved[0].get("from_s"), approved[0].get("to_s")) == (6.0, 18.0)), (got["error"], log.get("approved"))


@check
def v4_captions_pause_over_a_game_audio_shot_too():
    """#12: engine v4's captions (caption_style "v4", what the mystery series uses) show no spoken word over a game-audio shot,
    and still show the words around it"""
    import assemble
    with tempfile.TemporaryDirectory() as tmp:
        script = loaded(game_script([shot(1), heard(5, 2.0)], [heard(9, 1.5), shot(6)], *REST[1:], caption_style="v4"), game_world(tmp))
    slots, audio, rate, words = timeline(script)
    for w in words:
        w.update(pause=False, colour=None, tag=None, key=w["text"].lower())
    spans = explainer.game_spans(slots)
    events = assemble.caption_events(words, len(audio) / rate, keys=set(), hidden=explainer.caption_gaps(slots, "v4"))

    def seconds(text):
        h, m, s = text.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    when = [tuple(seconds(x) for x in e.split(",")[1:3]) for e in events if e.startswith("Dialogue")]
    over = [w for w in when if any(w[0] < b - 0.02 and a + 0.02 < w[1] for a, b, _ in spans)]
    return (len(when) >= 16 and not over), (len(when), over[:3], spans)


@check
def check_runs_on_every_series_of_series_json():
    """#12: --check on a script of each of the five real series (story since Dec 18; series.json as it is, in a made-up C:\\AI\\gta with one track in
    music and one in music\\mystery) prints the series and its settings and comes to a verdict, never a crash"""
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        names = list(json.loads(series.SERIES_FILE.read_text(encoding="utf-8")))
        for folder in ("", *[e["music"] for e in map(series.load_series, names) if isinstance(e.get("music"), str)
                             and e["music"] != "auto" and not Path(e["music"]).suffix]):
            (root / "music" / folder).mkdir(parents=True, exist_ok=True)
            explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=200:d=60", root / "music" / folder / "track.wav"])
        for name in names:
            got[name] = game_check(root, game_script([shot(1), shot(3)], *REST, series=name))
    return (len(got) == 5 and all(g["error"] is None and f"Series: {n}" in g["text"] and ("CHECK OK" in g["last"] or "NOT READY" in g["last"])
                                  for n, g in got.items())), {n: g["error"] or g["last"] for n, g in got.items()}


@check
def mystery_music_is_a_folder_not_one_file():
    """#12 (the owner's list, item 12): the mystery series names a folder of music, not one track's file name"""
    entry = series.load_series("mystery")
    return (isinstance(entry["music"], str) and not Path(entry["music"]).suffix and entry["music"] != "auto"), entry["music"]


@check
@testkit.needs("gta")
def the_mystery_music_folder_is_there_with_tracks():
    """#12: the folder the mystery series names is in C:\\AI\\gta\\music and has audio in it (only read)"""
    folder = explainer.parse_music(series.load_series("mystery")["music"], make_short.GTA_ROOT)
    return (isinstance(folder[0], Path) and folder[0].is_dir() and folder[1] is None
            and len(explainer.music_tracks(make_short.GTA_ROOT, folder[0])) >= 1), folder


# --- Payoffs people can see (Dec 17 b, Part B): deep lock-ons, named HUD regions, line_payoff_full ---

def stars_recording(tmp):
    """A made-up 1280x720 recording: a dark gradient with a red square of 30x30 px whose top-right corner is 8 px from the
    picture's top-right corner (where GTA 6 draws its stars), and a tone."""
    path = Path(tmp) / "stars.mkv"
    explainer.ffmpeg(["-f", "lavfi", "-i", "gradients=s=1280x720:r=30:d=8:c0=0x203040:c1=0x305060:speed=0.02", "-f", "lavfi", "-i",
                      "sine=f=400:r=48000:d=8", "-filter_complex", "[0:v]drawbox=x=1242:y=8:w=30:h=30:color=red:t=fill[v]",
                      "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-g", "30",
                      "-c:a", "pcm_s16le", "-t", "8", path])
    return path


def deep_lock(root, box, **more):
    """explainer.py's reading of a one-shot lock-on on input/stars.mkv (a script of four lines; the lock-on ends line 2)."""
    beat = {"beat": "lockon", "file": "input/stars.mkv", "at": "2", "box": box, **more}
    return loaded(game_script([shot(1), shot(3)], [shot(2), beat], [shot(6)], [shot(13)]), root)["lines"][1]["visuals"][-1]


@check
def a_deep_lock_on_brings_a_region_at_the_edge_into_the_safe_area():
    """a lock-on of a region 8 px under the picture's top right: refused as before without zoom_max (it can't reach the safe
    area by 1.6x); with "zoom_max": 3 it is placed: zoomed past 1.6x and no more than 3, the box inside the safe area at its end,
    its middle at CENTRE_X across, and how many of the recording's pixels the screen shows; zoom_max over 3, or on a picture,
    is refused"""
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        (root / "input" / "stars.mkv").write_bytes(stars_recording(tmp).read_bytes())
        explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc=s=1280x720:r=1", "-frames:v", "1", root / "input" / "p.png"])
        explainer.probe.cache_clear()
        for name, box, more in (("plain", [1236, 2, 42, 42], {}), ("deep", [1236, 2, 42, 42], {"zoom_max": 3}),
                                ("over", [1236, 2, 42, 42], {"zoom_max": 3.5})):
            try:
                got[name] = deep_lock(root, box, **more)
            except explainer.ScriptError as e:
                got[name] = str(e)
        try:
            loaded(game_script([shot(1), shot(3)], [shot(2), {"beat": "lockon", "file": "input/p.png", "box": [600, 300, 80, 80],
                                                             "zoom_max": 2.5}], [shot(6)], [shot(13)]), root)
            picture = "it went on"
        except explainer.ScriptError as e:
            picture = str(e)
    deep = got["deep"] if isinstance(got["deep"], dict) else {}
    lock = deep.get("lock") or {}
    end = explainer.lock_rect(lock, lock["zoom"] + 4 * explainer.LOCK_CREEP_PER_S) if lock.get("zoom") else (0, 0, 0, 0)
    report = explainer.lock_report(deep) if deep and hasattr(explainer, "lock_report") else ""
    return (isinstance(got["plain"], str) and "safe area" in got["plain"] and lock.get("deep") is True
            and explainer.LOCK_ZOOM_MAX < lock["zoom"] <= 3.0 and explainer.SAFE_LEFT <= end[0] - explainer.LOCK_EDGE
            and end[0] + end[2] + explainer.LOCK_EDGE <= explainer.W - explainer.SAFE_RIGHT
            and explainer.SAFE_TOP <= end[1] - explainer.LOCK_EDGE and end[1] + end[3] <= explainer.SAFE_BOTTOM
            and abs(end[0] + end[2] / 2 - explainer.CENTRE_X) < 2 and "screen shows" in (report or "")
            and isinstance(got["over"], str) and "zoom_max" in got["over"] and "video" in picture), (
        got.get("plain"), lock, end, report, got.get("over"), picture)


@check
def a_deep_lock_on_shows_its_region_big_in_the_middle_and_no_black():
    """render_segment of that deep lock-on (1.5 s, the real filters and encoder): on its last frame the red square is near where
    place_deep_lock put the box, as large as the zoom makes it, and no edge of the frame is black: what lies past the picture's
    top and right is its own blurred copy"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        (root / "input" / "stars.mkv").write_bytes(stars_recording(tmp).read_bytes())
        explainer.probe.cache_clear()
        visual = deep_lock(root, [1236, 2, 42, 42], zoom_max=3)
        frames = 45
        slot = {"line": 1, "start": 0, "end": frames, "frames": frames, "visual": visual, "start_s": 2.0, "grade": False}
        explainer.assign_motions([slot], "deep")
        explainer.assign_backgrounds([slot])
        out = Path(tmp) / "seg.mp4"
        explainer.render_segment(slot, out, explainer.pick_encoder()[1])
        raw = subprocess.run(["ffmpeg", "-v", "error", "-sseof", "-0.1", "-i", str(out), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    img = np.frombuffer(raw, np.uint8).reshape(explainer.H, explainer.W, 3).astype(int)
    red = (img[..., 0] > 150) & (img[..., 1] < 80) & (img[..., 2] < 80)
    ys, xs = np.nonzero(red)
    lock = visual["lock"]
    want = explainer.lock_rect(lock, explainer.lock_zoom(lock, frames - 1, frames))
    middle = (xs.mean(), ys.mean()) if len(xs) else (0, 0)
    edges = [img[:8].mean(), img[-8:].mean(), img[:, :8].mean(), img[:, -8:].mean()]
    side = float(np.sqrt(red.sum()))
    return (len(xs) > 1000 and abs(middle[0] - (want[0] + want[2] / 2)) < 30 and abs(middle[1] - (want[1] + want[3] / 2)) < 30
            and side > 30 * lock["px_per_source_px"] * 0.8 and min(edges) > 6), (middle, want, side, lock.get("px_per_source_px"), edges)


@check
def the_hud_regions_have_the_same_names_in_both_gta_6_layouts():
    """hud_regions.json names the stars and the notification for gta6 and gta6_bigmap, the same names in both, each a box
    inside the profiles' frame; the stars hold the stars' own box of each profile (profiles\\*.json, unchanged: their bytes key
    the index's saved HUD samples)"""
    path = HERE / "hud_regions.json"
    regions = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    frame = regions.get("frame")
    stars = {n: json.loads((HERE / "profiles" / f"{n}.json").read_text(encoding="utf-8"))["stars"]["box"] for n in ("gta6", "gta6_bigmap")}
    inside = lambda b: b[0] >= 0 and b[1] >= 0 and b[0] + b[2] <= frame[0] and b[1] + b[3] <= frame[1]
    holds = lambda outer, inner: (outer[0] <= inner[0] and outer[1] <= inner[1] and outer[0] + outer[2] >= inner[0] + inner[2]
                                  and outer[1] + outer[3] >= inner[1] + inner[3])
    return (frame == [1920, 1080] and set(regions.get("gta6", {})) == set(regions.get("gta6_bigmap", {})) >= {"stars", "notification"}
            and all(inside(b) for n in ("gta6", "gta6_bigmap") for b in regions[n].values())
            and all(holds(regions[n]["stars"], stars[n]) for n in stars)), (regions, stars)


@check
def a_lock_on_names_a_hud_region_instead_of_pixels():
    """"hud": "stars" on a lock-on: make_short gives explainer.py the box of the recording's own layout (its index's profile),
    in the video's pixels (1280x720 here, from the 1920x1080 frame), and zoom_max 3 unless the beat gives its own; an unknown
    name lists the names, a hud with a box, a hud on a full shot and a recording indexed without its HUD are problems; the
    script as given is not changed; a picker's "region" ("Vice City") on another shot is left to the picker"""
    path = HERE / "hud_regions.json"
    regions = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"gta6_bigmap": {"stars": [0, 0, 0, 0]}}
    script = lambda **beat: game_script([shot(1), shot(3)], [shot(2), {"beat": "lockon", "file": FILE, "at": "5", **beat}], [shot(6)], [shot(13)])
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        check = lambda s, where=root: make_short.check_script(s, facts_file.load_facts(), {}, root=where)
        given = script(hud="stars")
        kept = copy.deepcopy(given)
        good = check(given)
        mine = check(script(hud="notification", zoom_max=2.2))
        bad = {"unknown": check(script(hud="minimapp")), "both": check(script(hud="stars", box=[1, 1, 20, 20])),
               "full": check(game_script([shot(1), shot(3)], [shot(2), shot(5, hud="stars")], [shot(6)], [shot(13)]))}
        picker = make_short.resolve_regions(game_script([shot(1), {"beat": "full", "query": "city skyline", "region": "Vice City"}]), root)
        nohud = game_world(Path(tmp) / "nohud")
        index = nohud / "library" / REC / "index.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        data["profile"]["name"] = "gta6_nohud"
        index.write_text(json.dumps(data), encoding="utf-8")
        bad["nohud"] = check(script(hud="stars"), nohud)
    beat = good["resolved"]["lines"][1]["beats"][-1]
    want = [round(v * k) for v, k in zip(regions["gta6_bigmap"]["stars"], (1280 / 1920, 720 / 1080, 1280 / 1920, 720 / 1080))]
    words = {"unknown": "notification", "both": "box", "full": "lockon", "nohud": "gta6_nohud"}
    return (good["problems"] == [] and beat.get("box") == want and beat.get("zoom_max") == 3.0 and "hud" not in beat
            and picker[1] == [] and picker[0]["lines"][0]["beats"][1]["region"] == "Vice City"
            and mine["resolved"]["lines"][1]["beats"][-1].get("zoom_max") == 2.2 and given == kept
            and all(any(words[k] in p for p in g["problems"]) for k, g in bad.items())), (
        good["problems"], beat, want, {k: g["problems"] for k, g in bad.items()})


@check
def line_payoff_full_stops_a_line_that_ends_on_a_card():
    """series.json's tests and cars have line_payoff_full on, mystery and npc off. On, --check stops a script whose line 2 ends on
    a 4:5 card, naming the line; a line that ends on a full-screen shot or a lock-on passes; off (npc), the card passes"""
    entries = {n: series.load_series(n) for n in ("tests", "cars", "mystery", "npc")}
    card = {"beat": "card", "file": FILE, "at": "5", "card_aspect": "4:5"}
    lock = {"beat": "lockon", "file": FILE, "at": "5", "box": [1100, 20, 120, 60], "zoom_max": 3}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        explainer.ffmpeg(["-f", "lavfi", "-i", "sine=f=200:d=60", root / "music" / "track.wav"])
        run = lambda name, last: game_check(root, game_script([shot(1), shot(3)], [shot(2), last], [shot(6)], [shot(13)], series=name))
        got = {"card": run("tests", card), "full": run("tests", shot(5)), "lock": run("tests", lock), "npc": run("npc", card)}
    stopped = lambda g: "line_payoff_full" in (g["error"] or g["last"]) and "line 2" in (g["error"] or g["last"])
    return ([entries[n].get("line_payoff_full") for n in ("tests", "cars", "mystery", "npc")] == [True, True, False, False]
            and got["card"]["ready"] is False and stopped(got["card"])
            and all(got[k]["error"] is None and not stopped(got[k]) for k in ("full", "lock", "npc"))), (
        {k: g["error"] or g["last"] for k, g in got.items()})


@check
def check_says_how_sharp_a_deep_lock_on_is():
    """--check prints a line for each deep lock-on: its zoom and how many of the recording's pixels the screen shows at its end"""
    lock = {"beat": "lockon", "file": FILE, "at": "5", "box": [1100, 20, 120, 60], "zoom_max": 3}
    with tempfile.TemporaryDirectory() as tmp:
        got = game_check(game_world(tmp), game_script([shot(1), shot(3)], [shot(2), lock], [shot(6)], [shot(13)]))
    lines = [x for x in got["text"].splitlines() if "Lock-on" in x]
    return (len(lines) == 1 and "screen shows" in lines[0] and "px of the recording" in lines[0]), (lines, got["last"])


@check
def an_approval_lets_the_banks_cutscene_through_as_it_lets_the_safety_questions():
    """Dec 17 (found drafting Part 4): the bank's never-shown list keeps the safety question's answers; one whose reasons are
    only the answers an approval lets through (cutscene, phone) is a flag for a shot wholly inside seconds the owner approved,
    as the safety question's own answer there is (Dec 1 b). It still blocks with no approval, with one that covers part of
    the shot, and for any other reason (a body and blood, a menu, a loading screen)"""
    def run(why, spans):
        with tempfile.TemporaryDirectory() as tmp:
            root = game_world(tmp)
            (root / "bank" / "content_bank.json").write_text(json.dumps({"moments": [], "never_used": [
                {"id": "1211-161242-0005", "video": REC, "start_s": 5.0, "end_s": 9.0, "why": why}]}), encoding="utf-8")
            script = game_script([shot(1), shot(3)], [shot(6, 2.0), shot(21)], [shot(23)], [shot(25)])
            if spans:
                script["approved"] = [{"file": FILE, "from_s": a, "to_s": b, "why": "I watched it: Lucia talks to a stranger"}
                                      for a, b in spans]
            return game_check(root, script)
    got = {"none": run(["cutscene"], ()), "approved": run(["cutscene"], ((4.0, 10.0),)), "phone": run(["phone on screen"], ((4.0, 10.0),)),
           "part": run(["cutscene"], ((7.0, 10.0),)), "body": run(["a body at 0:06 and blood at 0:07"], ((4.0, 10.0),)),
           "menu": run(["menu or map"], ((4.0, 10.0),)), "both": run(["cutscene", "loading or black screen"], ((4.0, 10.0),))}
    blocked = lambda g: g["ready"] is False and "the bank never shows 1211-161242-0005" in g["last"]
    return (blocked(got["none"]) and got["approved"]["ready"] is True and "the bank never shows" in got["approved"]["text"]
            and "FLAG: APPROVED" in got["approved"]["text"] and got["phone"]["ready"] is True
            and all(blocked(got[k]) for k in ("part", "body", "menu", "both"))), {k: g["last"] for k, g in got.items()}


@check
def a_payoff_that_hides_its_subtitles_hides_them_in_its_flash_and_closing_shot():
    """Dec 18 (found in Short 4's preview): the opening flash is made from the payoff shot, and the closing shot the tool adds
    runs on from it; when the payoff shot has "hide_subtitles", both have it too (the flash showed the game's swearing at 0:01)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        script = game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13), shot(16, hide_subtitles=True, payoff=True)],
                             open_on="payoff")                 # Dec 19: the flash only when asked
        resolved = make_short.check_script(script, facts_file.load_facts(), {}, root=root)["resolved"]
    beats = lambda line: line.get("beats") or line.get("visuals") or []
    flash, closing = beats(resolved["lines"][0])[0], beats(resolved["lines"][-1])[-1]
    return (flash.get("seconds") is not None and flash.get("hide_subtitles") is True and closing.get("follows") is True
            and closing.get("hide_subtitles") is True), (flash, closing)


# --- Dec 18 (build day, Part 2): one story (A), the opening's card and light (B), hiding the game's subtitles (C) ---

REC2 = "Grand Theft Auto VI_20261211170000"
FILE2 = f"input/{REC2}.webm"


def second_recording(root):
    """Another of the owner's recordings in the made-up world: the same picture under another name, with its own index."""
    (root / FILE2).write_bytes((root / FILE).read_bytes())
    lib = root / "library" / REC2
    lib.mkdir(parents=True, exist_ok=True)
    (lib / "index.json").write_text(json.dumps({
        "video": {"stem": REC2, "path": str(root / FILE2), "duration_s": 30.0}, "profile": {"name": "gta6_bigmap", "game": "GTA 6"},
        "every": 6.0, "sheets": [], "segments": [{"activity": "on_foot", "start_s": 0.0, "end_s": 30.0, "never_use": False}]}),
        encoding="utf-8")


def story_lines(text):
    return [x.strip() for x in text.splitlines() if "one story" in x.lower()]


@check
def the_story_series_tells_one_event_in_order():
    """series.json has a "story" series: Part 1's look (no top banner, v4 captions, music auto at the normal volume), each line's
    payoff full screen, and one_story on; every other series has one_story off, and a script may set it itself"""
    entries = {n: series.load_series(n) for n in json.loads(series.SERIES_FILE.read_text(encoding="utf-8"))}
    story = entries.get("story") or {}
    own, report = series.apply(plain(one_story=True))
    return (story.get("top_banner", "x") is None and story.get("caption_style") == "v4" and story.get("music") == "auto"
            and story.get("music_volume") == 1.0 and story.get("line_payoff_full") is True and story.get("one_story") is True
            and all(e.get("one_story") is False for n, e in entries.items() if n != "story")
            and series.DEFAULTS.get("one_story") is False and report is not None
            and report["settings"]["one_story"] == {"value": True, "from": "script"}), (story, sorted(entries))


@check
def one_story_warns_when_the_shots_come_from_more_than_one_event():
    """--check with one_story: shots of two recordings are two events, and so are two stretches of one recording further apart
    than STORY_GAP_S; each is a WARNING that names the events and their lines (never a NOT READY). Shots of one stretch say
    "1 event", and a script without one_story prints no story lines at all"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        second_recording(root)
        two = game_check(root, game_script([shot(1), shot(3)], [shot(6), shot(9)], [shot(13)],
                                           [{"beat": "full", "file": FILE2, "at": "15"}], one_story=True))
        one = game_check(root, game_script([shot(1), shot(3)], [shot(6), shot(9)], [shot(13)], [shot(17)], one_story=True))
        off = game_check(root, game_script([shot(1), shot(3)], [shot(6), shot(9)], [shot(13)],
                                           [{"beat": "full", "file": FILE2, "at": "15"}]))
        gap_was = getattr(make_short, "STORY_GAP_S", None)
        make_short.STORY_GAP_S = 4.0
        try:
            apart = game_check(root, game_script([shot(1), shot(2)], [shot(3)], [shot(20)], [shot(22)], one_story=True))
        finally:
            make_short.STORY_GAP_S = gap_was
    warned = lambda g: [x for x in story_lines(g["text"]) if x.startswith("WARNING")]
    return (len(warned(two)) == 1 and "2 events" in warned(two)[0] and REC2 in warned(two)[0] and "line 4" in warned(two)[0]
            and two["ready"] is True and not warned(one) and any("1 event" in x for x in story_lines(one["text"]))
            and not story_lines(off["text"]) and len(warned(apart)) == 1 and "2 events" in warned(apart)[0]
            and isinstance(gap_was, (int, float)) and gap_was >= 60), (story_lines(two["text"]), story_lines(one["text"]),
                                                                          story_lines(apart["text"]), gap_was)


@check
def one_story_warns_when_the_story_goes_back_after_the_opening():
    """--check with one_story: after the opening payoff each shot starts no earlier in the recording than the one before it;
    a line that goes back is a WARNING naming the line and both seconds. The payoff flash at 0:00 (from later in the
    recording) and the payoff in its own place don't count as going back"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        back = game_check(root, game_script([shot(1), shot(3)], [shot(6), shot(9)], [shot(2)], [shot(13)], one_story=True))
        flash = game_check(root, game_script([shot(1), shot(3)], [shot(6), shot(9)], [shot(13, payoff=True)], [shot(17)],
                                             one_story=True, open_on="payoff"))      # Dec 19: the flash only when asked
    warned = lambda g: [x for x in story_lines(g["text"]) if x.startswith("WARNING")]
    return (len(warned(back)) == 1 and "line 3" in warned(back)[0] and "goes back" in warned(back)[0]
            and "0:02" in warned(back)[0] and back["ready"] is True and not warned(flash)
            and any("in order" in x for x in story_lines(flash["text"]))), (story_lines(back["text"]), story_lines(flash["text"]))


def card_shot(at, **more):
    return {"beat": "card", "card_aspect": "16:9", "file": FILE, "at": str(at), **more}


@check
def the_opening_report_warns_when_the_first_shot_is_a_card():
    """--check --opening: a card at 0:00 (line 1's first shot, or a payoff flash shown as its card) is a WARNING, as
    line_payoff_full refuses a card at a line's end; a full-screen first shot is not"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        first = game_check(root, game_script([card_shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13)]), opening=True)
        flash = game_check(root, game_script([shot(1), shot(3)], [shot(6)], [card_shot(13, payoff=True)], [shot(17)],
                                             open_on="payoff"), opening=True)       # Dec 19: the flash only when asked
        full = game_check(root, game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13)]), opening=True)
    card = lambda g: [x.strip() for x in g["text"].splitlines() if "WARNING" in x and "card" in x and "first shot" in x]
    return (len(card(first)) == 1 and len(card(flash)) == 1 and not card(full)
            and all(g["ready"] is True for g in (first, flash, full))), (card(first), card(flash), card(full))


def flat_recording(tmp, gray):
    """30 s of one gray (0-255) at 1280x720 with a tone: a stand-in for a dark or a bright recording."""
    path = Path(tmp) / f"flat{gray}.mkv"
    explainer.ffmpeg(["-f", "lavfi", "-i", f"color=c=0x{gray:02x}{gray:02x}{gray:02x}:s=1280x720:r=30:d=30", "-f", "lavfi", "-i",
                      "sine=f=500:r=48000:d=30", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p",
                      "-c:a", "pcm_s16le", "-t", "30", path])
    return path


@check
def the_opening_report_warns_when_the_opening_is_too_dark():
    """--check --opening: the light of the opening (the recording's gray level, 0-255, under each shot's crop, 0-1.5 s) is
    printed; under OPENING_DARK, the darkest opening the owner posted, it is a WARNING. A dark recording warns, a bright one
    doesn't, and each number is that recording's own gray level"""
    got = {}
    for gray in (24, 160):
        with tempfile.TemporaryDirectory() as tmp:
            root = game_world(tmp)
            (root / FILE).write_bytes(flat_recording(tmp, gray).read_bytes())
            got[gray] = game_check(root, game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13)]), opening=True)
    light = lambda g: [x.strip() for x in g["text"].splitlines() if x.strip().startswith("Light:")]
    dark = lambda g: [x.strip() for x in g["text"].splitlines() if "WARNING" in x and "darker" in x]
    value = lambda g: float(re.search(r"Light: ([0-9.]+)", " ".join(light(g))).group(1)) if light(g) else None
    limit = getattr(make_short, "OPENING_DARK", None)
    return (isinstance(limit, (int, float)) and len(light(got[24])) == 1 and len(light(got[160])) == 1
            and value(got[24]) < limit < value(got[160]) and abs(value(got[24]) - 24) < 4
            and abs(value(got[160]) - 160) < 4 and len(dark(got[24])) == 1 and not dark(got[160])), (
        light(got[24]), light(got[160]), dark(got[24]), limit)


@check
@testkit.needs("gta")
def the_dark_limit_is_the_darkest_opening_the_owner_posted():
    """OPENING_DARK is not a guess: make_short.posted_opening_lights measures every Short _used_footage.json says the owner
    posted whose log.json names its opening footage, the same way --check measures an opening, and the limit is the darkest of
    them (it only reads)"""
    lights = make_short.posted_opening_lights()
    values = [v for _, v in lights if v is not None]
    return (len(values) >= 8 and abs(min(values) - make_short.OPENING_DARK) < 0.05), (sorted(lights, key=lambda x: x[1] or 0)[:4],
                                                                                    getattr(make_short, "OPENING_DARK", None))


def hidden_frames(tmp, hide):
    """The recording's own frames at 8.5-10.5 s through explainer's source graph of a shot with or without hide_subtitles."""
    visual = {"kind": "video", "path": str(recording()), "size": (1280, 720), **({"hide_subtitles": True} if hide else {})}
    before, name = explainer.source_graph({"visual": visual})
    out = Path(tmp) / f"hidden{int(hide)}.mkv"
    explainer.ffmpeg(["-ss", "8.5", "-i", str(recording()), "-t", "2", "-an", "-filter_complex", f"{before}{name}null",
                      "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", out])
    return out


def frame_rows(path, at=1.0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                          "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(720, 1280).astype(int)


@check
def hide_subtitles_blurs_the_games_subtitles_and_nothing_else():
    """a shot with "hide_subtitles": true: its source frames have the subtitle band blurred, so subtitle_crop finds no line
    where it finds the made-up recording's subtitle without it; above the band the picture is the same"""
    with tempfile.TemporaryDirectory() as tmp:
        plain_file, hidden_file = hidden_frames(tmp, False), hidden_frames(tmp, True)
        seen, gone = subtitle_crop.text_box(plain_file, 0, 2), subtitle_crop.text_box(hidden_file, 0, 2)
        a, b = frame_rows(plain_file), frame_rows(hidden_file)
    top = round(720 * explainer.HIDE_BAND[1][0]) - 4
    return (seen is not None and gone is None and float(np.abs(a[:top] - b[:top]).mean()) < 0.5
            and float(np.abs(a[top + 8:] - b[top + 8:]).mean()) > 1.0), (seen, gone)


OLD_SOURCE_GRAPH = """def source_graph(slot, source="[0:v]"):
    order = slot.get("bounce")
    if not order:
        return "", source
    runs = [[order[0]]]
    for frame in order[1:]:
        run = runs[-1]
        if abs(frame - run[-1]) == 1 and (len(run) == 1 or frame - run[-1] == run[-1] - run[-2]):
            run.append(frame)
        else:
            runs.append([frame])
    graph = f"{source}fps={FPS},format=yuv420p,split={len(runs)}" + "".join(f"[s{i}]" for i in range(len(runs))) + ";"
    for i, run in enumerate(runs):
        back = ",reverse" if run[0] > run[-1] else ""
        graph += f"[s{i}]trim=start_frame={min(run)}:end_frame={max(run) + 1}{back},setpts=N/{FPS}/TB[r{i}];"
    if len(runs) == 1:
        return graph + "[r0]null[src];", "[src]"
    return graph + "".join(f"[r{i}]" for i in range(len(runs))) + f"concat=n={len(runs)}:v=1:a=0[src];", "[src]"
"""


@check
def a_shot_without_hide_subtitles_renders_as_before():
    """old scripts render the same: for a shot that doesn't ask, source_graph (where every video shot's filters start) gives
    what it gave before Dec 18, for a plain shot and for loop endings that bounce, and explainer.py's reading of the shot
    has no hide_subtitles in it"""
    old = {"FPS": explainer.FPS}
    exec(OLD_SOURCE_GRAPH, old)
    slots = [{"visual": {"kind": "video"}}, {"visual": {"kind": "video"}, "bounce": [3, 4, 5, 4, 3]},
             {"visual": {"kind": "video"}, "bounce": [7]}, {"visual": {"kind": "video"}, "bounce": [1, 2, 3, 9, 8, 7]}]
    same = all(explainer.source_graph(s, src) == old["source_graph"](s, src) for s in slots for src in ("[0:v]", "[1:v]"))
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        read = loaded(game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13)]), root)
    keys = {k for line in read["lines"] for v in line["visuals"] for k in v}
    return same and "hide_subtitles" not in keys, sorted(keys)


@check
def hide_subtitles_is_checked_and_its_seconds_skip_the_subtitle_checks():
    """hide_subtitles is true or false, on a video: anything else is a script error. A full-screen game-audio shot over the
    made-up subtitle is stopped for cutting it, and not when it hides it. The safety's subtitle reading skips a hidden shot's
    seconds, in the first 7 s and later, while blood there still stops the Short"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        bad = {}
        for value in ("yes", 1):
            try:
                loaded(game_script([shot(1), shot(3)], [shot(6, hide_subtitles=value)], [shot(9)], [shot(13)]), root)
                bad[value] = None
            except (explainer.ScriptError, make_short.ShortError) as e:
                bad[value] = str(e)
        cut = game_check(root, game_script([shot(1), shot(3)], [shot(6), {**{k: v for k, v in heard(8.5).items() if k != "card_aspect"}, "beat": "full"}], [shot(13)], [shot(17)]))
        kept = game_check(root, game_script([shot(1), shot(3)], [shot(6), {**{k: v for k, v in heard(8.5).items() if k != "card_aspect"}, "beat": "full", "hide_subtitles": True}],
                                            [shot(13)], [shot(17)]))
    visuals = lambda hide: [{"line": 1, "source": f"{shorttest.GAME}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": 1.6,
                             "start_s": 0.0, **({"hide_subtitles": True} if hide else {})},      # gameplay_run's own shots
                            {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{shorttest.DEER}", "seconds": 2.0, "start_s": 1.6},
                            {"line": 7, "source": f"rockstar/{shorttest.GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5},
                            {"line": 7, "source": f"{shorttest.GAME}@0:10.0, focus 0.5", "source_start_s": 8.5, "seconds": 1.5,
                             "loop_tail": True, "start_s": 34.5}]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        swear = lambda: shorttest.GameChecker({10.0: {"subtitles": True}}, {10: "Get the fuck out"})
        shown = shorttest.gameplay_run(t / "shown", checker=swear(), visuals=visuals(False))
        hidden = shorttest.gameplay_run(t / "hidden", checker=swear(), visuals=visuals(True))
        gore = shorttest.gameplay_run(t / "gore", checker=shorttest.GameChecker({10.5: {"blood_or_gore": True}}),
                                      visuals=visuals(True))
    return (all(bad.values()) and "hide_subtitles" in " ".join(bad.values()) and cut["ready"] is False
            and "subtitles" in cut["last"] and kept["ready"] is True and shown["ready"] is False and "first 7 s" in shown["why"]
            and hidden["ready"] is True and "PROFANITY" not in hidden["why"] and gore["ready"] is False
            and "first 7 s" in gore["why"]), (bad, cut["last"], kept["last"], shown["why"], hidden["why"], gore["why"])



# --- Dec 22: "tighter", a tighter full-screen shot (docs/series.md): the owner found hide_subtitles' block over the bottom quarter
# of a Short ugly. A shot framed tighter on the people leaves the rows the game writes its subtitles in out of the picture ---

def tighter_visual(**more):
    """One full shot of the made-up recording at 8.5 s, over its long subtitle, as explainer.py reads it from a script."""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        return {**explainer.parse_visual(shot(8.5, 2.0, **more), root), "path": recording()}


@check
def a_tighter_shot_leaves_the_subtitle_out_of_the_picture_and_blurs_nothing():
    """"tighter": 1.4 on a full shot shows a 9:16 part 1.4 times smaller around its focus. With "hide_subtitles" it draws no blur:
    the subtitle's rows are outside the picture. The rendered shot is that part of the recording, as sharp as it is, no
    subtitle in it"""
    visual = tighter_visual(tighter=1.4, focus=[0.5, 0.4], hide_subtitles=True)
    x, y, w, h = explainer.crop_box(visual)[:4]
    graph = explainer.source_graph({"visual": visual})
    with tempfile.TemporaryDirectory() as tmp:
        out, plain = Path(tmp) / "tighter.mkv", Path(tmp) / "plain.mkv"
        encode = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "10"]
        explainer.render_segment({"visual": visual, "frames": 45, "start_s": 8.5, "fill": "play"}, out, encode)
        explainer.ffmpeg(["-ss", "8.5", "-i", recording(), "-an", "-vf", f"fps=30,crop={w}:{h}:{x}:{y},scale=1080:1920:flags=lanczos",
                          "-frames:v", "45", *encode, plain])
        got, want = [np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", str(f), "-frames:v", "1", "-f",
                                                   "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout, np.uint8).astype(int)
                     for f in (out, plain)]
        seen = subtitle_crop.text_box(out, 0, 1.4)
    return (abs(h - 720 / 1.4) <= 2 and abs(w / h - 9 / 16) < 0.01 and y + h <= 720 * explainer.SUBTITLE_TOP and graph == ("", "[0:v]")
            and got.size == want.size == 1080 * 1920 and float(np.abs(got - want).mean()) < 2.0 and seen is None), (
        (x, y, w, h), graph, seen)


@check
def a_tighter_that_cannot_work_stops_the_script_and_other_shots_stay_as_they_were():
    """tighter is a number over 1 and up to TIGHTER_MAX, on a full-screen video. One that says hide_subtitles while its part still
    reaches the subtitles' rows is refused, never quietly shown. A shot without it is cropped and filtered as before"""
    bad = {}
    for name, more in {"text": {"tighter": "big"}, "true": {"tighter": True}, "one": {"tighter": 1}, "deep": {"tighter": 9},
                       "rows": {"tighter": 1.2, "focus": [0.5, 0.9], "hide_subtitles": True},
                       "card": {"tighter": 1.4, "beat": "card", "card_aspect": "16:9"}}.items():
        try:
            tighter_visual(**more)
            bad[name] = None
        except explainer.ScriptError as e:
            bad[name] = str(e)
    try:
        good = tighter_visual(tighter=1.4, focus=[0.5, 0.4], hide_subtitles=True)["tighter"]
    except explainer.ScriptError as e:
        good = str(e)
    plain, hidden = tighter_visual(focus=0.3), tighter_visual(focus=0.3, hide_subtitles=True)
    return (good == 1.4 and all(bad.values()) and all("tighter" in why for why in bad.values()) and "subtitle" in bad["rows"] and "tighter" not in plain
            and explainer.crop_box(plain)[:4] == (182, 0, 405, 720) and "gblur" in explainer.source_graph({"visual": hidden})[0]), (
        good, bad, explainer.crop_box(plain))



# --- Dec 24: "inset" (docs/series.md): GTA 6 writes "+ $1,053" at the right edge of its picture, and no 9:16 part of it holds that and
# the people in the middle. An inset lays that piece of the same frames over the shot, larger ---

PIECE = {"box": [100, 500, 120, 40], "zoom": 3, "at": [510, 600]}      # of the made-up recording, 1280x720


@check
def an_inset_lays_a_piece_of_the_same_frames_over_the_shot():
    """"inset" on a full shot: the box of the footage (its own pixels), "zoom" times larger with a white edge, its middle "at" that
    spot of the screen, moving as the footage does. Everything round it is the shot as it is without one, tighter or not"""
    def frame(path, at):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                              "gray", "-"], capture_output=True).stdout
        return np.frombuffer(raw, np.uint8).astype(int).reshape(1920, 1080)
    encode, out = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "10"], []
    with tempfile.TemporaryDirectory() as tmp:
        for n, more in enumerate(({}, {"tighter": 1.4, "focus": [0.5, 0.4]})):
            files = {}
            for name, extra in (("with", {"inset": PIECE}), ("without", {})):
                files[name] = Path(tmp) / f"{name}{n}.mkv"
                visual = {**tighter_visual(**more, **extra), "path": moving_piece()}
                explainer.render_segment({"visual": visual, "frames": 45, "start_s": 8.5, "fill": "play"}, files[name], encode)
            piece = Path(tmp) / "piece.mkv"
            explainer.ffmpeg(["-ss", "8.5", "-i", moving_piece(), "-an", "-vf", "fps=30,crop=120:40:100:500,scale=360:120:flags=lanczos",
                              "-frames:v", "45", *encode, piece])
            for at in (0.2, 1.2):
                got, plain = frame(files["with"], at), frame(files["without"], at)
                raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(piece), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                                      "gray", "-"], capture_output=True).stdout
                want = np.frombuffer(raw, np.uint8).astype(int).reshape(120, 360)
                edge = explainer.INSET_BORDER
                x, y = 510 - 180, 600 - 60
                rest = np.ones(got.shape, bool)
                rest[y - edge - 4:y + 120 + edge + 4, x - edge - 4:x + 360 + edge + 4] = False
                out.append((float(np.abs(got[y + 4:y + 116, x + 4:x + 356] - want[4:116, 4:356]).mean()),
                            float(got[y - edge + 2:y - 2, x:x + 360].mean()), float(np.abs(got - plain)[rest].mean()), float(want.mean())))
    moved = abs(out[0][3] - out[1][3]) > 20                    # the piece changes over the shot, so a still would be found out
    return moved and all(a < 4 and white > 230 and rest < 1.0 for a, white, rest, _ in out), out


@check
def an_inset_that_cannot_work_stops_the_script_and_other_shots_stay_as_they_were():
    """a box inside the footage's picture, a zoom of 1 to INSET_ZOOM_MAX, and room for it in the safe area above the captions; only on a
    full-screen video, and not together with a label or marks. With "hide_subtitles" the box may not reach the rows of the game's subtitles
    (they would be shown large). A Short with a top banner takes none. log.json says what was laid over"""
    bad = {}
    for name, more in {"not a dict": {"inset": "money"}, "a key too many": {"inset": {**PIECE, "why": "x"}}, "no box": {"inset": {"zoom": 3, "at": [510, 600]}},
                       "outside": {"inset": {**PIECE, "box": [1200, 500, 120, 40]}}, "zoom": {"inset": {**PIECE, "zoom": 9}},
                       "off the side": {"inset": {**PIECE, "at": [100, 600]}}, "over the captions": {"inset": {**PIECE, "at": [510, 1180]}},
                       "under the buttons": {"inset": {**PIECE, "at": [510, 380]}}, "a label": {"inset": PIECE, "label": {"text": "+ $1"}},
                       "marks": {"inset": PIECE, "marks": [{"icon": "x", "x": 0.4, "y": 0.3}]},
                       "subtitles": {"inset": {**PIECE, "box": [500, 560, 120, 40]}, "hide_subtitles": True, "tighter": 1.4, "focus": [0.5, 0.4]},
                       "a card": {"inset": PIECE, "beat": "card", "card_aspect": "16:9"}}.items():
        try:
            tighter_visual(**more)
            bad[name] = None
        except explainer.ScriptError as e:
            bad[name] = str(e)
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        s = game_script([shot(1, inset=PIECE)], [shot(6)], [shot(9)], [shot(11)], [shot(13)])
        fine = loaded(s, root)["lines"][0]["visuals"][0].get("inset")
        try:
            loaded({**s, "top_banner": {"text": "THREE TESTS"}}, root)
            banner = None
        except explainer.ScriptError as e:
            banner = str(e)
    plain = tighter_visual(tighter=1.4, focus=[0.5, 0.4])
    return (all(bad.values()) and all("inset" in w for w in bad.values()) and "subtitle" in bad["subtitles"] and fine and banner and "inset" in banner
            and "inset" not in plain and explainer.shot_filter(plain, False) == explainer.tighter_video_filter(plain, False)
            and explainer.inset_key(plain) == {} and explainer.inset_key({"inset": fine}) == {"inset": PIECE}), (bad, banner, fine)


@check
def the_words_the_game_says_in_our_captions_count_towards_55_to_200():
    """Dec 22 (the owner): a Short told by the game's own dialogue has few voice words. The words in the captions of its
    game-audio shots count too, without *, | and a speaker's name in capitals ("COP:"); the bar stays 55-200, at both ends. 48 of
    the voice and 7 of the game pass, 48 and 6 do not, and 192 and 9 do not. "words" stays the voice's own, which the length is
    estimated from; a script with no such caption is refused in the same words as before"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)

        def got(voice_lines, *captions):
            lines = [[shot(1 + i)] for i in range(voice_lines)]
            for i, caption in enumerate(captions):
                lines[i].append(heard(20 + 2 * i, caption=caption))
            result = make_short.check_script(game_script(*lines), facts_file.load_facts(), {}, root=root)
            return result["words"], [p for p in result["problems"] if "spoken words" in p]
        enough = got(3, 'COP: "Hey! This is|*police business!*"', "'Ey, yo...")               # 5 + 2 words
        short = got(3, 'COP: "Hey! This is|*police business!*"', "*Okay!*")                   # 5 + 1
        over = got(12, 'LUCIA: "One two three|four *five six*', 'seven eight nine"')           # 6 + 3
        none = got(3)
    return (enough == (48, []) and short[0] == 48 and len(short[1]) == 1 and "48 spoken words" in short[1][0] and "6 " in short[1][0]
            and "game" in short[1][0] and "55-200" in short[1][0] and over[0] == 192 and len(over[1]) == 1 and "9 " in over[1][0]
            and none == (48, ["the script has 48 spoken words; outside 55-200 it can't fit the 18-60 s bar"])
            and make_short.WORDS_LIMIT == (55, 200)), (enough, short, over, none)


# --- Dec 18 (Part 3): Gemini's review of PR #69, findings 1-6 (docs/build-day-2026-12-18.md) ---

@check
def r1_a_game_audio_shot_the_loop_ending_moves_earlier_is_a_fault():
    """#1: with the loop ending on, a 1.0 s game-audio shot that opens a short last line ("Comment below.") is moved earlier by
    plan_slots, onto the line before's words, keeping its length; game_shot_faults must say so, as it says when the shot is cut
    short. (A last game-audio shot at the very end is refused already, by explainer.load_script.)"""
    def script(loop):
        s = game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [shot(11)], [heard(16, 1.0), shot(13)], loop_ending=loop)
        s["lines"][-1]["say"] = "Comment below."
        return s
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        slots, audio, rate, words = timeline(loaded(script(True), root))
        kept = timeline(loaded(script(False), root))[0]
    game = [s for s in slots if explainer.is_game_audio(s["visual"]) and not s.get("loop_tail")]
    said = [w for w in words for s in game if w["start"] < s["end"] / 30 and s["start"] / 30 < w["end"]]
    faults = explainer.game_shot_faults(slots)
    return (len(game) == 1 and said and len(faults) == 1 and "loop ending" in faults[0] and "earlier" in faults[0]
            and explainer.game_shot_faults(kept) == []), (faults, [(s["start"], s["end"]) for s in game], len(said))


@check
def r2_a_map_line_from_other_seconds_never_lets_a_map_through():
    """#2: map_lines reads only a..b: when the index has sheets there and none of them reads as a map, the segment's own lines
    are not used instead; with no sheet there, only the segment's lines inside a..b are. So a map approval doesn't let through
    seconds the index calls something else because the map is said elsewhere in the segment"""
    seg = {"activity": "menu_map", "start_s": 0.0, "end_s": 12.0, "never_use": True,
           "notable": [{"t": 7.0, "text": "Player views the map with a destination marker."}]}
    walking = {"every": 6.0, "segments": [seg], "sheets": [{"t": 0.0, "activity": "on_foot", "notable": "Player walks to a car."},
                                                          {"t": 6.0, "activity": "menu_map", "notable": "Player views the map with a destination marker."}]}
    bare = {"every": 6.0, "segments": [seg], "sheets": []}
    early, late = make_short.map_lines(walking, seg, 0.0, 5.0), make_short.map_lines(walking, seg, 6.5, 11.0)
    none, inside = make_short.map_lines(bare, seg, 0.0, 5.0), make_short.map_lines(bare, seg, 6.0, 11.0)
    view = make_short.approved_index(walking, [(0.0, 12.0)], [(0.0, 12.0)])
    usable = [(s["start_s"], s["end_s"]) for s in view["segments"] if not s.get("never_use")]
    return (not any(map(make_short.reads_as_map, early)) and all(map(make_short.reads_as_map, late)) and late
            and none == [] and inside == ["Player views the map with a destination marker."]
            and usable == [(6.0, 12.0)]), (early, late, none, inside, usable)


def two_line_recording(tmp):
    """10 s at 1280x720: a wide subtitle line at 0.80 of the height and a shorter second line at 0.90, as GTA 6 writes two."""
    font = str(explainer.CHUNKY_FILE).replace("\\", "/").replace(":", "\\:")
    text = lambda words, y: (f"drawtext=fontfile='{font}':text='{words}':fontcolor=0xE6E6E6:borderw=2:bordercolor=black:"
                             f"fontsize=28:x=(w-text_w)/2:y=h*{y}")
    path = Path(tmp) / "two.mkv"
    explainer.ffmpeg(["-f", "lavfi", "-i", "gradients=s=1280x720:r=30:d=10:c0=0x203040:c1=0x406050:speed=0.02", "-vf",
                      text("Security System - Brakes can only be used by the registered driver", 0.80) + ","
                      + text("You are not a registered driver", 0.90), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                      "-t", "10", path])
    return path


@check
def r3_the_subtitle_look_needs_its_whole_shot_and_every_line():
    """#3: subtitle_crop reads as many looks as the shot is long (one short at most): a shot past the file's end is a
    SubtitleError, not 2 frames read as fine; and every line of the subtitle is judged, so a crop that keeps the widest line
    but cuts the second one is found"""
    with tempfile.TemporaryDirectory() as tmp:
        path = two_line_recording(tmp)
        try:
            subtitle_crop.frames_of(path, 9.4, 3.0)
            short = None
        except subtitle_crop.SubtitleError as e:
            short = str(e)
        whole = len(subtitle_crop.frames_of(path, 2.0, 3.0))
        box = subtitle_crop.text_box(path, 2.0, 2.0)
        cut = subtitle_crop.cut_by(path, 2.0, 2.0, (0, 0, 1280, round(720 * 0.87)), (1280, 720))
        kept = subtitle_crop.cut_by(path, 2.0, 2.0, (0, 0, 1280, 720), (1280, 720))
    return (short is not None and whole >= 11 and box is not None and box[3] > 0.9 and cut is not None
            and cut.bottom > cut.crop_bottom and kept is None), (short, whole, box, cut)


@check
def r4_the_closing_jump_check_uses_where_a_following_shot_starts():
    """#4: when the Short ends on a game-audio payoff whose last shot "follows" the one before it, the check that the closing
    shot can't jump uses where that shot really starts (the one before it, at + seconds), not its own "at": a follower that
    runs past the flash's seconds passes, one that stops inside them is still refused"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        ends = lambda payoff, second: game_check(root, game_script(
            [shot(1), shot(3)], [shot(6)], [shot(9)],
            [shot(13), heard(16, payoff, payoff=True), heard(16, second, follows=True)], open_on="payoff"))     # Dec 19
        runs_on, stops = ends(2.0, 1.0), ends(1.0, 0.5)     # the flash is 16-18 s: the follower plays 18-19 s, or 17-17.5 s
    jump = lambda g: "the game's sound would jump" in (g["error"] or g["text"])
    return (not jump(runs_on) and jump(stops)), (runs_on["last"], stops["last"])


@check
def r5_a_follower_is_judged_by_the_file_not_its_spelling_nor_its_card():
    """#5: follows_problems refuses a game-audio shot that follows an estimated shot of the same file whatever the spelling
    (slashes, case), a text card whose background is that file, and a shot whose length min_seconds may shorten"""
    def log(before, **v):
        return {"visuals": [dict({"line": 1, "start_s": 0.0, "seconds": 2.0, "estimated": True}, **before),
                            dict({"line": 1, "start_s": 2.0, "seconds": 1.5, "audio": "game", "follows": True,
                                  "source": f"{FILE}@0:05", "source_start_s": 5.0}, **v)]}
    same = make_short.follows_problems(log({"source": f"{FILE}@0:03"}))
    spelled = make_short.follows_problems(log({"source": f"{FILE.replace('/', chr(92)).upper()}@0:03"}))
    card = make_short.follows_problems(log({"source": "card:THE TEST", "behind": f"{FILE}@0:03"}))
    shrinks = make_short.follows_problems(log({"source": f"{FILE}@0:03", "estimated": False, "min_seconds": 1.0}))
    fixed = make_short.follows_problems(log({"source": f"{FILE}@0:03", "estimated": False}))
    other = make_short.follows_problems(log({"source": f"input/{REC2}.webm@0:03"}))
    return (len(same) == len(spelled) == len(card) == len(shrinks) == 1 and fixed == [] and other == []), (
        same, spelled, card, shrinks, fixed, other)


def rockstar_clip(root):
    """A video that isn't the owner's footage, with sound: rockstar/clip.mkv."""
    (root / "rockstar").mkdir(exist_ok=True)
    (root / "rockstar" / "clip.mkv").write_bytes(recording().read_bytes())
    return "rockstar/clip.mkv"


@check
def r6_check_says_listen_when_the_only_game_sound_is_the_payoff_flash():
    """#6: --check on a script whose only game sound is its payoff flash (a video that isn't the owner's footage, "sound": true)
    still prints the flash's FLAG: LISTEN; it returned before it when there was no owner footage and no game-audio shot"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        clip = rockstar_clip(root)
        beat = lambda at, **more: {"beat": "full", "file": clip, "at": str(at), **more}
        got = game_check(root, game_script([beat(1), beat(3)], [beat(6)], [beat(9, payoff=True, sound=True)], [beat(13)],
                                           open_on="payoff"))                  # Dec 19: the flash only when asked
    listen = [x for x in got["text"].splitlines() if x.startswith("FLAG: LISTEN") and "opening flash" in x]
    return len(listen) == 1, (got["last"], got["text"][-600:])


# Gemini's review of PR #71 (Dec 18 c): findings a-f, each a check that failed on the code before its fix.

@check
def g1_video_size_takes_off_the_containers_frame_cropping():
    """(a): make_short.video_size reads a picture's size as explainer.parse_file does. A PS5 .webm is stored 1920x1088 and its
    container crops the bottom 8 rows ("Frame Cropping"); a HUD region's box is scaled to 1920x1080, not 1920x1088. A
    picture without cropping keeps its size (the made-up 1280x720 recording)"""
    ps5 = {"streams": [{"codec_type": "video", "width": 1920, "height": 1088, "side_data_list": [
        {"side_data_type": "Frame Cropping", "crop_top": 0, "crop_bottom": 8, "crop_left": 0, "crop_right": 0}]}]}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        explainer.probe.cache_clear()
        plain = make_short.video_size(root / FILE)
        old = explainer.probe
        explainer.probe = lambda path: ps5
        try:
            cropped = make_short.video_size(root / FILE)
        finally:
            explainer.probe = old
    return cropped == (1920, 1080) and plain == (1280, 720), (cropped, plain)


def lock_of(root, **beat):
    """explainer.py's reading of a lock-on at 5 s of the made-up recording (1280x720), ending line 2 of four."""
    lock = {"beat": "lockon", "file": FILE, "at": "5", **beat}
    return loaded(game_script([shot(1), shot(3)], [shot(2), lock], [shot(9)], [shot(13)]), root)["lines"][1]["visuals"][-1]


@check
def g2_a_lock_on_zooms_no_further_than_its_zoom_max_under_1_6():
    """(b): a plain lock-on (zoom_max 1.1-1.6) zooms no further than its zoom_max: a small region in the middle zooms to 1.6x
    without one, and to 1.3x at most with "zoom_max": 1.3"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        free = lock_of(root, box=[620, 330, 40, 40])["lock"]
        held = lock_of(root, box=[620, 330, 40, 40], zoom_max=1.3)["lock"]
    return (abs(free["zoom"] - explainer.LOCK_ZOOM_MAX) < 1e-9 and explainer.LOCK_ZOOM_MIN <= held["zoom"] <= 1.3 + 1e-9
            and held.get("deep") is False), (free["zoom"], held["zoom"], held.get("deep"))


@check
def g3_a_lock_ons_slow_creep_stops_where_the_fit_check_stopped_looking():
    """(c): after the lock-on lands, its slow creep goes on for 4 s at most, the creep place_lock and place_deep_lock fit into
    the safe area; a 10 s lock-on ends no deeper than that, in lock_zoom and in the ffmpeg sum lock_motion gives, and a 2 s
    one is as before"""
    lock = {"zoom": 1.5, "anchor": (540.0, 960.0)}
    cap = lock["zoom"] + 4 * explainer.LOCK_CREEP_PER_S
    expr = lambda frames: explainer.lock_motion({"lock": lock}, frames)["expr"][0]
    sums = {"pow": pow, "clip": lambda v, a, b: min(max(v, a), b), "max": max, "min": min}
    run = lambda frames, n: eval(expr(frames), {"__builtins__": {}}, {**sums, "on": n})
    long_n, short_n = 10 * explainer.FPS, 2 * explainer.FPS
    lands, ends = explainer.lock_frames(short_n)
    before = 1 + (lock["zoom"] - 1) + explainer.LOCK_CREEP_PER_S / explainer.FPS * (short_n - 1 - ends)
    long_end, short_end = explainer.lock_zoom(lock, long_n - 1, long_n), explainer.lock_zoom(lock, short_n - 1, short_n)
    return (long_end <= cap + 1e-9 and abs(long_end - cap) < 1e-6 and abs(run(long_n, long_n - 1) - long_end) < 1e-4
            and abs(short_end - before) < 1e-9 and abs(run(short_n, short_n - 1) - short_end) < 1e-4), (
        long_end, cap, run(long_n, long_n - 1), short_end, before)


@check
def g4_a_lock_on_payoff_flashes_where_its_box_is():
    """(d): a lock-on marked as the payoff, with no payoff_focus, flashes at 0:00 framed on its box (the box's middle across the
    picture), not on the middle of the frame; a payoff_focus still wins"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        lock = lambda **more: {"beat": "lockon", "file": FILE, "at": "13", "box": [1000, 300, 60, 60], "payoff": True, **more}
        flash = lambda beat: make_short.check_script(game_script([shot(1), shot(3)], [shot(6)], [shot(9)], [beat, shot(17)],
                                                                 open_on="payoff"),          # Dec 19
                                                     facts_file.load_facts(), {}, root=root)["resolved"]["lines"][0]["beats"][0]
        boxed, chosen = flash(lock()), flash(lock(payoff_focus=0.3))
    return (abs((boxed.get("focus") or 0) - 1030 / 1280) < 0.002 and chosen.get("focus") == 0.3), (boxed, chosen)


@check
def g5_a_hud_that_is_not_a_name_is_a_problem_not_a_crash():
    """(e): "hud" on a lock-on that isn't text (a list, an object, a number) is reported as a problem, naming the parts there
    are; resolve_regions doesn't raise"""
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        for name, hud in (("list", ["stars"]), ("object", {"stars": 1}), ("number", 5)):
            beat = {"beat": "lockon", "file": FILE, "at": "5", "hud": hud}
            try:
                got[name] = make_short.resolve_regions(game_script([shot(1), shot(3)], [shot(2), beat], [shot(9)]), root)[1]
            except Exception as e:  # noqa: BLE001 (the finding: it raised)
                got[name] = f"raised {type(e).__name__}: {e}"
    return all(isinstance(p, list) and len(p) == 1 and "hud" in p[0] and "stars" in p[0] for p in got.values()), got


@check
def g6_with_no_index_the_layout_comes_from_the_recordings_date():
    """(f): a cut whose _sources.json names a recording of Dec 4 (the small minimap) that has no index is read as gta6, though
    its own file name says Dec 5; a recording of Dec 5 in input with no index is gta6_bigmap"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        cuts = root / "shorts" / "cuts"
        cuts.mkdir(parents=True)
        clip = "Grand Theft Auto VI_20261205010000.mp4"
        (cuts / clip).write_bytes(b"")
        (cuts / make_short.CUT_SOURCES).write_text(json.dumps(
            {clip: {"recording": "Grand Theft Auto VI_20261204230000.webm", "from_s": 10}}), encoding="utf-8")
        cut = make_short.layout_of(f"shorts/cuts/{clip}", root)
        late = make_short.layout_of("input/Grand Theft Auto VI_20261205020000.webm", root)
    return cut == "gta6" and late == "gta6_bigmap", (cut, late)


# --- Dec 19: open on line 1's own shot; the payoff flash only when asked ---

@check
def u1_a_series_may_ask_for_the_payoff_flash_and_a_script_may_say_otherwise():
    """Dec 19: open_on is a setting like the others: "line1" (the default: the Short opens on line 1's own shot) or "payoff" (2 s
    of the marked payoff at 0:00, as before Dec 19). A series that asks for the flash gets it, a script of it that says "line1"
    doesn't, and --check prints open_on with where it came from; a script with no series and a payoff gets no flash"""
    asks = dict(SERIES, open_on="payoff")
    rest = [[shot(2), shot(4)], [shot(6)], [shot(13), shot(16, payoff=True), shot(25)]]
    with series_file(mine=asks), tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        flash = game_check(root, game_script([shot(1)], *rest, series="mine"))
        mine = game_check(root, game_script([shot(1)], *rest, series="mine", open_on="line1"))
        bare = game_check(root, game_script([shot(1)], *rest))
    said = lambda got: [x.split() for x in got["text"].splitlines() if x.strip().startswith("open_on ")]
    opening = lambda got: [x.strip() for x in got["text"].splitlines() if x.strip().startswith("Opening:")]
    return (flash["ready"] is True and said(flash) == [["open_on", '"payoff"', "(from:", "series)"]]
            and opening(flash)[0].startswith("Opening: payoff first")
            and mine["ready"] is True and said(mine) == [["open_on", '"line1"', "(from:", "script)"]]
            and opening(mine)[0].startswith("Opening: line 1's own shot")
            and bare["ready"] is True and opening(bare)[0].startswith("Opening: line 1's own shot")
            and "NO PAYOFF BEAT" not in bare["text"]), (said(flash), opening(flash), said(mine), opening(mine), opening(bare),
                                                        flash["last"], mine["last"], bare["last"])


@check
def u2_the_opening_picture_is_measured_to_its_first_cut():
    """Dec 19: how long the Short's first picture stays up before it first cuts. Two shots of the same file whose seconds join
    (to 0.1 s) and that look the same (both full screen, or the same card) are one picture: the showroom's flash, 0:45.8 for
    2.0 s, runs on into line 1's 0:47.8 (4.03 s unbroken). A card after a full-screen shot of the same seconds, a gap in the
    file's seconds, or another file is a cut; the loop ending's repeat is never counted"""
    full = lambda a, s, start, f=FILE, **more: {"line": 1, "source": f"{f}@{a}", "source_start_s": a, "seconds": s,
                                                "start_s": start, "layout": "full", "card_aspect": None, **more}
    cut = make_short.opening_cut_s
    showroom = [full(45.8, 2.0, 0.0), full(47.8, 2.033, 2.0), full(50.7, 0.8, 4.033)]
    card = [full(45.8, 2.0, 0.0), full(47.8, 2.0, 2.0, layout="framed", card_aspect="1:1")]
    gap = [full(10.0, 1.5, 0.0), full(12.0, 2.0, 1.5)]
    other = [full(10.0, 1.6, 0.0), full(11.6, 2.0, 1.6, f="input/other.webm")]
    alone = [full(10.0, 3.0, 0.0), full(20.0, 1.0, 3.0)]
    looped = [full(10.0, 2.0, 0.0, loop_tail=True), full(12.0, 2.0, 2.0)]
    got = {k: cut(v) for k, v in dict(showroom=showroom, card=card, gap=gap, other=other, alone=alone, looped=looped).items()}
    return (got == {"showroom": 4.033, "card": 2.0, "gap": 1.5, "other": 1.6, "alone": 3.0, "looped": 2.0}
            and cut([]) is None and make_short.OPENING_UNBROKEN_S == 3.0), got


@check
def u3_check_and_render_warn_when_the_picture_cuts_before_3_s_and_never_block():
    """Dec 19: --check (on its estimated shots) and a render (on the log's) print a WARNING when the first picture cuts before
    3.0 s, saying when; it never makes a Short NOT READY. An opening of one 3.0 s shot, or of two joined shots of the same file,
    gets none. The render writes the measure into log.json ("opening_unbroken_s")"""
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        early = game_check(root, game_script([shot(1, 1.5), shot(5)], *REST))
        long_ = game_check(root, game_script([shot(1, 3.0), shot(5)], *REST))
        joined = game_check(root, game_script([shot(1, 1.5), shot(2.5, 1.6), shot(9)], *REST))
    warned = lambda got: [x.strip() for x in got["text"].splitlines() if "WARNING: opening:" in x]
    render = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        game = shorttest.GAME
        for name, first in (("cut", 1.6), ("whole", 3.0)):
            visuals = [{"line": 1, "source": f"{game}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": first, "start_s": 0.0},
                       {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{shorttest.DEER}", "seconds": 2.0, "start_s": first},
                       {"line": 7, "source": f"rockstar/{shorttest.GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
            run = shorttest.gameplay_run(t / name, visuals=visuals)
            log = json.loads((run["out"] / "log.json").read_text(encoding="utf-8")) if run["out"] else {}
            render.append((run["ready"], [x for x in run["lines"] if "WARNING: opening:" in x], log.get("opening_unbroken_s")))
    (cut_ready, cut_warn, cut_s), (whole_ready, whole_warn, whole_s) = render
    return (early["ready"] is True and len(warned(early)) == 1 and "1.5 s" in warned(early)[0] and "3 s" in warned(early)[0]
            and long_["ready"] is True and not warned(long_) and joined["ready"] is True and not warned(joined)
            and cut_ready is True and len(cut_warn) == 1 and "1.6 s" in cut_warn[0] and cut_s == 1.6
            and whole_ready is True and not whole_warn and whole_s == 3.0), (warned(early), warned(long_), warned(joined),
                                                                             early["last"], render)


# --- Dec 25: "brighten", a gamma lift on the footage alone (docs/series.md): the ATM robber stands in the shade of a railway bridge ---

BRIGHT_BEATS = {"full": {"beat": "full", "file": FILE, "at": "2"},
                "tighter": {"beat": "full", "file": FILE, "at": "3", "tighter": 1.4, "focus": [0.5, 0.4]},
                "card": {"beat": "card", "file": FILE, "at": "4", "card_aspect": "16:9"},
                "lockon": {"beat": "lockon", "file": FILE, "at": "5", "box": [500, 200, 200, 150], "label": "HERE"},
                "compare": {"beat": "compare", "top": {"file": FILE, "at": "6"}, "bottom": {"file": FILE, "at": "20"}},
                "text card": {"beat": "card", "card": "19 NOV", "bg": FILE},
                "still": {"beat": "full", "file": "input/still.png"}, "still card": {"beat": "card", "file": "input/still.png"}}


def bright_filters(root, tmp, brighten=None):
    """{beat: the filters render_segment gives ffmpeg} for a script with one shot of every kind, its slots made as render() makes
    them, and the slots. Nothing is encoded."""
    path = Path(tmp) / "bright.json"
    path.write_text(json.dumps({"title": "Bright", "voice": "am_puck", **({"brighten": brighten} if brighten else {}),
                                "lines": [{"say": "Some words here.", "beats": [b]} for b in BRIGHT_BEATS.values()]}), encoding="utf-8")
    script = explainer.load_script(path, root)
    slots = explainer.plan_slots(script["lines"], [i * 1.0 for i in range(len(BRIGHT_BEATS))], 30 * len(BRIGHT_BEATS), False)
    explainer.assign_motions(slots, "bright")
    explainer.assign_backgrounds(slots)
    explainer.plan_videos(slots)
    seen, real = {}, explainer.ffmpeg
    for name, slot in zip(BRIGHT_BEATS, slots):
        slot["grade"] = script["grade"]
        if script["brighten"]:
            slot["brighten"] = script["brighten"]

        def spy(args, *a, **k):
            words = [str(x) for x in args]
            at = next((words.index(flag) for flag in ("-filter_complex", "-vf") if flag in words), None)
            if at is not None and words[-1].endswith("segment.mkv"):
                seen[name] = words[at + 1]
                return ""
            return real(args, *a, **k)
        explainer.ffmpeg = spy
        try:
            explainer.render_segment(slot, Path(tmp) / "segment.mkv", ["-c:v", "libx264"])
        finally:
            explainer.ffmpeg = real
    return seen, slots


@check
def a_script_without_brighten_gives_ffmpeg_what_it_did_before():
    """old scripts render the same: without "brighten" the full-screen, tighter and lock-on filters are word for word those of before
    Dec 25, and no shot of any kind has the lift in it. With it, each footage shot differs by the lift alone, and still pictures,
    still cards and text cards over footage don't differ at all"""
    import steady
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=1280x720", "-frames:v", "1", root / "input" / "still.png"])
        plain, slots = bright_filters(root, tmp)
        lit, _ = bright_filters(root, tmp, 1.3)
    lift = f",{steady.lift_filter(1.3)}"
    tail = f"setsar=1,{explainer.GRADE},{explainer.VIGNETTE},format=yuv420p,tpad=stop=-1:stop_mode=clone"
    x, y, w, h = explainer.crop_box(slots[1]["visual"])[:4]
    old = {"full": "fps=30,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
                   "crop=1080:1920:x='clip(0.5000*iw-540,0,iw-1080)':y='clip(0.5000*ih-960,0,ih-1920)'," + tail,
           "tighter": f"fps=30,crop={w}:{h}:{x}:{y},scale=1080:1920:flags=lanczos:out_color_matrix=bt709:out_range=tv,{tail}"}
    footage = ("full", "tighter", "card", "lockon", "compare")
    return (set(plain) == set(lit) == set(BRIGHT_BEATS) and all(plain[k] == want for k, want in old.items()) and plain["lockon"].endswith(tail)
            and not any("lutyuv=y='round(" in f for f in plain.values())
            and all(lift in lit[k] and lit[k].replace(lift, "") == plain[k] for k in footage) and lit["compare"].count(lift) == 2
            and all(lit[k] == plain[k] for k in BRIGHT_BEATS if k not in footage)), {
        k: (plain.get(k, "")[-160:], lit.get(k, "")[-220:]) for k in BRIGHT_BEATS if k in ("full", "tighter", "card")}


@check
def brighten_lifts_the_picture_and_leaves_black_white_and_the_card_round_it():
    """Rendered: a full-screen shot of a black, a dark, a mid and a white bar. With brighten 1.3 black and white stay, dark and mid
    come up as the gamma says. In a framed card the picture is brighter while the card's edge and the backdrop stay as they were"""
    with tempfile.TemporaryDirectory() as tmp:
        root, t = game_world(tmp), Path(tmp)
        bars = root / "input" / "bars.mkv"                       # four flat bars across the 9:16 middle of the picture: Y 16, 50, 110, 235
        explainer.ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=1280x720:r=30:d=3,format=yuv420p,geq=lum='if(lt(X,540),16,if(lt(X,640),50,"
                          "if(lt(X,740),110,235)))':cb=128:cr=128,setparams=range=tv", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "4",
                          "-color_range", "tv", bars])
        encode, got = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "6"], {}
        for beat in ("full", "card"):
            for gamma in (None, 1.3):
                doc = t / "bars.json"
                doc.write_text(json.dumps({"title": "Bars", "voice": "am_puck", "lines": [{"say": "Some words here.", "beats": [
                    {"beat": beat, "file": "input/bars.mkv", "at": "0.5", **({"card_aspect": "16:9"} if beat == "card" else {})}]}]}), encoding="utf-8")
                slots = explainer.plan_slots(explainer.load_script(doc, root)["lines"], [0.0], 20, False)
                explainer.assign_motions(slots, "bars")
                explainer.assign_backgrounds(slots)
                explainer.plan_videos(slots)
                if gamma:
                    slots[0]["brighten"] = gamma
                out = t / f"{beat}{gamma}.mkv"
                explainer.render_segment(slots[0], out, encode)
                raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.3", "-i", str(out), "-frames:v", "1", "-vf", "extractplanes=y",
                                      "-f", "rawvideo", "-"], capture_output=True).stdout
                got[beat, gamma] = np.frombuffer(raw, np.uint8).reshape(1920, 1080).astype(float)
                box = slots[0]["visual"].get("frame")
    level = lambda g, x: float(got["full", g][900:1000, x - 20:x + 20].mean())
    want = lambda y: 16 + 219 * ((y - 16) / 219) ** (1 / 1.3)
    was, now = [[level(g, x) for x in (120, 400, 660, 960)] for g in (None, 1.3)]
    ox, oy, ow, oh = box["outer"]
    change = np.abs(got["card", 1.3] - got["card", None])
    inside = float(change[oy + oh // 2 - 40:oy + oh // 2 + 40, ox + ow // 2 - 60:ox + ow // 2 + 60].mean())
    outside = max(float(change[:oy - 60].mean()), float(change[oy + oh + 60:].mean()), float(change[oy + 2:oy + 5, ox + 80:ox + ow - 80].mean()))
    return (abs(now[0] - was[0]) <= 1 and abs(now[3] - was[3]) <= 1 and all(abs(now[i] - want(was[i])) <= 2 and now[i] > was[i] + 8 for i in (1, 2))
            and inside > 8 and outside < 0.6), (was, now, [want(y) for y in was], inside, outside)


@check
def brighten_is_a_number_over_1_and_make_short_hands_it_on():
    """brighten is over 1 and up to BRIGHTEN_MAX: words, true, 1, 0.8 and 9 stop the script and the message says what it takes. A
    script that make_short checks keeps it, and one without it has none"""
    with tempfile.TemporaryDirectory() as tmp:
        root, bad = game_world(tmp), {}
        lines = [shot(1), shot(3)], [shot(6)], [shot(9)], [shot(13)]
        for value in ("bright", True, 1, 0.8, 9):
            try:
                loaded(game_script(*lines, brighten=value), root)
                bad[str(value)] = ""
            except (explainer.ScriptError, make_short.ShortError) as e:
                bad[str(value)] = str(e)
        good, none = loaded(game_script(*lines, brighten=1.3), root), loaded(game_script(*lines), root)
    return (all("brighten" in why and "1.6" in why for why in bad.values()) and good["brighten"] == 1.3 and none["brighten"] is None), (
        bad, good["brighten"], none["brighten"])


def main():
    heavy.main_guard("seriestest.py")     # one heavy job at a time: it makes tiny videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
