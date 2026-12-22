"""Four stops on a finished Short's picture (Dec 22): what two AI checkers missed that day, measured on the video itself.

  blur        a blurred subtitle band you can see: "hide_subtitles" without "tighter" blurs the bottom quarter of the picture
  bars        black bars at any edge for BARS_S or more (the game's own crash camera draws them, top and bottom)
  wasted      the game's red "wasted" screen: the crimson picture, or the red word on black
  dark_start  an almost black first picture

make_short.py runs them on every video it renders (a preview and a review too): any of them is NOT READY. A script may override one,
with its reason: "stop_override": {"stop": "bars", "why": "the crash camera's own bars, they frame the jump"}; it is then a flag.
On its own, read only:

  .\\.venv-tts\\Scripts\\python.exe stops.py FOLDER_OR_VIDEO ...      # each stop with its seconds; exit code 1 when there is any
  .\\.venv-tts\\Scripts\\python.exe stops.py --examples               # the example scripts that would draw a blurred band

It can't see everything: a band over a picture with nothing sharp in it, a bar thinner than BAR_PX, or a dark picture later on is
not a stop. Needs numpy (.venv-tts) and ffmpeg.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:                      # .venv: everything but looking at a picture works there
    np = None

HERE = Path(__file__).resolve().parent
STOPS = ("blur", "bars", "wasted", "dark_start")
KEY = "stop_override"
W, H, LOOKS = 1080, 1920, 5              # the size it is looked at, and how many pictures a second

# blur: explainer.HIDE_BAND starts at 0.72 of the recording's height, so at this row of a full-screen shot. The picture just above
# the row has fine detail and just below it has next to none, over a part of the width (in BLOCKS): measured on Dec 22 on 7 Shorts of
# that day with a band and the 33 posted ones without: 0.2-1.0 of the width in 47 of 53 shots with one, at most 0.19 in a full-screen
# shot without.
BAND_ROW, BLOCKS = round(0.72 * H), 18
SHARP, SMOOTH_SHARE, SMOOTH = 0.8, 0.3, 0.6                  # detail above; at most this share of it, and this much, below
BLUR_LOGGED, BLUR_S = 0.2, 0.4                               # of the width, for so long: in a shot the log says has a band...
BLUR_ALONE, ALONE_S = 0.35, 1.0                              # ...and by the pixels alone (a drawn band lasts its whole shot)
# bars: rows (or columns) of one near-black level from the edge, a straight end, and picture right behind it (the game's thin compass
# line under a black ceiling has none). 10 px is 0.6 mm on a phone.
BAR_PX, BAR_LEVEL, BAR_STEP, BAR_STRAIGHT, BARS_S = 10, 16, 10, 0.6, 0.5
# wasted: the share of the picture in the game's crimson: 0.83-0.96 on four real deaths, at most 0.22 in the 33 posted Shorts; the red
# word on a black screen after it fills 3 % or more of the picture
CRIMSON, WORD, BLACK_SHARE, WASTED_S = 0.5, 0.02, 0.85, 0.3
# dark_start: the share of the first picture (inside its bars) darker than DARK of 255. The darkest posted ones: the statue meme 0.80
# (its black frame's title counted in) and the pawn shop 0.69 (dark, but you can read it); the "mystery" preview of Dec 22 had 0.91
# and showed next to nothing. The limit is half way, and rests on that one bad example.
DARK, DARK_START = 32, 0.85


class StopsError(Exception):
    """The video can't be looked at."""


def frames(path):
    """(second, picture) of a video, LOOKS a second from its very first picture: rows x columns x RGB."""
    if np is None:
        raise StopsError(f"{path}: looking at a picture needs numpy: run it with .venv-tts\\Scripts\\python.exe")
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of",
                           "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        top, _, under = done.stdout.strip().splitlines()[0].partition("/")
        rate = float(top) / float(under or 1)
    except (IndexError, ValueError, ZeroDivisionError):
        raise StopsError(f"{path}: ffprobe can't read a video in it ({done.stderr.strip()[-200:]})") from None
    step = max(1, round(rate / LOOKS))
    with subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", f"select=not(mod(n\\,{step})),scale={W}:{H}",
                           "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        n = 0
        while True:
            raw = p.stdout.read(W * H * 3)
            if len(raw) < W * H * 3:
                break
            yield n * step / rate, np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            n += 1
    if not n:
        raise StopsError(f"{path}: no picture could be read from it")


# --- One picture ---

def detail(gray):
    """How much fine detail each row has in each of BLOCKS parts of the width: rows x BLOCKS. A blur of 16 px leaves about none."""
    g = gray.astype(np.float32)
    fine = np.zeros_like(g)
    fine[:, 3:-3] = np.abs(g[:, 3:-3] - (g[:, :-6] + g[:, 6:]) / 2)
    return fine.reshape(len(g), BLOCKS, -1).mean(2)


def seam(gray, rows):
    """The largest share of the width with fine detail just above one of these rows and next to none just below it."""
    top = min(rows) - 22
    sums = np.vstack([np.zeros((1, BLOCKS), np.float32), detail(gray[top:max(rows) + 66]).cumsum(0)])
    mean = lambda a, b: (sums[b - top] - sums[a - top]) / (b - a)
    best = 0.0
    for y in rows:
        above, below = mean(y - 22, y - 4), mean(y + 6, y + 66)
        best = max(best, float(np.mean((above > SHARP) & (below < SMOOTH_SHARE * above) & (below < SMOOTH))))
    return best


def bar(side):
    """The thickness in px of a black bar along the first rows of `side` (rows x columns, brightest channel), or 0."""
    level = float(np.median(side[:4]))
    if level > BAR_LEVEL or np.mean(np.abs(side[:4].astype(np.int16) - level) > 8) > 0.02:
        return 0
    lit = np.abs(side[:len(side) // 2].astype(np.int16) - level) > BAR_STEP
    first = np.where(lit.any(0), lit.argmax(0), len(lit))
    thick = int(np.percentile(first, 3))
    if not 0 < thick <= 0.45 * len(side):                # nearly all of it black is a black picture, not a bar
        return 0
    behind = lit[thick + 10:thick + 50]
    return thick if np.mean(np.abs(first - thick) <= 5) >= BAR_STRAIGHT and behind.size and behind.mean() >= 0.5 else 0


def bars(picture):
    """{edge: thickness in px} of a picture's black bars."""
    top = picture[:, ::4].max(2)
    side = picture[::4].max(2).T
    got = {"top": bar(top), "bottom": bar(top[::-1]), "left": bar(side), "right": bar(side[::-1])}
    return {k: v for k, v in got.items() if v}


def is_wasted(picture):
    small = picture[::4, ::4].astype(np.int16)
    r, g, b = small[..., 0], small[..., 1], small[..., 2]
    crimson = float(np.mean((r > 40) & (r - np.maximum(g, b) > 0.45 * r) & (b >= g + 0.04 * r)))
    return crimson >= CRIMSON or (crimson >= WORD and float(np.mean(small.max(2) < DARK)) >= BLACK_SHARE)


def gray_of(picture):
    return (picture @ np.array([0.299, 0.587, 0.114], np.float32)).astype(np.uint8)


def dark_share(picture):
    """The share of a picture, inside its black bars, darker than DARK."""
    edge, gray = bars(picture), gray_of(picture)
    inside = gray[edge.get("top", 0):H - edge.get("bottom", 0), edge.get("left", 0):W - edge.get("right", 0)]
    return float(np.mean(inside < DARK))


# --- The whole Short ---

def has_band(visual):
    """Whether explainer.py drew a blurred band in a shot of log.json."""
    return bool(visual.get("hide_subtitles")) and not visual.get("tighter")


def shot_at(visuals, t):
    return next((v for v in visuals or [] if isinstance(v.get("start_s"), (int, float)) and isinstance(v.get("seconds"), (int, float))
                 and v["start_s"] - 1e-3 <= t < v["start_s"] + v["seconds"] - 1e-3), None)


def stretches(times, on, least, gap=1.0 / LOOKS):
    """[(from, to, long enough)] of the pictures that are `on`, one after another."""
    out, start = [], None
    for k, yes in enumerate([*on, False]):
        if yes and start is None:
            start = k
        elif not yes and start is not None:
            a, b = times[start], times[k - 1] + gap
            out.append((round(a, 2), round(b, 2), b - a >= least - 1e-6))
            start = None
    return out


def look(path, visuals=None):
    """The stops of a video: [{"stop", "from_s", "to_s", "what"}], in STOPS' order; one that is there too shortly to stop the Short
    has "short": True. visuals: log.json's, so a band on a card or in a lock-on is looked for where the zoom puts it."""
    times, logged, alone, edges, red, dark = [], [], [], [], [], None
    for t, picture in frames(path):
        times.append(t)
        shot = shot_at(visuals, t) or {}
        gray = gray_of(picture)
        plain = shot.get("layout") in (None, "full", "video")
        moved = has_band(shot) and (not plain or bool(shot.get("lock")))        # on a card or in a lock-on it can be at any row
        share = seam(gray, range(400, H - 70, 4) if moved else [BAND_ROW])
        logged.append(has_band(shot) and share >= BLUR_LOGGED)
        alone.append(plain and share >= BLUR_ALONE)      # a card's own lower edge is no band: only a full-screen shot is asked
        edges.append({k: v for k, v in bars(picture).items() if v >= BAR_PX})
        red.append(is_wasted(picture))
        if dark is None:
            dark = dark_share(picture)
    found = []

    def add(stop, on, least, what):
        for a, b, enough in stretches(times, on, least):
            inside = [k for k, t in enumerate(times) if a - 0.02 <= t < b - 0.02]
            if enough or (stop == "bars" and len(inside) > 1):         # bars for a moment are mentioned
                found.append({"stop": stop, "from_s": a, "to_s": b, **what(inside), **({} if enough else {"short": True})})
    long = [any(a - 0.02 <= t < b - 0.02 for a, b, enough in stretches(times, alone, ALONE_S) if enough) for t in times]
    add("blur", [x or y for x, y in zip(logged, long)], BLUR_S, lambda ks: {
        "what": "a blurred band over the bottom of the picture (\"hide_subtitles\" with no \"tighter\" draws it: add \"tighter\", or show "
                "another part)"})

    def thick(ks):
        most = {e: max(edges[k].get(e, 0) for k in ks) for e in ("top", "bottom", "left", "right")}
        most = {e: v for e, v in most.items() if v}
        return {"what": "black bars: " + ", ".join(f"{e} {round(v, -1) if v >= 50 else v} px" for e, v in most.items()), "edges": list(most)}
    add("bars", [bool(e) for e in edges], BARS_S, thick)
    add("wasted", red, WASTED_S, lambda ks: {"what": "the game's red \"wasted\" screen"})
    if dark >= DARK_START:
        found.append({"stop": "dark_start", "from_s": 0.0, "to_s": 0.0, "what": f"an almost black first picture: {dark:.0%} of it is black or "
                      f"nearly (the limit is {DARK_START:.0%}; the darkest posted Shorts have 80% and 69%)"})
    return sorted(found, key=lambda f: STOPS.index(f["stop"]))


def clock(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def when(f):
    return clock(f["from_s"]) + (f"-{clock(f['to_s'])}" if f["to_s"] > f["from_s"] else "")


def line(f):
    """One finding in words."""
    return f"{f['stop']} at {when(f)}: {f['what']}"


def override_of(script):
    """(the script's one override or None, what is wrong with it): {"stop": one of STOPS, "why": in words}, and nothing else."""
    raw = script.get(KEY)
    if raw is None:
        return None, []
    if (not isinstance(raw, dict) or set(raw) != {"stop", "why"} or raw["stop"] not in STOPS or not isinstance(raw["why"], str)
            or not raw["why"].strip()):
        return None, [f"{KEY} is one stop and why it may stay: {{\"stop\": {' or '.join(repr(s) for s in STOPS)}, \"why\": \"in words\"}}, not "
                      f"{json.dumps(raw, ensure_ascii=False)[:120]}"]
    return {"stop": raw["stop"], "why": raw["why"].strip()}, []


def verdict(found, override=None):
    """(what makes the Short NOT READY, flags) of look()'s findings."""
    mine = override or {}
    bad, flags = [], []
    for stop in STOPS:                                   # one line a stop, with every stretch of it
        of_it = [f for f in found if f["stop"] == stop and not f.get("short")]
        if not of_it:
            continue
        said = f"{stop} at {', '.join(when(f) for f in of_it)}: {'; '.join(dict.fromkeys(f['what'] for f in of_it))}"
        if stop == mine.get("stop"):
            flags.append(f"PICTURE, let through by the script's {KEY} ({mine['why']}): {said}")
        else:
            bad.append(f"PICTURE: {said}")
    flags += [f"PICTURE, for a moment only: {line(f)}" for f in found if f.get("short")]
    if override and not any(f["stop"] == mine["stop"] for f in found):
        flags.append(f"PICTURE: the script's {KEY} names {mine['stop']!r}, which wasn't found: take it out")
    return bad, flags


# --- Before a render, and old scripts ---

def warnings(run_log):
    """What --check can say before there is a picture: the shots that will have a blurred band. Whether it can be seen is only known
    after the render."""
    shots = [f"line {v['line']} at {clock(v['start_s'])}" for v in run_log.get("visuals") or [] if has_band(v)]
    return [f"hide_subtitles with no \"tighter\" blurs the bottom quarter of the picture: {'; '.join(shots)}. Where the band can be seen the "
            "finished Short is NOT READY (stops.py): add \"tighter\", or show another part"] if shots else []


def beats(node):
    if isinstance(node, dict):
        if node.get("hide_subtitles"):
            yield node
        for v in node.values():
            yield from beats(v)
    elif isinstance(node, list):
        for v in node:
            yield from beats(v)


def examples(folder=HERE / "examples"):
    """The example scripts with a shot that draws a blurred band: [path]. They are only reported; they render as before."""
    out = []
    for path in sorted(Path(folder).rglob("*.json")):
        try:
            script = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:
            continue
        if any(has_band(b) for b in beats(script)):
            out.append(path)
    return out


def posted_folders(shorts):
    """The folders of every Short _used_footage.json says the owner posted, that are still there with their video."""
    import footage_short
    out = []
    for entry in footage_short.load_used(shorts)["shorts"]:
        if entry.get("status") != "posted":
            continue
        stem, _, where = str(entry.get("name") or "").partition("@")          # "<folder>@<parent> (a note)", as bank.py names one
        where = where.split(" ")[0]
        for folder in (Path(shorts) / where / stem, Path(shorts) / stem):
            if folder.is_dir() and video_in(folder).is_file():
                out.append(folder)
                break
    return out


def posted_starts(shorts=r"C:\AI\gta\shorts"):
    """[(folder, dark_share of its first picture)] of the posted Shorts, for DARK_START's check. It only reads."""
    return [(f.name, dark_share(next(frames(video_in(f)))[1])) for f in posted_folders(shorts)]


def video_in(path):
    """A Short's video: itself, or its folder's short.mp4 (the one .mp4 of a /launch or meme Short has another name)."""
    path = Path(path)
    if not path.is_dir() or (path / "short.mp4").is_file():
        return path / "short.mp4" if path.is_dir() else path
    return next(iter(sorted(path.glob("*.mp4"))), path / "short.mp4")


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="Look for the four stops in finished videos; changes nothing.")
    parser.add_argument("paths", nargs="*", type=Path, help="Shorts' folders, or videos")
    parser.add_argument("--examples", action="store_true", help="list the example scripts that would draw a blurred band")
    args = parser.parse_args(argv)
    code = 0
    if args.examples:
        for path in examples():
            print(f"{path.relative_to(HERE)}: a shot has hide_subtitles with no \"tighter\"")
    for path in args.paths:
        try:
            log = path / "log.json"
            visuals = json.loads(log.read_text(encoding="utf-8")).get("visuals") if path.is_dir() and log.is_file() else None
            found = look(video_in(path), visuals)
        except (StopsError, OSError, ValueError, AttributeError) as e:
            print(f"ERROR {path}: {e}")
            code = 2
            continue
        bad = [f for f in found if not f.get("short")]
        print(f"{'STOP' if bad else 'OK  '} {path}")
        for f in found:
            print(f"     {line(f)}{' (too short to stop it)' if f.get('short') else ''}")
        code = max(code, 1 if bad else 0)
    return code


if __name__ == "__main__":
    import fastff
    import heavy
    if "--examples" not in sys.argv:
        heavy.main_guard("stops.py")
    fastff.use()
    sys.exit(main())
