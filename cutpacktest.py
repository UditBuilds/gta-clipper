"""Checks for cut_pack.py (Dec 15): the files of a cut pack, whether each frame is of the second stamped on it, the crop
lines, the labels and locks of a recording and of a saved clip cut from it, and that nothing outside the pack is written.

A made-up 75 s recording tells its own time: the white bar in its top half is as long as the seconds (8 px each), the one
in its bottom half as the part of the second (640 px a second), so a frame's second is read off the picture. Made-up
owner's folders, index, locks and bank; a stand-in for Whisper; no Ollama, no Kokoro, nothing under C:\\AI\\gta.

Usage:  .venv-tts\\Scripts\\python.exe cutpacktest.py
"""
import atexit
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import cut_pack
import explainer
import heavy
import index
import meme_short
import safety
import testkit

CHECKS = []
REC = "Grand Theft Auto VI_20261212100100"        # ended 10:01:00, 75 s: from 9:59:45
CUT = "Grand Theft Auto VI_20261212100050"        # ended 10:00:50, 30 s: from 10:00:20, so second 35 of REC
OWN = "Grand Theft Auto VI_20261212120000"        # nothing else was recorded then
NEW = "Grand Theft Auto VI_20261212130000"        # a recording with no index
LOST = "my clip"                                  # no time in its name
W, H, TW, TH = 640, 360, 480, 270


def check(fn):
    CHECKS.append(fn)
    return fn


def raises(error, fn, *args, **kwargs):
    """The error's text if fn raises it, else None."""
    try:
        fn(*args, **kwargs)
    except error as e:
        return str(e) or type(e).__name__
    return None


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def segment(activity, a, b, stars=0, notable=()):
    return {"start_s": a, "end_s": b, "duration_s": b - a, "activity": activity, "max_stars": stars, "stars_s": 0.0,
            "never_use": activity in index.NEVER_USE, "police_visible": False,
            "notable": [{"t": t, "text": x} for t, x in notable]}


def put_index(root, stem, path, segments, profile="gta6_bigmap", seconds=75.0):
    write_json(root / "library" / stem / "index.json", {
        "video": {"stem": stem, "path": str(path), "duration_s": seconds, "full_duration_s": seconds},
        "profile": {"name": profile, "game": "GTA 6"}, "every": 6.0, "sheets": [], "segments": segments})
    lib = root / "library" / "library.json"
    data = json.loads(lib.read_text(encoding="utf-8")) if lib.is_file() else {"videos": {}}
    data["videos"][stem] = {"video": str(path), "index": f"{stem}/index.json", "duration_s": seconds}
    write_json(lib, data)


def video(path, seconds, start=0.0, more=()):
    """A made-up recording that tells its own time (above), from second `start` on. more: other arguments for the encoder."""
    bars = (f"color=black:s={W}x{H}:r=30:d={seconds}[k];color=white:s={W}x180:r=30:d={seconds}[p];"
            f"color=white:s={W}x180:r=30:d={seconds}[q];[k][p]overlay=x='-{W}+(t+{start})*8':y=0:eval=frame[a];"
            f"[a][q]overlay=x='-{W}+mod(t+{start}+0.0001,1)*{W}':y=180:eval=frame,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=440:r=16000:d={seconds}",
                    "-filter_complex", bars, "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "16", *more, "-c:a", "aac", "-t", str(seconds), str(path)], check=True)


_made = {}


def gta():
    """The made-up C:\\AI\\gta every check shares (checks only read it and write packs into its review folder)."""
    if _made:
        return _made["root"]
    root = Path(tempfile.mkdtemp(prefix="cutpack_test_")).resolve()
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    for name in ("input", "marked", "shorts", "bank", "library", "review", "import-unsure", "usb-drop", "heldout"):
        (root / name).mkdir()

    rec = root / "input" / f"{REC}.mp4"
    video(rec, 75)
    video(root / "marked" / f"{CUT}.mp4", 30, 35.0)
    for path in (root / "marked" / f"{OWN}.mp4", root / "input" / f"{NEW}.mp4", root / "marked" / f"{LOST}.mp4"):
        video(path, 6)
    put_index(root, REC, rec, [segment("driving", 0.0, 45.0, 2, [(36.0, "Player drives past a red barn.")]),
                               segment("cutscene", 45.0, 52.0, 0, [(48.0, "Two men talk in a room.")]),
                               segment("on_foot", 52.0, 75.0)])
    put_index(root, OWN, root / "marked" / f"{OWN}.mp4", [segment("on_foot", 0.0, 6.0)], "gta6_nohud", 6.0)
    write_json(root / "shorts" / "_used_footage.json", {
        "shorts": [{"name": "the-barn", "spans": [[REC, 38.0, 41.0]], "status": "posted", "posted": "2026-12-12"},
                   {"name": "a-draft", "spans": [[REC, 36.0, 37.0]], "status": "rendered"}],
        "rejected": [{"id": "1212-100100-0053", "spans": [[REC, 53.0, 54.0]], "on": "2026-12-13", "label": "walk",
                      "why": "dull"}]})
    write_json(root / "bank" / "content_bank.json", {"moments": [], "never_used": [
        {"id": "1212-100100-0056", "video": REC, "start_s": 56.0, "end_s": 57.0, "why": ["a body at 0:56"]}]})
    _made["root"] = root
    return root


def hear(stem, a, b):
    """Stands in for Whisper: three words from a on, the last one a swear word."""
    return [{"t": round(a + t, 2), "end": round(a + t + 0.2, 2), "word": w, "swear": safety.profanity(w)}
            for t, w in ((0.1, "get"), (0.4, "down"), (1.5, "shit"))]


def pack(stem, a, b, name, **more):
    return cut_pack.pack_stem(stem, a, b, gta() / "review" / name, root=gta(), **{"hear": hear, "log": lambda *x: None,
                                                                                  **more})


def picture(path, pix="gray"):
    info = explainer.probe(path)["streams"][0]
    w, h = info["width"], info["height"]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", pix, "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape((h, w) if pix == "gray" else (h, w, 3)).astype(int)


def bar(row):
    """Where the white bar from a row's left edge ends, in pixels (a crop line in it is bright too: at most 2 px more)."""
    dark = np.flatnonzero(row < 128)
    return int(dark[0]) if len(dark) else len(row)


def second_of(tile):
    """The second a 480x270 tile's frame is of, read off its two bars: whole seconds from the top one, the part of a second
    from the bottom one."""
    part = bar(tile[200]) / TW
    return round(bar(tile[110]) / 6 - part) + part


def crop_of(focus=0.5):
    return explainer.crop_box({"size": (W, H), "focus": focus})[:4]


def tiles(path, cols, count, top=0):
    """The first `count` tiles of a sheet: 480x270 each, 4 px round and between."""
    img = picture(path)[top:]
    return [img[4 + (k // cols) * (TH + 4):, 4 + (k % cols) * (TW + 4):][:TH, :TW] for k in range(count)]


def off(tile, want):
    """How far a tile's frame is past the second wanted."""
    return round(second_of(tile) - want, 3)


def on_time(got):
    """Every frame is the first one at or after its second: at most one 30 fps frame late (and 8 ms of reading error)."""
    return all(-0.008 <= x <= 1 / 30 + 0.008 for x in got)


# --- The files ---

@check
def a_pack_holds_every_file_and_pack_md_says_what_they_are():
    """a 8 s span of a recording gives sheet.jpg, edges.jpg, hud.jpg (two pages), words.txt, labels.txt and pack.md, and
    nothing else; pack.md names the file, its kind, the span, the note, every file, the swear word and the checklist"""
    got = pack(REC, 12.3, 20.3, "files", note="the red barn")
    want = {"sheet.jpg", "edges.jpg", "hud.jpg", "hud_2.jpg", "words.txt", "labels.txt", "pack.md"}
    there = {p.name for p in got["out"].iterdir()}
    text = (got["out"] / "pack.md").read_text(encoding="utf-8")
    words = (got["out"] / "words.txt").read_text(encoding="utf-8")
    parts = [f"{REC}.mp4", "recording (in input)", "0:12.3-0:20.3", "Note: the red barn", cut_pack.CHECKLIST,
             "SWEARING heard: 'shit' at 0:13.8", *want - {"pack.md"}]
    missing = [p for p in parts if p not in text]
    return (there == want == set(got["files"]) and not missing and "0:12.4-0:12.9  get down" in words
            and "shit   <- SWEAR" in words and words.count("<- SWEAR") == 1), (sorted(there), missing, words)


@check
def every_frame_on_the_sheet_is_of_its_own_second():
    """sheet.jpg's frames are of 12.3 s, 12.8 s, 13.3 s ... each the first frame at or after its second, up to the span's
    end and never the frame at the end itself"""
    got = pack(REC, 12.3, 20.3, "files")
    shown = tiles(got["out"] / "sheet.jpg", 6, 18)
    late = [off(t, 12.3 + 0.5 * k) for k, t in enumerate(shown[:16])]
    return on_time(late) and shown[16].max() < 40, late


@check
def the_time_stamped_on_a_frame_is_that_frames_second():
    """the stamp drawn on a frame comes from the frame's own timestamp: "0:15.3" drawn alone matches the sheet's 7th frame
    and not its neighbours; stamp() writes a time the same way, past a minute too"""
    got = pack(REC, 12.3, 20.3, "files")
    shown = tiles(got["out"] / "sheet.jpg", 6, 16)
    miss = stamp_misses("0:15.3", 26, (6, 6), shown)
    return (miss[6] < 0.5 * min(miss[:6] + miss[7:]) and [cut_pack.stamp(t) for t in (12.3, 59.97, 60.0, 605.49)]
            == ["0:12.3", "0:59.9", "1:00.0", "10:05.4"]), miss


def stamp_misses(text, size, at, spots, wide=3):
    """How many pixels of each spot (a picture's part from `at` on, `wide` times the letters' size wide) differ from `text`
    drawn there alone."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={TW}x{TH}", "-vf",
                        f"drawtext=fontfile='{cut_pack.FONT}':fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.75:"
                        f"boxborderw=5:x={at[0]}:y={at[1]}:text='{text.replace(':', chr(92) + ':')}'", "-frames:v", "1",
                        str(Path(tmp) / "s.png")], check=True)
        part = (slice(at[1], at[1] + round(size * 0.75)), slice(at[0], at[0] + wide * size))
        want = picture(Path(tmp) / "s.png")[part] > 150
    return [int((want ^ (spot[part] > 150)).sum()) for spot in spots]


@check
def a_span_over_a_minute_gets_more_sheets():
    """62 s of footage: sheet.jpg holds the first 60 s and sheet_2.jpg the last 2 s; exactly 60 s fit on one sheet"""
    got = pack(REC, 5.0, 67.0, "long")
    late = [off(t, 5.0 + 0.5 * k) for k, t in enumerate(tiles(got["out"] / "sheet.jpg", 8, 120))]
    second = tiles(got["out"] / "sheet_2.jpg", 8, 5)
    late += [off(t, 65.0 + 0.5 * k) for k, t in enumerate(second[:4])]
    one = pack(REC, 5.0, 65.0, "minute")
    return (on_time(late) and second[4].max() < 40 and not (got["out"] / "sheet_3.jpg").exists()
            and [f for f in one["files"] if f.startswith("sheet")] == ["sheet.jpg"]), (late[:5], late[-5:], one["files"])


@check
def the_edges_are_the_first_and_the_last_second():
    """edges.jpg: 12.3 to 13.3 s at 10 frames a second in its top half, and 19.3 to 20.3 s in its bottom half"""
    got = pack(REC, 12.3, 20.3, "files")
    half = 2 * TH + 3 * 4                                       # each half: two rows, with 4 px round and between
    first, last = (tiles(got["out"] / "edges.jpg", 6, 11, top) for top in (0, half))
    late = [off(t, 12.3 + 0.1 * k) for k, t in enumerate(first)] + [off(t, 19.3 + 0.1 * k) for k, t in enumerate(last)]
    return on_time(late), late


@check
def the_crop_lines_are_what_the_renderers_show():
    """the yellow lines are explainer.crop_box's 9:16 part of the frame, which is meme_short.geometry's too (1 px apart at
    most), at the middle and, with --focus 0.3, round that; a card's own shape is drawn for a card"""
    same = all(abs(a - b) <= 1 for f in (0.0, 0.3, 0.5, 0.77, 1.0) for a, b in zip(
        explainer.crop_box({"size": (1920, 1080), "focus": f})[:4],
        [meme_short.geometry({"focus": [f, 0.5]}, 1920, 1080)["crop"][i] for i in (2, 3, 0, 1)]))
    seen = {}
    for name, more, crop in (("files", {}, crop_of()), ("left", {"focus": 0.3}, crop_of(0.3)),
                             ("card", {"shape": (1, 1)}, explainer.crop_box({"size": (W, H), "focus": 0.5, "aspect": (1, 1)})[:4])):
        out = gta() / "review" / name
        if more:
            cut_pack.build(gta() / "input" / f"{REC}.mp4", 1.0, 2.0, out, root=gta(), hear=hear, log=lambda *x: None, **more)
        else:
            pack(REC, 12.3, 20.3, name)
        row = picture(out / "sheet.jpg", "rgb24")[4 + 60, 4:4 + TW]        # a black part of the top half, right of its bar
        yellow = [x for x in range(130 if not more else 20, TW) if row[x][0] > 120 and row[x][1] > 100 and row[x][2] < 110]
        want = [round(v * TW / W) for v in (crop[0], crop[0] + crop[2])]
        seen[name] = (yellow[:1] + yellow[-1:], want)
    return same and all(y and abs(y[0] - w[0]) <= 2 and abs(y[1] - w[1]) <= 3 for y, w in seen.values()), (same, seen)


@check
def hud_jpg_zooms_the_same_seconds():
    """hud.jpg has a row a second, 5 to a page: in each, the subtitle band's 2x zoom shows the bar of that row's second where
    it must be, and the minimap corner is at the left; with the standard corners (a no-HUD file) the top left one shows the
    whole seconds, 1 s in the first row, 2 s in the second ..., and each row's bar says that time"""
    got = pack(REC, 12.3, 20.3, "files")
    x0, y0, w, h = safety.SUBTITLE_BAND
    img, row = picture(got["out"] / "hud.jpg"), cut_pack.HUD_BAR + cut_pack.MAP_H * 2
    left = cut_pack.MAP_W * 2 + 8
    ends = [bar(img[k * row + row - 60, left:]) for k in range(5)]
    want = (0.3 * 1920 - round(x0 * 1920)) * 2                  # 12.3 s, 13.3 s ...: the bar is 0.3 of the picture long
    second = picture(got["out"] / "hud_2.jpg")
    own = picture(pack(OWN, 1.0, 5.0, "hud-own")["out"] / "hud.jpg")
    whole = [bar(own[k * row + cut_pack.HUD_BAR + 100, left:]) for k in range(4)]      # 8 px a second of 640: 48 here
    says = [stamp_misses(f"0:0{k + 1}.0", 44, (10, 8), [own[j * row:] for j in range(4)]) for k in range(4)]
    corner = bar(img[row - 60, :])                              # the minimap corner is all inside the bar: white to its edge
    return (img.shape == (5 * row, left + round(w * 1920 / 2) * 4) and second.shape == img.shape
            and all(-4 <= e - want <= 2 * 1920 / 30 + 8 for e in ends) and abs(corner - cut_pack.MAP_W * 2) <= 2
            and second[3 * row:].max() < 40 and all(abs(x - 48 * (k + 1)) <= 4 for k, x in enumerate(whole))
            and all(min(range(4), key=lambda j: m[j]) == k and m[k] < 100 for k, m in enumerate(says))), (
        img.shape, ends, want, corner, whole, says)


@check
def the_hud_areas_come_from_the_index_s_profile():
    """each GTA 6 layout's own minimap (its arrow is inside, at the middle) and star row are zoomed, and the note names the
    profile and what it doesn't define; a no-HUD profile and a file with no index say so and zoom the standard corners"""
    holds = lambda box, x, y: box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]
    ok, seen = True, []
    for name, arrow in (("gta6", (183, 1014.6)), ("gta6_bigmap", (240.4, 994.4))):
        note, areas, extra = cut_pack.hud_areas({"profile": {"name": name}, "segments": []})
        ok &= (holds(areas["map"], *arrow) and abs(areas["map"][2] / 2 - arrow[0]) < 10 and holds(areas["stars"], 1669, 22)
               and holds(areas["stars"], 1897, 65) and f"profile {name}:" in note and "Not defined in this profile: money, ammo"
               in note and set(areas) == {"map", "stars"} and not extra)
        seen.append((note, areas))
    for idx, why in (({"profile": {"name": "gta6_nohud"}, "segments": []}, "NO-HUD"), ({"segments": None}, "has no index"),
                     ({"profile": {"name": "gta6"}, "segments": None}, "has no index"),
                     ({"profile": {"name": "gone"}, "segments": []}, "isn't in profiles")):
        note, areas, _ = cut_pack.hud_areas(idx)
        ok &= why in note and "standard corners" in note and set(areas) == {"map", "stars", "top_left", "bottom_right"}
        seen.append((note, areas))
    note, areas, _ = cut_pack.hud_areas({"profile": {"name": "gta5"}, "segments": []})
    return ok and holds(areas["stars"], 1676, 46) and holds(areas["map"], 200, 1000), seen


@check
def words_are_heard_on_the_span_alone_in_the_files_seconds():
    """with no stand-in, meme_short.hear cuts the span's sound (8 s of it) and its words come back in the file's seconds;
    where there is no faster-whisper, words.txt and pack.md say the words weren't checked"""
    import speech
    old, lengths = (speech.words, speech.available), []

    def words(wav):
        lengths.append(float(explainer.probe(wav)["format"]["duration"]))
        return [(0.5, 0.9, "fuck"), (3.0, 3.2, "off")]
    try:
        speech.words, speech.available = words, lambda: True
        got = pack(REC, 12.3, 20.3, "heard", hear=None)
        text = (got["out"] / "words.txt").read_text(encoding="utf-8")
        speech.available = lambda: False
        deaf = pack(REC, 12.3, 20.3, "deaf", hear=None)
    finally:
        speech.words, speech.available = old
    return (abs(lengths[0] - 8.0) < 0.05 and "12.80-13.20  fuck   <- SWEAR" in text and got["swears"] == [(12.8, "fuck")]
            and "NOT TRANSCRIBED" in (deaf["out"] / "words.txt").read_text(encoding="utf-8")
            and "NOT TRANSCRIBED" in (deaf["out"] / "pack.md").read_text(encoding="utf-8")), (lengths, text)


# --- labels.txt ---

@check
def a_cuts_labels_come_from_its_recording_at_the_offset():
    """a saved clip cut from a recording at 35 s: its pack says so, and labels.txt has the recording's cutscene (45-52 s) at
    the clip's 10-17 s and its notable line, with the recording's own time beside it"""
    got = pack(CUT, 2.0, 14.0, "cut")
    text = (got["out"] / "labels.txt").read_text(encoding="utf-8")
    md = (got["out"] / "pack.md").read_text(encoding="utf-8")
    late = [off(t, 35.0 + 2.0 + 0.5 * k) for k, t in enumerate(tiles(got["out"] / "sheet.jpg", 6, 24))]
    return (got["kind"] == "cut" and f"cut of {REC} at 35 s" in md and "0:10.0-0:17.0 (10-17 s)" in text
            and f"= 0:45.0-0:52.0 of {REC}  cutscene  NEVER USE" in text and "0:13.0  Two men talk in a room." in text
            and any("NEVER USE: the index says cutscene at 0:10.0-0:14.0" in c for c in got["conflicts"])
            and on_time(late)), (text, late)


@check
def locks_rejected_spans_and_never_shown_moments_are_listed():
    """a lock on the recording is in its own pack and, by gameplay time, in the pack of the saved clip cut from it; so are a
    rejected span (with why) and a moment the bank never shows; a Short that was only rendered is listed as locking
    nothing, and is no conflict"""
    rec = pack(REC, 35.5, 58.0, "rec-locks")
    cut = pack(CUT, 2.0, 24.0, "cut-locks")
    ok, seen = True, []
    for got, lock in ((rec, "0:38.0-0:41.0"), (cut, "0:02.5-0:06.5")):      # through the names, 0.5 s wider each side
        text = (got["out"] / "labels.txt").read_text(encoding="utf-8")
        for what in (f"LOCKED: {lock}", "the posted Short the-barn, 2026-12-12", "REJECTED by you on 2026-12-13", "walk, dull",
                     "NEVER SHOWN by the bank", "a body at 0:56"):
            ok &= what in text and any(what in c for c in got["conflicts"])
        seen.append(got["conflicts"])
    text = (rec["out"] / "labels.txt").read_text(encoding="utf-8")
    ok &= "made but not posted (locks nothing): 0:36.0-0:37.0" in text and not any("a-draft" in c for c in rec["conflicts"])
    free = pack(REC, 5.0, 8.0, "free")
    return ok and not free["conflicts"] and "none in this span" in (free["out"] / "labels.txt").read_text(
        encoding="utf-8"), (seen, free["conflicts"])


@check
def own_footage_no_index_and_no_origin_are_said():
    """a saved clip that is part of no recording is "own saved clip" with its own index; a recording with no index says NOT
    INDEXED; a clip with no time in its name has no origin, with the reason, and is still packed"""
    own, new, lost = (pack(s, 1.0, 4.0, name) for s, name in ((OWN, "own"), (NEW, "new"), (LOST, "lost")))
    text = {g["kind"]: (g["out"] / "labels.txt").read_text(encoding="utf-8") for g in (own, new, lost)}
    return (own["kind"] == "own" and "own saved clip" in text["own"] and "on_foot  usable" in text["own"]
            and new["kind"] == "recording" and "NOT INDEXED" in text["recording"] and lost["kind"] == "none"
            and "no origin: my clip.mp4 has no PS5 time" in text["none"] and "NOT INDEXED" in text["none"]
            and any("NO ORIGIN" in c for c in lost["conflicts"]) and any("NOT INDEXED" in c for c in new["conflicts"])), text


# --- What it may not do ---

def snapshot(root, leave_out=()):
    """{path: (size, time, SHA-256)} of every file under root but those in leave_out."""
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and not any(q in p.parents for q in leave_out):
            st = p.stat()
            out[str(p)] = (st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
    return out


@check
def nothing_is_written_outside_the_pack():
    """making packs of a recording and of a cut changes no file and adds none under the made-up C:\\AI\\gta but in the packs'
    own folders, by default review\\<today>\\cut-pack\\<stem>_<from>-<to>"""
    root, day = gta(), "2026-12-15"
    quiet = {"root": root, "hear": hear, "log": lambda *x: None, "today": day}
    home = root / "review" / day
    before = snapshot(root, (home,))
    got = [cut_pack.pack_stem(REC, 12.3, 20.3, **quiet), cut_pack.pack_stem(CUT, 2.0, 5.0, **quiet)]
    names = {p.relative_to(home / "cut-pack").parts[0] for p in home.rglob("*") if p.is_file()}
    return (snapshot(root, (home,)) == before and names == {f"{REC}_12.3-20.3", f"{CUT}_2-5"}
            and all(g["out"].parent == home / "cut-pack" for g in got)), names


@check
def a_pack_is_never_written_into_the_owners_folders_or_the_repo():
    """--out in shorts, marked, input, usb-drop, import-unsure, heldout (or the bank or library), also in other capitals,
    through "..", or as the folder itself, and in the repo, is refused before anything is made; so is a folder with other
    files in it; a pack can be made again in its own folder, and no old page is left"""
    root = gta()
    (root / "review" / "mine").mkdir(exist_ok=True)
    (root / "review" / "mine" / "notes.txt").write_text("mine", encoding="utf-8")
    before = snapshot(root)
    bad = [root / "shorts" / "x", root / "MARKED" / "x", root / "review" / ".." / "input" / "x", root / "usb-drop",
           root / "import-unsure" / "a" / "b", root / "heldout" / "x", root / "bank" / "x", root / "library" / "x",
           cut_pack.HERE / "x", cut_pack.HERE, root / "review" / "mine"]
    said = [raises(cut_pack.PackError, cut_pack.pack_stem, REC, 1.0, 2.0, b, root=root, hear=hear) for b in bad]
    ok = all(said) and snapshot(root) == before and not (cut_pack.HERE / "x").exists()
    pack(REC, 1.0, 9.0, "again")
    again = pack(REC, 1.0, 3.0, "again")
    return ok and not (again["out"] / "hud_2.jpg").exists() and set(again["files"]) == {
        p.name for p in again["out"].iterdir()}, said


@check
def a_wrong_file_or_span_is_a_plain_error():
    """a name that isn't in input or marked, a span that runs past the file's end, one that ends before it starts, a folder
    in the name, and a held-out file: each is an error that says so, and no folder is made"""
    root, out = gta(), gta() / "review" / "wrong"
    tries = [("nowhere", 1.0, 2.0, "no file nowhere"), (REC, 70.0, 80.0, "runs past the end"), (REC, 5.0, 5.0, "TO comes after"),
             (REC, -1.0, 5.0, "FROM is 0 or more"), ("input/" + REC, 1.0, 2.0, "no folder")]
    said = [(raises(cut_pack.PackError, cut_pack.pack_stem, s, a, b, out, root=root, hear=hear), want) for s, a, b, want in tries]
    old = index.OFF_LIMITS
    try:
        index.OFF_LIMITS = (root / "input",)
        said.append((raises(cut_pack.PackError, cut_pack.pack_stem, REC, 1.0, 2.0, out, root=root, hear=hear), "held out"))
    finally:
        index.OFF_LIMITS = old
    return all(got and want in got for got, want in said) and not out.exists(), said


@check
def it_takes_the_heavy_lock():
    """while another heavy job holds heavy.py's lock, cut_pack.py says so, exits 3 and makes nothing; a name it can't find is
    said (exit 2) without taking the lock"""
    root, old = gta(), (heavy.LOCK, cut_pack.ROOT, cut_pack.find_file, os.environ.pop(heavy.ENV, None))
    lock = root / "review" / "lock.json"
    write_json(lock, {"pid": os.getppid(), "what": "a bank build", "token": "t", "started": "now"})
    quiet = lambda: io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
    err, out = quiet(), root / "review" / "locked"
    try:
        heavy.LOCK = lock
        cut_pack.find_file = lambda stem, r=root: old[2](stem, root)
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(quiet()):
            codes = [cut_pack.main([REC, "1", "2", "--out", str(out)]), cut_pack.main(["nowhere", "1", "2"])]
    finally:
        heavy.LOCK, cut_pack.ROOT, cut_pack.find_file = old[:3]
        if old[3]:
            os.environ[heavy.ENV] = old[3]
    said = err.buffer.getvalue().decode("utf-8")
    return codes == [3, 2] and "a bank build" in said and "no file nowhere" in said and not out.exists(), (codes, said)


# --- --script ---

@check
def a_script_gets_a_pack_for_each_shot_and_lines_md():
    """an info Short's script: every shot of footage gets a pack of its exact seconds on screen (the voice's timing), with its
    own focus or card shape; the opening flash and the closing shot the tool adds are there; a text card has none; a shot
    already packed is not made twice; lines.md has each line's words, its shots, their packs and a checklist row"""
    root = gta()
    script = {"title": "I tried the BARN door in GTA 6 and it opened", "description": "x", "hashtags": ["#GTA6"],
              "open_on": "payoff",                     # Dec 19: the opening flash only when asked
              "lines": [{"say": "Can you open the barn?", "facts": [], "beats": [
                             {"beat": "full", "file": f"input/{REC}.mp4", "at": "0:05.0", "focus": 0.3},
                             {"beat": "count", "card": "1 DOOR"}]},
                        {"say": "It opens.", "facts": [], "beats": [
                            {"beat": "card", "file": f"marked/{CUT}.mp4", "at": "0:04.0", "card_aspect": "1:1"},
                            {"beat": "full", "file": f"input/{REC}.mp4", "at": "0:20.0", "payoff": True}]}]}
    path = root / "review" / "barn.json"
    write_json(path, script)
    asked = []

    def timing(resolved, r):
        lines = json.loads(Path(resolved).read_text(encoding="utf-8"))["lines"]
        asked.append([len(x["beats"]) for x in lines])
        return {"lines": [[2.0, 1.5, 1.0], [1.6, 2.0, 1.5]]}
    before = snapshot(root, (root / "review",))
    got = cut_pack.pack_script(path, root / "review" / "barn", root=root, timing=timing, hear=hear, log=lambda *x: None)
    text = (got["out"] / "lines.md").read_text(encoding="utf-8")
    shots = [(s["shot"], s.get("pack"), s.get("from_s"), s.get("to_s")) for x in got["lines"] for s in x["shots"]]
    folders = sorted(p.name for p in got["out"].iterdir() if p.is_dir())
    flash, barn = f"line1-shot1_{REC}_20.0-22.0", f"line1-shot2_{REC}_5.0-6.5"
    card, end = f"line2-shot1_{CUT}_4.0-5.6", f"line2-shot3_{REC}_22.0-23.5"
    md = {n: (got["out"] / n / "pack.md").read_text(encoding="utf-8") for n in folders}
    return (asked == [[3, 3]] and [s[:2] for s in shots] == [(1, flash), (2, barn), (3, None), (1, card), (2, flash), (3, end)]
            and folders == sorted([flash, barn, card, end]) and got["packs"] == 4
            and all((got["out"] / n / "sheet.jpg").is_file() for n in folders) and "a 1:1 card" in md[card]
            and "centred on 0.3" in md[barn] and "> Can you open the barn?" in text and "> It opens." in text
            and text.count("| OK / over-claim / unsure |") == 2 and "LOCKED" in text
            and snapshot(root, (root / "review",)) == before), (asked, shots, folders)


def main():
    import heavy as h                     # one heavy job at a time: it makes pictures with ffmpeg
    h.main_guard("cutpacktest.py")
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
