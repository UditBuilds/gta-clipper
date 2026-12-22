"""Checks for the four stops on a finished Short's picture (stops.py, Dec 22): a blurred subtitle band you can see, black bars, the
game's red "wasted" screen, an almost black first picture; the script's one override; and make_short.py acting on them.

The videos are made here with ffmpeg, the blurred band by explainer.py's own filters. The checks tagged "gta" only read the
owner's recordings and posted Shorts.

Usage:  .venv-tts\\Scripts\\python.exe stopstest.py
"""
import contextlib
import functools
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import explainer
import heavy
import make_short
import previewtest
import shorttest
import stops
import testkit

CHECKS = []
HERE = Path(make_short.__file__).resolve().parent
_MADE = tempfile.TemporaryDirectory()
TEXTURE = "color=c=0x707070:s={s}:r=30:d={d},noise=alls=70:allf=t+u"             # fine detail everywhere, as grass or a city has


def check(fn):
    CHECKS.append(fn)
    return fn


@functools.cache
def video(name, graph, seconds=2.0):
    """A 1080x1920, 30 fps file whose picture is `graph` (a filter graph that ends in [v])."""
    out = Path(_MADE.name) / f"{name}.mp4"
    explainer.ffmpeg(["-filter_complex", graph, "-map", "[v]", "-t", f"{seconds:g}", "-r", "30", "-c:v", "libx264", "-preset", "ultrafast",
                      "-crf", "18", "-pix_fmt", "yuv420p", out])
    return out


def tall(d=2.0):
    return TEXTURE.format(s="1080x1920", d=d)


def wide(d=2.0):
    return TEXTURE.format(s="1920x1080", d=d)


def band(source, hide=True, tail=None):
    """A recording's shot as the renderer draws it, with or without hide_subtitles' blurred band."""
    before, name = explainer.source_graph({"visual": {"kind": "video", **({"hide_subtitles": True} if hide else {})}}, source="[src0]")
    return f"{source}[src0];{before}{name}{tail or explainer.video_filter()}[v]"


def shot(seconds=2.0, start=0.0, **more):
    return {"line": 1, "source": "input/x.webm@0:01.0", "start_s": start, "seconds": seconds, "layout": "full", **more}


HIDDEN = {"hide_subtitles": True}


def names(path, visuals=None):
    """The stops a file is stopped for."""
    return sorted({f["stop"] for f in stops.look(path, visuals) if not f.get("short")})


@check
def a_blurred_subtitle_band_you_can_see_stops():
    """hide_subtitles' band over a detailed picture is found, by the log's word on the shot and by the pixels alone, with the seconds
    it is there; the same shot without it, or with "tighter" (which draws none), is not, nor is something smooth that passes that row
    for half a second"""
    d = 2.0
    blurred, plain = video("blurred", band(wide(d))), video("plain", band(wide(d), hide=False))
    first = "color=c=0x707070:s=1080x1920:r=30:d=1,noise=alls=70:allf=t+u,setsar=1[a];"
    later = video("later", first + band(wide(1.0)).replace("[v]", "[b]") + ";[a][b]concat=n=2:v=1[v]")
    found = [f for f in stops.look(later, [shot(1.0), shot(1.0, 1.0, **HIDDEN)]) if f["stop"] == "blur"]
    edge = video("edge", f"{tall()},drawbox=0:{stops.BAND_ROW}:1080:540:color=0x606060:t=fill:enable='between(t,0.6,1.2)'[v]")
    got = {"log": names(blurred, [shot(**HIDDEN)]), "pixels": names(blurred), "pixels, a log that says none": names(blurred, [shot()]),
           "plain": names(plain, [shot()]), "plain, no log": names(plain), "tighter": names(plain, [shot(tighter=1.4, **HIDDEN)])}
    ok = (got == {"log": ["blur"], "pixels": ["blur"], "pixels, a log that says none": ["blur"], "plain": [], "plain, no log": [], "tighter": []}
          and names(edge, [shot()]) == [] and len(found) == 1 and abs(found[0]["from_s"] - 1.0) < 0.25 and found[0]["to_s"] > 1.8 and "tighter" in found[0]["what"])
    return ok, (got, found)


@check
def a_band_on_a_card_or_in_a_lock_on_is_found_too():
    """the band moves with the picture: on a card it sits inside the card, in a lock-on it is wherever the zoom puts it; the log says
    the shot has one, and it stops the Short there too"""
    before, name = explainer.source_graph({"visual": {"kind": "video", **HIDDEN}}, source="[src0]")
    card = (f"{wide()}[src0];color=c=0x303030:s=1080x1920:r=30:d=2[bg];{before}{name}crop=1080:1080,scale=880:880[card];"
            "[bg][card]overlay=100:520[v]")
    lock = band(wide(), tail="crop=404:718:758:250,scale=1080:1920,setsar=1")
    got = {"card": names(video("card", card), [shot(**{**HIDDEN, "layout": "framed", "card_aspect": "1:1"})]),
           "lock-on": names(video("lock", lock), [shot(lock={"zoom": 1.5}, **HIDDEN)])}
    return got == {"card": ["blur"], "lock-on": ["blur"]}, got


@check
def a_band_nobody_can_see_does_not_stop():
    """over a smooth picture (a dark road, fog) the band changes nothing you can see, so it is no stop, whatever the log says"""
    smooth = "gradients=s=1920x1080:r=30:d=2:c0=0x405060:c1=0x607080:speed=0.01"
    got = names(video("smooth", band(smooth)), [shot(**HIDDEN)])
    return got == [], got


def barred(seconds, box, start=0.0, length=None, colour="black"):
    """The detailed picture with black boxes (x:y:w:h) over it from start to start + seconds."""
    draw = "".join(f",drawbox={b.replace(':', ':')}:color={colour}:t=fill:enable='between(t,{start},{start + seconds - 0.001})'" for b in box)
    return f"{tall(length or 2.0)}{draw}[v]"


@check
def black_bars_at_any_edge_stop():
    """bars at the top and bottom (the game's crash camera), at one edge only, at the sides, and 16:9 in a 9:16 frame: each is found,
    with its edge and thickness, for the seconds it is there"""
    boxes = {"crash": ["0:0:1080:100", "0:1820:1080:100"], "bottom": ["0:1905:1080:15"], "sides": ["0:0:40:1920", "1040:0:40:1920"],
             "wide": ["0:0:1080:656", "0:1264:1080:656"]}
    got = {k: [f for f in stops.look(video(f"bars-{k}", barred(1.0, b, 0.5))) if f["stop"] == "bars"] for k, b in boxes.items()}
    edges = {k: sorted({e for f in v for e in f["edges"]}) for k, v in got.items()}
    crash = got["crash"][0] if got["crash"] else {}
    ok = (edges == {"crash": ["bottom", "top"], "bottom": ["bottom"], "sides": ["left", "right"], "wide": ["bottom", "top"]}
          and abs(crash["from_s"] - 0.5) < 0.25 and abs(crash["to_s"] - 1.5) < 0.25 and "100 px" in crash["what"])
    return ok, got


@check
def dark_pictures_that_are_not_bars_do_not_stop():
    """a black ceiling with the game's thin compass line under it, a night sky over an uneven skyline, a dark red strip, a wholly
    black moment and a card on a black screen are no bars; one that slides off within half a second is only mentioned, and one in a single picture isn't"""
    dark = "color=c=black:s=1080x1920:r=30:d=2"
    line = f"{dark},drawbox=0:60:1080:4:color=0x909090:t=fill,drawbox=0:900:1080:1020:color=0x707070:t=fill[v]"
    steps = "".join(f",drawbox={x * 120}:{300 + (x * 97) % 260}:120:1700:color=0x506070:t=fill" for x in range(9))
    red = barred(2.0, ["0:1780:1080:140"], colour="0x380010")
    got = {"compass": names(video("compass", line)), "skyline": names(video("skyline", f"{dark}{steps}[v]")), "red strip": names(video("red", red)),
           "black": [n for n in names(video("black", f"{tall()},drawbox=0:0:1080:1920:color=black:t=fill:enable='between(t,1,1.9)'[v]"))]}
    brief = stops.look(video("brief", barred(0.4, ["0:0:1080:60"], 0.5)))
    got["one picture"] = stops.look(video("one", barred(0.1, ["0:0:1080:60"], 0.55)))
    ok = (got["one picture"] == [] and not any("bars" in v for v in got.values()) and [f["stop"] for f in brief if not f.get("short")] == []
          and [f["stop"] for f in brief if f.get("short")] == ["bars"])
    return ok, (got, brief)


WASTED = "colorchannelmixer=rr=0.9:rg=0:rb=0:gr=0.05:gg=0:gb=0:br=0.35:bg=0:bb=0"         # the game's crimson over everything


@check
def the_games_wasted_screen_stops():
    """the crimson picture with "wasted" across it and the red word on black are found; an orange fire, a pink sunset sky and a red
    car filling a third of the picture are not"""
    font = str(explainer.CHUNKY_FILE).replace("\\", "/").replace(":", "\\:")
    word = lambda colour: f"drawtext=fontfile='{font}':text='wasted':fontcolor={colour}:fontsize=330:x=(w-text_w)/2:y=(h-text_h)/2"
    made = {"wasted": f"{tall()},{WASTED},{word('white')}[v]", "on black": f"color=c=black:s=1080x1920:r=30:d=2,{word('0xBE283C')}[v]",
            "fire": f"{tall()},colorchannelmixer=rr=1.2:gg=0.55:bb=0.1[v]", "sunset": f"{tall()},colorchannelmixer=rr=1.3:gg=0.95:bb=1.05[v]",
            "red car": f"{tall()},drawbox=100:700:880:700:color=0xA00020:t=fill[v]"}
    got = {k: "wasted" in names(video(f"w-{k.replace(' ', '')}", g)) for k, g in made.items()}
    return got == {"wasted": True, "on black": True, "fire": False, "sunset": False, "red car": False}, got


@check
@testkit.needs("gta")
def the_real_wasted_screen_stops():
    """the owner's own deaths, through the renderer's own full-screen filter and grade: the crimson screen and the red word on black
    are found, and the seconds before it are not (it only reads the recordings)"""
    folder, got = make_short.GTA_ROOT / "input", {}
    for stem, before, at in (("Grand Theft Auto VI_20261119135610", 184.0, 194.5), ("Grand Theft Auto VI_20261128133525", 438.0, 443.5)):
        path = next((p for ext in ("webm", "mp4") for p in [folder / f"{stem}.{ext}"] if p.is_file()), None)
        if path is None:
            continue
        for what, t in (("before", before), ("wasted", at)):
            out = Path(_MADE.name) / f"real-{stem[-6:]}-{what}.mp4"
            explainer.ffmpeg([*explainer.source_args(path), "-ss", f"{t}", "-t", "1.2", "-i", path, "-an", "-vf", explainer.video_filter(grade=True),
                              "-t", "1.2", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", out])
            got[stem[-6:], what] = "wasted" in names(out)
    return len(got) >= 2 and all(v is (k[1] == "wasted") for k, v in got.items()), got


@check
def an_almost_black_first_picture_stops():
    """a first picture that is black but for one light is found, though it gets bright 0.3 s later; a dark one you can read (a third
    of it lit) and a dark picture later on are not; bars round a bright picture don't make it dark"""
    dark = "color=c=black:s=1080x1920:r=30:d=2"
    light = "drawbox=900:700:180:300:color=0xC05020:t=fill"
    made = {"light": f"{dark},{light}[v]", "brief": f"{tall()}[a];{dark},{light}[b];[a][b]overlay=enable='lt(t,0.3)'[v]",
            "readable": f"{dark},drawbox=0:800:1080:640:color=0x707070:t=fill[v]",
            "later": f"{tall()}[a];{dark}[b];[a][b]overlay=enable='gt(t,1)'[v]"}
    got = {k: "dark_start" in names(video(f"d-{k}", g)) for k, g in made.items()}
    boxed = "dark_start" in names(video("bars-wide0", barred(2.0, ["0:0:1080:800", "0:1120:1080:800"])))
    return got == {"light": True, "brief": True, "readable": False, "later": False} and not boxed, (got, boxed)


@check
@testkit.needs("gta")
def no_posted_short_starts_too_dark():
    """DARK_START is over the darkest first picture of every Short the owner posted, a meme's inside its black frame, with room to
    spare (it only reads them)"""
    shares = stops.posted_starts()
    worst = max((s for _, s in shares), default=1.0)
    return len(shares) >= 12 and worst <= stops.DARK_START - 0.04, sorted(shares, key=lambda x: -x[1])[:4]


@check
def a_good_picture_passes_all_four():
    """a detailed, bright, full-screen picture has none of them, and neither has one with captions and a card"""
    font = str(explainer.CHUNKY_FILE).replace("\\", "/").replace(":", "\\:")
    made = (f"{tall()},gblur=sigma=20[bg];{tall()},scale=880:880[card];[bg][card]overlay=100:420,drawtext=fontfile='{font}':text='LOOK AT THIS':"
            "fontcolor=white:borderw=12:fontsize=110:x=(w-text_w)/2:y=1220[v]")
    got = [stops.look(video("good", f"{tall()}[v]"), [shot()]), stops.look(video("goodcard", made), [shot(layout="framed", card_aspect="1:1")])]
    return got == [[], []], got


def run(tmp, found, given=None, **more):
    """make_short on a script whose finished picture has these stops ({name: seconds})."""
    look = lambda path, visuals=None: [{"stop": k, "from_s": a, "to_s": b, "what": f"{k} seen"} for k, (a, b) in found.items()]
    return shorttest.gameplay_run(tmp, script=given or previewtest.script(rumour=False), look=look, **more)


@check
def a_stop_makes_the_short_not_ready():
    """make_short.py: any of the four is NOT READY with its second and what was seen, in the log and the note, for a real render and a
    preview; a finished video that can't be read is NOT READY too"""
    def broken(path, visuals=None):
        raise stops.StopsError("ffmpeg can't read it")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        one = {k: run(t / k, {k: (1.0, 2.0)}) for k in stops.STOPS}
        clean = run(t / "clean", {})
        pre = previewtest.preview(t / "pre", previewtest.script(rumour=False), look=lambda p, v=None: [
            {"stop": "bars", "from_s": 1.0, "to_s": 2.0, "what": "bars seen"}])
        bad = shorttest.gameplay_run(t / "bad", script=previewtest.script(rumour=False), look=broken)
        note = (one["bars"]["out"] / "NOT READY.txt").read_text(encoding="utf-8")
    ok = (all(not r["ready"] and f"{k} seen" in r["why"] and "0:01.0" in r["why"] for k, r in one.items()) and clean["ready"]
          and "bars seen" in note and not pre["ready"] and "bars seen" in " ".join(pre["needs"]["stops"])
          and not bad["ready"] and "can't read it" in bad["why"])
    return ok, ({k: (r["error"], r["why"][:120]) for k, r in one.items()}, clean["why"], pre["needs"], bad["why"][:200])


@check
def a_script_may_override_one_stop_with_a_reason():
    """"stop_override": {"stop", "why"}: that stop is a flag with the reason, in the log too; the others still stop; one that names no
    stop, gives no reason, or asks for more than one is refused before anything renders; explainer.py never gets the key"""
    over = lambda **kw: previewtest.script(rumour=False, stop_override=kw)
    why = "the crash camera's own bars: they frame the jump"
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        good = run(t / "a", {"bars": (3.0, 5.0)}, over(stop="bars", why=why))
        log = json.loads((good["out"] / "log.json").read_text(encoding="utf-8")) if good["out"] else {}
        other = run(t / "b", {"bars": (3.0, 5.0), "blur": (0.0, 1.0)}, over(stop="bars", why=why))
        refused = [run(t / f"c{n}", {}, previewtest.script(rumour=False, stop_override=raw)) for n, raw in enumerate((
            {"stop": "bars", "why": " "}, {"stop": "bars"}, {"stop": "everything", "why": why}, {"stop": ["bars", "blur"], "why": why},
            "bars", True, [{"stop": "bars", "why": why}, {"stop": "blur", "why": why}], {"stop": "bars", "why": why, "also": "blur"}))]
    ok = (good["ready"] and "FLAG" in good["why"] and why in good["why"] and "stop_override" not in good["rendered"][0]
          and (log.get("stops") or {}).get("override") == {"stop": "bars", "why": why}
          and not other["ready"] and "blur seen" in other["why"].split("FLAG")[0] + other["why"]
          and all(r["error"] and "stop_override" in r["error"] and not r["rendered"] for r in refused))
    return ok, (good["error"], good["why"], log.get("stops"), other["why"], [r["error"] for r in refused])


@check
def check_warns_about_a_band_and_the_old_examples_still_work():
    """--check warns that a shot with hide_subtitles and no "tighter" will have the blurred band (it can't see the picture yet); no
    script in examples is refused for it or needs a new key, and stops.examples() lists the ones that would draw one"""
    plain = {"visuals": [shot(), shot(tighter=1.4, **HIDDEN)]}
    text = stops.warnings({"visuals": [shot(), shot(**HIDDEN)]})
    listed = {Path(p).name for p in stops.examples(HERE / "examples")}
    bad = {}
    for path in sorted((HERE / "examples").rglob("*.json")):
        given = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(given, dict) and "lines" in given:
            wrong = stops.override_of(given)[1]
            if wrong:
                bad[path.name] = wrong
    ok = (len(text) == 1 and "tighter" in text[0] and stops.warnings(plain) == [] and bad == {}
          and "2026-12-22-film-the-cops.json" not in listed and "2026-12-22-cops-hunting-a-fox.json" in listed)
    return ok, (text, sorted(listed), bad)


@check
def check_does_not_warn_about_a_shot_that_is_framed_tighter():
    """the log --check estimates (make_short.planned_log) says which shots are "tighter", as a finished log.json does: a shot with
    hide_subtitles and "tighter" is no warning, the same shot without it is one"""
    said = {}
    with tempfile.TemporaryDirectory() as t:
        file = Path(t) / "input" / "a.mp4"
        file.parent.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=2560x1440:d=6:r=5", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", str(file)], check=True)
        for name, more in (("tighter", {"tighter": 1.4, "focus": [0.5, 0.4]}), ("band", {})):
            beat = {"beat": "full", "file": "input/a.mp4", "at": "0:01.0", "seconds": 2.0, **HIDDEN, **more}
            lines = [{"say": "One shot with words under it.", "beats": [beat]}, {"say": "And the same one again.", "beats": [{**beat, "at": "0:03.0"}]}]
            got = make_short.planned_log({"title": "A made-up title", "lines": lines}, Path(t), 4.0)
            said[name] = (len(got["visuals"]), stops.warnings(got))
    return (said["tighter"][1] == [] and said["tighter"][0] >= 2 and len(said["band"][1]) == 1), said


@check
def the_reasons_are_one_line_a_stop():
    """a band in six shots is one reason with every stretch of seconds in it, not six"""
    found = [{"stop": "blur", "from_s": float(k), "to_s": k + 0.5, "what": "a band"} for k in range(6)] + [
        {"stop": "bars", "from_s": 1.0, "to_s": 2.0, "what": "black bars: top 100 px"}]
    bad, flags = stops.verdict(found)
    return (len(bad) == 2 and flags == [] and "0:00.0-0:00.5" in bad[0] and "0:05.0-0:05.5" in bad[0] and "top 100 px" in bad[1]), (bad, flags)


@check
def the_command_only_reads():
    """stops.py FOLDER ...: prints each stop with its seconds and says STOP or OK, exits 1 when any stops, 2 when a file can't be read,
    and leaves every file as it was"""
    class Screen(io.StringIO):
        def reconfigure(self, **kw):
            pass

    def call(*args):
        screen = Screen()
        with contextlib.redirect_stdout(screen), contextlib.redirect_stderr(screen):
            return stops.main([str(a) for a in args]), screen.getvalue()
    with tempfile.TemporaryDirectory() as t:
        for name, made, visuals in (("bad", video("blurred", band(wide(2.0))), [shot(**HIDDEN)]), ("good", video("good", f"{tall()}[v]"), [shot()])):
            folder = Path(t) / name
            folder.mkdir()
            (folder / "short.mp4").write_bytes(Path(made).read_bytes())
            (folder / "log.json").write_text(json.dumps({"visuals": visuals}), encoding="utf-8")
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(t).rglob("*") if p.is_file()}
        got = [call(Path(t) / "bad", Path(t) / "good"), call(Path(t) / "good"), call(Path(t) / "none")]
        same = before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(t).rglob("*") if p.is_file()}
    ok = ([c for c, _ in got] == [1, 0, 2] and "STOP" in got[0][1] and "blur" in got[0][1] and "OK" in got[1][1] and same)
    return ok, (got, same)


def main():
    heavy.main_guard("stopstest.py")      # one heavy job at a time: it makes videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
