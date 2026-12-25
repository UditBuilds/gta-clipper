"""Checks for the topic-to-Short tools (PR 19): the picture tagger (tag_media.py) on made-up model answers, the
picture picker (picker.py) on made-up tags, the facts file and its validator (facts.py), and make_short.py with a
stand-in for the render.

No Ollama, no Rockstar files and no Kokoro are used. ffmpeg makes a few tiny pictures and short videos in a temporary
folder, and stand-ins answer for the vision model and for explainer.py's render.

Each check prints PASS or FAIL with what it tests. A check that raises counts as FAIL (with the error), so a missing
function shows as a failure, not a crash. The last line is RESULT: PASS or FAIL; exit code 0 or 1.

Usage:  python shorttest.py
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import facts
import make_short
import picker
import safety
import tag_media
import testkit

CHECKS = []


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


# --- The tagger ---

ANSWER = {"description": "An airboat crosses a swamp while an alligator watches from the reeds.",
          "main_subject": "Airboat", "subjects": ["Airboat", "alligator", "swamp", "airboat", " reeds. "],
          "setting": ["swamp", "the moon"], "time": "day", "people": ["man"], "focus_x": 325, "focus_y": 600}
PLACE = "GTAVI_Screenshots/Places/Grassrivers/Grassrivers_01.jpg"
PERSON = "GTAVI_Screenshots/People/Jason and Lucia/Jason_and_Lucia_01.jpg"
VIDEO = "GTAVI_Videos/Lucia_Caminos_Video_Clip.mp4"


class FakeOllama:
    """Stands in for vlm's calls to Ollama."""
    unloaded = 0

    def check_ollama(self, model):
        return {"digest": "x", "capabilities": ["vision"], "loaded": []}

    def model_memory(self, model):
        return None

    def unload(self, model):
        self.unloaded += 1


def make_media(root):
    """Two 64x36 pictures and a 1 s video where the tagger looks for them."""
    for rel, colour in ((PLACE, "green"), (PERSON, "red")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={colour}:s=64x36", "-frames:v", "1",
                        str(root / rel)], check=True)
    (root / VIDEO).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=blue:s=64x64:r=10", "-t", "1",
                    "-pix_fmt", "yuv420p", str(root / VIDEO)], check=True)


NO_TEXT = {"words_seen": [], "big_text": False, "logo": False, "rating_card": False}


def tag_run(root, calls, answers=None, text=NO_TEXT, text_calls=None, **flags):
    """One run of the tagger on root with a stand-in model. calls collects the frames it was asked to tag, and
    text_calls the frames it was asked about text and logos on. text is its answer to every one of those."""
    def ask(model, jpeg, capabilities, what="tags"):
        if what == "text":
            if text_calls is not None:
                text_calls.append(Path(jpeg).name)
            return tag_media.parse_text(json.dumps(text)), 0.1
        calls.append(Path(jpeg).name)
        answer = (answers or {}).get(len(calls), ANSWER)
        return tag_media.parse_answer(json.dumps(answer)), 0.1
    args = argparse.Namespace(**{"root": root, "model": "fake-model", "force": False, "only": None, "sheet": False,
                                 "out": None, "long_side": 64, **flags})
    lines = []
    code = tag_media.run(args, log=lines.append, ask=ask, ollama=FakeOllama())
    return code, lines


@check
def tagger_cleans_the_models_answer():
    """the model's answer is tidied: tags lowercase and without repeats, a setting that isn't on the list dropped,
    and its 0-1000 focus becomes 0-1"""
    tags = tag_media.parse_answer(json.dumps(ANSWER))
    return (tags["subjects"] == ["airboat", "alligator", "swamp", "reeds"] and tags["main_subject"] == "airboat"
            and tags["setting"] == ["swamp"] and tags["people"] == ["man"] and tags["focus"] == [0.33, 0.6]
            and tags["time"] == "day")


@check
def tagger_refuses_an_answer_it_cant_use():
    """an answer that isn't JSON, has no subjects, or has no focus number is refused, so the file stays untagged
    instead of getting made-up tags"""
    return all(raises(ValueError, tag_media.parse_answer, text) for text in
               ("not json", json.dumps({**ANSWER, "subjects": []}), json.dumps({**ANSWER, "focus_x": "left"}),
                json.dumps([1, 2])))


@check
def region_and_names_come_from_the_folder():
    """the region is the Places folder; a People folder (or a video's file name) gives the character; a name is kept
    only when the model saw that kind of person (no woman seen: no Lucia)"""
    facts = tag_media.folder_facts
    return (facts(PLACE) == {"region": "Grassrivers", "character": None}
            and facts(PERSON) == {"region": None, "character": "jason and lucia"}
            and facts(VIDEO) == {"region": None, "character": "lucia caminos"}
            and facts("GTAVI_Videos/GTAVI_Official_Cover_Art_Landscape.mp4") == {"region": None, "character": None}
            and tag_media.names_for("jason and lucia", ["man"]) == ["Jason"]
            and tag_media.names_for("jason and lucia", ["man", "woman"]) == ["Jason", "Lucia"]
            and tag_media.names_for("lucia caminos", ["man"]) == [] and tag_media.names_for(None, ["man"]) == [])


@check
def type_shape_and_group_come_from_the_file():
    """a file's type is its top folder (cover art is key art wherever it is), its shape is its size (2160x4800 is
    phone, 2160x3840 portrait, 3840x2160 landscape), and the six cuts of one wallpaper share a group, with or
    without logos, while every screenshot is its own"""
    wall = "GTAVI_Artwork_Wallpapers/"
    kind, group = tag_media.media_type, tag_media.group_of
    return (kind(PLACE) == "screenshot" and kind(VIDEO) == "video loop"
            and kind(wall + "Boobie_Ike/Boobie_Ike_phone.jpg") == "wallpaper"
            and kind(wall + "Official_Cover_Art/Official_Cover_Art_square.jpg") == "key art"
            and kind("GTAVI_Videos/GTAVI_Official_Cover_Art_Landscape.mp4") == "key art"
            and kind("GTAVI_Ultimate_Edition_Benefits/ULTIMATE_EDITION_01.jpg") == "edition"
            and kind("GTAVI_Vintage_Vice_City_Pack/VINTAGE_VICE_CITY_PACK_01.jpg") == "edition"
            and [tag_media.shape_of(*s) for s in ((2160, 4800), (2160, 3840), (2160, 2160), (3840, 3840), (3840, 2160),
                                                  (5120, 2160))]
            == ["phone", "portrait", "square", "square", "landscape", "ultrawide"]
            and group(wall + "Jason_and_Lucia_01/Jason_and_Lucia_01_phone.jpg")
            == group(wall + "Jason_and_Lucia_01_With_Logos/Jason_and_Lucia_01_With_Logos_square.jpg")
            == wall + "Jason_and_Lucia_01"
            and group(PLACE) == PLACE
            and tag_media.folder_facts(wall + "Postcards/Mount_Kalaga_National_Park/x_phone.jpg")["region"]
            == "Mount Kalaga National Park"
            and tag_media.folder_facts(wall + "Jason_Lucia_Motel/Jason_and_Lucia_Motel_phone.jpg")["character"]
            == "jason lucia")


@check
def text_and_logos_are_saved_for_every_file():
    """every file is also asked what is printed on it: the answer (big text, logo, rating card) is saved with the
    words read, and a picture from a "With_Logos" folder is marked logo even when the model saw none"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        logos = "GTAVI_Artwork_Wallpapers/Jason_and_Lucia_01_With_Logos/Jason_and_Lucia_01_With_Logos_square.jpg"
        (root / logos).parent.mkdir(parents=True)
        (root / logos).write_bytes((root / PLACE).read_bytes())
        tag_run(root, calls, only=["Jason_and_Lucia"])
        tag_run(root, calls, text={"words_seen": ["GRASSRIVERS", "Visit Leonida"], "big_text": True, "logo": False,
                                   "rating_card": True})
        tags = tag_media.load_tags(root)
        return (tags[PLACE]["overlay"] == ["big text", "rating card"]
                and tags[PLACE]["overlay_seen"] == ["grassrivers", "visit leonida"]
                and tags[PERSON]["overlay"] == [] and tags[logos]["overlay"] == ["logo"]
                and tags[logos]["type"] == "wallpaper" and tags[PLACE]["type"] == "screenshot"
                and tags[PLACE]["shape"] == "landscape" and tags[VIDEO]["shape"] == "square"
                and tags[VIDEO]["overlay"] == ["big text", "rating card"] and tags[VIDEO]["start_s"] == 0.0)


@check
def tags_made_before_the_text_check_are_kept():
    """a file tagged before the text check existed is asked only the new question: its tags, which the owner has
    already checked, stay exactly as they were"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls, text_calls = Path(tmp), [], []
        make_media(root)
        tag_run(root, calls)
        path = root / "_tags.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data["files"].values():        # as Step 1 left them
            for key in ("type", "shape", "group", "overlay", "overlay_seen", "text_version"):
                entry.pop(key)
            entry["subjects"] = ["checked", "by", "the owner"]
        path.write_text(json.dumps(data), encoding="utf-8")
        before = len(calls)
        _, lines = tag_run(root, calls, text={**NO_TEXT, "logo": True}, text_calls=text_calls)
        files = json.loads(path.read_text(encoding="utf-8"))["files"]
        return (len(calls) == before and len(text_calls) == 4
                and all(f["subjects"] == ["checked", "by", "the owner"] and f["overlay"] == ["logo"]
                        and f["type"] and f["shape"] for f in files.values())
                and any("3 of them only need the check for text and logos" in line for line in lines))


@check
def a_long_video_starts_after_its_rating_card():
    """a video longer than 4 s is searched for where its own picture starts: frames with a rating card are passed
    over, black frames are passed over without asking the model, and the first frame after them is the start"""
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "cover.mp4"
        parts = "color=white:s=64x36:r=10:d=2[a];color=black:s=64x36:r=10:d=1.5[b];color=red:s=64x36:r=10:d=3[c];[a][b][c]concat=n=3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", parts, "-pix_fmt", "yuv420p", str(video)],
                       check=True)
        asked = []

        def look(at):
            asked.append(at)
            return {"overlay": ["rating card"] if at < 2 else [], "seen": []}
        start = tag_media.picture_start(video, 6.5, look)
        never = []
        short = tag_media.picture_start(video, 1.5, never.append)
        return start == 3.5 and asked == [0.0, 0.5, 1.0, 1.5, 3.5] and short == 0.0 and not never


@check
def tagger_tags_pictures_and_two_frames_of_a_video():
    """a run tags both pictures (one frame each) and the video (its first and middle frame), saves region, names,
    focus and the model's name for each, and unloads the model"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        code, _ = tag_run(root, calls)
        files = json.loads((root / "_tags.json").read_text(encoding="utf-8"))["files"]
        video = files[VIDEO]
        return (code == 0 and len(calls) == 4 and set(files) == {PLACE, PERSON, VIDEO}
                and files[PLACE]["region"] == "Grassrivers" and files[PLACE]["names"] == []
                and files[PERSON]["names"] == ["Jason"] and files[PERSON]["region"] is None
                and files[PLACE]["focus"] == [0.33, 0.6] and files[PLACE]["model"] == "fake-model"
                and files[PLACE]["size"] == [64, 36] and video["kind"] == "video"
                and [f["at_s"] for f in video["frames"]] == [0.0, 0.5] and video["names"] == [])


@check
def tagger_skips_what_is_tagged_unless_forced():
    """a second run asks the model nothing; --force asks about every frame again; a file that was replaced by
    another (its size changed) is tagged again without --force"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        tag_run(root, calls)
        first = len(calls)
        _, lines = tag_run(root, calls)
        second = len(calls) - first
        tag_run(root, calls, force=True)
        forced = len(calls) - first - second
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36", "-frames:v", "1",
                        str(root / PLACE)], check=True)
        before = len(calls)
        tag_run(root, calls)
        return (first == 4 and second == 0 and forced == 4 and len(calls) - before == 1
                and any("3 already tagged, 0 to tag" in line for line in lines))


@check
def override_file_wins_over_the_model():
    """a fix in _tags_override.json replaces the model's tag when the tags are read, the fields it leaves out keep the
    model's value, and it still wins after a --force re-tag; the tagger never writes the override file"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        tag_run(root, calls)
        fix = {"files": {PLACE: {"subjects": ["Helicopter", "forest"], "focus": [0.5, 0.25], "region": None}}}
        text = json.dumps(fix)
        (root / "_tags_override.json").write_text(text, encoding="utf-8")
        tag_run(root, calls, force=True)
        tags = tag_media.load_tags(root)
        raw = json.loads((root / "_tags.json").read_text(encoding="utf-8"))["files"][PLACE]
        return (tags[PLACE]["subjects"] == ["helicopter", "forest"] and tags[PLACE]["focus"] == [0.5, 0.25]
                and tags[PLACE]["region"] is None and tags[PLACE]["setting"] == ["swamp"]
                and tags[PLACE]["overridden"] == ["focus", "region", "subjects"]
                and raw["subjects"] == ["airboat", "alligator", "swamp", "reeds"]
                and "overridden" not in tags[PERSON]
                and (root / "_tags_override.json").read_text(encoding="utf-8") == text)


@check
def a_broken_override_file_stops_with_a_reason():
    """an override with a tag name that doesn't exist, a focus outside 0-1, or text that isn't JSON stops with an
    error that names the file, instead of being ignored"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        tag_run(root, calls)
        problems = []
        for bad in ('{"files": {"%s": {"subject": ["x"]}}}' % PLACE, '{"files": {"%s": {"focus": [2, 0.5]}}}' % PLACE,
                    "{not json"):
            (root / "_tags_override.json").write_text(bad, encoding="utf-8")
            problems.append(raises(tag_media.TagError, tag_media.load_tags, root))
        return (all(problems) and "'subject' is not a tag" in problems[0] and "focus is [across, down]" in problems[1]
                and "_tags_override.json" in problems[2])


@check
def an_unusable_answer_leaves_the_file_untagged():
    """when the model's answer for one picture can't be used, that picture is reported and left untagged (exit code 1),
    the others are saved, and the next run tries only that one again"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        code, lines = tag_run(root, calls, answers={1: {**ANSWER, "subjects": []}})
        files = json.loads((root / "_tags.json").read_text(encoding="utf-8"))["files"]
        again = []
        code2, _ = tag_run(root, again)
        return (code == 1 and len(files) == 2 and any("NOT TAGGED" in line for line in lines)
                and code2 == 0 and len(again) == 1 and len(tag_media.load_tags(root)) == 3)


@check
def check_sheet_has_every_file_and_its_thumbnails():
    """the check sheet is written to _tag_check\\index.html with one thumbnail per picture and two per video, holds
    the model's tags and the owner's fixes separately, and says where the override file goes"""
    with tempfile.TemporaryDirectory() as tmp:
        root, calls = Path(tmp), []
        make_media(root)
        (root / "_tags_override.json").write_text(json.dumps({"files": {PLACE: {"main_subject": "helicopter"}}}),
                                                  encoding="utf-8")
        _, lines = tag_run(root, calls)
        page = (root / "_tag_check" / "index.html").read_text(encoding="utf-8")
        data = json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])
        thumbs = sorted(p.name for p in (root / "_tag_check" / "thumbs").iterdir())
        by_path = {item["path"]: item for item in data["items"]}
        return (len(data["items"]) == 3 and len(thumbs) == 4 and len(by_path[VIDEO]["thumbs"]) == 2
                and all((root / "_tag_check" / t).is_file() for item in data["items"] for t in item["thumbs"])
                and by_path[PLACE]["model"]["main_subject"] == "airboat"
                and data["override"] == {PLACE: {"main_subject": "helicopter"}}
                and data["media_root"] == str(root) and "/*DATA*/" not in page
                and any("Check sheet:" in line for line in lines))


# --- The picker ---

SHOTS, WALLS = "GTAVI_Screenshots/Places/", "GTAVI_Artwork_Wallpapers/"
AIRBOAT, GATOR = SHOTS + "Grassrivers/Grassrivers_01.jpg", SHOTS + "Grassrivers/Grassrivers_02.jpg"
HELI, DEER = SHOTS + "Mount Kalaga National Park/Kalaga_01.jpg", SHOTS + "Mount Kalaga National Park/Kalaga_02.jpg"
CITY_IN_KALAGA = SHOTS + "Mount Kalaga National Park/Kalaga_03.jpg"
SKYLINE = SHOTS + "Vice City/Vice_City_01.jpg"
JASON = "GTAVI_Screenshots/People/Jason Duval/Jason_Duval_01.jpg"
JL = {shape: f"{WALLS}Jason_and_Lucia_01/Jason_and_Lucia_01_{shape}.jpg" for shape in ("phone", "landscape", "square")}
JL_LOGO = WALLS + "Jason_and_Lucia_01_With_Logos/Jason_and_Lucia_01_With_Logos_landscape.jpg"
EDITION = "GTAVI_Ultimate_Edition_Benefits/ULTIMATE_EDITION_01.jpg"
RATED = "GTAVI_Ultimate_Edition_Benefits/ULTIMATE_EDITION_02.jpg"
COVER, LOOP = "GTAVI_Videos/GTAVI_Official_Cover_Art_Landscape.mp4", "GTAVI_Videos/Jason_Duval_Video_Clip.mp4"


def tagged(rel, main, subjects, setting=(), overlay=(), names=(), shape="landscape", **more):
    """One made-up entry of the tags file, with what the tagger would save for that path."""
    facts = tag_media.folder_facts(rel)
    return {"kind": "video" if rel.endswith(".mp4") else "image", "folder": str(Path(rel).parent.as_posix()),
            "region": facts["region"], "description": f"A picture of {main}.", "main_subject": main,
            "subjects": list(subjects), "setting": list(setting), "time": "day", "people": [], "names": list(names),
            "focus": [0.3, 0.6], "type": tag_media.media_type(rel), "shape": shape, "group": tag_media.group_of(rel),
            "overlay": list(overlay), **more}


def fake_tags():
    tags = {AIRBOAT: tagged(AIRBOAT, "airboat", ["airboat", "man", "reeds"], ["swamp"]),
            GATOR: tagged(GATOR, "alligator", ["alligator", "water", "trees"], ["swamp"]),
            HELI: tagged(HELI, "helicopter", ["helicopter", "mountain", "clouds"], ["mountain", "forest"]),
            DEER: tagged(DEER, "deer", ["deer", "trees", "water"], ["forest"]),
            CITY_IN_KALAGA: tagged(CITY_IN_KALAGA, "city skyline", ["skyscrapers", "bridge", "cars"], ["city"]),
            SKYLINE: tagged(SKYLINE, "city skyline", ["skyscrapers", "bridge", "river"], ["city"], time="night"),
            JASON: tagged(JASON, "man with gun", ["man", "gun", "fence"], ["city"], names=["Jason"]),
            JL_LOGO: tagged(JL_LOGO, "man and woman", ["man", "woman", "car"], ["city"], ["logo"], ["Jason", "Lucia"]),
            EDITION: tagged(EDITION, "sports car", ["car", "garage"], ["interior"], ["big text"]),
            RATED: tagged(RATED, "sports car", ["car", "label"], ["interior"], ["rating card"]),
            COVER: tagged(COVER, "game logo", ["logo", "man", "woman"], [], ["logo"], start_s=7.0, length_s=32.7),
            LOOP: tagged(LOOP, "man with bandana", ["man", "bandana", "store"], ["interior"], names=["Jason"],
                         start_s=0.0, length_s=1.0)}
    for shape, rel in JL.items():
        tags[rel] = tagged(rel, "man and woman", ["man", "woman", "car"], ["city"], names=["Jason", "Lucia"], shape=shape)
    return tags


def shot_script(*shots, **top):
    return {"title": "A test Short", "lines": [{"say": "One line.", "beats": list(shots)}], **top}


def resolved(*shots, allow_weak=False, recent=None, **top):
    """(the shots as explainer.py would get them, picks, problems, warnings)."""
    out, picks, problems, warnings = picker.resolve_script(shot_script(*shots, **top), fake_tags(), recent,
                                                          allow_weak=allow_weak)
    return out["lines"][0]["beats"], picks, problems, warnings


@check
def picker_finds_a_picture_by_what_it_shows():
    """a query finds the picture whose tags hold its words: "swamp airboat" in Grassrivers is the airboat, "gators"
    (a plural and a nickname) is the alligator, and "boat" finds the airboat because it ends in boat, while "phone"
    does not find "headphones\""""
    p = picker.Picker(fake_tags(), seed="x")
    first = p.pick("swamp airboat", "Grassrivers")
    second = p.pick("gators")
    third = picker.Picker(fake_tags(), seed="x").pick("a boat in the swamp")
    dj = {JASON: tagged(JASON, "woman with headphones", ["woman", "headphones", "speaker"])}
    return (first["file"] == AIRBOAT and first["ok"] and second["file"] == GATOR and second["ok"]
            and third["file"] == AIRBOAT and third["matched"] == ["boat", "swamp"]
            and picker.Picker(dj).pick("woman phone")["ok"] is False        # "phone" is not "headphones"
            and picker.Picker(dj).pick("woman headphone")["ok"] is True)


@check
def a_query_becomes_a_file_explainer_can_render():
    """in a script a shot with "query" comes back with the picked "file" under rockstar/, the tags' focus point, and
    none of the picker's own settings, while a shot that names a file is left exactly as it was"""
    named = {"beat": "card", "file": "rockstar/" + DEER, "label": "Look here"}
    shots, picks, problems, warnings = resolved({"beat": "full", "query": "swamp airboat", "region": "Grassrivers"},
                                                dict(named))
    return (not problems and not warnings
            and shots[0] == {"beat": "full", "file": "rockstar/" + AIRBOAT, "focus": [0.3, 0.6]}
            and shots[1] == named and [p["picked"] for p in picks] == [True, False]
            and picks[0]["query"] == "swamp airboat" and picks[1]["file"] == DEER)


@check
def picker_never_repeats_a_picture_in_one_short():
    """two shots that ask for the same thing get two different pictures; a third finds none left and is refused; a
    picture the script names by path is never picked again by a query; and the cuts of one wallpaper are one picture"""
    shots, _, problems, _ = resolved({"beat": "full", "query": "swamp"}, {"beat": "full", "query": "swamp"},
                                     {"beat": "full", "query": "swamp"})
    files = [s.get("file") for s in shots]
    named, _, named_problems, _ = resolved({"beat": "card", "file": "rockstar/" + AIRBOAT},
                                           {"beat": "full", "query": "airboat"})
    walls, _, wall_problems, _ = resolved({"beat": "full", "query": "Jason Lucia"}, {"beat": "card", "query": "Jason Lucia"})
    return (set(files[:2]) == {"rockstar/" + AIRBOAT, "rockstar/" + GATOR} and "file" not in shots[2]
            and len(problems) == 1 and "line 1, shot 3" in problems[0]
            and len(named_problems) == 1 and "airboat" in named_problems[0] and "file" not in named[1]
            and walls[0]["file"] == "rockstar/" + JL["phone"] and len(wall_problems) == 1 and "file" not in walls[1])


@check
def a_poor_match_is_refused_and_names_the_closest():
    """when nothing shows what the query asks for, the Short stops with a problem that says what is missing and names
    the closest picture; with allow_weak that picture is used, and a WEAK MATCH warning says so; never silently"""
    shots, _, problems, warnings = resolved({"beat": "full", "query": "airboat spaceship"})
    used, picks, no_problems, warned = resolved({"beat": "full", "query": "airboat spaceship"}, allow_weak=True)
    half = picker.Picker(fake_tags()).pick("picture deer")    # "picture" is only in the description
    return ("file" not in shots[0] and not warnings and len(problems) == 1
            and "nothing shows spaceship" in problems[0] and "Grassrivers_01.jpg" in problems[0]
            and used[0]["file"] == "rockstar/" + AIRBOAT and not no_problems
            and len(warned) == 1 and "WEAK MATCH" in warned[0] and picks[0]["weak"] is True
            and half["ok"] is False and "only in its description" in half["why"])


@check
def pictures_of_the_last_five_shorts_are_avoided():
    """a picture used in one of the last 5 Shorts is passed over while another good match exists; when every good
    match was used lately, one is still picked and a warning says how long ago it was used"""
    fresh, _, _, quiet = resolved({"beat": "full", "query": "swamp"}, recent={AIRBOAT: 1})
    both, _, problems, noted = resolved({"beat": "full", "query": "swamp"}, recent={AIRBOAT: 2, GATOR: 4})
    cut, _, _, cut_notes = resolved({"beat": "full", "query": "Jason Lucia"}, recent={JL["square"]: 3})
    return (fresh[0]["file"] == "rockstar/" + GATOR and not quiet
            and both[0]["file"] in ("rockstar/" + AIRBOAT, "rockstar/" + GATOR) and not problems
            and len(noted) == 1 and "Short(s) ago" in noted[0]
            and cut[0]["file"] == "rockstar/" + JL["phone"] and "3 Short(s) ago" in cut_notes[0])


@check
def used_media_log_keeps_each_short_once():
    """the used-media log records each Short's pictures; making a Short again replaces its entry; only the last 5
    other Shorts count as recent, and the Short being made now is left out"""
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "shorts" / "_used_media.json"
        empty = picker.load_used(log)
        for n in range(1, 8):
            picker.save_used(f"short-{n}", [f"pic_{n}.jpg", "always.jpg"], log)
        picker.save_used("short-7", ["pic_7b.jpg"], log)
        used = picker.load_used(log)
        recent = picker.recent_files(used)
        mine = picker.recent_files(used, name="short-7")
        return (empty == [] and [s["name"] for s in used] == [f"short-{n}" for n in range(1, 8)]
                and used[-1]["files"] == ["pic_7b.jpg"]
                and recent == {"pic_7b.jpg": 1, "pic_6.jpg": 2, "always.jpg": 2, "pic_5.jpg": 3, "pic_4.jpg": 4,
                               "pic_3.jpg": 5}
                and "pic_7b.jpg" not in mine and mine["pic_6.jpg"] == 1 and mine["pic_2.jpg"] == 5
                and "pic_1.jpg" not in mine)


@check
def dec15_a_damaged_used_media_log_stops_everything_and_is_never_written_over():
    """Gemini #13: picker.load_used read a _used_media.json with no "shorts" list as no Shorts at all, so the next render
    wrote a log of one over it, and for one that isn't JSON it said to delete it (the owner's records are never deleted to
    get on). Both, and one that is locked, are an index.StateError now and stay byte for byte; a log that isn't there is an
    empty one; an entry it can't use (no "files") is kept when another Short is added"""
    import index
    got, real_read = {}, Path.read_text
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "_used_media.json"
        for case, body in (("no list", b'{"Shorts": [{"name": "a", "files": ["x.jpg"]}]}'), ("a list", b"[1, 2]"),
                           ("cut short", b'{"shorts": [{"name": "a", "fi'), ("locked", b'{"shorts": []}')):
            log.write_bytes(body)
            if case == "locked":
                def locked(self, *a, **k):
                    raise PermissionError(13, "locked by another program")
                Path.read_text = locked
            try:
                for how, act in (("read", lambda: picker.load_used(log)), ("save", lambda: picker.save_used("b", ["y.jpg"], log))):
                    try:
                        act()
                        got[case, how] = "went on"
                    except index.StateError as e:
                        got[case, how] = "delete it" not in str(e)
                    except Exception as e:
                        got[case, how] = f"{type(e).__name__}: {e}"
            finally:
                Path.read_text = real_read
            got[case, "kept"] = log.read_bytes() == body
        log.write_text(json.dumps({"shorts": [{"name": "old", "made": "x"}, {"name": "a", "files": ["x.jpg"]}]}), encoding="utf-8")
        picker.save_used("b", ["y.jpg"], log)
        got["others kept"] = [s["name"] for s in json.loads(log.read_text(encoding="utf-8"))["shorts"]] == ["old", "a", "b"]
        got["read"] = [s["name"] for s in picker.load_used(log)] == ["a", "b"]
        log.unlink()
        got["none"] = picker.load_used(log) == []
    return len(got) == 15 and all(v is True for v in got.values()), {k: v for k, v in got.items() if v is not True}


@check
def text_logos_and_rating_cards_stay_out():
    """a picture with big text or a logo is never picked unless the shot says "text_ok": true; with it the edition
    picture can be picked; a picture with an age-rating card is never picked, even then; and an edition picture,
    even a clean one, is picked only by a shot that says "type": "edition\""""
    plain, _, problems, _ = resolved({"beat": "card", "query": "sports car", "type": "edition"})
    asked, _, asked_problems, _ = resolved({"beat": "card", "query": "sports car", "type": "edition", "text_ok": True},
                                           {"beat": "card", "query": "sports car", "type": "edition", "text_ok": True})
    tags = fake_tags()
    clean = "GTAVI_Ultimate_Edition_Benefits/ULTIMATE_EDITION_03.jpg"
    tags[clean] = tagged(clean, "sports car", ["car", "road"])
    general = picker.Picker(tags).pick("sports car")
    edition = picker.Picker(tags).pick("sports car", kind="edition")
    if general["ok"] or edition["file"] != clean:
        return False
    logo, _, _, _ = resolved({"beat": "compare", "top": {"query": "Jason Lucia", "label": "Then"},
                              "bottom": {"file": "rockstar/" + DEER, "label": "Now"}})
    return ("file" not in plain[0] and len(problems) == 1
            and asked[0]["file"] == "rockstar/" + EDITION and "text_ok" not in asked[0]
            and "file" not in asked[1] and len(asked_problems) == 1
            and logo[0]["top"]["file"] == "rockstar/" + JL["landscape"])


@check
def a_full_screen_shot_prefers_a_phone_shaped_picture():
    """among equal matches a full-screen shot takes the phone-shaped cut, a square card the square cut and a
    compare's 16:9 card the landscape cut; shape never beats a better match"""
    full, _, _, _ = resolved({"beat": "full", "query": "Jason Lucia"})
    banner, _, _, _ = resolved({"beat": "banner", "text": "The catch", "query": "Jason Lucia"})
    card, _, _, _ = resolved({"beat": "card", "query": "Jason Lucia"})
    wide, _, _, _ = resolved({"beat": "compare", "top": {"query": "Jason Lucia"}, "bottom": {"file": "rockstar/" + DEER}})
    better, _, _, _ = resolved({"beat": "full", "query": "Jason gun"})
    return (full[0]["file"] == banner[0]["file"] == "rockstar/" + JL["phone"]
            and card[0]["file"] == "rockstar/" + JL["square"] and wide[0]["top"]["file"] == "rockstar/" + JL["landscape"]
            and better[0]["file"] == "rockstar/" + JASON)


@check
def a_video_is_picked_only_when_asked_and_starts_after_its_rating_card():
    """a query picks pictures only, unless the shot says "media": "video"; the cover art video then starts at the
    second its own picture begins (after the age-rating card), and a short loop starts at 0 with no "at\""""
    still, _, _, _ = resolved({"beat": "full", "query": "man bandana store"}, allow_weak=True)
    loop, _, problems, _ = resolved({"beat": "full", "query": "man bandana store", "media": "video"})
    cover, _, cover_problems, _ = resolved({"beat": "full", "query": "game logo", "media": "video", "text_ok": True})
    bad, _, bad_problems, _ = resolved({"beat": "full", "query": "man", "media": "film"})
    return (not still[0]["file"].endswith(".mp4")
            and loop[0] == {"beat": "full", "file": "rockstar/" + LOOP, "focus": [0.3, 0.6]} and not problems
            and cover[0]["file"] == "rockstar/" + COVER and cover[0]["at"] == "7.0" and not cover_problems
            and len(bad_problems) == 1 and "media is image, video or any" in bad_problems[0])


@check
def a_region_label_needs_a_picture_from_that_region():
    """a label that names a region is allowed on a picture from that region's folder (the folder is trusted, so the
    helicopter over the mountain passes), and refused on a picture from another region, on one from no region folder,
    and on one whose subjects clearly contradict it (a city skyline in the Mount Kalaga folder); other labels are free"""
    def problems_for(rel, label, beat="card"):
        shot = {"beat": beat, "file": "rockstar/" + rel, "label": label}
        if beat == "banner":
            shot = {"beat": beat, "file": "rockstar/" + rel, "text": label}
        return resolved(shot)[2]
    wrong = problems_for(SKYLINE, "MOUNT KALAGA")
    city = problems_for(CITY_IN_KALAGA, {"text": "Mount Kalaga | hunting", "style": "info"})
    person = problems_for(JASON, "Vice City", beat="banner")
    untagged = problems_for("GTAVI_Screenshots/Places/Vice City/Not_Tagged.jpg", "Vice City")
    return (problems_for(HELI, "MOUNT KALAGA") == [] and problems_for(DEER, "Mount Kalaga National Park") == []
            and problems_for(SKYLINE, "Vice City") == [] and problems_for(SKYLINE, "Look here") == []
            and len(wrong) == 1 and "is from Vice City" in wrong[0]
            and len(city) == 1 and "mainly shows city skyline" in city[0]
            and len(person) == 1 and "not from a region folder" in person[0]
            and len(untagged) == 1 and "has no tags" in untagged[0])


@check
def a_region_label_steers_the_pick_and_an_override_can_move_a_picture():
    """a query under a region label is answered only from that region's folder, in a compare too, and with a picture
    of the place before one that is mainly of a person; and a "region" fix in the override file lets the owner put a
    picture in a region, or take it out"""
    shots, _, problems, _ = resolved({"beat": "card", "query": "trees", "label": "Mount Kalaga"},
                                     {"beat": "compare", "top": {"query": "swamp", "label": "Grassrivers"},
                                      "bottom": {"query": "skyscrapers", "label": "Vice City"}})
    nothing = resolved({"beat": "card", "query": "airboat", "label": "Vice City"})[2]
    # Under a region label a picture of the place comes before one that is mainly of a person, even a fresher one.
    crowd = SHOTS + "Grassrivers/Grassrivers_09.jpg"
    swamp = {**fake_tags(), crowd: tagged(crowd, "men with guns", ["man", "gun", "dock"], ["swamp"])}
    swamp.pop(GATOR)
    seen = {AIRBOAT: 1}
    labelled = picker.resolve_script(shot_script({"beat": "card", "query": "swamp", "label": "Grassrivers"}), swamp, seen)
    free = picker.resolve_script(shot_script({"beat": "card", "query": "swamp"}), swamp, seen)
    if (labelled[0]["lines"][0]["beats"][0]["file"] != "rockstar/" + AIRBOAT or len(labelled[3]) != 1
            or free[0]["lines"][0]["beats"][0]["file"] != "rockstar/" + crowd):
        return False
    tags = fake_tags()
    moved = picker.region_label_problem("Vice City", JASON, {**tags[JASON], "region": "Vice City"}, picker.load_regions())
    taken_out = picker.region_label_problem("MOUNT KALAGA", HELI, {**tags[HELI], "region": None}, picker.load_regions())
    return (not problems and shots[0]["file"] == "rockstar/" + DEER
            and shots[1]["top"]["file"] in ("rockstar/" + AIRBOAT, "rockstar/" + GATOR)
            and shots[1]["bottom"]["file"] == "rockstar/" + SKYLINE
            and len(nothing) == 1 and "in Vice City" in nothing[0]
            and moved is None and taken_out and "not from a region folder" in taken_out)


@check
def picker_refuses_what_it_cant_do():
    """a lock-on with a query (its box needs a known picture), a shot with both a file and a query, and a region that
    doesn't exist are each a problem that says what to change; a text card's "bg" can be a query"""
    lock = resolved({"beat": "lockon", "query": "helicopter", "box": [1, 2, 30, 40]})[2]
    both = resolved({"beat": "full", "file": "rockstar/" + DEER, "query": "deer"})[2]
    region = resolved({"beat": "full", "query": "deer", "region": "Los Santos"})[2]
    shots, picks, problems, _ = resolved({"beat": "count", "card": "6 REGIONS", "bg": {"query": "city skyline"}})
    return (len(lock) == 1 and "needs a file" in lock[0] and len(both) == 1 and "one of the two" in both[0]
            and len(region) == 1 and "Los Santos" in region[0] and "Grassrivers" in region[0]
            and not problems and shots[0]["bg"] == "rockstar/" + SKYLINE and picks[0]["side"] == "behind")


# --- The facts file ---

FACTS = {"date": {"id": "date", "claim": "The game launches 19 Nov 2026.", "safe_wording": "launches on November 19, 2026",
                  "status": "confirmed", "time_sensitive": True, "source": "https://example.com/date",
                  "checked_on": "2026-11-11"},
         "size": {"id": "size", "claim": "The download is reportedly about 210 GB.", "safe_wording": "over 200 GB",
                  "also_ok": ["more than 200 GB"], "status": "reported", "time_sensitive": True,
                  "source": "https://example.com/size", "checked_on": "2026-11-11"},
         "regions": {"id": "regions", "claim": "Six confirmed regions.", "safe_wording": "six regions",
                     "status": "confirmed", "time_sensitive": False, "source": None, "checked_on": "2026-11-11"},
         "rumour": {"id": "rumour", "claim": "The map is twice the size.", "safe_wording": "twice the size",
                    "status": "unverified", "time_sensitive": False, "source": None, "checked_on": None}}


def fact_problems(say, ids="missing", shots=(), **top):
    line = {"say": say, "beats": list(shots)}
    if ids != "missing":
        line["facts"] = ids
    return facts.check_script({"title": "A test Short", "lines": [line], **top}, FACTS)[0]


@check
def a_line_must_list_real_checked_facts():
    """a line with no "facts" list, with an ID that isn't in facts.json, or with an unverified fact is refused, and
    the problem names the line and the fact; a line that lists a confirmed fact, or [] for no claim, passes"""
    missing = fact_problems("The game launches on November 19.")
    unknown = fact_problems("The game launches soon.", ["launch-day"])
    unverified = fact_problems("The map is twice the size.", ["rumour"])
    return (len(missing) == 2 and "needs \"facts\"" in missing[0] and "number 19" in missing[1]
            and len(unknown) == 1 and "no fact 'launch-day'" in unknown[0]
            and len(unverified) == 1 and "'rumour' is unverified" in unverified[0] and "line 1" in unverified[0]
            and fact_problems("The game launches on November 19.", ["date"]) == []
            and fact_problems("Let me explain.", []) == [])


@check
def a_reported_fact_must_use_its_safe_wording():
    """a reported fact passes only when its safe wording is in the line: said ("over 200 gigabytes" counts as "over
    200 GB"), shown on a card, or in a listed other wording; "212 gigabytes" and a plain "it is huge" are refused"""
    exact = fact_problems("You need 212 gigabytes free.", ["size"])
    vague = fact_problems("The download is huge.", ["size"])
    card_exact = fact_problems("The download is over 200 gigabytes.", ["size"], [{"beat": "count", "card": "212 GB"}])
    return (fact_problems("The download is over 200 gigabytes.", ["size"]) == []
            and fact_problems("It is big.", ["size"], [{"beat": "card", "card": "OVER|*200 GB*"}]) == []
            and fact_problems("It needs more than 200 gigs, so clear space.", ["size"]) == []
            and len(exact) == 2 and "safe wording" in exact[0] and "\"over 200 GB\"" in exact[0]
            and "number 212" in exact[1]
            and len(vague) == 1 and "safe wording" in vague[0]
            and len(card_exact) == 1 and "shows the number 212" in card_exact[0])


@check
def every_number_must_come_from_a_listed_fact():
    """a number said or shown (as digits or as a word, on a card, a label or a banner) must be in the wording of a
    fact that line lists; names such as GTA 6 and PS5 are not numbers; the title and description are checked too"""
    wrong_day = fact_problems("The game launches on November 20.", ["date"])
    word = fact_problems("There are seven regions.", ["regions"])
    label = fact_problems("Look at this.", ["regions"],
                          [{"beat": "card", "file": "x.jpg", "label": {"text": "8 regions", "style": "info"}}])
    title = facts.check_script({"title": "GTA 6 lands NOV 21...", "description": "Out on November 19, 2026.",
                                "lines": [{"say": "GTA 6 launches on November 19.", "facts": ["date"]}]}, FACTS)[0]
    return (len(wrong_day) == 1 and "number 20" in wrong_day[0]
            and len(word) == 1 and "number 7" in word[0]
            and len(label) == 1 and "shows the number 8" in label[0]
            and fact_problems("GTA 6 has six regions on PS5, and GTA 5 had fewer.", ["regions"],
                              [{"beat": "count", "card": "6 REGIONS"}]) == []
            and title == ["title: the number 21 is not in any fact the script lists"])


@check
def claims_sheet_lists_each_fact_with_its_source():
    """claims.txt puts each line next to its facts: the ID, the status in capitals, the claim, the source link (or
    "none given") and the date checked, with the safe wording for a reported fact"""
    script = {"title": "A test Short", "lines": [
        {"say": "The game launches on November 19.", "facts": ["date"], "beats": [{"beat": "card", "card": "NOV 19"}]},
        {"say": "It is over 200 gigabytes, across six regions.", "facts": ["size", "regions"]},
        {"say": "Let me explain.", "facts": []}]}
    problems, _, claims = facts.check_script(script, FACTS)
    text = facts.claims_text(script, claims, FACTS)
    return (problems == [] and "Line 1: The game launches on November 19." in text and "on screen: NOV 19" in text
            and "[date]  CONFIRMED" in text and "source: https://example.com/date" in text
            and "[size]  REPORTED" in text and "safe wording, which the line must use:  over 200 GB" in text
            and "source: none given" in text and "checked: 2026-11-11" in text
            and "facts: none" in text and "Facts used: 3" in text)


@check
def the_real_facts_file_reads_and_keeps_the_owners_statuses():
    """facts.json in the repo loads and keeps the rules, whatever the number of facts: every fact has a valid status,
    time_sensitive and checked_on (load_facts checks this); the eight facts the owner confirmed on 2026-11-12 and kept
    (unlock-time went to reported on 2026-11-16) are still confirmed, the Xbox pre-load time is still reported and longest-gta-gap still unverified (more facts may be added,
    these must not change); every reported fact's safe wording says "reportedly"; digital pre-load is November 10 and
    no usable fact says November 12 except as the old date or the boxed-copy date; every fact that may be used has a
    source link and the date it was checked"""
    real = facts.load_facts()
    confirmed = {"release-date", "preload-date", "preload-moved-to-nov-10", "boxed-copies-nov-12", "storage-212-gb",
                 "six-regions", "thirteen-year-wait", "preload-no-early-play"}
    usable = {name: f for name, f in real.items() if f["status"] != "unverified"}
    says_12 = {name for name, f in usable.items()
               if any(day in facts.plain(w) for w in facts.wordings(f) for day in ("november 12", "12 nov"))}
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "facts.json"
        bad.write_text(json.dumps({"facts": [{"id": "a", "claim": "x", "safe_wording": "x", "status": "true"},
                                             {"id": "a", "claim": "x", "safe_wording": "", "status": "confirmed"}]}),
                       encoding="utf-8")
        broken = raises(facts.FactsError, facts.load_facts, bad)
    reported = {name: f for name, f in real.items() if f["status"] == "reported"}
    return (all(real[name]["status"] == "confirmed" for name in confirmed)
            and real["preload-xbox-global"]["status"] == "reported"
            and all("reportedly" in w for f in reported.values() for w in [f["safe_wording"], *f.get("also_ok", [])])
            and real["preload-date"]["safe_wording"] == "digital pre-load on PS5 started at midnight local time on November 10"
            and says_12 == {"preload-moved-to-nov-10", "boxed-copies-nov-12"}
            and "212" in facts.numbers_in(real["storage-212-gb"]["safe_wording"])
            and "ps5-download-size" not in real and "longest gap" not in real["thirteen-year-wait"]["claim"]
            and real["longest-gta-gap"]["status"] == "unverified"
            and all(f.get("checked_on") and f.get("source") for f in usable.values())
            and all(f["status"] in facts.STATUSES and isinstance(f["time_sensitive"], bool) for f in real.values())
            and broken and "status is" in broken and "two facts have this id" in broken and "needs safe_wording" in broken)


@check
def own_footage_facts_are_added_and_confirmed_without_touching_the_rest():
    """launch-fixes: facts from the owner's own footage. add_facts appends in facts.json's hand-written style and
    never overwrites an id that is there; set_status (the owner's `facts.py confirm`) changes only that fact's status,
    day and who checked it, and every other byte of the file stays; own_footage_text lists them with the confirm
    command. In the real facts.json every own-footage fact quotes or describes the screen, says where in which
    recording, has a picture, and is unverified or was confirmed by the owner, never by Claude"""
    base = {"about": ["x"], "facts": [
        {"id": "a", "claim": "A {brace} \"quote\".", "safe_wording": "a", "status": "confirmed", "time_sensitive": False,
         "source": "https://x", "checked_on": "2026-11-12"},
        {"id": "b", "claim": "B.", "safe_wording": "b reportedly", "status": "reported", "time_sensitive": True,
         "source": "https://y", "checked_on": "2026-11-13"}]}
    own = {"id": "own-x", "kind": facts.OWN_FOOTAGE, "claim": "The game's tip says: \"Heat {cleared}\".",
           "safe_wording": "the game says heat cleared", "status": "unverified", "time_sensitive": False,
           "source": "own footage: rec.webm, 1.0-2.0 s", "footage": {"video": "rec", "from_s": 1.0, "to_s": 2.0},
           "picture": "C:\\pic.jpg", "checked_on": "2026-11-19", "checked_by": "claude"}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "facts.json"
        path.write_text(json.dumps(base, indent=2), encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        added = facts.add_facts([own, dict(own, claim="changed")], path)
        again = facts.add_facts([dict(own, claim="changed")], path)
        mid = path.read_text(encoding="utf-8")
        listed = facts.own_footage_text(facts.load_facts(path))
        changed = facts.set_status(["own-x"], "confirmed", "owner", "2026-11-20", path)
        after = path.read_text(encoding="utf-8")
        got = facts.load_facts(path)
        missing = raises(facts.FactsError, facts.set_status, ["nope"], "confirmed", "owner", None, path)
    head = before[:before.rstrip().rfind("]")].rstrip()
    cut = mid.find('{"id": "own-x"')
    real = [f for f in facts.load_facts().values() if f.get("kind") == facts.OWN_FOOTAGE]
    return (added == ["own-x"] and again == [] and mid.startswith(head) and '    {"id": "own-x",\n     "kind": ' in mid
            and changed == ["own-x"] and after[:cut] == mid[:cut]
            and got["own-x"]["status"] == "confirmed" and got["own-x"]["checked_by"] == "owner"
            and got["own-x"]["checked_on"] == "2026-11-20" and got["own-x"]["claim"] == own["claim"]
            and got["a"]["claim"] == "A {brace} \"quote\"." and got["b"]["status"] == "reported"
            and "own-x" in listed and "facts.py confirm own-x" in listed and missing and "no such fact" in missing
            and len(real) >= 10
            and all(f["claim"].startswith(("The game", "In the gun store", "Under the wanted stars",
                                           "When the last icon", "The wanted HUD"))
                    and f["footage"]["video"] and f["footage"]["to_s"] > f["footage"]["from_s"] and f.get("picture")
                    and (f["status"] == "unverified" or f.get("checked_by") == "owner") for f in real))


@check
def facts_json_is_never_left_half_written_and_is_copied_first():
    """G#4b (Nov 29): add_facts and set_status wrote facts.json in place with no copy first, so a write that broke off
    (the disk, a crash, a locked file) left it cut short and the confirmed facts lost. Both copy it to a dated backups
    folder first, write a temp file beside it and swap it in in one step: a write that fails half way leaves facts.json
    as it was, with nothing else beside it; one that works leaves the new file, a byte-for-byte copy of the old, and no
    temp file. The real facts.json is never touched here"""
    import os
    a = {"id": "a", "claim": "A.", "safe_wording": "a", "status": "confirmed", "time_sensitive": False,
         "source": "https://x", "checked_on": "2026-11-12"}
    new = {"id": "b", "claim": "B.", "safe_wording": "b", "status": "reported", "time_sensitive": False,
           "source": "https://y", "checked_on": "2026-11-13"}
    real = facts.FACTS_FILE.read_bytes()
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "facts.json"
        path.write_text('{\n  "about": ["x"],\n  "facts": [\n' + facts.format_fact(a) + "\n  ]\n}\n", encoding="utf-8")
        start = path.read_bytes()
        keep_write, keep_replace = Path.write_text, os.replace

        def half(self, text, *a, **k):                 # a write that breaks off half way
            keep_write(self, text[:len(text) // 2], *a, **k)
            raise OSError("the disk stopped")

        def no_swap(*a, **k):
            raise OSError("the disk stopped")
        for name, call in (("add", lambda: facts.add_facts([new], path)),
                           ("status", lambda: facts.set_status(["a"], "reported", "owner", "2026-11-20", path))):
            Path.write_text, os.replace = half, no_swap
            try:
                call()
                out[name] = "no error"
            except (OSError, facts.FactsError):
                out[name] = "kept" if path.read_bytes() == start else "cut short"
            finally:
                Path.write_text, os.replace = keep_write, keep_replace
        out["beside"] = sorted(p.name for p in Path(tmp).iterdir() if p.name not in ("facts.json", "backups"))
        added = facts.add_facts([new], path)
        copies = sorted(Path(tmp).glob("backups/*/facts.json"))
        out["copy"] = bool(copies) and copies[-1].read_bytes() == start
        changed = facts.set_status(["a"], "reported", "owner", "2026-11-20", path)
        out["copies"] = len(list(Path(tmp).glob("backups/*/facts.json")))
        out["left"] = sorted(p.name for p in Path(tmp).iterdir())
        got = facts.load_facts(path)
    return (out["add"] == "kept" and out["status"] == "kept" and out["beside"] == [] and added == ["b"]
            and changed == ["a"] and out["copy"] and out["copies"] == 4      # every try copies first, the 2 failed ones too
            and out["left"] == ["backups", "facts.json"]
            and got["a"]["status"] == "reported" and "b" in got and facts.FACTS_FILE.read_bytes() == real), out


@check
def every_fact_says_if_it_changes_and_when_it_was_checked():
    """a facts file is refused when a fact has no "time_sensitive" true/false, no "checked_on", a checked_on that is
    not a real YYYY-MM-DD day, the old "checked" key, or is confirmed with no day; in the real facts.json every fact
    has both, and the launch dates, times and sizes are all marked as changing from day to day"""
    def broken(**changes):
        fact = {"id": "a", "claim": "x", "safe_wording": "x", "status": "confirmed", "time_sensitive": True,
                "source": None, "checked_on": "2026-11-12", **changes}
        fact = {k: v for k, v in fact.items() if v != "(left out)"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "facts.json"
            path.write_text(json.dumps({"facts": [fact]}), encoding="utf-8")
            return raises(facts.FactsError, facts.load_facts, path) or ""
    real = facts.load_facts()
    daily = {"release-date", "preload-date", "preload-xbox-global", "preload-moved-to-nov-10", "boxed-copies-nov-12",
             "storage-212-gb", "unlock-time", "preload-no-early-play"}
    return (broken() == ""
            and "needs \"time_sensitive\"" in broken(time_sensitive="(left out)")
            and "needs \"time_sensitive\"" in broken(time_sensitive="yes")
            and "needs \"checked_on\"" in broken(checked_on="(left out)")
            and "YYYY-MM-DD" in broken(checked_on="12 Nov 2026") and "YYYY-MM-DD" in broken(checked_on="2026-02-30")
            and "needs the day it was checked" in broken(checked_on=None)
            and broken(status="unverified", checked_on=None) == ""
            and "now called \"checked_on\"" in broken(checked="2026-11-12")
            and all(isinstance(f["time_sensitive"], bool) and "checked_on" in f and "checked" not in f
                    for f in real.values())
            and all(real[name]["time_sensitive"] for name in daily)
            and not real["six-regions"]["time_sensitive"] and not real["thirteen-year-wait"]["time_sensitive"]
            and all(facts.day_of(f["checked_on"]) for f in real.values() if f["status"] != "unverified"))


@check
def a_stale_fact_is_one_that_changes_and_was_checked_over_three_days_ago():
    """stale_facts lists only the time-sensitive facts a script really uses that were checked more than 3 days before
    today: 3 days ago is still fresh, 4 is stale; a fact that doesn't change is never stale however old; a fact no
    line lists is ignored; a checked_on after today is stale too; and the refusal names each claim in plain English,
    its lines, the day it was checked and how long ago, and says what to do"""
    script = {"title": "A test Short", "lines": [
        {"say": "The game launches on November 19.", "facts": ["date"]},
        {"say": "There are six regions.", "facts": ["regions"]},
        {"say": "So it launches on November 19.", "facts": ["date"]}]}
    old = {name: dict(fact, checked_on="2026-10-01") for name, fact in FACTS.items()}
    claims = facts.check_script(script, old)[2]
    ids = lambda today, c=claims: [(s["fact"]["id"], s["days"], s["lines"]) for s in facts.stale_facts(c, today)]
    fresh = facts.check_script(script, FACTS)[2]                       # checked on 2026-11-11
    text = facts.stale_text(facts.stale_facts(fresh, "2026-11-15"), "2026-11-15")
    return (ids("2026-11-14", fresh) == [] and ids("2026-11-15", fresh) == [("date", 4, [1, 3])]
            and ids("2026-11-12") == [("date", 42, [1, 3])]            # "regions" is just as old but doesn't change
            and ids("2026-11-10", fresh) == [("date", -1, [1, 3])]
            and facts.STALE_DAYS == 3
            and text.startswith("1 fact in this script can change from day to day and was last checked more than 3 "
                                "days ago, so nothing was rendered (today is 2026-11-15):")
            and "- \"The game launches 19 Nov 2026.\"  (date, lines 1, 3): last checked on 2026-11-11, 4 days ago"
            in text
            and "set its \"checked_on\" in facts.json" in text and "--allow-stale" in text and "regions" not in text)


# --- make_short.py ---

GOOD_TITLE = "GTA 6 pre-load starts SOONER than you think"      # 43 characters, one word in capitals


def short_script(**changes):
    """A whole script make_short.py accepts: 98 spoken words, real fact IDs of FACTS, two pictures asked for."""
    filler = "This line has no claim in it and only fills the time with plain words for the count."
    script = {"title": GOOD_TITLE, "topic": "a test topic", "topic_score": {"score": 4, "why": "every player needs it"},
              "description": "A test Short about the launch.", "hashtags": ["#GTA6", "#GTAVI", "#Shorts"],
              "voice": "am_puck", "speed": 1.1,
              "lines": [{"say": "The game launches on November 19. Here's why that matters.", "facts": ["date"],
                         "beats": [{"beat": "full", "query": "swamp airboat"},
                                   {"beat": "count", "card": "19 NOV"}]},
                        {"say": "The download is over 200 gigabytes, across six regions.", "facts": ["size", "regions"],
                         "beats": [{"beat": "card", "query": "deer", "label": "Mount Kalaga"}]},
                        *({"say": filler, "facts": [], "beats": [{"beat": "card", "card": "WAIT"}]} for _ in range(4)),
                        {"say": "So the game launches on November 19.", "facts": ["date"],
                         "beats": [{"beat": "card", "file": "rockstar/" + GATOR}]}]}
    script.update(changes)
    return script


def short_run(tmp, script, pacing=None, visuals=None, today="2026-11-11", facts_used=None, log_extra=None, **more):
    """make_short on a script, with made-up facts and tags, tiny real pictures and a stand-in for the render (its
    log.json: the pacing, the visuals, and log_extra's fields)."""
    tmp = Path(tmp)
    tags = fake_tags()
    for rel in (AIRBOAT, GATOR, DEER, HELI):
        path = tmp / "gta" / "rockstar" / rel
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36", "-frames:v", "1",
                            str(path)], check=True)
        tags[rel]["size"] = [64, 36]
    rendered = []

    def render(resolved_path, out):
        rendered.append(json.loads(Path(resolved_path).read_text(encoding="utf-8")))
        (out / "short.mp4").write_bytes(b"not a real video")
        report = {"length_s": 36.0, "length_ok": True, "target_s": [34, 39], "warnings": [], **(pacing or {})}
        run_log = {"pacing": report, "warnings": [], **({"visuals": visuals} if visuals is not None else {}),
                   **(log_extra or {})}
        (out / "log.json").write_text(json.dumps(run_log), encoding="utf-8")
        return lambda p: [f"  Pacing check: {p['length_s']} s"]
    path = tmp / "script.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    lines = []
    try:
        out, ready = make_short.make_short(path, shorts_dir=tmp / "shorts", root=tmp / "gta", today=today,
                                           facts=facts_used or FACTS, tags=tags, log=lines.append,
                                           **{"render": render, **more})      # render=None: explainer.render itself
        error = None
    except make_short.ShortError as e:
        out, ready, error = None, False, str(e)
    return {"out": out, "ready": ready, "error": error, "rendered": rendered, "lines": lines, "shorts": tmp / "shorts"}


@check
def title_rules():
    """a title must be 32-46 characters with 1 or 2 words in ALL CAPS and no hashtag; it may end with "..." or "!?";
    GTA, PS5 and other names that are always capitals don't count as the capital words"""
    ok = ("GTA 6 pre-load starts SOONER than you think", "The 6 regions of GTA 6 are HUGE...",
          "What time does GTA 6 ACTUALLY unlock!?", "Your PS5 is NOT READY for GTA 6 day one")
    problems = make_short.title_problems
    return (all(problems(t) == [] for t in ok)
            and any("31 characters" in p for p in problems("GTA 6 pre-load starts NOV 10..."))
            and any("47 characters" in p for p in problems("GTA 6 pre-load starts SOONER than you think now"))
            and any("0 word(s) in ALL CAPS" in p for p in problems("GTA 6 on PS5 unlocks at midnight local time"))
            and any("3 word(s) in ALL CAPS" in p for p in problems("GTA 6 pre-load is LIVE and it is SO BIG"))
            and any("hashtag" in p for p in problems("GTA 6 pre-load starts SOONER #GTA6 #Shorts"))
            and problems("") == ["title is missing"] and problems(None) == ["title is missing"])


@check
def every_title_path_is_hashtag_free_and_writes_title_txt():
    """Nov 28: the robbery Short went up with hashtags in its title. Every title checker (make_short, /launch's
    truth.upload_problems, meme mode) refuses a hashtag, the full-width ＃ and small ﹟ too (make_short let them through);
    a narrated Short's folder gets title.txt, the checked title alone on one line to paste (meme mode already wrote
    one), next to upload.txt as before; a title with a hashtag mark is never written, even past the checks"""
    import meme_short
    import truth
    bad = [GOOD_TITLE[:-6] + " #GTA6", GOOD_TITLE[:-6] + " ＃GTA6", GOOD_TITLE[:-6] + " ﹟GTA6"]
    refused = all(make_short.title_problems(t) and truth.upload_problems(short_script(title=t))
                  and meme_short.title_problems(t) for t in bad)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        make_short.write_upload(out, short_script())
        title = (out / "title.txt").read_text(encoding="utf-8")
        upload = (out / "upload.txt").read_text(encoding="utf-8")
        stopped = []
        for t in bad:
            (out / "x").mkdir(exist_ok=True)
            try:
                make_short.write_upload(out / "x", short_script(title=t))
            except make_short.ShortError as e:
                stopped.append(str(e))
        written = list((out / "x").iterdir())
    return (refused and title == GOOD_TITLE + "\n" and upload == make_short.upload_text(short_script())
            and len(stopped) == 3 and written == [])


@check
def picks_sheet_shows_each_named_shot_at_its_own_time():
    """Nov 29: picks.jpg showed every shot of a recording the script names by file and time as the recording's first
    frame (0 s), and each row's "on screen" added up every shot of that file (all 14 gym shots said 25.1 s). A named
    shot's pick keeps its "at"; its thumbnail is taken there, after a deep seek in a VP9 webm as the PS5 records (red
    until 20 s, blue after: a seek 25 s in once drew no picture at all) and its
    seconds are only its own pieces of the render (matched by source_start_s)"""
    import shutil as sh
    script = short_script(lines=[{"say": "One.", "facts": [], "beats": [
        {"beat": "full", "file": "input/rec.webm", "at": "0:01.0"}, {"beat": "full", "file": "input/rec.webm", "at": "0:25.0"}]}])
    _, picks, _, _ = picker.resolve_script(script, {})
    ats = [p.get("at") for p in picks]
    visuals = [{"line": 1, "source": "input/rec.webm@0:01.0, focus 0.5", "source_start_s": 1.0, "seconds": 1.2},
               {"line": 1, "source": "input/rec.webm@0:25.0, focus 0.5", "source_start_s": 25.0, "seconds": 2.3}]
    own = [[v["seconds"] for v in make_short.pick_visuals(p, visuals)] for p in picks]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "input").mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x180:d=20:r=10", "-f", "lavfi", "-i",
                        "color=blue:s=320x180:d=10:r=10", "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]",
                        "-c:v", "libvpx-vp9", "-g", "50", "-deadline", "realtime", "-pix_fmt", "yuv420p",
                        str(root / "input" / "rec.webm")], check=True)
        make_short.build_picks_sheet(picks[1:], {}, root / "picks.jpg", root)
        x, y = 20 + make_short.THUMB_W // 2, make_short.ROW_H // 2
        px = subprocess.run(["ffmpeg", "-v", "error", "-i", str(root / "picks.jpg"), "-vf", f"crop=1:1:{x}:{y}",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return ats == ["0:01.0", "0:25.0"] and own == [[1.2], [2.3]] and px[2] > 150 and px[0] < 90


@check
@testkit.needs("gta")
def picks_sheet_draws_a_deep_shot_of_a_real_ps5_recording():
    """the owner's PS5 recording _123932, a shot named at 17:12 (the gym): its picks.jpg thumbnail has a picture in it
    (a seek that deep into a PS5 VP9 file once drew a blank, white thumbnail: its frames don't start at 0 s)"""
    path = "input/Grand Theft Auto VI_20261128123932.webm"
    if not (make_short.GTA_ROOT / path).is_file():
        return False
    pick = {"line": 1, "shot": 1, "side": "", "file": None, "path": path, "picked": False, "query": None, "weak": False,
            "say": "x", "text": [], "beat": "full", "box": None, "focus": 0.5, "at": "17:12.0", "seconds": 1.6}
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "picks.jpg"
        make_short.build_picks_sheet([pick], {}, out)
        x, y = 20 + make_short.THUMB_W // 2, make_short.ROW_H // 2
        px = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vf", f"crop=1:1:{x}:{y}", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return min(px) < 200


@check
def upload_text_needs_a_description_and_three_to_five_hashtags():
    """the description must be there and hold no hashtag; hashtags must be 3 to 5 different tags; a topic score must be
    1-5 with a reason, and under 3 it warns without stopping; upload.txt has the title, the description and the tags"""
    def problems(**changes):
        return make_short.upload_problems(short_script(**changes))
    low = make_short.check_script(short_script(topic_score={"score": 2, "why": "PC players only"}), FACTS, fake_tags(),
                                   today="2026-11-11")              # FACTS were checked that day, as in short_run
    text = make_short.upload_text(short_script())
    return (problems() == []
            and len(problems(description="")) == 1 and len(problems(description="Out now #GTA6")) == 1
            and len(problems(hashtags=["#GTA6", "#GTAVI"])) == 1
            and len(problems(hashtags=["#GTA6", "#GTAVI", "#Shorts", "#PS5", "#Xbox", "#Rockstar"])) == 1
            and len(problems(hashtags=["#GTA6", "#gta6", "#Shorts"])) == 1
            and len(problems(hashtags=["GTA6", "#GTA VI", "#Shorts"])) == 1
            and len(problems(topic_score={"score": 7, "why": "x"})) == 1 and problems(topic_score=None) == []
            and low["problems"] == [] and any("topic score 2 of 5" in w for w in low["warnings"])
            and text == f"TITLE\n{GOOD_TITLE}\n\nDESCRIPTION\nA test Short about the launch.\n\n#GTA6 #GTAVI #Shorts\n")


@check
def word_count_is_checked_before_anything_renders():
    """a script outside 55-200 spoken words (55-115 until Dec 6; under 85 until Dec 1) stops before rendering; one inside
    it gets no word-count warning (since Dec 6, the owner: until then one outside 95-105 warned)"""
    script = short_script()
    words = make_short.spoken_words(script)
    short = short_script(lines=script["lines"][:3])
    with tempfile.TemporaryDirectory() as tmp:
        run = short_run(tmp, short)
    near = short_script()
    near["lines"][2] = {"say": "This one is a short plain line now.", "facts": [], "beats": [{"beat": "card", "card": "WAIT"}]}
    result = make_short.check_script(near, FACTS, fake_tags(), today="2026-11-11")    # as in short_run
    return (words == 98 and run["error"] and "37 spoken words" in run["error"] and run["rendered"] == []
            and not (run["shorts"]).exists()
            and result["problems"] == [] and result["words"] == 88
            and not any("spoken words" in w for w in result["warnings"]))


@check
def make_short_writes_every_file_and_strips_its_own_settings():
    """a good script is rendered and its folder, <date>-<slug>, holds short.mp4, script.json (as given),
    script_resolved.json (what explainer.py got: no facts, description, hashtags or topic, every query now a file),
    title.txt (the title alone), upload.txt, claims.txt, picks.jpg and pacing.txt; it is READY, and its pictures go in the used-media log"""
    with tempfile.TemporaryDirectory() as tmp:
        script = short_script()
        run = short_run(tmp, script)
        out = run["out"]
        if run["error"] or out is None:
            raise AssertionError(run["error"])
        got = run["rendered"][0]
        names = sorted(p.name for p in out.iterdir())
        used = picker.load_used(run["shorts"] / "_used_media.json")
        shots = [s for line in got["lines"] for s in line["beats"]]
        return (out.name == "2026-11-11-gta-6-pre-load-starts-sooner-than-you-think" and run["ready"]
                and names == ["claims.txt", "log.json", "pacing.txt", "picks.jpg", "script.json", "script_resolved.json",
                              "short.mp4", "title.txt", "upload.txt"]
                and (out / "title.txt").read_text(encoding="utf-8") == GOOD_TITLE + "\n"
                and json.loads((out / "script.json").read_text(encoding="utf-8")) == script
                and not any(k in got for k in ("description", "hashtags", "topic", "topic_score"))
                and not any("facts" in line for line in got["lines"])
                and not any("query" in s or "region" in s for s in shots)
                and shots[0]["file"] == "rockstar/" + AIRBOAT and shots[2]["file"] == "rockstar/" + DEER
                and (out / "picks.jpg").stat().st_size > 2000
                and "[size]  REPORTED" in (out / "claims.txt").read_text(encoding="utf-8")
                and GOOD_TITLE in (out / "upload.txt").read_text(encoding="utf-8")
                and "Pacing check" in (out / "pacing.txt").read_text(encoding="utf-8")
                and [s["name"] for s in used] == [out.name] and set(used[0]["files"]) == {AIRBOAT, DEER, GATOR}
                and any(line.startswith("READY") for line in run["lines"]))


@check
def a_bad_fact_or_picture_stops_before_the_render():
    """an unverified fact, a reported fact said the exact way, a query nothing matches and a region label on the
    wrong picture are all listed together, nothing is rendered and no folder is made; --check renders nothing either"""
    script = short_script()
    script["lines"][0]["facts"] = ["date", "rumour"]
    script["lines"][1]["say"] = "The download is 212 gigabytes, across six regions."
    script["lines"][0]["beats"][0] = {"beat": "full", "query": "spaceship"}
    script["lines"][1]["beats"][0] = {"beat": "card", "file": "rockstar/" + GATOR, "label": "Mount Kalaga"}
    with tempfile.TemporaryDirectory() as tmp:
        run = short_run(tmp, script)
        dry = short_run(tmp, short_script(), check_only=True)
        error = run["error"] or ""
        return ("'rumour' is unverified" in error and "safe wording" in error and "number 212" in error
                and "nothing shows spaceship" in error and "is from Grassrivers" in error
                and run["rendered"] == [] and not run["shorts"].exists()
                and dry["error"] is None and dry["rendered"] == [] and dry["out"] is None and not dry["shorts"].exists())


@check
def a_stale_fact_stops_the_render_unless_the_owner_allows_it():
    """a script that uses a time-sensitive fact checked more than 3 days ago is refused before anything is rendered,
    in --check too, and the refusal lists every such fact with its claim (both of them here: the date and the size,
    not the regions); 3 days ago still renders; with allow_stale it renders, READY, with a warning that names the
    facts; a script that doesn't use the stale fact is not stopped; --allow-stale is a flag of make_short.py"""
    with tempfile.TemporaryDirectory() as tmp:
        on_time = short_run(tmp, short_script(), today="2026-11-14")
    with tempfile.TemporaryDirectory() as tmp:
        late = short_run(tmp, short_script(), today="2026-11-15")
        dry = short_run(tmp, short_script(), today="2026-11-15", check_only=True)
        made_nothing = late["rendered"] == [] and dry["rendered"] == [] and not late["shorts"].exists()
        allowed = short_run(tmp, short_script(), today="2026-11-15", allow_stale=True)
        warned = [line for line in allowed["lines"] if "WARNING" in line and "--allow-stale" in line]
        only_size_old = dict(FACTS, date=dict(FACTS["date"], checked_on="2026-11-14"))
        one = short_run(tmp, short_script(title="GTA 6 launch day is CLOSER than you think"), today="2026-11-15",
                        facts_used=only_size_old)
        no_size = short_script(title="GTA 6 has six regions and they are HUGE")
        no_size["lines"][1] = {"say": "The map is split across six regions, and each one is different.",
                               "facts": ["regions"], "beats": [{"beat": "card", "query": "deer", "label": "Mount Kalaga"}]}
        unused = short_run(tmp, no_size, today="2026-11-15", facts_used=only_size_old)
    error = late["error"] or ""
    usage = subprocess.run([sys.executable, str(Path(make_short.__file__)), "--help"], capture_output=True, text=True)
    return (on_time["error"] is None and on_time["ready"] and len(on_time["rendered"]) == 1
            and "2 facts in this script can change from day to day and were last checked more than 3 days ago" in error
            and "\"The game launches 19 Nov 2026.\"  (date, lines 1, 7): last checked on 2026-11-11, 4 days ago" in error
            and "\"The download is reportedly about 210 GB.\"  (size, line 2): last checked on 2026-11-11" in error
            and "regions" not in error.split("day to day")[1] and "--allow-stale" in error
            and dry["error"] and "last checked more than 3 days ago" in dry["error"] and made_nothing
            and allowed["error"] is None and allowed["ready"] and len(allowed["rendered"]) == 1
            and len(warned) == 1 and "date (checked 2026-11-11)" in warned[0] and "size (checked 2026-11-11)" in warned[0]
            and one["error"] and "1 fact in this script" in one["error"] and "(size, line 2)" in one["error"]
            and "(date," not in one["error"]
            and unused["error"] is None and unused["ready"]
            and usage.returncode == 0 and "--allow-stale" in usage.stdout)


@check
def a_short_outside_the_length_or_pacing_is_not_ready():
    """a render that comes out 41 s long, or with a pacing warning, still writes its files but is NOT READY, and its
    pictures are not logged as used, so making it again can pick the same ones"""
    with tempfile.TemporaryDirectory() as tmp:
        long = short_run(tmp, short_script(), pacing={"length_s": 41.0, "length_ok": False})
        slow = short_run(tmp, short_script(), pacing={"warnings": ["pacing: nothing changes for 3.6 s"]})
        return (long["out"] is not None and long["ready"] is False and (long["out"] / "short.mp4").is_file()
                and any(line.startswith("NOT READY") and "41.0 s" in line for line in long["lines"])
                and slow["ready"] is False and any("nothing changes for 3.6 s" in line for line in slow["lines"])
                and picker.load_used(long["shorts"] / "_used_media.json") == [])


@check
def every_picture_on_the_picks_sheet_must_get_on_screen():
    """when the render's log shows that a picture never got on screen, the Short is NOT READY and the reason names
    the line, the shot and the file; the loop ending's repeat of the first shot doesn't count as showing it; nothing
    of a NOT READY Short is logged as used; and when every picture has its time the Short is READY, each picture's
    seconds are known for picks.jpg, and all of them are logged as used"""
    with tempfile.TemporaryDirectory() as tmp:
        missing = [{"line": 1, "source": f"rockstar/{AIRBOAT}@0.3,0.6", "behind": None, "seconds": 1.6},
                   {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0}]
        run = short_run(tmp, short_script(), visuals=missing)
        why = [line for line in run["lines"] if line.startswith("NOT READY")]
        only_in_the_ending = [{"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0},
                              {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0},
                              {"line": 7, "source": f"rockstar/{AIRBOAT}@0.3,0.6", "behind": None, "seconds": 1.5,
                               "loop_tail": True}]
        ending = short_run(tmp, short_script(title="GTA 6 launch day is CLOSER than you think"),
                           visuals=only_in_the_ending)
        ending_why = [line for line in ending["lines"] if line.startswith("NOT READY")]
        sheet_made = (run["out"] / "picks.jpg").is_file()
        nothing_logged = picker.load_used(run["shorts"] / "_used_media.json") == []
    with tempfile.TemporaryDirectory() as tmp:
        every = missing + [{"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0},
                           {"line": 7, "source": f"rockstar/{AIRBOAT}@0.3,0.6", "behind": None, "seconds": 1.5,
                            "loop_tail": True}]
        good = short_run(tmp, short_script(), visuals=every)
        used = picker.load_used(good["shorts"] / "_used_media.json")
        text = make_short.pick_row_text({"line": 7, "shot": 1, "picked": False, "say": "So.", "file": GATOR,
                                         "shown": True, "seconds": 1.0, "behind_s": 2.0}, None)
        behind = make_short.pick_row_text({"line": 1, "shot": 2, "picked": True, "query": "deer", "say": "So.",
                                           "file": DEER, "shown": True, "seconds": 0.0, "behind_s": 2.0}, None)
        hidden = make_short.pick_row_text({"line": 7, "shot": 1, "picked": False, "say": "So.", "file": GATOR,
                                           "shown": False}, None)
        return (run["ready"] is False and len(why) == 1 and "line 7, shot 1" in why[0] and Path(GATOR).name in why[0]
                and "never gets on screen" in why[0] and sheet_made and nothing_logged
                and ending["ready"] is False and len(ending_why) == 1 and Path(AIRBOAT).name in ending_why[0]
                and good["ready"] and set(used[0]["files"]) == {AIRBOAT, DEER, GATOR}
                and [s["name"] for s in used] == [good["out"].name]
                and "1.0 s on screen" in text and "behind" not in text and "2.0 s behind a text card" in behind
                and "NOT SHOWN" in hidden and "on screen" in hidden)


@check
def the_next_short_avoids_the_last_ones_pictures():
    """after a Short is made, another Short asking for the same thing gets a different picture, while making the first
    Short again keeps its own"""
    with tempfile.TemporaryDirectory() as tmp:
        one = short_script()
        one["lines"][-1]["beats"][0] = {"beat": "card", "file": "rockstar/" + HELI}    # so the alligator stays unused
        first = short_run(tmp, one)
        other = json.loads(json.dumps(one))
        other["title"] = "GTA 6 has a swamp and it looks UNREAL..."
        other["lines"][0]["beats"][0] = {"beat": "full", "query": "swamp"}
        second = short_run(tmp, other)
        again = short_run(tmp, one)
        pick = lambda run: run["rendered"][0]["lines"][0]["beats"][0]["file"]
        return (not first["error"] and not second["error"] and pick(first) == "rockstar/" + AIRBOAT
                and pick(second) == "rockstar/" + GATOR and pick(again) == "rockstar/" + AIRBOAT
                and len(picker.load_used(first["shorts"] / "_used_media.json")) == 2)


@check
def dec15_a_shorts_folder_says_whether_it_is_ready():
    """Gemini #4 (Dec 15): a NOT READY render left short.mp4 and upload.txt in its folder with nothing that said so. Now
    log.json has "ready" and "not_ready" (every reason the last line names), and NOT READY.txt has the reasons too; a
    later render of the same folder that is READY says so and takes NOT READY.txt away; what else is in log.json stays. A
    run that stops in the middle of its checks leaves a log that says not ready, never one that says nothing"""
    read = lambda run: json.loads((run["out"] / "log.json").read_text(encoding="utf-8"))
    cutscene = [("driving", 0.0, 11.0), ("cutscene", 11.0, 20.0)]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        bad = gameplay_run(t, segments=cutscene, pacing={"length_s": 70.0, "length_ok": False})
        log_bad, note = read(bad), bad["out"] / "NOT READY.txt"
        text = note.read_text(encoding="utf-8") if note.is_file() else ""
        good = gameplay_run(t)
        log_good, gone = read(good), not note.exists()
        real = make_short.gameplay_checks

        def stops(*a, **k):
            raise KeyboardInterrupt
        make_short.gameplay_checks = stops
        try:
            gameplay_run(t)
            stopped = "went on"
        except KeyboardInterrupt:
            stopped = json.loads((good["out"] / "log.json").read_text(encoding="utf-8"))
        finally:
            make_short.gameplay_checks = real
    why = log_bad.get("not_ready") or []
    return (bad["ready"] is False and log_bad.get("ready") is False and len(why) >= 2 and "70.0 s" in why[0]
            and any("not clean" in w for w in why) and all(w in text for w in why) and all(w in bad["why"] for w in why)
            and good["ready"] and log_good.get("ready") is True and log_good.get("not_ready") == [] and gone
            and bool(log_good["visuals"]) and "payoff_first" in log_good and stopped != "went on"
            and stopped.get("ready") is False and "did not finish" in " ".join(stopped.get("not_ready") or [])), (
        why, text[:300], gone, stopped if isinstance(stopped, str) else stopped.get("not_ready"))


@check
def dec15_a_short_is_never_ready_when_the_library_cant_be_read():
    """Gemini #3: the lock checks read a library.json that is cut short as an empty one, so a lock on a recording that has
    left input no longer blocked its saved clips, and the Short was READY. make_short stops with index.StateError now (main
    prints ERROR, exit 2), records nothing, and the Short's folder says not ready"""
    import index
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "library").mkdir()
        (t / "library" / "library.json").write_bytes(b'{"videos": {"Grand')
        try:
            run = gameplay_run(t)
            got = f"no error, ready {run['ready']}"
        except index.StateError as e:
            got = str(e)
        logs = [json.loads(p.read_text(encoding="utf-8")) for p in (t / "shorts").glob("*/log.json")]
        used = sorted(p.name for p in (t / "shorts").iterdir() if p.is_file())
    return ("library.json can't be read" in got and len(logs) == 1 and logs[0].get("ready") is False and used == []), (
        got, used, [x.get("ready") for x in logs])


@check
def dec15_make_short_holds_the_records_once_and_is_not_ready_when_it_cant_write_them():
    """Known #9 (Dec 15): a READY Short's pictures and footage are written down with the records held (heavy.records, one
    hold for both, the lock bank.py posted takes). When another program keeps them for longer than the wait, the Short is NOT
    READY and says why, and neither record is changed"""
    import heavy
    import index
    import time
    swaps, real_swap, old = [], index.swap_in, getattr(heavy, "RECORDS_WAIT_S", None)
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "good" / "shorts"

        def swap(t, path):
            if Path(path).parent.name == "shorts":
                swaps.append((Path(path).name, (heavy.holder(shorts / "_records_lock.json") or {}).get("token")))
            return real_swap(t, path)
        index.swap_in = swap
        try:
            good = gameplay_run(Path(tmp) / "good")
        finally:
            index.swap_in = real_swap
        late = Path(tmp) / "late" / "shorts"
        late.mkdir(parents=True)
        lock = late / "_records_lock.json"
        lock.write_text(json.dumps({"pid": os.getppid(), "what": "bank.py posted", "token": "x", "created": time.time()}),
                        encoding="utf-8")
        heavy.RECORDS_WAIT_S = 0.3
        try:
            bad = gameplay_run(Path(tmp) / "late")
        finally:
            heavy.RECORDS_WAIT_S = old
        left = sorted(p.name for p in late.iterdir() if p.is_file())
    return (good["ready"] and [n for n, _ in swaps] == ["_used_media.json", "_used_footage.json"]
            and swaps[0][1] and swaps[0][1] == swaps[1][1] and bad["ready"] is False and "bank.py posted" in bad["why"]
            and "could not be written down" in bad["why"] and left == ["_records_lock.json"]), (swaps, bad["why"], left)


# --- make_short.py on the owner's own gameplay (G#1b, Nov 29) ---

GAME_STEM = "Grand Theft Auto VI_20261101120000"
GAME = f"input/{GAME_STEM}.mp4"


class GameChecker:
    """A stand-in for safety.Checker: every sheet answers no, except the seconds `answers` names ({second: {key: True,
    "note": "..."}}); the subtitle band reads `subtitles` ({second: text}) and is empty elsewhere."""
    model = "fake"

    def __init__(self, answers=None, subtitles=None):
        self.answers, self.subtitles = answers or {}, subtitles or {}
        self.calls, self.cached, self.seconds, self.unloaded = 0, 0, 0.0, []

    def look(self, path, a, b, every, work):
        out, t = [], a
        while t < b - 1e-6:
            got = next((v for s, v in self.answers.items() if t <= s < t + every), {})
            out.append({"from_s": t, "to_s": min(b, t + every), "file": "", "error": None,
                        "answer": {"note": "Player drives a car down a road.", **{k: False for k in safety.WHAT},
                                   **{k: False for k in safety.SEEN}, **got}})
            t += every
        self.calls += len(out)
        return out

    def read(self, path, a, b, work):
        return [(float(t), self.subtitles.get(t, "")) for t in range(int(a), int(b) + 1) if a <= t < b]

    def unload(self, model):
        self.unloaded.append(model)


def gameplay_run(tmp, segments=None, used=None, never=(), checker=None, hear=None, indexed=True, sheets=(), script=None,
                 visuals=None, **more):
    """make_short on a script whose first shot is 1.6 s of the owner's recording at 0:10, the loop ending 1.5 s before it:
    a tiny real video, a made-up index (segments: (activity, start, end), default driving 0-20 s), _used_footage.json
    (used), the bank's never_used, and stand-ins for the safety question (checker) and Whisper (hear)."""
    tmp = Path(tmp)
    video = tmp / "gta" / GAME
    video.parent.mkdir(parents=True, exist_ok=True)
    if not video.is_file():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:d=20:r=5", "-c:v", "libx264",
                        "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True)
    lib = tmp / "library"
    if indexed:
        (lib / GAME_STEM).mkdir(parents=True, exist_ok=True)
        segs = segments or [("driving", 0.0, 20.0)]
        (lib / GAME_STEM / "index.json").write_text(json.dumps({
            "video": {"stem": GAME_STEM, "path": str(video)}, "profile": {"name": "gta6"}, "every": 6.0,
            "sheets": [{"t": t, "notable": n} for t, n in sheets],
            "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k in ("cutscene", "menu_map", "loading", "phone")}
                         for k, a, b in segs]}), encoding="utf-8")
    (tmp / "shorts").mkdir(exist_ok=True)
    if used is not None:
        (tmp / "shorts" / "_used_footage.json").write_text(json.dumps(used), encoding="utf-8")
    bank = tmp / "content_bank.json"
    bank.write_text(json.dumps({"moments": [], "never_used": list(never)}), encoding="utf-8")
    if script is None:
        script = short_script()
        script["lines"][0]["beats"][0] = {"beat": "full", "file": GAME, "at": "0:10.0"}
    visuals = visuals if visuals is not None else [{"line": 1, "source": f"{GAME}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": 1.6, "start_s": 0.0},
               {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 1.6},
               {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5},
               {"line": 7, "source": f"{GAME}@0:10.0, focus 0.5", "source_start_s": 8.5, "seconds": 1.5, "loop_tail": True,
                "start_s": 34.5}]
    checker = checker if checker is not None else GameChecker()
    run = short_run(tmp, script, visuals=visuals,
                    checker=(None if checker == "default" else (lambda game: checker) if isinstance(checker, GameChecker)
                             else checker),
                    hear=hear or (lambda path: {"words": 40, "early": [], "later": []}), library_dir=lib, bank_file=bank,
                    **more)
    run["used"] = json.loads((tmp / "shorts" / "_used_footage.json").read_text(encoding="utf-8")) \
        if (tmp / "shorts" / "_used_footage.json").is_file() else None
    run["why"] = " ".join(line for line in run["lines"] if line.startswith(("NOT READY", "FLAG")))
    run["checker"] = checker
    return run


@check
def make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked():
    """G#1b (Nov 29): make_short.py rendered the owner's PS5 recordings ("file": "input/...") with no check at all. Now
    every second of it that gets on screen (the beat and the loop ending's repeat) must be clean in the index, never posted
    or rejected (an unposted render doesn't count: only posting locks footage), and not what the bank never shows; a READY
    Short records those seconds in _used_footage.json as "rendered", never locked, and a NOT READY one records nothing"""
    with tempfile.TemporaryDirectory() as tmp:
        good = gameplay_run(Path(tmp) / "good")
        draft = gameplay_run(Path(tmp) / "draft", used={"shorts": [{"name": "a draft", "spans": [[GAME_STEM, 9.0, 12.0]],
                                                                    "status": "rendered"}]})
        cut = gameplay_run(Path(tmp) / "cut", segments=[("driving", 0.0, 11.0), ("cutscene", 11.0, 20.0)])
        posted = gameplay_run(Path(tmp) / "posted", used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 11.0, 13.0]],
                                                                      "status": "posted"}]})
        loop = gameplay_run(Path(tmp) / "loop", used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 8.0, 9.0]]}]})
        rejected = gameplay_run(Path(tmp) / "rejected", used={"shorts": [], "rejected": [{"id": "x", "spans": [[GAME_STEM, 10.5, 10.8]]}]})
        never = gameplay_run(Path(tmp) / "never", never=[{"id": "m1", "video": GAME_STEM, "start_s": 11.0, "end_s": 12.0,
                                                           "why": ["a body with blood"]}])
    mine = [e for e in (good["used"] or {}).get("shorts", []) if e["name"] == good["out"].name]
    kept = [e for e in (draft["used"] or {}).get("shorts", []) if e["name"] == draft["out"].name]
    bad = {"cut": cut, "posted": posted, "loop": loop, "rejected": rejected, "never": never}
    return (good["ready"] and len(mine) == 1 and mine[0]["status"] == "rendered"
            and sorted(mine[0]["spans"]) == [[GAME_STEM, 8.5, 10.0], [GAME_STEM, 10.0, 11.6]]
            and draft["ready"] and kept and kept[0]["status"] == "rendered"
            and all(r["ready"] is False and r["error"] is None for r in bad.values())
            and "not clean" in cut["why"] and "posted or rejected" in posted["why"] and "posted or rejected" in loop["why"]
            and "posted or rejected" in rejected["why"] and "never shows m1" in never["why"]
            and all(not any(e["name"] == r["out"].name for e in (r["used"] or {}).get("shorts", [])) for r in bad.values()),
            {k: r["why"] for k, r in {"good": good, **bad}.items()})


@check
def make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed():
    """G#1b: the owner's gameplay in a make_short Short gets /launch's safety checks (safety.check_moment's meaning): a
    phone, menu, loading screen or cutscene in the frames, a child near shooting (never shown), blood or swearing in the
    subtitles in the Short's first 7 s, and a swear heard in the first 7 s make it NOT READY; blood or a swear later are
    flags. A safety question that can't run (no Ollama) is NOT READY, never a pass; no faster-whisper is the "listen
    once" flag /launch gives; the model is unloaded before Whisper; a recording with no index is flagged NOT INDEXED"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        phone = gameplay_run(t / "phone", checker=GameChecker({10.5: {"phone_screen": True}}))
        child = gameplay_run(t / "child", checker=GameChecker({10.0: {"note": "A child stands by the road."},
                                                               11.0: {"shooting": True}}))
        gore = gameplay_run(t / "gore", checker=GameChecker({10.5: {"blood_or_gore": True}}))
        late_blood = gameplay_run(t / "late", checker=GameChecker({8.5: {"blood_or_gore": True}}))
        sub = gameplay_run(t / "sub", checker=GameChecker({10.0: {"subtitles": True}}, {10: "Get the fuck out"}))

        def no_ollama(game):
            raise RuntimeError("Ollama is not running")
        down = gameplay_run(t / "down", checker=no_ollama)
        early = gameplay_run(t / "early", hear=lambda p: {"words": 9, "early": [(1.2, "shit")], "later": []})
        later = gameplay_run(t / "later", hear=lambda p: {"words": 9, "early": [], "later": [(20.0, "shit")]})
        deaf = gameplay_run(t / "deaf", hear=lambda p: None)
        bare = gameplay_run(t / "bare", indexed=False)
        order = []
        ck = GameChecker()
        ck.unload = lambda model: order.append("unload")
        heard = gameplay_run(t / "order", checker=ck, hear=lambda p: order.append("hear") or {"words": 1, "early": [], "later": []})
    stopped = {"phone": phone, "child": child, "gore": gore, "sub": sub, "down": down, "early": early}
    return (all(r["ready"] is False for r in stopped.values()) and "phone" in phone["why"] and "child" in child["why"]
            and "first 7 s" in gore["why"] and "first 7 s" in sub["why"] and "safety question could not run" in down["why"]
            and "swear" in early["why"].lower()
            and late_blood["ready"] and "BLOOD" in late_blood["why"] and later["ready"] and "SWEARING" in later["why"]
            and deaf["ready"] and "listen once" in deaf["why"]
            and bare["ready"] and "NOT INDEXED" in bare["why"] and order == ["unload", "hear"],
            {k: r["why"] for k, r in {**stopped, "late": late_blood, "later": later, "deaf": deaf, "bare": bare}.items()})


@check
def make_short_takes_the_heavy_lock_and_leaves_shorts_without_gameplay_alone():
    """G#1b: make_short.py's own run takes heavy.py's lock (one heavy job at a time), as footage_short.py does; a Short of
    Rockstar's pictures only asks no safety question, writes no _used_footage.json and is READY as before"""
    text = (Path(make_short.__file__).parent / "make_short.py").read_text(encoding="utf-8")
    tail = text[text.index('if __name__ == "__main__":'):]
    asked = []
    with tempfile.TemporaryDirectory() as tmp:
        every = [{"line": 1, "source": f"rockstar/{AIRBOAT}@0.3,0.6", "behind": None, "seconds": 1.6},
                 {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0},
                 {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0}]
        run = short_run(tmp, short_script(), visuals=every, checker=lambda game: asked.append(game),
                        hear=lambda p: asked.append(p))
        none_written = not (Path(tmp) / "shorts" / "_used_footage.json").exists()
    return ('heavy.main_guard("make_short.py")' in tail and tail.index("main_guard") < tail.index("main()")
            and run["ready"] and not asked and none_written), (run["lines"][-1:], asked)


@check
def dec1_2_a_55_word_script_may_render_and_54_words_may_not():
    """Dec 1 (the owner): info Shorts may be shorter. The spoken-word floor is 55 (it was 85; the ceiling was 115 until
    Dec 6, now 200), so a 55-word script passes the word check (since Dec 6 with no word-count warning; until then a
    warning, about 95-105 filled 34-39 s) and 54 words stop it before anything renders, with a reason that names 55-200
    and the 18-60 s bar"""
    base = short_script()
    s55 = short_script(lines=base["lines"][:4])                                  # 10 + 9 + 18 + 18 words
    s54 = short_script(lines=[dict(base["lines"][0], say="The game launches on November 19. Here's why.")]
                       + base["lines"][1:4])
    s54["lines"][1] = dict(base["lines"][1], say="The download is over 200 gigabytes, across six huge regions.")  # 8+10+36
    got = {n: make_short.check_script(s, FACTS, fake_tags(), today="2026-11-11") for n, s in ((55, s55), (54, s54))}
    words = {n: r["words"] for n, r in got.items()}
    too_few = [p for p in got[54]["problems"] if "spoken words" in p]
    return (words == {55: 55, 54: 54} and not any("spoken words" in p for p in got[55]["problems"])
            and not any("spoken words" in w for w in got[55]["warnings"]) and len(too_few) == 1
            and "54 spoken words" in too_few[0] and "55-200" in too_few[0] and "18-60 s" in too_few[0]
            and make_short.WORDS_LIMIT == (55, 200) and make_short.WORDS_TARGET == (55, 200)), (
        words, got[55]["problems"], too_few)


@check
def dec6_a_190_word_58_s_short_is_ready_and_201_words_or_60_5_s_is_not():
    """Dec 6 (the owner): "5 things I tested in GTA 6" is 5 tests of 10-12 s, 50-60 s and about 170-200 spoken words.
    A script of 190 spoken words passes the word check with no word warning (200 too), and rendered to 58 s it is READY:
    explainer's own length check (pacing_report, runtime_warnings) puts 58 s and 60 s inside the 18-60 s target. 201
    words stop it before anything renders, with a reason that names 55-200 and the 18-60 s bar; a render of 60.1 s or
    60.5 s is outside the target (a warning that names 18-60 s) and NOT READY"""
    import explainer
    base = short_script()                                                      # 98 spoken words
    filler = base["lines"][2]                                                  # 18 words
    s190 = short_script(lines=base["lines"][:-1] + [filler] * 5 + [dict(filler, say="Plain words.")] + base["lines"][-1:])
    s200 = short_script(lines=s190["lines"] + [dict(filler, say="These plain words only fill the time for this count.")])
    s201 = short_script(lines=s190["lines"] + [dict(filler, say="These plain words only fill the time for this count again.")])
    got = {n: make_short.check_script(s, FACTS, fake_tags(), today="2026-11-11") for n, s in ((190, s190), (200, s200),
                                                                                             (201, s201))}
    words = {n: r["words"] for n, r in got.items()}
    about_words = {n: [m for m in r["problems"] + r["warnings"] if "spoken words" in m] for n, r in got.items()}

    def cuts(total_s):                                                         # a cut every 2 s: 4-5 every 10 s
        return [(float(t), f"cut to shot {t}") for t in range(2, int(total_s) + 1, 2) if t < total_s]

    def rendered(total_s):
        report = explainer.pacing_report(cuts(total_s), total_s, 190)
        with tempfile.TemporaryDirectory() as tmp:
            return report, short_run(tmp, s190, pacing=report)
    report58, run58 = rendered(58.0)
    report605, run605 = rendered(60.5)
    with tempfile.TemporaryDirectory() as tmp:
        run201 = short_run(tmp, s201)
    over = explainer.runtime_warnings(60.1)
    return (words == {190: 190, 200: 200, 201: 201} and about_words[190] == [] and about_words[200] == []
            and got[190]["problems"] == [] and len(about_words[201]) == 1 and about_words[201][0] in got[201]["problems"]
            and "201 spoken words" in about_words[201][0] and "55-200" in about_words[201][0]
            and "18-60 s" in about_words[201][0]
            and run201["error"] and "201 spoken words" in run201["error"] and run201["rendered"] == []
            and explainer.runtime_warnings(58.0) == [] and explainer.runtime_warnings(60.0) == []
            and explainer.pacing_report([], 60.0, 200)["length_ok"] and "inside" in explainer.runtime_note(58.0)
            and report58["length_ok"] and report58["warnings"] == [] and run58["error"] is None and run58["ready"]
            and len(over) == 1 and "over the 18-60 s target" in over[0]
            and not explainer.pacing_report([], 60.1, 200)["length_ok"]
            and not report605["length_ok"] and run605["error"] is None and not run605["ready"]
            and any("60.5 s long; the target is 18-60 s" in line for line in run605["lines"])), (
        words, about_words, report58.get("warnings"), run58["error"], run58["lines"][-2:], run605["lines"][-2:], over)


# --- Owner-approved seconds (Dec 1): the index's "cutscene" and "phone" labels let through inside them only ---

WHY_CRASH = "my crash in the crash cam, watched: not a story cutscene"


def approved_script(*spans, file=GAME):
    """gameplay_run's script (the owner's recording at 0:10 in line 1) with an "approved" entry for each (from_s, to_s)."""
    script = short_script()
    script["lines"][0]["beats"][0] = {"beat": "full", "file": GAME, "at": "0:10.0"}
    if spans:
        script["approved"] = [{"file": file, "from_s": a, "to_s": b, "why": WHY_CRASH} for a, b in spans]
    return script


@check
def dec1_1_approved_seconds_let_the_index_s_cutscene_and_phone_labels_through_inside_them_only():
    """Dec 1 (the owner): a script may list seconds the owner watched ("approved": [{"file", "from_s", "to_s", "why"}]).
    Inside them only, the index's "cutscene" and "phone" labels are let through (flagged APPROVED); the same seconds
    without the approval are NOT READY; a menu or a loading screen inside an approved span is NOT READY; seconds just
    outside a span, where the label goes on, are NOT READY (the Short shows 8.5-11.6 s: its loop ending's 8.5-10.0 and
    its shot's 10.0-11.6); and the safety question and the footage locks still stop it inside an approved span (Dec 1 b:
    the safety question's "menu or map" answer; its cutscene and phone answers are flags there now, checked by
    dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags_not_blocks)"""
    cut = [("driving", 0.0, 8.0), ("cutscene", 8.0, 12.0), ("driving", 12.0, 20.0)]
    long_cut = [("driving", 0.0, 5.0), ("cutscene", 5.0, 15.0), ("driving", 15.0, 20.0)]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        runs = {
            "approved": gameplay_run(t / "a", segments=cut, script=approved_script((8.0, 12.0))),
            "phone": gameplay_run(t / "p", script=approved_script((8.0, 12.0)),
                                  segments=[("driving", 0.0, 8.0), ("phone", 8.0, 12.0), ("driving", 12.0, 20.0)]),
            "unapproved": gameplay_run(t / "u", segments=cut, script=approved_script()),
            "menu": gameplay_run(t / "m", script=approved_script((8.0, 12.0)), segments=[
                ("driving", 0.0, 8.0), ("cutscene", 8.0, 10.5), ("menu_map", 10.5, 11.0), ("cutscene", 11.0, 12.0),
                ("driving", 12.0, 20.0)]),
            "loading": gameplay_run(t / "l", script=approved_script((8.0, 12.0)), segments=[
                ("driving", 0.0, 8.0), ("phone", 8.0, 10.5), ("loading", 10.5, 11.0), ("phone", 11.0, 12.0),
                ("driving", 12.0, 20.0)]),
            "before": gameplay_run(t / "b", segments=long_cut, script=approved_script((8.6, 15.0))),
            "after": gameplay_run(t / "f", segments=long_cut, script=approved_script((5.0, 11.5))),
            "safety": gameplay_run(t / "s", segments=cut, script=approved_script((8.0, 12.0)),
                                   checker=GameChecker({10.5: {"menu_or_map": True}})),
            "posted": gameplay_run(t / "x", segments=cut, script=approved_script((8.0, 12.0)),
                                   used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 10.5, 11.0]], "status": "posted"}]}),
        }
    why = {k: r["why"] for k, r in runs.items()}
    passed = [k for k in ("approved", "phone") if runs[k]["ready"] and "APPROVED" in why[k]]
    stopped = [k for k in ("unapproved", "menu", "loading", "before", "after", "safety", "posted")
               if runs[k]["ready"] is False and runs[k]["error"] is None]
    return (passed == ["approved", "phone"] and len(stopped) == 7
            and all("not clean" in why[k] for k in ("unapproved", "menu", "loading", "before", "after"))
            and "menu or map" in why["safety"] and "posted or rejected" in why["posted"]), why


@check
def dec1_1_approvals_are_printed_before_the_render_written_down_and_a_wrong_one_stops_the_short():
    """Dec 1: each approval is printed before the render (and by --check), and written to log.json ("approved") and
    claims.txt; explainer.py never sees the key. A wrong approval stops the Short before anything renders: not a list,
    a key missing or another key (no bare true), from_s not before to_s or not a second, no why, or a file the script
    doesn't show"""
    cut = [("driving", 0.0, 8.0), ("cutscene", 8.0, 12.0), ("driving", 12.0, 20.0)]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        run = gameplay_run(t / "a", segments=cut, script=approved_script((8.0, "0:12")))
        lines = run["lines"]
        said = [n for n, line in enumerate(lines) if line.startswith("  APPROVED by you:")]
        folder = [n for n, line in enumerate(lines) if line.startswith("Folder:")]
        log = json.loads((run["out"] / "log.json").read_text(encoding="utf-8"))
        claims = (run["out"] / "claims.txt").read_text(encoding="utf-8")
        checked = gameplay_run(t / "c", segments=cut, script=approved_script((8.0, 12.0)), check_only=True)
        wrong = []
        for bad in ({"approved": True}, {"approved": [{"file": GAME, "from_s": 8, "to_s": 12}]},
                    {"approved": [{"file": GAME, "from_s": 8, "to_s": 12, "why": "x", "by": "owner"}]},
                    {"approved": [{"file": GAME, "from_s": 12, "to_s": 8, "why": "x"}]},
                    {"approved": [{"file": GAME, "from_s": -1, "to_s": 8, "why": "x"}]},
                    {"approved": [{"file": GAME, "from_s": 8, "to_s": 12, "why": " "}]},
                    {"approved": [{"file": "input/Grand Theft Auto VI_20261101130000.mp4", "from_s": 8, "to_s": 12,
                                   "why": "x"}]}):
            r = gameplay_run(t / f"w{len(wrong)}", segments=cut, script={**approved_script(), **bad})
            wrong.append((r["error"] or "", r["rendered"]))
    entry = {"file": GAME, "from_s": 8.0, "to_s": 12.0, "why": WHY_CRASH, "labels": ["cutscene", "phone"]}
    return (run["ready"] and len(said) == 1 and folder and said[0] < folder[0] and WHY_CRASH in lines[said[0]]
            and "0:08.0-0:12.0" in lines[said[0]] and log.get("approved") == [entry]
            and "APPROVED BY YOU" in claims and WHY_CRASH in claims and "approved" not in run["rendered"][0]
            and any(line.startswith("  APPROVED by you:") for line in checked["lines"]) and checked["rendered"] == []
            and all("approved" in e and rendered == [] for e, rendered in wrong)), (lines, log.get("approved"), wrong)


class BlankChecker(GameChecker):
    """GameChecker whose sheet holding second `at` has no usable answer (the model's reply didn't fit)."""

    def __init__(self, at, answers=None):
        super().__init__(answers)
        self.at = at

    def look(self, path, a, b, every, work):
        return [dict(s, answer=None, error="not json") if s["from_s"] <= self.at < s["to_s"] else s
                for s in super().look(path, a, b, every, work)]


@check
def dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags_not_blocks():
    """Dec 1 b (the owner): inside seconds the owner approved, the safety question's "phone on screen" and "cutscene"
    answers become FLAGs instead of blocks, like meme mode's approved_side_encounter. A menu or map, a loading or black
    screen, a sheet with no usable answer, a child near shooting and blood in the first 7 s still block there. Outside
    approved seconds nothing changes: no approval, or a sheet that reaches outside the approval (the loop ending's
    8.5-9.5 s against an approval from 9.0 s), still blocks. The Short shows 8.5-11.6 s; its first 7 s are 10.0-11.6 s"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        inside = approved_script((8.0, 12.0))
        runs = {
            "phone": gameplay_run(t / "p", script=inside, checker=GameChecker({10.5: {"phone_screen": True}})),
            "cutscene": gameplay_run(t / "c", script=inside, checker=GameChecker({9.0: {"cutscene": True}})),
            "unapproved": gameplay_run(t / "u", script=approved_script(),
                                       checker=GameChecker({10.5: {"phone_screen": True}})),
            "edge": gameplay_run(t / "e", script=approved_script((9.0, 12.0)),
                                 checker=GameChecker({8.7: {"phone_screen": True}})),
            "menu": gameplay_run(t / "m", script=inside, checker=GameChecker({10.5: {"menu_or_map": True}})),
            "loading": gameplay_run(t / "l", script=inside, checker=GameChecker({9.0: {"loading_or_black": True}})),
            "blank": gameplay_run(t / "b", script=inside, checker=BlankChecker(9.0)),
            "child": gameplay_run(t / "k", script=inside, checker=GameChecker({10.0: {"note": "A child stands by the road."},
                                                                               11.0: {"shooting": True}})),
            "gore": gameplay_run(t / "g", script=inside, checker=GameChecker({10.5: {"blood_or_gore": True}})),
        }
    why = {k: r["why"] for k, r in runs.items()}
    flagged = [k for k, what in (("phone", "phone on screen"), ("cutscene", "cutscene")) if runs[k]["ready"]
               and any(line.startswith("FLAG") and "APPROVED" in line and what in line and WHY_CRASH in line
                       for line in runs[k]["lines"])]
    stopped = [k for k in ("unapproved", "edge", "menu", "loading", "blank", "child", "gore")
               if runs[k]["ready"] is False and runs[k]["error"] is None]
    return (flagged == ["phone", "cutscene"] and len(stopped) == 7
            and "phone on screen" in why["unapproved"] and "phone on screen" in why["edge"]
            and "menu or map" in why["menu"] and "loading or black" in why["loading"]
            and "no usable answer" in why["blank"] and "child" in why["child"] and "first 7 s" in why["gore"]), why


WHY_TATTOO = "I watched it: a red tattoo, not blood"


def blood_script(*spans, **more):
    """gameplay_run's script with a "blood": true approval for each (from_s, to_s)."""
    script = approved_script(*spans)
    for x in script.get("approved", []):
        x.update({"why": WHY_TATTOO, "blood": True}, **more)
    return script


@check
def dec24_the_owner_can_say_that_what_looks_like_blood_is_not_in_the_exact_seconds_they_watched():
    """Dec 24 (the owner: a man's red tattoo was taken for blood, and a body with blood is never shown): an approval with
    "blood": true lets the pair "a body and blood" through, as a flag with the owner's reason, where every look that saw blood
    lies wholly inside those seconds, by the answer or by its note. The Short shows 10.0-11.6 s and ends on 8.5-10.0 s"""
    lies = {"note": "A man's dead body on the grass, blood on his arm.", "blood_or_gore": True}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        runs = {
            "approved": gameplay_run(t / "a", script=blood_script((8.0, 10.0)), checker=GameChecker({9.0: lies})),
            "no approval": gameplay_run(t / "n", script=approved_script(), checker=GameChecker({9.0: lies})),
            "another kind": gameplay_run(t / "k", script=approved_script((8.0, 10.0)), checker=GameChecker({9.0: lies})),
            "a look reaches out": gameplay_run(t / "o", script=blood_script((8.6, 10.0)), checker=GameChecker({9.0: lies})),
            "other seconds": gameplay_run(t / "s", script=blood_script((12.0, 14.0)), checker=GameChecker({9.0: lies})),
            "blood beside them": gameplay_run(t / "b", script=blood_script((8.0, 9.5)),
                                              checker=GameChecker({9.0: lies, 9.7: {"blood_or_gore": True}})),
            "the index saw it": gameplay_run(t / "i", script=blood_script((8.0, 10.0)), checker=GameChecker({9.0: lies}),
                                             sheets=((6.0, "A man lies in blood on the grass."),)),
        }
        # The same seconds of another recording that the script shows too: that approval says nothing about this one
        second = "input/Grand Theft Auto VI_20261101130000.mp4"
        other = blood_script((8.0, 10.0), file=second)
        other["lines"][1]["beats"][0] = {"beat": "full", "file": second, "at": "0:14.0"}
        (t / "r" / "gta" / "input").mkdir(parents=True)
        shutil.copy(t / "a" / "gta" / GAME, t / "r" / "gta" / second)
        runs["another recording"] = gameplay_run(t / "r", script=other, checker=GameChecker({9.0: lies}))
        log = json.loads((runs["approved"]["out"] / "log.json").read_text(encoding="utf-8"))
        claims = (runs["approved"]["out"] / "claims.txt").read_text(encoding="utf-8")
    why = {k: r["why"] for k, r in runs.items()}
    flag = [x for x in runs["approved"]["lines"] if x.startswith("FLAG: APPROVED") and "blood" in x and WHY_TATTOO in x]
    stopped = [k for k, r in runs.items() if r["ready"] is False and r["error"] is None and "never shown: a body at" in why[k]]
    return (runs["approved"]["ready"] and len(flag) == 1 and "FLAG: BLOOD at" in " ".join(runs["approved"]["lines"])
            and stopped == [k for k in runs if k != "approved"]
            and log["approved"] == [{"file": GAME, "from_s": 8.0, "to_s": 10.0, "why": WHY_TATTOO, "labels": ["blood"]}]
            and WHY_TATTOO in claims and "not blood" in claims), (why, log.get("approved"))


@check
def dec24_a_blood_approval_covers_nothing_but_blood():
    """Everything else stays blocked in those seconds: the cutscene and phone labels and answers, a menu, a child near harm (blood
    counts there as before), blood in the Short's first 7 s, what the bank never shows, posted footage, and a look with no
    answer. "blood" is true or left out, and never together with "map": each approval says one thing"""
    lies, inside = {"note": "A man's dead body on the grass.", "blood_or_gore": True}, blood_script((8.0, 12.0))
    cut = [("driving", 0.0, 8.0), ("cutscene", 8.0, 12.0), ("driving", 12.0, 20.0)]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        runs = {
            "not clean": gameplay_run(t / "c", script=inside, segments=cut),
            "phone on screen": gameplay_run(t / "p", script=inside, checker=GameChecker({9.0: {"phone_screen": True}})),
            "menu or map": gameplay_run(t / "m", script=inside, checker=GameChecker({9.0: {"menu_or_map": True}})),
            "a child": gameplay_run(t / "k", script=inside, checker=GameChecker({9.0: {**lies, "note": "A child near a dead body."}})),
            "first 7 s": gameplay_run(t / "f", script=inside, checker=GameChecker({10.5: lies})),
            "the bank never shows": gameplay_run(t / "b", script=inside, checker=GameChecker({9.0: lies}), never=[
                {"id": "x-1", "video": GAME_STEM, "start_s": 8.0, "end_s": 10.0, "why": ["a body at 0:08 and blood at 0:09"]}]),
            "posted or rejected": gameplay_run(t / "u", script=inside, checker=GameChecker({9.0: lies}), used={
                "shorts": [{"name": "old", "spans": [[GAME_STEM, 9.0, 9.5]], "status": "posted"}]}),
            "no usable answer": gameplay_run(t / "n", script=inside, checker=BlankChecker(9.0)),
        }
        wrong = [gameplay_run(t / f"w{n}", script=blood_script((8.0, 10.0), **bad)) for n, bad in enumerate(
            ({"blood": False}, {"blood": "yes"}, {"map": True}, {"why": " "}))]
    why = {k: r["why"] for k, r in runs.items()}
    return (all(r["ready"] is False and r["error"] is None and k in why[k] for k, r in runs.items())
            and all("approved" in (r["error"] or "") and r["rendered"] == [] for r in wrong)), (why, [r["error"] for r in wrong])


# --- Payoff first (Nov 30): an info Short opens at 0:00 on the result it promises ---

PAYOFF_BEAT = {"beat": "full", "file": GAME, "at": "0:12.0", "payoff_at": "0:14.5", "payoff": True}
FLASH = {"line": 1, "source": f"{GAME}@0:14.5", "source_start_s": 14.5, "seconds": 2.0, "start_s": 0.0}
WORDS = [{"text": "THE", "start_s": 0.05, "end_s": 0.2}]


def payoff_script(beat=None, **changes):
    """short_script with the owner's recording in line 1 (0:10) and the payoff (0:12, the result on screen at 0:14.5) as
    line 6's shot; line 7 (the gator) closes. Since Dec 19 the flash is asked for ("open_on": "payoff"): every check of the
    payoff-first opening needs it."""
    script = short_script(**{"open_on": "payoff", **changes})
    script["lines"][0]["beats"][0] = {"beat": "full", "file": GAME, "at": "0:10.0"}
    script["lines"][5]["beats"] = [dict(beat or PAYOFF_BEAT)]
    return script


def payoff_visuals(first=FLASH, loop=False):
    """A payoff-first render's log: the flash, line 1's own shots, the full payoff, the closing gator (and a loop
    ending only if asked)."""
    out = [first, {"line": 1, "source": f"{GAME}@0:10.0", "source_start_s": 10.0, "seconds": 1.6, "start_s": 2.0},
           {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 3.6},
           {"line": 6, "source": f"{GAME}@0:12.0", "source_start_s": 12.0, "seconds": 2.0, "start_s": 28.0},
           {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 3.0, "start_s": 33.0}]
    return out + ([{"line": 7, "source": f"{GAME}@0:14.5", "source_start_s": 13.0, "seconds": 1.5, "loop_tail": True,
                    "start_s": 34.5}] if loop else [])


@check
def payoff_first_opens_on_the_payoff_and_ends_without_the_loop_ending():
    """Nov 30 (the owner: open on the action). A beat marked "payoff": true is the shot of the result; the Short opens at
    0:00 on 2 s of it (from payoff_at, the second the result is on screen), with the hook line over it, then line 1's own
    shots; the full payoff stays where the script has it; there is no loop ending (it would repeat the payoff straight
    after the full payoff). explainer.py never sees make_short's own keys. log.json says how it opened, and the READY
    Short records the flash's seconds like any other footage"""
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp), script=payoff_script(), visuals=payoff_visuals(), log_extra={"word_times": WORDS})
        note = json.loads((run["out"] / "log.json").read_text(encoding="utf-8")).get("payoff_first", {})
    resolved = run["rendered"][0] if run["rendered"] else {}
    lines = resolved.get("lines", [])
    first = lines[0]["beats"][0] if lines else {}
    text = json.dumps(resolved)
    mine = [e for e in (run["used"] or {}).get("shorts", []) if e["name"] == run["out"].name]
    return (run["ready"] and first == {"beat": "full", "file": GAME, "at": "0:14.5", "seconds": 2.0}
            and lines[0]["beats"][1] == {"beat": "full", "file": GAME, "at": "0:10.0"}
            and lines[5]["beats"] == [{"beat": "full", "file": GAME, "at": "0:12.0"}]
            and resolved.get("loop_ending") is False and '"payoff' not in text
            and note.get("used") is True and note.get("at") == "0:14.5" and note.get("flash_s") == 2.0
            and any("payoff first" in line for line in run["lines"])
            and mine and [GAME_STEM, 14.5, 16.5] in mine[0]["spans"]), (run["lines"][-3:], first, note, mine)


@check
def a_script_with_no_payoff_keeps_the_old_opening_and_says_so_loudly():
    """Nov 30: a script with no beat marked "payoff" keeps the old opening (line 1's own shots, the loop ending), and
    says so: a NO PAYOFF BEAT warning before the render, again next to the verdict, and in log.json. Never silently"""
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp))
        note = json.loads((run["out"] / "log.json").read_text(encoding="utf-8")).get("payoff_first", {})
    resolved = run["rendered"][0] if run["rendered"] else {}
    warned = [line for line in run["lines"] if "NO PAYOFF BEAT" in line]
    return (run["ready"] and "loop_ending" not in resolved
            and resolved["lines"][0]["beats"][0] == {"beat": "full", "file": GAME, "at": "0:10.0"}
            and len(warned) >= 2 and any(line.startswith("WARNING: NO PAYOFF BEAT") for line in warned)
            and note.get("used") is False and "NO PAYOFF BEAT" in note.get("why", "")), (warned, note)


def no_flash_visuals(payoff_s=2.0):
    """A render's log with no opening flash: line 1's own shots first, then the full payoff (up payoff_s) and the gator."""
    return [{"line": 1, "source": f"{GAME}@0:10.0", "source_start_s": 10.0, "seconds": 3.0, "start_s": 0.0},
            {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 3.0},
            {"line": 6, "source": f"{GAME}@0:12.0", "source_start_s": 12.0, "seconds": payoff_s, "start_s": 28.0},
            {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 3.0, "start_s": 33.0}]


def without_open_on(script):
    script = dict(script)
    script.pop("open_on", None)
    return script


@check
def dec19_a_payoff_alone_no_longer_opens_the_short():
    """Dec 19 (the owner's numbers: the best-kept Shorts open on one unbroken 3 s shot, before the result, with no payoff flash;
    with the flash they kept 51-60 %): a beat marked "payoff": true no longer puts the payoff at 0:00 by itself. The Short opens
    on line 1's own shot, the full payoff plays where the script has it, the script's loop ending is its own, and log.json and
    the run say how it opened. A marked payoff is not "NO PAYOFF BEAT"; its shot must still be up 1 s (Dec 1), with no flash
    left out of the count"""
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp) / "ok", script=without_open_on(payoff_script()), visuals=no_flash_visuals(),
                           log_extra={"word_times": WORDS})
        note = json.loads((run["out"] / "log.json").read_text(encoding="utf-8")).get("payoff_first", {}) if run["out"] else {}
        brief = gameplay_run(Path(tmp) / "brief", script=without_open_on(payoff_script()), visuals=no_flash_visuals(0.6),
                             log_extra={"word_times": WORDS})
    resolved = run["rendered"][0] if run["rendered"] else {}
    lines = resolved.get("lines", [])
    return (run["ready"] and lines and lines[0]["beats"][0] == {"beat": "full", "file": GAME, "at": "0:10.0"}
            and len(lines[0]["beats"]) == 2 and "loop_ending" not in resolved and '"open_on' not in json.dumps(resolved)
            and lines[5]["beats"] == [{"beat": "full", "file": GAME, "at": "0:12.0"}]
            and note.get("used") is False and "line 1" in note.get("why", "")
            and not any("NO PAYOFF BEAT" in line for line in run["lines"])
            and any(line.strip().startswith("Opening: line 1's own shot") for line in run["lines"])
            and not brief["ready"] and "payoff shot" in brief["why"] and "0.60 s" in brief["why"]), (
        run["lines"][-3:], lines[:1], note, brief["why"])


@check
def dec19_open_on_payoff_brings_the_flash_back_and_nothing_else_does():
    """Dec 19: "open_on": "payoff" in the script opens on the payoff as before (2 s of it at 0:00, no loop ending); "line1" is
    the default said aloud; any other value stops the Short before the render, naming open_on. A script that ends on its payoff
    gets the closing shot (D2) only with the flash: without it the loop runs from the payoff into line 1's shot, not into a
    flash of the payoff"""
    def resolved(script, visuals=None):
        with tempfile.TemporaryDirectory() as tmp:
            run = gameplay_run(Path(tmp), script=script, visuals=visuals or payoff_visuals(), log_extra={"word_times": WORDS})
        return run, (run["rendered"][0] if run["rendered"] else {})
    flash, flashed = resolved(payoff_script(open_on="payoff"))
    plain, said = resolved(payoff_script(open_on="line1"), no_flash_visuals())
    wrong, _ = resolved(payoff_script(open_on="flash"))
    ends = without_open_on(payoff_script())
    ends["lines"][-1]["beats"] = [dict(PAYOFF_BEAT)]
    ends["lines"][5]["beats"] = [{"beat": "card", "card": "WAIT"}]
    ended, closed = resolved(ends, no_flash_visuals()[:2] + [
        {"line": 6, "source": "card:WAIT", "behind": None, "seconds": 2.0, "start_s": 28.0},
        {"line": 7, "source": f"{GAME}@0:12.0", "source_start_s": 12.0, "seconds": 3.0, "start_s": 30.0}])
    return (flash["ready"] and flashed["lines"][0]["beats"][0] == {"beat": "full", "file": GAME, "at": "0:14.5", "seconds": 2.0}
            and flashed.get("loop_ending") is False
            and plain["ready"] and said["lines"][0]["beats"][0] == {"beat": "full", "file": GAME, "at": "0:10.0"}
            and not wrong["rendered"] and "open_on" in (wrong["error"] or "")
            and ended["ready"] and closed["lines"][-1]["beats"] == [{"beat": "full", "file": GAME, "at": "0:12.0"}]), (
        flash["why"], said.get("lines", [{}])[0], wrong["error"], ended["why"], closed.get("lines", [{}])[-1])


@check
def a_payoff_marking_that_breaks_a_rule_stops_the_short_before_the_render():
    """Nov 30: two payoffs; a payoff that is a picture or a text card (it must be footage of the result); a payoff in line
    1 (the hook); a flash outside 1.5-2.5 s; payoff_at with no payoff; a payoff with no time: each stops the Short with
    the reason, nothing rendered. (A payoff as the last shot was stopped here too until the owner's D2 of Nov 30: the
    tool now adds the closing shot itself, d2_a_script_that_ends_on_the_payoff_gets_its_closing_shot_from_the_tool.)"""
    def stopped(script):
        with tempfile.TemporaryDirectory() as tmp:
            got = short_run(Path(tmp), script)
        return (got["error"] or "") if not got["rendered"] else "RENDERED"
    two = payoff_script()
    two["lines"][4]["beats"] = [dict(PAYOFF_BEAT, at="0:05.0", payoff_at="0:05.5")]
    in_hook = payoff_script()
    in_hook["lines"][0]["beats"][0] = dict(PAYOFF_BEAT)
    in_hook["lines"][5]["beats"] = [{"beat": "card", "card": "WAIT"}]
    stray = payoff_script()
    stray["lines"][4]["beats"] = [{"beat": "full", "file": GAME, "at": "0:05.0", "payoff_at": "0:06.0"}]
    got = {"two": stopped(two), "picture": stopped(payoff_script({"beat": "card", "file": "rockstar/" + GATOR,
                                                                  "payoff": True})),
           "card": stopped(payoff_script({"beat": "card", "card": "WAIT", "payoff": True})),
           "hook": stopped(in_hook), "long": stopped(payoff_script(payoff_flash_s=3.0)),
           "stray": stopped(stray), "untimed": stopped(payoff_script({"beat": "full", "file": GAME, "payoff": True})),
           "not true": stopped(payoff_script(dict(PAYOFF_BEAT, payoff="yes"))),
           "closing": stopped(payoff_script(closing_s=2.5))}
    want = {"two": "2 shots are marked", "picture": "must be footage", "card": "must be footage", "hook": "line 1, the hook",
            "long": "payoff_flash_s", "stray": "payoff_at goes with", "untimed": "needs its time",
            "not true": "payoff is true", "closing": "closing_s"}
    return all(want[k] in got[k] for k in want), got


@check
def a_payoff_first_render_that_does_not_open_on_the_payoff_is_not_ready():
    """Nov 30: the render is checked against its own log: the payoff first, at 0:00, from its own second, 1.5-2.5 s up;
    the hook's first word by 0.3 s; no loop ending. Each missed is NOT READY"""
    def verdict(visuals, words=WORDS):
        with tempfile.TemporaryDirectory() as tmp:
            run = gameplay_run(Path(tmp), script=payoff_script(), visuals=visuals, log_extra={"word_times": words})
        return run["ready"], run["why"]
    good = verdict(payoff_visuals())
    late_shot = verdict(payoff_visuals(first={"line": 1, "source": f"{GAME}@0:10.0", "source_start_s": 10.0,
                                              "seconds": 2.0, "start_s": 0.0}))
    long_flash = verdict(payoff_visuals(first=dict(FLASH, seconds=3.2)))
    late_word = verdict(payoff_visuals(), words=[{"text": "THE", "start_s": 0.45, "end_s": 0.6}])
    looped = verdict(payoff_visuals(loop=True))
    return (good[0] and not late_shot[0] and "doesn't open on the payoff" in late_shot[1]
            and not long_flash[0] and "up 3.2 s" in long_flash[1] and not late_word[0] and "0.45 s" in late_word[1]
            and not looped[0] and "loop ending" in looped[1]), (good, late_shot, long_flash, late_word, looped)


@check
def the_flash_can_frame_the_result_and_the_last_shot_never_repeats_it():
    """Nov 30: the result can sit at the side of the frame (the gym's "+11%" notice is at the right): "payoff_focus" frames
    the flash there. And the loop must never run payoff into payoff: a Short whose last shot shows any of the flash's
    seconds of the same footage is NOT READY (the gym's posted last shot, 18:28.6, is the notice itself)"""
    framed = payoff_script(dict(PAYOFF_BEAT, payoff_focus=0.88))
    repeat = payoff_visuals()
    repeat[-1] = dict(repeat[-1], seconds=1.5)
    repeat.append({"line": 7, "source": f"{GAME}@0:15.0", "source_start_s": 15.0, "seconds": 1.5, "start_s": 34.5})
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp) / "framed", script=framed, visuals=payoff_visuals(), log_extra={"word_times": WORDS})
        looped = gameplay_run(Path(tmp) / "looped", script=payoff_script(), visuals=repeat,
                              log_extra={"word_times": WORDS})
        bad = short_run(Path(tmp) / "bad", payoff_script(dict(PAYOFF_BEAT, payoff_focus="middle-ish")))
    first = run["rendered"][0]["lines"][0]["beats"][0] if run["rendered"] else {}
    return (run["ready"] and first.get("focus") == 0.88 and '"payoff' not in json.dumps(run["rendered"][0])
            and not looped["ready"] and "last shot" in looped["why"] and "0:15" in looped["why"]
            and bad["error"] and "payoff_focus" in bad["error"]), (first, looped["why"], bad["error"])


@check
def a_review_render_keeps_its_safety_answers_in_its_own_folder():
    """Nov 30 (found before the PR): the safety question caches its new answers where it is told, and make_short's own
    default is the library's cache (C:\\AI\\gta\\library\\_cache). A review render must write nothing outside its
    folder, so its answers are cached in <folder>\\_safety_cache; a real render keeps the library's cache"""
    import safety
    made = []

    class Spy(GameChecker):
        def __init__(self, game, cache_dir, log=print, **kw):
            super().__init__()
            made.append(Path(cache_dir))
    real = safety.Checker
    safety.Checker = Spy
    try:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            review = gameplay_run(t / "review", script=payoff_script(), visuals=payoff_visuals(),
                                  log_extra={"word_times": WORDS}, checker="default", review_dir=t / "rv" / "x-after",
                                  review_root=t / "rv", measure=False)
            plain = gameplay_run(t / "plain", script=payoff_script(), visuals=payoff_visuals(),
                                 log_extra={"word_times": WORDS}, checker="default")
            folder = (t / "rv" / "x-after").resolve()
            text = (folder / "NOT-POSTABLE.txt").read_text(encoding="utf-8")
    finally:
        safety.Checker = real
    return (review["ready"] and plain["ready"] and len(made) == 2 and made[0] == folder / "_safety_cache"
            and made[1] == t / "plain" / "library" / "_cache" and "_safety_cache" in text), (made, review["lines"][-1:])


@check
def a_hook_line_squeezed_by_the_flash_is_warned_about_not_stopped():
    """Nov 30: the flash takes 2 s of the hook line, so a short hook line with two shots of its own leaves each under
    1 s (the gym: about 0.6 s, too short to read its card). That is a visible WARNING and a log.json note, not NOT READY:
    the author's fix is fewer shots in line 1"""
    squeezed = payoff_visuals()
    squeezed[1] = dict(squeezed[1], seconds=0.6)
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp) / "squeezed", script=payoff_script(), visuals=squeezed, log_extra={"word_times": WORDS})
        note = json.loads((run["out"] / "log.json").read_text(encoding="utf-8")).get("payoff_first", {})
        fine = gameplay_run(Path(tmp) / "fine", script=payoff_script(), visuals=payoff_visuals(),
                            log_extra={"word_times": WORDS})
    warned = [line for line in run["lines"] if line.startswith("WARNING: payoff first") and "0.6 s" in line]
    return (run["ready"] and warned and note.get("squeezed") and fine["ready"]
            and not any("payoff first: line 1" in line for line in fine["lines"])), (warned, note, run["lines"][-2:])


@check
def the_opening_flash_is_checked_like_every_other_second_of_footage():
    """Nov 30: the flash at 0:00 is the owner's footage like any shot: posted footage in it, or blood in it (the Short's
    first 7 s), makes the Short NOT READY; nothing about payoff first skips a check"""
    with tempfile.TemporaryDirectory() as tmp:
        posted = gameplay_run(Path(tmp) / "posted", script=payoff_script(), visuals=payoff_visuals(),
                              log_extra={"word_times": WORDS},
                              used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 15.0, 15.5]], "status": "posted"}]})
        gore = gameplay_run(Path(tmp) / "gore", script=payoff_script(), visuals=payoff_visuals(),
                            log_extra={"word_times": WORDS}, checker=GameChecker({15.0: {"blood_or_gore": True}}))
    return (not posted["ready"] and "posted or rejected" in posted["why"] and "0:14" in posted["why"]
            and not gore["ready"] and "first 7 s" in gore["why"]), (posted["why"], gore["why"])


@check
def a_review_render_writes_only_its_own_folder_and_records_nothing():
    """Nov 30: make_short.py --review renders into a folder that must be inside C:\\AI\\gta\\review, runs every check a
    real render runs (posted footage is still NOT READY), writes NOT-POSTABLE.txt and opening.json, and records nothing:
    no footage lock, no _used_footage.json, no _used_media.json, even when READY. A folder outside it is refused"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        root = t / "review"
        good = gameplay_run(t / "good", script=payoff_script(), visuals=payoff_visuals(), log_extra={"word_times": WORDS},
                            review_dir=root / "x-after", review_root=root, measure=False)
        opening = json.loads((root / "x-after" / "opening.json").read_text(encoding="utf-8"))
        files = sorted(p.name for p in (root / "x-after").iterdir())
        shorts = sorted(p.name for p in (t / "good" / "shorts").iterdir())
        posted = gameplay_run(t / "posted", script=payoff_script(), visuals=payoff_visuals(),
                              log_extra={"word_times": WORDS}, review_dir=root / "y-after", review_root=root, measure=False,
                              used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 15.0, 15.5]], "status": "posted"}]})
        posted_used = json.loads((t / "posted" / "shorts" / "_used_footage.json").read_text(encoding="utf-8"))
        outside = gameplay_run(t / "outside", script=payoff_script(), visuals=payoff_visuals(),
                               log_extra={"word_times": WORDS}, review_dir=t / "elsewhere", review_root=root)
    return (good["ready"] and good["out"] == (root / "x-after").resolve() and "NOT-POSTABLE.txt" in files
            and "opening.json" in files and opening["payoff_on_screen_s"] == 0.0 and opening["first_word_s"] == 0.05
            and shorts == [] and good["used"] is None and good["lines"][-1].startswith("REVIEW ONLY")
            and not posted["ready"] and "NOT READY" in posted["lines"][-1] and "posted or rejected" in posted["lines"][-1]
            and [e["name"] for e in posted_used["shorts"]] == ["old"]
            and outside["error"] and "only inside" in outside["error"] and not outside["rendered"]), (
        good["lines"][-2:], files, shorts, opening, posted["lines"][-1:], outside["error"])


@check
def gr5_a_hook_line_the_flash_leaves_no_time_is_not_ready():
    """GR#5 (Gemini, Nov 30): explainer.py gives the flash its 2 s first and line 1's own shots share what is left of the
    hook line; when the hook line is no longer than the flash they get 0 s and are dropped without a word. A dropped shot
    with a picture was caught ("never gets on screen"), but a text card was not, and the Short said READY. Now a line-1
    shot missing from the render is NOT READY and says the flash took the hook line's time. The flash's own length is
    read from the render's log (what was on screen), so a flash cut short by a short hook line is NOT READY too"""
    script = payoff_script()
    script["lines"][0]["beats"] = [{"beat": "count", "card": "19 NOV"}]
    rest = [{"line": 2, "source": f"rockstar/{DEER}", "behind": None, "seconds": 2.0, "start_s": 3.2},
            *payoff_visuals()[3:]]
    card = {"line": 1, "source": "card:19 NOV", "behind": None, "seconds": 1.2, "start_s": 2.0}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        dropped = gameplay_run(t / "dropped", script=script, visuals=[FLASH, *rest], log_extra={"word_times": WORDS})
        kept = gameplay_run(t / "kept", script=script, visuals=[FLASH, card, *rest], log_extra={"word_times": WORDS})
        cut = gameplay_run(t / "cut", script=script, visuals=[dict(FLASH, seconds=1.3), *rest],
                           log_extra={"word_times": WORDS})
    return (not dropped["ready"] and "line 1" in dropped["why"] and "flash" in dropped["why"]
            and "0 got on screen" in dropped["why"] and kept["ready"]
            and not cut["ready"] and "up 1.3 s" in cut["why"]), (dropped["why"], kept["why"], cut["why"])


@check
def gr10_log_json_opening_json_and_the_compare_are_never_left_half_written():
    """GR#10 (Gemini, Nov 30): make_short rewrote log.json in place after the render (bank.py posted reads it to lock the
    footage) and wrote opening.json and the --compare text in place, so a write that broke off left half a file. Each is
    now written whole beside it and swapped in. R2#10 (Nov 30): this check broke only writes to the final names, and the
    fix writes "<name>.tmp" first, so its break never happened and it couldn't fail. Now each write breaks half way
    whatever name it goes to (testkit.half_written), and the earlier whole file must still be there: the render's own
    log.json, and the opening.json and compare text of a whole run before"""
    errors, kept = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        root = t / "review"
        run = lambda folder: gameplay_run(t / folder, script=payoff_script(), visuals=payoff_visuals(),
                                          log_extra={"word_times": WORDS}, review_dir=root / "x-after",
                                          review_root=root, measure=False)
        run("whole")
        before = root / "x-before"
        before.mkdir(parents=True)
        (before / "log.json").write_text(json.dumps({"visuals": payoff_visuals()[1:], "word_times": WORDS}),
                                         encoding="utf-8")
        make_short.compare_openings(before, root / "x-after", review_root=root)
        whole = {name: (root / name).read_text(encoding="utf-8") for name in ("x-after/opening.json",
                                                                              "x-opening-compare.txt")}
        for name, target in (("x-after/log.json", "log.json"), ("x-after/opening.json", "opening.json"),
                             ("x-opening-compare.txt", "x-opening-compare.txt")):
            with testkit.half_written(target, lambda text: target != "log.json" or "payoff_first" in text):
                try:
                    if target == "x-opening-compare.txt":
                        make_short.compare_openings(before, root / "x-after", review_root=root)
                    else:
                        run(f"broken-{target}")
                    errors[name] = "no error"
                except OSError as e:
                    errors[name] = str(e)
            text = (root / name).read_text(encoding="utf-8")
            if name in whole:
                kept[name] = text == whole[name]
            else:                        # the render's own log.json, whole, without make_short's payoff_first
                try:
                    kept[name] = "payoff_first" not in json.loads(text)
                except ValueError as e:
                    kept[name] = f"half a file: {e}"
    return (all(e == "the disk is full" for e in errors.values()) and len(errors) == 3
            and all(v is True for v in kept.values())), (errors, kept)


@check
def gr6_the_last_shot_check_matches_whole_paths_and_both_halves_of_a_compare():
    """GR#6 (Gemini, Nov 30): the check that the last shot doesn't show the flash's seconds again matched the payoff's
    file name as a piece of the log's text (another recording whose name ends the same matched), and for a compare it
    read only the top card's start (the bottom card showing the payoff passed). It now compares whole paths, and a
    compare's two cards each"""
    other = f"input/Grand Theft Auto {GAME_STEM}.mp4"         # its name ends with the payoff's file name
    lookalike = payoff_visuals()
    lookalike[-1] = dict(lookalike[-1], seconds=1.5)
    lookalike.append({"line": 7, "source": f"{other}@0:15.0", "source_start_s": 15.0, "seconds": 1.5, "start_s": 34.5})
    compare = payoff_visuals()
    compare[-1] = dict(compare[-1], seconds=1.5)
    compare.append({"line": 7, "source": f"compare: {GATOR.split('/')[-1]} / {Path(GAME).name}", "kind": "compare",
                    "source_start_s": None, "seconds": 1.5, "start_s": 34.5,
                    "halves": [{"source": f"rockstar/{GATOR}", "start_s": None},
                               {"source": f"{GAME}@0:15.0", "start_s": 15.0}]})
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "look" / "gta" / other).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(gameplay_video(t / "seed"), t / "look" / "gta" / other)
        look = gameplay_run(t / "look", script=payoff_script(), visuals=lookalike, log_extra={"word_times": WORDS})
        comp = gameplay_run(t / "comp", script=payoff_script(), visuals=compare, log_extra={"word_times": WORDS})
    return (not any("last shot" in r for r in look["why"].split("; ")) and not comp["ready"]
            and "last shot" in comp["why"]), (look["why"], comp["why"])


@check
def a_compares_bottom_card_counts_as_on_screen():
    """Found re-rendering the cops Short for GR#11 (Nov 30): a compare's bottom picture was looked for at the top card's
    start, so it "never got on screen" and the Short was NOT READY (hud_2icons.mp4, in the first cops review render
    too). With each card's start in the log ("halves", GR#6), both cards count"""
    pick = {"line": 3, "shot": 3, "file": None, "path": "shorts/_samples/x/bottom.mp4", "at": "1.0"}
    top = {"line": 3, "shot": 3, "file": None, "path": "shorts/_samples/x/top.mp4", "at": "3.0"}
    halves = [{"source": "shorts/_samples/x/top.mp4@3.0", "start_s": 3.0},
              {"source": "shorts/_samples/x/bottom.mp4@1.0", "start_s": 1.0}]
    visual = {"line": 3, "source": "compare: top.mp4 / bottom.mp4", "source_start_s": 3.0, "seconds": 2.0, "halves": halves}
    wrong = dict(visual, halves=[halves[0], dict(halves[1], start_s=4.0)])
    return (make_short.pick_visuals(pick, [visual]) == [visual] and make_short.pick_visuals(top, [visual]) == [visual]
            and make_short.pick_visuals(pick, [wrong]) == []), (make_short.pick_visuals(pick, [visual]),)


@check
def gr7_a_hook_line_with_no_shots_is_a_script_problem_not_a_crash():
    """GR#7 (Gemini, Nov 30): with a payoff marked, the flash goes first in line 1's shots; a line 1 with no "beats" (or
    "beats": null) crashed check_script with a KeyError or TypeError instead of saying what is wrong. It is now a problem
    with the script, before anything renders"""
    gone, null = payoff_script(), payoff_script()
    del gone["lines"][0]["beats"]
    null["lines"][0]["beats"] = None
    got = {}
    for case, script in (("no beats", gone), ("null", null)):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                run = short_run(Path(tmp), script)
                got[case] = run["error"] or "RENDERED"
            except Exception as e:                  # a crash, not a ShortError
                got[case] = f"CRASH {type(e).__name__}: {e}"
    return all(v.startswith("the script needs fixing") and "line 1" in v for v in got.values()), got


def gameplay_video(tmp):
    """The tiny made-up recording gameplay_run uses, made in tmp."""
    video = Path(tmp) / "v.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    if not video.is_file():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:d=20:r=5", "-c:v", "libx264",
                        "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True)
    return video


@check
def gr11_a_cut_of_a_recording_is_checked_as_that_recording():
    """GR#11 (Gemini, Nov 30): a clip cut from a recording (shorts/_samples/heat-zoom/hud_stars_go.mp4) was lock-checked
    under its own name, which no lock ever names, so posted footage in it passed; and its safety question was asked about
    "GTA V" (its name has no "VI_"). A cut is now checked as the recording it was cut from, at those seconds, from the
    _sources.json beside it ({"<file>": {"recording": "<stem>", "from_s": <second>}}); a cut with no such line is NOT
    READY (its locks can't be checked). And a payoff that is a 16:9 card flashes as that card, not cropped to the middle
    of the frame (the cops Short's stars sit at the right and were cut off)"""
    cut = "shorts/_samples/heat/cut.mp4"
    asked = []

    def ask(game):
        asked.append(game)
        return GameChecker()
    visuals = [{"line": 1, "source": f"{cut}@1.0", "source_start_s": 1.0, "seconds": 1.6, "start_s": 0.0},
               {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 1.6},
               {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
    script = short_script()
    script["lines"][0]["beats"][0] = {"beat": "full", "file": cut, "at": "1.0"}
    used = {"shorts": [{"name": "old", "spans": [[GAME_STEM, 6.5, 7.0]], "status": "posted"}]}
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for case in ("mapped", "unmapped"):
            (t / case / "gta" / cut).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(gameplay_video(t / "seed"), t / case / "gta" / cut)
            if case == "mapped":
                (t / case / "gta" / cut).with_name("_sources.json").write_text(
                    json.dumps({"cut.mp4": {"recording": GAME_STEM, "from_s": 5.0}}), encoding="utf-8")
            runs[case] = gameplay_run(t / case, script=script, visuals=visuals, used=used, checker=ask)
        card_payoff = payoff_script({"beat": "card", "file": GAME, "at": "0:12.0", "payoff_at": "0:14.5",
                                     "card_aspect": "16:9", "payoff": True})
        flash_run = gameplay_run(t / "flash", script=card_payoff, visuals=payoff_visuals(),
                                 log_extra={"word_times": WORDS})
    flash = flash_run["rendered"][0]["lines"][0]["beats"][0] if flash_run["rendered"] else {}
    mapped, unmapped = runs["mapped"], runs["unmapped"]
    return (not mapped["ready"] and "posted or rejected" in mapped["why"] and "0:06" in mapped["why"]
            and [GAME_STEM, 6.0, 7.6] not in ((mapped["used"] or {}).get("shorts") or [{}])[0].get("spans", [])
            and not unmapped["ready"] and "_sources.json" in unmapped["why"]
            and asked and set(asked) == {"GTA 6"}
            and flash.get("beat") == "card" and flash.get("card_aspect") == "16:9" and flash.get("seconds") == 2.0), (
        mapped["why"], unmapped["why"], asked, flash)


@check
def dec15_the_index_s_lines_are_read_on_a_cut_of_a_recording_too():
    """Gemini #6: for a saved clip that is a cut of a recording, gameplay_checks left the index's lines out, so its blood in
    the Short's first 7 s and its child near a gun were caught only when the safety question saw them as well. They are
    read now at the cut's own seconds: the cut starts at 5 s, its 1.0-2.6 s are the recording's 6.0-7.6 s. A line of other
    seconds of the recording (0-6 s, which would cover 1.0-2.6 s unshifted) says nothing about it"""
    cut = "shorts/_samples/heat/cut.mp4"
    visuals = [{"line": 1, "source": f"{cut}@1.0", "source_start_s": 1.0, "seconds": 1.6, "start_s": 0.0},
               {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 1.6},
               {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
    script = short_script()
    script["lines"][0]["beats"][0] = {"beat": "full", "file": cut, "at": "1.0"}
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for case, sheets in (("blood", [(6.0, "A man covered in blood lies on the road")]),
                             ("child", [(6.0, "A child stands next to a man with a gun")]),
                             ("elsewhere", [(0.0, "A man covered in blood near a child with a gun"), (6.0, "Player walks")])):
            (t / case / "gta" / cut).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(gameplay_video(t / "seed"), t / case / "gta" / cut)
            (t / case / "gta" / cut).with_name("_sources.json").write_text(
                json.dumps({"cut.mp4": {"recording": GAME_STEM, "from_s": 5.0}}), encoding="utf-8")
            runs[case] = gameplay_run(t / case, script=script, visuals=visuals, sheets=sheets)
    why = {k: r["why"] for k, r in runs.items()}
    return (runs["blood"]["ready"] is False and "first 7 s" in why["blood"] and "the index saw" in why["blood"]
            and "0:01" in why["blood"] and runs["child"]["ready"] is False and "never shown: a child is seen at 0:01" in why["child"]
            and runs["elsewhere"]["ready"] is True), why


COMPARE = {"line": 3, "kind": "compare", "source": f"compare: {Path(GATOR).name} / {Path(GAME).name}",
           "source_start_s": None, "seconds": 2.0, "start_s": 10.0,
           "halves": [{"source": f"rockstar/{GATOR}", "start_s": None}, {"source": f"{GAME}@0:15.0", "start_s": 15.0}]}


def compare_run(tmp, compare=COMPARE, **more):
    """gameplay_run with line 3's shot a compare: a Rockstar picture on top, the owner's recording at 0:15 below (the
    recording is line 1's too)."""
    script = short_script()
    script["lines"][0]["beats"][0] = {"beat": "full", "file": GAME, "at": "0:10.0"}
    script["lines"][2]["beats"] = [{"beat": "compare", "top": {"file": "rockstar/" + GATOR},
                                    "bottom": {"file": GAME, "at": "0:15.0"}}]
    visuals = [{"line": 1, "source": f"{GAME}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": 1.6, "start_s": 0.0},
               {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 1.6},
               dict(compare),
               {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
    return gameplay_run(tmp, script=script, visuals=visuals, **more)


@check
def r2_2_a_compares_cards_are_checked_like_every_other_piece_of_footage():
    """R2#2 (Gemini's second review, Nov 30): footage_short.shown_spans looked for each file's name in a log entry's
    "source" and "behind", and a compare's "source" names its files without their folders ("compare: a.jpg / b.mp4"), so
    its cards were never found. make_short then asked only that each FILE was found somewhere: a recording also shown in
    another shot passed, the compare's own seconds (posted footage here) were never checked, and the Short was READY.
    Every piece is now found by its whole path, each card of a compare by "halves"; a piece whose seconds the log doesn't
    give is NOT READY; a READY Short records the cards' seconds too"""
    unplaced = dict(COMPARE, halves=[COMPARE["halves"][0], dict(COMPARE["halves"][1], start_s=None)])
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        posted = compare_run(t / "posted", used={"shorts": [{"name": "old", "spans": [[GAME_STEM, 15.5, 16.0]],
                                                             "status": "posted"}]})
        blind = compare_run(t / "blind", compare=unplaced)
        good = compare_run(t / "good")
    mine = [e for e in (good["used"] or {}).get("shorts", []) if good["out"] and e["name"] == good["out"].name]
    return (not posted["ready"] and "posted or rejected" in posted["why"] and "0:15" in posted["why"]
            and not blind["ready"] and "which seconds" in blind["why"]
            and good["ready"] and mine and [GAME_STEM, 15.0, 17.0] in mine[0]["spans"]), (
        posted["why"], blind["why"], good["ready"], good["why"], mine)


@check
def gr12_compare_writes_only_inside_the_review_folder():
    """GR#12 (Gemini, Nov 30): `make_short.py --compare BEFORE AFTER` took any two folders and wrote its text next to the
    second, so it could write anywhere. Both must now be inside C:\\AI\\gta\\review (as --review's folder must), read with
    their real paths (".." doesn't get out)"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        root = t / "review"
        for folder in (root / "x-before", root / "x-after", t / "elsewhere-after"):
            folder.mkdir(parents=True)
            (folder / "log.json").write_text(json.dumps({"visuals": payoff_visuals(), "word_times": WORDS}), encoding="utf-8")
            (folder / "opening.json").write_text(json.dumps({"payoff_first": {"file": GAME, "at_s": 14.5}}),
                                                 encoding="utf-8")
        got = {}
        for case, (a, b) in {"inside": (root / "x-before", root / "x-after"),
                             "outside": (root / "x-before", t / "elsewhere-after"),
                             "dotdot": (root / "x-before", root / ".." / "elsewhere-after")}.items():
            try:
                make_short.compare_openings(a, b, review_root=root)
                got[case] = "written"
            except make_short.ShortError as e:
                got[case] = str(e)
        stray = (t / "elsewhere-opening-compare.txt").exists()
    return (got["inside"] == "written" and "only inside" in got["outside"] and "only inside" in got["dotdot"]
            and not stray), got


@check
def d1_an_info_short_may_say_its_result_in_the_hook():
    """D1 (the owner, Nov 30): an info Short opens on its result (payoff first) and may say it in the hook line: nothing in
    make_short.py refuses a result word there ("the stars vanish", "+11%"). A guard: make_short never ran the result-word
    rule, so this passes on the old code too; the rule's own scope is checked in editortest"""
    script = payoff_script()
    script["lines"][0]["say"] = "The cops gave up and the stars vanish. Here is how that happens."
    with tempfile.TemporaryDirectory() as tmp:
        run = gameplay_run(Path(tmp), script=script, visuals=payoff_visuals(), log_extra={"word_times": WORDS})
    return run["ready"] and "result" not in run["why"].lower(), (run["error"], run["why"])


@check
def d2_a_script_that_ends_on_the_payoff_gets_its_closing_shot_from_the_tool():
    """D2 (the owner, Nov 30): with no loop ending, a Short whose last shot is the payoff runs payoff into payoff on the
    loop, and the script had to add a closing shot itself (a payoff as the last shot was refused; the gym's last shot,
    18:28.6, is the notice itself and was NOT READY). Now the tool adds it: 1.5 s (closing_s, 1.0-2.0) of the same
    recording, running on from where the last shot stops and never inside the flash's seconds. It is checked after the
    render like any shot (locks, index, safety), and it is NOT READY only when there is no such shot: the recording runs
    out under it. A script that already ends on another shot gets nothing added"""
    marked = payoff_script()
    marked["lines"][-1]["beats"] = [dict(PAYOFF_BEAT)]
    marked["lines"][5]["beats"] = [{"beat": "card", "card": "WAIT"}]
    gym = payoff_script()
    gym["lines"][-1]["beats"] = [{"beat": "full", "file": GAME, "at": "0:14.5", "focus": 0.88}]
    base = payoff_visuals()[:3] + [{"line": 6, "source": "card:WAIT", "behind": None, "seconds": 2.0, "start_s": 28.0}]
    marked_log = base + [{"line": 7, "source": f"{GAME}@0:12.0", "source_start_s": 12.0, "seconds": 1.5, "start_s": 33.0},
                         {"line": 7, "source": f"{GAME}@16.500", "source_start_s": 16.5, "seconds": 1.5, "start_s": 34.5,
                          "fill": "play"}]
    gym_log = payoff_visuals()[:4] + [
        {"line": 7, "source": f"{GAME}@0:14.5, focus 0.88", "source_start_s": 14.5, "seconds": 2.0, "start_s": 33.0},
        {"line": 7, "source": f"{GAME}@16.500, focus 0.88", "source_start_s": 16.5, "seconds": 1.5, "start_s": 35.0,
         "fill": "play"}]
    ran_out = [dict(v) for v in gym_log]
    ran_out[-1].update(source_start_s=19.0, fill="hold")
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for case, script, visuals in (("marked", marked, marked_log), ("gym", gym, gym_log), ("ran out", gym, ran_out),
                                      ("plain", payoff_script(), payoff_visuals())):
            runs[case] = gameplay_run(t / case.replace(" ", "_"), script=script, visuals=visuals,
                                      log_extra={"word_times": WORDS})
            if runs[case]["out"]:
                runs[case]["note"] = json.loads((runs[case]["out"] / "log.json").read_text(encoding="utf-8")).get(
                    "payoff_first", {})
    last = lambda run: run["rendered"][0]["lines"][-1]["beats"] if run["rendered"] else []
    closing = {"beat": "full", "file": GAME, "at": "16.500", "follows": True, "seconds": 1.5,
               "min_seconds": 1.0}                    # R2#3: it may give back time down to 1.0 s
    return (runs["marked"]["ready"] and last(runs["marked"])[-1] == closing
            and runs["gym"]["ready"] and last(runs["gym"])[-1] == dict(closing, focus=0.88)
            and runs["gym"]["note"].get("closing", {}).get("shown_from_s") == 16.5
            and [GAME_STEM, 16.5, 18.0] in [e for e in (runs["gym"]["used"] or {}).get("shorts", [])
                                            if e["name"] == runs["gym"]["out"].name][0]["spans"]
            and not runs["ran out"]["ready"] and "no closing shot" in runs["ran out"]["why"]
            and runs["plain"]["ready"] and len(last(runs["plain"])) == 1 and "closing" not in runs["plain"]["note"]), (
        {k: (r["ready"], r["error"], r["why"], last(r)[-1:]) for k, r in runs.items()})


@check
def r2_3_the_closing_shot_never_takes_the_last_lines_own_shots_off_screen():
    """R2#3 (Gemini's second review, Nov 30): D2's closing shot is a fixed 1.5 s, and explainer.py gives a fixed shot its
    frames first, so a short last line left its own shots none and they were dropped: here the shot of the result (0:14.5,
    the gym's notice) never got on screen at the end. It still said READY: the pick check took the opening flash (line 1,
    the same file from the same second) as that shot. A pick is now only its own line's shots (a picture blurred behind
    another line's card still counts), every shot of the last line must get on screen, and the closing shot may give
    back time down to 1.0 s ("min_seconds") so they do"""
    gym = payoff_script()
    gym["lines"][-1]["beats"] = [{"beat": "full", "file": GAME, "at": "0:14.5", "focus": 0.88}]
    starved = payoff_visuals()[:4] + [
        {"line": 7, "source": f"{GAME}@16.500, focus 0.88", "source_start_s": 16.5, "seconds": 1.5, "start_s": 33.0,
         "fill": "play"}]
    # (Dec 1: a shot of the last line is now up 1.0 s or more, or NOT READY: the 0.5 s this had is
    # dec1_a's case, so the line that fits gives each shot 1.0 s)
    fits = payoff_visuals()[:4] + [
        {"line": 7, "source": f"{GAME}@0:14.5, focus 0.88", "source_start_s": 14.5, "seconds": 1.0, "start_s": 33.0},
        {"line": 7, "source": f"{GAME}@16.500, focus 0.88", "source_start_s": 16.5, "seconds": 1.0, "start_s": 34.0,
         "fill": "play"}]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        bad = gameplay_run(t / "starved", script=gym, visuals=starved, log_extra={"word_times": WORDS})
        good = gameplay_run(t / "fits", script=gym, visuals=fits, log_extra={"word_times": WORDS})
    closing = good["rendered"][0]["lines"][-1]["beats"][-1] if good["rendered"] else {}
    return (not bad["ready"] and "never gets on screen" in bad["why"] and "last line" in bad["why"]
            and good["ready"] and closing.get("seconds") == 1.5 and closing.get("min_seconds") == 1.0), (
        bad["why"], good["why"], closing)


@check
def r2_8_only_a_file_in_input_is_a_recording_and_a_cut_must_name_one_plainly():
    """R2#8 (Gemini's second review, Nov 30): footage_origin failed open. Any file whose name ends in _<14 digits> (a saved
    clip in marked\\, a cut someone named that way), or any file in a folder called "input" anywhere, was taken as a whole
    recording from 0.0 s, so a clip's seconds were checked as the recording's first seconds. And _sources.json's
    "recording" was used as written: with ".webm" or a folder in it, or a negative or NaN "from_s", every lock check
    missed. Now only a file directly in root's input folder is a recording (any spelling of that folder); "recording" is
    a file name in input (".webm" and the like are taken off; a folder or ".." is refused) and "from_s" a real second
    from 0 up. Anything else is NOT READY, as a cut that isn't listed"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "gta"
        side = root / "shorts" / "_samples" / "x"
        side.mkdir(parents=True)
        (side / "_sources.json").write_text(json.dumps({
            "ext.mp4": {"recording": f"{GAME_STEM}.webm", "from_s": 5.0},
            "path.mp4": {"recording": f"input/{GAME_STEM}", "from_s": 5.0},
            "back.mp4": {"recording": f"..\\{GAME_STEM}", "from_s": 5.0},
            "neg.mp4": {"recording": GAME_STEM, "from_s": -2.0},
            "nan.mp4": {"recording": GAME_STEM, "from_s": float("nan")},
            "good.mp4": {"recording": GAME_STEM, "from_s": 5.0}}), encoding="utf-8")
        origin = lambda f: make_short.footage_origin(f, root)
        got = {"input": origin(f"input/{GAME_STEM}.mp4"), "input, whole path": origin(str(root / "input" / f"{GAME_STEM}.mp4")),
               "Input": origin(f"Input\\{GAME_STEM}.mp4"), "a stamped clip in marked": origin(f"marked/{GAME_STEM}.mp4"),
               "another input folder": origin("shorts/old/input/clip.mp4"),
               **{k: origin(f"shorts/_samples/x/{k}.mp4") for k in ("ext", "path", "back", "neg", "nan", "good")}}
    plain = (GAME_STEM, 0.0, None)
    refused = ("a stamped clip in marked", "another input folder", "path", "back", "neg", "nan")
    return (got["input"] == got["input, whole path"] == got["Input"] == plain
            and got["ext"] == got["good"] == (GAME_STEM, 5.0, None)
            and all(got[k][0] is None and got[k][1] is None and "_sources.json" in str(got[k][2]) for k in refused)), got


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


def stamped(hhmmss, day="20261205"):
    return f"Grand Theft Auto VI_{day}{hhmmss}"


@check
def saved_clips_are_placed_by_their_names_time_and_the_owners_line_wins():
    """Dec 13: a saved clip in marked\\ is placed by the times in the file names (each ends when the file ended), against
    the recordings in input: wholly inside one, a cut of it from the second it starts there, its lock checks 0.5 s wider
    (saved_clips.NAME_ERROR_S, the names' measured error); touching none, its own footage from 0; partly overlapping, inside
    two, a clip or a nearby recording whose length can't be read, or no time in its name: no place, and the reason says
    to write _sources.json. A clip that is the recording of the same name (one file in both folders) is a cut from 0 with
    no pad. The owner's _sources.json line always wins, a line naming the clip itself making it own footage. A file
    elsewhere is never placed by its name (R2#8 stays)"""
    import saved_clips
    # rec 12:50-13:00, rec2 14:50-15:00 with 145800 (14:53-14:58) inside it, rec3 ends 23:00 (its length can't be read)
    rec, rec2, rec3 = stamped("130000"), stamped("150000"), stamped("230000")
    clips = {"inside": stamped("125200"), "own": stamped("120000"), "partial": stamped("130100"), "same": rec,
             "two": stamped("145700"), "unread": stamped("110000"), "near_unknown": stamped("225000"),
             "owner": stamped("130200"), "owner_self": stamped("130300"), "edge": stamped("125100"),
             "over_edge": stamped("125101")}
    lengths = {f"{rec}.webm": 600.0, f"{rec2}.webm": 600.0, f"{stamped('145800')}.webm": 300.0,
               f"{clips['inside']}.webm": 60.0, f"{clips['own']}.webm": 30.0, f"{clips['partial']}.webm": 180.0,
               f"{clips['two']}.webm": 120.0, f"{clips['near_unknown']}.webm": 30.0,      # "same": rec's own 600 s
               f"{clips['owner']}.webm": 180.0, f"{clips['owner_self']}.webm": 180.0,
               f"{clips['edge']}.webm": 60.3,           # starts 0.3 s before rec does: inside, within the names' error
               f"{clips['over_edge']}.webm": 61.8}      # starts 0.8 s before it: not inside, and overlapping it
    with tempfile.TemporaryDirectory() as tmp, Lengths(lengths):
        root = Path(tmp) / "gta"
        for d in ("input", "marked", "shorts/_samples"):
            (root / d).mkdir(parents=True)
        for name in (rec, rec2, stamped("145800"), rec3):       # rec3's length can't be read
            (root / "input" / f"{name}.webm").write_bytes(b"x")
        (root / "input" / "test1.webm").write_bytes(b"x")       # no time in its name: not compared
        for name in clips.values():
            (root / "marked" / f"{name}.webm").write_bytes(b"x")
        (root / "marked" / "nostamp.webm").write_bytes(b"x")
        (root / "shorts" / "_samples" / f"{clips['inside']}.webm").write_bytes(b"x")
        (root / "marked" / "_sources.json").write_text(json.dumps({
            f"{clips['owner']}.webm": {"recording": rec2, "from_s": 12.0},
            f"{clips['owner_self']}.webm": {"recording": clips["owner_self"], "from_s": 0}}), encoding="utf-8")
        got = {k: make_short.footage_place(root / "marked" / f"{v}.webm", root) for k, v in clips.items()}
        got["nostamp"] = make_short.footage_place(root / "marked" / "nostamp.webm", root)
        got["elsewhere"] = make_short.footage_place(f"shorts/_samples/{clips['inside']}.webm", root)
        rel = make_short.footage_origin(f"marked/{clips['inside']}.webm", root)
        kinds = {k: saved_clips.kind_of(p, clips.get(k, "")) for k, p in got.items()}
    pad = saved_clips.NAME_ERROR_S
    placed = lambda k: (got[k]["recording"], got[k]["from_s"], got[k]["pad_s"], got[k]["by"])
    refused = ("partial", "two", "unread", "near_unknown", "nostamp", "elsewhere", "over_edge")
    return (placed("inside") == (rec, 60.0, pad, "names") and rel == (rec, 60.0, None)
            and placed("own") == (clips["own"], 0.0, 0.0, "names") and placed("same") == (rec, 0.0, 0.0, "names")
            and placed("edge") == (rec, 0.0, 0.8, "names") and "in part" in got["over_edge"]["why"]
            and placed("owner") == (rec2, 12.0, 0.0, "owner") and placed("owner_self") == (clips["owner_self"], 0.0, 0.0, "owner")
            and all(got[k]["recording"] is None and got[k]["from_s"] is None and "_sources.json" in got[k]["why"]
                    for k in refused)
            and "in part" in got["partial"]["why"] and "more than one" in got["two"]["why"]
            and "can't be read" in got["unread"]["why"] and rec3 in got["near_unknown"]["why"]
            and kinds == {"inside": "cut", "own": "own", "partial": "none", "same": "cut", "two": "none", "unread": "none",
                          "near_unknown": "none", "owner": "cut", "owner_self": "own", "edge": "cut", "over_edge": "none",
                          "nostamp": "none", "elsewhere": "none"}), (got, kinds)


@check
def a_saved_clips_origin_knows_recordings_that_left_input_and_files_it_cant_tell():
    """Dec 14 (Gemini #4, #5): saved_clips.origin also places a clip inside a recording that has left input (library.json
    still has it, with its index's length): a cut of it. A clip overlapping a dated file in import-unsure or heldout
    (held out: never opened, so its length isn't read) gets no origin, with the reason. A clip that starts up to
    NAME_ERROR_S before its recording is a cut from 0, its pad widened by what was cut off (0.4 s early: 0.9 s), so the
    pad still covers its true start; one longer than its recording (0.4 s before it to 2 s after it) is not a cut. A clip
    and a recording across midnight are placed by the full date and time"""
    import index
    import saved_clips
    rec, night = stamped("130000"), stamped("000500", "20261206")             # 12:50-13:00; Dec 5 23:55-Dec 6 00:05
    clips = {"gone": stamped("112500", "20261101"), "unsure": stamped("140000"), "held": stamped("150000", "20261207"),
             "early": stamped("125100"), "too_long": stamped("130002"),
             "midnight": stamped("000100", "20261206")}
    lengths = {f"{rec}.webm": 600.0, f"{night}.webm": 600.0, f"{stamped('140100')}.webm": 120.0,
               f"{clips['gone']}.webm": 60.0, f"{clips['unsure']}.webm": 60.0, f"{clips['held']}.webm": 60.0,
               f"{clips['early']}.webm": 60.4,          # starts 0.4 s before rec
               f"{clips['too_long']}.webm": 602.4,      # 0.4 s before to 2 s after
               f"{clips['midnight']}.webm": 120.0}      # Dec 5 23:59-Dec 6 00:01, inside night from 240 s
    with tempfile.TemporaryDirectory() as tmp, Lengths(lengths):
        root = Path(tmp) / "gta"
        for d in ("input", "marked", "import-unsure", "heldout"):
            (root / d).mkdir(parents=True)
        for name in (rec, night):
            (root / "input" / f"{name}.webm").write_bytes(b"x")
        for name in clips.values():
            (root / "marked" / f"{name}.webm").write_bytes(b"x")
        (root / "import-unsure" / f"{stamped('140100')}.webm").write_bytes(b"x")     # 13:59-14:01
        (root / "heldout" / f"{stamped('150030', '20261207')}.webm").write_bytes(b"x")   # held out: Dec 7, ends 15:00:30
        gone_library(root / "library", root)                                         # GONE: Nov 1 11:20-11:30
        real = index.OFF_LIMITS
        index.OFF_LIMITS = (root / "heldout",)
        try:
            got = {k: make_short.footage_place(root / "marked" / f"{v}.webm", root) for k, v in clips.items()}
        finally:
            index.OFF_LIMITS = real
    placed = lambda k: (got[k]["recording"], got[k]["from_s"], got[k]["pad_s"], got[k]["by"])
    pad = saved_clips.NAME_ERROR_S
    return (placed("gone") == (GONE_STEM, 240.0, pad, "names")
            and got["unsure"]["recording"] is None and "import-unsure" in got["unsure"]["why"]
            and got["held"]["recording"] is None and "heldout" in got["held"]["why"]
            and placed("early") == (rec, 0.0, 0.9, "names")
            and got["too_long"]["recording"] is None
            and placed("midnight") == (night, 240.0, pad, "names")), {k: (placed(k), got[k]["why"]) for k in got}


@check
def a_saved_clips_library_entry_is_never_a_recording_that_left_input():
    """Dec 14 b: saved_clips.left_input lists the recordings in library.json whose file has left input, so a saved clip
    inside one is still a cut of it. A saved clip's own entry (bank.py build indexes one of its own footage under its own
    name) is never one, or the clip is inside itself: an entry whose file is in a marked folder (whatever the case of the
    folder's name, and whether the file is still there) or that says "saved_clip": true. A recording that has left input
    still is"""
    import saved_clips
    here, deleted, flagged = stamped("120000"), stamped("110000"), stamped("100000")
    with tempfile.TemporaryDirectory() as tmp:
        root, lib = Path(tmp) / "gta", Path(tmp) / "library"
        for d in ("input", "marked"):
            (root / d).mkdir(parents=True)
        (root / "marked" / f"{here}.webm").write_bytes(b"x")
        gone_library(lib, root)                                      # GONE_STEM: 600 s, its file gone from input
        data = json.loads((lib / "library.json").read_text(encoding="utf-8"))
        entry = lambda path, **more: dict({"video": str(path), "duration_s": 60.0, "profile": "gta6_nohud",
                                           "game": "GTA 6"}, **more)
        data["videos"].update({
            here: entry(root / "marked" / f"{here}.webm", index=f"{here}\\index.json"),               # as the build wrote it
            deleted: entry(root / "Marked" / f"{deleted}.webm", index=f"{deleted}\\index.json"),      # its file gone since
            flagged: entry(Path(tmp) / "elsewhere" / f"{flagged}.webm", index=f"{flagged}\\index.json", saved_clip=True)})
        (lib / "library.json").write_text(json.dumps(data), encoding="utf-8")
        got = saved_clips.left_input(root / "input", lib)
    return got == [(GONE_STEM, 600.0)], got


@check
def the_lock_files_list_a_saved_clip_once_however_its_path_is_spelled():
    """Dec 14 b (found by GitHub's run of the check above's bank twin): saved_clips.known_files lists every file a lock
    can be moved onto: the folders' videos, and the recordings in library.json whose file is in none of them. A saved
    clip's own entry holds the path index.py resolved (C:\\Users\\runneradmin\\...), and the folders were read under
    root as given (C:\\Users\\RUNNER~1\\...; here a relative root), so the two spellings didn't match and the clip was
    listed twice: from marked, and as a file that left. It is listed once now (the paths compared as the file system
    spells them), and so is a clip whose entry names a marked folder elsewhere (its own entry, its clip still in marked);
    a lock on it moves onto nothing. A recording that has left input is still listed from library.json"""
    import os
    import saved_clips
    clip, moved = stamped("120000"), stamped("110000")
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{clip}.webm": 60.0, f"{moved}.webm": 60.0}):
        root, lib = Path(tmp) / "gta", Path(tmp) / "gta" / "library"
        for d in ("input", "marked"):
            (root / d).mkdir(parents=True)
        for name in (clip, moved):
            (root / "marked" / f"{name}.webm").write_bytes(b"x")
        gone_library(lib, root)                                      # GONE_STEM: 600 s, its file gone from input
        data = json.loads((lib / "library.json").read_text(encoding="utf-8"))
        data["videos"].update({
            clip: {"video": str((root / "marked" / f"{clip}.webm").resolve()), "duration_s": 60.0,   # as index.py
                   "index": f"{clip}\\index.json"},                                                   # writes it
            moved: {"video": str(Path(tmp) / "old" / "marked" / f"{moved}.webm"), "duration_s": 60.0,
                    "index": f"{moved}\\index.json"}})
        (lib / "library.json").write_text(json.dumps(data), encoding="utf-8")
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            files, unread = saved_clips.known_files(Path("gta"), Path("gta") / "library", held_out=())
            spread, _ = saved_clips.by_time([[clip, 10.0, 20.0], [moved, 10.0, 20.0]], files)
        finally:
            os.chdir(cwd)
    where = sorted(f["where"].split(" (")[0] for f in files)
    return (where == sorted([f"marked\\{clip}.webm", f"marked\\{moved}.webm", f"library: {GONE_STEM}"])
            and spread == [] and unread == []), (where, spread, unread)


CLIP_STEM = "Grand Theft Auto VI_20261101115500"     # a saved clip of 60 s: 11:54-11:55, inside GAME_STEM (11:50-12:00)
CLIP = f"marked/{CLIP_STEM}.mp4"
GONE_STEM = "Grand Theft Auto VI_20261101113000"     # a recording of 600 s (11:20-11:30) that has left input: in
                                                     # library.json only (Dec 14)
CLIP2_STEM = "Grand Theft Auto VI_20261101112500"    # a saved clip of 60 s: 11:24-11:25, inside GONE_STEM from 240 s
CLIP2 = f"marked/{CLIP2_STEM}.mp4"


def gone_library(lib, root):
    """lib's library.json listing GONE_STEM (600 s, its file gone from root's input folder), with an index: driving all
    through."""
    (Path(lib) / GONE_STEM).mkdir(parents=True, exist_ok=True)
    path = Path(root) / "input" / f"{GONE_STEM}.mp4"
    (Path(lib) / GONE_STEM / "index.json").write_text(json.dumps({
        "video": {"stem": GONE_STEM, "path": str(path), "duration_s": 600.0, "full_duration_s": 600.0},
        "profile": {"name": "gta6"}, "every": 6.0, "sheets": [],
        "segments": [{"start_s": 0.0, "end_s": 600.0, "activity": "driving", "never_use": False}]}), encoding="utf-8")
    (Path(lib) / "library.json").write_text(json.dumps({"videos": {GONE_STEM: {
        "video": str(path), "duration_s": 600.0, "profile": "gta6", "game": "GTA 6",
        "index": f"{GONE_STEM}\\index.json"}}}), encoding="utf-8")


def clip_visuals(file, at):
    """The default visuals of gameplay_run, the footage beat at `at` of `file` (its loop tail 1.5 s before it)."""
    return [{"line": 1, "source": f"{file}@{at}, focus 0.5", "source_start_s": at, "seconds": 1.6, "start_s": 0.0},
            {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{DEER}", "seconds": 2.0, "start_s": 1.6},
            {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5},
            {"line": 7, "source": f"{file}@{at}, focus 0.5", "source_start_s": at - 1.5, "seconds": 1.5, "loop_tail": True,
             "start_s": 34.5}]


def clip_run(tmp, file, at, used=None, clip=CLIP, gone=False, never=(), segments=None, approved=None):
    """gameplay_run with the footage beat at `at` s of `file` (the recording, or the saved clip CLIP): the recording is
    600 s by its length, driving all through its index; the clip (`clip`) is a copy of the tiny video, 60 s by its
    length. gone: library.json lists GONE_STEM, a recording that has left input (Dec 14). never: the bank's never_used.
    segments: the recording's index (default driving all through); approved: the script's "approved" list."""
    tmp = Path(tmp)
    script = short_script()
    script["lines"][0]["beats"][0] = {"beat": "full", "file": file, "at": make_short.clock(at)}
    if approved is not None:
        script["approved"] = approved
    video = tmp / "gta" / GAME
    video.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:d=20:r=5", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True)
    (tmp / "gta" / "marked").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(video, tmp / "gta" / clip)
    if gone:
        gone_library(tmp / "library", tmp / "gta")
    with Lengths({f"{GAME_STEM}.mp4": 600.0, f"{CLIP_STEM}.mp4": 60.0, f"{CLIP2_STEM}.mp4": 60.0}):
        run = gameplay_run(tmp, segments=segments or [("driving", 0.0, 600.0)], used=used, script=script,
                           visuals=clip_visuals(file, at), never=never)
        if run["out"] is not None and (run["out"] / "log.json").is_file():
            import bank
            run["locks"] = bank.narrated_entry(run["out"], tmp / "gta")
    return run


@check
def a_saved_clip_cut_from_a_recording_is_checked_and_locked_as_that_recording():
    """Dec 13: make_short on a saved clip that is part of a recording (by the names' times: from 240 s of it): READY when
    its seconds are free there, recording what it showed in the recording's seconds, 0.5 s wider on each side, which is
    what bank.py posted locks too (narrated_entry); a lock on the recording's seconds blocks it, one just past what it
    shows too (the names may be 0.5 s off), and so does a lock under the clip's own name (written before Dec 13). And
    the reverse: once its spans are locked, a Short of the recording itself at those seconds is NOT READY"""
    pad = 0.5
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        good = clip_run(tmp / "good", CLIP, 10.0)
        posted = lambda spans: {"shorts": [{"name": "old", "spans": spans, "status": "posted"}]}
        on_rec = clip_run(tmp / "on_rec", CLIP, 10.0, used=posted([[GAME_STEM, 250.5, 251.0]]))
        near = clip_run(tmp / "near", CLIP, 10.0, used=posted([[GAME_STEM, 251.9, 252.5]]))
        own_name = clip_run(tmp / "own_name", CLIP, 10.0, used=posted([[CLIP_STEM, 10.5, 11.0]]))
        mine = [e for e in (good["used"] or {}).get("shorts", []) if e["name"] == good["out"].name]
        spans = mine[0]["spans"] if mine else []
        reverse = clip_run(tmp / "reverse", GAME, 250.0, used=posted(spans))
        free = clip_run(tmp / "free", GAME, 300.0, used=posted(spans))
    want = sorted([[GAME_STEM, 248.5 - pad, 250.0 + pad], [GAME_STEM, 250.0 - pad, 251.6 + pad]])
    return (good["ready"] and sorted(spans) == want and sorted((good.get("locks") or {}).get("shown", [])) == want
            and all(not r["ready"] and "posted or rejected" in r["why"] for r in (on_rec, near, own_name, reverse))
            and free["ready"]), ({k: r["why"] for k, r in (("good", good), ("on_rec", on_rec), ("near", near),
                                                            ("own_name", own_name), ("reverse", reverse),
                                                            ("free", free))}, spans, good.get("locks"))


@check
def make_short_matches_locks_by_gameplay_time_whatever_file_they_name():
    """Dec 14 (Gemini #3, #4): a lock is a stretch of gameplay, not of a file name. make_short reads
    _used_footage.json and the bank's never-shown list through footage_short.locks / saved_clips.never_view: a lock
    written under a saved clip's own name (10.5-11.0 s of it: the recording's 250.5-251.0 s) blocks the recording
    itself there, posted or rejected, and so does a moment the bank never shows under the clip's name; the recording's
    free seconds stay READY. A recording that has left input (in library.json only) still passes its locks on: a lock
    on it blocks the saved clip that shows those seconds, and the clip's other seconds stay READY"""
    posted = lambda spans: {"shorts": [{"name": "old", "spans": spans, "status": "posted"}]}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        by_clip = clip_run(tmp / "by_clip", GAME, 250.0, used=posted([[CLIP_STEM, 10.5, 11.0]]))
        free = clip_run(tmp / "free", GAME, 300.0, used=posted([[CLIP_STEM, 10.5, 11.0]]))
        rejected = clip_run(tmp / "rejected", GAME, 250.0,
                            used={"shorts": [], "rejected": [{"id": "m1", "spans": [[CLIP_STEM, 10.5, 11.0]]}]})
        never = clip_run(tmp / "never", GAME, 250.0, never=[{"id": "n1", "video": CLIP_STEM, "start_s": 10.5,
                                                              "end_s": 11.0, "why": ["a body"]}])
        gone = clip_run(tmp / "gone", CLIP2, 10.0, used=posted([[GONE_STEM, 250.5, 251.0]]), clip=CLIP2, gone=True)
        gone_free = clip_run(tmp / "gone_free", CLIP2, 40.0, used=posted([[GONE_STEM, 250.5, 251.0]]), clip=CLIP2,
                             gone=True)
    runs = {"by_clip": by_clip, "free": free, "rejected": rejected, "never": never, "gone": gone, "gone_free": gone_free}
    return (all(not r["ready"] and "posted or rejected" in r["why"] for r in (by_clip, rejected, gone))
            and not never["ready"] and "never shows n1" in never["why"] and free["ready"] and gone_free["ready"]), (
        {k: (r["ready"], r["why"]) for k, r in runs.items()})


@check
def lock_spans_are_moved_by_the_names_times_onto_every_file_of_that_gameplay():
    """Dec 14: saved_clips.by_time, what every lock check reads through. A lock's seconds go onto every other known file
    whose span by its name's time overlaps them, NAME_ERROR_S wider on each side and inside that file: a recording onto
    its saved clip and back, a recording that has left input (library.json) onto a clip, across midnight, a clip longer
    than its recording (only the recording's own seconds). The same file in two folders (same name, same length) gets
    nothing: it is the same file. A file with no time in its name, one whose length can't be read and a held-out file
    (never opened: its length isn't read) are listed with why, and a lock on one stays under its own name only"""
    import saved_clips
    pad = saved_clips.NAME_ERROR_S
    rec, cut = stamped("130000"), stamped("125500")                                   # 12:50-13:00; 12:52-12:55
    night, after = stamped("000500", "20261206"), stamped("000100", "20261206")     # 23:55-00:05; 23:59:00-00:01
    long_rec, long_clip = stamped("150000"), stamped("150010")                      # 14:59-15:00; 14:58:40-15:00:10
    lengths = {f"{rec}.webm": 600.0, f"{cut}.webm": 180.0, f"{night}.webm": 600.0, f"{after}.webm": 120.0,
               f"{long_rec}.webm": 60.0, f"{long_clip}.webm": 90.0}
    with tempfile.TemporaryDirectory() as tmp, Lengths(lengths):
        root, lib = Path(tmp) / "gta", Path(tmp) / "library"
        for d in ("input", "marked", "heldout", "import-unsure"):
            (root / d).mkdir(parents=True)
        for name in (rec, night, long_rec):
            (root / "input" / f"{name}.webm").write_bytes(b"x")
        for name in (rec, cut, after, long_clip):           # rec: the same file in marked too
            (root / "marked" / f"{name}.webm").write_bytes(b"x")
        (root / "marked" / "nostamp.webm").write_bytes(b"x")
        (root / "import-unsure" / f"{stamped('170000')}.webm").write_bytes(b"x")     # its length can't be read
        (root / "heldout" / f"{stamped('180000')}.webm").write_bytes(b"x")           # held out: never opened
        gone_library(lib, root)
        files, unread = saved_clips.known_files(root, lib, held_out=(root / "heldout",))
        got = {k: saved_clips.by_time(spans, files)
               for k, spans in (("rec", [[rec, 225.0, 226.0]]), ("cut", [[cut, 105.0, 106.0]]),
                                ("gone", [[GONE_STEM, 250.5, 251.0]]), ("night", [[night, 290.0, 310.0]]),
                                ("long", [[long_clip, 0.0, 90.0]]), ("apart", [[rec, 10.0, 20.0]]),
                                ("unknown", [["test1", 1.0, 2.0]]), ("file", [[f"input\\{rec}.webm", 225.0, 226.0]]))}
    why = {u["file"]: u["why"] for u in unread}
    return (got["rec"] == ([(cut, 105.0 - pad, 106.0 + pad)], []) and got["cut"] == ([(rec, 225.0 - pad, 226.0 + pad)], [])
            and got["file"] == got["rec"]
            and got["gone"] == ([], []) and got["night"] == ([(after, 50.0 - pad, 70.0 + pad)], [])
            and got["long"] == ([(long_rec, 0.0, 60.0)], []) and got["apart"] == ([], [])
            and got["unknown"] == ([], ["test1"])
            and any("no PS5 time" in w for k, w in why.items() if "nostamp" in k)
            and any("can't be read" in w for k, w in why.items() if "170000" in k)
            and any("held out" in w for k, w in why.items() if "180000" in k)
            and not any(f["stem"] == stamped("180000") for f in files)), (got, unread)


@check
def gemini_11_a_cuts_approval_flag_uses_its_pad_and_its_own_names_never_shown_moments_count():
    """Dec 14 (Gemini #11): make_short checks a cut's index labels its pad wider on each side (0.5 s), but looked for
    the APPROVED flag in its exact seconds only, so a cutscene label the owner's approval let through inside that pad
    got no flag. The flag uses the same pad now. And a moment the bank never shows, written under a cut's own name,
    blocks a Short of the cut: a saved clip's (matched by gameplay time since step 1) and a cut elsewhere that the
    owner's _sources.json places (shorts\\_samples: no time in its name, so only its own name can match it). Not
    changed: a lock or never-shown moment under the cut's own name is matched at the cut's own seconds, with no pad, as
    those seconds are the cut's own (no name error in them)"""
    segs = [("driving", 0.0, 252.2), ("cutscene", 252.2, 260.0), ("driving", 260.0, 600.0)]   # the recording's seconds
    ok = [{"file": CLIP, "from_s": 11.0, "to_s": 20.0, "why": "the crash cam, not a cutscene: I watched it"}]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        approved = clip_run(tmp / "approved", CLIP, 10.0, segments=segs, approved=ok)    # the clip's 10-11.6 s
        bare = clip_run(tmp / "bare", CLIP, 10.0, segments=segs)
        never = clip_run(tmp / "never", CLIP, 10.0, never=[{"id": "n2", "video": CLIP_STEM, "start_s": 10.5,
                                                            "end_s": 11.0, "why": ["a body"]}])
        samples = tmp / "sample" / "gta" / "shorts" / "_samples"
        samples.mkdir(parents=True)
        (samples / "_sources.json").write_text(json.dumps({"sample.mp4": {"recording": GAME_STEM, "from_s": 240.0}}),
                                               encoding="utf-8")
        sample = clip_run(tmp / "sample", "shorts/_samples/sample.mp4", 10.0, clip="shorts/_samples/sample.mp4",
                          never=[{"id": "n3", "video": "sample", "start_s": 10.5, "end_s": 11.0, "why": ["a body"]}])
    runs = (("approved", approved), ("bare", bare), ("never", never), ("sample", sample))
    return (approved["ready"] and "APPROVED" in approved["why"] and not bare["ready"] and "not clean" in bare["why"]
            and not never["ready"] and "never shows n2" in never["why"]
            and not sample["ready"] and "never shows n3" in sample["why"]), (
        {k: (r["ready"], r["why"][:600]) for k, r in runs})


@check
def gemini_14_sources_json_with_a_bom_or_another_case_is_read():
    """Dec 14 (Gemini #14): _sources.json is read as UTF-8 with or without a byte-order mark (Notepad writes one; json
    refused it, so every clip it listed had no place), and a file's line is found whatever the case of its name (Windows
    file names: "grand theft auto vi_...WEBM" is the same file)"""
    rec, clip = stamped("130000"), stamped("125500")
    with tempfile.TemporaryDirectory() as tmp, Lengths({f"{rec}.webm": 600.0, f"{clip}.webm": 180.0}):
        root = Path(tmp) / "gta"
        for d in ("input", "marked"):
            (root / d).mkdir(parents=True)
        (root / "input" / f"{rec}.webm").write_bytes(b"x")
        (root / "marked" / f"{clip}.webm").write_bytes(b"x")
        line = {f"{clip}.webm".lower().replace(".webm", ".WEBM"): {"recording": rec, "from_s": 100.0}}
        (root / "marked" / "_sources.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(line).encode("utf-8"))
        got = make_short.footage_place(root / "marked" / f"{clip}.webm", root)
    return (got["recording"], got["from_s"], got["by"], got["why"]) == (rec, 100.0, "owner", None), got


@check
def r2_13_the_closing_shot_knows_one_recording_spelled_two_ways():
    """R2#13 (Gemini's second review, Nov 30): closing_shot compared the last shot's file with the payoff's without the
    root the script's paths start from, so the same recording spelled "input/..." in one shot and as a whole path in
    the other was two files: no closing shot was added, and the Short failed later (the last shot repeats the flash).
    check_script now passes the root through, and the closing shot is added"""
    with tempfile.TemporaryDirectory() as tmp:
        whole = str(Path(tmp) / "gta" / GAME)                 # gameplay_run's root is <tmp>\\gta
        gym = payoff_script()
        gym["lines"][-1]["beats"] = [{"beat": "full", "file": whole, "at": "0:14.5", "focus": 0.88}]
        visuals = payoff_visuals()[:4] + [
            {"line": 7, "source": f"{whole}@0:14.5, focus 0.88", "source_start_s": 14.5, "seconds": 2.0, "start_s": 33.0},
            {"line": 7, "source": f"{GAME}@16.500, focus 0.88", "source_start_s": 16.5, "seconds": 1.5, "start_s": 35.0,
             "fill": "play"}]
        run = gameplay_run(Path(tmp), script=gym, visuals=visuals, log_extra={"word_times": WORDS})
    last = run["rendered"][0]["lines"][-1]["beats"][-1] if run["rendered"] else {}
    return run["ready"] and last.get("follows") is True and last.get("at") == "16.500", (run["error"], run["why"], last)


@check
def r2_16_the_first_7_s_and_the_opening_numbers_see_every_piece_of_footage():
    """R2#16 (Gemini's second review, Nov 30): the first-7-s blood/swearing check (first_stretches) and opening_numbers
    found a recording in the log by a piece of its name in "source" alone: footage blurred behind a text card or on a
    compare's card in the first 7 s was never asked about (blood there was only a flag, and the Short READY), and a file
    whose name merely ends the same counted as the payoff. Both now read every piece (shown_pieces: halves and behind)
    and match whole paths"""
    behind = {"line": 1, "source": "card:19 NOV", "behind": f"{GAME}@0:15.0", "source_start_s": 15.0, "seconds": 2.0,
              "start_s": 1.6}
    card = {"line": 1, "source": f"compare: {Path(GATOR).name} / {Path(GAME).name}", "kind": "compare",
            "source_start_s": None, "seconds": 2.0, "start_s": 1.6,
            "halves": [{"source": f"rockstar/{GATOR}", "start_s": None}, {"source": f"{GAME}@0:15.0", "start_s": 15.0}]}
    rest = [{"line": 2, "source": f"rockstar/{DEER}", "behind": None, "seconds": 2.0, "start_s": 3.6},
            {"line": 7, "source": f"rockstar/{GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
    first = {"line": 1, "source": f"{GAME}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": 1.6, "start_s": 0.0}
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case, piece in (("behind a card", behind), ("a compare's card", card)):
            runs[case] = gameplay_run(Path(tmp) / case.replace(" ", "_").replace("'", ""), visuals=[first, piece, *rest],
                                      checker=GameChecker({15.5: {"blood_or_gore": True}}))
    lookalike = {"line": 1, "source": f"input/x{Path(GAME).name}@14.0", "source_start_s": 14.0, "seconds": 2.0,
                 "start_s": 1.0}
    on_card = dict(card, start_s=3.0, halves=[card["halves"][0], {"source": f"{GAME}@14.0", "start_s": 14.0}])
    numbers = make_short.opening_numbers(Path("-"), {"visuals": [lookalike, on_card]}, GAME, 14.5)
    return (all(not r["ready"] and "first 7 s" in r["why"] for r in runs.values())
            and numbers["payoff_on_screen_s"] == 3.5), ({k: r["why"] for k, r in runs.items()}, numbers)


@check
def dec1_a_the_payoff_shot_and_every_shot_of_the_last_line_are_up_a_whole_second():
    """Dec 1 (the owner): one frame counted as on screen. last_line_problems only counted the last line's shots (and only
    when the tool added a closing shot), and the payoff shot near the end wasn't measured at all, so a payoff up 0.03 s,
    or a last-line shot up 0.5 s, said READY. Now, in a payoff-first Short, the payoff shot and every shot of the last
    line must be up 1.0 s or more (MIN_ON_SCREEN_S), else NOT READY with the shot, its seconds and what to change"""
    gym = payoff_script()
    gym["lines"][-1]["beats"] = [{"beat": "full", "file": GAME, "at": "0:14.5", "focus": 0.88}]

    def gym_end(payoff_s, close_s):
        return payoff_visuals()[:4] + [
            {"line": 7, "source": f"{GAME}@0:14.5, focus 0.88", "source_start_s": 14.5, "seconds": payoff_s,
             "start_s": 33.0},
            {"line": 7, "source": f"{GAME}@16.500, focus 0.88", "source_start_s": 16.5, "seconds": close_s,
             "start_s": 33.0 + payoff_s, "fill": "play"}]
    one_frame = payoff_visuals()
    one_frame[3] = dict(one_frame[3], seconds=0.033)                  # the full payoff (line 6): one frame
    gone = payoff_visuals()[:3] + payoff_visuals()[4:]                # the full payoff never on screen
    short_gator = payoff_visuals()
    short_gator[4] = dict(short_gator[4], seconds=0.5)                # the last line's own picture: 0.5 s
    cases = {"one frame of the payoff": (payoff_script(), one_frame), "no payoff at the end": (payoff_script(), gone),
             "a 0.5 s last-line shot": (payoff_script(), short_gator), "gym, 0.5 s before the closing shot":
             (gym, gym_end(0.5, 1.0)), "plain": (payoff_script(), payoff_visuals()),
             "gym, a second each": (gym, gym_end(1.0, 1.0))}
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        for n, (case, (script, visuals)) in enumerate(cases.items()):
            runs[case] = gameplay_run(Path(tmp) / str(n), script=script, visuals=visuals, log_extra={"word_times": WORDS})
    why = {k: r["why"] for k, r in runs.items()}
    return (not runs["one frame of the payoff"]["ready"] and "payoff shot" in why["one frame of the payoff"]
            and "0.03 s" in why["one frame of the payoff"] and "1.0 s" in why["one frame of the payoff"]
            and not runs["no payoff at the end"]["ready"] and "payoff shot" in why["no payoff at the end"]
            and "never gets on screen" in why["no payoff at the end"]
            and not runs["a 0.5 s last-line shot"]["ready"] and "last line" in why["a 0.5 s last-line shot"]
            and "0.50 s" in why["a 0.5 s last-line shot"] and GATOR in why["a 0.5 s last-line shot"]
            and not runs["gym, 0.5 s before the closing shot"]["ready"]
            and "last line" in why["gym, 0.5 s before the closing shot"]
            and runs["plain"]["ready"] and runs["gym, a second each"]["ready"]), why


@check
def dec1_b_make_short_writes_log_json_once_before_explainer_swaps_short_mp4_in():
    """Dec 1 (the owner): explainer.py swapped the new short.mp4 in and then wrote log.json, and make_short.py wrote
    log.json again after the render (its payoff_first note), so a re-render stopped in between left a new short.mp4 with
    a log.json that wasn't its own (or not finished). make_short now hands its note to explainer.render (amend_log),
    which writes log.json once, before short.mp4 is swapped in. Since Dec 15 (Gemini #4) that log is whole and says not
    ready; make_short writes it once more when the checks are done, and only "ready" and "not_ready" may differ then"""
    import types
    import index
    order, writes = [], []
    fake = types.ModuleType("explainer")
    fake.ScriptError = type("ScriptError", (Exception,), {})
    fake.load_script = lambda path, root: {}
    fake.pacing_lines = lambda p: [f"  Pacing check: {p['length_s']} s"]

    def fake_render(resolved_path, root, shorts_dir, run_dir=None, amend_log=None):
        run_log = {"pacing": {"length_s": 36.0, "length_ok": True, "target_s": [34, 39], "warnings": []},
                   "warnings": [], "visuals": payoff_visuals(), "word_times": WORDS}
        if amend_log is not None:
            run_log = amend_log(run_log)
        index.write_text(Path(run_dir) / "log.json", json.dumps(run_log))
        order.append("log.json")
        (Path(run_dir) / "short.mp4").write_bytes(b"the new render")
        order.append("short.mp4")
    fake.render = fake_render
    real_write, real_module = index.write_text, sys.modules.get("explainer")

    def spy(path, text, *a, **kw):
        writes.append((Path(path).name, list(order), text))
        return real_write(path, text, *a, **kw)
    sys.modules["explainer"], index.write_text = fake, spy
    try:
        with tempfile.TemporaryDirectory() as tmp:
            run = gameplay_run(Path(tmp), script=payoff_script(), visuals=payoff_visuals(),
                               log_extra={"word_times": WORDS}, render=None, look=lambda video, visuals: [])    # (Dec 22)
            note = (json.loads((run["out"] / "log.json").read_text(encoding="utf-8")).get("payoff_first")
                    if run["out"] else None)
    finally:
        index.write_text = real_write
        if real_module is None:
            sys.modules.pop("explainer", None)
        else:
            sys.modules["explainer"] = real_module
    before_swap = [json.loads(text) for name, done, text in writes if name == "log.json" and "short.mp4" not in done]
    after_swap = [json.loads(text) for name, done, text in writes if name == "log.json" and "short.mp4" in done]
    verdict = [(x.pop("ready", None), x.pop("not_ready", None)) for x in before_swap + after_swap]
    return (run["ready"] and order == ["log.json", "short.mp4"] and len(before_swap) == 1 and after_swap == before_swap
            and verdict[0][0] is False and verdict[0][1] and verdict[1] == (True, [])
            and (note or {}).get("used") is True and (note or {}).get("line") == 6), (run["error"], run["why"], order,
                                                                                      verdict, note)


@check
def dec1_c_compare_without_opening_json_is_an_error_not_a_traceback():
    """Dec 1 (the owner): `make_short.py --compare BEFORE AFTER` on a folder with no opening.json (a real render, or a
    review render that stopped) ended in a FileNotFoundError traceback, and a broken one in a JSONDecodeError. Each is
    now a ShortError (main prints ERROR and exits 2) naming the folder and the file, as is a before folder with no
    log.json"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "review"
        good_log = json.dumps({"visuals": payoff_visuals(), "word_times": WORDS})
        good_opening = json.dumps({"payoff_first": {"file": GAME, "at_s": 14.5}})
        folders = {"x-before": {"log.json": good_log}, "x-after": {"log.json": good_log},
                   "y-before": {}, "y-after": {"opening.json": good_opening},
                   "z-before": {"log.json": good_log}, "z-after": {"opening.json": "{not json"},
                   "w-before": {"log.json": good_log}, "w-after": {"opening.json": good_opening}}
        for folder, files in folders.items():
            (root / folder).mkdir(parents=True)
            for name, text in files.items():
                (root / folder / name).write_text(text, encoding="utf-8")
        got = {}
        for case in ("x", "y", "z", "w"):
            try:
                make_short.compare_openings(root / f"{case}-before", root / f"{case}-after", review_root=root)
                got[case] = "written"
            except make_short.ShortError as e:
                got[case] = f"ShortError: {e}"
            except Exception as e:
                got[case] = f"{type(e).__name__}: {e}"
    return (got["x"].startswith("ShortError") and "opening.json" in got["x"] and "x-after" in got["x"]
            and "--review" in got["x"]
            and got["y"].startswith("ShortError") and "log.json" in got["y"] and "y-before" in got["y"]
            and got["z"].startswith("ShortError") and "opening.json" in got["z"] and "z-after" in got["z"]
            and got["w"] == "written"), got


@check
def dec8_make_short_passes_the_top_banner_and_lines_hit_through():
    """Dec 8: make_short.py hands "top_banner" and "sfx": "lines+hit" to explainer.py exactly as written, in a render, in
    a --check (which renders nothing and finds nothing wrong with them) and in a --review render; neither is one of
    make_short's own settings"""
    banner = {"text": "6 REGIONS I TESTED", "until_s": 8}   # a number its facts allow (review #1: checked as the title)
    script = short_script(top_banner=banner, sfx="lines+hit")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        real = short_run(t / "real", script)
        dry = short_run(t / "dry", script, check_only=True)
        root = t / "review"
        review = short_run(t / "rev", script, review_dir=root / "x-after", review_root=root, measure=False)
    given = [run["rendered"][0] if run["rendered"] else {} for run in (real, review)]
    got = [(g.get("top_banner"), g.get("sfx")) for g in given]
    return (real["error"] is None and real["ready"] and dry["error"] is None and dry["rendered"] == []
            and review["error"] is None and got == [(banner, "lines+hit")] * 2
            and "top_banner" not in make_short.OWN_KEYS and "sfx" not in make_short.OWN_KEYS), (
        real["error"], dry["error"], review["error"], got)


@check
def dec8_top_banner_numbers_are_checked_like_the_title_and_listed_in_claims():
    """Dec 8 (review #1): the top banner's numbers are checked as the title's are, against every fact the script lists:
    "7 THINGS" and "SEVEN THINGS" are refused when no listed fact says 7, "6 REGIONS" passes when a line lists the
    six-regions fact, and so do "GTA 6 ON NOV 19" (GTA 6 is a name) and words with no number; make_short.py --check
    refuses the 7 too. claims.txt lists the banner's words as they show on screen; a script without a banner gets the
    same claims.txt as before, word for word"""
    lines = [{"say": "GTA 6 launches on November 19.", "facts": ["date"]},
             {"say": "It has six regions.", "facts": ["regions"]}]
    problems = lambda banner: facts.check_script({"title": "A test Short", "lines": lines, "top_banner": banner},
                                                 FACTS)[0]
    digits, word = problems({"text": "7 THINGS", "until_s": 8}), problems({"text": "SEVEN THINGS"})
    good = [problems({"text": t}) for t in ("6 REGIONS", "GTA 6 ON NOV 19", "NO NUMBERS HERE")]
    script = {"title": "A test Short", "lines": lines, "top_banner": {"text": "6 regions  I tested", "until_s": 8}}
    claims = facts.check_script(script, FACTS)[2]
    text = facts.claims_text(script, claims, FACTS)
    before = facts.claims_text({"title": "A test Short", "lines": lines}, claims, FACTS)
    shown = "Top banner, on screen from the first frame: 6 REGIONS I TESTED"
    with tempfile.TemporaryDirectory() as tmp:
        dry = short_run(tmp, short_script(top_banner={"text": "7 THINGS I TESTED"}), check_only=True)
    want = "top_banner: the number 7 is not in any fact the script lists"
    return (digits == [want] and word == [want] and good == [[], [], []] and shown in text
            and text.replace(shown + "\n\n", "", 1) == before and "Top banner" not in before
            and dry["error"] is not None and want in dry["error"]), (digits, word, good, text, dry["error"])


TTS_PYTHON = Path(make_short.__file__).resolve().parent / ".venv-tts" / "Scripts" / "python.exe"
CHECK_RUNS = """import json, sys, tempfile
from pathlib import Path
import shorttest as t
out = {}
with tempfile.TemporaryDirectory() as tmp:
    for name, fields in json.loads(sys.stdin.read()).items():
        run = t.short_run(Path(tmp) / name, t.short_script(**fields), check_only=True, render=None)
        out[name] = {"error": run["error"], "ready": run["ready"], "lines": run["lines"], "wrote": run["shorts"].exists()}
print(json.dumps(out))
"""


def check_runs(cases):
    """make_short(check_only=True, render=None), the real --check path, on short_script(**fields) for each case:
    {name: {"error", "ready", "lines", "wrote"}}. It runs under .venv-tts, as make_short.py does for the owner:
    explainer.py's load_script needs numpy (for Kokoro's voice names), which this suite's .venv doesn't have."""
    done = subprocess.run([str(TTS_PYTHON), "-c", CHECK_RUNS], input=json.dumps(cases), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=Path(make_short.__file__).resolve().parent)
    if done.returncode:
        raise RuntimeError(f"the --check runs under {TTS_PYTHON} stopped: {done.stderr[-600:]}")
    return json.loads(done.stdout.strip().splitlines()[-1])


@check
def dec8_make_short_check_runs_explainers_own_check_on_the_banner_and_sfx():
    """Dec 8 b (review #4): make_short.py --check with no stand-in for the render (render=None, under .venv-tts as the
    owner runs it) runs explainer.py's own load_script on the script it would hand over, never skipped: a good top_banner
    with "sfx": "lines+hit" passes; a top_banner of 6 words, one going at 11 s, one with nothing to read ("!!!"), a bare
    string, and an sfx of "lines" are each refused with explainer.py's reason; nothing is written for any of them"""
    # Dec 17: up 2 s, not 8: for 8 s line 2's top label is under the banner, which the render refuses (top_banner_problems)
    # and --check now says too (the review of PR 69, #9)
    cases = {"good": (dict(top_banner={"text": "6 REGIONS I TESTED", "until_s": 2}, sfx="lines+hit"), None),
             "six words": (dict(top_banner={"text": "a big wild fun swamp test"}), "its text is 1-5 words"),
             "until 11": (dict(top_banner={"text": "THE BIG TEST", "until_s": 11}), "until_s is when it goes"),
             "nothing to read": (dict(top_banner={"text": "!!!"}), "needs a letter or a digit"),
             "a bare string": (dict(top_banner="PART 2"), 'top_banner is {"text"'),
             "sfx lines": (dict(sfx="lines"), 'sfx is true (whooshes and hits), false (none) or "lines+hit"')}
    got = check_runs({name: fields for name, (fields, _) in cases.items()})
    wrong = {}
    for name, (_, want) in cases.items():
        run = got[name]
        skipped = any("explainer.py's own check was skipped" in line for line in run["lines"])
        from_explainer = run["error"] is not None and "explainer.py can't render it" in run["error"]
        passed = run["error"] is None and run["ready"] and any("Checks passed" in line for line in run["lines"])
        if skipped or run["wrote"] or (passed if want else not passed) or (want and not (from_explainer
                                                                                          and want in run["error"])):
            wrong[name] = run
    print(f"       refused: {[(n, (r['error'] or '')[-70:]) for n, r in got.items() if r['error']]}")
    return not wrong, wrong or got


@check
def dec15c_a_render_that_doesnt_finish_leaves_a_folder_that_says_not_ready():
    """Review #7: NOT READY.txt was only written with the verdict, so a run that stopped before it left none; and a re-render
    of a READY Short's folder that failed left that Short's short.mp4 and READY log.json beside the new upload.txt and
    title.txt, for bank.py posted to take. The note is there (UNFINISHED) from the first file of a render on, and the old
    log.json no longer says ready; only a READY verdict takes the note away. Stopped with Ctrl+C or by a render that can't
    be made, the first time or again. A review render's folder has its own note (NOT-POSTABLE.txt) and gets none"""
    import bank
    got, seen, real = {}, [], make_short.write_upload
    read = lambda f: json.loads((f / "log.json").read_text(encoding="utf-8")) if (f / "log.json").is_file() else {}

    def upload(folder, script):
        note = Path(folder) / "NOT READY.txt"
        seen.append((note.is_file() and "UNFINISHED" in note.read_text(encoding="utf-8"), read(Path(folder)).get("ready")))
        return real(folder, script)

    def ctrl_c(resolved_path, out):
        raise KeyboardInterrupt

    def cant(resolved_path, out):
        raise make_short.ShortError("explainer.py can't render it: no voice")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        make_short.write_upload = upload
        try:
            for n, (case, render) in enumerate((("Ctrl+C", ctrl_c), ("can't render", cant))):
                root = t / str(n)
                for when in ("first", "again"):
                    if when == "again":
                        good = gameplay_run(root)
                        out = good["out"]
                        got[case, "ready"] = (good["ready"] and read(out)["ready"] is True and not (out / "NOT READY.txt").exists()
                                              and bank.not_ready_reasons(out) == [])
                        video, shown = (out / "short.mp4").read_bytes(), read(out)["visuals"]
                    try:
                        why = gameplay_run(root, render=render)["error"]
                    except KeyboardInterrupt:
                        why = "Ctrl+C"
                    out = next(p for p in (root / "shorts").iterdir() if p.is_dir())
                    note = (out / "NOT READY.txt").read_text(encoding="utf-8") if (out / "NOT READY.txt").is_file() else ""
                    got[case, when] = case in (why or "") and "UNFINISHED" in note and "short.mp4" in note
                log = read(out)
                got[case, "the old Short"] = ((out / "short.mp4").read_bytes() == video and log["visuals"] == shown
                                              and log["ready"] is False and "UNFINISHED" in " ".join(log["not_ready"])
                                              and "UNFINISHED" in " ".join(bank.not_ready_reasons(out)))
            review = t / "review"
            gameplay_run(t / "1", render=cant, review_dir=review / "x", review_root=review, measure=False)
            got["review"] = (review / "x" / "NOT-POSTABLE.txt").is_file() and not (review / "x" / "NOT READY.txt").exists()
        finally:
            make_short.write_upload = real
    # upload.txt of each render: the first, the READY one over it, the failed one over that (the log is the old Short's)
    return (all(v is True for v in got.values()) and len(got) == 9 and seen[:-1] == [(True, None), (True, None), (True, False)] * 2), (
        got, seen)


@check
def dec15c_the_not_ready_note_goes_even_while_it_is_being_read():
    """Review #8: the verdict deleted NOT READY.txt in one try, so a note that was open in that moment (Windows can't delete
    it then) ended a READY run in a PermissionError. It is tried for up to a second (heavy.remove); when it still can't go
    the run is READY with a WARNING that says to delete it, as bank.py posted refuses the folder while it is there"""
    import heavy
    import threading
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        out = gameplay_run(t)["out"]
        note, log = out / "NOT READY.txt", json.loads((out / "log.json").read_text(encoding="utf-8"))
        make_short.start_render(out)
        reader = open(note, "rb")
        timer = threading.Timer(0.2, reader.close)
        timer.start()
        try:
            gone = make_short.write_verdict(out, dict(log), [])
        except OSError as e:
            gone = f"{type(e).__name__}"
        timer.join()
        after = note.exists(), json.loads((out / "log.json").read_text(encoding="utf-8"))["ready"]
        real, heavy.remove = heavy.remove, lambda path, tries=40: False if Path(path).name == note.name else real(path, tries)
        try:
            stuck = gameplay_run(t)
        finally:
            heavy.remove = real
        left = note.exists()
    warned = [x for x in stuck["lines"] if "WARNING" in x and "NOT READY.txt" in x and "delete it" in x]
    return gone is True and after == (False, True) and stuck["ready"] and left and len(warned) == 1, (gone, after, left, warned)


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
