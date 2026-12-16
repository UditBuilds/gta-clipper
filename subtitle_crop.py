"""Where the game's own subtitles are across the frame, and whether a shot's crop cuts them (Dec 16).

A game-audio shot lets a character talk, and GTA 6 writes the line at the bottom of the frame, centred, up to three quarters of
its width. A full-screen 9:16 crop of a 16:9 recording keeps the middle 32 % of it, a 1:1 card 56 %, a 4:5 card 45 %, a 16:9
card all of it. So before such a shot is used, the text is looked for in its own frames, with plain pixels (no model): thin
bright strokes that stay still for half a second, dense, in a row whose two ends are as far from the frame's middle.

Tried on 480 looks of 4 s at the owner's recordings (Dec 16), half of them with subtitles by the safety question's answers: by
eye on the frames where the two disagreed, it missed no subtitle (seven were lines the model hadn't said yes to), and three
times took something else for one: glare on water, a car's grille and grass.

Needs numpy (.venv-tts).
"""
import subprocess

FPS = 4                                   # looks a second; a subtitle stays up a second or more
BAND = (0.78, 0.98)                       # the rows of the frame a subtitle can be in (safety.SUBTITLE_BAND and a bit)
W = 1920                                  # every frame is looked at at this width: the numbers below are its pixels
BRIGHT, STROKE_W, STAND_OUT = 140, 13, 40 # a stroke: this bright (0-255), narrower than this, this much over what is round it
STILL = 2                                 # ...in this many looks in a row
LINE_H, STEP = 34, 6                      # a line of text is about this high; rows are tried every STEP
GAP = 60                                  # letters and words of one line are no further apart than this
OFF_CENTRE, MIN_W = 26, 110               # its middle is this close to the frame's, and it is this wide at least
DENSITY = (0.045, 0.20)                   # strokes a pixel of width, on an average row of the line
PAD = 0.01                                # room a crop must leave beside the text, as a share of the frame's width


def frames_of(path, start, seconds):
    """The band of the frame, gray, FPS times a second: an array (looks, rows, W)."""
    import numpy as np
    top, bottom = BAND
    rows = round((bottom - top) * W * 9 / 16)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(path), "-an", "-vf",
                          f"fps={FPS},crop=iw:ih*{bottom - top:.3f}:0:ih*{top:.3f},scale={W}:{rows}:flags=area,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    size = rows * W
    return np.frombuffer(raw[:len(raw) // size * size], np.uint8).reshape(-1, rows, W)


def strokes(gray):
    """Which pixels are thin bright strokes: much brighter than the row's brightness with every narrow peak taken off."""
    import numpy as np
    half = STROKE_W // 2

    def slide(x, pick):
        padded = np.pad(x, ((0, 0), (half, half)), mode="edge")
        return pick(np.lib.stride_tricks.sliding_window_view(padded, STROKE_W, axis=1), axis=2)
    flat = slide(slide(gray, np.min), np.max)
    return (gray >= BRIGHT) & (gray.astype(np.int16) - flat >= STAND_OUT)


def line_in(mask):
    """The widest line of text in one mask of still strokes, as (left, right) pixels, or None."""
    import numpy as np
    best = None
    for y in range(0, mask.shape[0] - LINE_H + 1, STEP):
        window = mask[y:y + LINE_H]
        on = np.flatnonzero(window.sum(0) >= 2)
        if len(on) < MIN_W // 8:
            continue
        for run in np.split(on, np.flatnonzero(np.diff(on) > GAP) + 1):
            left, right = int(run[0]), int(run[-1])
            width = right - left
            if width < MIN_W or abs((left + right) / 2 - W / 2) > OFF_CENTRE:
                continue
            part = window[:, left:right + 1]
            starts = (part[:, 1:] & ~part[:, :-1]).sum(1)          # strokes that begin, row by row
            dense = float(np.sort(starts)[-LINE_H // 2:].mean()) / width
            if DENSITY[0] <= dense <= DENSITY[1] and (best is None or width > best[1] - best[0]):
                best = (left, right)
    return best


def text_spread(path, start, seconds):
    """(left, right) of the widest line of the game's text at the bottom of start..start+seconds, as shares of the frame's
    width, or None when none is found."""
    import numpy as np
    looks = [strokes(f) for f in frames_of(path, start, seconds)]
    best = None
    for i in range(len(looks) - STILL + 1):
        got = line_in(np.logical_and.reduce(looks[i:i + STILL]))
        if got and (best is None or got[1] - got[0] > best[1] - best[0]):
            best = got
    return (best[0] / W, best[1] / W) if best else None


def cut_by(path, start, seconds, crop, size):
    """None when the crop (x, y, width, height in the video's own pixels, of its size) keeps every subtitle found in those
    seconds, else (the text's left and right, the crop's left and right), shares of the frame's width."""
    left, right = crop[0] / size[0], (crop[0] + crop[2]) / size[0]
    if left <= 0 and right >= 1:
        return None                       # the whole width is shown: nothing to look for
    text = text_spread(path, start, seconds)
    if text is None or (left <= text[0] - PAD and text[1] + PAD <= right):
        return None
    return (*text, left, right)
