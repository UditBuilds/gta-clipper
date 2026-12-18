"""Checks for footage by series (Dec 17, Part C of the build day): bank.py tags (series_tags.py), the dark-but-real rule, the
owner's PS5 screenshots as marks, day_scan.py scout --series and the cross-day set page.

Everything is made up in a temporary folder: a bank, an index with its sheets (tiny pictures from ffmpeg), screenshots' names.
No Ollama, no Whisper, nothing under C:\\AI\\gta.

Usage:  .venv-tts\\Scripts\\python.exe tagtest.py
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import cut_pack
import explainer
import heavy
import safety
import scout
import series_tags
import testkit

CHECKS = []
HERE = Path(__file__).resolve().parent
DAY1, DAY2 = "Grand Theft Auto VI_20261216120000", "Grand Theft Auto VI_20261217030000"


def check(fn):
    CHECKS.append(fn)
    return fn


def picture(path, source):
    """A sheet: a 2x2 tile of 320x180 frames, from an ffmpeg source."""
    path.parent.mkdir(parents=True, exist_ok=True)
    explainer.ffmpeg(["-f", "lavfi", "-i", source, "-frames:v", "1", "-q:v", "3", path])


DAYLIGHT = "testsrc2=s=640x360:r=1"
NIGHT = "testsrc2=s=640x360:r=1,lutyuv=y='val*0.18':u=128:v=128"     # dark, with every line of the picture still in it
BLACK = "color=c=0x060606:s=640x360:r=1"


def moment(stem, a, b, **more):
    base = {"id": f"{stem[-12:-6]}-{stem[-6:]}-{int(a):04d}", "video": stem, "path": f"C:\\made-up\\{stem}.webm", "start_s": a,
            "end_s": b, "shelf": "list", "main": "calm", "kinds": [], "category": "driving", "payoff": {"tier": 0, "why": "none"},
            "label": {"text": "Player drives down a road.", "line": "Player drives down a road.", "note": ""}, "events": [],
            "questions": [], "subtitles": False, "status": "new", "pictures": [{"t": a + 1, "sheet": f"f_{int(a) * 1000:09d}.jpg", "frame": 0}]}
    return {**base, **more}


def world(tmp, moments=None, sheets=None, lines=None):
    """A made-up C:\\AI\\gta: bank\\content_bank.json, library\\<stem>\\index.json and its sheets."""
    root = Path(tmp) / "gta"
    moments = moments or [
        moment(DAY1, 0, 10, shelf="proof", category="discovery", questions=[{"id": "q1", "kind": "experiment", "question": "Does a bomb blow up a pump?"}]),
        moment(DAY1, 12, 24, kinds=["reaction"], main="reaction", subtitles=True),
        moment(DAY1, 30, 40, label={"text": "Player inspects orange sports car at auction lot.", "line": "", "note": ""}),
        moment(DAY1, 42, 54, shelf="action", main="crash", kinds=["crash"], payoff={"tier": 3, "why": "a crash seen in its own frames"}),
        moment(DAY1, 60, 70),
        moment(DAY2, 0, 12, status="posted", kinds=["reaction"]),       # dark, and someone reacts
        moment(DAY2, 18, 30, main="discovery", kinds=["discovery"]),
        moment(DAY2, 36, 42, label={"text": "A loading screen.", "line": "", "note": ""}),
    ]
    sheets = sheets or {DAY1: {t: DAYLIGHT for t in (0, 12, 30, 42, 60)}, DAY2: {0: NIGHT, 18: NIGHT, 36: BLACK}}
    for stem, at in sheets.items():
        for t, source in at.items():
            picture(root / "library" / stem / "frames" / f"f_{int(t) * 1000:09d}.jpg", source)
        (root / "library" / stem / "index.json").write_text(json.dumps({
            "profile": {"name": "gta6_bigmap"}, "every": 6.0,
            "sheets": [{"t": float(t), "activity": "on_foot", "notable": (lines or {}).get((stem, t), "Player walks.")} for t in at],
            "segments": [{"activity": "on_foot", "start_s": 0.0, "end_s": 80.0, "notable": []}]}), encoding="utf-8")
    (root / "bank").mkdir(parents=True, exist_ok=True)
    (root / "bank" / "content_bank.json").write_text(json.dumps({
        "built": "2026-12-17T20:00:00", "library": str(root / "library"), "moments": moments,
        "recordings": [{"stem": DAY1, "duration_s": 80.0}, {"stem": DAY2, "duration_s": 60.0}]}), encoding="utf-8")
    return root


def fingerprint(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


def tagged(data, at):
    return next(m for m in data["moments"] if m["start_s"] == at[1] and m["video"] == at[0])


@check
def tags_reads_the_bank_and_the_index_and_writes_only_its_own_file():
    """bank.py tags (series_tags.command) on a made-up C:\\AI\\gta: series_tags.json is written, every moment in it, and not one
    other file is new, gone or changed (by their bytes)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        before = fingerprint(root)
        data = series_tags.command(root / "bank", root / "library", screens=[Path(tmp) / "none"], log=lambda *a: None)
        after = fingerprint(root)
        written = json.loads((root / "bank" / "series_tags.json").read_text(encoding="utf-8"))
    after.pop(str(Path("bank") / "series_tags.json"), None)
    return (before == after and len(written["moments"]) == 8 and written["counts"] == data["counts"]
            and set(written["counts"]) == set(series_tags.SERIES)), (set(before) ^ set(after), written["counts"])


@check
def each_series_gets_its_moments_with_reasons():
    """the proof shelf and a shot-list question: tests; someone reacts and subtitles: npc; a sports car at an auction, walked round:
    cars; a crash with a payoff of 3/3 on the action shelf: meme (and tests: a result on screen); a dark find with detail: mystery;
    a calm daylight drive: nothing; every tag has its reasons"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        data = series_tags.build(root / "bank", root / "library", [], log=lambda *a: None)
    got = {(m["video"], m["start_s"]): m["series"] for m in data["moments"]}
    return (set(got[(DAY1, 0)]) == {"tests"} and "Does a bomb" in " ".join(got[(DAY1, 0)]["tests"])
            and set(got[(DAY1, 12)]) == {"npc"} and len(got[(DAY1, 12)]["npc"]) == 2
            and set(got[(DAY1, 30)]) == {"cars"} and len(got[(DAY1, 30)]["cars"]) == 2
            and set(got[(DAY1, 42)]) == {"meme", "tests"} and got[(DAY1, 60)] == {}
            and set(got[(DAY2, 18)]) == {"mystery"} and "dark with detail" in got[(DAY2, 18)]["mystery"][0]
            and all(why for s in got.values() for why in s.values())), got


@check
def dark_with_detail_is_night_and_dark_and_flat_is_black():
    """the sheets' light: a night picture (every line still in it, 0.18 as bright) is dark and not black; a near-black flat one is
    black; daylight is neither. A night moment where someone reacts is a mystery candidate, a black one never (Dec 17, on the
    real bank: dark and calm alone was 296 moments)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        data = series_tags.build(root / "bank", root / "library", [], log=lambda *a: None)
    light = {k: tagged(data, k)["light"] for k in ((DAY1, 60), (DAY2, 0), (DAY2, 36))}
    day, night, black = light[(DAY1, 60)], light[(DAY2, 0)], light[(DAY2, 36)]
    return (not day["dark"] and not day["black"] and night["dark"] and not night["black"] and night["detail"] >= series_tags.DETAIL
            and black["dark"] and black["black"] and "mystery" not in tagged(data, (DAY2, 36))["series"]
            and "mystery" in tagged(data, (DAY2, 0))["series"]), light


@check
def a_screenshot_is_placed_in_the_recording_that_holds_its_time():
    """a PS5 screenshot's name says when it was taken; a recording's name when it ended: one taken 30 s before DAY1 ended is at
    its 50.0 s (80 s long) and marks the moment there; one taken while nothing was recording is listed, placed nowhere, with
    why; a file that isn't a picture is left out"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        shots = Path(tmp) / "Screenshots"
        shots.mkdir()
        for name in ("Grand Theft Auto VI_20261216115930.jpg", "Grand Theft Auto VI_20261215090000.jpg", "notes_20261216115930.txt"):
            (shots / name).write_bytes(b"x")
        data = series_tags.build(root / "bank", root / "library", [shots], log=lambda *a: None)
    placed = {Path(s["file"]).name: s for s in data["screenshots"]}
    marked = tagged(data, (DAY1, 42))["marks"]
    return (len(placed) == 2 and placed["Grand Theft Auto VI_20261216115930.jpg"]["in"] == DAY1
            and placed["Grand Theft Auto VI_20261216115930.jpg"]["second"] == 50.0
            and placed["Grand Theft Auto VI_20261215090000.jpg"]["in"] is None and placed["Grand Theft Auto VI_20261215090000.jpg"]["why"]
            and marked == ["your screenshot at 0:50.0 (Grand Theft Auto VI_20261216115930.jpg)"]), (data["screenshots"], marked)


@check
def scout_shows_the_owner_marks_and_the_series_in_a_file_and_in_a_cut_of_it():
    """scout.tag_marks: a recording's screenshot and series lines in its own seconds; for a cut of it that starts at 40 s, the
    same in the cut's seconds (the screenshot at 0:10, scout's m:ss); with no series_tags.json, nothing (a scout made before stays
    done)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        shots = Path(tmp) / "Screenshots"
        shots.mkdir()
        (shots / "Grand Theft Auto VI_20261216115930.jpg").write_bytes(b"x")
        bare = scout.tag_marks(DAY1, 80.0, {"kind": "recording"}, root)
        series_tags.command(root / "bank", root / "library", [shots], log=lambda *a: None)
        own = scout.tag_marks(DAY1, 80.0, {"kind": "recording"}, root)
        cut = scout.tag_marks("Grand Theft Auto VI_20261216115959", 30.0, {"kind": "cut", "recording": DAY1, "from_s": 40.0}, root)
    return (bare == {} and own["owner"][0].startswith("0:50: your PS5 screenshot") and len(own["series"]) == 4
            and cut["owner"][0].startswith("0:10: your PS5 screenshot") and len(cut["series"]) == 1
            and cut["series"][0].startswith("0:02-0:14: tests")), (bare, own, cut)


@check
def scout_series_keeps_only_the_files_with_that_series():
    """scout --series cars: of the day's two files only the one with a cars moment is kept, the other is a note; with no
    series_tags.json, or a series that isn't one, it stops before anything is written"""
    files = [{"stem": DAY1, "path": f"C:\\made-up\\{DAY1}.webm", "length": 80.0}, {"stem": DAY2, "path": f"C:\\made-up\\{DAY2}.webm", "length": 60.0}]
    errors = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        for name, why in (("no tags", "cars"), ("wrong", "carz")):
            if name == "wrong":
                series_tags.command(root / "bank", root / "library", [Path(tmp) / "none"], log=lambda *a: None)
            try:
                errors[name] = scout.by_series(files, why, root)
            except cut_pack.PackError as e:
                errors[name] = f"PackError: {e}"
        keep, notes = scout.by_series([dict(f, path=str(root / "input" / Path(f["path"]).name)) for f in files], "cars", root)
    return ([f["stem"] for f in keep] == [DAY1] and len(notes) == 1 and DAY2 in notes[0] and "bank.py tags" in errors["no tags"]
            and "one of" in errors["wrong"]), (keep, notes, errors)


@check
def a_set_page_lists_every_moment_of_a_series_on_every_day():
    """day_scan.py set mystery: index.html and set.md in the review folder list the mystery moments of both days with their
    reasons and pictures (copied beside the page), the posted one faded; it refuses a folder in the repo or the owner's"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        series_tags.command(root / "bank", root / "library", [Path(tmp) / "none"], log=lambda *a: None)
        code = scout.set_command("mystery", root=root, log=lambda *a: None)
        folder = root / "review" / "sets" / "mystery"
        page = (folder / "index.html").read_text(encoding="utf-8") if (folder / "index.html").is_file() else ""
        md = (folder / "set.md").read_text(encoding="utf-8") if (folder / "set.md").is_file() else ""
        pics = sorted(p.name for p in (folder / "pics").glob("*.jpg")) if (folder / "pics").is_dir() else []
        refused = [scout.set_command("mystery", out=str(where), root=root, log=lambda *a: None) for where in (HERE / "x", root / "input" / "x")]
        wrong = scout.set_command("ghosts", root=root, log=lambda *a: None)
    return (code == 0 and page.count("<article") == 2 and 'class="posted"' in page and "dark with detail" in page
            and md.count("- `") == 2 and len(pics) == 2 and refused == [2, 2] and wrong == 2), (code, page[:300], md, pics, refused)


def night_recording(tmp):
    """A made-up recording: 0-6 s a night picture (every line of it there, 0.3 as bright), 6-12 s black (a fade), 12-18 s a bright
    picture (a loading screen's artwork would be one), with a tone."""
    path = Path(tmp) / "night.mkv"
    explainer.ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=6,lutyuv=y='16+(val-16)*0.3'", "-f", "lavfi", "-i",
                      "color=c=0x101010:s=640x360:r=30:d=6", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=6", "-f", "lavfi", "-i",
                      "sine=f=300:d=18", "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]", "-map", "3:a",
                      "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", path])
    return path


def says(a, b, **answer):
    return {"from_s": a, "to_s": b, "every_s": 1.0, "file": "", "error": None,
            "answer": {"note": "x", **{k: False for k in safety.WHAT}, **{k: False for k in safety.SEEN}, **answer}}


@check
def night_gameplay_is_not_a_loading_or_black_screen():
    """safety.dark_gameplay on a made-up recording: its night seconds are dark with detail; its black seconds, its bright
    seconds and a stretch running from night into black are not. dark_not_black takes the question's "loading or black" off a
    night sheet only (with a flag giving the numbers), and leaves a black sheet's, a bright one's and every other answer as they
    were; safety.found, which /launch reads, still says what the model said"""
    import safety
    with tempfile.TemporaryDirectory() as tmp:
        path = night_recording(tmp)
        got = {k: safety.dark_gameplay(path, a, b) for k, (a, b) in {"night": (1, 5), "black": (7, 11), "bright": (13, 17),
                                                                     "into black": (3, 9)}.items()}
        sheets = [says(1, 5, loading_or_black=True), says(7, 11, loading_or_black=True), says(13, 17, loading_or_black=True),
                  says(1, 5, loading_or_black=True, phone_screen=True)]
        after, flags = safety.dark_not_black(sheets, path)
    blocks = [[what for _, _, what in safety.found([s], safety.BLOCKING)] for s in after]
    return (got["night"] and all(m < safety.DARK_LUMA and d >= safety.DETAIL for _, m, d in got["night"])
            and got["black"] is None and got["bright"] is None and got["into black"] is None
            and blocks == [[], ["loading or black screen"], ["loading or black screen"], ["phone on screen"]]
            and len(flags) == 2 and all("DARK, NOT BLACK" in f for f in flags)
            and [w for _, _, w in safety.found(sheets[:1], safety.BLOCKING)] == ["loading or black screen"]), (got, blocks, flags)


@check
def the_render_and_the_bank_let_night_gameplay_through_and_not_a_black_screen():
    """make_short's render checks (gameplay_checks) with a safety question that says "loading or black" everywhere: a shot of the
    night seconds is a flag (DARK, NOT BLACK), one of the black seconds is NOT READY; bank.blocked drops a moment for the black
    seconds and keeps the night one"""
    import bank
    import make_short
    import shorttest
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "gta"
        for folder in ("input", "shorts", "bank", "library"):
            (root / folder).mkdir(parents=True)
        stem = "Grand Theft Auto VI_20261217030000"
        (root / "input" / f"{stem}.mkv").write_bytes(night_recording(tmp).read_bytes())
        (root / "library" / stem).mkdir()
        (root / "library" / stem / "index.json").write_text(json.dumps({
            "video": {"stem": stem, "duration_s": 18.0}, "profile": {"name": "gta6_bigmap"}, "every": 6.0, "sheets": [],
            "segments": [{"activity": "on_foot", "start_s": 0.0, "end_s": 18.0, "never_use": False}]}), encoding="utf-8")
        (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": []}), encoding="utf-8")
        (root / "bank" / "content_bank.json").write_text(json.dumps({"moments": [], "never_used": []}), encoding="utf-8")
        answers = {s: {"loading_or_black": True, "note": "Black screen."} for s in range(0, 18)}
        got = {}
        for name, at in (("night", 1.0), ("black", 7.0)):
            run_log = {"visuals": [{"line": 1, "source": f"input/{stem}.mkv@{at}", "start_s": 0.0, "seconds": 4.0, "source_start_s": at}]}
            got[name] = make_short.gameplay_checks(run_log, [f"input/{stem}.mkv"], Path(tmp) / "short.mp4", root, root / "shorts", "me",
                                                   library_dir=root / "library", bank_file=root / "bank" / "content_bank.json",
                                                   log=lambda *a: None, checker=lambda game: shorttest.GameChecker(answers),
                                                   hear=lambda p: {"early": [], "later": [], "words": 0, "heard": []})
        rec = {"path": str(root / "input" / f"{stem}.mkv")}
        sheet = lambda a, b: {"from_s": a, "to_s": b, "every_s": 1.0, "answer": {"loading_or_black": True, "note": "Black."}}
        kept = bank.blocked({"start_s": 1.0, "end_s": 5.0}, rec, [sheet(1.0, 5.0)])
        dropped = bank.blocked({"start_s": 7.0, "end_s": 11.0}, rec, [sheet(7.0, 11.0)])
    night_flags = [f for f in got["night"][1] if "DARK, NOT BLACK" in f]
    return (got["night"][0] == [] and len(night_flags) >= 1 and any("loading or black" in w for w in got["black"][0])
            and kept == [] and dropped == ["loading or black screen"]), (got["night"][:2], got["black"][0], kept, dropped)


@check
def bank_html_shows_each_moments_series_and_the_owner_marks():
    """bank.html (bank.page_text, which build and page write) shows a moment's series candidates with their reasons and the
    owner's screenshot in it, read from series_tags.json; a moment with none shows neither; with no series_tags.json the page
    is the same, byte for byte, as with an empty one (a bank built before bank.py tags)"""
    import bank
    def full(m):
        return {**m, "family": "main", "peak_s": m["start_s"] + 1, "peak_by": "loudest", "score": 5.0, "mode": "hud", "profile": "gta6_bigmap",
                "label": {**m["label"], "sure": True, "confidence": 0.9, "name": "drive", "why": "made up"}}
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        data = json.loads((root / "bank" / "content_bank.json").read_text(encoding="utf-8"))
        data["moments"] = [full(m) for m in data["moments"]]
        n = len(data["moments"])
        data["totals"] = {"shelves": {k: sum(1 for m in data["moments"] if m["shelf"] == k) for k in bank.SHELVES},
                          "unsure": {k: 0 for k in bank.SHELVES}, "covered_s": 60, "recorded_s": 140, "covered_without_calm_s": 50,
                          "statuses": {k: sum(1 for m in data["moments"] if m["status"] == k) for k in bank.STATUSES}}
        before = bank.page_text(data, root / "bank")
        shots = Path(tmp) / "Screenshots"
        shots.mkdir()
        (shots / "Grand Theft Auto VI_20261216115930.jpg").write_bytes(b"x")
        series_tags.command(root / "bank", root / "library", [shots], log=lambda *a: None)
        page = bank.page_text(data, root / "bank")
    crash = page[page.index(f'id="{DAY1[-12:-6]}-{DAY1[-6:]}-0042"'):].split("</article>")[0]
    calm = page[page.index(f'id="{DAY1[-12:-6]}-{DAY1[-6:]}-0060"'):].split("</article>")[0]
    return (n == 8 and "Series:" not in before and "Series:" in crash and "meme" in crash and "an impact" in crash
            and "your screenshot at 0:50.0" in crash and "Series:" not in calm and "screenshot" not in calm), (crash[-600:], calm[-300:])


def main():
    heavy.main_guard("tagtest.py")         # one heavy job at a time: it makes small pictures with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
