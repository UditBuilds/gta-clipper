"""Checks for the series templates and what came with them (Dec 16): series.json's settings and where each came from, the
game-audio shots, the owner's map approvals, and --check's opening report.

Everything is made up: tiny videos and tones from ffmpeg in a temporary folder, a made-up index, bank and footage record. No
Ollama, no Whisper, nothing under C:\\AI\\gta; only the checks tagged "kokoro" use the voice.

Usage:  .venv-tts\\Scripts\\python.exe seriestest.py
"""
import contextlib
import json
import sys
import tempfile
from pathlib import Path

import checktest
import explainer
import facts as facts_file
import heavy
import make_short
import series
import shorttest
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
        got = checktest.run_check(checktest.world(tmp), script)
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
                got[name] = checktest.run_check(root, plain(**script))
        ends = plain(length_s=[18, 60])
        ends["lines"][-1] = dict(ends["lines"][-1], say="And that is it. {closing_line}")
        got["no closing"] = checktest.run_check(root, ends)
        with series_file(mine=SERIES, other={"nonsense": 1}):
            fine = checktest.run_check(root, plain(series="mine"))
        with series_file(mine=SERIES):
            series.SERIES_FILE.write_text("{", encoding="utf-8")
            got["broken"] = checktest.run_check(root, plain(series="mine"))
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
        fits, short = (checktest.run_check(root, plain(series=n)) for n in ("short", "long"))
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


def main():
    heavy.main_guard("seriestest.py")     # one heavy job at a time: it makes tiny videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
