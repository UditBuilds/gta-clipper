"""Checks for checkpack.py (Dec 22): the folder a fresh checker gets with a finished Short: its frames, Whisper's words, the spoken
lines, a picture of the game's own subtitle beside every quoted line, and the same four questions every time.

Everything is made up, in temporary folders: videos that get brighter with every second (so a frame says when it is from), and a
stand-in for Whisper.

Usage:  .venv-tts\\Scripts\\python.exe checkpacktest.py
"""
import contextlib
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import checkpack
import explainer
import heavy
import previewtest
import testkit

CHECKS = []
QUESTIONS = ["Is any part blurred or black?", "Which second proves the title, and which proves each line?", "Who says each quote?",
             "Is each payoff clear on a phone?"]
SOURCE = "marked/Grand Theft Auto VI_20261208123518.mp4"


def check(fn):
    CHECKS.append(fn)
    return fn


def make(path, graph):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", graph, "-c:v", "libx264", "-preset", "ultrafast", "-qp", "10",
                    "-pix_fmt", "yuv420p", str(path)], check=True)


def gray(path):
    video = explainer.stream_of(explainer.probe(str(path)), "video")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True)
    return np.frombuffer(raw.stdout, np.uint8).reshape(int(video["height"]), int(video["width"])).astype(float)


class Screen(io.StringIO):
    def reconfigure(self, **kw):
        pass


def short(tmp, quotes=True, source=True, seconds=5):
    """A finished Short's folder: a video whose brightness is 16 + 30 a second, a script of 3 lines and its log.json. The recording
    has a white bar in the subtitles' place from 0:10 to 0:12 alone."""
    root, folder = Path(tmp) / "gta", Path(tmp) / "gta" / "review" / "a-short"
    make(folder / "short.mp4", f"color=c=black:s=1080x1920:r=30:d={seconds},geq=lum='16+30*T':cb=128:cr=128")
    if source:
        make(root / SOURCE, "color=c=0x404040:s=1280x720:r=30:d=14,drawbox=400:560:480:60:white:t=fill:enable='between(t,10,12)'")
    lines = [{"say": "What happens if you film the cops?"}, {"say": "I took out my phone."}, {"say": "He said \"let him go\" and they did."}]
    shots = [{"line": 1, "start_s": 0.0, "seconds": 1.5, "source": f"{SOURCE}@0:01.0, focus 0.5", "source_start_s": 1.0},
             {"line": 2, "start_s": 1.5, "seconds": 2.0, "source": f"{SOURCE}@0:10.0, focus 0.5", "source_start_s": 10.0},
             {"line": 3, "start_s": 3.5, "seconds": 1.5, "source": f"{SOURCE}@0:10.3, focus 0.5", "source_start_s": 10.3}]
    if quotes:
        shots[1].update(audio="game", caption="COP: \"OH... LOOK|WHAT WE *HAVE HERE!*\"")
    else:
        lines[2]["say"] = "And they let him go."
    (folder / "script.json").write_text(json.dumps({"title": "What Happens If You FILM Cops", "lines": lines}), encoding="utf-8")
    (folder / "log.json").write_text(json.dumps({"visuals": shots, "durations": {"video_s": float(seconds), "lines": [
        {"line": 1, "start_s": 0.0}, {"line": 2, "start_s": 1.5}, {"line": 3, "start_s": 3.5}]}}), encoding="utf-8")
    return root, folder


def hear(path):
    return [(0.1, 0.3, "What"), (0.3, 0.6, "happens"), (3.62, 3.9, "He")]


def tree(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}


def text_of(out):
    return (Path(out) / "check.md").read_text(encoding="utf-8")


@check
def the_frames_are_720_wide_ten_a_second_then_two():
    """a 5 s Short gives 34 pictures 720 px wide: 0.0-2.9 s ten a second, then 3.0, 3.5, 4.0, 4.5; each is the picture of the second
    in its name (to 0.04 s), whole, with nothing written on it"""
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(t)
        out = checkpack.build(folder, Path(t) / "out", root=root, hear=hear)
        files = sorted((out / "frames").glob("*.jpg"))
        when = [float(re.search(r"([\d.]+)s\.jpg$", f.name)[1]) for f in files]
        shown = [gray(f) for f in files]
    want = [round(k / 10, 1) for k in range(30)] + [3.0, 3.5, 4.0, 4.5]
    # 30 levels of luma a second, stretched from 16-235 to 0-255 as the picture is read
    off = [abs(p.mean() / 255 * 219 / 30 - w) for p, w in zip(shown, when)]
    flat = [float(p.max() - p.min()) for p in shown]
    return (when == want and all(p.shape == (1280, 720) for p in shown) and max(off) <= 0.05 and max(flat) <= 6), \
        (when, {p.shape for p in shown}, round(max(off or [9]), 3), max(flat or [99]))


@check
def the_page_has_the_lines_the_words_and_the_four_questions():
    """check.md: the title, every spoken line with its seconds, Whisper's words with theirs, where only the game's sound plays, and
    the four fixed questions word for word; the tool's own findings and the script's notes are not in it"""
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(t)
        given = json.loads((folder / "script.json").read_text(encoding="utf-8"))
        (folder / "script.json").write_text(json.dumps({**given, "topic": "MY-NOTE never say why"}), encoding="utf-8")
        log = json.loads((folder / "log.json").read_text(encoding="utf-8"))
        (folder / "log.json").write_text(json.dumps({**log, "not_ready": ["PICTURE: blur seen"], "stops": {"found": []}}), encoding="utf-8")
        text = text_of(checkpack.build(folder, Path(t) / "out", root=root, hear=hear))
    ok = ("What Happens If You FILM Cops" in text and all(q in text for q in QUESTIONS) and text.count("?**") <= 4
          and "0:01.5-0:03.5" in text and "I took out my phone." in text and "What@0.1" in text and "He@3.6" in text
          and "only the game's own sound" in text and "MY-NOTE" not in text and "blur seen" not in text and "verdict.md" in text)
    return ok, text[:1800]


@check
def every_quote_has_the_games_own_subtitle_beside_it():
    """the caption on a game-audio shot and the words a spoken line puts in quotation marks each have a picture beside them in
    check.md: the bottom of the whole recording at that shot's seconds, several moments of it (here the made-up subtitle's white
    bar, there from 0:10 to 0:12 alone)"""
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(t)
        out = checkpack.build(folder, Path(t) / "out", root=root, hear=hear)
        rows = [x for x in text_of(out).splitlines() if "quotes/" in x]
        named = [re.search(r"quotes/[^)\s]+\.jpg", x)[0] for x in rows]
        pictures = [gray(out / n) for n in named]
        bars = []
        for p in pictures:                       # how many separate white bars are under each other, and how wide the picture is
            white = (p[:, p.shape[1] // 2] > 200).astype(int)
            bars.append((int((np.diff(white) == 1).sum() + white[0]), p.shape[1]))
    ok = (len(rows) == 2 and "COP: \"OH... LOOK WHAT WE HAVE HERE!\"" in rows[0] and "let him go" in rows[1] and "0:01.5" in rows[0]
          and all(n >= 2 and w == 1280 for n, w in bars))
    return ok, (rows, bars)


@check
def a_quote_whose_recording_is_gone_says_so_and_a_short_without_quotes_too():
    """no picture to show is said beside the quote, in words, and the rest of the pack is there; a Short that quotes nobody says that"""
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(Path(t) / "a", source=False)
        gone = text_of(checkpack.build(folder, Path(t) / "gone", root=root, hear=hear))
        root, folder = short(Path(t) / "b", quotes=False)
        none = text_of(checkpack.build(folder, Path(t) / "none", root=root, hear=hear))
    ok = ("HAVE HERE!" in gone and gone.count("NO PICTURE") == 2 and "quotes/" not in gone and all(q in gone for q in QUESTIONS)
          and "quotes nobody" in none and "NO PICTURE" not in none)
    return ok, (gone[-1500:], none[-600:])


@check
def a_new_pack_never_mixes_with_an_old_one():
    """made again for a shorter Short: no frame or quote of the first is left, and the first checker's verdict.md is kept under a name
    that says it is about an earlier video; a pack that stops half way says it isn't finished"""
    def broken(path):
        raise OSError("Whisper fell over")
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(Path(t) / "a")
        out = checkpack.build(folder, Path(t) / "out", root=root, hear=hear)
        (out / "verdict.md").write_text("fine", encoding="utf-8")
        root, folder = short(Path(t) / "b", quotes=False, seconds=2)
        checkpack.build(folder, out, root=root, hear=hear)
        frames, quotes = len(list((out / "frames").glob("*"))), len(list((out / "quotes").glob("*")))
        old = [p.read_text(encoding="utf-8") for p in out.glob("*verdict*")]
        fresh = (out / "verdict.md").exists()
        try:
            checkpack.build(folder, out, root=root, hear=broken)
            stopped = False
        except checkpack.PackError:
            stopped = True
        half = text_of(out)
    ok = frames == 20 and quotes == 0 and old == ["fine"] and not fresh and stopped and "NOT FINISHED" in half and QUESTIONS[0] not in half
    return ok, (frames, quotes, old, fresh, stopped, half[:200])


@check
def it_never_writes_in_the_owners_folders():
    """a pack of a posted Short goes to C:\\AI\\gta\\review by itself, and asked for inside shorts, marked, or a folder with other
    files in it, it is refused; the Short's folder stays as it was"""
    import shutil
    with tempfile.TemporaryDirectory() as t:
        root, folder = short(t)
        posted = root / "shorts" / "2026-12-22-a-short"
        shutil.copytree(folder, posted)
        before = tree(root / "shorts")
        out = checkpack.build(posted, None, root=root, hear=hear, today="2026-12-22")
        refused = []
        (root / "review" / "full").mkdir()
        (root / "review" / "full" / "mine.txt").write_text("x", encoding="utf-8")
        for bad in (posted, posted / "check", root / "marked" / "x", root / "review" / "full"):
            try:
                checkpack.build(posted, bad, root=root, hear=hear)
                refused.append(False)
            except checkpack.PackError:
                refused.append(True)
        same = tree(root / "shorts") == before
        where = out.relative_to(root.resolve()).as_posix()      # GitHub's temp folder has a short name (RUNNER~1)
    return where == "review/2026-12-22/check-pack/2026-12-22-a-short" and all(refused) and same, (where, refused, same)


@check
def a_folder_that_is_no_finished_short_is_an_error():
    """no short.mp4, no log.json, or a damaged one: a PackError that says which, and the command ends with 2, not a traceback"""
    said = []
    with tempfile.TemporaryDirectory() as t:
        for n, name in enumerate(("short.mp4", "log.json", "script.json")):
            root, folder = short(Path(t) / str(n), source=False, seconds=1)
            (folder / name).unlink()
            try:
                checkpack.build(folder, Path(t) / f"out{n}", root=root, hear=hear)
                said.append("")
            except checkpack.PackError as e:
                said.append(name if name in str(e) else str(e))
        screen = Screen()
        with contextlib.redirect_stdout(screen), contextlib.redirect_stderr(screen):
            code = checkpack.main([str(Path(t) / "nothing here")])
    return said == ["short.mp4", "log.json", "script.json"] and code == 2 and "Traceback" not in screen.getvalue(), (said, code, screen.getvalue()[:300])


@check
def a_preview_has_its_pack_and_a_real_short_has_none():
    """make_short.py --preview puts it in the preview's folder as "check" once the video is there; a Short for real gets none; a pack
    that can't be made is a WARNING, and the preview's verdict stays what it was"""
    made = []

    def pack(folder, out, root=None):
        made.append((Path(folder).name, Path(out).relative_to(folder).as_posix(), (Path(folder) / "short.mp4").is_file()))
        return Path(out)

    def broken(folder, out, root=None):
        raise checkpack.PackError("no room on the disk")
    with tempfile.TemporaryDirectory() as t:
        pre = previewtest.preview(Path(t) / "a", previewtest.script(rumour=False), pack=pack)
        first = list(made)
        previewtest.real(Path(t) / "b", previewtest.script(rumour=False), pack=pack)
        bad = previewtest.preview(Path(t) / "c", previewtest.script(rumour=False), pack=broken)
    warned = [x for x in bad["lines"] if "WARNING" in x and "no room on the disk" in x]
    ok = first == [("p", "check", True)] and made == first and pre["ready"] and bad["ready"] and len(warned) == 1
    return ok, (pre["error"], made, bad["error"], bad["lines"][-4:])


def main():
    heavy.main_guard("checkpacktest.py")
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
