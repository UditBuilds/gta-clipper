"""Checks for the footage indexer (index.py), the library search (library.py) and the shot-list (PR 21, session 1).

No Ollama and no footage are used. Most checks run on made-up model answers and HUD samples. The end-to-end checks
build a 48 s synthetic 1080p video with a GTA V-like HUD drawn where the gta5 profile expects it (the three bars
under the minimap; a row of wanted stars, 2 of them earned, for 12 s; 12 s with no HUD at all), run index.py on it
with a stand-in for the vision model, and check the segments, the files it writes, the cache and the search.
ffmpeg makes that video in a temporary folder (a few seconds).

Each check prints PASS or FAIL with what it tests. A check that raises counts as FAIL (with the error), so a missing
function shows as a failure, not a crash. The last line is RESULT: PASS or FAIL; exit code 0 or 1.

Usage:  python indextest.py
"""

import base64
import copy
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import clip
import index
import library
import testkit

HERE = Path(__file__).resolve().parent
CHECKS = []
PROF = clip.load_profile("gta5")
GTA6 = clip.load_profile("gta6")
CROPS = json.loads((HERE / "testdata" / "gta6_minimap_crops.json").read_text(encoding="utf-8"))
STATE = {}   # what the end-to-end run made, shared by the checks that look at it


def check(fn):
    CHECKS.append(fn)
    return fn


def answer(activity="driving", notable="Player drives a car down a street.", vehicle="car", police=False, conf=0.9):
    return {"notable": notable, "activity": activity, "vehicle": vehicle, "police_visible": police, "confidence": conf}


def record(*args, **kw):
    return {"answer": answer(*args, **kw), "error": None, "wall_s": 0.01}


def hud(n, stars=(), count=1, phone=(), no_minimap=(), on=True):
    """A HUD timeline of n half-second steps; stars/phone/no_minimap are (first step, end step) ranges."""
    def flags(ranges):
        return [any(a <= i < b for a, b in ranges) for i in range(n)]
    s = flags(stars)
    return {"on": on, "n": n, "minimap_share": 1.0, "stars": s, "count": [count if v else 0 for v in s],
            "phone": flags(phone), "no_minimap": flags(no_minimap)}


def star_row(earned, flashing=False):
    """{(x, y): brightness} of a drawn star row in the gta5 stars box: `earned` stars from the right have a black
    outline and a white (or grey, flashing) middle; the other slots are flat grey shapes."""
    x0, y0, w, h = PROF.star_box
    polys = index.star_polygons(PROF)
    px = {}
    for k, poly in enumerate(polys):
        is_earned = k >= len(polys) - earned
        for y in range(h):
            for x in range(w):
                cx, cy = x0 + x + 0.5, y0 + y + 0.5
                if index._inside(cx, cy, poly):
                    d = index._edge_dist(cx, cy, poly)
                    px[(x, y)] = (15 if d < 2.0 else 100 if flashing else 240) if is_earned else 140
    return px


def hud_frame(earned, flashing=False, background=90):
    """One raw HUD frame (clip.hud_filter's layout) whose stars box holds star_row(earned)."""
    raw = bytearray([background]) * PROF.frame_bytes
    for (x, y), v in star_row(earned, flashing).items():
        i = (y * PROF.hud_w + x) * 3
        raw[i:i + 3] = bytes([v, v, v])
    return bytes(raw)


# --- The model's answer ---

@check
def schema_is_strict_and_describes_first():
    """the schema asks for notable first, then activity (the 12 activities as an enum), vehicle, police_visible,
    confidence, all required; never_use is cutscene, menu_map, loading and phone"""
    s = index.SCHEMA
    return (list(s["properties"]) == ["notable", "activity", "vehicle", "police_visible", "confidence"]
            and s["required"] == list(s["properties"])
            and s["properties"]["activity"]["enum"] == list(index.ACTIVITIES)
            and set(index.ACTIVITIES) == {"driving", "on_foot", "shootout", "chase", "flying", "boat", "swimming",
                                          "cutscene", "menu_map", "phone", "loading", "other"}
            and set(index.NEVER_USE) == {"cutscene", "menu_map", "loading", "phone"})


@check
def a_good_answer_parses():
    """a reply that fits the schema gives the five fields, cleaned (spaces, case, extra keys dropped)"""
    a = index.parse_answer('{"notable": "  Car hits   a wall. ", "activity": "Driving", "vehicle": "Sports_Car", '
                           '"police_visible": true, "confidence": 0.8, "x": 1}')
    return a == {"notable": "Car hits a wall.", "activity": "driving", "vehicle": "sports car",
                 "police_visible": True, "confidence": 0.8}


@check
def bad_answers_are_refused():
    """not JSON, an unknown activity, police_visible that isn't true/false, a confidence that isn't a number and an
    empty notable line each raise ValueError"""
    good = {"notable": "x", "activity": "driving", "vehicle": "car", "police_visible": False, "confidence": 1}
    bad = ["not json", "[1]", json.dumps(dict(good, activity="racing")), json.dumps(dict(good, police_visible="no")),
           json.dumps(dict(good, confidence="high")), json.dumps(dict(good, confidence=True)),
           json.dumps(dict(good, notable="  "))]
    for text in bad:
        try:
            index.parse_answer(text)
            return False
        except ValueError:
            pass
    return True


@check
def notable_is_cut_to_15_words_and_values_are_tidied():
    """a notable line longer than 15 words is cut to 15; confidence is held to 0-1; an empty vehicle becomes none"""
    long = " ".join(f"w{i}" for i in range(22))
    a = index.parse_answer(json.dumps({"notable": long, "activity": "on_foot", "vehicle": "", "police_visible": False,
                                       "confidence": 7}))
    return (a["notable"] == " ".join(f"w{i}" for i in range(15)) + "..." and a["confidence"] == 1.0
            and a["vehicle"] == "none")


@check
def prompt_is_filled_with_the_profiles_game():
    """the prompt names the profile's game (GTA V for gta5) in place of {GAME}, and says nothing about the HUD's
    measured values; the request carries the schema, temperature 0 and one picture"""
    text, sha = index.load_prompt(PROF.game)
    body = index.build_request("m", text, "QUJD", [])
    return ("{GAME}" not in text and "GTA V" in text and len(sha) == 64 and body["format"] == index.SCHEMA
            and body["options"]["temperature"] == 0 and body["messages"][0]["images"] == ["QUJD"]
            and "think" not in body and index.build_request("m", text, "QUJD", ["thinking"])["think"] is False)


@check
def ask_retries_once_then_reports_the_error():
    """an unusable reply is asked again once with another seed; two unusable replies give an error record, not a
    crash; a usable second reply is taken"""
    with tempfile.TemporaryDirectory() as tmp:
        jpeg = Path(tmp) / "a.jpg"
        jpeg.write_bytes(b"x")
        seeds, replies = [], ["nope", json.dumps(answer())]

        def http(url, body=None, timeout=0):
            seeds.append(body["options"]["seed"])
            return {"message": {"content": replies[len(seeds) - 1]}}
        rec = index.ask_model("m", "p", jpeg, [], http=http)
        bad = index.ask_model("m", "p", jpeg, [], http=lambda url, body=None, timeout=0: {"message": {"content": "{"}})
    return (rec["error"] is None and rec["answer"]["activity"] == "driving" and seeds == [42, 43]
            and rec["attempts"] == 2 and bad["answer"] is None and bad["error"].startswith("unusable answer"))


# --- Wanted-star count ---

@check
def star_masks_cover_five_slots_without_overlap():
    """the gta5 profile gives 5 star slots, each with outline pixels and middle pixels inside the stars box, and
    no outline pixel belongs to two slots"""
    masks = index.star_masks(PROF)
    w, h = PROF.star_box[2], PROF.star_box[3]
    rings = [set(r) for r, _ in masks]
    return (len(masks) == 5 and all(len(r) >= 40 and len(c) >= 20 for r, c in masks)
            and all(0 <= i < w * h for r, c in masks for i in r + c)
            and not any(rings[a] & rings[b] for a in range(5) for b in range(a + 1, 5)))


@check
def drawn_stars_are_counted():
    """a drawn star row with 0, 1, 2, 3 and 5 earned stars is counted as 0, 1, 2, 3 and 5, white or flashing grey"""
    masks, rule = index.star_masks(PROF), index.star_count_rule(PROF)
    return all(index.count_stars(index.star_slots(hud_frame(n, flashing), PROF, masks), rule) == n
               for n in (0, 1, 2, 3, 5) for flashing in (False, True))


@check
def stars_count_from_the_filling_end_only():
    """stars are counted from the end the row fills from and stop at the first empty slot: an outline-like blob in
    the far slot alone is not a star; fill_from left counts from the other end"""
    rule = dict(index.STAR_COUNT)
    earned, empty = (40.0, 100.0), (120.0, 120.0)
    return (index.count_stars([empty, empty, empty, earned, earned], rule) == 2
            and index.count_stars([earned, empty, empty, empty, earned], rule) == 1
            and index.count_stars([earned, empty, empty, empty, empty], rule) == 0
            and index.count_stars([earned, earned, empty, empty, empty], dict(rule, fill_from="left")) == 2
            # bright digits in the row: the middle is brighter than the "outline", but not by the ratio a star has
            and index.count_stars([empty, empty, empty, empty, (131.0, 175.0)], rule) == 0)


@check
def a_profile_can_override_the_count_rule():
    """a profile's optional stars.count object changes the count rule (gta6 can fill from the left); gta5 has none,
    so the defaults apply; unknown keys in it are ignored"""
    other = SimpleNamespace(data={"stars": {"count": {"fill_from": "left", "max_ratio": 0.4, "junk": 1}}})
    rule = index.star_count_rule(other)
    return (rule["fill_from"] == "left" and rule["max_ratio"] == 0.4 and "junk" not in rule
            and index.star_count_rule(PROF) == index.STAR_COUNT)


# --- The HUD timeline ---

def samples(n, stars=(), count=1, minimap=None, phone=()):
    """n HUD samples half a second apart; stars/phone are (first, end) sample ranges, minimap a list of flags."""
    def at(ranges, i):
        return any(a <= i < b for a, b in ranges)
    return [(i * 0.5, 0.5 if at(stars, i) else 0.0, True if minimap is None else minimap[i], at(phone, i),
             count if at(stars, i) else 0) for i in range(n)]


@check
def short_star_gaps_are_bridged():
    """stars lost for 3 s between two star stretches still count as showing (with the lower count of the two
    sides); a 10 s gap stays a gap"""
    tl = index.hud_timeline(samples(120, stars=[(10, 30), (36, 50), (70, 80)], count=2), 60.0, PROF)
    return (all(tl["stars"][10:50]) and tl["count"][32] == 2 and not any(tl["stars"][52:68])
            and not any(tl["stars"][:8]))


@check
def hud_rules_switch_off_without_a_minimap():
    """a recording where the minimap is almost never seen has the HUD rules off: no stars, no phone, no excluded
    stretch, so only the model's labels count"""
    tl = index.hud_timeline(samples(120, stars=[(10, 60)], minimap=[i < 6 for i in range(120)]), 60.0, PROF)
    return (tl["on"] is False and not any(tl["stars"]) and not any(tl["no_minimap"]) and not any(tl["phone"])
            and sum(tl["count"]) == 0)


@check
def no_minimap_and_phone_stretches_are_separate():
    """4 s without the minimap is a no-minimap stretch (grown by the profile's 0.5 s pad), a 4 s phone call is a
    phone stretch, and neither is counted as the other"""
    mm = [not 20 <= i < 28 for i in range(120)]
    tl = index.hud_timeline(samples(120, minimap=mm, phone=[(60, 68)]), 60.0, PROF)
    return (all(tl["no_minimap"][19:29]) and not tl["no_minimap"][17] and not tl["no_minimap"][30]
            and all(tl["phone"][59:69]) and not any(tl["no_minimap"][55:75]) and not any(tl["phone"][15:35]))


# --- GTA 6's minimap: the player arrow in both its looks (PR 36), on 31 x 31 px of real frames ---

def crop_of(c):
    return zlib.decompress(base64.b64decode(c["rgb"]))


def on_hud(rgb):
    """One HUD frame (clip.hud_filter's layout, the gta6 profile) with this 31 x 31 minimap crop in it."""
    raw, (w, h) = bytearray(GTA6.frame_bytes), GTA6.bar_box[2:]
    off = GTA6.star_box[3] * GTA6.hud_w * 3
    for y in range(h):
        i = off + y * GTA6.hud_w * 3
        raw[i:i + w * 3] = rgb[y * w * 3:(y + 1) * w * 3]
    return bytes(raw)


def crops(look):
    return [c for c in CROPS["crops"] if c["look"] == look]


def cutscene_crops():
    return [c for c in crops(None) if c["what"].startswith("cutscene")]


def seen6(rgb):
    return index.minimap_seen(on_hud(rgb), GTA6)


def drawn(back, disc=None, pointer=None, outline=None, heading=0.0, seed=1):
    """A made-up minimap crop: a noisy background with an outlined disc and a pointer at some heading."""
    rnd, (bx, by, w, h), (cx, cy) = random.Random(seed), GTA6.bar_box, GTA6.arrow["centre"]
    out = bytearray()
    for y in range(h):
        for x in range(w):
            px, py = bx + x + 0.5 - cx, by + y + 0.5 - cy
            d = math.hypot(px, py)
            u, v = px * math.cos(heading) + py * math.sin(heading), -px * math.sin(heading) + py * math.cos(heading)
            col = tuple(c + rnd.randrange(-12, 13) for c in back)
            if outline and d <= 9.2:
                col = outline
            if disc and d <= 7.8:
                col = disc
            if pointer and abs(u) <= 0.55 * (v + 5.0) and v <= 3.5:
                col = pointer
            out += bytes(max(0, min(255, c)) for c in col)
    return bytes(out)


# --- GTA 6's two minimap layouts (Dec 10): the arrow drawn on a whole made-up picture, cut the way each profile cuts ---

BIGMAP = clip.load_profile("gta6_bigmap")
SMALL_CENTRE, BIG_CENTRE, BIG_SCALE = (183.0, 1014.6), (240.4, 994.4), 1.19   # gta6.json's arrow; the big minimap's
BIG_LIGHT_CENTRE = (242.0, 994.75)   # Dec 11: where the big minimap's arrow really is (its light look is read there)


def arrow_picture(centre, scale=1.0, look="dark", back=(110, 120, 100), heading=0.0, seed=1):
    """A made-up 1920x1080 picture as a function (x, y) -> RGB: GTA 6's player arrow at `centre`, `scale` times the size
    of gta6.json's (a disc to 7.8 px with an outline to 9.2 px, as drawn() draws it; the big minimap's is 1.19 times that,
    measured on Dec 5-9 frames), on a noisy background. look "dark": a white pointer in a dark disc; "light": a dark
    pointer in a white disc with a thin dark rim."""
    white, black = (245, 245, 245), (40, 40, 44)
    disc, pointer = (black, white) if look == "dark" else (white, black)
    cx, cy = centre

    def pixel(x, y):
        px, py = x - cx, y - cy
        d = math.hypot(px, py) / scale
        u = (px * math.cos(heading) + py * math.sin(heading)) / scale
        v = (-px * math.sin(heading) + py * math.cos(heading)) / scale
        noise = ((int(x) * 73856093) ^ (int(y) * 19349663) ^ (seed * 83492791)) % 25 - 12
        col = tuple(max(0, min(255, c + noise)) for c in back)
        if d <= 9.2:
            col = black
        if d <= 7.8:
            col = disc
        if abs(u) <= 0.55 * (v + 5.0) and v <= 3.5:
            col = pointer
        return col
    return pixel


def hud_of(pixel, prof):
    """One raw HUD frame (clip.hud_filter's layout) of a made-up 1920x1080 picture, as index.py would read it with prof:
    prof's minimap box cut from the picture at its own place (the stars and the phone left black)."""
    raw = bytearray(prof.frame_bytes)
    bx, by, bw, bh = prof.bar_box
    off = prof.star_box[3] * prof.hud_w * 3
    for y in range(bh):
        for x in range(bw):
            i = off + (y * prof.hud_w + x) * 3
            raw[i:i + 3] = bytes(pixel(bx + x + 0.5, by + y + 0.5))
    return bytes(raw)


def stretch_of(looks, sheets):
    """The segments of a made-up recording: one real crop per half second (seen as the index sees it), one model
    label per 6 s."""
    seen = [seen6(crop_of(c)) for c in looks]
    tl = index.hud_timeline(samples(len(seen), minimap=seen), len(seen) / 2, GTA6)
    return index.build_segments([k * 6.0 for k in range(len(sheets))], [record(a) for a in sheets], 6.0, len(seen) / 2, tl)


@check
def the_minimap_is_seen_in_both_looks_of_its_arrow():
    """real GTA 6 frames: the minimap with its arrow as a dark pointer in a white disc (the swamp before and in the
    gator attack, driving, wanted with the map flashing red and blue, rings round it) is seen, which clip.py alone
    doesn't; the white pointer in a dark disc is seen as before"""
    light, dark = crops("light"), crops("dark")
    return (len(light) == 12 and len(dark) == 3
            and all(seen6(crop_of(c)) and not clip.minimap_seen(on_hud(crop_of(c)), GTA6) for c in light)
            and all(seen6(crop_of(c)) and clip.minimap_seen(on_hud(crop_of(c)), GTA6) for c in dark))


@check
def real_cutscenes_menus_and_near_misses_show_no_minimap():
    """real GTA 6 frames with no minimap: 11 cutscenes (talks, close-ups, black bars), the map, the pause menu, the
    weapon wheel, binoculars, a black frame, the safe house with the HUD off, and the 6 real frames nearest to the
    light look (signs, names, rocks, edges): none is seen as a minimap"""
    none = crops(None)
    near = [c for c in none if c["what"].startswith("near miss")]
    return (len(cutscene_crops()), len(near), len(none)) == (11, 6, 23) and not any(seen6(crop_of(c)) for c in none)


@check
def the_swamp_is_gameplay_and_a_real_cutscene_is_still_a_cutscene():
    """20 s of the swamp's light arrow between 8 s of the dark one is usable footage, not a cutscene; 20 s of real
    cutscene frames in its place is a never_use cutscene, whatever the model called it, with the HUD's 0.5 s round it"""
    dark, real = crops("dark")[:1] * 16, cutscene_crops()
    swamp = [c for c in crops("light") if c["recording"] == "_143644"]
    sheets = ["on_foot", "shootout", "shootout", "on_foot", "on_foot", "on_foot"]
    play = stretch_of(dark + [swamp[k % len(swamp)] for k in range(40)] + dark, sheets)
    cut = stretch_of(dark + [real[k % len(real)] for k in range(40)] + dark, sheets)
    never = [(s["start_s"], s["end_s"], s["activity"], s["decided_by"]) for s in cut if s["never_use"]]
    return (len(swamp) == 3 and not any(s["never_use"] for s in play) and play[0]["start_s"] == 0.0
            and play[-1]["end_s"] == 36.0 and never == [(7.5, 28.5, "cutscene", "hud: no minimap")])


@check
def one_light_look_does_not_open_a_cutscene():
    """a cutscene where one or two half seconds in a row look like the light arrow (a page, a sign) stays one whole
    never_use stretch: the HUD's 0.5 s round each part closes the gap"""
    dark, light, real = crops("dark")[:1] * 16, crops("light")[0], cutscene_crops()
    ok = True
    for wrong in ((20,), (20, 21)):
        looks = dark + [light if k in wrong else real[k % len(real)] for k in range(40)] + dark
        ok &= [(s["start_s"], s["end_s"]) for s in stretch_of(looks, ["on_foot"] * 6) if s["never_use"]] == [(7.5, 28.5)]
    return ok


@check
def what_the_model_calls_a_cutscene_stays_one_with_the_minimap_there():
    """the light arrow frees nothing the model itself calls a cutscene, a menu, the phone or loading: those sheets
    stay never_use with the minimap seen all the way"""
    segs = stretch_of(crops("light")[:1] * 48, ["cutscene", "menu_map", "phone", "loading"])
    return [(s["activity"], s["never_use"]) for s in segs] == [("cutscene", True), ("menu_map", True), ("phone", True),
                                                               ("loading", True)]


@check
def the_light_look_is_an_outlined_disc_with_a_pointer():
    """made-up: a dark pointer in an outlined white disc is seen at 16 headings on 5 backgrounds; a white disc with no
    pointer, a pointer on a white page with no outline, dark text on a white page, and 300 noisy backgrounds are not"""
    white, black = (245, 245, 245), (45, 45, 48)
    backs = [(90, 130, 100), (170, 160, 150), (20, 40, 110), (120, 25, 35), (235, 235, 235)]
    ok = all(seen6(drawn(b, white, black, black, k * math.pi / 8, k)) for b in backs for k in range(16))
    for seed in range(8):
        page = bytearray(drawn((240, 240, 238), seed=seed))
        for y in range(31):                                   # letters: strokes 3 px wide every 8 px, words 12 px high
            for x in range(31):
                if y % 18 < 12 and (x + seed) % 8 < 3:
                    page[(y * 31 + x) * 3:(y * 31 + x) * 3 + 3] = bytes((25, 25, 25))
        ok &= not (seen6(bytes(page)) or seen6(drawn((100, 120, 90), white, None, black, seed=seed))
                   or seen6(drawn((240, 240, 240), None, black, None, seed * math.pi / 4, seed)))
    rnd = random.Random(36)
    return ok and not any(seen6(drawn([rnd.randrange(256) for _ in range(3)], seed=k)) for k in range(300))


@check
def only_an_arrow_profile_reads_the_light_look_and_old_readings_are_made_again():
    """gta5 (bars) and the no-HUD profile read what clip.py reads and keep their saved HUD samples; gta6's saved samples
    from before the light look are not taken again: the rule is part of what they were made with"""
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "x.webm"
        video.write_bytes(b"12345")
        fields = {n: index.pass_fields_of(video, clip.load_profile(n), 6.0, 640, None) for n in ("gta5", "gta6", "gta6_nohud")}
    frame = bytes([240]) * PROF.frame_bytes
    old = {k: v for k, v in fields["gta6"].items() if k != "light_arrow"}
    return (fields["gta6"]["light_arrow"] == index.LIGHT_ARROW and old != fields["gta6"]
            and "light_arrow" not in fields["gta5"] and "light_arrow" not in fields["gta6_nohud"]
            and set(fields["gta5"]) == set(old) and index.minimap_seen(frame, PROF) == clip.minimap_seen(frame, PROF)
            and not index.reads_arrow(PROF) and index.reads_arrow(GTA6))


@check
def each_minimap_layout_is_read_where_its_own_arrow_is():
    """Dec 10: one made-up picture with the big minimap's arrow (1.19 times gta6.json's, at (240.4, 994.4); its light look
    at (242.0, 994.75), where gta6_bigmap's light_centre reads it since Dec 11), in both looks, at 8 headings on 5
    backgrounds, cut the way each profile cuts it: gta6_bigmap sees it, gta6 doesn't. A picture with gta6.json's arrow
    where gta6.json has it: gta6 sees it, gta6_bigmap doesn't. The big light look needs gta6_bigmap's own outline band:
    with LIGHT_ARROW's (inside its bigger white disc) it isn't seen"""
    backs = [(90, 130, 100), (170, 160, 150), (20, 40, 110), (120, 25, 35), (235, 235, 235)]
    old_band = copy.copy(BIGMAP)
    old_band.data = dict(BIGMAP.data, minimap={k: v for k, v in BIGMAP.data["minimap"].items() if k != "light_edge"})
    seen = lambda pic, prof: index.minimap_seen(hud_of(pic, prof), prof)
    ok, light_needs_band = True, True
    for b, back in enumerate(backs):
        for k in range(8):
            for look in ("dark", "light"):
                big = arrow_picture(BIG_CENTRE if look == "dark" else BIG_LIGHT_CENTRE, BIG_SCALE, look, back,
                                    k * math.pi / 4, b * 8 + k)
                small = arrow_picture(SMALL_CENTRE, 1.0, look, back, k * math.pi / 4, b * 8 + k)
                ok &= seen(big, BIGMAP) and not seen(big, GTA6) and seen(small, GTA6) and not seen(small, BIGMAP)
                if look == "light":
                    light_needs_band &= not seen(big, old_band)
    return (ok and light_needs_band and BIGMAP.arrow["centre"] == BIG_CENTRE and GTA6.arrow["centre"] == (183.0, 1014.6)
            and index.light_rule(BIGMAP)["edge"] == [10.0, 11.0]
            and index.light_rule(BIGMAP)["centre"] == list(BIG_LIGHT_CENTRE)
            and {k: v for k, v in index.light_rule(BIGMAP).items() if k not in ("edge", "centre")}
            == {k: v for k, v in index.LIGHT_ARROW.items() if k != "edge"}), (ok, light_needs_band)


# --- The big layout's arrow while wanted (Dec 11): real crops of Dec 5-9 frames, cut the way gta6_bigmap cuts them ---

BIG_CROPS = json.loads((HERE / "testdata" / "gta6_bigmap_minimap_crops.json").read_text(encoding="utf-8"))


def big_crops(look):
    return [c for c in BIG_CROPS["crops"] if c["look"] == look]


def on_big_hud(rgb):
    """One HUD frame (clip.hud_filter's layout, the gta6_bigmap profile) with this 31 x 31 minimap crop in it."""
    raw, (w, h) = bytearray(BIGMAP.frame_bytes), BIGMAP.bar_box[2:]
    off = BIGMAP.star_box[3] * BIGMAP.hud_w * 3
    for y in range(h):
        i = off + y * BIGMAP.hud_w * 3
        raw[i:i + w * 3] = rgb[y * w * 3:(y + 1) * w * 3]
    return bytes(raw)


def big_as_on_main():
    """gta6_bigmap as PR 55 left it: no light_centre, the outline band 9.8-10.8 px round the profile's centre."""
    prof = copy.copy(BIGMAP)
    mm = {k: v for k, v in BIGMAP.data["minimap"].items() if k != "light_centre"}
    prof.data = dict(BIGMAP.data, minimap=dict(mm, light_edge=[9.8, 10.8]))
    return prof


def seen_big(c, prof=None):
    return index.minimap_seen(on_big_hud(crop_of(c)), prof or BIGMAP)


def big_stretch_of(looks, sheets):
    """The segments of a made-up gta6_bigmap recording: one real crop per half second, one model label per 6 s."""
    seen = [seen_big(c) for c in looks]
    tl = index.hud_timeline(samples(len(seen), minimap=seen), len(seen) / 2, BIGMAP)
    return index.build_segments([k * 6.0 for k in range(len(sheets))], [record(a) for a in sheets], 6.0, len(seen) / 2, tl)


@check
def the_big_minimap_is_seen_while_wanted():
    """Dec 11, real frames: while wanted the big minimap goes flat blue or red and its arrow takes the light look; read
    round the arrow's own centre (light_centre) it is seen on blue, on red and between flashes, where gta6_bigmap as on
    main missed it on every crop of _20261208133204's "cutscenes" (its outline band lay half inside the white disc); the
    wanted crops it did see are still seen, and so is the dark look (driving, and once on the blue wanted minimap), read
    as before"""
    light, dark, old = big_crops("light"), big_crops("dark"), big_as_on_main()
    missed = [c for c in light if not c["seen_on_main"]]
    kinds = {k: sum(1 for c in missed if k in c["what"]) for k in ("blue", "red", "not flashing")}
    return (len(light) == 9 and len(dark) == 3 and kinds == {"blue": 3, "red": 3, "not flashing": 1}
            and all(seen_big(c) for c in light + dark)
            and all(seen_big(c, old) == c["seen_on_main"] for c in light + dark)
            and all(clip.minimap_seen(on_big_hud(crop_of(c)), BIGMAP) for c in dark)
            and not any(clip.minimap_seen(on_big_hud(crop_of(c)), BIGMAP) for c in light)), kinds


@check
def real_frames_with_no_minimap_stay_unseen_in_the_big_layout():
    """Dec 11, real frames with no minimap, read in the big layout's box: the store robbery's aiming seconds of _131318
    (the game hides the minimap there: a real cutscene label), cutscenes, menus and loading screens the vision model is
    sure of, and the 6 real frames nearest to the moved light rule: none is seen, with the rule as on main or as now"""
    none = big_crops(None)
    aim = [c for c in none if c["recording"] == "_131318"]
    near = [c for c in none if c["what"].startswith("near miss")]
    return (len(aim) == 5 and len(near) == 6 and len(none) == 19
            and not any(seen_big(c) or seen_big(c, big_as_on_main()) or c["seen_on_main"] for c in none)), len(none)


@check
def the_wanted_tow_is_gameplay_and_the_aiming_store_still_a_cutscene():
    """Dec 11: 20 s of the wanted light look (blue, red, between flashes) between 8 s of the dark look is usable footage,
    not a cutscene; 20 s of the store's aiming frames (no minimap) in its place is one never_use cutscene, with the HUD's
    0.5 s round it"""
    dark, wanted, aim = big_crops("dark")[:1] * 16, big_crops("light"), [c for c in big_crops(None) if c["recording"] == "_131318"]
    sheets = ["driving", "driving", "driving", "on_foot", "on_foot", "on_foot"]
    play = big_stretch_of(dark + [wanted[k % len(wanted)] for k in range(40)] + dark, sheets)
    cut = big_stretch_of(dark + [aim[k % len(aim)] for k in range(40)] + dark, sheets)
    never = [(s["start_s"], s["end_s"], s["activity"], s["decided_by"]) for s in cut if s["never_use"]]
    return (not any(s["never_use"] for s in play) and play[0]["start_s"] == 0.0 and play[-1]["end_s"] == 36.0
            and never == [(7.5, 28.5, "cutscene", "hud: no minimap")]), never


@check
def a_light_centre_moves_only_the_light_look():
    """Dec 11: a profile's minimap "light_centre" ([x, y] px inside its box) moves where the light look's middle, ring and
    outline band are read; the dark look is read round the profile's centre as before (the same answer as clip.py's), and
    gta6.json, which has neither key, still gets LIGHT_ARROW itself. A centre that isn't [x, y] inside the box is a
    ProfileError"""
    bad = []
    for centre in ([242.0], "242,994", [True, 994.0], [300.0, 994.0], [242.0, 900.0]):
        try:
            index.light_rule(SimpleNamespace(name="x", data={"minimap": {"box": [225, 980, 31, 31], "light_centre": centre}}))
        except clip.ProfileError:
            bad.append(centre)
    only = index.light_rule(SimpleNamespace(name="x", data={"minimap": {"box": [225, 980, 31, 31],
                                                                        "light_centre": [242, 994.75]}}))
    dark_same = all(index.minimap_seen(hud_of(arrow_picture(BIG_CENTRE, BIG_SCALE, "dark", back, k), BIGMAP), BIGMAP)
                    == clip.minimap_seen(hud_of(arrow_picture(BIG_CENTRE, BIG_SCALE, "dark", back, k), BIGMAP), BIGMAP)
                    is True for k, back in enumerate([(90, 130, 100), (20, 40, 110), (120, 25, 35)]))
    return (len(bad) == 5 and only == dict(index.LIGHT_ARROW, centre=[242.0, 994.75]) and dark_same
            and index.light_rule(GTA6) is index.LIGHT_ARROW
            and BIGMAP.arrow["centre"] == BIG_CENTRE), bad


@check
def a_profile_without_a_light_band_reads_and_saves_what_it_always_did():
    """Dec 10: a profile may set its light look's outline band (minimap "light_edge") for an arrow of another size.
    gta6.json has none: its rule is LIGHT_ARROW itself and its saved HUD samples' fields are byte for byte what they were,
    so nothing indexed with it is read again. A band that isn't [from, to] with 0 < from < to is a ProfileError"""
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "x.webm"
        video.write_bytes(b"12345")
        f6 = index.pass_fields_of(video, GTA6, 6.0, 640, None)
    bad = []
    for edge in ([10.6, 9.6], [0, 1.0], [9.6], "9.6-10.6", [True, 10.6]):
        try:
            index.light_rule(SimpleNamespace(name="x", data={"minimap": {"light_edge": edge}}))
        except clip.ProfileError:
            bad.append(edge)
    expected = {"ring_min": 170.0, "ring_share": 0.55, "core_max": 95.0, "core_share": 0.4, "edge": [7.8, 8.8],
                "edge_max": 150.0, "edge_share": 0.5}
    return (index.light_rule(GTA6) is index.LIGHT_ARROW and f6["light_arrow"] is index.LIGHT_ARROW
            and json.dumps(f6["light_arrow"], sort_keys=True) == json.dumps(expected, sort_keys=True)
            and "light_edge" not in json.loads((HERE / "profiles" / "gta6.json").read_text(encoding="utf-8"))["minimap"]
            and len(bad) == 5), bad


@check
def a_recording_of_gta6_is_gta6_whatever_its_layout():
    """library.game_of, same_layout_family, game_name (Dec 10): gta6, gta6_bigmap and gta6_nohud are GTA 6 (the bank keeps
    all three, the safety question asks about GTA 6); a "gta6" footage script takes gta6_bigmap's footage but not NO-HUD
    footage; gta5 stays GTA V; with no index the PS5's file name says it"""
    names = ("gta6", "gta6_bigmap", "gta6_nohud")
    return ([library.game_of(n) for n in names + ("gta5", "gta5_nohud")] == ["gta6"] * 3 + ["gta5"] * 2
            and all(library.game_name({"profile": {"name": n}}) == "GTA 6" for n in names)
            and all(library.game_name({"profile": {"name": n, "game": clip.load_profile(n).game}}) == "GTA 6" for n in names)
            and library.game_name({"profile": {"name": "gta5"}, "video": {"stem": "Grand Theft Auto V_20261026160754"}})
            == "GTA V" and library.game_name(None, "Grand Theft Auto VI_20261208132619") == "GTA 6"
            and library.game_name(None, "cut") == "GTA V"
            and library.same_layout_family("gta6_bigmap", "gta6") and library.same_layout_family("gta6", "gta6_bigmap")
            and library.same_layout_family("gta6_nohud", "gta6_nohud")
            and not library.same_layout_family("gta6_nohud", "gta6") and not library.same_layout_family("gta5", "gta6"))


@check
def a_pass_over_a_video_sees_the_light_arrow():
    """index.py's own pass over a small made-up video: 3 s with the light arrow where gta6 expects it are read as
    minimap seen, the 3 s after it, without, are not"""
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    x, y, w, h = GTA6.bar_box
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "arrow.rgb").write_bytes(crop_of(crops("light")[0]))
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x6a7a60:s=1920x1080:r=10:d=6",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "1", "-i", str(tmp / "arrow.rgb"),
                        "-filter_complex", f"[0:v]format=gbrp[b];[1:v]format=gbrp[a];[b][a]overlay={x}:{y}:format=gbrp:"
                        "eof_action=repeat:enable='lt(t,2.9)',format=yuv444p", "-c:v", "libx264", "-qp", "0",
                        "-preset", "ultrafast", str(tmp / "v.mp4")], check=True)
        info = clip.probe(ffprobe, tmp / "v.mp4")
        hud_, _, err = index.decode_pass(ffmpeg, tmp / "v.mp4", info, False, "cpu", GTA6, tmp / "frames", 6.0, 320)
    return err is None and [s[2] for s in hud_] == [True] * 6 + [False] * 6


# --- Merging into segments ---

@check
def hud_rules_win_over_the_model():
    """per half second: the phone's call screen makes it phone; no minimap makes it cutscene unless the model said
    menu_map or loading; a vehicle with wanted stars becomes chase; on foot with stars stays on foot"""
    h = hud(48, stars=[(0, 12), (36, 48)], phone=[(12, 24)], no_minimap=[(24, 36)])
    steps = index.step_labels(["driving", "driving", "menu_map", "on_foot"], 6.0, h)
    labels = [s[0] for s in steps]
    return (labels[:12] == ["chase"] * 12 and labels[12:24] == ["phone"] * 12
            and labels[24:36] == ["menu_map"] * 12 and labels[36:] == ["on_foot"] * 12
            and steps[0][1].startswith("hud") and steps[40][1] == "model"
            and index.step_labels(["driving"], 6.0, hud(12, no_minimap=[(0, 12)]))[0][0] == "cutscene"
            and index.step_labels(["boat"], 6.0, hud(12, stars=[(0, 12)]))[0][0] == "chase"
            and index.step_labels(["chase"], 6.0, hud(12))[0][0] == "chase")


@check
def only_a_lone_other_is_smoothed():
    """a lone 'other' sheet between two that agree takes their label; a lone shootout or on_foot sheet stands; a
    sheet with no usable answer takes its nearest neighbour's label"""
    return (index.smooth_labels(["driving", "other", "driving"]) == ["driving"] * 3
            and index.smooth_labels(["driving", "shootout", "driving"]) == ["driving", "shootout", "driving"]
            and index.smooth_labels(["driving", "on_foot", "driving"]) == ["driving", "on_foot", "driving"]
            and index.smooth_labels(["driving", "other", "on_foot"]) == ["driving", "other", "on_foot"]
            and index.fill_missing([None, "driving", None, None, "on_foot"]) ==
            ["driving", "driving", "driving", "on_foot", "on_foot"]
            and index.fill_missing([None, None]) == ["other", "other"])


@check
def short_gameplay_pieces_join_a_neighbour_but_never_use_is_left_alone():
    """a 1 s piece of gameplay joins its longer gameplay neighbour; a 1 s never_use piece stays, and a short piece
    next to it is not swallowed by it"""
    runs = index.absorb_short([["chase", 0, 20], ["driving", 20, 22], ["chase", 22, 40], ["cutscene", 40, 42],
                               ["on_foot", 42, 44], ["driving", 44, 60]], 4)
    return runs == [["chase", 0, 40], ["cutscene", 40, 42], ["driving", 42, 60]]


def made_up_index():
    """10 sheets of 6 s: driving (2 stars from 6 s to 20 s), a pause map at 30-36 s, a shootout, then a cutscene the
    HUD can't see (model only)."""
    times = [k * 6.0 for k in range(10)]
    recs = ([record("driving", f"Player drives a car, part {k}.") for k in range(5)]
            + [record("driving", "Map screen.")]
            + [record("shootout", "Player aims a gun at people near a store.", vehicle="none", police=True),
               record("on_foot", "Player walks past a body on the ground.", vehicle="none")]
            + [record("cutscene", "Two men talk in a close-up.", vehicle="none")] * 2)
    h = hud(120, stars=[(12, 40)], count=2, no_minimap=[(60, 72)])
    return times, recs, index.build_segments(times, recs, 6.0, 60.0, h), h


@check
def segments_cover_the_recording_in_order():
    """the segments run from 0 to the end with no gap or overlap, each with a length, an activity and a frame"""
    times, _, segs, _ = made_up_index()
    return (segs[0]["start_s"] == 0.0 and segs[-1]["end_s"] == 60.0
            and all(a["end_s"] == b["start_s"] for a, b in zip(segs, segs[1:]))
            and all(s["duration_s"] == round(s["end_s"] - s["start_s"], 2) and s["activity"] in index.ACTIVITIES
                    and s["thumb_t"] in times for s in segs))


@check
def segments_have_the_expected_labels():
    """driving, chase 6-20 s with max_stars 2, driving, a never_use cutscene cut exactly at the HUD's 30-36 s, a
    shootout, on foot, and a never_use cutscene from the model alone"""
    _, _, segs, _ = made_up_index()
    got = [(s["start_s"], s["end_s"], s["activity"], s["never_use"], s["max_stars"]) for s in segs]
    return got == [(0.0, 6.0, "driving", False, 0), (6.0, 20.0, "chase", False, 2), (20.0, 30.0, "driving", False, 0),
                   (30.0, 36.0, "cutscene", True, 0), (36.0, 42.0, "shootout", False, 0),
                   (42.0, 48.0, "on_foot", False, 0), (48.0, 60.0, "cutscene", True, 0)]


@check
def no_usable_segment_holds_hud_excluded_time():
    """no segment that isn't never_use contains a half second the HUD excluded (no minimap, or the phone up)"""
    _, _, segs, h = made_up_index()
    return all(s["never_use"] or not any(h["no_minimap"][i] or h["phone"][i]
                                         for i in range(int(s["start_s"] * 2), int(s["end_s"] * 2))) for s in segs)


@check
def segment_details_come_from_its_sheets():
    """a segment's notable lines are its sheets' lines (no repeats, with times), its vehicle the commonest one,
    police_visible true if any sheet saw police, and decided_by says model or the HUD rule"""
    _, _, segs, _ = made_up_index()
    chase, shoot = segs[1], segs[4]
    return ([n["text"] for n in chase["notable"]] == ["Player drives a car, part 1.", "Player drives a car, part 2."]
            and chase["notable"][0]["t"] == 6.0 and chase["vehicle"] == "car" and chase["stars_s"] == 14.0
            and chase["decided_by"] == "hud: vehicle with wanted stars" and chase["model_said"] == {"driving": 2}
            and shoot["police_visible"] is True and shoot["decided_by"] == "model" and shoot["vehicle"] == "none"
            and segs[3]["decided_by"] == "hud: no minimap")


@check
def a_star_count_needs_a_full_second():
    """max_stars is the highest count that showed for at least 1 s in the segment: a single half-second reading of
    4 stars doesn't make a 2-star chase a 4-star one"""
    h = hud(24, stars=[(0, 24)], count=2)
    h["count"][5] = 4
    segs = index.build_segments([0.0, 6.0], [record(), record()], 6.0, 12.0, h)
    return len(segs) == 1 and segs[0]["activity"] == "chase" and segs[0]["max_stars"] == 2


# --- The cache and memory guard ---

def run_labels(tmp, ask, ram=lambda: 16.0, times=(0.0, 6.0, 12.0), unload=lambda m: (0, True)):
    info = {"digest": "d1", "capabilities": []}
    return index.label_frames(Path(tmp) / "v.mp4", list(times), Path(tmp), "m", info, ("prompt", "sha"),
                              Path(tmp) / "cache", 6.0, 640, ask=ask, log=lambda m: None, ram=ram, unload=unload)


@check
def answers_are_cached_and_a_rerun_asks_nothing():
    """the first run asks the model once per sheet; a second run asks nothing and gives the same answers"""
    calls = []

    def ask(model, prompt, jpeg, caps):
        calls.append(jpeg.name)
        return record(notable=f"sheet {jpeg.name}")
    with tempfile.TemporaryDirectory() as tmp:
        first, s1 = run_labels(tmp, ask)
        second, s2 = run_labels(tmp, ask)
    return (len(calls) == 3 and s1["model_calls"] == 3 and s1["cache_hits"] == 0 and s2["model_calls"] == 0
            and s2["cache_hits"] == 3 and [r["answer"] for r in first] == [r["answer"] for r in second]
            and calls[1] == index.frame_name(6.0))


@check
def a_stopped_run_carries_on_and_errors_are_asked_again():
    """a run that dies at the 3rd sheet keeps the first two answers: the next run asks only for the rest; an
    unusable answer is not cached, so it is asked again"""
    calls = []

    def dies(model, prompt, jpeg, caps):
        if len(calls) == 2:
            raise index.IndexError_("Ollama stopped answering")
        calls.append(jpeg.name)
        return record()

    def bad_then_good(model, prompt, jpeg, caps):
        calls.append(jpeg.name)
        return {"answer": None, "error": "unusable answer: x", "wall_s": 0.01} if len(calls) == 3 else record()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run_labels(tmp, dies)
            return False
        except index.IndexError_:
            pass
        _, s2 = run_labels(tmp, bad_then_good)
        _, s3 = run_labels(tmp, bad_then_good)
    return (s2["cache_hits"] == 2 and s2["model_calls"] == 1 and s2["model_errors"] == 1
            and s3["cache_hits"] == 2 and s3["model_calls"] == 1 and s3["model_errors"] == 0)


@check
def the_cache_key_covers_what_decides_the_answer():
    """another model digest, prompt, sheet time, sheet length or frame width is a different cache entry"""
    v = Path("nowhere.mp4")
    base = index.cache_fields(v, 6.0, 6.0, 640, "m", "d1", "sha", None)
    others = [index.cache_fields(v, 6.0, 6.0, 640, "m", "d2", "sha", None),
              index.cache_fields(v, 6.0, 6.0, 640, "m", "d1", "sha2", None),
              index.cache_fields(v, 12.0, 6.0, 640, "m", "d1", "sha", None),
              index.cache_fields(v, 6.0, 3.0, 640, "m", "d1", "sha", None),
              index.cache_fields(v, 6.0, 6.0, 320, "m", "d1", "sha", None)]
    return all(o != base for o in others) and base == index.cache_fields(v, 6.0, 6.0, 640, "m", "d1", "sha", None)


@check
def low_memory_unloads_the_model_then_stops_the_run():
    """with little free memory the model is unloaded (not more often than every RELOAD_MIN_CALLS calls) and the run
    goes on; if memory is still under the floor it stops with a message, and the answers so far stay cached"""
    unloads = []
    times = [k * 6.0 for k in range(25)]
    with tempfile.TemporaryDirectory() as tmp:
        _, stats = run_labels(tmp, lambda *a: record(), ram=lambda: 6.0, times=times,
                              unload=lambda m: unloads.append(m))
        try:
            run_labels(tmp + "b", lambda *a: record(), ram=lambda: 1.0, times=times)
            stopped = False
        except index.IndexError_ as e:
            stopped = "memory" in str(e)
    return stats["reloads"] == 2 and len(unloads) == 2 and stats["model_calls"] == 25 and stopped


@check
def memory_falling_fast_unloads_the_model_without_waiting_10_calls():
    """launch-fixes: a prepare with the guard was still stopped from outside at about 3.8 GB free. The model is now
    unloaded under 7 GB (every 10 calls), under 5.5 GB after any call, and the run stops cleanly under 4.5 GB, above
    where it was stopped"""
    rule = (not index.should_unload(8.0, 50) and not index.should_unload(6.5, 9) and index.should_unload(6.5, 10)
            and index.should_unload(5.0, 1) and not index.should_unload(5.0, 0) and not index.should_unload(None, 50)
            and index.MIN_FREE_RAM_GB > 4.0 and index.RELOAD_BELOW_GB > index.URGENT_BELOW_GB > index.MIN_FREE_RAM_GB)
    unloads, frees = [], iter([20.0] * 3 + [5.0, 12.0] + [20.0] * 40)
    times = [k * 6.0 for k in range(10)]
    with tempfile.TemporaryDirectory() as tmp:
        _, stats = run_labels(tmp, lambda *a: record(), ram=lambda: next(frees), times=times,
                              unload=lambda m: unloads.append(m))
    return rule and stats["reloads"] == 1 and len(unloads) == 1 and stats["model_calls"] == 10


@check
def held_out_footage_is_refused():
    """C:\\AI\\gta\\heldout is off limits and the input folder is not; a video in an off-limits folder is refused
    before ffmpeg, the model or the library is touched (tried on a stand-in folder, never on the real footage)"""
    real_rule = (index.off_limits(Path(r"C:\AI\gta\heldout\heldout1.webm")) == Path(r"C:\AI\gta\heldout")
                 and index.off_limits(Path(r"C:\AI\gta\heldout\sub\x.webm")) is not None
                 and index.off_limits(Path(r"C:\AI\gta\input\test1.webm")) is None)
    touched, saved = [], index.OFF_LIMITS

    def never(*args, **kw):
        touched.append(args)
        raise AssertionError("an off-limits video got as far as the model")
    with tempfile.TemporaryDirectory() as tmp:
        barred = Path(tmp) / "heldout_stand_in"
        barred.mkdir()
        (barred / "secret.mp4").write_bytes(b"not a video")
        index.OFF_LIMITS = (barred,)
        try:
            index.index_video(barred / "secret.mp4", library=Path(tmp) / "lib", ask=never,
                              ollama=SimpleNamespace(check_ollama=never, unload=never), log=lambda m: None)
            refused = False
        except index.IndexError_ as e:
            refused = "held-out" in str(e)
        finally:
            index.OFF_LIMITS = saved
        nothing_written = not (Path(tmp) / "lib").exists()
    return real_rule and refused and not touched and nothing_written


@check
def the_indexer_never_reads_the_answer_keys():
    """index.py and library.py don't mention the answer keys or import eval: the keys are for measuring only"""
    for name in ("index.py", "library.py"):
        src = (HERE / name).read_text(encoding="utf-8")
        code = src.split('"""', 2)[2]   # the code after the module's docstring
        if "answer_keys" in code or "import eval" in code or "indexeval" in code or "KEY_DIR" in code:
            return False
    return True


# --- End to end: a synthetic video, a stand-in for the model ---

W, H, FPS, PART_S = 1920, 1080, 2, 12


def make_video(path):
    """48 s: bars only, bars + 2 earned stars, no HUD at all, bars again; 12 s each."""
    base = bytearray(bytes([90, 90, 90]) * (W * H))

    def rect(buf, x0, x1, y0, y1, rgb):
        row = bytes(rgb) * (x1 - x0)
        for y in range(y0, y1):
            buf[(y * W + x0) * 3:(y * W + x1) * 3] = row

    bars = bytearray(base)
    for (x0, x1), rgb in zip(PROF.bar_segments, [(60, 190, 60), (60, 150, 225), (225, 190, 40)]):
        rect(bars, x0, x1, PROF.bar_box[1] - 3, PROF.bar_box[1] + PROF.bar_box[3] + 3, rgb)
    stars = bytearray(bars)
    sx, sy = PROF.star_box[:2]
    for (x, y), v in star_row(2).items():
        i = ((sy + y) * W + sx + x) * 3
        stars[i:i + 3] = bytes([v, v, v])
    proc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0", "-c:v", "libx264", "-preset", "ultrafast",
                             "-crf", "10", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for part in (bars, stars, base, bars):
        frame = bytes(part)
        for _ in range(PART_S * FPS):
            proc.stdin.write(frame)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg could not make the synthetic video")


def fake_ask(model, prompt, jpeg, caps):
    """The stand-in model: answers by the sheet's time, read from its file name. It calls the no-HUD part on_foot
    (wrong on purpose: the HUD rule must overrule it) and the last part a menu (a HUD blind spot)."""
    t = int(jpeg.stem.split("_")[1]) / 1000
    STATE.setdefault("asked", []).append(t)
    STATE.setdefault("sheet_bytes", {})[t] = jpeg.stat().st_size
    if t < 24:
        return record("driving", f"Player drives a car at {t:g} s.")
    if t < 36:
        return record("on_foot", "A man stands in a room.", vehicle="none")
    return record("menu_map", "Mission passed screen.", vehicle="none")


def end_to_end():
    """Make the video and index it twice (the second time from the cache); keep everything in STATE."""
    if "error" in STATE or "index" in STATE:
        return
    try:
        tmp = STATE["tmp"] = Path(tempfile.mkdtemp(prefix="indextest_"))
        video = tmp / "synthetic_hud.mp4"
        make_video(video)
        ollama = SimpleNamespace(check_ollama=lambda m: {"digest": "fake", "capabilities": [], "loaded": []},
                                 unload=lambda m: STATE.setdefault("unloads", []).append(m))
        lib = tmp / "library"
        logs = []
        STATE["index"] = index.index_video(video, library=lib, ask=fake_ask, ollama=ollama, log=logs.append,
                                           ram=lambda: 16.0)
        STATE["asked_first"] = len(STATE["asked"])
        STATE["again"] = index.index_video(video, library=lib, ask=fake_ask, ollama=ollama, log=logs.append,
                                           ram=lambda: 16.0)
        STATE["lib"], STATE["video"], STATE["logs"] = lib, video, logs
    except Exception as e:
        STATE["error"] = f"{type(e).__name__}: {e}"
        raise


def e2e(fn):
    """A check that needs the end-to-end run."""
    def wrapped():
        end_to_end()
        if "error" in STATE:
            raise RuntimeError("the end-to-end run failed: " + STATE["error"])
        return fn()
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return check(wrapped)


@e2e
def e2e_sheets_are_cut_at_the_right_times():
    """48 s of video gives 8 sheets at 0, 6, ... 42 s, each a 1280x720 JPEG of 4 frames, and 96 HUD samples"""
    idx = STATE["index"]
    sheet = STATE["lib"] / "synthetic_hud" / idx["sheets"][3]["file"]
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", str(sheet)], capture_output=True, text=True).stdout.strip()
    saved = json.loads((STATE["lib"] / "synthetic_hud" / "hud.json").read_text(encoding="utf-8"))
    return ([s["t"] for s in idx["sheets"]] == [k * 6.0 for k in range(8)] and size == "1280,720"
            and len(saved["samples"]) == 96 and sorted(STATE["asked"][:8]) == [k * 6.0 for k in range(8)])


@e2e
def dec15_e2e_an_index_made_without_register_is_not_in_library_json():
    """Known #8 (Dec 15): index_video(register=False), as bank.py indexes a layout it may not keep, writes the recording's
    index.json and returns the same index, but leaves library.json alone; by default it registers it, as before"""
    with tempfile.TemporaryDirectory() as tmp:
        lib = Path(tmp) / "library"
        shutil.copytree(STATE["lib"] / "synthetic_hud", lib / "synthetic_hud")        # its saved HUD pass and sheets
        ollama = SimpleNamespace(check_ollama=lambda m: {"digest": "fake", "capabilities": [], "loaded": []},
                                 unload=lambda m: None)
        kw = {"library": lib, "ask": fake_ask, "ollama": ollama, "log": lambda m: None, "ram": lambda: 16.0,
              "cache_dir": STATE["lib"] / "_cache"}
        (lib / "synthetic_hud" / "index.json").unlink()
        idx = index.index_video(STATE["video"], register=False, **kw)
        without = (lib / "library.json").exists(), (lib / "synthetic_hud" / "index.json").is_file()
        index.index_video(STATE["video"], **kw)
        listed = sorted(index.read_library(lib)["videos"])
    return without == (False, True) and idx["segments"] == STATE["index"]["segments"] and listed == ["synthetic_hud"], (
        without, listed)


@e2e
def e2e_the_hud_is_read_from_the_picture():
    """the HUD rules are on; the drawn stars are read as 2 stars for about 12 s; the 12 s with no bars are found as
    a no-minimap stretch"""
    hud_ = STATE["index"]["hud"]
    return (hud_["on"] is True and 11.0 <= hud_["stars_s"] <= 13.0 and 12.0 <= hud_["no_minimap_s"] <= 13.5
            and hud_["phone_s"] == 0 and [s["hud_stars"] for s in STATE["index"]["sheets"]][2:4] == [2, 2])


@e2e
def e2e_segments_follow_the_hud_and_the_model():
    """driving 0-12 s; chase with max_stars 2 while the stars show (the model only said driving); the no-HUD part is
    a never_use cutscene although the model said on_foot; the model's menu is never_use too"""
    got = [(s["activity"], s["never_use"], s["max_stars"]) for s in STATE["index"]["segments"]]
    segs = STATE["index"]["segments"]
    return (got == [("driving", False, 0), ("chase", False, 2), ("cutscene", True, 0), ("menu_map", True, 0)]
            and abs(segs[1]["start_s"] - 12.0) <= 0.5 and abs(segs[2]["start_s"] - 24.0) <= 0.5
            and abs(segs[3]["start_s"] - 36.0) <= 0.5 and segs[3]["end_s"] == 48.0
            and segs[1]["decided_by"].startswith("hud") and segs[2]["decided_by"] == "hud: no minimap"
            and segs[2]["model_said"] == {"on_foot": 2})


@e2e
def e2e_files_are_written():
    """index.json, review.html (never_use rows marked, one row per segment, sheets linked) and library.json (one
    entry for the video, with its profile and model) are written; the model is unloaded at the end of each run"""
    folder = STATE["lib"] / "synthetic_hud"
    page = (folder / "review.html").read_text(encoding="utf-8")
    lib = json.loads((STATE["lib"] / "library.json").read_text(encoding="utf-8"))
    entry = lib["videos"]["synthetic_hud"]
    saved = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    return (saved["segments"] == STATE["again"]["segments"] and page.count('<tr class="never">') == 2
            and page.count('<tr class="ok">') == 2 and "NEVER USE" in page and "frames/f_" in page
            and list(lib["videos"]) == ["synthetic_hud"] and entry["profile"] == "gta5" and entry["game"] == "GTA V"
            and entry["segments"] == 4 and entry["model"] == index.MODEL and 23.0 <= entry["never_use_s"] <= 25.0
            and len(STATE["unloads"]) == 2)


@e2e
def e2e_a_rerun_is_cached_and_keeps_the_first_runs_timing():
    """the second run asks the model nothing, redoes no decode, gives the same segments, and keeps the timing of
    the run that did the work"""
    first, again = STATE["index"], STATE["again"]
    return (STATE["asked_first"] == 8 and len(STATE["asked"]) == 8 and again["segments"] == first["segments"]
            and first["timing_s"]["model_calls"] == 8 and again["timing_s"]["model_calls"] == 8
            and "last_rerun_total" in again["timing_s"]
            and any("already there" in line for line in STATE["logs"]))


@e2e
def e2e_search_finds_the_chase():
    """library.find on the new library: chase with 2+ stars and 6+ s finds the one chase; never_use segments are
    left out unless asked for; --activity takes several values"""
    idxs = library.load_library(STATE["lib"])
    chase = library.find(idxs, activity=["chase"], min_stars=2, min_len=6)
    return (len(chase) == 1 and chase[0]["video"] == "synthetic_hud" and chase[0]["max_stars"] == 2
            and chase[0]["path"] == str(STATE["video"].resolve())
            and len(library.find(idxs)) == 2 and len(library.find(idxs, exclude_never_use=False)) == 4
            and len(library.find(idxs, activity=["chase", "driving"])) == 2
            and library.find(idxs, activity=["cutscene"]) == []
            and len(library.find(idxs, min_stars=3)) == 0)


# --- library.py on made-up indexes ---

def made_up_library():
    times, recs, segs, _ = made_up_index()
    one = {"video": {"stem": "vidA", "path": r"C:\x\vidA.webm", "duration_s": 60.0},
           "profile": {"name": "gta5", "game": "GTA V"}, "indexed": "2026-11-13T00:00:00", "segments": segs}
    two = {"video": {"stem": "vidB", "path": r"C:\x\vidB.webm", "duration_s": 60.0},
           "profile": {"name": "gta6", "game": "GTA VI"}, "indexed": "2026-11-20T00:00:00", "segments": segs[:2]}
    return [one, two]


@check
def find_filters_by_every_key():
    """find filters by activity, stars, length, vehicle, police, text, the segment before, video and profile"""
    lib = made_up_library()
    f = library.find
    return ([r["video"] for r in f(lib, activity=["chase"])] == ["vidA", "vidB"]
            and len(f(lib, activity=["chase"], profile="gta6")) == 1
            and len(f(lib, min_stars=2)) == 2 and len(f(lib, min_stars=1, max_stars=1)) == 0
            and [r["activity"] for r in f(lib, video=["vidA"], min_len=10)] == ["chase", "driving"]
            and [r["activity"] for r in f(lib, video=["vidA"], max_len=6)] == ["driving", "shootout", "on_foot"]
            and len(f(lib, vehicle=["car"], video=["vidA"])) == 3 and len(f(lib, police=True)) == 1
            and [r["activity"] for r in f(lib, text=["BODY", "nothing"])] == ["on_foot"]
            and [r["start_s"] for r in f(lib, after=["chase"])] == [20.0]
            and [r["activity"] for r in f(lib, video=["vidA"], after=["cutscene"], exclude_never_use=False)]
            == ["shootout"])


@check
def text_search_reads_every_sheet_of_a_segment():
    """a segment keeps 6 notable lines at most, but a text search reads every sheet inside it: a word said in one
    of 20 sheets is found, the row gives that line and its time, and a word in no sheet finds nothing"""
    times = [k * 6.0 for k in range(20)]
    recs = [record("driving", f"Player drives a car, part {k}.") for k in range(20)]
    recs[13] = record("driving", "Car hits a lamp post and explodes.")
    segs = index.build_segments(times, recs, 6.0, 120.0, hud(240))
    idx = {"video": {"stem": "long", "path": "x", "duration_s": 120.0}, "profile": {"name": "gta5", "game": "GTA V"},
           "settings": {"every_s": 6.0}, "segments": segs,
           "sheets": [{"t": t, **r["answer"]} for t, r in zip(times, recs)]}
    rows = library.find([idx], text=["lamp post"])
    return (len(segs) == 1 and len(segs[0]["notable"]) == 6
            and not any("lamp" in n["text"] for n in segs[0]["notable"])
            and len(rows) == 1 and rows[0]["text_hits"] == [{"t": 78.0, "text": "Car hits a lamp post and explodes."}]
            and rows[0]["notable"] == "Car hits a lamp post and explodes."
            and library.find([idx], text=["helicopter"]) == [] and library.find([idx])[0]["text_hits"] == [])


@check
def never_use_is_left_out_by_default():
    """find leaves never_use segments out unless exclude_never_use is false; asking for cutscenes finds nothing
    by default"""
    lib = made_up_library()[:1]
    return (not any(r["never_use"] for r in library.find(lib)) and len(library.find(lib)) == 5
            and len(library.find(lib, exclude_never_use=False)) == 7 and library.find(lib, activity=["cutscene"]) == []
            and len(library.find(lib, activity=["cutscene"], exclude_never_use=False)) == 2)


@check
def a_wrong_query_is_an_error():
    """an unknown query key, an unknown activity and a min_stars that isn't a number each raise LibraryError"""
    for q in ({"speed": 3}, {"activity": ["racing"]}, {"min_stars": "two"}, {"after": ["flying", "x"]},
              {"exclude_never_use": "yes"}):
        try:
            library.find(made_up_library(), **q)
            return False
        except library.LibraryError:
            pass
    return True


@check
def the_shotlist_holds_only_shots():
    """shotlist.json loads; it has the six launch-week topics and at least one more; every topic is 'verify after
    launch'; topics and shots hold nothing but ids, titles, what to look for and a valid query (no facts)"""
    data = library.load_shotlist()
    ids = [t["id"] for t in data["topics"]]
    needed = {"wanted-system", "police-chase", "driving-vehicles", "combat-weapons", "exploring-map", "heist-robbery"}
    return (needed <= set(ids) and len(ids) > len(needed) and len(ids) == len(set(ids))
            and all(t["status"] == "verify after launch" and set(t) == {"id", "title", "status", "shots"}
                    for t in data["topics"])
            and all(set(s) == {"id", "want", "query"} for t in data["topics"] for s in t["shots"])
            and "claim" not in json.dumps(data["topics"]).lower())


@check
def a_shotlist_topic_must_be_marked_verify_after_launch():
    """a shot-list whose topic has another status, or a shot with a bad query, is refused"""
    with tempfile.TemporaryDirectory() as tmp:
        ok = {"id": "a", "title": "A", "status": "verify after launch",
              "shots": [{"id": "s", "want": "w", "query": {"activity": ["chase"]}}]}
        for n, topic in enumerate([dict(ok, status="confirmed"), dict(ok, shots=[]),
                                   dict(ok, shots=[{"id": "s", "want": "w", "query": {"activity": ["racing"]}}])]):
            path = Path(tmp) / f"{n}.json"
            path.write_text(json.dumps({"topics": [topic]}), encoding="utf-8")
            try:
                library.load_shotlist(path)
                return False
            except library.LibraryError:
                pass
        path = Path(tmp) / "ok.json"
        path.write_text(json.dumps({"topics": [ok]}), encoding="utf-8")
        return len(library.load_shotlist(path)["topics"]) == 1


@check
def coverage_counts_segments_per_topic():
    """coverage runs each shot's query: a topic's segment count is its distinct segments over all its shots, and
    a profile limits it to recordings indexed with that profile"""
    shotlist = {"topics": [{"id": "t", "title": "T", "status": "verify after launch", "shots": [
        {"id": "a", "want": "chase", "query": {"activity": ["chase"]}},
        {"id": "b", "want": "2 stars", "query": {"min_stars": 2}},
        {"id": "c", "want": "flying", "query": {"activity": ["flying"]}}]}]}
    cov = library.coverage(made_up_library(), shotlist)[0]
    only5 = library.coverage(made_up_library(), shotlist, profile="gta5")[0]
    return (cov["segments"] == 2 and cov["shots_covered"] == 2 and [s["found"] for s in cov["shots"]] == [2, 2, 0]
            and cov["shots"][0]["seconds"] == 28.0 and only5["segments"] == 1)


@check
def a_library_json_that_cant_be_read_is_never_replaced_by_an_empty_one():
    """G#4a (Nov 29): update_library read library.json with read_json, which returns None for a file that is cut short
    or locked as well as for one that isn't there, so indexing a recording then wrote a library of that one recording
    over all the others. Only a missing file starts a new library now; one that is cut short, can't be read (locked) or
    isn't a library stops with index.StateError and is left as it was"""
    def made(stem):
        return {"video": {"stem": stem, "path": f"C:\\x\\{stem}.webm", "duration_s": 60.0},
                "profile": {"name": "gta6", "game": "GTA 6"}, "indexed": "2026-11-29T10:00:00", "model": {"name": "m"},
                "settings": {"every_s": 6.0},
                "segments": [{"start_s": 0.0, "end_s": 60.0, "duration_s": 60.0, "activity": "driving", "never_use": False}]}
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        lib = Path(tmp)
        path = lib / "library.json"
        index.update_library(lib, made("first"))
        index.update_library(lib, made("second"))
        good = path.read_bytes()
        got["kept_both"] = sorted(json.loads(good)["videos"]) == ["first", "second"]
        real_read = Path.read_text
        for name, write, locked in (("cut short", good[:len(good) // 2], False), ("locked", good, True),
                                    ("not a library", b"[1, 2]", False)):
            path.write_bytes(write)
            if locked:
                Path.read_text = lambda self, *a, **k: (_ for _ in ()).throw(PermissionError("locked by another program")) \
                    if self.name == "library.json" else real_read(self, *a, **k)
            try:
                index.update_library(lib, made("third"))
                got[name] = "replaced"
            except index.StateError:
                got[name] = "stopped" if path.read_bytes() == write else "stopped but changed"
            except Exception as e:
                got[name] = f"{type(e).__name__}: {e}"
            finally:
                Path.read_text = real_read
        path.unlink()
        index.update_library(lib, made("fresh"))
        got["fresh"] = sorted(json.loads(path.read_bytes())["videos"]) == ["fresh"]
    return (got["kept_both"] and got["fresh"]
            and all(got[k] == "stopped" for k in ("cut short", "locked", "not a library"))), got


# --- Dec 15 b: the owner's records are written safely (Gemini's audit: Known #9, #12) ---

@check
def dec15_two_writers_of_one_file_never_share_a_temp_file_and_a_broken_write_leaves_none():
    """Known #9: write_json and write_text wrote to <file>.tmp, one name for every writer, so "bank.py posted" during a
    build could take the build's half-written file, or the build then failed as its temp file was gone. Now each write has
    a temp file of its own beside the file: a second write that comes in between the first one's temp file and its swap
    leaves both whole, the later swap wins, and no temp file is left. A write that breaks half way (a full disk), or a swap
    that is refused, leaves the last whole file and no temp file either. A file someone is reading for a moment is waited
    for"""
    import os
    got, real_replace = {}, os.replace
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for name, write, body in (("json", index.write_json, lambda n: {"shorts": [n]}),
                                  ("text", index.write_text, lambda n: f"page {n}\n")):
            path, inner = t / f"record_{name}.json", []

            def between(src, dst, *a, **k):
                if not inner:
                    inner.append(Path(src).name)
                    write(path, body("second"))              # another program writes the same file right now
                return real_replace(src, dst, *a, **k)
            os.replace = between
            try:
                write(path, body("first"))
                why = None
            except OSError as e:
                why = f"{type(e).__name__}"
            finally:
                os.replace = real_replace
            whole = path.read_text(encoding="utf-8")
            with testkit.half_written(path.name) as broke:
                try:
                    write(path, body("a third, longer one"))
                    half = "no error"
                except OSError as e:
                    half = str(e)
            tries = []

            def busy_twice(src, dst, *a, **k):
                tries.append(1)
                if len(tries) <= 2:
                    raise PermissionError(13, "in use by another program")
                return real_replace(src, dst, *a, **k)

            def refused(src, dst, *a, **k):
                raise OSError("the disk is gone")
            still = path.read_text(encoding="utf-8")
            os.replace = refused
            try:
                write(path, body("a fourth"))
                gone = "no error"
            except OSError as e:
                gone = str(e)
            finally:
                os.replace = real_replace
            os.replace = busy_twice
            try:
                write(path, body("after a wait"))
            except OSError as e:
                tries.append(f"{type(e).__name__}")
            finally:
                os.replace = real_replace
            got[name] = (why, "first" in whole, half, len(broke), still == whole, gone, len(tries),
                         "after a wait" in path.read_text(encoding="utf-8"), sorted(p.name for p in t.iterdir()
                                                                                     if p.name.endswith("tmp")))
    want = (None, True, "the disk is full", 1, True, "the disk is gone", 3, True, [])
    return got == {"json": want, "text": want}, got


@check
def dec15_every_writer_of_a_record_uses_a_temp_file_of_its_own():
    """Known #9: the pictures used (picker), facts.json (facts), a posted topic (bank.new_topics), the picture tags
    (tag_media), the vision answers' cache (vlm), a day's scan (day_scan) and a calibration session (calibrate) each wrote to
    one fixed temp name too. Each is called here with that name already taken (by a folder): every one still writes its
    file whole, with the line endings it had, and leaves no temp file. Review #11: the line endings of posted_topics.json
    were never looked at, and a topic turned a Windows one's (CRLF) into LF from top to bottom; both kinds are, here"""
    import bank
    import calibrate
    import day_scan
    import facts
    import picker
    import tag_media
    import vlm
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def run(name, path, write, starts=None, ends=None):
            path.parent.mkdir(parents=True, exist_ok=True)
            for fixed in {path.with_name(path.name + ".tmp"), path.with_suffix(".tmp")}:
                fixed.mkdir()
            try:
                write()
                data = path.read_bytes()
                json.loads(data)
                left = [p.name for p in path.parent.iterdir() if p.name.endswith(".tmp") and not p.is_dir()]
                lines = {line[-2:] if line.endswith(b"\r\n") else line[-1:] for line in data.splitlines(True)}
                got[name] = ("ok" if not left and (starts is None or data.startswith(starts)) and ends in (None, *lines)
                             and (ends is None or len(lines) == 1) else (left, lines, data[:60]))
            except Exception as e:
                got[name] = f"{type(e).__name__}: {e}"
        used = t / "a" / "_used_media.json"
        run("picker", used, lambda: picker.save_used("a Short", ["rockstar/a.jpg"], used))
        fact = t / "b" / "facts.json"
        fact.parent.mkdir()
        fact.write_bytes(b'{"facts": []}\n')
        run("facts", fact, lambda: facts.write_facts(fact, '{\n "facts": [1]\n}\n'), b'{\n "facts"', b"\n")
        for name, nl in (("bank, Windows line endings", b"\r\n"), ("bank, LF", b"\n")):
            topics = t / name / "posted_topics.json"
            topics.parent.mkdir()
            topics.write_bytes(b'{"about": "x", "topics": [' + nl + b" ]" + nl + b"}" + nl)
            run(name, topics, lambda: bank.add_topic({"name": "a", "type": "crash", "posted": "2026-12-15",
                                                      "rules": [{"all_words": ["car"]}]}, topics),
                b'{"about": "x", "topics": [' + nl + b'  {"name"', nl)
        tags = t / "d" / "tags.json"
        run("tag_media", tags, lambda: tag_media.write_json(tags, {"files": {}}))
        fields = {"video": "C:\\x\\rec.webm", "t": 1.0}
        run("vlm", vlm.cache_path(t / "e", fields), lambda: vlm.cache_save(t / "e", fields, {"answer": 1}))
        scan = t / "f" / "scan.json"
        run("day_scan", scan, lambda: day_scan.write_json(scan, {"recordings": {}}))
        session = SimpleNamespace(dir=t / "g", file=t / "g" / "session.json", data={"name": "x"})
        run("calibrate", session.file, lambda: calibrate.Session.save(session))
    return all(v == "ok" for v in got.values()) and len(got) == 8, {k: v for k, v in got.items() if v != "ok"}


@check
def dec15_two_jobs_that_start_at_once_cant_both_take_the_heavy_lock():
    """Gemini #12: heavy.acquire looked whether the lock was free and then wrote it, so two jobs starting in the same moment
    both took it. The lock file is now made in one step that only one job can do (O_CREAT | O_EXCL). Here the second job
    starts between the first one's look and its write: one has the lock, the other is told who holds it; the same when
    both find the same dead job's lock. A lock file still being written (empty, seconds old) is another job starting, not
    a dead one; one that has been unreadable for longer is taken over, as before. A lock that is being read in the moment
    it is released is still released"""
    import heavy
    import os
    import time
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in ("free", "stale"):
            lock, seen = Path(tmp) / f"{case}.json", {}
            if case == "stale":
                lock.write_text(json.dumps({"pid": 999, "what": "a dead job", "token": "old", "created": 1.0}), encoding="utf-8")

            def take(who, pid, alive):
                try:
                    seen[who] = heavy.acquire(who, lock, alive, pid=pid, env={})
                except heavy.Busy as e:
                    seen[who] = f"Busy: {e}"
            started = []

            def alive(pid):
                if pid == 111 and not started:               # the first job looks itself up, just before it writes
                    started.append(1)
                    take("second", 222, lambda p: None if p == 999 else 1.0)
                return None if pid == 999 else 1.0
            take("first", 111, alive)
            data = json.loads(lock.read_text(encoding="utf-8"))
            tokens = [k for k, v in seen.items() if v and not v.startswith("Busy")]
            busy = [v for v in seen.values() if v and v.startswith("Busy")]
            got[case] = (len(tokens) == 1 and len(busy) == 1 and data["what"] == tokens[0] and tokens[0] in busy[0]
                         or (seen, data))
        half = Path(tmp) / "half.json"
        half.write_bytes(b"")
        waits = []
        try:                                             # (no real waiting, and no token or None: only Busy will do)
            got["being written"] = f"took it: {heavy.acquire('me', half, lambda p: 1.0, pid=1, env={}, sleep=waits.append)}"
        except heavy.Busy as e:
            got["being written"] = (half.read_bytes() == b"" and "starting right now" in str(e) and str(half) in str(e)
                                    and len(waits) == 100 and 1.0 < sum(waits) < heavy.WRITING_S)
        os.utime(half, (time.time() - 3600, time.time() - 3600))
        got["left broken"] = bool(heavy.acquire("me", half, lambda p: 1.0, pid=1, env={}))
        # A waiting program reads the lock in the moment it is freed: Windows can't delete a file that is open
        import threading
        read = Path(tmp) / "free.json"
        token = json.loads(read.read_text(encoding="utf-8"))["token"]
        reader = open(read, "rb")
        timer = threading.Timer(0.2, reader.close)
        timer.start()
        heavy.release(token, read, env={})
        timer.join()
        got["freed while it is read"] = not read.exists()
        read.write_bytes(b"{}")
        got["nothing left over"] = sorted(p.name for p in Path(tmp).iterdir()) == ["free.json", "half.json", "stale.json"]
    return all(v is True for v in got.values()), got


@check
def dec15c_review_only_says_a_damaged_index_is_damaged():
    """Review #3: index.py --review-only read a damaged index.json as none and said to index the recording first (hours of
    work for a file that a copy would put back). It says the file can't be read now, and leaves it and the old review.html
    as they are; a recording with no index.json is still told to be indexed first, and a good one gets its page"""
    got, keep = {}, (index.fastff.use, index.write_review, sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        lib = Path(tmp)
        for stem, data in (("good", b'{"video": {}}'), ("damaged", b'{"video": {"st')):
            (lib / stem).mkdir()
            (lib / stem / "index.json").write_bytes(data)
            (lib / stem / "review.html").write_bytes(b"the old page")
        index.fastff.use = lambda *a, **k: None
        index.write_review = lambda idx, out: Path(out).write_bytes(b"a new page")
        try:
            for stem in ("good", "damaged", "none"):
                sys.argv = ["index.py", str(lib / f"{stem}.webm"), "--review-only", "--library", str(lib)]
                try:
                    index.main()
                    got[stem] = "made"
                except SystemExit as e:
                    got[stem] = str(e.code)
        finally:
            index.fastff.use, index.write_review, sys.argv = keep
        pages = {s: (lib / s / "review.html").read_bytes() for s in ("good", "damaged")}
        same = (lib / "damaged" / "index.json").read_bytes() == b'{"video": {"st'
    return (got["good"] == "made" and "can't be read" in got["damaged"] and "index it first" not in got["damaged"]
            and "index it first" in got["none"] and same
            and pages == {"good": b"a new page", "damaged": b"the old page"}), (got, pages)


@check
def dec15c_a_lock_another_job_has_just_made_is_never_cleared_as_a_dead_one():
    """Review #6: a job that found a lock file left empty long ago (its program stopped while it wrote it) deleted whatever
    empty file was there when its turn came: also the one another job had made that instant and not written yet, so two
    jobs ran at once. And a delete that Windows refused for a moment (the new job was writing the file) was tried again
    without looking what the file held by then. Every try looks again now: the lock still holds the same bytes, and
    it is a whole lock of a dead job or has been unreadable for WRITING_S. The marker beside it is cleared by the same rule"""
    import heavy
    import os
    import time
    got, real_unlink, old = {}, Path.unlink, time.time() - 3600
    with tempfile.TemporaryDirectory() as tmp:
        lock = Path(tmp) / "lock.json"
        dead = json.dumps({"pid": 999, "what": "a dead job", "token": "old", "created": 1.0}).encode()
        new = json.dumps({"pid": 222, "what": "a new job", "token": "new", "created": 2.0}).encode()
        lock.write_bytes(b"")
        heavy.clear_stale(lock, b"")
        got["made this instant"] = lock.exists()
        for case, data in (("empty for an hour", b""), ("half a lock for an hour", dead[:20])):
            lock.write_bytes(data)
            os.utime(lock, (old, old))
            heavy.clear_stale(lock, data)
            got[case] = not lock.exists()
        lock.write_bytes(dead)
        heavy.clear_stale(lock, dead)
        got["a dead job's"] = not lock.exists()
        for case, was, now in (("written while the delete was refused", b"", new), ("made while the delete was refused", dead, b"")):
            lock.write_bytes(was)
            os.utime(lock, (old, old))

            def refused_once(self, *a, **k):
                if self == lock and lock.read_bytes() == was and was != now:
                    lock.write_bytes(now)                # another job's lock by now
                    raise PermissionError(13, "in use by another program")
                return real_unlink(self, *a, **k)
            Path.unlink = refused_once
            try:
                heavy.clear_stale(lock, was)
            finally:
                Path.unlink = real_unlink
            got[case] = lock.exists() and lock.read_bytes() == now
        marker = Path(f"{lock}.stale")
        lock.write_bytes(dead)
        marker.write_bytes(b"")
        heavy.clear_stale(lock, dead)
        got["another job is clearing it"] = lock.exists() and marker.exists()
        os.utime(marker, (old, old))
        heavy.clear_stale(lock, dead)
        heavy.clear_stale(lock, dead)
        got["one that stopped while clearing it"] = not lock.exists() and not marker.exists()
    return all(v is True for v in got.values()) and len(got) == 8, got


@check
def dec15c_a_lock_that_couldnt_be_written_leaves_no_empty_file():
    """Review #6: when the new lock file's text couldn't be written (a full disk, Ctrl+C), the empty file stayed: the next
    job was told that another one is starting right now, and waited, for 5 s. The file is gone with the error now, for a
    write that fails, one that is cut short, and an fsync that fails; the next job gets the lock at once"""
    import heavy
    import os
    got, keep = {}, (os.write, os.fsync)

    def full(*a):
        raise OSError(28, "No space left on device")

    def stopped(*a):
        raise KeyboardInterrupt
    with tempfile.TemporaryDirectory() as tmp:
        lock = Path(tmp) / "lock.json"
        for case, name, fake in (("write", "write", full), ("Ctrl+C", "write", stopped), ("fsync", "fsync", full),
                                 ("cut short", "write", lambda fd, data: keep[0](fd, data[:5]))):
            setattr(os, name, fake)
            try:
                heavy.acquire("me", lock, lambda p: 1.0, pid=1, env={})
                why = "no error"
            except (OSError, KeyboardInterrupt) as e:
                why = type(e).__name__
            finally:
                os.write, os.fsync = keep
            left = lock.exists()
            lock.unlink(missing_ok=True)
            got[case] = (why, left)
        got["next"] = bool(heavy.acquire("me", lock, lambda p: 1.0, pid=1, env={}, tries=1))
    return got == {"write": ("OSError", False), "Ctrl+C": ("KeyboardInterrupt", False), "fsync": ("OSError", False),
                   "cut short": ("OSError", False), "next": True}, got


def main():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("ERROR: ffmpeg/ffprobe not found on PATH")
        sys.exit(1)
    try:
        ok = testkit.run(CHECKS)
    finally:
        if "tmp" in STATE:
            shutil.rmtree(STATE["tmp"], ignore_errors=True)   # the folder this test made
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
