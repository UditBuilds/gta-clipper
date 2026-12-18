"""Where the game's own subtitles are across the frame, and whether a shot's crop cuts them (Dec 16).

A game-audio shot lets a character talk, and GTA 6 writes the line at the bottom of the frame, centred, up to three quarters of
its width. A full-screen 9:16 crop of a 16:9 recording keeps the middle 32 % of it, a 1:1 card 56 %, a 4:5 card 45 %, a 16:9
card all of it. So before such a shot is used, the text is looked for in its own frames, with plain pixels (no model): thin
bright strokes that stay still for half a second, dense, in a row whose two ends are as far from the frame's middle.

Tried on 480 looks of 4 s at the owner's recordings (Dec 16), half of them with subtitles by the safety question's answers: by
eye on the frames where the two disagreed, it missed no subtitle (seven were lines the model hadn't said yes to), and three
times took something else for one: glare on water, a car's grille and grass.

What can't be looked at is never "no subtitles" (Dec 17, #2 of the review of PR 69): when ffmpeg fails or gives fewer than STILL
looks, SubtitleError says why, and make_short.game_audio_checks stops the shot. A crop is judged on its rows too: one that keeps
the frame's whole width but not the subtitle's rows cuts it as well.

Needs numpy (.venv-tts).
"""
import subprocess
from collections import namedtuple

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
ROWS = round((BAND[1] - BAND[0]) * W * 9 / 16)    # the band's rows at width W

# What cut_by found: the text's left and right and the crop's, shares of the frame's width (as until Dec 17), then the text's
# top and bottom and the crop's, shares of its height
Cut = namedtuple("Cut", "left right crop_left crop_right top bottom crop_top crop_bottom")


class SubtitleError(Exception):
    """The frames could not be looked at (ffmpeg failed, or too few came back): nothing is known of the subtitles there."""


def frames_of(path, start, seconds):
    """The band of the frame, gray, FPS times a second: an array (looks, rows, W). SubtitleError when ffmpeg fails or gives
    fewer than STILL looks (Dec 17: both read as "no subtitles")."""
    import numpy as np
    top, bottom = BAND
    done = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(path), "-an", "-vf",
                           f"fps={FPS},crop=iw:ih*{bottom - top:.3f}:0:ih*{top:.3f},scale={W}:{ROWS}:flags=area,format=gray",
                           "-f", "rawvideo", "-"], capture_output=True)
    if done.returncode:
        why = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise SubtitleError(f"ffmpeg could not read the frames of {path} at {start:.1f}-{start + seconds:.1f} s: "
                            f"{why[-1] if why else 'exit code ' + str(done.returncode)}")
    size = ROWS * W
    looks = np.frombuffer(done.stdout[:len(done.stdout) // size * size], np.uint8).reshape(-1, ROWS, W)
    need = max(STILL, int(round(seconds * FPS)) - 1)      # Dec 18 (#3): the whole shot, one look short at most
    if len(looks) < need:
        raise SubtitleError(f"only {len(looks)} frame(s) of {path} at {start:.1f}-{start + seconds:.1f} s could be read; "
                            f"{need} are needed to look at the whole shot (the file may end before it)")
    return looks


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
    """The widest line of text in one mask of still strokes, as (left, right, the first row of the line) pixels, or None."""
    found = lines_in(mask)
    return max(found, key=lambda x: x[1] - x[0]) if found else None


def lines_in(mask):
    """Every line of text in one mask of still strokes, as [(left, right, the first row of the line)] pixels (Dec 18)."""
    import numpy as np
    found = []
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
            if DENSITY[0] <= dense <= DENSITY[1]:
                found.append((left, right, y))
    return found


def text_box(path, start, seconds):
    """(left, right, top, bottom) of the widest line of the game's text at the bottom of start..start+seconds: left and right as
    shares of the frame's width, top and bottom of its height, or None when none is found. SubtitleError: see frames_of."""
    import numpy as np
    looks = [strokes(f) for f in frames_of(path, start, seconds)]
    found = []                           # Dec 18 (#3): every line, not only the widest, so a crop can't keep one and cut another
    for i in range(len(looks) - STILL + 1):
        found += lines_in(np.logical_and.reduce(looks[i:i + STILL]))
    if not found:
        return None
    row = lambda y: BAND[0] + (BAND[1] - BAND[0]) * y / ROWS
    return (min(x[0] for x in found) / W, max(x[1] for x in found) / W, row(min(x[2] for x in found)),
            row(max(x[2] for x in found) + LINE_H))


def text_spread(path, start, seconds):
    """(left, right) of the widest line of the game's text at the bottom of start..start+seconds, as shares of the frame's
    width, or None when none is found. SubtitleError: see frames_of."""
    box = text_box(path, start, seconds)
    return box[:2] if box else None


def cut_by(path, start, seconds, crop, size):
    """None when the crop (x, y, width, height in the video's own pixels, of its size) keeps every subtitle found in those
    seconds, else a Cut: the text's left and right and the crop's, shares of the frame's width, then the same of its height.
    A crop of the whole frame is never looked into. SubtitleError when the frames can't be looked at: that is no pass."""
    left, right = crop[0] / size[0], (crop[0] + crop[2]) / size[0]
    top, bottom = crop[1] / size[1], (crop[1] + crop[3]) / size[1]
    if left <= 0 and right >= 1 and top <= 0 and bottom >= 1:
        return None                       # the whole frame is shown: nothing to look for
    text = text_box(path, start, seconds)
    if text is None or (left <= text[0] - PAD and text[1] + PAD <= right and top <= text[2] - PAD and text[3] + PAD <= bottom):
        return None
    return Cut(text[0], text[1], left, right, text[2], text[3], top, bottom)
