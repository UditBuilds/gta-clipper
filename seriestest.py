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
    """series.json has tests, mystery, cars and npc; each gives every setting, with a value that is allowed, a banner
    explainer.py takes and words the facts check has no number to refuse in; series.py's own limits are explainer.py's and
    make_short.py's (it can't import them: it is standard library only)"""
    names = list(json.loads(series.SERIES_FILE.read_text(encoding="utf-8")))
    entries = {n: series.load_series(n) for n in names}
    banners = {n: explainer.parse_top_banner(e["top_banner"])[1] for n, e in entries.items()}
    numbers = {n: facts_file.numbers_in(e["top_banner"]["text"]) + facts_file.numbers_in(e["closing_line"])
               for n, e in entries.items()}
    return (names == ["tests", "mystery", "cars", "npc"] and not any(banners.values()) and not any(numbers.values())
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
    """a script of a made-up series that gives its own music_volume and length_s: --check prints all nine settings, each with
    its value and script, series or default; the made-up script that asked for nothing new gets none of it"""
    script = plain(series="mine", music_volume=1.3, length_s=[18, 40])
    with series_file(mine=SERIES), tempfile.TemporaryDirectory() as tmp:
        got = game_check(checktest.world(tmp), script)
    lines = [x.strip() for x in got["text"].splitlines()]
    want = {"top_banner": ('"I TESTED THIS"', "series"), "music": ("null", "series"), "music_volume": ("1.3", "script"),
            "length_s": ("[18, 40]", "script"), "payoff_flash_s": ("1.5", "series"),
            "closing_line": ('"Comment what I should test next."', "series"), "caption_style": ('"v4"', "series"),
            "game_music": ('"cut"', "series"), "game_shot_volume": ("1.0", "default")}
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
    quiet = all(not audio[round(a * rate) + 800:round(b * rate) - 800].any() for a, b, _ in up)      # 800: one frame
    said = [w for w in words for a, b, _ in up if w["start"] < b - 1 / 30 and a + 1 / 30 < w["end"]]
    joined = all(x["end"] == y["start"] for x, y in zip(slots, slots[1:])) and slots[0]["start"] == 0
    return ([round(b - a, 4) for a, b, _ in up] == [2.0, 1.5, 1.0, 3.0] and [s for *_, s in up] == [5.0, 7.0, 3.0, 16.0]
            and quiet and not said and joined and len(words) == 64 and len(slots) == 9
            and all(x["end"] <= y["start"] + 1e-9 for x, y in zip(words, words[1:]))
            and abs(len(audio) / rate - (64 * 0.25 + 4 * 0.12 + 7.5)) < 0.01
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


@check
def the_music_ducks_or_stops_under_a_game_audio_shot():
    """the music under a game-audio shot of 4-6 s: "duck" leaves it 8 dB under where it sits under the voice (it would rise 4 dB
    in any other pause of the voice), "cut" leaves nothing; before and after it is the same, sample for sample, as without
    the shot, from 0.16 s off its edges; with no such shot music_bed gives exactly what it did"""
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
    bed = {k: v[0] for k, v in got.items()}
    level = lambda how, a, b: tone_db(bed[how][int(a * rate):int(b * rate)], 900)
    said = level("none", 2, 3)
    edge = int(0.16 * rate)
    same = all(np.array_equal(bed["none"][:4 * rate - edge], bed[k][:4 * rate - edge])
               and np.array_equal(bed["none"][6 * rate + edge:], bed[k][6 * rate + edge:]) for k in ("duck", "cut"))
    return (np.array_equal(bed["none"], bed["plain"]) and got["none"][1] == got["plain"][1] and same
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
    script = game_script([shot(1)], [shot(2), shot(4)], [shot(6)], [shot(13), heard(16, 1.5, payoff=True)])
    with tempfile.TemporaryDirectory() as tmp:
        root = game_world(tmp)
        got = make_short.check_script(script, facts_file.load_facts(), {}, root=root)
        first, last = got["resolved"]["lines"][0]["beats"][0], got["resolved"]["lines"][-1]["beats"][-1]
        slots = timeline(loaded(script, root))[0]
    ends = [(round(s["start_s"], 2), round(s["frames"] / 30, 2)) for s in slots[-2:]]
    return (got["problems"] == [] and first["sound"] is True and "audio" not in first and first["seconds"] == 2.0
            and last["audio"] == "game" and last["follows"] is True and "min_seconds" not in last
            and ends == [(16.0, 1.5), (18.0, 1.5)] and explainer.game_shot_faults(slots) == []), (got["problems"], first, last, ends)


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
    cut = lambda x, y: sound[int(x * 48000):int(y * 48000)]
    tone = [round(tone_db(cut(x, y), TONE_HZ), 1) for x, y in ((a + 0.2, b - 0.2), (0.1, a - 0.2), (b + 0.2, len(sound) / 48000 - 0.2))]
    music = [round(tone_db(cut(x, y), 3000), 1) for x, y in ((a + 0.2, b - 0.2), (0.6, a - 0.2))]
    inside = [w for w in log["word_times"] if w["start_s"] < b - 0.04 and a + 0.04 < w["end_s"]]
    return (piece["seconds"] == 3.0 and tone[0] > max(tone[1:]) + 25
            and abs(piece["lufs"] + piece["gain_db"] - explainer.GAME_SHOT_LUFS + 6.02) < 0.1 and music[0] < music[1] - 15 and not inside
            and seen[1] > 0.02 and seen[2] > 0.02 and seen[0] < 0.005 and seen[3] < 0.005
            and log["game_shots"]["music"] == ["cut"] and log["game_shots"]["seconds"] == 3.0
            and [v.get("audio") for v in log["visuals"]].count("game") == 1
            and abs(log["durations"]["video_s"] - log["durations"]["voice_s"]) < 0.1), (piece, tone, music, inside, seen, log["game_shots"])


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
        paid = game_check(root, game_script([shot(1)], *rest, length_s=[18, 60], **banner))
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


def main():
    heavy.main_guard("seriestest.py")     # one heavy job at a time: it makes tiny videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
