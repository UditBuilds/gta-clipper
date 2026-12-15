"""Checks for meme mode (meme_short.py, PR 39): rules 1-8 of the owner's brief of Nov 27, each with specs that must pass
and specs that must fail, and tiny real renders whose first and last frames are measured on the pixels (the caption's
place and its swap, the letterbox bars, the punch-in's zoom, the replay's slow motion, the loudness and the true peak).
No Ollama, no Whisper, no footage: the renders use made-up 16:9 videos.

  .venv\\Scripts\\python.exe memetest.py
"""
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import index
import meme_marked
import meme_short
import safety
import testkit

CHECKS = []
# Every check's own folder is made in this one, which is removed when the suite ends (Gemini #13, Dec 14: 34 checks
# left their tempfile.mkdtemp folders behind in %TEMP%, made-up videos and all)
_TMP = tempfile.TemporaryDirectory(prefix="memetest_", ignore_cleanup_errors=True)


def mkdtemp():
    """A new empty folder for one check, inside the suite's own temporary folder."""
    return tempfile.mkdtemp(dir=_TMP.name)


def check(fn):
    CHECKS.append(fn)
    return fn


def spec(**kw):
    """A gag that keeps every rule: 9 s, motion at 0.5 s, the punchline at 4 s, a reaction to 8 s, a hard cut at 9 s."""
    s = {"recording": "made_up", "from_s": 100.0, "to_s": 109.0, "kind": "gag", "motion_s": 100.5, "punchline_s": 104.0,
         "reaction_end_s": 108.0, "layout": "full", "focus": [0.5, 0.5],
         "captions": ["Didn't know Jason was this strong", "Jason became a gorilla for a sec", "Just another day for Jason"],
         "star": 0, "title": "Jason is way too strong"}
    s.update(kw)
    return s


def talk(**kw):
    """A dialogue Short that keeps every rule: 20 s, the first line at 0.3 s, the payoff at 17 s, the last line to 18.5 s."""
    s = spec(kind="dialogue", to_s=119.5, motion_s=None, punchline_s=117.0, reaction_end_s=118.5,
             heard=[{"from_s": 100.3, "to_s": 102.0, "text": "Hey, move your car."},
                    {"from_s": 116.5, "to_s": 118.5, "text": "Unbelievable."}])
    s.update(kw)
    return s


def rule(n, s):
    return [p for p in meme_short.problems(s) if p.startswith(f"rule {n}:")]


# --- Rule 1: length ---

@check
def a_gag_lasts_7_to_12_s():
    """Rule 1: a physics or sight gag is 7-12 s long; 6.5 s and 12.5 s are refused"""
    ok = not meme_short.problems(spec())
    short = rule(1, spec(to_s=106.5, reaction_end_s=105.5))
    long = rule(1, spec(to_s=112.5, reaction_end_s=111.5))
    seven = rule(1, spec(to_s=107.0, reaction_end_s=106.0))
    return ok and short and long and not seven, (meme_short.problems(spec()), short, long, seven)


@check
def dialogue_runs_15_to_24_s_and_nothing_passes_30():
    """Rule 1: continuous dialogue that builds to one payoff is 15-24 s; 13 s and 25 s are refused, 31 s is over the
    hard cap, and a kind that is neither is refused"""
    ok = not meme_short.problems(talk())
    short = rule(1, talk(to_s=113.0, punchline_s=111.0, reaction_end_s=112.0,
                         heard=[{"from_s": 100.3, "to_s": 112.0, "text": "a"}]))
    long = rule(1, talk(to_s=125.0, punchline_s=123.0, reaction_end_s=124.0))
    over = rule(1, talk(to_s=131.0, punchline_s=129.0, reaction_end_s=130.0))
    odd = rule(1, spec(kind="montage"))
    return (bool(ok and short and long and any("30" in p for p in over) and odd),
            (meme_short.problems(talk()), short, long, over, odd))


# --- Rule 2: the first second ---

@check
def motion_starts_by_1_s_or_the_first_line_by_0_5_s():
    """Rule 2: motion or an impact by 1.0 s, or the first spoken line by 0.5 s; motion at 1.2 s with no early line is
    refused, a line at 0.4 s saves it, a line at 0.7 s doesn't"""
    late = rule(2, spec(motion_s=101.2))
    saved = rule(2, spec(motion_s=101.2, heard=[{"from_s": 100.4, "to_s": 101.0, "text": "Yo"}]))
    not_saved = rule(2, spec(motion_s=101.2, heard=[{"from_s": 100.7, "to_s": 101.0, "text": "Yo"}]))
    nothing = rule(2, spec(motion_s=None))
    talk_late = rule(2, talk(heard=[{"from_s": 100.7, "to_s": 102.0, "text": "Hey"}]))
    return (late and not saved and not_saved and nothing and talk_late and not rule(2, spec()),
            (late, saved, not_saved, nothing, talk_late))


def series(pic_first, snd_first, pic_rest=8.0, snd_rest=-25.0, seconds=10.0, snd_at=0.0):
    """Made-up measurements every 0.1 s: picture change pic_first in the first second and pic_rest after it; sound
    snd_first (dB) from snd_at to 1.0 s, -60 dB before snd_at, and after 1.0 s talk: snd_rest for 0.3 s, then a pause
    15 dB quieter for 0.3 s (Nov 29: a rest at one steady level is a hum, which G#2a no longer counts as a line)."""
    n = round(seconds / meme_short.STEP_S)
    pic = [pic_first if i * meme_short.STEP_S < 1.0 else pic_rest for i in range(n)]
    snd = [-60.0 if i * meme_short.STEP_S < snd_at - 1e-9 else snd_first if i * meme_short.STEP_S < 1.0
           else snd_rest - 15.0 * (int(i * meme_short.STEP_S / 0.3 + 1e-6) % 2) for i in range(n)]
    return pic, snd


@check
def the_measured_first_second_is_compared_with_the_rest_of_the_cut():
    """Rule 2 measured (PR 39's blocker: the old flag compared with the bank's z-scores, whose median is 0 by
    construction, so it never fired): the first second's picture change against the rest's busy level (its 75th
    percentile), and the first 0.5 s of sound against the rest's loud level. A still, quiet start is refused; motion
    in the first second or a sound by 0.5 s passes; a sound that starts at 0.7 s does not save a still picture"""
    v = meme_short.start_verdict
    dead = v(*series(0.5, -40.0))[1]
    moving = v(*series(6.0, -40.0))[1]
    line = v(*series(0.5, -26.0))[1]
    late_line = v(*series(0.5, -26.0, snd_at=0.7))[1]
    return bool(dead and not moving and not line and late_line), (dead, moving, line, late_line)


def made_up_start(folder, still_s):
    """A 640x360 video, 10 s: still grey and silent for still_s, then a white bar that moves and a 440 Hz tone."""
    out = Path(folder) / f"start_{still_s:g}.mp4"
    picture = (f"color=c=black:s=640x360:r=30,geq=lum='if(between(X\\,max(0\\,T-{still_s})*{BAR_PX_S}\\,"
               f"max(0\\,T-{still_s})*{BAR_PX_S}+7)*gte(T\\,{still_s})\\,235\\,71)':cb=128:cr=128")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{picture},format=yuv420p", "-f", "lavfi",
                    "-i", "sine=f=440:sample_rate=48000", "-af", f"volume='if(lt(t\\,{still_s})\\,0\\,1)':eval=frame",
                    "-t", "10", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-c:a", "aac", "-shortest",
                    str(out)], check=True, capture_output=True)
    return out


@check
def a_dead_start_is_measured_on_the_footage_and_refused():
    """Rule 2 measured on a real file: a cut whose first 2 s are still and silent is refused (and a render that measures
    its start stops before it encodes anything); the same cut starting where the bar moves and the tone sounds passes"""
    tmp = mkdtemp()
    src = made_up_start(tmp, 2.0)
    dead = meme_short.measure_start(src, 0.0, 9.0)
    live = meme_short.measure_start(src, 2.0, 7.5)
    s = spec(recording=str(src), from_s=0.0, to_s=9.0, motion_s=0.5, punchline_s=4.0, reaction_end_s=8.0)
    try:
        render(tmp, s, source=src, measure_start=True)
        refused = []
    except meme_short.MemeError as e:
        refused = [str(e)]
    return (dead[1] and not live[1] and refused and "rule 2" in refused[0]
            and not (Path(tmp) / "out" / "short.mp4").exists()), (dead, live, refused)


def made_up_clip(folder, name, still_s, sound):
    """A 640x360 video, 10 s: still grey for still_s (10: all through), then a white bar that moves. sound: "silent", "hum"
    (120 Hz, one steady level all through), "line" (a 440 Hz tone at 0.2-0.9, 3-4 and 6-7 s over a bed 40 dB quieter) or
    "faint" (the same tone about 60 dB down, over silence: it stands out, but nobody hears it)."""
    out = Path(folder) / f"{name}.mp4"
    picture = (f"color=c=black:s=640x360:r=30,geq=lum='if(between(X\\,max(0\\,T-{still_s})*{BAR_PX_S}\\,"
               f"max(0\\,T-{still_s})*{BAR_PX_S}+7)*gte(T\\,{still_s})\\,235\\,71)':cb=128:cr=128")
    audio = {"silent": ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"],
             "hum": ["-f", "lavfi", "-i", "sine=f=120:sample_rate=48000"],
             "line": ["-f", "lavfi", "-i", "sine=f=440:sample_rate=48000", "-af",
                      "volume='if(between(t\\,0.2\\,0.9)+between(t\\,3\\,4)+between(t\\,6\\,7)\\,1\\,0.01)':eval=frame"],
             "faint": ["-f", "lavfi", "-i", "sine=f=440:sample_rate=48000", "-af",
                       "volume='if(between(t\\,0.2\\,0.9)+between(t\\,3\\,4)+between(t\\,6\\,7)\\,0.001\\,0)':eval=frame"]}[sound]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{picture},format=yuv420p", *audio, "-t", "10",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-c:a", "aac", "-shortest", str(out)],
                   check=True, capture_output=True)
    return out


@check
def a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start():
    """G#2a (Nov 29): rule 2 measured compared the first second only with the rest of the cut, so a cut silent all through
    (-90 dB in both), one steady hum (as loud at 0 s as after) or a frozen picture (no change in both) passed. Each is
    refused now, measured on real files, and so is a tone 60 dB down over silence (it rises, but is under the -45 dB floor);
    a quiet start that a line breaks at 0.2 s still passes, and so does a bar that moves from 0 s with the hum under it"""
    tmp = mkdtemp()
    got = {name: meme_short.measure_start(made_up_clip(tmp, name, still, sound), 0.0, 9.0)
           for name, still, sound in (("silent", 1.0, "silent"), ("hum", 1.0, "hum"), ("frozen", 10.0, "silent"),
                                      ("frozen_hum", 10.0, "hum"), ("faint", 1.0, "faint"), ("line", 1.0, "line"),
                                      ("moving_hum", 0.0, "hum"))}
    dead = ("silent", "hum", "frozen", "frozen_hum", "faint")
    return (all(got[k][1] for k in dead) and not got["line"][1] and got["line"][0]["alive_by"] == "sound"
            and not got["moving_hum"][1] and got["moving_hum"][0]["alive_by"] == "picture"), got


@check
def marked_mode_never_writes_a_sound_as_motion():
    """G#2a: plan_cut wrote the sound's time into motion_s when a start was alive by its sound alone, so the spec passed
    rule 2 on motion that isn't there. Such a start is kept only when a line is heard by 0.5 s, and then motion_s is
    empty and the line carries rule 2; with no line it is not a start at all"""
    step = meme_short.STEP_S
    pic, snd = [], []
    for i in range(round(30.0 / step)):
        t = 100.0 + i * step
        pic.append(20.0 if 112.0 <= t < 112.5 else 8.0 if t >= 112.5 else 0.2)
        snd.append(-12.0 if 112.0 <= t < 112.5 else -20.0 if 106.0 <= t < 111.5 else -45.0)
    no_line = meme_marked.plan_cut(112.0, [], pic, snd, 100.0, 130.0)
    line = [{"from_s": 106.2, "to_s": 107.6, "text": "Hold my drink"}]        # a cut ending at 113 s starts at 106 s
    with_line = meme_marked.plan_cut(112.0, line, pic, snd, 100.0, 130.0)
    return ("rule 2" in no_line.get("reason", "") and not with_line.get("reason")
            and with_line["motion_s"] is None and with_line["first_second"]["alive_by"] == "sound"
            and with_line["from_s"] - 1e-6 <= 106.2 <= with_line["from_s"] + meme_short.LINE_BY_S + 1e-6
            and not meme_short.problems(finished(with_line))), (no_line, with_line)


@check
def the_first_frame_change_is_measured_so_a_cut_and_its_stretch_agree():
    """G#2a: start_series gave the first frame no change (0.0), so the same seconds measured as a cut (render) and inside a
    longer stretch (marked mode's plan_cut) disagreed on the first 0.1 s. The first frame's change is from the frame
    before now: on a bar that moves all through, the cut's first value matches the stretch's within 0.1, and a cut from
    the file's very first frame is not 0"""
    tmp = mkdtemp()
    src = made_up_start(tmp, 0.0)
    cut, _ = meme_short.start_series(src, 2.0, 3.0)
    stretch, _ = meme_short.start_series(src, 1.0, 4.0)
    first, _ = meme_short.start_series(src, 0.0, 3.0)
    k = round(1.0 / meme_short.STEP_S)
    return (abs(cut[0] - stretch[k]) < 0.1 and abs(cut[1] - stretch[k + 1]) < 0.1 and first[0] > 0.3
            and len(cut) == len(stretch) - k), (cut[:3], stretch[k:k + 3], first[:2])


@check
@testkit.full
@testkit.needs("gta")
def the_measured_first_second_fires_on_a_real_dead_start_and_passes_samples_1_and_2():
    """Rule 2 measured on the owner's footage: samples 1 (the GPS crash, moving from 0.0 s) and 2 (the bear protest, a
    line at 0.4 s) pass; a cut of the same bear recording at 4:30-4:40, where Jason stands still by the truck for 2.5 s
    (clip.py's loudness and picture change both under the recording's median there), is refused"""
    out = {}
    for name in ("1-the-gps-said-turn-right", "2-free-the-bear"):
        s = json.loads((Path(__file__).parent / "examples" / "meme" / f"{name}.json").read_text(encoding="utf-8"))
        src = Path(r"C:\AI\gta\input") / f"{s['recording']}.webm"
        out[name] = meme_short.measure_start(src, s["from_s"], s["to_s"] - s["from_s"])
    dead_src = Path(r"C:\AI\gta\input\Grand Theft Auto VI_20261121223830.webm")
    out["dead 4:30"] = meme_short.measure_start(dead_src, 270.0, 10.0)
    return bool(not out["1-the-gps-said-turn-right"][1] and not out["2-free-the-bear"][1] and out["dead 4:30"][1]), out


@check
def a_gag_lands_its_punchline_at_2_to_6_s():
    """Rule 2: a gag's punchline lands at 0:02-0:06 (1.5 s and 6.5 s are refused); dialogue is not held to it"""
    early = rule(2, spec(punchline_s=101.5))
    late = rule(2, spec(punchline_s=106.5, reaction_end_s=108.0))
    edge = rule(2, spec(punchline_s=106.0, reaction_end_s=108.0))
    return early and late and not edge and not rule(2, talk()), (early, late, edge)


# --- Rule 3: the caption ---

@check
def a_caption_has_2_to_6_words_or_10_for_a_tried_setup():
    """Rule 3: 2-6 words; up to 10 only for "<Subject> tried <X> and this happens..."; 1, 7 and 11 words are refused;
    "a", "an" and "the" don't count, so the owner's four real examples pass"""
    c = meme_short.caption_problems
    good = ["I'm sorry Lucia", "Bro is a missile now", "Jason tried parking and this happens...",
            "Jason tried to park on a hill and this happens...", "Jason Became a Gorilla for a Sec",
            "Didn't know Jason was this strong", "The slowest robbery in history"]
    bad = ["Wow", "Jason really did not see that car coming", "Jason tried to park his truck on a hill and this happens...",
           "This is a very long caption that is not a setup"]
    got = {t: c(t) for t in good + bad}
    return all(not got[t] for t in good) and all(got[t] for t in bad), got


@check
def a_caption_never_says_watch_the_or_can_you():
    """Rule 3: never "Watch the X" or "Can you X?" (in any case, the swap too)"""
    bad = ["Watch the cop", "watch this guy", "Can you stop him?", "can you believe this"]
    got = {t: meme_short.caption_problems(t) for t in bad}
    swap = meme_short.problems(spec(swap={"text": "Watch the end", "at_s": 104.5}))
    return all(got.values()) and any(p.startswith("rule 3:") for p in swap), (got, swap)


@check
def swears_are_censored_in_captions_and_titles():
    """Rule 3: censor() writes fkng and sht; a caption or title with the plain word, or with asterisks, is refused; what
    censor() writes passes the swear check the rest of the repo uses (safety.PROFANITY)"""
    c = meme_short.censor
    pairs = {"This is fucking crazy": "This is fkng crazy", "Holy shit": "Holy sht", "FUCK this": "FK this",
             "What the fuck bro": "What the fk bro", "Bullshit move": "Bullsht move"}
    got = {k: c(k) for k in pairs}
    clean = all(not safety.profanity(v) for v in got.values())
    refused = [meme_short.caption_problems("This is fucking crazy"), meme_short.caption_problems("Holy f**k bro"),
               meme_short.title_problems("Jason said shit"), meme_short.title_problems("What the f*ck")]
    passes = not meme_short.caption_problems("This is fkng crazy") and not meme_short.title_problems("Holy sht Jason")
    return got == pairs and clean and all(refused) and passes, (got, refused)


@check
def no_emoji_in_v1_so_never_an_empty_box():
    """Rule 3: v1 draws no emoji (no colour-emoji renderer without a new package), so a caption, swap or title with one,
    or with any character outside the plain set, is refused before anything renders"""
    bad = ["Bro is a rocket \U0001F680", "Jason \U0001F602", "sorry \u2764", "too strong \u2714"]
    got = {t: meme_short.caption_problems(t) for t in bad}
    title = meme_short.title_problems("Jason is too strong \U0001F480")
    return all(got.values()) and title and not meme_short.caption_problems("It's not my fault bro"), (got, title)


@check
def three_caption_options_with_one_starred_and_no_names_or_story():
    """Rule 3: exactly 3 options and a star that picks one; every option keeps the caption rules; a trailer name (only
    Jason and Lucia may be named) or a story word is refused"""
    two = rule(3, spec(captions=["I'm sorry Lucia", "Bro is a missile now"]))
    star = rule(3, spec(star=3))
    name = rule(3, spec(captions=["I'm sorry Cal", "Bro is a missile now", "Just another day for Jason"]))
    story = rule(3, spec(captions=["Jason skipped the mission", "Bro is a missile now", "Just another day for Jason"]))
    used = meme_short.caption_of(spec(star=1))
    return two and star and name and story and used == "Jason became a gorilla for a sec", (two, star, name, story, used)


@check
def the_caption_shows_from_0_to_the_last_frame_with_one_swap_after_the_payoff():
    """Rule 3: one caption from 0.00 s to past the last frame, never toggled; one optional swap after the punchline, at the
    same timestamp on both sides; a swap before the payoff, or a list of swaps, is refused"""
    plain = meme_short.caption_events(spec())
    swapped = meme_short.caption_events(spec(swap={"text": "THAT strong", "at_s": 104.6}))
    d = meme_short.timeline(spec())["duration_s"]
    one = len(plain) == 1 and plain[0][0] == 0.0 and plain[0][1] > d
    two = (len(swapped) == 2 and swapped[0][0] == 0.0 and swapped[0][1] == swapped[1][0] == 4.6
           and swapped[1][1] > d and swapped[1][2] == "THAT strong")
    early = rule(3, spec(swap={"text": "THAT strong", "at_s": 103.0}))
    many = rule(3, spec(swap=[{"text": "THAT", "at_s": 104.5}, {"text": "strong", "at_s": 105.0}]))
    ass = meme_short.ass_document(spec(swap={"text": "THAT strong", "at_s": 104.6}))
    same = ass.count("0:00:04.60") == 2
    return one and two and early and many and same, (plain, swapped, early, many)


@check
def the_caption_is_white_bold_sans_with_a_thin_black_outline_and_no_box():
    """Rule 3: the ASS style is a bold sans (Arial Bold), white, a 3-4 px black outline, no shadow and no box
    (BorderStyle 1, not 3), on a 1080x1920 canvas where a pixel is a pixel"""
    ass = meme_short.ass_document(spec())
    style = next(line for line in ass.splitlines() if line.startswith("Style: Meme,"))
    f = style[len("Style: "):].split(",")
    # Name, Font, Size, Primary, Secondary, Outline, Back, Bold, Italic, Underline, Strike, ScaleX, ScaleY, Spacing,
    # Angle, BorderStyle, Outline, Shadow, Alignment, ...
    return (f[1] == "Arial" and f[3] == "&H00FFFFFF" and f[5] == "&H00000000" and f[7] == "-1" and f[15] == "1"
            and 3 <= float(f[16]) <= 4 and float(f[17]) == 0 and "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
            and "ScaledBorderAndShadow: yes" in ass and Path(meme_short.FONT_FILE).name.lower() == "arialbd.ttf"), style


@check
def the_caption_sits_at_14_to_22_percent_or_inside_the_top_bar():
    """Rule 3: full-bleed, the caption's middle is at y 14-22 % of 1920; letterboxed, the whole caption is inside the top
    black bar, three lines too"""
    full = meme_short.caption_box(spec())
    lb = meme_short.caption_box(spec(layout="letterbox",
                                     captions=["Jason tried to park on a hill and this happens...", "Bro is a missile",
                                               "I'm sorry Lucia"]))
    g = meme_short.geometry(spec(layout="letterbox"), 1920, 1080)
    mid = (full[0] + full[1]) / 2
    return 0.14 * 1920 <= mid <= 0.22 * 1920 and 0 < lb[0] and lb[1] < g["picture_y"], (full, lb, g)


# --- Rule 4: layout ---

@check
def the_layout_is_full_bleed_or_letterbox_and_never_blurred():
    """Rule 4: "full" crops 9:16 centred on the subject (kept inside the picture), "letterbox" centres the 16:9 picture
    with black bars; "blur" and anything else are refused"""
    full = meme_short.geometry(spec(focus=[0.7, 0.5]), 1920, 1080)
    edge = meme_short.geometry(spec(focus=[0.99, 0.5]), 1920, 1080)
    lb = meme_short.geometry(spec(layout="letterbox"), 1920, 1080)
    blur = rule(4, spec(layout="blur"))
    no_focus = rule(4, spec(focus=None))
    return (full["crop"] == (608, 1080, 1040, 0) and edge["crop"][2] == 1920 - 608
            and lb["picture"] == (1080, 608) and lb["picture_y"] == 656 and blur and no_focus
            and not rule(4, spec(layout="letterbox"))), (full, edge, lb, blur)


# --- Rule 5: audio ---

@check
def no_ai_voice_and_the_game_sound_at_minus_14():
    """Rule 5: a spec with a voice, a script or narration is refused; the game's sound is brought to -14 LUFS and goes
    through the repo's true-peak limit; the music bed is off unless named"""
    voice = rule(5, spec(voice="am_puck"))
    lines = rule(5, spec(lines=[{"say": "Watch this"}]))
    return (voice and lines and meme_short.TARGET_LUFS == -14.0 and meme_short.TRUE_PEAK_MAX == safety.TRUE_PEAK_MAX
            and meme_short.music_of(spec()) is None and not rule(5, spec())), (voice, lines)


@check
def the_music_bed_ducks_20_db_under_dialogue():
    """Rule 5: an optional "wrong mood" bed from the music folder sits 20 dB under the game while a line is heard and
    rises between lines; a file from anywhere else is refused"""
    heard = [{"from_s": 2.0, "to_s": 4.0, "text": "a"}]
    inside, outside = meme_short.music_gain_db(3.0, heard), meme_short.music_gain_db(7.0, heard)
    ok = rule(5, spec(music="Future - Anno Domini Beats.mp3"))
    away = rule(5, spec(music="C:/Users/someone/song.mp3"))
    return bool(inside == meme_short.MUSIC_DUCK_DB == -20.0 and outside == meme_short.MUSIC_BED_DB and outside > inside
                and not ok and away), (inside, outside, ok, away)


# --- Rule 6: edits ---

@check
def at_most_one_edit_a_punch_in_or_a_replay():
    """Rule 6: no edit by default; a punch-in of 1.20-1.35x for 1-2 s at the punchline, or one replay that jumps back
    0.5-1 s and plays 2-3.5 s at 0.5x; anything else (two edits, whooshes, booms, arrows, freezes, inserts) is refused"""
    good = [None, {"type": "punch", "at_s": 104.0, "for_s": 1.5, "zoom": 1.25},
            {"type": "replay", "back_s": 0.8, "for_s": 2.8}]
    bad = [{"type": "punch", "at_s": 104.0, "for_s": 1.5, "zoom": 1.1},
           {"type": "punch", "at_s": 104.0, "for_s": 1.5, "zoom": 1.4},
           {"type": "punch", "at_s": 104.0, "for_s": 0.5, "zoom": 1.25},
           {"type": "punch", "at_s": 104.0, "for_s": 2.5, "zoom": 1.25},
           {"type": "punch", "at_s": 102.0, "for_s": 1.5, "zoom": 1.25},
           {"type": "replay", "back_s": 0.3, "for_s": 2.8},
           {"type": "replay", "back_s": 0.8, "for_s": 4.0},
           {"type": "replay", "back_s": 0.8, "for_s": 2.8, "speed": 0.25},
           [{"type": "punch", "at_s": 104.0, "for_s": 1.5, "zoom": 1.25}, {"type": "replay", "back_s": 0.8, "for_s": 2.8}],
           {"type": "freeze"}]
    g = {str(e): rule(6, spec(edit=e, to_s=105.0, reaction_end_s=104.0) if e and isinstance(e, dict)
                         and e.get("type") == "replay" else spec(edit=e)) for e in good}
    b = {str(e): rule(6, spec(edit=e)) for e in bad}
    extras = [rule(6, spec(**{k: True})) for k in ("whoosh", "boom", "arrows", "freeze_frame", "meme_insert", "sfx")]
    return not any(g.values()) and all(b.values()) and all(extras), (g, b, extras)


# --- Rule 7: ending ---

@check
def the_short_hard_cuts_0_5_to_1_5_s_after_the_punchline():
    """Rule 7: the last frame is 0.5-1.5 s after the punchline or the last reaction line (0.3 s and 2.0 s are refused);
    with a replay it is measured from the replay's own punchline; an end card or a subscribe pill is refused"""
    ok = not rule(7, spec())
    soon = rule(7, spec(to_s=108.3))
    late = rule(7, spec(to_s=110.0))
    replay_ok = not rule(7, spec(to_s=104.5, reaction_end_s=None, edit={"type": "replay", "back_s": 0.8, "for_s": 2.8}))
    replay_long = rule(7, spec(to_s=104.5, reaction_end_s=None, edit={"type": "replay", "back_s": 0.5, "for_s": 3.5}))
    talk_ok = not rule(7, talk())
    card = rule(7, spec(end_card="Subscribe"))
    pill = rule(7, spec(end_pill="@NeonGetawayYT"))
    return (bool(ok and soon and late and replay_ok and replay_long and talk_ok and card and pill),
            (soon, late, replay_ok, replay_long, card, pill))


# --- Rule 8: title ---

@check
def the_title_is_short_with_no_hashtags():
    """Rule 8: a short title (60 characters at most, 2 words at least), no hashtag, no @handle, swears censored, no emoji"""
    t = meme_short.title_problems
    good = ["Jason is way too strong", "I'm sorry Lucia"]
    bad = ["Jason is way too strong #gta6", "#shorts", "Jason " * 12, "Wow", "Ask @wisebenda", "Holy shit Jason"]
    return all(not t(x) for x in good) and all(t(x) for x in bad), {x: t(x) for x in good + bad}


@check
def every_rule_is_wired_into_problems():
    """problems() runs every rule: one spec that breaks all eight gets a problem for each, and the good specs get none"""
    bad = spec(kind="gag", to_s=125.0, motion_s=102.0, punchline_s=101.0, reaction_end_s=None, layout="blur",
               captions=["Watch the car"], star=0, voice="am_puck", edit={"type": "freeze"}, end_card="x",
               title="#gta6 #shorts")
    got = meme_short.problems(bad)
    return (all(any(p.startswith(f"rule {n}:") for p in got) for n in range(1, 9)) and not meme_short.problems(spec())
            and not meme_short.problems(talk())), got


# --- Finding moments (read-only) ---

@check
def the_finder_skips_used_footage_and_never_use_parts():
    """find_candidates() reads an index and the used footage only: a funny line inside a used span (any status), a
    rejected span, a never_use segment or a never-shown moment is left out; the rest is ranked by kind"""
    idx = {"every": 6.0, "segments": [
        {"start_s": 0.0, "end_s": 60.0, "never_use": False}, {"start_s": 60.0, "end_s": 90.0, "never_use": True},
        {"start_s": 90.0, "end_s": 200.0, "never_use": False}],
        "sheets": [{"t": 12.0, "notable": "Two men fight in an alley; one knocks down the other."},
                   {"t": 30.0, "notable": "Player drives on the highway."},
                   {"t": 66.0, "notable": "Man yells at the player and runs away."},
                   {"t": 102.0, "notable": "Player falls off a ladder and tumbles."},
                   {"t": 138.0, "notable": "Dog chases a pedestrian on the beach."},
                   {"t": 170.0, "notable": "Player argues with a clerk."}]}
    used = {"shorts": [{"name": "x", "status": "rendered", "spans": [["rec", 100.0, 110.0]]}],
            "rejected": [{"id": "y", "spans": [["rec", 165.0, 180.0]]}]}
    never = [{"video": "rec", "start_s": 135.0, "end_s": 150.0, "why": ["a body"]}]
    got = meme_short.find_candidates({"rec": idx}, used, never)
    at = sorted(round(c["at_s"]) for c in got)
    return at == [12] and got[0]["kind"] == "fight", got


# --- Real renders (tiny, made-up footage) ---

BAR_PX_S = 50                   # the "bar" video's white bar moves this many source pixels a second


def made_up(folder, seconds=12.0, box=False, bar=False):
    """A 640x360 30 fps video with a 440 Hz tone. box: a white 80 px square in the middle on grey (for the punch-in);
    bar: a white 8 px bar on grey whose left edge is at BAR_PX_S x the time, so a frame says which second of the source it
    shows; else a dark picture that gets lighter with time and is never white (under the caption)."""
    out = Path(folder) / ("box.mp4" if box else "bar.mp4" if bar else "ramp.mp4")
    picture = ("color=c=0x404040:s=640x360:r=30,drawbox=x=280:y=140:w=80:h=80:color=white:t=fill" if box else
               f"color=c=black:s=640x360:r=30,geq=lum='if(between(X\\,T*{BAR_PX_S}\\,T*{BAR_PX_S}+7)\\,235\\,71)'"
               ":cb=128:cr=128" if bar else
               "color=c=black:s=640x360:r=30,geq=lum='clip(16+T*15\\,0\\,235)':cb=128:cr=128")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{picture},format=yuv420p", "-f", "lavfi",
                    "-i", "sine=f=440:sample_rate=48000", "-t", f"{seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-crf", "10", "-c:a", "aac", "-shortest", str(out)], check=True, capture_output=True)
    return out


def gray(video, t, w=1080, h=1920):
    """The gray pixels of the frame on screen at t (picked by its number: a seek by time can land a frame off)."""
    n = int(round(t * 30))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{n})", "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return raw[:w * h]


def rows_with(raw, test, w=1080, x0=0, x1=1080, y0=0, y1=1920, need=6):
    return [y for y in range(y0, y1) if sum(1 for x in range(x0, x1, 2) if test(raw[y * w + x])) >= need]


def render(folder, s, **kw):
    return meme_short.render(s, Path(folder) / "out", source=kw.pop("source"), checks="none", log=lambda *a: None, **kw)


_shared = {}


def full_render():
    """One full-bleed render with a swap, shared by the checks that look at it."""
    if "full" not in _shared:
        tmp = mkdtemp()
        src = made_up(tmp)
        s = spec(recording=str(src), from_s=1.0, to_s=10.0, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0,
                 swap={"text": "THAT strong", "at_s": 5.5})
        _shared["full"] = (render(tmp, s, source=src), s)
    return _shared["full"]


@check
def a_full_bleed_render_has_its_caption_on_the_first_and_last_frames():
    """A real render: 9.0 s long; white caption pixels on the first frame, the last frame and both sides of the swap, all
    with their middle at y 14-22 % of 1920; the caption changes at the swap and not before"""
    log, s = full_render()
    v = Path(log["short"])
    d = log["measured"]["duration_s"]
    boxes = {}
    for name, t in (("first", 0.0), ("before_swap", 4.4), ("after_swap", 4.6), ("last", d - 1 / 30)):
        ys = rows_with(gray(v, t), lambda p: p >= 235, y0=0, y1=900)
        boxes[name] = (min(ys), max(ys)) if ys else None
    mids = [(a + b) / 2 for a, b in filter(None, boxes.values())]
    return (abs(d - 9.0) <= 1 / 30 + 1e-6 and all(boxes.values()) and all(0.14 * 1920 <= m <= 0.22 * 1920 for m in mids)
            and boxes["first"] == boxes["before_swap"] and boxes["after_swap"] == boxes["last"]
            and boxes["before_swap"] != boxes["after_swap"], (d, boxes))


@check
def a_render_is_at_minus_14_lufs_under_the_true_peak_limit():
    """A real render's sound is -14 LUFS (within 1 LU) with its true peak under -1 dBTP, measured on short.mp4"""
    log, _ = full_render()
    m = log["measured"]
    return abs(m["lufs"] - (-14.0)) <= 1.0 and m["true_peak_db"] < safety.TRUE_PEAK_MAX, m


@check
def a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4():
    """G#2b (Nov 29): render muxed straight to short.mp4 and only then measured its caption, loudness, true peak and length,
    so a file that failed one sat in the folder as if finished. It is muxed in the work folder and becomes short.mp4 only
    when every check passes: a caption out of place, the wrong loudness or the wrong length leave no short.mp4 (and no
    meme.json); a render that passes them all still gets one, measured, with its true peak under the limit"""
    tmp = Path(mkdtemp())
    src = made_up(tmp, seconds=12.0)
    s = spec(recording=str(src), from_s=1.0, to_s=10.0, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0)
    real = meme_short.measure
    broken = {"caption": {"caption": {"boxes": {}, "ok": False}}, "loudness": {"lufs": -30.0}, "length": {"duration_s": 0.5}}
    left = {}
    for name, wrong in broken.items():
        meme_short.measure = lambda *a, _w=wrong, **k: dict(real(*a, **k), **_w)
        try:
            render(tmp / name, s, source=src)
            raised = False
        except meme_short.MemeError:
            raised = True
        finally:
            meme_short.measure = real
        out = tmp / name / "out"
        left[name] = (raised, (out / "short.mp4").exists(), (out / meme_short.LOG_NAME).exists())
    good = render(tmp / "good", s, source=src)
    made = Path(good["short"])
    return (all(raised and not mp4 and not log for raised, mp4, log in left.values())
            and made == tmp / "good" / "out" / "short.mp4" and made.is_file()
            and good["measured"]["true_peak_db"] < safety.TRUE_PEAK_MAX), (left, good["short"])


@check
def r2_9_meme_json_is_written_whole_or_not_at_all():
    """R2#9 (Gemini's second review, Nov 30): render() wrote meme.json in place, after short.mp4; bank.py posted reads its
    spec to lock the footage, so a write that broke off (a full disk, Ctrl+C) left half a file. It is now written whole
    beside it and swapped in (index.write_text): a real render whose meme.json write breaks half way stops with the error
    and leaves the last whole meme.json"""
    tmp = Path(mkdtemp())
    src = made_up(tmp, seconds=12.0)
    s = spec(recording=str(src), from_s=1.0, to_s=10.0, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0)
    out = tmp / "out"
    out.mkdir()
    (out / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", "spec": {"title": "the last whole one"}}),
                                           encoding="utf-8")
    with testkit.half_written(meme_short.LOG_NAME) as written:
        try:
            render(tmp, s, source=src)
            broke = "no error"
        except OSError as e:
            broke = str(e)
    try:
        kept = json.loads((out / meme_short.LOG_NAME).read_text(encoding="utf-8"))
    except ValueError as e:
        kept = f"half a file: {e}"
    return (broke == "the disk is full" and len(written) == 1
            and kept == {"mode": "meme", "spec": {"title": "the last whole one"}}), (broke, written, kept)


@check
def a_letterbox_render_keeps_black_bars_and_the_caption_in_the_top_bar():
    """A real letterbox render: the picture fills rows 656-1263; above and below it is black but for the caption, which is
    wholly inside the top bar on the first and last frames"""
    tmp = mkdtemp()
    src = made_up(tmp, box=True)
    s = spec(recording=str(src), from_s=1.0, to_s=10.0, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0,
             layout="letterbox")
    log = render(tmp, s, source=src)
    v, d = Path(log["short"]), log["measured"]["duration_s"]
    out, good = {}, True
    for name, t in (("first", 0.0), ("last", d - 1 / 30)):
        raw = gray(v, t)
        cap = rows_with(raw, lambda p: p >= 235, y0=0, y1=656)               # the caption, in the top bar
        picture = rows_with(raw, lambda p: 40 <= p <= 90, y0=0, y1=1920, need=200)
        below = max(raw[y * 1080 + x] for y in range(1270, 1920, 7) for x in range(0, 1080, 7))
        above = max((raw[y * 1080 + x] for y in list(range(0, max(0, min(cap or [0]) - 12), 5))
                     + list(range(max(cap or [0]) + 12, 650, 5)) for x in range(0, 1080, 7)), default=0)
        out[name] = {"caption": (min(cap), max(cap)) if cap else None, "picture": (min(picture), max(picture)),
                     "top_bar_max": above, "bottom_bar_max": below}
        good &= bool(cap) and 0 < min(cap) and max(cap) < 656 and abs(min(picture) - 656) <= 2
        good &= abs(max(picture) - 1263) <= 2 and above <= 24 and below <= 24
    return good, out


@check
def a_punch_in_zooms_toward_the_subject_by_its_factor():
    """A real punch-in of 1.25x at the punchline: the white square is 1.25 times as wide (within 3 %) during it as before
    it, and the render keeps its length"""
    tmp = mkdtemp()
    src = made_up(tmp, box=True)
    s = spec(recording=str(src), from_s=1.0, to_s=10.0, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0,
             edit={"type": "punch", "at_s": 5.0, "for_s": 1.5, "zoom": 1.25})
    log = render(tmp, s, source=src)
    v = Path(log["short"])

    def width(t):
        raw = gray(v, t)
        y = 960                               # far under the caption, through the square's middle
        xs = [x for x in range(1080) if raw[y * 1080 + x] >= 235]
        return max(xs) - min(xs) + 1 if xs else 0
    before, during, after = width(2.0), width(4.6), width(6.0)
    ratio = during / before if before else 0
    return (abs(ratio - 1.25) <= 0.03 * 1.25 and abs(after - before) <= 4
            and abs(log["measured"]["duration_s"] - 9.0) <= 1 / 30 + 1e-6), (before, during, after, ratio)


@check
def a_replay_jumps_back_and_plays_at_half_speed():
    """A real replay: after the main part it shows the source from 0.8 s before the punchline at 0.5x for 2.8 s (a
    moving bar says which second of the source each frame shows, to about a frame), and the Short is that much longer"""
    tmp = mkdtemp()
    src = made_up(tmp, bar=True)
    s = spec(recording=str(src), from_s=1.0, to_s=5.5, motion_s=1.2, punchline_s=5.0, reaction_end_s=None,
             layout="letterbox", edit={"type": "replay", "back_s": 0.8, "for_s": 2.8})
    log = render(tmp, s, source=src)
    v = Path(log["short"])

    def source_second(t):
        raw = gray(v, t)
        xs = [x for x in range(1080) if raw[960 * 1080 + x] >= 235]    # the bar, through the picture's middle
        return min(xs) / (1080 / 640) / BAR_PX_S if xs else None
    main, r0, r1 = source_second(2.0), source_second(4.6), source_second(6.6)
    # 2.0 s in is source 3.0 s; the replay starts at 4.5 s on source 4.2 s and runs at half speed: 3 frames in it is
    # source frame 1 (4.233 s), 63 frames in source frame 31 (5.233 s)
    near = (lambda got, want: got is not None and abs(got - want) <= 1.5 / 30)
    return (near(main, 3.0) and near(r0, 4.2 + 1 / 30) and near(r1, 4.2 + 31 / 30)
            and abs(log["measured"]["duration_s"] - 7.3) <= 1 / 30 + 1e-6), (main, r0, r1, log["measured"])


@check
def a_length_that_is_not_whole_frames_keeps_every_frame():
    """A cut whose length rounds UP to whole frames (9.16 s = 274.8 frames -> 275) keeps all 275: the sound is cut to the
    same whole frames as the picture, so the final mux's -shortest never ends on the sound first and drops the last
    frames the B-frames hold back (marked mode's first unindexed run lost 4 of 335 and failed rule 1)"""
    tmp = mkdtemp()
    src = made_up(tmp)
    s = spec(recording=str(src), from_s=1.0, to_s=10.16, motion_s=1.2, punchline_s=5.0, reaction_end_s=9.0)
    try:
        log = render(tmp, s, source=src)
    except meme_short.MemeError as e:
        return False, str(e)
    frames = int(meme_short.ex.stream_of(meme_short.ex.probe(log["short"]), "video").get("nb_frames") or 0)
    return frames == 275, (frames, log["measured"])


@check
def meme_mode_writes_its_own_log_and_nothing_launch_reads():
    """The render writes short.mp4, captions.txt (3 options, the starred one marked), title.txt and meme.json, and no
    render.json (launch.py reads every render.json under the shorts folder)"""
    log, s = full_render()
    folder = Path(log["short"]).parent
    caps = (folder / "captions.txt").read_text(encoding="utf-8").splitlines()
    starred = [c for c in caps if c.startswith("*")]
    data = json.loads((folder / "meme.json").read_text(encoding="utf-8"))
    return ((folder / "short.mp4").is_file() and (folder / "title.txt").read_text(encoding="utf-8").strip() == s["title"]
            and len([c for c in caps if c.strip()]) == 3 and len(starred) == 1 and s["captions"][0] in starred[0]
            and not (folder / "render.json").exists() and data["spec"]["title"] == s["title"]), caps


# --- Marked mode (Nov 28): the owner marks the moments, the pipeline only edits ---

def rec_of(name, duration):
    start, end = meme_marked.span_of(name, duration)
    return {"name": name, "path": f"C:/made_up/{name}", "duration": duration, "start": start, "end": end}


@check
def a_recording_ends_at_its_file_name_time():
    """A PS5 file name's time is when the recording ENDED (it was saved), in IST: start = that time less its length.
    Measured on the owner's files (Nov 28): read as the start, three back-to-back pairs would overlap by 450-600 s and
    their frames differ; read as the end, every gap is positive. Here: the three pairs keep a gap of 0 s or more"""
    start, end = meme_marked.span_of("Grand Theft Auto VI_20261119014828.webm", 978.6)
    pairs = [("Grand Theft Auto VI_20261119014828", 978.6, "Grand Theft Auto VI_20261119015444", 304.6),
             ("Grand Theft Auto VI_20261119022442", 1031.5, "Grand Theft Auto VI_20261119023422", 537.8),
             ("Grand Theft Auto VI_20261119035639", 1140.7, "Grand Theft Auto VI_20261119040546", 450.6)]
    gaps = [(meme_marked.span_of(b, db)[0] - meme_marked.span_of(a, da)[1]).total_seconds() for a, da, b, db in pairs]
    return (end == datetime(2026, 11, 19, 1, 48, 28) and start == end - timedelta(seconds=978.6)
            and meme_marked.stamp_of("test1.webm") is None and all(g >= 0 for g in gaps)), (start, end, gaps)


@check
def marks_txt_lines_are_read_with_their_date_and_precision():
    """marks.txt: one moment a line, "<clock time> <a few words>"; HH:MM or HH:MM:SS, "pm"/"am" allowed; a line with
    only a date (2026-11-28) dates the lines under it; # and blank lines are skipped; a line it can't read is kept to
    be listed, never dropped; the same line twice is two moments (the second keyed "#2")"""
    text = ("# my marks\n2026-11-28\n11:47 bear attacks protesters\n11:47:30 car flips\n\n7:05 pm truck jump\n"
            "hello there\n11:47 bear attacks protesters\n")
    marks, bad = meme_marked.parse_marks(text)
    m0, m1, m2, m3 = (marks + [None] * 4)[:4]
    return (len(marks) == 4 and m0["date"] == date(2026, 11, 28) and (m0["h"], m0["m"], m0["s"]) == (11, 47, 0)
            and m0["precision"] == "minute" and m0["words"] == "bear attacks protesters"
            and m1["precision"] == "second" and m1["s"] == 30 and (m2["h"], m2["m"], m2["twelve"]) == (19, 5, False)
            and m0["twelve"] and m3["key"] == m0["key"] + " #2" and m0["key"] != m3["key"]
            and [t for _, t in bad] == ["hello there"]), (marks, bad)


@check
def an_undated_mark_is_the_latest_such_time_before_marks_txt_was_saved():
    """A mark with no date line above it is the latest moment with that clock time at or before marks.txt was last
    saved (23:58 saved at 00:10 is the day before); a time before 12:00 with no am/pm can also be the afternoon, so
    both are kept (24-hour reading first); a dated mark is that day's. Nov 30 (G#6): "4:35" written under "16:35:20" of
    the same date line is that afternoon's 16:35 or the NEXT day's 04:35 (the night after, past midnight), never the
    morning before the line above it; this check wanted 2026-11-21 04:35, the bug"""
    c = meme_marked.candidates
    marks, _ = meme_marked.parse_marks("23:58 crash\n11:47 bear\n2026-11-21\n16:35:20 gps\n4:35 x\n")
    saved = datetime(2026, 11, 29, 0, 10)
    got = [c(m, saved) for m in marks]
    want = [[datetime(2026, 11, 28, 23, 58)], [datetime(2026, 11, 28, 11, 47), datetime(2026, 11, 28, 23, 47)],
            [datetime(2026, 11, 21, 16, 35, 20)], [datetime(2026, 11, 22, 4, 35), datetime(2026, 11, 21, 16, 35)]]
    return got == want, got


@check
def a_mark_is_placed_in_the_recording_that_covers_it_with_its_window():
    """The recording whose span covers the mark, and the window 20 s before to 5 s after it (a mark to the second);
    a mark to the minute covers its minute (20 s before :00 to 5 s after :59); the window is cut to the recording; a
    time no recording covers gives the reason (and the nearest recording), never nothing; the afternoon reading is used
    only when the morning one is not covered, and the pick says so"""
    recs = [rec_of("Grand Theft Auto VI_20261121164843.webm", 1753.8),
            rec_of("Grand Theft Auto VI_20261121223830.webm", 371.8)]
    sec = meme_marked.place([datetime(2026, 11, 21, 16, 35, 20)], recs, "second")
    minute = meme_marked.place([datetime(2026, 11, 21, 16, 35)], recs, "minute")
    edge = meme_marked.place([datetime(2026, 11, 21, 22, 38, 28)], recs, "second")
    none = meme_marked.place([datetime(2026, 11, 21, 20, 0)], recs, "minute")
    pm = meme_marked.place([datetime(2026, 11, 21, 4, 35), datetime(2026, 11, 21, 16, 35)], recs, "minute")
    near = (lambda got, want: got is not None and all(abs(x - y) < 0.01 for x, y in zip(got, want)))
    return (sec.get("recording", {}).get("name", "").endswith("164843.webm") and near(sec.get("window"), (930.8, 955.8))
            and near(minute.get("window"), (910.8, 994.8)) and near(edge.get("window"), (349.8, 371.8))
            and "no recording covers" in none.get("reason", "") and "223830" in none.get("reason", "")
            and near(pm.get("window"), (910.8, 994.8)) and "afternoon" in pm.get("note", "")), (sec, minute, edge, none, pm)


@check
def a_saved_clip_is_searched_in_its_last_25_s():
    """A PS5 "Save recent gameplay" clip ends just after the moment: the punch is looked for in its last 25 s (all of
    it when shorter)"""
    return meme_marked.clip_window(60.0) == (35.0, 60.0) and meme_marked.clip_window(12.0) == (0.0, 12.0), (
        meme_marked.clip_window(60.0), meme_marked.clip_window(12.0))


@check
def the_done_record_keeps_rendered_moments_and_retries_the_rest():
    """The record of what is done: a rendered moment is never made again; a failed or waiting one is tried again on the
    next run; a mark's clock times are worked out once, when it is first seen, and kept (saving marks.txt again
    tomorrow doesn't move it); a record that can't be read stops the run (never read as empty)"""
    tmp = Path(mkdtemp())
    path = tmp / "marked_record.json"
    rec = meme_marked.read_record(path)
    meme_marked.set_entry(rec, "k1", status="rendered", folder="x")
    meme_marked.set_entry(rec, "k2", status="failed", reason="rule 2")
    meme_marked.set_entry(rec, "k3", status="waiting", reason="no recording covers it")
    todo = meme_marked.todo(["k1", "k2", "k3", "k4"], rec)
    meme_marked.write_record(path, rec)
    back = meme_marked.read_record(path)
    mark = meme_marked.parse_marks("23:58 crash\n")[0][0]
    first = meme_marked.times_for(mark, datetime(2026, 11, 29, 0, 10), back)
    later = meme_marked.times_for(mark, datetime(2026, 11, 30, 9, 0), back)
    (tmp / "bad.json").write_text("{not json", encoding="utf-8")
    try:
        meme_marked.read_record(tmp / "bad.json")
        damaged = False
    except index.StateError:
        damaged = True
    return (todo == ["k2", "k3", "k4"] and meme_marked.entry(back, "k1")["status"] == "rendered"
            and first == later == [datetime(2026, 11, 28, 23, 58)] and damaged), (todo, first, later)


def spike_series(seconds=30.0, at=12.0, base_pic=2.0, base_snd=-30.0, before=None):
    """Made-up measurements from 0 s: a spike of picture change and sound for 0.5 s at `at`; `before`: (pic, snd) for
    everything before the spike instead of the base (a still, quiet lead-in)."""
    n = round(seconds / meme_short.STEP_S)
    pic, snd = [], []
    for i in range(n):
        t = i * meme_short.STEP_S
        if at - 1e-9 <= t < at + 0.5:
            pic.append(20.0), snd.append(-12.0)
        elif before is not None and t < at:
            pic.append(before[0]), snd.append(before[1])
        else:
            pic.append(base_pic), snd.append(base_snd)
    return pic, snd


@check
def the_punch_is_the_biggest_sound_and_motion_spike_in_the_window():
    """The punch is where sound and picture jump most inside the window (a bigger spike outside it is not taken),
    at the jump's start"""
    pic, snd = spike_series(seconds=40.0, at=12.0)
    for i in range(round(30.0 / meme_short.STEP_S), round(31.0 / meme_short.STEP_S)):
        pic[i], snd[i] = 40.0, -5.0                  # a bigger spike at 30 s, outside the window
    p = meme_marked.find_punch(pic, snd, 100.0, (105.0, 120.0))
    return abs(p["at_s"] - 112.0) <= 0.15, p


def finished(plan, **kw):
    s = {"recording": "made_up", "kind": "gag", "layout": "letterbox", "focus": [0.5, 0.5],
         "captions": ["Bro trusted the GPS", "Nobody saw that coming", "Just another day for Jason"], "star": 0,
         "title": "Bro trusted the GPS"}
    s.update({k: plan[k] for k in ("from_s", "to_s", "punchline_s", "reaction_end_s", "motion_s", "heard")})
    s.update(kw)
    return s


@check
def the_cut_keeps_the_meme_rules_and_ends_after_the_reaction():
    """The cut around a punch: a 7-12 s gag, the punch at 0:02-0:06, a hard cut 0.5-1.5 s after the last line heard
    around it, a first second that passes rule 2 measured; a reaction line too long to fit is left out; a cut that can
    only start still and quiet is not made, and says why"""
    pic, snd = spike_series(seconds=30.0, at=12.0)
    line = [{"from_s": 112.5, "to_s": 115.0, "text": "What the hell, man"}]
    plan = meme_marked.plan_cut(112.0, line, pic, snd, 100.0, 130.0)
    ok = (not plan.get("reason") and not meme_short.problems(finished(plan))
          and 2.0 <= plan["punchline_s"] - plan["from_s"] <= 6.0 and 0.5 <= plan["to_s"] - 115.0 <= 1.5)
    long_line = meme_marked.plan_cut(112.0, [{"from_s": 112.5, "to_s": 124.0, "text": "a long rant"}], pic, snd, 100.0,
                                     130.0)
    long_ok = (not long_line.get("reason") and not meme_short.problems(finished(long_line))
               and long_line["to_s"] <= 112.0 + 1.5 + 1e-6)
    dead_pic, dead_snd = spike_series(seconds=30.0, at=12.0, base_pic=8.0, base_snd=-20.0, before=(0.2, -50.0))
    dead = meme_marked.plan_cut(112.0, [], dead_pic, dead_snd, 100.0, 130.0)
    return ok and long_ok and "rule 2" in dead.get("reason", ""), (plan, long_line, dead)


@check
def the_reaction_runs_on_through_lines_that_follow_and_the_cut_misses_the_next_line():
    """Lines that follow each other within 1.5 s are one reaction (the GPS crash's "My f-ing ride, bruh!" came 0.9 s after
    "The f-, man?" and was cut off 0.1 s in): the cut comes after the last of them that fits; the hard cut never lands
    inside the next line when 0.5-1.5 s leaves room before it"""
    pic, snd = spike_series(seconds=30.0, at=12.0)
    chain = [{"from_s": 112.4, "to_s": 113.0, "text": "Oh no!"}, {"from_s": 113.5, "to_s": 116.0, "text": "What the hell?"},
             {"from_s": 116.9, "to_s": 119.0, "text": "My ride!"}, {"from_s": 121.5, "to_s": 123.0, "text": "unrelated"}]
    a = meme_marked.plan_cut(112.0, chain, pic, snd, 100.0, 130.0)
    close = [{"from_s": 112.5, "to_s": 115.0, "text": "What the hell?"},
             {"from_s": 115.7, "to_s": 124.5, "text": "a long rant that can't fit"}]
    b = meme_marked.plan_cut(112.0, close, pic, snd, 100.0, 130.0)
    return (a.get("reaction_end_s") == 119.0 and 119.5 <= a.get("to_s", 0) <= 120.5 and not meme_short.problems(finished(a))
            and b.get("reaction_end_s") == 115.0 and 115.5 - 1e-6 <= b.get("to_s", 0) <= 115.65
            and not meme_short.problems(finished(b))), (a, b)


@check
def captions_come_from_what_is_seen_and_never_from_swears():
    """The model's captions are kept only when they keep rule 3 and carry no swear word (written censored or not);
    the first kept one is starred; when fewer than 3 are left the rest are filled in and the pick says so; a title with
    a hashtag is replaced by the starred caption"""
    answer = {"seen": "A truck hits Jason on the road", "captions": [
        "Bro got fucking destroyed", "Watch the truck", "Jason vs the truck", "Delivery came early", "Jason vs the truck",
        "This is sht"], "title": "Jason got hit by a truck #gta6"}
    caps, star, title, notes = meme_marked.pick_captions(answer)
    clean = all(not meme_short.caption_problems(c) and meme_short.censor(c) == c and not re.search(r"(?i)\bsht\b", c)
                for c in caps)
    return (len(caps) == 3 and caps[:2] == ["Jason vs the truck", "Delivery came early"] and star == 0
            and title == "Jason vs the truck" and clean and any("filled" in n for n in notes)), (caps, star, title, notes)


class Stand:
    """Stand-ins for marked mode's tools: no ffmpeg, Whisper, Ollama or render. Each made-up video has a spike at
    spike_at[name] seconds."""

    def __init__(self, durations, spike_at):
        self.durations, self.spike_at, self.renders = durations, spike_at, []

    def probe(self, path):
        return self.durations[Path(path).name]

    def series(self, name):
        return spike_series(seconds=self.durations[name], at=self.spike_at[name])

    def measure(self, path, a, seconds):
        pic, snd = self.series(Path(path).name)
        i0, i1 = round(a / meme_short.STEP_S), round((a + seconds) / meme_short.STEP_S)
        return pic[i0:i1], snd[i0:i1]

    def hear(self, path, a, b):
        return []

    def caption(self, path, punch, lines, work):
        return {"seen": "A car flips over", "captions": ["Bro forgot how cars work", "Gravity said no",
                                                         "Just another day for Jason"], "title": "Bro forgot how cars work"}

    def index_of(self, path):
        return None

    def render(self, spec, folder, source, idx):
        self.renders.append((Path(source).name, spec["from_s"], spec["to_s"]))
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / "short.mp4").write_bytes(b"made up")
        return {"short": str(Path(folder) / "short.mp4"), "flags": [], "measured": {"duration_s": spec["to_s"] -
                                                                                  spec["from_s"]}}

    def unload(self):
        pass


@check
def a_marked_run_makes_each_moment_once_and_lists_every_one_it_could_not():
    """One run: a saved clip and a mark in a copied recording are cut and rendered; a mark no recording covers, a line
    it can't read and a mark on the same moment as the clip are listed in picks.md with the reason; a second run renders
    nothing again and picks.md still lists everything"""
    tmp = Path(mkdtemp())
    paths = meme_marked.Paths(marks=tmp / "marks.txt", clips=tmp / "marked", record=tmp / "marked" / "record.json",
                              input=tmp / "input", out=tmp / "shorts")
    paths.clips.mkdir()
    paths.input.mkdir()
    clip_name, rec_name = "Grand Theft Auto VI_20261128120000.webm", "Grand Theft Auto VI_20261128115500.webm"
    (paths.clips / clip_name).write_bytes(b"x")                 # 11:59:00-12:00:00, the moment at 50 s (11:59:50)
    (paths.input / rec_name).write_bytes(b"x")                  # 11:45:00-11:55:00, the moment at 310 s (11:50:10)
    paths.marks.write_text("2026-11-28\n11:50:05 car flips\n13:00 nothing here\nnonsense line\n11:59:52 same as clip\n",
                           encoding="utf-8")
    tools = Stand({clip_name: 60.0, rec_name: 600.0}, {clip_name: 50.0, rec_name: 310.0})
    now = datetime(2026, 11, 28, 14, 0)
    first = meme_marked.run(paths, now, tools, log=lambda *a: None)
    renders_first = list(tools.renders)
    second = meme_marked.run(paths, now, tools, log=lambda *a: None)
    page = (paths.out / "marked-2026-11-28" / "picks.md").read_text(encoding="utf-8")
    rec = meme_marked.read_record(paths.record)
    rendered = [e for e in rec["items"] if e["status"] == "rendered"]
    return (len(renders_first) == 2 and tools.renders == renders_first and len(rendered) == 2
            and {r[0] for r in renders_first} == {clip_name, rec_name}
            and abs(renders_first[0][1] - (50.0 - 3.0)) <= 3.1 and "no recording covers" in page
            and "nonsense line" in page and "same moment" in page and page.count("short.mp4") >= 2
            and first["rendered"] == 2 and second["rendered"] == 0), (first, second, renders_first, page[:1500])


class FailOnce(Stand):
    """Stand-ins whose first render writes a short.mp4 and then fails a check (as a real render can, after the mux)."""

    def render(self, spec, folder, source, idx):
        if not self.renders:
            self.renders.append(None)
            Path(folder).mkdir(parents=True, exist_ok=True)
            (Path(folder) / "short.mp4").write_bytes(b"bad")
            raise meme_short.MemeError("rule 1: the file is 9.033 s; the spec says 9.16 s")
        return super().render(spec, folder, source, idx)


@check
def a_failed_moment_is_tried_again_in_its_own_folder_and_its_bad_file_renamed():
    """A render that fails after writing short.mp4 leaves it renamed short.FAILED.mp4 (never uploaded by mistake); the
    next run tries the moment again in the same folder, not a new numbered one"""
    tmp = Path(mkdtemp())
    paths = meme_marked.Paths(marks=tmp / "marks.txt", clips=tmp / "marked", record=tmp / "marked" / "record.json",
                              input=tmp / "input", out=tmp / "shorts")
    paths.clips.mkdir()
    name = "Grand Theft Auto VI_20261128120000.webm"
    (paths.clips / name).write_bytes(b"x")
    tools = FailOnce({name: 60.0}, {name: 50.0})
    now = datetime(2026, 11, 28, 14, 0)
    first = meme_marked.run(paths, now, tools, log=lambda *a: None)
    day = paths.out / "marked-2026-11-28"
    after_first = sorted(p.name for p in day.iterdir() if p.is_dir())
    failed_file = [p.name for p in (day / after_first[0]).iterdir()] if after_first else []
    second = meme_marked.run(paths, now, tools, log=lambda *a: None)
    after_second = sorted(p.name for p in day.iterdir() if p.is_dir())
    return (first["failed"] == 1 and second["rendered"] == 1 and after_first == after_second and len(after_first) == 1
            and "short.FAILED.mp4" in failed_file and "short.mp4" not in failed_file), (first, second, after_first,
                                                                                       after_second, failed_file)


# --- Marked mode, Nov 30: Gemini's review of Nov 29, G#6 (dates), G#7 (am / pm), G#8 (failed clips) ---

def marked_paths(tmp):
    paths = meme_marked.Paths(marks=tmp / "marks.txt", clips=tmp / "marked", record=tmp / "marked" / "record.json",
                              input=tmp / "input", out=tmp / "shorts")
    paths.clips.mkdir(parents=True, exist_ok=True)
    paths.input.mkdir(parents=True, exist_ok=True)
    return paths


def write_marks(paths, text, saved):
    """marks.txt holding text, last saved at `saved` (its file time, which marked mode reads)."""
    paths.marks.write_text(text, encoding="utf-8")
    os.utime(paths.marks, (saved.timestamp(), saved.timestamp()))


def gta(stamp):
    return f"Grand Theft Auto VI_{stamp}.webm"


def quiet_run(paths, now, tools):
    return meme_marked.run(paths, now, tools, log=lambda *a: None)


def status_of(paths, key):
    return (meme_marked.entry(meme_marked.read_record(paths.record), key) or {}).get("status")


def picks_page(paths, day="2026-11-30"):
    page = paths.out / f"marked-{day}" / "picks.md"
    return page.read_text(encoding="utf-8") if page.is_file() else ""


NIGHT_BEFORE = gta("20261129010000")       # 2026-11-29 00:00-01:00: the night before
TONIGHT = gta("20261130010000")            # 2026-11-29 23:00 to 2026-11-30 01:00


@check
def g6_a_mark_after_midnight_under_the_evening_date_line_is_never_cut_from_the_night_before():
    """G#6 (Nov 30): playing 11 PM-2 AM under the evening's date line (2026-11-29), "00:40" is 00:40 on the 30th. It was
    read as the 29th, so with the night before copied too, that mark was cut from the wrong night, silently. After a
    later line of that evening (23:30) it is the next day; as the first line under the date line it can be either, so
    with both nights copied it is listed for the owner ("unsure"), and with only the night before copied it waits
    (tonight's recording may not be copied yet). Undated lines (the latest such time before marks.txt was saved) were
    right and stay right"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    durations, spikes = {NIGHT_BEFORE: 3600.0, TONIGHT: 7200.0}, {NIGHT_BEFORE: 2410.0, TONIGHT: 6010.0}  # 00:40:10
    got = {}
    for case, text, files in (("rolled", "2026-11-29\n23:30:10 jump\n00:40:10 bridge crash\n", (NIGHT_BEFORE, TONIGHT)),
                              ("first", "2026-11-29\n00:40:10 bridge crash\n", (NIGHT_BEFORE, TONIGHT)),
                              ("not_copied", "2026-11-29\n00:40:10 bridge crash\n", (NIGHT_BEFORE,)),
                              ("undated", "23:30:10 jump\n00:40:10 bridge crash\n", (NIGHT_BEFORE, TONIGHT))):
        paths = marked_paths(tmp / case)
        for f in files:
            (paths.input / f).write_bytes(b"x")
        write_marks(paths, text, now)
        tools = Stand(durations, spikes)
        quiet_run(paths, now, tools)
        got[case] = ([r[0] for r in tools.renders], status_of(paths, "00:40:10 bridge crash"), picks_page(paths))
    sources = [s for renders, _, _ in got.values() for s in renders]
    return (NIGHT_BEFORE not in sources
            and got["rolled"][0] == [TONIGHT, TONIGHT] and got["rolled"][1] == "rendered"
            and got["first"][0] == [] and got["first"][1] == "unsure"
            and NIGHT_BEFORE in got["first"][2] and TONIGHT in got["first"][2]
            and got["not_copied"][0] == [] and got["not_copied"][1] == "waiting"
            and got["undated"][0] == [TONIGHT, TONIGHT] and got["undated"][1] == "rendered"), {
        k: v[:2] for k, v in got.items()}


@check
def g6_a_date_line_written_above_a_waiting_mark_is_used_by_the_next_run():
    """G#6: an undated mark's day is worked out the first time it is seen and kept, so saving marks.txt again doesn't
    move it. But it was kept even after the owner dated the line (a date line written above it, as picks.md tells them),
    so a mark that guessed the wrong day waited forever. A mark not made yet now takes the date line; a made one never
    changes"""
    tmp = Path(mkdtemp())
    paths = marked_paths(tmp)
    rec = gta("20261128170000")                                  # 2026-11-28 16:00-17:00
    (paths.input / rec).write_bytes(b"x")
    tools = Stand({rec: 3600.0}, {rec: 1210.0})                  # the moment at 16:20:10
    runs, states = [], []
    for minute, text in ((0, "16:20:10 heist\n"), (5, "2026-11-28\n16:20:10 heist\n"), (10, "2026-11-29\n16:20:10 heist\n")):
        now = datetime(2026, 11, 30, 9, minute)
        write_marks(paths, text, now)
        runs.append(quiet_run(paths, now, tools)["rendered"])
        states.append(status_of(paths, "16:20:10 heist"))
    return runs == [0, 1, 0] and states == ["waiting", "rendered", "rendered"] and [r[0] for r in tools.renders] == [rec], (
        runs, states, tools.renders)


@check
def g7_am_and_pm_are_read_right_and_a_time_that_can_be_either_is_never_guessed():
    """G#7 (Nov 30): "1:15 pm", "1:15pm" and "13:15" are 13:15, "12:05 am" is 00:05, "12:30 pm" is 12:30. A bare "1:15" can
    be 01:15 or 13:15, and it was cut from 01:15 whenever a recording covered that, silently, even when one covered
    13:15 too (and from 13:15 when tonight's 01:15 wasn't copied yet). It is cut only when exactly one reading has a
    recording and no other can still come (a reading after the newest recording may not be copied yet); with two it is
    listed ("unsure") and the owner writes am or pm"""
    parsed, bad = meme_marked.parse_marks("2026-11-29\n1:15 pm a\n1:15pm b\n13:15 c\n12:30 pm d\n2026-11-30\n12:05 am e\n"
                                          "1:15 f\n")
    read = [(m["h"], m["m"], m["twelve"]) for m in parsed]
    saved = datetime(2026, 11, 30, 9, 0)
    afternoon, night = gta("20261129140000"), gta("20261130020000")      # 11-29 12:00-14:00; 11-30 00:00-02:00
    recs = [rec_of(afternoon, 7200.0), rec_of(night, 7200.0)]

    def where(line, rs):
        mark = meme_marked.parse_marks(line)[0][0]
        return meme_marked.place(meme_marked.candidates(mark, saved), rs, mark["precision"])
    name = (lambda got: got.get("recording", {}).get("name"))
    pm, noon, after_midnight = where("2026-11-29\n1:15pm a\n", recs), where("2026-11-29\n12:30 pm d\n", recs), where(
        "2026-11-30\n12:05 am e\n", recs)
    both, only_night, only_afternoon = (where("2026-11-29\n1:15 g\n", rs) for rs in (recs, recs[1:], recs[:1]))
    undated = where("1:15 h\n", recs)
    units = (read == [(13, 15, False), (13, 15, False), (13, 15, False), (12, 30, False), (0, 5, False), (1, 15, True)]
             and not bad and name(pm) == afternoon and pm["clock"] == datetime(2026, 11, 29, 13, 15)
             and name(noon) == afternoon and noon["clock"] == datetime(2026, 11, 29, 12, 30)
             and name(after_midnight) == night and after_midnight["clock"] == datetime(2026, 11, 30, 0, 5)
             and both.get("status") == "unsure" and afternoon in both["reason"] and night in both["reason"]
             and name(only_night) == night and only_night["clock"] == datetime(2026, 11, 30, 1, 15)
             and "13:15" in only_night["note"]
             and only_afternoon.get("status") == "waiting" and name(only_afternoon) is None
             and undated.get("status") == "unsure")
    # A whole run: the bare time is listed, not made; written with "pm" it is made, from the afternoon
    tmp = Path(mkdtemp())
    paths = marked_paths(tmp)
    for f in (afternoon, night):
        (paths.input / f).write_bytes(b"x")
    tools = Stand({afternoon: 7200.0, night: 7200.0}, {afternoon: 4510.0, night: 4510.0})   # 13:15:10 and 01:15:10
    write_marks(paths, "2026-11-29\n1:15:10 bank job\n", saved)
    first = quiet_run(paths, saved, tools)
    page = picks_page(paths)
    write_marks(paths, "2026-11-29\n1:15:10 pm bank job\n", saved + timedelta(minutes=5))
    second = quiet_run(paths, saved + timedelta(minutes=5), tools)
    whole = (first["rendered"] == 0 and status_of(paths, "1:15:10 bank job") == "unsure" and afternoon in page
             and night in page and second["rendered"] == 1 and [r[0] for r in tools.renders] == [afternoon])
    return units and whole, (read, pm, noon, after_midnight, both, only_night, only_afternoon, undated, first, second)


class Fragile(Stand):
    """Stand-ins with broken files: `unreadable` ones can't be probed (ffprobe finds nothing: still copying, or broken),
    `cut_at` ones decode only up to that second (half copied), `dead` ones start still and quiet (no cut fits), and
    `breaks` ones' renders write short.mp4 and then raise that error (once)."""

    def __init__(self, durations, spike_at, unreadable=(), cut_at=None, dead=(), breaks=None):
        super().__init__(durations, spike_at)
        self.unreadable, self.cut_at, self.dead, self.breaks = set(unreadable), dict(cut_at or {}), set(dead), dict(
            breaks or {})

    def probe(self, path):
        if Path(path).name in self.unreadable:
            raise meme_short.MemeError(f"ffprobe can't read {Path(path).name}")
        return super().probe(path)

    def series(self, name):
        if name in self.dead:
            return spike_series(seconds=self.durations[name], at=self.spike_at[name], base_pic=8.0, base_snd=-20.0,
                                before=(0.2, -50.0))
        return super().series(name)

    def measure(self, path, a, seconds):
        pic, snd = super().measure(path, a, seconds)
        cut = self.cut_at.get(Path(path).name)
        if cut is not None:
            keep = max(0, round((cut - a) / meme_short.STEP_S))
            pic, snd = pic[:keep], snd[:keep]
        return pic, snd

    def render(self, spec, folder, source, idx):
        error = self.breaks.pop(Path(source).name, None)
        if error is not None:
            Path(folder).mkdir(parents=True, exist_ok=True)
            (Path(folder) / "short.mp4").write_bytes(b"half made")
            raise error
        return super().render(spec, folder, source, idx)


@check
def g8_a_file_that_cant_be_read_or_ends_early_is_listed_and_tried_again_and_the_run_goes_on():
    """G#8 (Nov 30): a saved clip ffprobe can't read (still being copied, or broken) stopped the whole run (a KeyError):
    nothing made, no picks.md; a recording in the input folder the same. A half-copied clip whose decode ends inside
    its window was cut from what was there. Now each is listed in picks.md with the reason and tried again by the next
    run, the run goes on with the rest, and once the file is whole it is made, once. A clip with no cut that fits is
    listed and tried again too"""
    tmp = Path(mkdtemp())
    paths = marked_paths(tmp)
    good, broken, half, dead = (gta(s) for s in ("20261130010000", "20261130011000", "20261130012000", "20261130013000"))
    bad_input = gta("20261130020000")
    for f in (good, broken, half, dead):
        (paths.clips / f).write_bytes(b"x")
    (paths.input / bad_input).write_bytes(b"x")
    durations = {good: 60.0, broken: 60.0, half: 60.0, dead: 60.0, bad_input: 600.0}
    tools = Fragile(durations, {f: (300.0 if f == bad_input else 50.0) for f in durations}, unreadable={broken, bad_input},
                    cut_at={half: 42.0}, dead={dead})
    now = datetime(2026, 11, 30, 9, 0)
    write_marks(paths, "2026-11-30\n01:59:00 somewhere\n", now)    # placing it reads the input folder
    first = quiet_run(paths, now, tools)
    after_first = [r[0] for r in tools.renders]
    page = picks_page(paths)
    states = {f: status_of(paths, f"clip {f}") for f in (good, broken, half, dead)}
    tools.unreadable.clear()                                          # the copies finished: whole files, other sizes
    tools.cut_at.clear()
    for f in (broken, half):
        (paths.clips / f).write_bytes(b"whole")
    mark_first = status_of(paths, "01:59:00 somewhere")
    second = quiet_run(paths, now, tools)
    third = quiet_run(paths, now, tools)
    made = sorted(r[0] for r in tools.renders)
    return (after_first == [good] and states == {good: "rendered", broken: "failed", half: "failed", dead: "failed"}
            and mark_first == "waiting" and all(f in page for f in (broken, half, dead, bad_input)) and "can't read" in page
            and second["rendered"] == 3 and second["failed"] == 1 and third["rendered"] == 0 and third["failed"] == 1
            and made == sorted([good, broken, half, bad_input])), (first, second, third, states, after_first, made,
                                                                    page[-1500:])


@check
def g8_a_render_that_breaks_any_way_leaves_no_finished_short_and_is_retried_in_its_own_folder():
    """G#8: a render error of a kind marked mode didn't catch (here a RuntimeError, after short.mp4 was written) stopped
    the whole run and left that short.mp4 looking finished; a run stopped mid-render (Ctrl+C) left one too, and the next
    run made the moment again in a new numbered folder: two Shorts of one moment. Now any error is listed with its
    file renamed short.FAILED.mp4 and the run goes on; the folder is in the record before the render starts, so a
    stopped one is tried again in that same folder (its unchecked short.mp4 renamed first)"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    a, b = gta("20261130010000"), gta("20261130011000")
    paths = marked_paths(tmp / "error")
    for f in (a, b):
        (paths.clips / f).write_bytes(b"x")
    tools = Fragile({a: 60.0, b: 60.0}, {a: 50.0, b: 50.0}, breaks={a: RuntimeError("list index out of range")})
    first = quiet_run(paths, now, tools)
    day = paths.out / "marked-2026-11-30"
    files = sorted(str(p.relative_to(day)).replace("\\", "/") for p in day.rglob("short*.mp4"))
    error_ok = (first["failed"] == 1 and first["rendered"] == 1 and status_of(paths, f"clip {a}") == "failed"
                and "RuntimeError" in picks_page(paths) and len(files) == 2
                and sum(f.endswith("/short.FAILED.mp4") for f in files) == 1)
    paths2 = marked_paths(tmp / "stopped")
    (paths2.clips / a).write_bytes(b"x")
    tools2 = Fragile({a: 60.0}, {a: 50.0}, breaks={a: KeyboardInterrupt()})
    try:
        quiet_run(paths2, now, tools2)
        stopped = False
    except KeyboardInterrupt:
        stopped = True
    day2 = paths2.out / "marked-2026-11-30"
    # GR#9 (Nov 30): looked at right after the Ctrl+C, before any other run tidies up (the check ran twice more first, so
    # it never saw the finished-looking short.mp4 the stopped run left, nor the missing picks.md: GR#1)
    right_after = sorted(str(p.relative_to(day2)).replace("\\", "/") for p in day2.rglob("short*.mp4"))
    page_after, state_after = picks_page(paths2), status_of(paths2, f"clip {a}")
    after_ok = (not any(f.endswith("/short.mp4") for f in right_after)
                and sum(f.endswith("/short.FAILED.mp4") for f in right_after) == 1
                and a in page_after and "stopped" in page_after and state_after == "failed")
    second, third = quiet_run(paths2, now, tools2), quiet_run(paths2, now, tools2)
    folders = sorted(p.name for p in day2.iterdir() if p.is_dir())
    finished = [p for p in day2.rglob("short.mp4")]
    stop_ok = (stopped and after_ok and second["rendered"] == 1 and third["rendered"] == 0 and len(folders) == 1
               and len(finished) == 1)
    return error_ok and stop_ok, (first, files, stopped, right_after, state_after, page_after[-600:], second, third,
                                  folders, finished)


@check
def gr1_a_short_mp4_the_record_never_called_made_is_renamed_on_every_path():
    """GR#1 (Gemini, Nov 30): a stopped run's short.mp4 was renamed short.FAILED.mp4 only when its moment reached the
    render again. When the next run found its clip unreadable, or its cut no longer fitting, it was listed as failed and
    skipped, and the finished-looking short.mp4 stayed in its folder. Now every moment not made has its folder's short.mp4
    renamed, whatever stops it"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    a, b = gta("20261130010000"), gta("20261130011000")
    paths = marked_paths(tmp)
    day = paths.out / "marked-2026-11-30"
    folders = {f: day / f"{n}-stopped" for n, f in enumerate((a, b), 1)}
    for f, folder in folders.items():
        (paths.clips / f).write_bytes(b"x")
        folder.mkdir(parents=True)
        (folder / "short.mp4").write_bytes(b"left by a run stopped during its render")
    meme_marked.write_record(paths.record, {"items": [
        {"key": f"clip {f}", "status": "failed", "day": "2026-11-30", "folder": str(folders[f]),
         "reason": "the run stopped during its render; it is tried again by the next run"} for f in (a, b)]})
    tools = Fragile({a: 60.0, b: 60.0}, {a: 50.0, b: 50.0}, unreadable={a}, dead={b})   # a: still copying; b: no cut
    got = quiet_run(paths, now, tools)
    left = {f: sorted(p.name for p in folders[f].iterdir()) for f in (a, b)}
    return (got["failed"] == 2 and not tools.renders
            and all(names == ["short.FAILED.mp4"] for names in left.values())), (got, left)


@check
def gr3_a_mark_that_may_be_in_a_file_that_cant_be_read_yet_waits_for_it():
    """GR#3 (Gemini, Nov 30): place() worked out the newest recording, and what a missing reading could still be in, from
    the files ffprobe could read only. A bare "1:15" with tonight's 01:15 in a readable recording and the afternoon's 13:15
    in a recording still being copied (unreadable, and not the newest) was cut from 01:15 and marked made for good; the
    same with the 13:15 moment in an unreadable saved clip. A file's name still says when it ended, so a reading that may
    be inside an unreadable file now waits for it; once the file reads, the mark is unsure (two readings with a
    recording) and the owner writes am or pm"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    afternoon, night = gta("20261129140000"), gta("20261130020000")      # 11-29 12:00-14:00; 11-30 00:00-02:00
    clip = gta("20261129131530")                                         # a saved clip, 13:14:30-13:15:30
    got = {}
    for case in ("recording", "clip"):
        paths = marked_paths(tmp / case)
        (paths.input / night).write_bytes(b"x")
        other = afternoon if case == "recording" else clip
        ((paths.input if case == "recording" else paths.clips) / other).write_bytes(b"x")
        tools = Fragile({afternoon: 7200.0, night: 7200.0, clip: 60.0},
                        {afternoon: 4510.0, night: 4510.0, clip: 40.0}, unreadable={other})
        write_marks(paths, "1:15:10 bank job\n", now)
        first = quiet_run(paths, now, tools)
        state, page = status_of(paths, "1:15:10 bank job"), picks_page(paths)
        tools.unreadable.clear()
        quiet_run(paths, now + timedelta(minutes=5), tools)
        got[case] = (first["rendered"], [r[0] for r in tools.renders], state, other in page and "can't be read" in page,
                     status_of(paths, "1:15:10 bank job"))
    rec, cl = got["recording"], got["clip"]
    return (rec[0] == 0 and rec[1] == [] and rec[2] == "waiting" and rec[3] and rec[4] == "unsure"
            and cl[0] == 0 and night not in cl[1] and cl[2] == "waiting" and cl[3]), got


@check
def r2_11_a_file_that_cant_be_read_says_which_folder_it_is_in_and_what_to_do():
    """R2#11 (Gemini's second review, Nov 30): a file that can't be read for good (broken, not still copying) held every
    mark that may be in it with no way out: the text said it "runs again by itself" (marked mode never does), never said
    to move or delete the file or which folder it is in, and told the owner to put the day on the line even when the mark
    could mean only one moment. A saved clip that can't be read wasn't listed under "Files that can't be read" either.
    Now each says its folder (input or marked) and to move it out or delete it if it is broken; the "write am/pm or the
    day" advice comes only with a mark that can mean more than one moment; and unreadable clips are listed too"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    rec, clip = gta("20261129140000"), gta("20261129160000")             # 11-29 12:00-14:00; a clip ending 16:00
    paths = marked_paths(tmp)
    (paths.input / rec).write_bytes(b"x")
    (paths.clips / clip).write_bytes(b"x")
    write_marks(paths, "2026-11-29\n13:15:10 bank job\n", now)           # one reading only: a date line, 24 h time
    tools = Fragile({rec: 7200.0, clip: 60.0}, {rec: 4510.0, clip: 40.0}, unreadable={rec, clip})
    quiet_run(paths, now, tools)
    book = meme_marked.read_record(paths.record)
    mark = meme_marked.entry(book, "13:15:10 bank job") or {}
    held = next((e for e in book["items"] if e.get("file") == clip), {})
    page = picks_page(paths)
    files = page[page.index("## Files that can't be read"):] if "## Files that can't be read" in page else ""
    said = mark.get("reason", "")
    return (mark.get("status") == "waiting" and str(paths.input) in said and "move it out" in said and "delete" in said
            and "by itself" not in said and "To say which moment" not in said and "on the line" not in said
            and str(paths.clips) in held.get("reason", "") and "move it out" in held.get("reason", "")
            and rec in files and clip in files and str(paths.clips) in files and files.count("move it out") >= 2), (
        said, held.get("reason"), files)


@check
def r2_12_an_index_that_cant_be_read_is_an_error_never_not_indexed():
    """R2#12 (Gemini's second review, Nov 30): marked mode's index_of and meme_short's source_and_index read index.json
    with index.read_json, which gives None for a file that is there but can't be read, so a damaged index was taken as
    "not indexed" and its cutscene, menu and phone labels were never checked (only the safety question and a NOT INDEXED
    flag); load_index crashed with a bare JSON error. Now an index that isn't there is "not indexed", and one that is there
    and can't be read is index.StateError (make_short.read_index): marked mode lists that moment as failed with the reason
    and never renders it"""
    tmp = Path(mkdtemp())
    stem = "Grand Theft Auto VI_20261130010000"
    lib = tmp / "library"
    (lib / stem).mkdir(parents=True)
    (lib / stem / "index.json").write_text('{"video": {"path": "x', encoding="utf-8")
    paths = marked_paths(tmp)
    (paths.clips / f"{stem}.webm").write_bytes(b"x")
    got = {}
    real_lib = index.LIBRARY
    index.LIBRARY = lib
    try:
        for case, call in (("source_and_index", lambda: meme_short.source_and_index(stem, lib=lib, folders=[paths.clips])),
                           ("load_index", lambda: meme_short.load_index(stem)),
                           ("index_of", lambda: meme_marked.Tools(log=lambda *a: None).index_of(paths.clips / f"{stem}.webm"))):
            try:
                out = call()
                got[case] = f"read as {type(out).__name__}"
            except index.StateError as e:
                got[case] = f"StateError: {e}"
            except Exception as e:
                got[case] = f"{type(e).__name__}: {e}"

        class Indexed(Stand):
            def index_of(self, path):
                return meme_marked.Tools.index_of(self, path)
        tools = Indexed({f"{stem}.webm": 60.0}, {f"{stem}.webm": 50.0})
        quiet_run(paths, datetime(2026, 11, 30, 9, 0), tools)
    finally:
        index.LIBRARY = real_lib
    made = meme_marked.read_record(paths.record)["items"]
    return (all(v.startswith("StateError") and "can't be read" in v for v in got.values()) and tools.renders == []
            and len(made) == 1 and made[0]["status"] == "failed" and "can't be read" in made[0].get("reason", "")), (
        got, tools.renders, made)


@check
def gr2_a_mark_can_name_its_own_day_and_the_waiting_text_says_how():
    """GR#2 (Gemini, Nov 30), partly: "00:40" as the first line under a date line can be that day or the next (G#6: the
    owner writes the evening's date when starting), and with only one of them copied it waits, until a later recording
    is copied. Gemini's fix (the next day only after an evening line) would cut that "00:40" from the night before again
    (G#6). What was missing is a way to say which day: the waiting text told the owner to write am/pm or a date line,
    which can't settle it. Now a date on the line itself ("2026-11-29 00:40:10 bridge crash") is that day exactly, under
    any date line, and the waiting text gives that line"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    durations, spikes = {NIGHT_BEFORE: 3600.0, TONIGHT: 7200.0}, {NIGHT_BEFORE: 2410.0, TONIGHT: 6010.0}  # 00:40:10
    got = {}
    for case, text, files in (("waiting", "2026-11-29\n00:40:10 bridge crash\n", (NIGHT_BEFORE,)),
                              ("before", "2026-11-29 00:40:10 bridge crash\n", (NIGHT_BEFORE, TONIGHT)),
                              ("tonight", "2026-11-30 12:40:10 am bridge crash\n", (NIGHT_BEFORE, TONIGHT)),
                              ("under", "2026-11-28\n23:30:10 jump\n2026-11-29 00:40:10 bridge crash\n",
                               (NIGHT_BEFORE, TONIGHT))):
        paths = marked_paths(tmp / case)
        for f in files:
            (paths.input / f).write_bytes(b"x")
        write_marks(paths, text, now)
        tools = Stand(durations, spikes)
        quiet_run(paths, now, tools)
        key = text.strip().splitlines()[-1]
        got[case] = ([r[0] for r in tools.renders], status_of(paths, key), picks_page(paths))
    return (got["waiting"][0] == [] and got["waiting"][1] == "waiting"
            and "2026-11-29 00:40:10 bridge crash" in got["waiting"][2]
            and got["before"][0] == [NIGHT_BEFORE] and got["before"][1] == "rendered"
            and got["tonight"][0] == [TONIGHT] and got["tonight"][1] == "rendered"
            and got["under"][0] == [NIGHT_BEFORE] and got["under"][1] == "rendered"), {
        k: (v[0], v[1], v[2][v[2].find("## Not made"):][:400]) for k, v in got.items()}


@check
def gr4_a_mark_dated_after_it_was_first_seen_is_read_against_the_newest_save():
    """GR#4 (Gemini, Nov 30): what a mark is read against was fixed the first time it was seen (seen_at), for dated marks
    too. An undated "16:20:10 heist" seen at 09:00 (read as yesterday's 16:20, no recording: waiting), then dated by the
    owner at 18:00 ("2026-11-28" above it, as picks.md says) was still read against 09:00: today's 16:20 was "later than
    marks.txt was saved", so it stayed unsure for good. seen_at now holds only for undated marks; a dated one is read
    against when marks.txt was last saved"""
    tmp = Path(mkdtemp())
    paths = marked_paths(tmp)
    rec = gta("20261128170000")                                  # 2026-11-28 16:00-17:00, copied in the evening
    tools = Stand({rec: 3600.0}, {rec: 1210.0})                  # the moment at 16:20:10
    write_marks(paths, "16:20:10 heist\n", datetime(2026, 11, 28, 9, 0))
    quiet_run(paths, datetime(2026, 11, 28, 9, 0), tools)
    first = status_of(paths, "16:20:10 heist")
    (paths.input / rec).write_bytes(b"x")
    write_marks(paths, "2026-11-28\n16:20:10 heist\n", datetime(2026, 11, 28, 18, 0))
    got = quiet_run(paths, datetime(2026, 11, 28, 18, 0), tools)
    return (first == "waiting" and got["rendered"] == 1 and status_of(paths, "16:20:10 heist") == "rendered"
            and [r[0] for r in tools.renders] == [rec]), (first, got, picks_page(paths, "2026-11-28")[-500:])


@check
def gr13_only_a_made_clip_makes_a_mark_the_same_moment():
    """GR#13 (Gemini, Nov 30): a mark on the same moment as a saved clip was recorded "same" (done for good) whatever
    became of the clip: one that couldn't be read, or that failed its cut, then never made that moment at all. Now only a
    clip made into a Short makes the mark "same" (decided after the renders, so a clip made in the same run counts);
    while the clip isn't made, the mark waits for it, and says so"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 28, 14, 0)
    clip, rec = gta("20261128120000"), gta("20261128115500")     # the clip 11:59:00-12:00:00; the recording to 11:55
    rec2 = gta("20261128120500")                                 # 11:55:00-12:05:00, covers the clip's moment
    got = {}
    for case in ("unreadable", "dead", "made"):
        paths = marked_paths(tmp / case)
        (paths.clips / clip).write_bytes(b"x")
        (paths.input / rec2).write_bytes(b"x")
        write_marks(paths, "2026-11-28\n11:59:52 same as clip\n", now)
        tools = Fragile({clip: 60.0, rec2: 600.0}, {clip: 50.0, rec2: 290.0},
                        unreadable={clip} if case == "unreadable" else (), dead={clip} if case == "dead" else ())
        quiet_run(paths, now, tools)
        got[case] = (status_of(paths, "11:59:52 same as clip"), [r[0] for r in tools.renders],
                     picks_page(paths, "2026-11-28"))
    return (got["unreadable"][0] == "waiting" and rec2 not in got["unreadable"][1] and clip in got["unreadable"][2]
            and got["dead"][0] == "waiting" and rec2 not in got["dead"][1]
            and got["made"][0] == "same" and got["made"][1] == [clip]), {k: v[:2] for k, v in got.items()}


@check
def gr10_picks_md_is_never_left_half_written():
    """GR#10 (Gemini, Nov 30): picks.md was written in place, so a run that broke off while writing it (a full disk, the
    window closed) left half a list. It is written whole beside it and swapped in: a write that breaks off half way leaves
    the last whole picks.md. R2#10 (Nov 30): the break below matched only "picks.md", and the fix writes "picks.md.tmp"
    first, so it never happened and this check couldn't fail; it now breaks the write whatever name it goes to
    (testkit.half_written), and the run must have stopped with it. Review of PR 64, #12: the same for a swap that is
    refused, and neither leaves a temp file"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    a = gta("20261130010000")
    paths = marked_paths(tmp)
    (paths.clips / a).write_bytes(b"x")
    tools = Stand({a: 60.0}, {a: 50.0})
    quiet_run(paths, now, tools)
    whole = picks_page(paths)
    real_replace = os.replace
    with testkit.half_written("picks.md"):
        try:
            quiet_run(paths, now + timedelta(minutes=5), tools)
            broke = "no error"
        except OSError as e:
            broke = str(e)
        after_half = picks_page(paths)
    temps = lambda: sorted(p.name for p in tmp.rglob("*.tmp"))
    left, refused = temps(), []
    try:

        def refuse(src, dst, *args, **kwargs):
            if Path(dst).name == "picks.md":
                refused.append(Path(src).name)
                raise OSError("the swap is refused")
            return real_replace(src, dst, *args, **kwargs)
        os.replace = refuse
        try:
            quiet_run(paths, now + timedelta(minutes=10), tools)
            swap = "no error"
        except OSError as e:
            swap = str(e)
        after_refused = picks_page(paths)
    finally:
        os.replace = real_replace
    left += temps()
    complete = (lambda page: page.rstrip().endswith("`).") and "## Made (1)" in page)
    return (broke == "the disk is full" and swap == "the swap is refused" and len(refused) == 1 and left == []
            and complete(whole) and complete(after_half) and complete(after_refused)), (
        broke, swap, refused, left, after_half[-200:], after_refused[-200:])


@check
def g8_a_clip_made_once_is_never_made_again_when_copied_again_and_old_records_still_count():
    """G#8: a clip's record key held its size, so the same clip copied again (or still growing when first seen) was a
    new moment and was made a second time. A clip is now its PS5 file name (when it ended, to the second). A record from
    before (name and size) still counts: made is made, and a failed one is tried again in its own folder"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    a, b, c = gta("20261130010000"), gta("20261130011000"), gta("20261130012000")
    paths = marked_paths(tmp / "again")
    (paths.clips / a).write_bytes(b"x")
    tools = Stand({a: 60.0}, {a: 50.0})
    first = quiet_run(paths, now, tools)
    (paths.clips / a).write_bytes(b"copied again")
    second = quiet_run(paths, now, tools)
    paths2 = marked_paths(tmp / "legacy")
    for f in (b, c):
        (paths2.clips / f).write_bytes(b"x")
    old_folder = paths2.out / "marked-2026-11-30" / "1-gravity-said-no"
    old_folder.mkdir(parents=True)
    meme_marked.write_record(paths2.record, {"items": [
        {"key": f"clip {b} 1", "status": "rendered", "day": "2026-11-29", "folder": "x"},
        {"key": f"clip {c} 1", "status": "failed", "day": "2026-11-30", "folder": str(old_folder), "reason": "rule 1"}]})
    tools2 = Stand({b: 60.0, c: 60.0}, {b: 50.0, c: 50.0})
    third = quiet_run(paths2, now, tools2)
    folders = sorted(p.name for p in (paths2.out / "marked-2026-11-30").iterdir() if p.is_dir())
    return (first["rendered"] == 1 and second["rendered"] == 0 and len(tools.renders) == 1
            and [r[0] for r in tools2.renders] == [c] and folders == ["1-gravity-said-no"]
            and (old_folder / "short.mp4").is_file()), (first, second, tools.renders, tools2.renders, folders)


@check
def render_takes_a_recording_with_no_index_and_flags_it():
    """Nov 28: `meme_short.py render` refused every recording not indexed yet (load_index raised). source_and_index
    finds the file in the input folder and gives a bare index (no segments, so render flags NOT INDEXED); the library's
    index still wins when it is the same file; a stem with no file anywhere is a MemeError"""
    tmp = Path(mkdtemp())
    lib, inp, other = tmp / "library", tmp / "input", tmp / "other"
    for d in (lib, inp, other):
        d.mkdir()
    stem = "Grand Theft Auto VI_20261128130642"
    (inp / f"{stem}.webm").write_bytes(b"x")
    src, idx = meme_short.source_and_index(stem, lib=lib, folders=(inp,))
    bare = src == inp / f"{stem}.webm" and idx["segments"] is None and idx["profile"]["name"] == "gta6"
    (lib / stem).mkdir()
    (lib / stem / "index.json").write_text(json.dumps({"video": {"stem": stem, "path": str(inp / f"{stem}.webm")},
                                                       "segments": [], "profile": {"name": "gta6"}}), encoding="utf-8")
    src2, idx2 = meme_short.source_and_index(stem, lib=lib, folders=(inp,))
    indexed = src2 == inp / f"{stem}.webm" and idx2["segments"] == []
    try:
        meme_short.source_and_index("Grand Theft Auto VI_20261128000000", lib=lib, folders=(other,))
        missing = False
    except meme_short.MemeError:
        missing = True
    return bare and indexed and missing, (bare, indexed, missing, str(src))




def side_encounter_looks(answers, spec_kw, gore=()):
    """vision_checks on a made-up recording whose safety answers are given: (problems, flags). The vision model, the
    never-shown rule and the first-7-s gore look (which finds `gore`) are stand-ins; nothing is loaded."""
    class FakeChecker:
        calls, cached, seconds, model = 0, 0, 0.0, "fake"

        def __init__(self, *a, **k):
            pass

        def look(self, path, a, b, every, folder):
            return [{"from_s": a + i, "to_s": a + i + 1, "answer": {k: False for k in safety.WHAT} | ans}
                    for i, ans in enumerate(answers)]

        def unload(self, model):
            pass
    keep = safety.Checker, safety.never_shown, safety.gore_in
    safety.Checker, safety.never_shown, safety.gore_in = FakeChecker, (lambda *a: []), (lambda *a: list(gore))
    try:
        idx = {"video": {"path": "x.webm", "stem": "x"}, "profile": {"name": "gta6"}, "sheets": [], "every": 4.0}
        with tempfile.TemporaryDirectory() as d:
            out, flags, _ = meme_short.vision_checks(spec(**spec_kw), idx, Path(d))
    finally:
        safety.Checker, safety.never_shown, safety.gore_in = keep
    return out, flags


@check
def the_safety_question_asks_about_gta6_whatever_its_profile_is_called():
    """Dec 10: vision_checks asked the safety question about "GTA V" for every recording whose profile wasn't called
    "gta6": all of Dec 5-9 (indexed gta6_nohud, and from now on gta6_bigmap, the big minimap). The index's own game says it,
    else its profile's family, else its file name: gta6, gta6_bigmap and gta6_nohud are GTA 6; gta5 and gta5_nohud GTA V"""
    asked = []

    class FakeChecker:
        calls, cached, seconds, model = 0, 0, 0.0, "fake"

        def __init__(self, game, *a, **k):
            asked.append(game)

        def look(self, path, a, b, every, folder):
            return []

        def unload(self, model):
            pass
    keep = safety.Checker, safety.never_shown, safety.gore_in
    safety.Checker, safety.never_shown, safety.gore_in = FakeChecker, (lambda *a: []), (lambda *a: [])
    profiles = [{"name": "gta6"}, {"name": "gta6_bigmap"}, {"name": "gta6_nohud"},
                {"name": "gta6_bigmap", "game": "GTA 6"}, {"name": "gta5"}, {"name": "gta5_nohud", "game": "GTA V"}]
    try:
        with tempfile.TemporaryDirectory() as d:
            for prof in profiles:
                idx = {"video": {"path": "x.webm", "stem": "x"}, "profile": prof, "sheets": [], "every": 4.0}
                meme_short.vision_checks(spec(), idx, Path(d))
            bare = {"video": {"path": "x.webm", "stem": "Grand Theft Auto VI_20261208132619"}, "profile": {}, "sheets": []}
            meme_short.vision_checks(spec(), bare, Path(d))
    finally:
        safety.Checker, safety.never_shown, safety.gore_in = keep
    return asked == ["GTA 6"] * 4 + ["GTA V"] * 2 + ["GTA 6"], asked


APPROVED = {"by": "owner", "on": "2026-11-28", "what": "the business lunch (STRANGER side encounter)"}


@check
def approved_side_encounter_turns_a_cutscene_into_a_flag():
    """Nov 28, the owner: side-encounter conversations are NOT cutscenes. A spec with approved_side_encounter (by the
    owner, a date, which encounter) is not blocked by the safety question's "cutscene"; it gets a SIDE ENCOUNTER flag"""
    out, flags = side_encounter_looks([{}, {"cutscene": True}, {"cutscene": True}],
                                      {"approved_side_encounter": APPROVED})
    return (not out and any(f.startswith("SIDE ENCOUNTER") and "2026-11-28" in f for f in flags)
            and not meme_short.problems(spec(approved_side_encounter=APPROVED)), (out, flags))


@check
def a_cutscene_still_blocks_without_the_owners_approval():
    """the same footage with no approval is blocked as a cutscene, as before; a bare true, a missing date or an approval
    not by the owner is refused by the rules before anything is looked at"""
    out, flags = side_encounter_looks([{}, {"cutscene": True}], {})
    bad = [meme_short.problems(spec(approved_side_encounter=v)) for v in
           (True, {"by": "owner", "what": "x"}, {"by": "claude", "on": "2026-11-28", "what": "x"},
            {"by": "owner", "on": "28 Nov", "what": "x"}, {"by": "owner", "on": "2026-11-28", "what": " "})]
    return (any("cutscene" in o for o in out) and not any(f.startswith("SIDE ENCOUNTER") for f in flags)
            and all(any("approved_side_encounter" in p for p in b) for b in bad), (out, bad))


@check
def approval_never_passes_a_phone_menu_or_loading_screen():
    """with the approval, a phone on screen, a menu or map and a loading screen still block (only "cutscene" is
    exempt), and a cutscene answer in the same footage is still flagged"""
    out, flags = side_encounter_looks([{"phone_screen": True}, {"menu_or_map": True}, {"loading_or_black": True},
                                       {"cutscene": True}], {"approved_side_encounter": APPROVED})
    return (any("phone" in o for o in out) and any("menu" in o for o in out) and any("loading" in o for o in out)
            and not any("cutscene" in o for o in out) and any(f.startswith("SIDE ENCOUNTER") for f in flags), out)


def footage_of(segs, spec_kw, used=None, never=()):
    """footage_problems on a made-up index of (activity, start, end) segments; never_use as index.py sets it."""
    idx = {"video": {"stem": "rec", "path": "rec.webm"}, "profile": {"name": "gta6"},
           "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k in ("cutscene", "menu_map", "loading", "phone")}
                        for k, a, b in segs]}
    return meme_short.footage_problems(spec(recording="rec", **spec_kw), idx, used or {"shorts": []}, list(never))


@check
def approval_covers_the_indexs_cutscene_label_for_that_spec_only():
    """Nov 28: an approved side encounter (the business lunch, the elevator DJ) was refused again on re-render, because
    the index (made since) labels those seconds "cutscene" (the HUD is hidden). With the owner's approval the index's
    cutscene label no longer blocks that spec; without it, or with a bare true, it still does; a phone, menu or map or
    loading segment inside or within 0.5 s still blocks; used, posted or rejected footage and what the bank never shows
    still block"""
    ok = {"approved_side_encounter": APPROVED}
    inside = [("on_foot", 0.0, 95.0), ("cutscene", 95.0, 130.0), ("on_foot", 130.0, 200.0)]
    approved = footage_of(inside, ok)
    plain = footage_of(inside, {})
    bare = footage_of(inside, {"approved_side_encounter": True})
    blocked = [footage_of([("cutscene", 95.0, 104.0), (k, 104.0, 104.5), ("cutscene", 104.5, 130.0)], ok)
               for k in ("phone", "menu_map", "loading")]
    near = footage_of([("cutscene", 95.0, 109.3), ("menu_map", 109.3, 115.0)], ok)
    used = footage_of(inside, ok, used={"shorts": [{"name": "x", "spans": [["rec", 105.0, 107.0]]}]})
    never = footage_of(inside, ok, never=[{"id": "n1", "video": "rec", "start_s": 106.0, "end_s": 108.0, "why": ["blood"]}])
    return (approved == [] and plain and bare and all(blocked) and near and any("already used" in p for p in used)
            and any("never shows" in p for p in never)), (approved, plain, bare, blocked, near)


@check
def a_meme_render_may_use_an_unposted_drafts_footage():
    """G#3a (Nov 29), the owner's rule: only posting locks footage, an unposted draft never does. Rule 9 refused a meme
    over any span of _used_footage.json, "rendered" ones too. A rendered draft's seconds are free now; a posted entry, an
    entry from before statuses (locked) and a rejected span still block. The finder's suggestions still skip all of them
    (a moment already made is not suggested again)"""
    inside = [("on_foot", 0.0, 200.0)]
    draft = footage_of(inside, {}, used={"shorts": [{"name": "d", "status": "rendered", "spans": [["rec", 105.0, 107.0]]}]})
    blocked = [footage_of(inside, {}, used=u) for u in (
        {"shorts": [{"name": "p", "status": "posted", "spans": [["rec", 105.0, 107.0]]}]},
        {"shorts": [{"name": "old", "spans": [["rec", 105.0, 107.0]]}]},
        {"shorts": [], "rejected": [{"id": "x", "spans": [["rec", 105.0, 107.0]]}]})]
    used = {"shorts": [{"name": "d", "status": "rendered", "spans": [["rec", 1.0, 2.0]]},
                       {"name": "p", "status": "posted", "spans": [["rec", 3.0, 4.0]]}], "rejected": [{"spans": [["rec", 5.0, 6.0]]}]}
    return (draft == [] and all(any("already used" in p for p in b) for b in blocked)
            and meme_short.used_spans(used) == [("rec", 3.0, 4.0), ("rec", 5.0, 6.0)]
            and meme_short.taken_spans(used) == [("rec", 1.0, 2.0), ("rec", 3.0, 4.0), ("rec", 5.0, 6.0)]), (draft, blocked)


@check
def approval_never_passes_blood_in_the_first_7_s():
    """with the approval, blood in the first 7 s (the gore look) still blocks the render"""
    keep = safety.gore_in
    try:
        out, _ = side_encounter_looks([{}, {"cutscene": True}], {"approved_side_encounter": APPROVED},
                                      gore=[(100.5, 101.0, "blood on screen")])
    finally:
        safety.gore_in = keep
    return any("first 7 s" in o for o in out), out


def safety_sheet(t, note, **answers):
    """One safety_v3 answer over t..t+1 s: the note, and every question no unless answers says yes."""
    return {"from_s": t, "to_s": t + 1.0, "file": "", "error": None,
            "answer": {"note": note, **{k: False for k in safety.WHAT}, **{k: False for k in safety.SEEN}, **answers}}


@check
def never_shown_reads_the_safety_notes_when_the_index_has_no_lines():
    """G#1a (Nov 29): a recording with no index (meme render, marked mode) has no index lines, and never_shown read only
    those for a child or a body, so a child by shooting, or a body with blood, seen only in the safety answers' notes
    passed. The notes count now, with the same words and denials as the index's lines: a child with a shooting answer,
    a child and a gun in one note, a body with a blood answer are never shown; a note that denies ("no children"),
    "a body of water" with blood, a child with nothing harmful, and a note outside the footage still pass"""
    rec = {"sheets": [], "every": 6.0}
    s = safety_sheet
    cases = {"child_shooting": [s(100, "A child stands by the road."), s(101, "Player fires at a car.", shooting=True)],
             "child_gun": [s(100, "Player holds a pistol next to a kid on the sidewalk.")],
             "body_blood": [s(100, "Player stands over a dead body on the dock."),
                            s(102, "Red stains on the planks.", blood_or_gore=True)],
             "denied": [s(100, "No children or animals nearby; player walks."), s(101, "Gunfire.", shooting=True)],
             "water": [s(100, "Player swims in a body of water."), s(101, "Blood in the water.", blood_or_gore=True)],
             "child_only": [s(100, "A child walks past a hut near the water.")],
             "outside": [s(80, "A child stands by the road."), s(101, "Player fires at a car.", shooting=True)]}
    got = {k: safety.never_shown(rec, v, 99.0, 110.0) for k, v in cases.items()}
    gone = ("child_shooting", "child_gun", "body_blood")
    return (all(got[k] for k in gone) and "child" in " ".join(got["child_shooting"])
            and not any(got[k] for k in cases if k not in gone)), got


@check
def day_scan_spikes_keep_the_strongest_apart_and_skip_the_phone():
    """day_scan.py (Nov 28): the strongest spikes of sound and picture, at least 25 s apart, none in the first or last 3 s
    or on the phone; a star change counts only when it holds 2 s"""
    import day_scan
    rows = [{"time_s": str(i * 0.5), "audio_z": "0", "visual_z": "0", "phone": "0", "stars": "0"} for i in range(400)]
    for i, z in ((100, 9.0), (110, 8.0), (300, 6.0), (2, 20.0)):          # 50 s, 55 s (too near), 150 s, 1 s (edge)
        rows[i]["audio_z"] = str(z)
    rows[200]["audio_z"], rows[200]["phone"] = "12.0", "1"              # 100 s, on the phone
    for i in range(240, 400):
        rows[i]["stars"] = "1"
    rows[260]["stars"] = "0"                                              # a one-sample flicker: no change
    got = day_scan.spikes(rows, 200.0, per_10=6, gap=25.0)
    times = [t for t, *_ in got]
    changes = day_scan.star_changes(rows)
    return times == [50.0, 150.0] and [c[:3] for c in changes] == [(120.0, 0, 1)], (times, changes)


@check
def dec1_d_a_moment_made_after_a_stopped_run_loses_the_stopped_note():
    """Dec 1 (the owner): a run stopped during a moment's render leaves it "failed" with the reason "the run stopped
    during its render; it is tried again by the next run" (in the record before the render starts, G#8). When the next
    run made it, its status became "rendered" but that reason stayed in marked_record.json, so a made Short still said
    its run had stopped. A made moment now keeps no reason from an earlier try"""
    tmp = Path(mkdtemp())
    now = datetime(2026, 11, 30, 9, 0)
    a = gta("20261130010000")
    paths = marked_paths(tmp)
    (paths.clips / a).write_bytes(b"x")
    tools = Fragile({a: 60.0}, {a: 50.0}, breaks={a: KeyboardInterrupt()})
    try:
        quiet_run(paths, now, tools)
        stopped = False
    except KeyboardInterrupt:
        stopped = True
    read = lambda: dict(meme_marked.entry(meme_marked.read_record(paths.record), f"clip {a}") or {})
    before = read()
    again = quiet_run(paths, now, tools)
    after = read()
    page = picks_page(paths)
    return (stopped and before.get("status") == "failed" and "stopped during its render" in before.get("reason", "")
            and again["rendered"] == 1 and after.get("status") == "rendered" and "reason" not in after
            and "stopped during its render" not in page), (before, after, again, page[-800:])


# --- Event memes (Dec 9): a third kind, one escalating NPC encounter, 40-70 s ---

def event(**kw):
    """An event that keeps every rule: a 1 s cold open of the payoff, 14 s at 1x, 18 s at 3x (6 s, silent), 13 s at 1x,
    the payoff again at 0.5x (3 s), the reaction zoomed 1.2x with a 0.4 s freeze: 40.4 s, cut 1.4 s after the reaction.
    In the Short's seconds the pieces start at 0, 1, 15, 21, 34 and 37 s"""
    s = {"recording": "made_up", "kind": "event", "from_s": 100.0, "to_s": 148.0,
         "parts": [{"from_s": 100.0, "to_s": 114.0}, {"from_s": 114.0, "to_s": 132.0, "speed": 3},
                   {"from_s": 132.0, "to_s": 145.0}, {"from_s": 143.5, "to_s": 145.0, "speed": 0.5, "replay": True},
                   {"from_s": 145.0, "to_s": 148.0, "zoom": 1.2, "hold_s": 0.4}],
         "cold_open": {"from_s": 143.8, "to_s": 144.8},
         "motion_s": 144.0, "punchline_s": 144.0, "reaction_end_s": 147.0,
         "heard": [{"from_s": 100.3, "to_s": 102.0, "text": "Hey, watch where you're going!"},
                   {"from_s": 133.0, "to_s": 135.0, "text": "You really wanna do this?"},
                   {"from_s": 144.3, "to_s": 147.0, "text": "Ah! Not my car!"}],
         "layout": "letterbox", "focus": [0.5, 0.5],
         "captions": ["He picked the wrong guy", "Road rage went too far", "Just another day for Jason"], "star": 0,
         "title": "He picked the wrong guy"}
    s.update(kw)
    return s


def ev_part(i, **kw):
    """event() with part i changed."""
    s = event()
    s["parts"][i].update(kw)
    return s


def evp(s):
    """The event's own problems (its parts, cold open, replay, window)."""
    return [p for p in meme_short.problems(s) if p.startswith("event:")]


def near_all(got, want, tol=1e-6):
    return len(got) == len(want) and all(abs(float(a) - float(b)) <= tol for a, b in zip(got, want))


@check
def event_lasts_40_to_70_s_under_its_own_cap():
    """Dec 9, the owner: a third kind, "event" (one escalating NPC encounter). An event that keeps every rule passes at
    40.4 s, and at exactly 40 s and 70 s; 39.5 s and 70.4 s are refused, 70 s being its own hard cap. Gag and dialogue keep
    7-12 s, 15-24 s and the 30 s cap (KINDS and HARD_CAP_S unchanged)"""
    good = meme_short.problems(event())
    short = ev_part(4, to_s=147.5, hold_s=0.0)
    short["to_s"] = 147.5
    long = ev_part(0, from_s=70.0)
    long["from_s"] = 70.0
    at70 = ev_part(0, from_s=70.4)
    at70["from_s"] = 70.4
    at40 = ev_part(4, hold_s=0.0)
    gag31 = rule(1, spec(to_s=131.0, reaction_end_s=130.0))
    return (good == [] and bool(rule(1, short)) and any("hard cap of 70" in p for p in rule(1, long))
            and rule(1, at70) == [] and rule(1, at40) == []
            and meme_short.KINDS == {"gag": (7.0, 12.0), "dialogue": (15.0, 24.0)} and meme_short.HARD_CAP_S == 30.0
            and any("hard cap of 30" in p for p in gag31)), (good, rule(1, short), rule(1, long), rule(1, at70), gag31)


@check
def event_parts_play_in_time_order_and_never_overlap():
    """An event's parts are in time order and never overlap (touching is fine, and so is a cut stretch between two);
    parts out of order, a part that starts inside the one before, no parts, parts that are not a list, a part whose
    to_s is not after its from_s and a part with an unknown key are refused"""
    s = event()
    p = s["parts"]
    swapped = event(parts=[p[0], p[2], p[3], p[1], p[4]])
    overlap = ev_part(1, from_s=113.0)
    gap = ev_part(2, from_s=134.0)
    bad = {"order": swapped, "overlap": overlap, "none": event(parts=[]), "not_list": event(parts={"from_s": 100.0}),
           "backwards": ev_part(0, to_s=100.0), "key": ev_part(0, volume=0.5)}
    got = {k: evp(v) for k, v in bad.items()}
    return (all(got.values()) and evp(event()) == [] and evp(gap) == [] and any("volume" in x for x in got["key"])
            and any("order" in x for x in got["order"] + got["overlap"])), got


@check
def event_speed_is_1_or_half_or_2_to_4():
    """A part plays at 1x, at 0.5x (slow-mo) or at 2-4x (fast-forward): 0.75, 1.5, 4.5, 0, -2, true and "3" are refused;
    0.5, 1, 2, 3.3 and 4 pass"""
    bad = {v: [x for x in evp(ev_part(1, speed=v)) if "speed" in x] for v in (0.75, 1.5, 4.5, 0, -2, True, "3")}
    good = {v: [x for x in evp(ev_part(1, speed=v)) if "speed" in x] for v in (0.5, 1, 2, 3.3, 4)}
    return all(bad.values()) and not any(good.values()), (bad, good)


@check
def event_zoom_is_1_to_1_35_toward_the_focus():
    """A part's zoom is 1.0-1.35 toward "focus" (a punch-in for the whole part): 0.9, 1.4 and "1.2" are refused, 1.0 and
    1.35 pass; a zoomed part needs focus even when letterboxed (rule 4), an unzoomed one doesn't"""
    bad = {v: [x for x in evp(ev_part(4, zoom=v)) if "zoom" in x] for v in (0.9, 1.4, "1.2")}
    good = {v: [x for x in evp(ev_part(4, zoom=v)) if "zoom" in x] for v in (1.0, 1.35)}
    zoomed = ev_part(4, zoom=1.2)
    zoomed["focus"] = None
    flat = ev_part(4, zoom=1.0)
    flat["focus"] = None
    return (all(bad.values()) and not any(good.values()) and any("focus" in x for x in rule(4, zoomed))
            and rule(4, flat) == []), (bad, good, rule(4, zoomed), rule(4, flat))


@check
def event_hold_is_0_to_1_s_on_the_last_frame():
    """A part may hold its last frame 0-1.0 s (hold_s): -0.1, 1.2 and "0.5" are refused, 0 and 1.0 pass"""
    bad = {v: [x for x in evp(ev_part(4, hold_s=v)) if "hold" in x] for v in (-0.1, 1.2, "0.5")}
    good = {v: [x for x in evp(ev_part(4, hold_s=v)) if "hold" in x] for v in (0, 1.0)}
    return all(bad.values()) and not any(good.values()), (bad, good)


@check
def event_cold_open_is_0_5_to_1_5_s_and_shown_again_in_full():
    """The optional cold open (shown at 0:00 before part 1) lasts 0.5-1.5 s and its seconds are shown again later by a
    1x or 0.5x part (the payoff in full): 0.4 s and 1.6 s are refused, 0.5 s and 1.5 s pass; one shown again only
    fast-forwarded, one shown by no part, one with a speed and one that is not {from_s, to_s} are refused; none passes"""
    co = lambda a, b, **k: event(cold_open={"from_s": a, "to_s": b, **k})
    bad = {"0.4 s": co(144.0, 144.4), "1.6 s": co(143.5, 145.1), "fast only": co(120.0, 121.0),
           "no part": co(90.0, 91.0), "speed": co(143.8, 144.8, speed=0.5), "list": event(cold_open=[143.8, 144.8])}
    good = {"0.5 s": co(143.8, 144.3), "1.5 s": co(143.5, 145.0), "none": event(cold_open=None)}
    got_bad = {k: evp(v) for k, v in bad.items()}
    got_good = {k: evp(v) for k, v in good.items()}
    return all(got_bad.values()) and not any(got_good.values()), (got_bad, got_good)


@check
def event_one_replay_at_half_speed_right_after_its_seconds():
    """One part may be a replay: it re-shows, at 0.5x, seconds the parts before it showed, some of them the part just
    before it's. Two replays, a replay at 1x, a replay as the first part, a replay of seconds only an earlier part showed,
    a replay of seconds not shown yet and "replay": "yes" are refused"""
    s = event()
    p = s["parts"]
    two = event(parts=p + [{"from_s": 146.0, "to_s": 147.0, "speed": 0.5, "replay": True}])
    first = event(parts=[p[3], p[0], p[1], p[2], p[4]])
    bad = {"two": two, "1x": ev_part(3, speed=1), "first": first, "earlier": ev_part(3, from_s=105.0, to_s=106.0),
           "not yet": ev_part(3, from_s=146.0, to_s=147.0), "yes": ev_part(3, replay="yes")}
    got = {k: [x for x in evp(v) if "replay" in x] for k, v in bad.items()}
    return all(got.values()) and evp(event()) == [], got


@check
def event_a_fast_part_never_plays_over_a_heard_line():
    """A fast part is silent, so it may never cover a line in "heard" (rule 5): a line inside the 3x part and one across
    its start are refused; a line that ends as it starts passes, and the same line in a slow part passes"""
    lines = event()["heard"]
    with_line = lambda a, b, **k: dict(event(heard=lines + [{"from_s": a, "to_s": b, "text": "Help!"}]), **k)
    inside, across, before = with_line(120.0, 121.0), with_line(113.5, 114.5), with_line(113.0, 114.0)
    slow = ev_part(1, speed=0.5)
    slow["heard"] = lines + [{"from_s": 120.0, "to_s": 121.0, "text": "Help!"}]
    return (bool(rule(5, inside)) and bool(rule(5, across)) and rule(5, before) == [] and rule(5, slow) == []
            and rule(5, event()) == []), (rule(5, inside), rule(5, across), rule(5, before), rule(5, slow))


@check
def event_from_s_and_to_s_hold_every_part_and_edit_is_null():
    """bank.py locks from_s-to_s when the owner posts, so an event's from_s and to_s are its first part's start and its
    last part's end: 99 s and 149 s are refused, a spec without from_s too. Its edits are its parts: a gag's "edit" is
    refused, null passes"""
    no_from = {k: v for k, v in event().items() if k != "from_s"}
    bad = {"from 99": event(from_s=99.0), "to 149": event(to_s=149.0),
           "edit": event(edit={"type": "punch", "at_s": 144.0, "for_s": 1.5, "zoom": 1.25})}
    got = {k: evp(v) for k, v in bad.items()}
    return (all(got.values()) and evp(event(edit=None)) == [] and any("from_s" in x for x in meme_short.problems(no_from))
            and any("edit" in x for x in got["edit"])), (got, meme_short.problems(no_from))


@check
def event_keys_are_refused_on_a_gag_or_dialogue_as_on_main():
    """"parts" and "cold_open" are an event's keys only: a gag or a dialogue spec with one gets main's own "unknown key"
    problem, word for word, and KEYS (what a gag or dialogue may have) gains nothing"""
    want = lambda k: f'spec: unknown key "{k}" (known: {", ".join(sorted(meme_short.KEYS))})'
    g = meme_short.problems(spec(parts=event()["parts"]))
    d = meme_short.problems(talk(cold_open={"from_s": 101.0, "to_s": 102.0}))
    return (want("parts") in g and want("cold_open") in d and not {"parts", "cold_open"} & meme_short.KEYS
            and not any("unknown key" in p for p in meme_short.problems(event()))), (g, d)


@check
def event_rules_2_3_7_and_8_apply_in_the_shorts_own_seconds():
    """Rules 2, 3, 7 and 8 hold in the Short's own seconds: motion_s shown at 0.2 s in the cold open passes; with no
    cold open, motion at 1.5 s and the first line at 0.8 s are refused, a line at 0.4 s passes; a punchline in no part
    is refused, and a gag's 2-6 s punchline window doesn't apply. A swap before the payoff's own showing, or at a second
    no part shows, is refused. A freeze that ends the Short 2 s after the reaction, or no reaction (the end 5.4 s after
    the replay's payoff), is refused. A hashtag in the title is refused"""
    rest = event()["heard"][1:]
    dead = event(cold_open=None, motion_s=101.5, heard=[{"from_s": 100.8, "to_s": 102.0, "text": "Hey!"}] + rest)
    alive = event(cold_open=None, motion_s=101.5, heard=[{"from_s": 100.4, "to_s": 102.0, "text": "Hey!"}] + rest)
    swap = lambda at: event(swap={"text": "THAT fast", "at_s": at})
    got = {"good": rule(2, event()) + rule(3, event()) + rule(7, event()) + rule(8, event()),
           "dead": rule(2, dead), "alive": rule(2, alive), "unshown punch": rule(2, event(punchline_s=149.5)),
           "early swap": rule(3, swap(143.0)), "good swap": rule(3, swap(144.2)), "unshown swap": rule(3, swap(149.5)),
           "long end": rule(7, ev_part(4, hold_s=1.0)), "no reaction": rule(7, event(reaction_end_s=None)),
           "hashtag": rule(8, event(title="He picked the wrong guy #gta6"))}
    empty = ("good", "alive", "good swap")
    return all(not got[k] if k in empty else bool(got[k]) for k in got), got


@check
def event_timeline_maps_every_piece_into_the_shorts_seconds():
    """timeline() of an event: the cold open, the parts and the replay start at 0, 1, 15, 21, 34 and 37 s and last 1, 14,
    6 (18 s at 3x), 13, 3 (1.5 s at 0.5x) and 3.4 s (with its 0.4 s freeze): 40.4 s. The punchline is shown at 0.2 s
    (the cold open), 33.0 s (its own part) and 35.0 s (the replay); the cut is measured from the reaction's end at 39.0 s;
    motion at 0.2 s and the first line at 0.5 s (both in the cold open); a swap at 144.2 s is at 33.2 s"""
    tl = meme_short.timeline(event())
    ps = tl["pieces"]
    lengths = [(p["play_frames"] + p["hold_frames"]) / 30 for p in ps]
    swap_t = meme_short.timeline(event(swap={"text": "THAT fast", "at_s": 144.2}))["swap_t"]
    return (near_all([p["start_t"] for p in ps], [0.0, 1.0, 15.0, 21.0, 34.0, 37.0])
            and near_all(lengths, [1.0, 14.0, 6.0, 13.0, 3.0, 3.4])
            and [p["what"] for p in ps] == ["cold_open", "part", "part", "part", "replay", "part"]
            and near_all([tl[k] for k in ("duration_s", "punch_t", "last_punch_t", "end_anchor_t", "motion_t",
                                          "first_line_t")], [40.4, 33.0, 35.0, 39.0, 0.2, 0.5])
            and abs(swap_t - 33.2) < 1e-6), (tl, swap_t)


@check
def event_shown_seconds_are_exact_for_slow_fast_and_held_parts():
    """shown_spans() lists every piece's own recording seconds: the cold open, each part and the replay. 20 s at 4x
    shows 110-130 in 5 s, 2 s at 0.5x shows 132-134 in 4 s, and 2 s held 1 s shows 140-142 in 3 s (a freeze adds no
    seconds of the recording). A part plays whole frames rounded down, so a last 4x part 2.91 s long never shows a frame
    past its to_s (and shows all but the last frame step of it)"""
    rec = "made_up"
    base = meme_short.shown_spans(event())
    want = [[rec, 143.8, 144.8], [rec, 100.0, 114.0], [rec, 114.0, 132.0], [rec, 132.0, 145.0], [rec, 143.5, 145.0],
            [rec, 145.0, 148.0]]
    three = event(parts=[{"from_s": 110.0, "to_s": 130.0, "speed": 4}, {"from_s": 132.0, "to_s": 134.0, "speed": 0.5},
                         {"from_s": 140.0, "to_s": 142.0, "hold_s": 1.0}], cold_open=None, from_s=110.0, to_s=142.0)
    ps = meme_short.pieces(three)
    odd = ev_part(4, to_s=147.91, speed=4)
    odd["to_s"] = 147.91
    last = meme_short.pieces(odd)[-1]
    return (base == want and meme_short.shown_spans(three) == [[rec, 110.0, 130.0], [rec, 132.0, 134.0], [rec, 140.0, 142.0]]
            and near_all([(p["play_frames"] + p["hold_frames"]) / 30 for p in ps], [5.0, 4.0, 3.0])
            and all(p["shown_to_s"] <= p["to_s"] + 1e-9 for p in meme_short.pieces(odd))
            and last["shown_to_s"] >= 147.91 - 4 / 30), (base, meme_short.shown_spans(three), last)


def event_meme_json(folder, s):
    """A finished event's meme.json, as render() writes it (the spec, and what it showed)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", "spec": s, "shown": meme_short.shown_spans(s)}),
                                              encoding="utf-8")
    return folder


@check
def event_posting_locks_every_second_it_showed():
    """What bank.py posted reads from an event's meme.json (bank.meme_entry) holds every second the Short showed: each
    piece's own seconds and each piece's real last frame, for the 40.4 s event, one with cut stretches between its parts
    and one whose last 4x part is not a whole number of frames"""
    import bank
    tmp = Path(mkdtemp())
    three = event(parts=[{"from_s": 110.0, "to_s": 130.0, "speed": 4}, {"from_s": 132.0, "to_s": 134.0, "speed": 0.5},
                         {"from_s": 140.0, "to_s": 142.0, "hold_s": 1.0}], cold_open=None, from_s=110.0, to_s=142.0)
    odd = ev_part(4, to_s=147.91, speed=4)
    odd["to_s"] = 147.91
    got = {}
    for name, s in (("event", event()), ("gaps", three), ("odd", odd)):
        locks = bank.meme_entry(event_meme_json(tmp / name, s))["shown"]
        shown = [(r, a, b) for r, a, b in meme_short.shown_spans(s)]
        shown += [(s["recording"], p["from_s"], p["shown_to_s"]) for p in meme_short.pieces(s)]
        got[name] = (locks, [x for x in shown if not any(v == x[0] and a - 1e-9 <= x[1] and x[2] <= b + 1e-9
                                                          for v, a, b in locks)])
    return all(not missed for _, missed in got.values()), got


class Lengths:
    """A stand-in for saved_clips.duration_of over made-up files: their lengths by file name (None: can't be read)."""

    def __init__(self, lengths):
        self.lengths = lengths

    def __enter__(self):
        import saved_clips
        self.real, saved_clips.duration_of = saved_clips.duration_of, lambda p: self.lengths.get(Path(p).name)
        return self

    def __exit__(self, *exc):
        import saved_clips
        saved_clips.duration_of = self.real


@check
def a_meme_of_a_saved_clip_reads_its_recording_and_locks_there():
    """Dec 13: a saved clip that is part of a recording (by the names' times: from 120 s of it) is rendered from the clip,
    checked with the recording's index moved to the clip's seconds (a cutscene the clip's own seconds would miss by the
    names' 0.5 s blocks it), and with the footage locks of the recording, 0.5 s wider, and of the clip's own name. What
    bank.py posted locks from such a meme (meme_entry) is the recording's seconds, so a meme of the recording itself there
    is refused (the reverse). A clip of its own footage needs no index to be heard (footage_file) and renders bare; one
    that overlaps a recording in part is refused with what to write in _sources.json, and so is posting it"""
    import bank
    tmp = Path(mkdtemp())
    root, lib = tmp / "gta", tmp / "library"
    rec, cut = "Grand Theft Auto VI_20261205130000", "Grand Theft Auto VI_20261205125500"   # 12:50-13:00, 12:52-12:55
    own, part = "Grand Theft Auto VI_20261205120000", "Grand Theft Auto VI_20261205130100"  # 11:59-12:00, 12:58-13:01
    for d in (root / "input", root / "marked", lib / rec):
        d.mkdir(parents=True)
    (root / "input" / f"{rec}.webm").write_bytes(b"x")
    for name in (cut, own, part):
        (root / "marked" / f"{name}.webm").write_bytes(b"x")
    folders = (root / "input", root / "marked")

    def rec_index(segs):
        (lib / rec / "index.json").write_text(json.dumps({
            "video": {"stem": rec, "path": str(root / "input" / f"{rec}.webm")}, "profile": {"name": "gta6"}, "every": 6.0,
            "sheets": [{"t": 222.0, "notable": "Jason walks past a car."}],
            "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k == "cutscene"} for k, a, b in segs]}),
            encoding="utf-8")
    posted = lambda *spans: {"shorts": [{"name": "old", "status": "posted", "spans": [list(s) for s in spans]}]}
    got, errors = {}, {}
    with Lengths({f"{rec}.webm": 600.0, f"{cut}.webm": 180.0, f"{own}.webm": 60.0, f"{part}.webm": 180.0}):
        rec_index([("driving", 0.0, 600.0)])
        src, view = meme_short.source_and_index(cut, lib=lib, folders=folders, root=root)
        s = spec(recording=cut)                                          # the clip's 100-109 s: the recording's 220-229 s
        got["free"] = meme_short.footage_problems(s, view, {"shorts": []}, [])
        got["on_rec"] = meme_short.footage_problems(s, view, posted([rec, 229.2, 229.4]), [])
        got["own_name"] = meme_short.footage_problems(s, view, posted([cut, 105.0, 106.0]), [])
        got["never"] = meme_short.footage_problems(s, view, {"shorts": []}, [{"id": "n1", "video": rec, "start_s": 229.3,
                                                                              "end_s": 231.0, "why": ["a body"]}])
        rec_index([("driving", 0.0, 229.8), ("cutscene", 229.8, 260.0), ("driving", 260.0, 600.0)])
        _, labelled = meme_short.source_and_index(cut, lib=lib, folders=folders, root=root)
        got["label"] = meme_short.footage_problems(s, labelled, {"shorts": []}, [])
        folder = tmp / "shorts" / "cut-meme"
        folder.mkdir(parents=True)
        (folder / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", "spec": s, "source": str(src)}),
                                                  encoding="utf-8")
        locks = bank.meme_entry(folder, root)["shown"]
        rec_index([("driving", 0.0, 600.0)])
        _, whole = meme_short.source_and_index(rec, lib=lib, folders=folders, root=root)
        got["reverse"] = meme_short.footage_problems(spec(recording=rec, from_s=225.0, to_s=234.0, motion_s=225.5,
                                                          punchline_s=229.0, reaction_end_s=233.0),
                                                     whole, posted(*locks), [])
        own_src, own_idx = meme_short.source_and_index(own, lib=lib, folders=folders, root=root)
        heard = meme_short.footage_file(own, lib=lib, folders=folders)
        for name, call in (("part", lambda: meme_short.source_and_index(part, lib=lib, folders=folders, root=root)),
                           ("post_part", lambda: bank.meme_entry(part_folder(tmp, root, part, spec), root))):
            try:
                call()
                errors[name] = None
            except (meme_short.MemeError, bank.BankError) as e:
                errors[name] = str(e)
    o = view.get("origin") or {}
    return (src == root / "marked" / f"{cut}.webm" and (o.get("recording"), o.get("from_s"), o.get("pad_s")) == (rec, 120.0, 0.5)
            and view["video"]["stem"] == cut and view["sheets"][0]["t"] == 102.0 and view["segments"][0]["end_s"] == 480.0
            and got["free"] == [] and got["label"] and "not clean" in got["label"][0]
            and all(any("already used" in p for p in got[k]) for k in ("on_rec", "own_name"))
            and any("never shows n1" in p for p in got["never"])
            and locks == [[rec, 219.5, 229.5]] and any("already used" in p for p in got["reverse"])
            and own_src == heard == root / "marked" / f"{own}.webm" and own_idx["segments"] is None and "origin" not in own_idx
            and all(e and "_sources.json" in e for e in errors.values())), (got, locks, o, errors)


@check
def meme_locks_are_matched_by_gameplay_time_whatever_file_they_name():
    """Dec 14 (Gemini #3, #4): what render's and find's footage checks read (lock_inputs: _used_footage.json and the
    bank's never-shown list, from the files) is matched by gameplay time, not by file name. A lock written under a saved
    clip's own name (its 105-106 s: the recording's 225-226 s) blocks a meme of the recording there, and the finder skips
    that moment; a moment the bank never shows under the clip's name blocks the recording at the same gameplay; the
    recording's other seconds stay free. And the reverse: a lock on the recording blocks a meme of the clip, even when
    the clip is checked bare (not indexed: its own name only)"""
    rec, cut = "Grand Theft Auto VI_20261205130000", "Grand Theft Auto VI_20261205125500"   # 12:50-13:00, 12:52-12:55
    funny = "Jason punches a man in the street."
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{rec}.webm": 600.0, f"{cut}.webm": 180.0}):
        root = Path(tmp) / "gta"
        lib = root / "library"
        for d in (root / "input", root / "marked", root / "shorts", root / "bank", lib / rec):
            d.mkdir(parents=True)
        (root / "input" / f"{rec}.webm").write_bytes(b"x")
        (root / "marked" / f"{cut}.webm").write_bytes(b"x")
        (lib / rec / "index.json").write_text(json.dumps({
            "video": {"stem": rec, "path": str(root / "input" / f"{rec}.webm")}, "profile": {"name": "gta6"},
            "every": 6.0, "sheets": [{"t": 222.0, "notable": funny}, {"t": 402.0, "notable": funny}],
            "segments": [{"start_s": 0.0, "end_s": 600.0, "activity": "on_foot", "never_use": False}]}), encoding="utf-8")
        (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": [
            {"name": "old", "status": "posted", "spans": [[cut, 105.0, 106.0]]}]}), encoding="utf-8")
        (root / "bank" / "content_bank.json").write_text(json.dumps({"moments": [], "never_used": [
            {"id": "n1", "video": cut, "start_s": 150.0, "end_s": 151.0, "why": ["a body"]}]}), encoding="utf-8")
        used, never = meme_short.lock_inputs(root=root, lib=lib)
        idx = json.loads((lib / rec / "index.json").read_text(encoding="utf-8"))
        at = lambda a: spec(recording=rec, from_s=a, to_s=a + 9.0, motion_s=a + 0.5, punchline_s=a + 4.0,
                            reaction_end_s=a + 8.0)
        got = {"locked": meme_short.footage_problems(at(220.0), idx, used, never),
               "never": meme_short.footage_problems(at(265.0), idx, used, never),
               "free": meme_short.footage_problems(at(400.0), idx, used, never),
               "found": [c["at_s"] for c in meme_short.find_candidates({rec: idx}, used, never)]}
        # the reverse: a lock on the recording, a meme of the clip checked bare (its own name only)
        (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": [
            {"name": "old", "status": "posted", "spans": [[rec, 225.0, 226.0]]}]}), encoding="utf-8")
        used, never = meme_short.lock_inputs(root=root, lib=lib)
        bare = {"video": {"stem": cut, "path": str(root / "marked" / f"{cut}.webm")}, "profile": {"name": "gta6"},
                "sheets": [], "segments": None, "every": 6.0}
        got["reverse"] = meme_short.footage_problems(spec(recording=cut), bare, used, never)
    return (any("already used" in p for p in got["locked"]) and any("never shows n1" in p for p in got["never"])
            and got["free"] == [] and got["found"] == [402.0]
            and any("already used" in p for p in got["reverse"])), got


MM_REC, MM_CUT = "Grand Theft Auto VI_20261205130000", "Grand Theft Auto VI_20261205125500"  # 12:50-13:00, 12:52-12:55
MM_CUT2, MM_PART = "Grand Theft Auto VI_20261205125700", "Grand Theft Auto VI_20261205130030"  # 12:56-12:57, 12:57:30-
MM_OWN = "Grand Theft Auto VI_20261205120000"                                                # 11:59-12:00


def mm_index(lib, stem, video, segs):
    """lib\\stem\\index.json of `video`: segs [(activity, from, to)]."""
    (lib / stem).mkdir(parents=True, exist_ok=True)
    (lib / stem / "index.json").write_text(json.dumps({
        "video": {"stem": stem, "path": str(video)}, "profile": {"name": "gta6"}, "every": 6.0, "sheets": [],
        "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k == "cutscene"} for k, a, b in segs]}),
        encoding="utf-8")


@check
def an_indexed_saved_clip_follows_its_new_place():
    """Dec 14 (Gemini #2): source_and_index returned a saved clip's own index (made by bank.py build when it was its own
    footage) before placing it, so a clip that has since become a cut (its recording copied to input, or the owner's
    _sources.json line) was checked as its own footage, under its own name only. A file in marked is placed first now:
    its own index is used only while it is its own footage; once a cut, it gets the recording's index in its seconds and
    its origin"""
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{MM_REC}.webm": 600.0, f"{MM_CUT}.webm": 180.0,
                                                         f"{MM_OWN}.webm": 60.0}):
        root = Path(tmp)
        lib = root / "library"
        for d in ("input", "marked"):
            (root / d).mkdir()
        for stem in (MM_CUT, MM_OWN):
            (root / "marked" / f"{stem}.webm").write_bytes(b"x")
            mm_index(lib, stem, root / "marked" / f"{stem}.webm", [("driving", 0.0, 180.0)])
        folders = (root / "input", root / "marked")
        place = lambda stem: meme_short.source_and_index(stem, lib=lib, folders=folders, root=root)[1]
        before = {s: place(s).get("origin") for s in (MM_CUT, MM_OWN)}
        (root / "input" / f"{MM_REC}.webm").write_bytes(b"x")                        # its recording is copied to input
        mm_index(lib, MM_REC, root / "input" / f"{MM_REC}.webm", [("driving", 0.0, 600.0)])
        (root / "marked" / "_sources.json").write_text(json.dumps({f"{MM_OWN}.webm": {"recording": MM_REC,
                                                                                         "from_s": 30.0}}),
                                                       encoding="utf-8")                # the owner places the other
        after = {s: place(s) for s in (MM_CUT, MM_OWN)}
    got = {k: (v.get("origin") or {}) for k, v in after.items()}
    return (before == {MM_CUT: None, MM_OWN: None}
            and (got[MM_CUT].get("recording"), got[MM_CUT].get("from_s"), got[MM_CUT].get("by")) == (MM_REC, 120.0, "names")
            and after[MM_CUT]["segments"][0]["end_s"] == 480.0
            and (got[MM_OWN].get("recording"), got[MM_OWN].get("from_s"), got[MM_OWN].get("by")) == (MM_REC, 30.0, "owner")
            ), (before, got)


class CheckedStand(Stand):
    """Stand-ins whose index_of is marked mode's own (meme_short.source_and_index) and whose render runs render's footage
    checks (lock_inputs and footage_problems over root's files) before its stand-in render."""

    def __init__(self, durations, spike_at, root, lib):
        super().__init__(durations, spike_at)
        self.root, self.lib, self.measured, self.seen = root, lib, [], {}

    def measure(self, path, a, seconds):
        self.measured.append(Path(path).name)
        return super().measure(path, a, seconds)

    def index_of(self, path):
        return meme_marked.Tools.index_of(self, path)

    def render(self, spec, folder, source, idx):
        self.seen[Path(source).name] = idx
        used, never = meme_short.lock_inputs(root=self.root, lib=self.lib)
        stop = meme_short.footage_problems(spec, idx, used, never)
        if stop:
            raise meme_short.MemeError("the footage fails the kept checks, nothing was rendered:\n  " + "\n  ".join(stop))
        return super().render(spec, folder, source, idx)


@check
def marked_mode_checks_a_cut_as_its_recording_and_never_makes_a_clip_with_no_origin():
    """Dec 14 (Gemini #1, #12): marked mode took a saved clip's index under its own name only, so a cut of a recording was
    checked bare (no index labels; locks under its own name), a clip that is a recording in input never got that
    recording's index, and a clip with no origin was made READY. Tools.index_of goes through
    meme_short.source_and_index now: a cut is checked with its recording's index in its seconds (a cutscene there blocks
    it) and with the recording's locks (a lock on the recording blocks it); the clip that is the recording gets the
    recording's index; a clip with no origin is listed as failed with what to write in _sources.json, never READY, and
    is not measured. Marked mode otherwise is as it was (the clip's last 25 s)"""
    names = {MM_REC: 600.0, MM_CUT: 180.0, MM_CUT2: 60.0, MM_PART: 180.0}
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{k}.webm": v for k, v in names.items()}):
        root = Path(tmp)
        paths = marked_paths(root)
        lib = root / "library"
        (root / "shorts").mkdir(exist_ok=True)
        (paths.input / f"{MM_REC}.webm").write_bytes(b"x")
        for stem in (MM_REC, MM_CUT, MM_CUT2, MM_PART):                  # MM_REC: the recording copied to marked too
            (paths.clips / f"{stem}.webm").write_bytes(b"x")
        mm_index(lib, MM_REC, paths.input / f"{MM_REC}.webm",           # a cutscene at the cut's 150-180 s
                 [("driving", 0.0, 270.0), ("cutscene", 270.0, 300.0), ("driving", 300.0, 600.0)])
        (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": [          # MM_CUT2's 45-55 s
            {"name": "old", "status": "posted", "spans": [[MM_REC, 405.0, 415.0]]}]}), encoding="utf-8")
        tools = CheckedStand({f"{k}.webm": v for k, v in names.items()},
                             {f"{MM_REC}.webm": 590.0, f"{MM_CUT}.webm": 170.0, f"{MM_CUT2}.webm": 50.0,
                              f"{MM_PART}.webm": 170.0}, root, lib)
        real = index.LIBRARY
        index.LIBRARY = lib
        try:
            quiet_run(paths, datetime(2026, 12, 5, 14, 0), tools)
        finally:
            index.LIBRARY = real
        rec = {e.get("file"): e for e in meme_marked.read_record(paths.record)["items"]}
    st = lambda stem: (rec.get(f"{stem}.webm") or {}).get("status")
    why = lambda stem: (rec.get(f"{stem}.webm") or {}).get("reason") or ""
    same = tools.seen.get(f"{MM_REC}.webm") or {}
    return (st(MM_CUT) == "failed" and "not clean" in why(MM_CUT) and st(MM_CUT2) == "failed"
            and "already used" in why(MM_CUT2) and st(MM_PART) == "failed" and "_sources.json" in why(MM_PART)
            and f"{MM_PART}.webm" not in tools.measured and st(MM_REC) == "rendered"
            and same.get("segments") is not None and (same.get("origin") or {}).get("recording") == MM_REC), (
        {k: (st(k), why(k)[:300]) for k in names}, tools.measured, {k: (v or {}).get("origin") for k, v in tools.seen.items()})


@check
def marked_mode_a_lock_under_a_saved_clips_name_blocks_the_recording():
    """Dec 14 (the reverse of the marked-mode lock check): a lock written under a saved clip's own name (its 36-56 s:
    the recording's 575-595 s) blocks a marked-mode Short of the recording's copy in marked at the same gameplay (its
    last 25 s, the punch at 590 s), as render's checks read the locks matched by gameplay time"""
    clip = "Grand Theft Auto VI_20261205125959"                       # 60 s: 12:58:59-12:59:59, the recording's 539-599 s
    names = {MM_REC: 600.0, clip: 60.0}
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{k}.webm": v for k, v in names.items()}):
        root = Path(tmp)
        paths = marked_paths(root)
        lib = root / "library"
        (root / "shorts").mkdir(exist_ok=True)
        (paths.input / f"{MM_REC}.webm").write_bytes(b"x")
        for stem in (MM_REC, clip):                                     # MM_REC: the recording copied to marked too
            (paths.clips / f"{stem}.webm").write_bytes(b"x")
        mm_index(lib, MM_REC, paths.input / f"{MM_REC}.webm", [("driving", 0.0, 600.0)])
        (root / "shorts" / "_used_footage.json").write_text(json.dumps({"shorts": [
            {"name": "old", "status": "posted", "spans": [[clip, 36.0, 56.0]]}]}), encoding="utf-8")
        tools = CheckedStand({f"{k}.webm": v for k, v in names.items()},
                             {f"{MM_REC}.webm": 590.0, f"{clip}.webm": 50.0}, root, lib)
        real = index.LIBRARY
        index.LIBRARY = lib
        try:
            quiet_run(paths, datetime(2026, 12, 5, 14, 0), tools)
        finally:
            index.LIBRARY = real
        rec = {e.get("file"): e for e in meme_marked.read_record(paths.record)["items"]}
    got = rec.get(f"{MM_REC}.webm") or {}
    return (got.get("status") == "failed" and "already used" in (got.get("reason") or "")), (
        {k: (e.get("status"), (e.get("reason") or "")[:300]) for k, e in rec.items()})


@check
def gemini_6_a_meme_of_a_cut_outside_marked_or_with_a_relative_source_locks_its_recording():
    """Dec 14 (Gemini #6): bank.py posted of a meme (meme_entry, saved_clip_place) placed only a "source" directly in
    root's marked folder, so a source written relative to root ("marked\\X.webm") and a cut elsewhere that the
    owner's _sources.json places locked the clip's own seconds instead of its recording's; source_and_index skipped
    such a cut the same way (checked bare, under its own name). A relative source is read from root, and a file the
    _sources.json beside it lists is placed wherever it is"""
    import bank
    rec, cut = MM_REC, MM_CUT                                            # 12:50-13:00; 12:52-12:55 (from 120 s)
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{rec}.webm": 600.0, f"{cut}.webm": 180.0}):
        root = Path(tmp) / "gta"
        lib = root / "library"
        samples = root / "shorts" / "_samples"
        for d in (root / "input", root / "marked", samples):
            d.mkdir(parents=True)
        (root / "input" / f"{rec}.webm").write_bytes(b"x")
        (root / "marked" / f"{cut}.webm").write_bytes(b"x")
        (samples / "sample.mp4").write_bytes(b"x")
        (samples / "_sources.json").write_text(json.dumps({"sample.mp4": {"recording": rec, "from_s": 300.0}}),
                                               encoding="utf-8")
        mm_index(lib, rec, root / "input" / f"{rec}.webm", [("driving", 0.0, 600.0)])

        def meme(name, recording, source):
            folder = root / "shorts" / name
            folder.mkdir()
            (folder / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", "spec": spec(recording=recording),
                                                                  "source": source}), encoding="utf-8")
            return bank.meme_entry(folder, root)["shown"]
        got = {"relative": meme("rel", cut, f"marked\\{cut}.webm"),
               "elsewhere": meme("else", "sample", str(samples / "sample.mp4")),
               "index": (meme_short.source_and_index("sample", source=samples / "sample.mp4", lib=lib,
                                                     root=root)[1].get("origin") or {})}
    o = got["index"]
    return (got["relative"] == [[rec, 219.5, 229.5]] and got["elsewhere"] == [[rec, 400.0, 409.0]]
            and (o.get("recording"), o.get("from_s"), o.get("by")) == (rec, 300.0, "owner")), got


@check
def gemini_10_odd_names_and_lengths_are_none_never_a_crash():
    """Dec 14 (Gemini #10): meme_marked.stamp_of raised ValueError on a name whose 14 digits are no real date and time
    (_20261399250000), so one odd file ended a whole run; it is None now (no time in the name), as import_ps5's is.
    saved_clips.duration_of, for real (ffprobe, not mocked): a tiny real video's length, and None for a broken file;
    and an ffprobe answer that is no finite length above 0 ("inf", "nan", "0") is None (inf was taken as a length)"""
    import saved_clips
    got = {}
    try:
        got["odd"] = meme_marked.stamp_of("Grand Theft Auto VI_20261399250000.webm")
    except ValueError as e:
        got["odd"] = f"ValueError: {e}"
    got["good"] = meme_marked.stamp_of("Grand Theft Auto VI_20261205130000.webm")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        video = tmp / "tiny.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:d=2:r=5", "-c:v", "libx264",
                        "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True)
        (tmp / "broken.webm").write_bytes(b"not a video at all")
        got["tiny"] = saved_clips.duration_of(video)
        got["broken"] = saved_clips.duration_of(tmp / "broken.webm")

        class Answer:                    # ffprobe's answer only: the file is real, its stated length isn't
            def __init__(self, text):
                self.stdout = text

        real = saved_clips.subprocess
        for text in ("inf", "nan", "0"):
            (tmp / f"{text}.webm").write_bytes(text.encode())
            saved_clips.subprocess = type("Fake", (), {"run": staticmethod(lambda *a, said=text, **k: Answer(said))})
            try:
                got[text] = saved_clips.duration_of(tmp / f"{text}.webm")
            finally:
                saved_clips.subprocess = real
    return (got["odd"] is None and got["good"] == datetime(2026, 12, 5, 13, 0) and got["tiny"] is not None
            and abs(got["tiny"] - 2.0) < 0.3 and got["broken"] is None
            and all(got[t] is None for t in ("inf", "nan", "0"))), got


def part_folder(tmp, root, part, make):
    """A meme's folder made from the saved clip `part` (meme.json with its spec and source), for posting."""
    folder = Path(tmp) / "shorts" / "part-meme"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / meme_short.LOG_NAME).write_text(json.dumps({"mode": "meme", "spec": make(recording=part),
                                                          "source": str(Path(root) / "marked" / f"{part}.webm")}),
                                              encoding="utf-8")
    return folder


@check
def event_music_ducks_under_every_showing_of_a_line():
    """short_heard() of an event lists each line every time it is heard: in the cold open, at 1x, in the 0.5x replay
    (twice as long) and after it; a fast part is silent and hears none. The music bed is 20 dB under the game in the cold
    open's line and the replay's, 12 dB between lines and in the fast part. A dialogue's short_heard is as on main"""
    got = meme_short.short_heard(event())
    spans = sorted((round(h["from_s"], 3), round(h["to_s"], 3)) for h in got)
    want = [(0.5, 1.0), (1.3, 3.0), (22.0, 24.0), (33.3, 34.0), (35.6, 37.0), (37.0, 39.0)]
    gain = {t: round(meme_short.music_gain_db(t, got), 2) for t in (0.75, 36.0, 10.0, 18.0)}
    talk_heard = meme_short.short_heard(talk())
    return (spans == want and gain == {0.75: -20.0, 36.0: -20.0, 10.0: -12.0, 18.0: -12.0}
            and [(round(h["from_s"], 3), round(h["to_s"], 3)) for h in talk_heard] == [(0.3, 2.0), (16.5, 18.5)]), \
        (spans, gain, talk_heard)


def event_looks(s, idx=None, answer=None, gore=None):
    """vision_checks on an event with stand-in safety looks: (problems, flags, the spans looked at once a second, the
    spans the first-7-s gore look got). answer(t) gives a sheet's answers at t; gore(spans) the gore hits."""
    looked, first = [], []

    class FakeChecker:
        calls, cached, seconds, model = 0, 0, 0.0, "fake"

        def __init__(self, *a, **k):
            pass

        def look(self, path, a, b, every, folder):
            looked.append((round(a, 3), round(b, 3)))
            return [safety_sheet(float(t), **(answer(t) if answer else {"note": "Player drives."}))
                    for t in range(int(math.ceil(a)), int(math.ceil(b)))]

        def unload(self, model):
            pass

    def fake_gore(checker, rec, path, spans, work):
        first.append([(round(a, 3), round(b, 3)) for a, b in spans])
        return list(gore(spans)) if gore else []
    keep = safety.Checker, safety.gore_in
    safety.Checker, safety.gore_in = FakeChecker, fake_gore
    try:
        idx = idx or {"video": {"path": "x.webm", "stem": "x"}, "profile": {"name": "gta6"}, "sheets": [], "every": 1.0}
        with tempfile.TemporaryDirectory() as d:
            out, flags, _ = meme_short.vision_checks(s, idx, Path(d))
    finally:
        safety.Checker, safety.gore_in = keep
    return out, flags, looked, first


@check
def event_safety_looks_at_every_shown_second_and_only_those():
    """Rule 9 over an event: the safety question looks once a second at every stretch the Short shows (parts, cold open,
    replay, merged) and not at a stretch cut between parts. The index's labels and the records too: a phone on screen
    in the cut stretch passes, the same phone with no cut, or inside the fast part, is refused; posted footage or a
    never-shown moment only in the cut stretch passes, inside a part or the cold open's seconds it is refused"""
    gap = ev_part(2, from_s=134.0)
    gap["recording"] = "rec"
    plain = event(recording="rec")
    _, _, looked, _ = event_looks(gap)

    def foot(s, segs=(("on_foot", 0.0, 200.0),), used=None, never=()):
        idx = {"video": {"stem": "rec", "path": "rec.webm"}, "profile": {"name": "gta6"},
               "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k == "phone"} for k, a, b in segs]}
        return meme_short.footage_problems(s, idx, used or {"shorts": []}, list(never))
    phone_gap = (("on_foot", 0.0, 132.6), ("phone", 132.6, 133.4), ("on_foot", 133.4, 200.0))
    phone_fast = (("on_foot", 0.0, 120.0), ("phone", 120.0, 121.0), ("on_foot", 121.0, 200.0))
    posted = lambda a, b: {"shorts": [{"name": "p", "status": "posted", "spans": [["rec", a, b]]}]}
    never = lambda a, b: [{"id": "n1", "video": "rec", "start_s": a, "end_s": b, "why": ["blood"]}]
    got = {"phone in the cut": foot(gap, phone_gap), "phone, no cut": foot(plain, phone_gap),
           "phone in the fast part": foot(gap, phone_fast), "posted in the cut": foot(gap, used=posted(132.2, 133.8)),
           "posted in a part": foot(gap, used=posted(146.0, 147.0)), "never in the cut": foot(gap, never=never(132.2, 133.8)),
           "never in the cold open": foot(gap, never=never(144.0, 144.5))}
    passes = ("phone in the cut", "posted in the cut", "never in the cut")
    return (looked == [(100.0, 132.0), (134.0, 148.0)]
            and all(not got[k] if k in passes else bool(got[k]) for k in got)), (looked, got)


@check
def event_blood_in_the_first_7_s_is_found_through_the_cold_open():
    """The first 7 s of an event are its cold open and what follows it at each part's speed: the 40.4 s event's are
    143.8-144.8 (the payoff) and 100-106; with no cold open and 3x parts they are 100-114 and 114-121. Blood at the
    payoff (144.5 s) blocks the event with a cold open ("in the first 7 s"), and not the same event without one (the
    payoff is then 32 s in)"""
    blood = lambda spans: [(144.5, 145.0, "blood on screen")] if any(a <= 144.5 <= b for a, b in spans) else []
    out, _, _, first = event_looks(event(), gore=blood)
    out_plain, _, _, _ = event_looks(event(cold_open=None), gore=blood)
    fast = event(cold_open=None)
    fast["parts"][0]["speed"] = 3
    spans_fast = meme_short.first_spans(fast)
    return (first == [[(143.8, 144.8), (100.0, 106.0)]] and any("first 7 s" in o for o in out)
            and not any("first 7 s" in o for o in out_plain)
            and [(round(a, 3), round(b, 3)) for a, b in spans_fast] == [(100.0, 114.0), (114.0, 121.0)]), \
        (first, out, out_plain, spans_fast)


@check
def event_never_shown_pairs_a_child_and_shooting_across_parts():
    """The never-shown rule reads the whole event: a child seen in part 1 and shooting in part 3 are never shown together.
    The index's line about a child counts when its seconds are shown, not when they are cut between two parts"""
    gap = ev_part(2, from_s=134.0)
    answer = lambda t: ({"note": "A child stands by the road."} if 104 <= t < 105 else
                        {"note": "Gunfire.", "shooting": True} if 140 <= t < 141 else {"note": "Player drives."})
    shots = lambda t: {"note": "Gunfire.", "shooting": True} if 140 <= t < 141 else {"note": "Player drives."}
    idx = lambda t: {"video": {"path": "x.webm", "stem": "x"}, "profile": {"name": "gta6"}, "every": 1.0,
                     "sheets": [{"t": t, "notable": "A child stands by the road."}]}
    across, _, _, _ = event_looks(gap, answer=answer)
    cut_line, _, _, _ = event_looks(gap, idx=idx(132.5), answer=shots)
    shown_line, _, _, _ = event_looks(gap, idx=idx(104.0), answer=shots)
    child = lambda out: any("never shown" in o and "child" in o for o in out)
    return child(across) and not child(cut_line) and child(shown_line), (across, cut_line, shown_line)


def tiny_event(src):
    """A 5 s event-shaped spec for the graph alone (rule 1 would refuse it): a 0.5 s cold open of 3.0-3.5, 1-2 s at 1x,
    2-6 s at 4x (1 s), 6-7 s at 0.5x (2 s) and a 0.5 s freeze"""
    return event(recording=str(src), from_s=1.0, to_s=7.0, motion_s=3.1, punchline_s=6.5, reaction_end_s=None, heard=[],
                 parts=[{"from_s": 1.0, "to_s": 2.0}, {"from_s": 2.0, "to_s": 6.0, "speed": 4},
                        {"from_s": 6.0, "to_s": 7.0, "speed": 0.5, "hold_s": 0.5}],
                 cold_open={"from_s": 3.0, "to_s": 3.5})


def wav_levels(path, spans):
    """{(a, b): (RMS dBFS, zero crossings a second)} of the left channel of a 16-bit WAV."""
    import wave
    with wave.open(str(path)) as w:
        rate, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    vals = struct.unpack(f"<{len(raw) // 2}h", raw)[::ch]
    out = {}
    for a, b in spans:
        part = vals[int(a * rate):int(b * rate)]
        rms = math.sqrt(sum(v * v for v in part) / max(1, len(part)))
        cross = sum(1 for x, y in zip(part, part[1:]) if (x < 0) != (y < 0))
        out[(a, b)] = (round(20 * math.log10(max(rms, 1e-9) / 32768), 1), round(cross / 2 / (b - a)))
    return out


@check
def event_graph_plays_slow_fast_and_held_parts_with_their_sound():
    """A real render of an event's graph (event_inputs and event_graph, as render() runs them) on a made-up video whose
    moving bar says which second each frame shows: the cold open shows 3.1 s at 0.1 s, the 1x part 1.2 s at 0.7 s, the
    4x part 4.0 s at 2.0 s, the 0.5x part 6.25 s at 3.0 s; the 0.5 s freeze repeats the last frame; 150 frames in all.
    The sound: the 440 Hz tone at 1x, 220 Hz in the slow part (an octave down), silent in the fast part and the freeze"""
    tmp = Path(mkdtemp())
    src = made_up(tmp, bar=True)
    s = tiny_event(src)
    work = tmp / "work"
    work.mkdir()
    (work / "captions.ass").write_text(meme_short.ass_document(s, 640, 360), encoding="utf-8")
    meme_short.shutil.copy(meme_short.FONT_FILE, work / meme_short.FONT_FILE.name)
    total = meme_short.timeline(s)["frames"]
    meme_short.ex.ffmpeg([*meme_short.event_inputs(s, src), "-filter_complex", meme_short.event_graph(s, 640, 360),
                          "-map", "[v]", "-frames:v", total, "-r", 30, "-c:v", "libx264", "-preset", "ultrafast", "-crf",
                          "10", "-an", "picture.mp4", "-map", "[a]", "-c:a", "pcm_s16le", "-ar", 48000, "-ac", "2",
                          "game.wav"], cwd=work)
    v = work / "picture.mp4"
    n = int(meme_short.ex.stream_of(meme_short.ex.probe(v), "video").get("nb_frames") or 0)

    def source_second(t):
        raw = gray(v, t)
        xs = [x for x in range(1080) if raw[960 * 1080 + x] >= 235]
        return round(min(xs) / (1080 / 640) / BAR_PX_S, 3) if xs else None
    at = {t: source_second(t) for t in (0.1, 0.7, 2.0, 3.0, 134 / 30, 140 / 30, 149 / 30)}
    want = {0.1: 3.1, 0.7: 1.2, 2.0: 4.0, 3.0: 6.25}
    near = all(at[t] is not None and abs(at[t] - w) <= 1.5 / 30 for t, w in want.items())
    held = at[134 / 30] is not None and at[140 / 30] == at[134 / 30] == at[149 / 30]
    lv = wav_levels(work / "game.wav", [(0.05, 0.45), (0.6, 1.4), (1.55, 2.45), (2.6, 4.4), (4.55, 4.95)])
    sound = (lv[(0.05, 0.45)][0] > -30 and lv[(0.6, 1.4)][0] > -30 and abs(lv[(0.6, 1.4)][1] - 440) <= 22
             and lv[(1.55, 2.45)][0] < -80 and lv[(2.6, 4.4)][0] > -30 and abs(lv[(2.6, 4.4)][1] - 220) <= 11
             and lv[(4.55, 4.95)][0] < -80)
    return total == 150 and n == 150 and near and held and sound, (total, n, at, lv)


@check
def event_first_second_is_measured_with_fast_parts_and_freezes_silent():
    """Rule 2 measured on an event (short_series): the Short's own steps, 0.1 s each, 50 for the 5 s graph check's spec;
    the fast part's sound and the freeze's are silent, the freeze's picture still, and the slow part's values each last
    twice as long"""
    tmp = Path(mkdtemp())
    src = made_up(tmp)
    pic, snd = meme_short.short_series(src, tiny_event(src))
    silent = meme_short.SILENT_DB
    return (len(pic) == len(snd) == 50 and all(x == silent for x in snd[15:25]) and all(x == silent for x in snd[45:50])
            and all(x == 0.0 for x in pic[45:50]) and all(pic[i] == pic[i + 1] for i in range(25, 45, 2))
            and all(x > -40 for x in snd[:15])), (len(pic), pic, snd)


@check
@testkit.full
def an_event_renders_end_to_end_with_what_it_showed():
    """A real 40.4 s event through render(): its length to the frame, -14 LUFS under the true-peak limit, the caption in
    the top bar on its first and last frames; meme.json lists every piece's seconds, and what bank.py locks from it holds
    them all"""
    import bank
    tmp = Path(mkdtemp())
    src = made_up(tmp, seconds=150.0, box=True)
    s = event(recording=str(src))
    log = render(tmp, s, source=src)
    m = log["measured"]
    folder = Path(log["short"]).parent
    data = json.loads((folder / meme_short.LOG_NAME).read_text(encoding="utf-8"))
    locks = bank.meme_entry(folder)["shown"]
    held = all(any(v == r and a - 1e-9 <= x and y <= b + 1e-9 for v, a, b in locks) for r, x, y in data["shown"])
    return (abs(m["duration_s"] - 40.4) <= 1 / 30 + 1e-6 and abs(m["lufs"] - (-14.0)) <= 1.0
            and m["true_peak_db"] < safety.TRUE_PEAK_MAX and m["caption"]["ok"]
            and data["shown"] == meme_short.shown_spans(s) and held), (m, data.get("shown"), locks)


@check
def dec15c_the_finder_reads_only_registered_indexes_and_stops_on_a_damaged_one():
    """Review #3: meme_short.py find took every "Grand Theft Auto VI_*" folder of the library that had an index.json: also the
    index of a layout that failed its HUD check, left by a build that was stopped (library.json doesn't name it), and a
    damaged one ended in a traceback. It reads the recordings library.json names, as every other reader does: a damaged
    index of one of those, or a damaged library.json, is an index.StateError (a plain ERROR, exit 2); one nobody
    registered, whole or damaged, is not read; no library is no recordings"""
    good, tried, broken = (f"Grand Theft Auto VI_2026120{n}120000" for n in (1, 2, 3))
    old, got = "GTA_20261119120000", {}
    tmp = Path(mkdtemp())
    for stem in (good, tried, old):
        (tmp / stem).mkdir()
        (tmp / stem / "index.json").write_text(json.dumps({"video": {"stem": stem, "path": str(tmp / f"{stem}.webm")}}),
                                               encoding="utf-8")
    (tmp / broken).mkdir()
    (tmp / broken / "index.json").write_bytes(b'{"video": {"stem"')
    entry = lambda s: {"video": str(tmp / f"{s}.webm"), "index": str(Path(s) / "index.json"), "duration_s": 60.0}
    real, index.LIBRARY = index.LIBRARY, tmp

    def found(case):
        try:
            got[case] = sorted(meme_short.gta6_indexes())
        except index.StateError as e:
            got[case] = "stopped" if "can't be read" in str(e) else str(e)
        except Exception as e:
            got[case] = type(e).__name__
    try:
        found("no library")
        for case, stems in (("two registered", (good, old)), ("a damaged one registered", (good, broken))):
            (tmp / "library.json").write_text(json.dumps({"videos": {s: entry(s) for s in stems}}), encoding="utf-8")
            found(case)
        (tmp / "library.json").write_bytes(b'{"videos": {"Grand')
        found("a damaged library")
    finally:
        index.LIBRARY = real
    return got == {"no library": [], "two registered": [good], "a damaged one registered": "stopped",
                   "a damaged library": "stopped"}, got


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
