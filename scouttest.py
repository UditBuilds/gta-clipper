"""Checks for day_scan.py scout (scout.py, Dec 16): which files a day or a name picks, whether each frame on a sheet is of
the second stamped on it, the bands for labels and locks (a saved clip's through its recording), the transcript, what a
second run does again, and that nothing outside the scout's folder is written.

The made-up recordings tell their own time (cutpacktest.video): a frame's second is read off its picture. Made-up owner's
folders, index, locks and bank; a stand-in for Whisper; no Ollama, no Kokoro, nothing under C:\\AI\\gta.

Usage:  .venv-tts\\Scripts\\python.exe scouttest.py
"""
import atexit
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

import cut_pack
import cutpacktest as cpt
import day_scan
import heavy
import index
import scout
import testkit
from cutpacktest import raises, segment, write_json

CHECKS = []
REC = "Grand Theft Auto VI_20261212100100"        # ended 10:01:00, 75 s; a keyframe every 0.5 s, as the PS5 writes
CUT = "Grand Theft Auto VI_20261212100050"        # ended 10:00:50, 30 s: from second 35 of REC; few keyframes
SHORT = "Grand Theft Auto VI_20261212110000"      # 10 s
OWN = "Grand Theft Auto VI_20261212120000"        # a saved clip, nothing else was recorded then; no index
LATE = "Grand Theft Auto VI_20261213001500"       # ended a quarter past midnight
EVENING = "Grand Theft Auto VI_20261213200000"
LOST = "my clip"                                  # no time in its name
DAY = date(2026, 12, 12)
_made = {}


def quiet(*_):
    pass


def check(fn):
    CHECKS.append(fn)
    return fn


def gta():
    """The made-up C:\\AI\\gta every check shares (checks only read it and write into its review folder)."""
    if _made:
        return _made["root"]
    root = Path(tempfile.mkdtemp(prefix="scout_test_")).resolve()
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    for name in ("input", "marked", "shorts", "bank", "library", "review", "import-unsure", "usb-drop", "heldout"):
        (root / name).mkdir()
    rec, own = root / "input" / f"{REC}.mp4", root / "marked" / f"{OWN}.mp4"
    cpt.video(rec, 75, more=("-g", "15"))
    cpt.video(root / "marked" / f"{CUT}.mp4", 30, 35.0)
    cpt.video(root / "input" / f"{SHORT}.mp4", 10)
    cpt.video(own, 16, more=("-g", "15"))
    for path in (root / "input" / f"{LATE}.mp4", root / "input" / f"{EVENING}.mp4", root / "marked" / f"{LOST}.mp4"):
        shutil.copyfile(own, path)
    shutil.copyfile(rec, root / "marked" / rec.name)                      # the same recording, copied to marked too
    cpt.put_index(root, REC, rec, [segment("driving", 0.0, 20.0, 2), segment("phone", 20.0, 23.0),
                                   segment("driving", 23.0, 45.0), segment("cutscene", 45.0, 52.0),
                                   segment("on_foot", 52.0, 75.0)])
    write_json(root / "shorts" / "_used_footage.json", {
        "shorts": [{"name": "the-barn", "spans": [[REC, 38.5, 41.0]], "status": "posted", "posted": "2026-12-12"},
                   {"name": "a-draft", "spans": [[REC, 30.0, 34.0]], "status": "rendered"}],
        "rejected": [{"id": "1212-100100-0056", "spans": [[REC, 56.2, 57.0]], "on": "2026-12-13", "label": "walk",
                      "why": "dull"}]})
    write_json(root / "bank" / "content_bank.json", {"moments": [], "never_used": [
        {"id": "1212-100100-0060", "video": REC, "start_s": 60.5, "end_s": 61.5, "why": ["a body at 1:00"]}]})
    _made["root"] = root
    return root


heard = []


def hear(path):
    """Stands in for Whisper over a whole file: [(start, end, word)]."""
    heard.append(Path(path).stem)
    return [(1.0, 1.3, "Get"), (1.4, 1.8, "down."), (8.0, 8.4, "Oh"), (8.5, 8.9, "shit."), (62.0, 62.3, "Run"),
            (62.4, 62.6, "now.")]


def go(name, stems=(), day=None, root=None, **more):
    """A run of the scout into review\\<name>: what scout.run returns."""
    root = root or gta()
    files, skipped, notes = scout.pick(day, stems, root)
    return scout.run(files, root / "review" / name, root=root, skipped=skipped, notes=notes,
                     **{"hear": hear, "log": quiet, **more})


def read(got, stem, name="scout.md"):
    return (got["out"] / stem / name).read_text(encoding="utf-8")


def tiles(path, count, pix="gray"):
    """The first `count` tiles of a sheet: 480 wide, 4 px round and between, each with the bands under its picture."""
    img, cell = cpt.picture(path, pix), cpt.TH + 2 * scout.BAND_H + scout.GAP_H
    return [img[4 + (k // 6) * (cell + 4):, 4 + (k % 6) * (cpt.TW + 4):][:cell, :cpt.TW] for k in range(count)]


def bands(path, count):
    """[(the label band's kind or None, the lock band's)] under each of a sheet's first tiles, by their colours."""
    out = []
    for tile in tiles(path, count, "rgb24"):
        row = []
        for n, kinds in enumerate((scout.LABEL_BANDS, scout.LOCK_BANDS)):
            got = tile[cpt.TH + n * scout.BAND_H + scout.BAND_H // 2, 12:60].mean(axis=0)      # left of the word on it
            near = {k: sum(abs(got[i] - int(c[2 + 2 * i:4 + 2 * i], 16)) for i in range(3)) for k, (c, _) in
                    {None: ("0x000000", ""), **kinds}.items()}
            row.append(min(near, key=near.get))
        out.append(tuple(row))
    return out


def at(got, *wanted):
    """The seconds (a frame every 2 s) whose band is one of wanted, of bands()."""
    return [2 * k for k, b in enumerate(got) if set(b) & set(wanted)]


# --- Which files ---

@check
def a_day_picks_its_files_by_the_time_in_their_names():
    """--day 2026-12-12 takes the recordings in input and the saved clips in marked whose PS5 name ends in that day, oldest
    first; one that ended a quarter past midnight is the next day's, and a note says so; a 10 s file and the second copy
    of a recording are left out, with why; a file with no time in its name is no day's"""
    files, skipped, notes = scout.pick(DAY, (), gta())
    why = {s["name"]: s["why"] for s in skipped}
    after, _, more = scout.pick(date(2026, 12, 13), (), gta())
    return ([(f["path"].parent.name, f["stem"]) for f in files] == [("marked", CUT), ("input", REC), ("marked", OWN)]
            and set(why) == {f"input\\{SHORT}.mp4", f"marked\\{REC}.mp4"} and "under 15 s" in why[f"input\\{SHORT}.mp4"]
            and "input" in why[f"marked\\{REC}.mp4"] and len(notes) == 1 and "1 file" in notes[0]
            and "--day 2026-12-13" in notes[0] and "midnight" in notes[0]
            and [f["stem"] for f in after] == [LATE, EVENING] and not more), (files, skipped, notes)


@check
def names_pick_exactly_those_files():
    """STEMs (with or without the file ending, one twice) pick those files, in input first, also one with no time in its
    name; a name that isn't there, half a name, a folder in it, a day and names together, neither, a day with no file and
    a file that is too short are each a plain error; a held-out file is never opened"""
    files, _, notes = scout.pick(None, (OWN, f"{REC}.mp4", REC, LOST), gta())
    bad = [((None, ("nowhere",)), "no file nowhere"), ((None, (REC[-14:],)), "no file"), ((None, ("input/" + REC,)), "no folder"),
           ((DAY, (REC,)), "not both"), ((None, ()), "--day"), ((date(2026, 1, 1), ()), "no recording or saved clip"),
           ((None, (SHORT,)), "under 15 s")]
    said = [(raises(cut_pack.PackError, scout.pick, *args, gta()), want) for args, want in bad]
    old = index.OFF_LIMITS
    try:
        index.OFF_LIMITS = (gta() / "input",)
        left = scout.pick(None, (REC, OWN), gta())
    finally:
        index.OFF_LIMITS = old
    return (sorted(f["stem"] for f in files) == sorted([OWN, REC, LOST]) and not notes
            and next(f for f in files if f["stem"] == REC)["path"].parent.name == "input"
            and all(got and want in got for got, want in said)
            and [f["stem"] for f in left[0]] == [OWN] and "held out" in left[1][0]["why"]), (files, said, left)


# --- The sheets ---

@check
def every_frame_is_of_the_second_stamped_on_it():
    """a frame every 2 s, 30 a sheet, the second sheet from 1:00: each is of its own second (at most half a second late),
    whether only the keyframes are decoded (a recording with one every half second) or every frame is (a clip with few);
    "0:14" drawn alone matches the 8th frame's stamp and no other's; scout.md gives each sheet's times"""
    got = go("files", day=DAY)
    rec, cut = (got["out"] / s / "sheets" for s in (REC, CUT))
    late = [cpt.off(t, 2.0 * k) for k, t in enumerate(tiles(rec / "01.jpg", 30))]
    late += [cpt.off(t, 60.0 + 2.0 * k) for k, t in enumerate(tiles(rec / "02.jpg", 8))]
    exact = [cpt.off(t, 35.0 + 2.0 * k) for k, t in enumerate(tiles(cut / "01.jpg", 15))]
    rest = tiles(rec / "02.jpg", 9)[8]
    miss = cpt.stamp_misses("0:14", scout.STAMP, (6, 6), tiles(rec / "01.jpg", 12), wide=2)
    made = {s: json.loads(read(got, s, "done.json"))["keyframes_only"] for s in (REC, CUT)}
    text = read(got, REC)
    return (all(-0.008 <= x <= 0.54 for x in late) and cpt.on_time(exact) and rest.max() < 40
            and sorted(p.name for p in rec.iterdir()) == ["01.jpg", "02.jpg"] and [p.name for p in cut.iterdir()] == ["01.jpg"]
            and miss[7] < 0.5 * min(miss[:7] + miss[8:]) and made == {REC: True, CUT: False}
            and "(sheets/01.jpg): 0:00 to 0:58" in text and "(sheets/02.jpg): 1:00 to 1:14" in text), (late, exact, miss, made)


@check
def another_spacing_and_the_crop_lines():
    """--every 5 gives a frame at 0, 5, 10 ... s, all on one sheet; the yellow lines are the 9:16 part cut_pack.py draws"""
    got = go("five", [REC], every=5.0)
    path = got["out"] / REC / "sheets" / "01.jpg"
    late = [cpt.off(t, 5.0 * k) for k, t in enumerate(tiles(path, 15))]
    row = tiles(path, 1, "rgb24")[0][60]
    yellow = [x for x in range(20, cpt.TW) if row[x][0] > 120 and row[x][1] > 100 and row[x][2] < 110]
    x, _, w, _ = cpt.crop_of()
    want = [round(v * cpt.TW / cpt.W) for v in (x, x + w)]
    return (all(-0.008 <= x <= 0.54 for x in late) and len(list(path.parent.iterdir())) == 1 and bool(yellow)
            and abs(yellow[0] - want[0]) <= 2 and abs(yellow[-1] - want[1]) <= 3), (late, yellow[:1] + yellow[-1:], want)


# --- Labels and locks ---

@check
def a_band_marks_what_a_short_may_not_show():
    """under each frame whose 2 s touch it: the index's phone (20-23 s) and cutscene (45-52 s) in the label band; a posted
    Short's lock (38.5-41 s), a rejected span (56.2-57 s) and a never-shown moment (60.5-61.5 s) in the lock band; nothing
    under any other frame, and none for a Short that was only rendered (30-34 s)"""
    sheets = go("files", day=DAY)["out"] / REC / "sheets"
    seen = bands(sheets / "01.jpg", 30) + bands(sheets / "02.jpg", 8)
    want = {"phone": [20, 22], "cutscene": [44, 46, 48, 50], "locked": [38, 40], "rejected": [56], "never_shown": [60]}
    have = {k: at(seen, k) for k in (*scout.LABEL_BANDS, *scout.LOCK_BANDS)}
    return have == {k: want.get(k, []) for k in have}, have


@check
def scout_md_lists_every_label_and_lock():
    """scout.md has the file, its kind and length, the index's profile, one line for each label span and each lock, rejected
    span and never-shown moment, what each band means, the empty candidates part with its template, and cut_pack.py for
    a closer look; a rendered Short is listed as locking nothing"""
    text = read(go("files", day=DAY), REC)
    parts = [f"{REC}.mp4", "recording (in input)", "1:15 (75.0 s)", "gta6_bigmap", "0:45.0-0:52.0 (45-52 s)  cutscene  NEVER USE",
             "0:20.0-0:23.0 (20-23 s)  phone  NEVER USE", "0:00.0-0:20.0 (0-20 s)  driving  usable  up to 2 star(s)",
             "LOCKED: 0:38.5-0:41.0 (38.5-41 s) is in the posted Short the-barn, 2026-12-12",
             "REJECTED by you on 2026-12-13: 0:56.2-0:57.0", "NEVER SHOWN by the bank: 1:00.5-1:01.5",
             "made but not posted (locks nothing): 0:30.0-0:34.0", "## Candidates", scout.TEMPLATE, "cut_pack.py",
             *(word for _, word in (*scout.LABEL_BANDS.values(), *scout.LOCK_BANDS.values()))]
    missing = [p for p in parts if p not in text]
    return not missing and text.count("  NEVER USE") == 2 and scout.TEMPLATE == (
        "m:ss-m:ss | what happens | format (info test / gag meme / dialogue meme / event meme) | the payoff | swearing or "
        "blood near it | confidence"), (missing, text)


@check
def a_cut_gets_its_recordings_labels_at_the_offset():
    """a saved clip cut from second 35 of a recording: the recording's cutscene (45-52 s) is at the clip's 10-17 s and its
    posted lock (38.5-41 s) at 3-6.5 s (0.5 s wider each side, as the names can be off), as bands and in scout.md, which
    names the recording's own seconds"""
    got = go("files", day=DAY)
    seen, text = bands(got["out"] / CUT / "sheets" / "01.jpg", 15), read(got, CUT)
    return (at(seen, "cutscene") == [10, 12, 14, 16] and at(seen, "locked") == [2, 4, 6] and not at(seen, "phone")
            and f"cut of {REC} at 35 s" in text and "LOCKED: 0:03.0-0:06.5" in text
            and text.count("LOCKED: ") == 1
            and f"0:10.0-0:17.0 (10-17 s) = 0:45.0-0:52.0 of {REC}  cutscene  NEVER USE" in text
            and "gta6_bigmap" in text), (seen, text)


@check
def a_file_with_no_index_says_so_and_has_no_label_band():
    """a saved clip that isn't indexed, and one with no time in its name (no origin, with why), say NOT INDEXED in scout.md
    and have no label band; a lock on a file with no index is still drawn"""
    root = Path(tempfile.mkdtemp(prefix="scout_noindex_")).resolve()
    try:
        shutil.copytree(gta(), root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("review", f"{REC}*"))
        write_json(root / "library" / "library.json", {"videos": {}})
        write_json(root / "shorts" / "_used_footage.json", {"shorts": [{"name": "x", "spans": [[OWN, 4.0, 6.0]],
                                                                        "status": "posted"}]})
        got = go("plain", [OWN, LOST], root=root)
        text = {s: read(got, s) for s in (OWN, LOST)}
        seen = {s: bands(got["out"] / s / "sheets" / "01.jpg", 8) for s in (OWN, LOST)}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return (all("Index: NOT INDEXED" in t for t in text.values()) and "own saved clip" in text[OWN]
            and "no origin: my clip.mp4 has no PS5 time" in text[LOST] and "NO ORIGIN" in text[LOST]
            and not any(b[0] for s in seen.values() for b in s) and at(seen[OWN], "locked") == [4]
            and not at(seen[LOST], *scout.LOCK_BANDS)), (seen, text)


@check
def hundreds_of_spans_fit():
    """a long recording's index can have hundreds of cutscene spans: 400 of them still give a sheet, each in its place; one
    that starts at 10 s is under the frame stamped 0:10 and not the one before, whose keyframe comes late"""
    root = gta()
    visual = cut_pack.picture_of(root / "input" / f"{REC}.mp4")
    spans = [{"kind": "cutscene", "from_s": 100.0 + 4 * k, "to_s": 101.0 + 4 * k} for k in range(399)]
    out = root / "review" / "many"
    out.mkdir(parents=True, exist_ok=True)
    scout.make_sheets(visual, out, 2.0, [*spans, {"kind": "cutscene", "from_s": 10.0, "to_s": 11.0}])
    seen = bands(out / "01.jpg", 30)
    return at(seen, "cutscene") == [10], seen


# --- The words ---

@check
def the_words_are_lines_with_times():
    """transcript.json, transcript.txt and scout.md have what was said as lines with their times, under the minute they start
    in, the swear words written the channel's way and marked; a long run of words with no pause is cut into lines of 12 s
    at most, at the end of a sentence when there is one"""
    got = go("files", day=DAY)
    data, text = json.loads(read(got, REC, "transcript.json")), read(got, REC, "transcript.txt")
    md = read(got, REC)
    talk = [(0.5 * k, 0.5 * k + 0.4, "word." if k == 9 else "word") for k in range(60)]
    lines = scout.lines_of(talk)
    said = [x["text"] for x in data["lines"]]
    return (said == ["Get down.", "Oh sht.", "Run now."] and [bool(x["swear"]) for x in data["lines"]] == [False, True, False]
            and "0:01.0-0:01.8  Get down." in text and "0:08.0-0:08.9  Oh sht.   <- SWEARING" in text
            and "shit" not in text + md + json.dumps(data) and scout.QUIET in text and scout.QUIET in md
            and md.index("### 0:00") < md.index("Oh sht.   <- SWEARING") < md.index("### 1:00") < md.index("Run now.")
            and sum(len(x["text"].split()) for x in lines) == 60 and all(x["to_s"] - x["from_s"] <= 12.0 for x in lines)
            and lines[0]["to_s"] == 4.9), (data, lines)


@check
def transcribe_reads_saved_clips_too():
    """day_scan.py transcribe takes a saved clip in marked as well as a recording in input, into the day's transcripts, once,
    with the settings it had; measure and the rest still look in input alone"""
    import speech
    from types import SimpleNamespace as NS
    root, calls = gta(), []

    class Model:
        def transcribe(self, sound, **how):
            calls.append((round(len(sound) / 16000), how))
            return [NS(words=[NS(start=1.0, end=1.5, word=" Hello")])], None
    old = day_scan.ROOT, day_scan.INPUT, speech.load
    day_scan.ROOT, day_scan.INPUT, speech.load = root, root / "input", lambda: Model()
    try:
        stopped = [raises(SystemExit, day_scan.transcribe_cmd, [OWN, REC], "words", quiet) for _ in range(2)]
        refused = raises(SystemExit, day_scan.video_of, OWN)
    finally:
        day_scan.ROOT, day_scan.INPUT, speech.load = old
    out = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (root / "review" / "words" / "transcripts").glob("*")}
    how = {"language": "en", "word_timestamps": True, "vad_filter": True, "beam_size": 1, "condition_on_previous_text": False}
    return (stopped == [None, None] and calls == [(16, how), (75, how)] and set(out) == {OWN, REC} and bool(refused)
            and out[OWN]["lines"] == [{"from_s": 1.0, "to_s": 1.5, "text": "Hello"}]), (stopped, calls, out, refused)


# --- A second run ---

@check
def a_second_run_skips_what_is_done():
    """run again, nothing is made or transcribed again, and a candidates.md beside scout.md stays as it was; a file whose run
    was stopped before its done.json gets its sheets again but not its words; another --every makes the sheets again (no
    old one stays) and not the words; a lock added since makes that file again, so no sheet shows it as free"""
    root = gta()

    def stamps(got):
        return {p: p.stat().st_mtime_ns for p in got["out"].rglob("*") if p.is_file() and p.name != "index.md"}
    heard.clear()
    first = go("again", [REC, CUT])
    (first["out"] / REC / "candidates.md").write_text("0:05-0:15 | mine", encoding="utf-8")
    before = stamps(first)
    second = go("again", [REC, CUT])
    same = stamps(second) == before and sorted(heard) == sorted([REC, CUT])
    (first["out"] / CUT / "done.json").unlink()
    third = go("again", [REC, CUT])
    did = {k: [r["did"] for r in v["rows"]] for k, v in (("second", second), ("stopped", third))}
    kept = all(stamps(third)[p] == t for p, t in before.items() if REC in str(p))
    wide = go("again", [REC, CUT], every=5.0)
    names = sorted(p.name for p in (wide["out"] / REC / "sheets").iterdir())
    used = root / "shorts" / "_used_footage.json"
    was = used.read_text(encoding="utf-8")
    data = json.loads(was)
    data["shorts"].append({"name": "new", "spans": [[CUT, 20.0, 24.0]], "status": "posted"})
    try:
        write_json(used, data)
        new = go("again", [CUT], every=5.0)
    finally:
        used.write_text(was, encoding="utf-8")
    did["locked"] = [r["did"] for r in new["rows"] if r["stem"] == CUT]
    return (same and kept and names == ["01.jpg"] and len(heard) == 2 and "Short new" in read(new, CUT)
            and did == {"second": ["done before"] * 2, "stopped": ["made", "done before"], "locked": ["made"]}
            and read(new, REC, "candidates.md") == "0:05-0:15 | mine"), (same, kept, names, heard, did)


@check
def one_bad_file_does_not_stop_the_run():
    """a file whose picture can't be decoded is FAILED in index.md, with why, and the next ones are still made; it has no
    done.json, so the next run tries it again"""
    real = scout.make_sheets

    def broken(visual, *args, **more):
        if REC in str(visual["path"]):
            raise scout.explainer.ScriptError("ffmpeg failed: broken")
        return real(visual, *args, **more)
    scout.make_sheets = broken
    try:
        got = go("bad", [CUT, REC, OWN])
    finally:
        scout.make_sheets = real
    text = (got["out"] / "index.md").read_text(encoding="utf-8")
    undone = not (got["out"] / REC / "done.json").exists() and (got["out"] / OWN / "done.json").is_file()
    again = {r["stem"]: r["did"] for r in go("bad", [REC])["rows"]}
    return ([r["did"] for r in got["rows"]] == ["made", "FAILED", "made"] and "FAILED: ffmpeg failed: broken" in text
            and undone and again[REC] == "made"), (got["rows"], again)


# --- index.md ---

@check
def index_md_lists_the_run():
    """index.md: each file with its kind, length, number of sheets and a link to its scout.md, those of an earlier run into
    the same folder too; the files left out, and why; the note on midnight; the minutes of footage, the minutes it took
    and the minutes an hour of footage takes"""
    got = go("files", day=DAY)
    text = (got["out"] / "index.md").read_text(encoding="utf-8")
    row = lambda s, t: next((x for x in t.splitlines() if f"({s.replace(' ', '%20')}/scout.md)" in x), "")
    go("two", [CUT])
    both = (go("two", [OWN])["out"] / "index.md").read_text(encoding="utf-8")
    return ("recording" in row(REC, text) and "1:15" in row(REC, text) and "2 sheets" in row(REC, text)
            and "cut of" in row(CUT, text) and "0:30" in row(CUT, text) and "1 sheet" in row(CUT, text)
            and "own saved clip" in row(OWN, text) and "NOT INDEXED" in row(OWN, text)
            and f"{SHORT}.mp4: 10.0 s, under 15 s" in text and "midnight" in text and "2.0 min of footage" in text
            and "min an hour of footage" in text and row(CUT, both) and row(OWN, both) and not row(REC, both)
            and all((got["out"] / s / "scout.md").is_file() for s in (REC, CUT, OWN))), (text, both)


@check
def index_md_is_there_from_the_start():
    """a run stopped in its first file leaves an index.md that says which files aren't done, so the next run takes the folder
    for its own and goes on"""
    def stop(path):
        raise KeyboardInterrupt
    try:
        go("stopped", [REC, CUT], hear=stop)
        return False, "it wasn't stopped"
    except KeyboardInterrupt:
        pass
    out = gta() / "review" / "stopped"
    text = (out / "index.md").read_text(encoding="utf-8")
    cut_pack.safe_out(out, gta(), mark=scout.MARK)                       # (a PackError here fails this check)
    rows = go("stopped", [REC, CUT])["rows"]
    return text.count("not done yet") == 2 and [r["did"] for r in rows] == ["made"] * 2, (text, rows)


# --- What it may not do ---

def command(*args):
    """(exit code, what it said) of day_scan.py scout with these arguments, on the made-up folders."""
    said = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
    old, env = (scout.ROOT, scout.HEAR, heavy.LOCK), os.environ.pop(heavy.ENV, None)
    scout.ROOT, scout.HEAR, heavy.LOCK = gta(), hear, gta() / "review" / "_heavy.json"
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            try:
                code = day_scan.main(["scout", *map(str, args)])
            except SystemExit as e:
                code = e.code
    finally:
        scout.ROOT, scout.HEAR, heavy.LOCK = old
        if env:
            os.environ[heavy.ENV] = env
    return code or 0, said.buffer.getvalue().decode("utf-8")


@check
def the_command_makes_the_folder_it_says():
    """day_scan.py scout --day writes review\\<today>\\scout and prints where index.md is; without a file, or with a bad
    --every or --day, it says what is wrong (exit 2) and makes nothing"""
    home = gta() / "review" / date.today().isoformat() / "scout"
    wrong = [command(*a) for a in (("nowhere",), (), ("--day", "soon"), (REC, "--every", "0.2"), (REC, "--every", "x"))]
    none = not home.exists()
    code, said = command("--day", "2026-12-13")
    return (none and [c for c, _ in wrong] == [2] * 5 and all(s for _, s in wrong) and code == 0
            and str(home / "index.md") in said and (home / LATE / "scout.md").is_file()
            and sorted(p.name for p in home.iterdir()) == sorted([LATE, EVENING, "index.md"])), (code, said, wrong)


@check
def nothing_is_written_outside_the_scouts_folder():
    """a run changes no file and adds none under the made-up C:\\AI\\gta but in its own folder"""
    root = gta()
    home = root / "review" / "alone"
    before = cpt.snapshot(root, (home,))
    got = go("alone", day=DAY)
    names = {p.name for p in home.iterdir()}
    each = {p.name for p in (home / REC).iterdir()}
    return (cpt.snapshot(root, (home,)) == before and names == {"index.md", CUT, REC, OWN}
            and each == {"sheets", "scout.md", "transcript.json", "transcript.txt", "done.json"} and len(got["rows"]) == 3), (
        names, each)


@check
def the_owners_folders_and_the_repo_are_refused():
    """--out in shorts, marked, input, usb-drop, import-unsure, heldout, bank, library (other capitals and ".." too) or the
    repo, and a folder that holds something else, are refused (exit 2) before anything is made"""
    root = gta()
    (root / "review" / "mine").mkdir(exist_ok=True)
    (root / "review" / "mine" / "notes.txt").write_text("mine", encoding="utf-8")
    before = cpt.snapshot(root)
    bad = [root / "shorts" / "x", root / "MARKED" / "x", root / "review" / ".." / "input" / "x", root / "usb-drop",
           root / "import-unsure" / "a", root / "heldout" / "x", root / "bank" / "x", root / "library" / "x",
           cut_pack.HERE / "x", root / "review" / "mine"]
    got = [command(REC, "--out", b) for b in bad]
    return (all(code == 2 and "--out" in said for code, said in got) and cpt.snapshot(root) == before
            and not (cut_pack.HERE / "x").exists()), got


@check
def it_takes_the_heavy_lock():
    """while another heavy job runs, day_scan.py scout says which, exits 3 and makes nothing"""
    lock, out = gta() / "review" / "_heavy.json", gta() / "review" / "locked"
    write_json(lock, {"pid": os.getppid(), "what": "a bank build", "token": "t", "started": "now"})
    try:
        code, said = command(REC, "--out", out)
    finally:
        lock.unlink(missing_ok=True)
    return code == 3 and "a bank build" in said and not out.exists(), (code, said)


def main():
    heavy.main_guard("scouttest.py")             # one heavy job at a time: it makes pictures with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
