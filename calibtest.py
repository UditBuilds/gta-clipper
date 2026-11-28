"""Unit checks for calibrate.py on made-up numbers and made-up HUDs, and two end-to-end runs on a made-up video.

No GTA V value is used here: the stars, bars and phone are invented, so these checks can't leak gta5's numbers
into a re-calibration. The bar finder is checked on 25 invented HUD layouts (2-4 bars, 3-10 px thick, any
height and colours, with or without a see-through edge, see-through bars, a bar that drains) mixed with frames
without the HUD. The end-to-end checks build a 12 s 640x360 video with ffmpeg (two coloured bars and a
dark/bright/grey "phone" that come and go over random colour blocks that change every frame, then a black
screen): one draws the bars by hand, the other finds them from one rough box and confirms the tool's guesses;
both measure, save and load the result with clip.py. They work in a temporary folder; profiles/ is not touched.
The star finder is checked on 8 invented star rows (2-6 slots, 6.5-12 px radius, any spacing and shape, some
slots unlit, the box loose and off-centre, digit-like strokes on some "no" pictures), and a third end-to-end run
finds an invented star row in the video, measures and saves it.

Each check prints PASS or FAIL with what it tests. A check that raises counts as FAIL (with the error), so a
missing function shows as a failure, not a crash. The last line is RESULT: PASS or FAIL; exit code 0 or 1.

Usage:  python calibtest.py
"""

import json
import math
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import calibrate as cal
import clip
import testkit

CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


def raises(fn, *args):
    try:
        fn(*args)
    except cal.CalibError:
        return True
    return False


@check
def times_parse():
    """m:ss, h:mm:ss and seconds parse; 1:75 and words are refused"""
    return (cal.parse_time("1:40") == 100.0 and cal.parse_time("1:02:03.5") == 3723.5 and cal.parse_time("95.5") == 95.5
            and raises(cal.parse_time, "1:75") and raises(cal.parse_time, "soon"))


def star_clicks(first_x, tip_y, r, spacing, slots, inner, low_angle=54, inner_angle=-54):
    cx, cy = first_x, tip_y + r
    return ((first_x, tip_y), (first_x + spacing * (slots - 1), tip_y),
            (cx + r * math.cos(math.radians(low_angle)), cy + r * math.sin(math.radians(low_angle))),
            (cx + inner * r * math.cos(math.radians(inner_angle)), cy + inner * r * math.sin(math.radians(inner_angle))))


@check
def star_geometry_from_four_clicks():
    """4 clicks on a made-up star (tip 100,20, radius 10, spacing 25, 4 slots, inner 0.45) give its numbers back"""
    g = cal.star_geometry(*star_clicks(100.0, 20.0, 10.0, 25.0, 4, 0.45), 4)
    return (abs(g["first_tip_x"] - 100) < 0.01 and abs(g["tip_y"] - 20) < 0.01 and abs(g["radius"] - 10) < 0.01
            and abs(g["tip_spacing"] - 25) < 0.001 and abs(g["inner"] - 0.45) < 0.001)


@check
def star_geometry_any_bottom_tip_and_inner_corner():
    """the other bottom tip (126 degrees) and another inner corner (162 degrees) give the same star"""
    g = cal.star_geometry(*star_clicks(50.0, 8.0, 6.0, 15.0, 3, 0.4, low_angle=126, inner_angle=162), 3)
    return abs(g["radius"] - 6) < 0.01 and abs(g["inner"] - 0.4) < 0.001


@check
def star_geometry_refuses_bad_clicks():
    """a lowest point above the top point, or a last star left of the first, is refused"""
    top, last, low, inner = star_clicks(100.0, 20.0, 10.0, 25.0, 4, 0.45)
    return raises(cal.star_geometry, top, last, (100, 15), inner, 4) and raises(cal.star_geometry, top, (90, 20), low, inner, 4)


def refused_with(fn, *args):
    """The CalibError message fn raises, or '' if it doesn't raise one."""
    try:
        fn(*args)
    except cal.CalibError as e:
        return str(e)
    return ""


@check
def star_clicks_on_the_wrong_spots_name_the_point():
    """point 3 on another star, 1 slot typed with point 2 on another star, point 4 far outside: each refused, naming it"""
    top, last, low, inner = star_clicks(100.0, 20.0, 10.0, 25.0, 4, 0.45)
    far_low = (40.0, low[1])
    far_inner = (inner[0] + 5, inner[1] + 60)
    return ("point 3" in refused_with(cal.star_geometry, top, last, far_low, inner, 4)
            and "1 star slot" in refused_with(cal.star_geometry, top, last, low, inner, 1)
            and "point 4" in refused_with(cal.star_geometry, top, last, low, far_inner, 4)
            and "point 4" in refused_with(cal.star_geometry, top, last, low, (100.0, 30.0), 4))


@check
def star_outlines_past_the_box_are_refused():
    """a star box that cuts off the stars' top points gives a problem naming the top of the box"""
    clicks = dict(zip(("top_first", "top_last", "low", "inner"), star_clicks(512.0, 14.0, 10.0, 30.0, 4, 0.45)))
    drawing = {"bars": [{"box": [20, 300, 60, 4]}, {"box": [90, 300, 40, 4]}],
               "stars": {"mode": "clicks", "box": [500, 20, 120, 30], "slots": 4, "clicks": clicks}, "phone": {"off": True}}
    _, notes = cal.geometry_profile("made_up", "Made Up", (640, 360), drawing)
    return "top" in dict(notes).get("stars", "") and "star box" in dict(notes)["stars"]


@check
def snapping_to_the_cell_grid():
    """phone box cut to whole cells; an area moves to the nearest cell edges, at least one cell, inside the box"""
    box = cal.snap_box([10.4, 20.2, 43.0, 17.9], (8, 4))
    a = cal.snap_area([13, 21, 10, 6], box, (8, 4))
    tiny = cal.snap_area([11, 21, 1, 1], box, (8, 4))
    edge = cal.snap_area([8, 18, 44, 20], box, (8, 4))  # less than a cell outside: cut to the box
    return box == [10, 20, 40, 16] and a == [10, 20, 16, 8] and tiny == [10, 20, 8, 4] and edge == box


@check
def a_phone_area_outside_the_box_is_refused():
    """an area drawn well outside the phone box is refused with a message naming it (it used to be cut down silently)"""
    box = cal.snap_box([100, 100, 80, 40], (8, 4))
    try:
        cal.snap_area([110, 150, 20, 30], box, (8, 4), "dark area")
    except cal.CalibError as e:
        return "dark area" in str(e) and "outside the phone box" in str(e)
    return False


@check
def bar_row_from_bar_boxes():
    """the minimap box takes the rows all bar boxes share; level boxes needed, no overlap side by side"""
    box, xr = cal.bar_row([[60, 10, 30, 6], [10, 11, 40, 6]])
    return (box == [10, 11, 80, 5] and xr == [[10, 50], [60, 90]] and raises(cal.bar_row, [[0, 0, 10, 3], [20, 5, 10, 3]])
            and raises(cal.bar_row, [[0, 0, 30, 4], [20, 0, 30, 4]]) and raises(cal.bar_row, [[0, 0, 30, 4]]))


@check
def limits_halfway_or_one_side():
    """at least: halfway to the nearest lower hidden value, else half the lowest shown; at most: the mirror image"""
    return (cal.at_least([50, 60], [10, 30, 70])[:2] == (40.0, "halfway")
            and cal.at_least([50, 60], [70, 90])[:2] == (25.0, "one side only")
            and cal.at_most([4, 6], [2, 20, 40])[:2] == (13.0, "halfway")
            and cal.at_most([4, 6], [1])[:2] == (14.0, "one side only"))


@check
def bar_colour_rule_from_frames():
    """a green bar: green must beat red and blue, limit halfway to the greenest hidden colour below the bar"""
    shown = [[40, 200, 50], [30, 180, 60]]
    hidden = [[100, 120, 100], [200, 50, 40]]
    any_of, rows = cal.fit_bar(1, shown, hidden, {})
    want = [[{"hi": "g", "lo": ["r", "b"], "min": (120 + 20) / 2}]]
    return any_of == want and rows[0]["how"] == "halfway"


@check
def a_bar_that_changes_colour_gets_two_groups():
    """a bar shown green on some frames and red on others passes on either colour"""
    any_of, _ = cal.fit_bar(1, [[30, 200, 40], [210, 40, 30]], [], {})
    return sorted(g[0]["hi"] for g in any_of) == ["g", "r"] and all(len(g) == 1 for g in any_of)


@check
def a_yellow_bar_tests_both_strong_channels():
    """a yellow bar (red and green strong, blue weak) gets two terms: red beats blue, green beats blue"""
    any_of, _ = cal.fit_bar(2, [[220, 200, 30], [210, 205, 40]], [], {})
    return len(any_of) == 1 and sorted((t["hi"], tuple(t["lo"])) for t in any_of[0]) == [("g", ("b",)), ("r", ("b",))]


@check
def dim_frames_of_a_bar_are_never_left_without_a_rule():
    """a green bar on dark and bright scenes (dim ones close to grey-green) gets one green rule that every shown frame
    passes; before, the dim frames got no rule at all and could never pass"""
    shown = [[60, 92, 58], [52, 84, 55], [90, 150, 86], [100, 160, 95], [70, 108, 66]]
    any_of, _ = cal.fit_bar(1, shown, [[30, 30, 30], [140, 120, 90]], {})
    rule = [[("rgb".index(t["hi"]), tuple("rgb".index(c) for c in t["lo"]), t["min"]) for t in g] for g in any_of]
    return (len(any_of) == 1 and [t["hi"] for t in any_of[0]] == ["g"]
            and all(clip.bar_colour_ok(c, rule) for c in shown))


@check
def every_coloured_frame_lands_in_one_group():
    """colour_groups: green and yellowish-green share one group, a red frame gets its own, a grey frame joins none"""
    cols = [[40, 200, 50], [35, 190, 45], [120, 180, 40], [100, 104, 98], [200, 40, 30]]
    groups = cal.colour_groups(cols)
    return (sorted(groups) == [(0,), (1,)] and len(groups[(1,)]) == 3 and groups[(0,)] == [[200, 40, 30]]
            and [100, 104, 98] not in groups[(1,)] + groups[(0,)])


@check
def a_black_frame_ticked_shown_does_not_wreck_the_limit():
    """a black bar on a frame ticked 'HUD shown' by mistake doesn't drag the limit down; it fails the rule instead"""
    shown = [[40, 200, 50], [50, 180, 60], [0, 0, 0]]
    any_of, _ = cal.fit_bar(1, shown, [[100, 120, 100]], {})
    rule = [[("rgb".index(t["hi"]), tuple("rgb".index(c) for c in t["lo"]), t["min"]) for t in g] for g in any_of]
    return any_of[0][0]["min"] == (120 + 20) / 2 and not clip.bar_colour_ok([0, 0, 0], rule)


@check
def a_wrong_frame_says_why():
    """hud_why names the bar that fails and the check it fails; phone_why names the failing phone part"""
    prof = SimpleNamespace(bar_rules=(((((1, (0, 2), 50.0),),)), ((((2, (0,), 40.0),),))), bar_min_sat=0.3,
                                bar_min_count=2, bar_min_distinct=30.0, phone_panel_range=(10.0, 60.0),
                                phone_face_max=8.0, phone_battery_min=90.0, phone_panel_spread=20.0, phone_panel_tint=10.0)
    hud = cal.hud_why([[40, 200, 50], [60, 100, 80]], prof)
    phone = cal.phone_why({"face_max": 30.0, "battery_mean": 120.0, "panel_min": 20.0, "panel_max": 30.0,
                           "panel_tint": 4}, prof)
    return ("1 of 2 bars pass" in hud and "bar 2" in hud and "blue beats red by 20, needs 40" in hud
            and phone == "dark area's brightest cell 30, needs at most 8")


@check
def a_grey_bar_has_no_rule():
    """a bar box drawn on grey gives no colour rule (the page then says so)"""
    any_of, _ = cal.fit_bar(1, [[120, 125, 118]], [], {})
    return any_of == []


@check
def an_override_wins():
    """a number typed in 'Use instead' replaces the fitted limit and is marked as set by you"""
    any_of, rows = cal.fit_bar(1, [[40, 200, 50]], [], {"bar1.g.g": 33.0})
    return any_of[0][0]["min"] == 33.0 and rows[0]["how"] == "set by you"


@check
def drawing_makes_a_profile_clip_loads():
    """a made-up drawing on a 640x360 frame becomes a profile clip.load_profile accepts, phone areas on the grid"""
    drawing = {"bars": [{"box": [20, 300, 60, 4]}, {"box": [90, 300, 40, 4]}],
               "stars": {"mode": "clicks", "box": [500, 10, 120, 30], "slots": 4,
                         "clicks": dict(zip(("top_first", "top_last", "low", "inner"),
                                            star_clicks(512.0, 14.0, 10.0, 30.0, 4, 0.45)))},
               "phone": {"box": [500, 200, 100, 80], "dark": [505, 203, 50, 10], "bright": [560, 220, 9, 7],
                         "grey": [[505, 250, 30, 20]]}}
    prof, notes = cal.geometry_profile("made_up", "Made Up", (640, 360), drawing)
    with tempfile.TemporaryDirectory() as tmp:
        p = cal.load(prof, Path(tmp) / "made_up.json")
    return (not notes and p.frame == (640, 360) and p.bar_segments == ((20, 80), (90, 130)) and p.bar_min_count == 2
            and len(p.star_tips_x) == 4 and p.phone_box == (500, 200, 96, 80)
            and all((x0 - 500) % 8 == 0 and (y0 - 200) % 4 == 0 for x0, _, y0, _ in (p.phone_face, p.phone_battery)))


@check
def boxes_past_the_picture_edge_are_cut_to_it():
    """boxes dragged past the picture's edges are cut to them, so clip.py loads the profile; boxes inside are
    unchanged; a box wholly outside is refused with its name; the drawing itself is not changed"""
    drawing = {"bars": [{"box": [-5, 300, 85, 4]}, {"box": [90, 300, 40, 4]}],
               "stars": {"mode": "clicks", "box": [500, 10, 150, 30], "slots": 4,
                         "clicks": dict(zip(("top_first", "top_last", "low", "inner"),
                                            star_clicks(512.0, 14.0, 10.0, 30.0, 4, 0.45)))},
               "phone": {"box": [500.4, 200, 100, 180.6], "dark": [505, 203, 50, 10], "bright": [560, 220, 9, 7],
                         "grey": [[505, 340, 30, 40]]}}
    before = json.dumps(drawing)
    prof, notes = cal.geometry_profile("made_up", "Made Up", (640, 360), drawing)
    with tempfile.TemporaryDirectory() as tmp:
        p = cal.load(prof, Path(tmp) / "made_up.json")
    inside = cal.in_frame([10.4, 20.2, 43.0, 17.9], (640, 360)) == [10.4, 20.2, 43.0, 17.9]
    try:
        cal.in_frame([700, 10, 20, 20], (640, 360), "phone box")
        outside = False
    except cal.CalibError as e:
        outside = "phone box" in str(e) and "outside the picture" in str(e)
    return (not notes and json.dumps(drawing) == before and p.bar_segments == ((0, 80), (90, 130))
            and p.phone_box == (500, 200, 96, 160) and p.star_box == (500, 10, 140, 30) and inside and outside)


@check
def rules_switched_off():
    """stars and phone switched off: the profile loads with both rules off"""
    prof, notes = cal.geometry_profile("made_up", "Made Up", (640, 360),
                                       {"bars": [{"box": [20, 300, 60, 4]}, {"box": [90, 300, 40, 4]}],
                                        "stars": {"off": True}, "phone": {"off": True}})
    with tempfile.TemporaryDirectory() as tmp:
        p = cal.load(prof, Path(tmp) / "made_up.json")
    return not notes and not p.stars_on and not p.phone_on


def hsv(h, s, v):
    """RGB 0-255 from hue (degrees), saturation and value (0-1)."""
    c = v * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    r, g, b = [(c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x)][int(h // 60) % 6]
    return [round((t + v - c) * 255) for t in (r, g, b)]


def made_up_hud(seed, w=160, h=40, shown=14, hidden=5):
    """Frames (RGB bytes, w x h) of an invented HUD: 2-4 coloured bars in one row, 3-10 px thick, at a random
    height, maybe with a see-through dark edge round them, maybe see-through themselves, maybe one bar part-empty
    on some frames; over a random blocky scene that changes every frame. Plus frames with the scene only.
    Returns (frames with the HUD, frames without, true rows (y0, y1), true bars [(x0, x1)])."""
    rng = random.Random(seed)
    thick = rng.randint(3, 10)
    y0 = rng.randint(6, h - thick - 6)
    k = rng.randint(2, 4)
    hue0 = rng.uniform(0, 360)
    hues = [(hue0 + i * 360 / k + rng.uniform(-15, 15)) % 360 for i in range(k)]
    x, bars = rng.randint(4, 14), []
    for _ in range(k):
        bw = rng.randint(14, max(15, (w - 30) // k - 6))
        bars.append((x, x + bw))
        x += bw + rng.randint(2, 6)
    colours = [hsv(hu, rng.uniform(0.55, 0.95), rng.uniform(0.5, 0.9)) for hu in hues]
    edge, alpha, part_empty = rng.random() < 0.6, rng.choice([1.0, 1.0, 0.85]), rng.random() < 0.5

    def frame(with_hud):
        cell = rng.choice([4, 8, 16])
        light = rng.uniform(0.15, 1.0)
        # the first bar drains from the right on 30 % of frames (like health or a special ability running down)
        fill = rng.uniform(0.3, 0.9) if part_empty and rng.random() < 0.3 else 1.0
        blocks = {}
        px = bytearray(w * h * 3)
        for yy in range(h):
            for xx in range(w):
                key = (xx // cell, yy // cell)
                if key not in blocks:
                    blocks[key] = hsv(rng.uniform(0, 360), rng.uniform(0, 0.8), rng.uniform(0.1, 1.0) * light)
                c = [min(255, max(0, v + rng.randint(-6, 6))) for v in blocks[key]]
                if with_hud:
                    if edge and bars[0][0] - 2 <= xx < bars[-1][1] + 2 and y0 - 3 <= yy < y0 + thick + 3:
                        c = [round(v * 0.35) for v in c]
                    for i, (a, b) in enumerate(bars):
                        if a <= xx < b and y0 <= yy < y0 + thick:
                            full = colours[i]
                            if i == 0 and xx >= a + (b - a) * fill:
                                full = [round(v * 0.35) for v in full]  # the empty part of a bar
                            bright = 1 + rng.uniform(-0.08, 0.08)
                            c = [min(255, round((alpha * f * bright + (1 - alpha) * v))) for f, v in zip(full, c)]
                px[(yy * w + xx) * 3:(yy * w + xx) * 3 + 3] = bytes(c)
        return bytes(px)
    return [frame(True) for _ in range(shown)], [frame(False) for _ in range(hidden)], (y0, y0 + thick), bars


@check
@testkit.full
def bars_found_on_made_up_huds():
    """on 25 invented HUD layouts, mixed with frames without the HUD, find_strips finds every bar, inside the bar,
    on rows inside the bars (at most an edge row lost each side)"""
    bad = []
    for seed in range(25):
        with_hud, without, (y0, y1), bars = made_up_hud(seed)
        frames = with_hud + without
        random.Random(seed).shuffle(frames)
        try:
            got = cal.find_bars_in(frames, 160, 40)
        except cal.CalibError as e:
            bad.append(f"seed {seed}: {e}")
            continue
        r0, r1 = got["rows"]
        rows_ok = y0 <= r0 < r1 <= y1 and r1 - r0 >= (y1 - y0) - 2
        bars_ok = len(got["bars"]) == len(bars) and all(a <= c < d <= b for (c, d), (a, b) in zip(got["bars"], bars))
        if not (rows_ok and bars_ok):
            bad.append(f"seed {seed}: rows {got['rows']} want inside {(y0, y1)}, bars {got['bars']} want inside {bars}")
    if bad:
        print("    " + "\n    ".join(bad))
    return not bad


@check
def no_bars_or_one_bar_is_refused():
    """a box with only scene in it, or with a single coloured bar, is refused with a plain message"""
    with_hud, without, _, _ = made_up_hud(3)
    one = made_up_hud(4)  # keep only its first bar by painting the others over with scene from a frame without the HUD
    w, h = 160, 40
    first_end = one[3][0][1]
    single = []
    for fr, bg in zip(one[0], one[1] * 3):
        px = bytearray(fr)
        for yy in range(h):
            px[(yy * w + first_end) * 3:(yy * w + w) * 3] = bg[(yy * w + first_end) * 3:(yy * w + w) * 3]
        single.append(bytes(px))
    return ("no coloured bars" in refused_with(cal.find_strips, without * 3, w, h)
            and "only one coloured bar" in refused_with(cal.find_strips, single, w, h))


def bar_row_frames(bars, n=12, drain=None, icon=None, seed=11, w=200, h=16):
    """n frames (RGB bytes, w x h) of coloured bars [(x0, x1, rgb)] on rows 6-10 over a random blocky scene.
    drain (x0, x1): those columns of the bars are a dark, nearly grey empty part on the first half of the frames.
    icon (x0, x1): a black map icon over rows 4-12 there on frame n // 2 (one of the frames with the bar full)."""
    rng = random.Random(seed)
    out = []
    for f in range(n):
        px = bytearray(w * h * 3)
        blocks = {}
        for yy in range(h):
            for xx in range(w):
                key = (xx // 8, yy // 8)
                if key not in blocks:
                    blocks[key] = hsv(rng.uniform(0, 360), rng.uniform(0, 0.8), rng.uniform(0.1, 1.0))
                c = blocks[key]
                for x0, x1, rgb in bars:
                    if x0 <= xx < x1 and 6 <= yy < 10:
                        c = (55, 68, 55) if drain and drain[0] <= xx < drain[1] and f < n // 2 else rgb
                if icon and f == n // 2 and icon[0] <= xx < icon[1] and 4 <= yy < 12:
                    c = (10, 10, 10)
                px[(yy * w + xx) * 3:(yy * w + xx) * 3 + 3] = bytes(c)
        out.append(bytes(px))
    return out


@check
def a_part_empty_bar_under_a_map_icon_stays_one_bar():
    """a bar empty on its right part on half the frames, with a map icon over that part on one more frame, was cut
    in two (a guided run on real footage found 5 bars where there are 3, and missed the minimap on 6 % of the
    picture); the narrow piece is now joined back: 2 bars, the first one whole. Two separate bars of one colour,
    each wider than a piece, stay two"""
    green, blue = (60, 190, 70), (60, 130, 200)
    cut = cal.find_strips(bar_row_frames([(10, 140, green), (146, 190, blue)], drain=(70, 140), icon=(122, 130)),
                          200, 16)
    twins = cal.find_strips(bar_row_frames([(10, 60, green), (66, 120, green), (126, 180, blue)]), 200, 16)
    return (len(cut["bars"]) == 2 and cut["bars"][0][0] <= 12 and cut["bars"][0][1] >= 136
            and cut["names"][0] == "green"
            and len(twins["bars"]) == 3 and twins["bars"][0][1] <= 60 and twins["bars"][1][0] >= 66)


@check
def hud_guess_from_the_found_bars():
    """the tool's guess is 'shown' on frames with the invented HUD and 'hidden' on frames without it"""
    with_hud, without, _, _ = made_up_hud(7)
    found = cal.find_bars_in(with_hud + without, 160, 40)
    return (all(cal.hud_guess(f, 160, found)[0] == "shown" for f in with_hud)
            and all(cal.hud_guess(f, 160, found)[0] == "hidden" for f in without))


@check
def label_summary_counts_guesses():
    """kept, changed, not sure and no-guess labels are counted per question"""
    frames = [{"labels": {"hud": "shown", "stars": "no", "phone": "?"}, "suggest": {"hud": "shown", "stars": "no", "phone": "no"}},
              {"labels": {"hud": "hidden", "stars": "yes", "phone": None}, "suggest": {"hud": "shown", "stars": "no", "phone": "no"}},
              {"labels": {"hud": "shown", "stars": None, "phone": None}, "suggest": {"hud": None, "stars": "no", "phone": "no"}}]
    s = cal.label_summary(frames)
    return (s["hud"] == {"guess_kept": 1, "guess_changed": 1, "not_sure": 0, "no_guess": 1}
            and s["stars"] == {"guess_kept": 1, "guess_changed": 1, "not_sure": 0, "no_guess": 0}
            and s["phone"] == {"guess_kept": 0, "guess_changed": 0, "not_sure": 1, "no_guess": 0})


def made_up_video(path):
    """12 s, 640x360: two bars (green, blue) and a phone (dark face, bright icon, grey panel) over a scene of random
    20 px colour blocks that changes every frame (a still test pattern would have coloured columns that never move,
    which nothing in a game does). Shown 0-3 s and 6-9 s (phone 0-3 s only); 3-6 s and 9-10.8 s neither (stands in
    for a menu); 10.8-12 s a black screen."""
    on = "between(t,0,3)+between(t,6,9)"
    ph = "between(t,0,3)"
    vf = ("scale=640:360:flags=neighbor,"
          f"drawbox=x=20:y=298:w=64:h=8:color=0x20c040:t=fill:enable='{on}',"
          f"drawbox=x=90:y=298:w=44:h=8:color=0x3070e0:t=fill:enable='{on}',"
          f"drawbox=x=496:y=196:w=112:h=96:color=0x202020:t=fill:enable='{ph}',"
          f"drawbox=x=504:y=200:w=56:h=12:color=0x040404:t=fill:enable='{ph}',"
          f"drawbox=x=560:y=220:w=16:h=8:color=0xe8e8e8:t=fill:enable='{ph}',"
          f"drawbox=x=504:y=248:w=40:h=24:color=0x5a5a5a:t=fill:enable='{ph}',"
          "drawbox=x=0:y=0:w=640:h=360:color=black:t=fill:enable='between(t,10.8,12)'")
    scene = "color=c=gray:s=32x18:r=30:d=12,format=yuv444p,noise=alls=100:allf=t+u"
    subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", scene,
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(path)],
                   check=True)


PHONE_DRAWING = {"box": [496, 196, 112, 96], "dark": [506, 202, 50, 8], "bright": [562, 221, 10, 6],
                 "grey": [[508, 252, 30, 16]]}


@check
def end_to_end_bars_found_and_guesses_confirmed():
    """made-up video: the black frame is guessed black; one rough box finds both bars on their rows; the HUD guesses
    match the video; with the guesses confirmed (phone ones changed) Measure gets every frame right, and the saved
    profile says the bars were found by the tool and how many guesses were kept or changed"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = cal.CALIB_ROOT, clip.PROFILE_DIR
        cal.CALIB_ROOT, clip.PROFILE_DIR = tmp / "calib", tmp / "profiles"
        try:
            video = tmp / "made_up.mp4"
            made_up_video(video)
            s = cal.Session("made_up")
            s.add(video, ["0:01", "1.5", "2.5", "4", "5", "7", "8", "10.5", "11.5"])
            frames = s.data["frames"]
            black_ok = [f["black"] for f in frames] == [False] * 8 + [True]
            s.find_bars([10, 284, 140, 34])
            bars = [b["box"] for b in s.data["drawing"]["bars"]]
            bars_ok = (len(bars) == 2 and all(298 <= b[1] and b[1] + b[3] <= 306 for b in bars)
                       and 20 <= bars[0][0] and bars[0][0] + bars[0][2] <= 84
                       and 90 <= bars[1][0] and bars[1][0] + bars[1][2] <= 134)
            want = {f["id"]: "shown" if f["time_s"] < 3 or 6 <= f["time_s"] < 9 else "hidden" for f in frames}
            guesses_ok = all(f["suggest"]["hud"] == want[f["id"]] for f in frames)
            for f in frames:  # "Looks right" on every picture, then the 3 phone calls changed to "yes"
                f["labels"] = {k: f["suggest"][k] for k in ("hud", "stars", "phone")}
                if f["time_s"] < 3:
                    f["labels"]["phone"] = "yes"
            s.data["game"] = "Made Up"
            s.data["drawing"].update({"stars": {"off": True}, "phone": dict(PHONE_DRAWING)})
            report, _ = s.measure()
            frames_right = all(x["want"][k] == x["got"][k] for x in report["frames"] for k in ("hud", "phone"))
            out, _ = s.save_profile(force_with_problems=True)
            cal_block = json.loads(out.read_text(encoding="utf-8"))["calibration"]
        finally:
            cal.CALIB_ROOT, clip.PROFILE_DIR = old
    labels = cal_block["labels"]
    return (black_ok and bars_ok and guesses_ok and frames_right and cal_block["bars"].startswith("found by the tool")
            and labels["hud"]["guess_kept"] == 9 and labels["phone"] == {"guess_kept": 6, "guess_changed": 3,
                                                                         "not_sure": 0, "no_guess": 0})


@check
def end_to_end_on_a_made_up_video():
    """add 8 frames, label, draw the bars by hand, measure (bars and phone ready, every frame right), save, clip.py loads it"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = cal.CALIB_ROOT, clip.PROFILE_DIR
        cal.CALIB_ROOT, clip.PROFILE_DIR = tmp / "calib", tmp / "profiles"
        try:
            video = tmp / "made_up.mp4"
            made_up_video(video)
            s = cal.Session("made_up")
            s.add(video, ["0:01", "1.5", "2.5", "4", "5", "7", "8", "10.5"])
            for f in s.data["frames"]:
                t = f["time_s"]
                shown = t < 3 or 6 <= t < 9
                f["labels"] = {"hud": "shown" if shown else "hidden", "stars": None, "phone": "yes" if t < 3 else "no"}
            s.data["game"] = "Made Up"
            s.data["drawing"] = {"bars": [{"box": [24, 300, 56, 4]}, {"box": [94, 300, 36, 4]}], "stars": {"off": True},
                                 "phone": dict(PHONE_DRAWING)}
            report, _ = s.measure()
            frames_right = all(x["want"][k] == x["got"][k] for x in report["frames"] for k in ("hud", "phone"))
            statuses = {k: v["status"] for k, v in report["rules"].items()}
            out, _ = s.save_profile(force_with_problems=True)
            again = raises(s.save_profile, True)
            p = clip.load_profile("made_up")
            saved = json.loads(out.read_text(encoding="utf-8"))
        finally:
            cal.CALIB_ROOT, clip.PROFILE_DIR = old
    return (frames_right and statuses["minimap"] in ("ready", "check") and statuses["phone"] in ("ready", "check")
            and statuses["stars"] == "off" and again and p.phone_on and not p.stars_on
            and saved["calibration"]["frames"] == 8 and "inherited" in saved["calibration"])


# --- The star finder (fit_stars) on made-up star rows ---

def star_points(tip_x, tip_y, r, inner):
    """clip.py's star: 5 points, the top one straight up, as 10 corners."""
    return [(tip_x + rr * math.cos(a), tip_y + r + rr * math.sin(a)) for i in range(10)
            for a, rr in [(-math.pi / 2 + i * math.pi / 5, r if i % 2 == 0 else r * inner)]]


def inside_polygon(poly, x, y):
    hit = False
    for i in range(len(poly)):
        (ax, ay), (bx, by) = poly[i], poly[i - 1]
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def to_outline(poly, x, y):
    def seg(a, b):
        (ax, ay), (bx, by) = a, b
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(x - ax - t * dx, y - ay - t * dy)
    return min(seg(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def draw_stars(w, h, stars, lit, under=None, outline=1.2):
    """RGBA pixels (lists) of star outlines: a dark outline round a white (lit) or grey (unlit) fill, 3x3 samples a
    pixel, painted over under (RGB lists) or over transparent."""
    px = under or [[0, 0, 0, 0] for _ in range(w * h)]
    for k, poly in enumerate(stars):
        fill = (235, 235, 235) if k < lit else (110, 110, 110)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        for y in range(max(0, int(min(ys)) - 2), min(h, int(max(ys)) + 3)):
            for x in range(max(0, int(min(xs)) - 2), min(w, int(max(xs)) + 3)):
                acc, cov = [0.0, 0.0, 0.0], 0
                for sy in (0.17, 0.5, 0.83):
                    for sx in (0.17, 0.5, 0.83):
                        if to_outline(poly, x + sx, y + sy) < outline:
                            c = (15, 15, 15)
                        elif inside_polygon(poly, x + sx, y + sy):
                            c = fill
                        else:
                            continue
                        cov += 1
                        acc = [a + b for a, b in zip(acc, c)]
                if cov:
                    o = px[y * w + x]
                    if under is None:
                        px[y * w + x] = [round(a / cov) for a in acc] + [round(255 * cov / 9)]
                    else:
                        px[y * w + x] = [(acc[i] + o[i] * (9 - cov)) / 9 for i in range(3)]
    return px


def scene_box(w, h, rng):
    """A changing scene behind the HUD: random 6 px colour blocks."""
    blocks = {(i, j): [rng.randrange(256) for _ in range(3)] for i in range(w // 6 + 1) for j in range(h // 6 + 1)}
    return [list(blocks[(x // 6, y // 6)]) for y in range(h) for x in range(w)]


def digits(px, w, h, rng):
    """Digit-like white strokes, the kind of text that sits in a star row without stars (ammo, cash)."""
    for _ in range(rng.randint(3, 6)):
        x0, y0 = rng.randrange(0, w - 8), rng.randrange(0, max(1, h - 12))
        for y in range(y0, min(h, y0 + rng.randint(8, 14))):
            for x in range(x0, min(w, x0 + rng.randint(2, 7))):
                px[y * w + x] = [240, 240, 240]
    return px


def to_bytes(px):
    return bytes(max(0, min(255, round(v))) for p in px for v in p[:3])


def made_up_star_row(seed):
    """A random star row in a loose, off-centre box: (w, h, true layout, "yes" pictures, "no" pictures)."""
    rng = random.Random(seed)
    n, r, inner = rng.randint(2, 6), rng.uniform(6.5, 12), rng.uniform(0.38, 0.55)
    spacing = r * rng.uniform(2.05, 2.6)
    tip_x, tip_y = rng.uniform(3, 15) + r * cal.COS18, rng.uniform(2, 7)
    w = math.ceil(tip_x + spacing * (n - 1) + r * cal.COS18 + rng.uniform(3, 15))
    h = math.ceil(tip_y + r * (1 + cal.SIN54) + rng.uniform(2, 7))
    stars = [star_points(tip_x + k * spacing, tip_y, r, inner) for k in range(n)]
    yes = [to_bytes(draw_stars(w, h, stars, rng.randint(1, n), scene_box(w, h, rng))) for _ in range(5)]
    no = [to_bytes(digits(scene_box(w, h, rng), w, h, rng) if rng.random() < 0.5 else scene_box(w, h, rng))
          for _ in range(6)]
    return w, h, {"tip_x": tip_x, "spacing": spacing, "tip_y": tip_y, "r": r, "slots": n}, yes, no


def star_fit_matches(fit, true, x0, y0):
    """slots exact; every star's middle within 1 px across and down; the radius from the outline's middle to 2.5 px
    past it (the fit follows the outer edge of the dark outline, which is what you see as the star's edge)."""
    mids_ok = all(abs((fit["first_tip_x"] - x0 + k * fit["tip_spacing"]) - (true["tip_x"] + k * true["spacing"])) <= 1.0
                  for k in range(true["slots"]))
    return (fit["slots"] == true["slots"] and mids_ok
            and abs((fit["tip_y"] - y0 + fit["radius"]) - (true["tip_y"] + true["r"])) <= 1.0
            and true["r"] - 0.5 <= fit["radius"] <= true["r"] + 2.5)


@check
@testkit.full
def stars_found_in_made_up_star_rows():
    """8 made-up star rows (2-6 slots, 6.5-12 px, some unlit, loose box, text on some 'no' pictures): the tool
    finds the number of slots, every star's middle within 1 px, the size to the outline's outer edge, and the
    outlines separate the pictures with stars from those without (clip.star_score)"""
    bad = []
    for seed in range(8):
        w, h, true, yes, no = made_up_star_row(seed)
        fit = cal.fit_stars([100, 50, w, h], yes, no)
        if not (star_fit_matches(fit, true, 100, 50) and fit["separates"] and not fit["confirmed"]):
            bad.append(seed)
    if bad:
        print(f"    rows found wrong: {bad}")
    return not bad


@check
def star_slots_typed_in_are_used():
    """with the number of slots typed in, the tool finds that many (here one fewer than the row has: the outlines
    sit on stars, evenly spaced) and records that the number was typed"""
    w, h, true, yes, no = made_up_star_row(3)
    fit = cal.fit_stars([0, 0, w, h], yes, no, slots=true["slots"] - 1)
    return fit["slots"] == true["slots"] - 1 and fit["slots_typed"] and fit["separates"]


@check
def too_few_star_pictures_are_refused():
    """fewer than 2 'stars: yes' or 2 'stars: no' pictures: refused with a message saying what to label"""
    w, h, _, yes, no = made_up_star_row(1)
    msgs = []
    for y, n in ((yes[:1], no), (yes, no[:1])):
        try:
            cal.fit_stars([0, 0, w, h], y, n)
            msgs.append("")
        except cal.CalibError as e:
            msgs.append(str(e))
    return "'stars: yes'" in msgs[0] and "'stars: no'" in msgs[1]


@check
def a_found_star_row_is_used_once_confirmed():
    """the found outline goes into the profile only once confirmed, and only for the box it was found in"""
    w, h, _, yes, no = made_up_star_row(2)
    box = [400, 10, w, h]
    fit = cal.fit_stars(box, yes, no)
    bars = [{"box": [20, 300, 60, 4]}, {"box": [90, 300, 40, 4]}]
    notes = {}
    for case, stars in (("new", {"box": box, "fit": dict(fit)}),
                        ("moved", {"box": [401, 10, w, h], "fit": dict(fit, confirmed=True)}),
                        ("ok", {"box": box, "fit": dict(fit, confirmed=True), "clicks": {"top_first": [1, 1]}})):
        prof, n = cal.geometry_profile("made_up", "Made Up", (640, 360), {"bars": bars, "stars": stars, "phone": {"off": True}})
        notes[case] = dict(n).get("stars", "")
    with tempfile.TemporaryDirectory() as tmp:
        p = cal.load(prof, Path(tmp) / "made_up.json")
    return ("Looks right" in notes["new"] and "box changed" in notes["moved"] and notes["ok"] == ""
            and p.stars_on and len(p.star_tips_x) == fit["slots"] and p.star_radius == fit["radius"]
            and cal.star_source({"fit": dict(fit, confirmed=True)}).startswith("found by the tool")
            and cal.star_source({"mode": "clicks"}) == "from 4 clicks")


def png_rgba(path, w, h, px):
    """A plain RGBA PNG (no filtering), standard library only."""
    raw = b"".join(b"\0" + bytes(v for p in px[y * w:(y + 1) * w] for v in p) for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@check
@testkit.full
def end_to_end_stars_found_in_a_made_up_video():
    """made-up video with a row of 5 stars (2 lit) shown with the HUD: one box round the row, the tool finds 5
    slots on the stars from the labelled pictures, you confirm, Measure gets the stars right on every picture and
    the saved profile says the stars were found by the tool"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = cal.CALIB_ROOT, clip.PROFILE_DIR
        cal.CALIB_ROOT, clip.PROFILE_DIR = tmp / "calib", tmp / "profiles"
        try:
            sw, sh, r, spacing = 120, 26, 9.0, 21.0
            stars = [star_points(12 + k * spacing, 3, r, 0.45) for k in range(5)]
            png_rgba(tmp / "stars.png", sw, sh, draw_stars(sw, sh, stars, 2))
            plain = tmp / "plain.mp4"
            made_up_video(plain)
            video = tmp / "made_up.mp4"
            subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", str(plain),
                            "-i", str(tmp / "stars.png"), "-filter_complex",
                            "[0][1]overlay=x=470:y=20:enable='between(t,0,3)+between(t,6,9)'",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(video)],
                           check=True)
            s = cal.Session("made_up")
            s.add(video, ["0:01", "1.5", "2.5", "4", "5", "7", "8", "10.5"])
            for f in s.data["frames"]:
                t = f["time_s"]
                shown = t < 3 or 6 <= t < 9
                f["labels"] = {"hud": "shown" if shown else "hidden", "stars": "yes" if shown else "no",
                               "phone": "yes" if t < 3 else "no"}
            s.data["game"] = "Made Up"
            s.data["drawing"] = {"bars": [{"box": [24, 300, 56, 4]}, {"box": [94, 300, 36, 4]}],
                                 "stars": {"box": [462, 14, 136, 38]}, "phone": dict(PHONE_DRAWING)}
            fit, message = s.fit_stars()
            true = {"tip_x": 470 + 12 - 462, "spacing": spacing, "tip_y": 20 + 3 - 14, "r": r, "slots": 5}
            found_ok = star_fit_matches(fit, true, 462, 14) and fit["separates"] and "Found 5 star slots" in message
            s.data["drawing"]["stars"]["fit"]["confirmed"] = True
            report, _ = s.measure()
            frames_right = all(x["want"][k] == x["got"][k] for x in report["frames"] for k in ("hud", "stars", "phone"))
            status = report["rules"]["stars"]["status"]
            out, _ = s.save_profile(force_with_problems=True)
            saved = json.loads(out.read_text(encoding="utf-8"))
        finally:
            cal.CALIB_ROOT, clip.PROFILE_DIR = old
    return (found_ok and frames_right and status in ("ready", "check") and saved["stars"]["slots"] == 5
            and saved["calibration"]["stars"].startswith("found by the tool"))


# --- GTA 6 (launch-fixes): a minimap with no bars (its player arrow is checked), and stars counted by colour ---
# Made-up HUDs again: an arrow, a star row and a wallet drawn at invented places, sizes and colours.

def made_up_gta6_profile(tmp, centre=(60.5, 70.5), first=40.0, spacing=24.0, tip_y=8.0, r=10.0, slots=4):
    data = {"name": "six_test", "game": "Made-up game", "frame": [320, 180], "stretch": {"min_s": 1.5, "pad_s": 0.5},
            "minimap": {"method": "arrow", "box": [round(centre[0]) - 15, round(centre[1]) - 15, 31, 31],
                        "centre": list(centre), "min_share": 0.2},
            "stars": {"on": True, "method": "gta6", "box": [24, 2, 112, 30], "slots": slots, "first_tip_x": first,
                      "tip_spacing": spacing, "tip_y": tip_y, "radius": r, "inner": 0.42, "min_score": 0.5,
                      "boost": 3.0},
            "phone": {"on": False}}
    path = Path(tmp) / "six_test.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return clip.load_profile("six_test", path)


def gta6_hud_frame(prof, arrow=True, lit=(), styles=None, wallet=False, bg=None, seed=1, camera=False):
    """One HUD frame in clip.hud_filter's layout for a made-up GTA 6 profile: a busy background, the player arrow
    (a dark disc with a white pointer) or not, and star slots drawn lit ("red", "outline" or "white") or empty. camera:
    the security-camera icon where the last star is (a red disc with a thin dark rim and a white camera in it), as GTA 6
    shows it in a robbery with no star in the row (measured on _132609 and _131054, Nov 28)."""
    rnd = random.Random(seed)
    w = prof.hud_w
    rows = prof.star_box[3] + prof.bar_box[3] + prof.phone_rows
    buf = bytearray(prof.frame_bytes)
    base = bg or (rnd.randrange(40, 200), rnd.randrange(40, 200), rnd.randrange(40, 200))
    for y in range(rows):
        for x in range(w):
            i = (y * w + x) * 3
            buf[i:i + 3] = bytes(max(0, min(255, c + rnd.randrange(-25, 26))) for c in base)
    sx, sy = prof.star_box[:2]
    polys = clip.star_polygons(prof)
    styles = styles or {}
    for k, poly in enumerate(polys):
        style = styles.get(k, "red") if k in lit else "empty"
        for y in range(prof.star_box[3]):
            for x in range(prof.star_box[2]):
                px, py = sx + x + 0.5, sy + y + 0.5
                if not clip.point_inside(px, py, poly):
                    continue
                d = clip.edge_dist(px, py, poly)
                i = (y * w + x) * 3
                old = buf[i:i + 3]
                if style == "red":
                    col = (25, 20, 22) if d < 1.0 else (175, 35, 45)
                elif style == "outline":
                    col = (45, 30, 35) if d < 1.5 else (150, 150, 155)
                elif style == "white":
                    col = (40, 40, 40) if d < 1.0 else (235, 235, 235) if d < 2.4 else (170, 170, 172)
                else:   # an empty slot: a faint see-through grey over the background
                    col = tuple(round(0.75 * c + 0.25 * 150) for c in old)
                buf[i:i + 3] = bytes(col)
        if wallet and k == len(polys) - 1:   # the money's wallet: a green icon on a dark disc, where the last star is
            cx, cy = prof.star_tips_x[k], prof.star_tip_y + prof.star_radius
            for y in range(prof.star_box[3]):
                for x in range(prof.star_box[2]):
                    d = math.hypot(sx + x + 0.5 - cx, sy + y + 0.5 - cy)
                    if d <= prof.star_radius:
                        i = (y * w + x) * 3
                        green = abs(sx + x - cx) < 4 and abs(sy + y - cy) < 3
                        buf[i:i + 3] = bytes((40, 200, 60) if green else (38, 38, 42))
        if camera and k == len(polys) - 1:
            cx, cy = prof.star_tips_x[k], prof.star_tip_y + prof.star_radius
            r = prof.star_radius
            for y in range(prof.star_box[3]):
                for x in range(prof.star_box[2]):
                    dx, dy = sx + x + 0.5 - cx, sy + y + 0.5 - cy
                    d = math.hypot(dx, dy)
                    if d <= 0.95 * r:
                        i = (y * w + x) * 3
                        white = abs(dx) < 0.4 * r and -0.25 * r < dy < 0.1 * r
                        buf[i:i + 3] = bytes((70, 30, 34) if d > 0.85 * r else (240, 240, 240) if white
                                             else (165, 32, 40))
    if arrow:
        bx, by = prof.bar_box[:2]
        cx, cy = prof.arrow["centre"]
        off = prof.star_box[3] * w * 3
        for y in range(prof.bar_box[3]):
            for x in range(prof.bar_box[2]):
                px, py = bx + x + 0.5, by + y + 0.5
                d = math.hypot(px - cx, py - cy)
                i = off + (y * w + x) * 3
                if d <= 8.5:
                    pointer = (py - cy) > -4.5 and abs(px - cx) <= 0.6 * (py - cy + 4.5) and (py - cy) < 3.5
                    buf[i:i + 3] = bytes((240, 240, 235) if pointer else (35, 35, 40))
    return bytes(buf)


def profile_refusal(name, path):
    try:
        clip.load_profile(name, path)
    except clip.ProfileError as e:
        return str(e)
    return None


@check
def gta6_profiles_load_and_gta5_reads_as_before():
    """launch-fixes: a profile may read GTA 6's HUD: "minimap": {"method": "arrow", "centre": ...} (no bars) and
    "stars": {"method": "gta6"} load; a centre outside the minimap box or an unknown method is refused with the
    reason; the repo's gta5.json still reads its bars and star outlines the old way"""
    with tempfile.TemporaryDirectory() as tmp:
        prof = made_up_gta6_profile(tmp)
        bad = json.loads((Path(tmp) / "six_test.json").read_text(encoding="utf-8"))
        bad["minimap"]["centre"] = [5, 5]
        (Path(tmp) / "six_test.json").write_text(json.dumps(bad), encoding="utf-8")
        outside = profile_refusal("six_test", Path(tmp) / "six_test.json")
        bad["minimap"]["centre"], bad["minimap"]["method"] = [60.5, 70.5], "radar"
        (Path(tmp) / "six_test.json").write_text(json.dumps(bad), encoding="utf-8")
        method = profile_refusal("six_test", Path(tmp) / "six_test.json")
    gta5 = clip.load_profile("gta5")
    return (prof.minimap_method == "arrow" and prof.star_method == "gta6" and prof.arrow["centre"] == (60.5, 70.5)
            and len(prof.gta6_masks) == 4 and outside and "not inside the minimap box" in outside
            and method and "minimap method" in method
            and gta5.minimap_method == "bars" and gta5.star_method == "outline" and len(gta5.bar_rules) == 3)


@check
def gta6_arrow_and_stars_are_read_on_made_up_huds():
    """GTA 6 rules on 31 made-up HUD frames: the minimap counts as shown only with its player arrow (a white
    pointer in a dark disc) on any background; lit stars are counted from the right in all three looks (solid red,
    red outline, white outline), empty grey slots are not, a red background is not a red star (a red star on it
    still is, by its dark outline), green trees behind a star are not the wallet, and the money's wallet (a green
    icon on a dark disc) in the row means no stars at all"""
    with tempfile.TemporaryDirectory() as tmp:
        prof = made_up_gta6_profile(tmp)
    ok = True
    for seed in range(10):
        ok &= clip.minimap_seen(gta6_hud_frame(prof, arrow=True, seed=seed), prof)
        ok &= not clip.minimap_seen(gta6_hud_frame(prof, arrow=False, seed=seed), prof)
    cases = [((), {}, False, None, 0), ((3,), {}, False, None, 1), ((2, 3), {}, False, None, 2),
             ((2, 3), {2: "outline", 3: "outline"}, False, None, 2), ((1, 2, 3), {1: "white", 2: "white", 3: "white"},
                                                                      False, None, 3),
             ((0, 1, 2, 3), {}, False, None, 4), ((2, 3), {}, True, None, 0),
             ((3,), {3: "red"}, False, (170, 40, 45), 1), ((), {}, False, (160, 45, 40), 0), ((1,), {}, False, None, 0),
             ((3,), {3: "outline"}, False, (60, 170, 60), 1)]
    for seed, (lit, styles, wallet, bg, want) in enumerate(cases):
        got = clip.gta6_star_count(gta6_hud_frame(prof, lit=lit, styles=styles, wallet=wallet, bg=bg, seed=seed), prof)
        ok &= got == want and clip.star_score(gta6_hud_frame(prof, lit=lit, styles=styles, wallet=wallet, bg=bg,
                                                             seed=seed), prof) == float(want)
    return ok


@check
def gta6_security_camera_icon_is_not_a_star_on_made_up_huds():
    """Nov 28: the red security-camera icon (a red disc with a white camera, in the last star's place when no star is
    lit) was read as 1 star on a light wall: its dark rim against the light background passed for a star's outline. It
    reads 0 on light, grey, dark and busy backgrounds; a real red star in the same place still reads 1"""
    with tempfile.TemporaryDirectory() as tmp:
        prof = made_up_gta6_profile(tmp)
    last = len(prof.star_tips_x) - 1
    got = [clip.gta6_star_count(gta6_hud_frame(prof, camera=True, bg=bg, seed=seed), prof)
           for seed, bg in enumerate([(232, 232, 228), (215, 214, 205), (150, 145, 120), (60, 60, 58), None, None])]
    red = clip.gta6_star_count(gta6_hud_frame(prof, lit=(last,), bg=(232, 232, 228), seed=9), prof)
    return got == [0] * 6 and red == 1, (got, red)


@check
@testkit.needs("gta")
def gta6_stars_on_real_frames_and_the_robbery_camera_icon():
    """The owner's GTA 6 recordings, one frame each through clip.py's own HUD filter: the security-camera icon in both
    pawn shop robberies of Nov 28 (Dorado in _132609, White Sand in _131054; 8 of these 12 frames read 1 star before the
    fix) reads 0; 15 frames with real wanted stars from 7 recordings, counted by eye (solid red, grey outline, white,
    white outline; 1 and 2 stars) keep their count"""
    stems = {k: f"Grand Theft Auto VI_2026{k}" for k in ("1128132609", "1128131054", "1119014828", "1119022442",
                                                       "1119025552", "1119135610", "1121164843", "1127234340",
                                                       "1127235615")}
    want = ([("1128132609", t, 0) for t in (68.0, 70.0, 70.25, 70.5, 78.75, 79.0)]
            + [("1128131054", t, 0) for t in (41.5, 43.0, 45.0, 47.0, 49.0, 51.0)]
            + [("1119014828", t, 2) for t in (9.2, 33.81, 74.82, 99.43)]
            + [("1119022442", t, 1) for t in (390.0, 400.0, 430.0)] + [("1119025552", t, 1) for t in (110.0, 130.0, 150.0)]
            + [("1119135610", 660.0, 2), ("1121164843", 1750.0, 1), ("1127234340", 45.0, 2), ("1127234340", 50.0, 2),
               ("1127235615", 615.0, 2)])
    videos = {k: Path(r"C:\AI\gta\input") / f"{v}.webm" for k, v in stems.items()}
    missing = [str(p) for p in videos.values() if not p.is_file()]
    if missing:
        return False, f"missing: {missing}"
    prof = clip.load_profile("gta6")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    vf = {}
    for k, video in videos.items():
        info = clip.probe(ffprobe, video)
        vf[k] = clip.hud_filter(info, clip.needs_range_fix(info["video_codec"], info["color_range"]), prof)
    wrong = []
    for k, t, n in want:
        raw = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(videos[k]),
                              "-frames:v", "1", "-vf", vf[k], "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        got = clip.gta6_star_count(raw, prof)
        if got != n:
            wrong.append((k, t, n, got))
    return wrong == [], wrong


@check
def gta6_guided_scan_finds_a_made_up_arrow():
    """calibrate_guided.find_arrow, given no layout: in made-up pictures where a player arrow sits on one spot in
    half of them (a busy background everywhere, the HUD gone in the other half), it finds that spot within a pixel,
    and it finds nothing when no picture has the arrow"""
    import calibrate_guided as g
    fw, fh = 640, 360
    centre = (93.5, 331.5)

    def crop(t, rect, arrow):
        rnd = random.Random(int(t * 10))
        x0, y0, w, h = rect
        buf = bytearray(w * h * 3)
        for i in range(w * h):
            v = rnd.randrange(60, 200)
            buf[3 * i:3 * i + 3] = bytes((v, max(0, v - 20), min(255, v + 15)))
        if arrow:
            for y in range(h):
                for x in range(w):
                    px, py = x0 + x + 0.5, y0 + y + 0.5
                    d = math.hypot(px - centre[0], py - centre[1])
                    if d <= 8.5:
                        pointer = abs(px - centre[0]) <= 0.5 * (py - centre[1] + 4.5) and -4.5 < py - centre[1] < 3.5
                        buf[3 * (y * w + x):3 * (y * w + x) + 3] = bytes((240, 240, 235) if pointer else (30, 30, 35))
        return bytes(buf)

    frames = [(float(t), bytes([100] * 30)) for t in range(16)]
    found = g.find_arrow(frames, (fw, fh), lambda t, rect: crop(t, rect, int(t) % 2 == 0))
    none = g.find_arrow(frames, (fw, fh), lambda t, rect: crop(t, rect, False))
    return (found is not None and none is None and abs(found["centre"][0] - centre[0]) <= 1.0
            and abs(found["centre"][1] - centre[1]) <= 1.0 and found["votes"] >= 6)


@check
def gta6_drawing_makes_an_arrow_profile():
    """geometry_profile from a GTA 6 drawing: a confirmed arrow centre makes "minimap": {"method": "arrow"} with a
    31 px box round it inside the picture, and the star row reads GTA 6 style (method gta6); an arrow the owner
    hasn't checked yet is a note that says what to do; GTA V drawings (bars) are made as before"""
    stars = {"box": [200, 2, 100, 30], "mode": "fit", "fit": {"box": [200, 2, 100, 30], "confirmed": True, "slots": 3,
                                                               "first_tip_x": 215.0, "tip_spacing": 30.0, "tip_y": 6.0,
                                                               "radius": 10.0, "inner": 0.42}}
    drawing = {"arrow": {"centre": [12.0, 350.0], "confirmed": True}, "stars": stars, "phone": {"off": True}}
    prof, notes = cal.geometry_profile("six", "Made-up game", (640, 360), drawing)
    unchecked, notes2 = cal.geometry_profile("six", "Made-up game", (640, 360),
                                             dict(drawing, arrow={"centre": [12.0, 350.0], "confirmed": False}))
    bars = {"bars": [{"box": [10, 300, 40, 4]}, {"box": [60, 300, 40, 4]}], "stars": {"off": True}, "phone": {"off": True}}
    old, _ = cal.geometry_profile("five", "Made-up game", (640, 360), bars)
    mm = prof["minimap"]
    return (mm["method"] == "arrow" and mm["centre"] == [12.0, 350.0] and mm["box"] == [0, 329, 31, 31]
            and prof["stars"]["method"] == "gta6" and not notes
            and any(part == "minimap" and "Looks right" in text for part, text in notes2)
            and "method" not in old["minimap"] and len(old["minimap"]["bars"]) == 2)


def main():
    ok = True
    for fn in testkit.selected(CHECKS):
        try:
            good, err = bool(fn()), ""
        except Exception as e:  # a missing function or field is a failure of this check, not of the run
            good, err = False, f"  ({type(e).__name__}: {e})"
        ok &= good
        print(f"  {'PASS' if good else 'FAIL'} {fn.__name__}: {fn.__doc__}{err}")
    print("RESULT: " + ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
