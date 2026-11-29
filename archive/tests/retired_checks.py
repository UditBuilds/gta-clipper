"""ARCHIVED, not run: the checks retired on Nov 29, 2026 because they tested code that was archived the same day
(docs/archive.md lists each by name), and the original versions of the checks that were ported to engine v4. Each block
is exactly what its suite had at commit 505fd65, the last commit where all of them ran and passed (run_tests.py --full).
They use their suites' own helpers and the archived code, so this file does not run on its own. storytest.py and
hooktest.py are kept whole beside it (archive/tests/), as only 7 and 3 of their checks stayed live.
"""


# --- launchtest.py lines 914-927 at 505fd65 ---
@check
def an_auto_peak_must_come_from_evidence():
    """an ACTION CLIP's peak must name one of the moment's peak options (a star rise or a crash, explosion or stunt
    sheet) and lie within 1 s of it inside the clip; no peak, or --no-cold-open, means no cold open"""
    m = {"window": [400.0, 425.0], "peak_options": [{"evidence": "E5", "from_s": 408.0, "to_s": 414.0}]}
    good = launch.check_peak({"peak": {"evidence": "E5", "at_s": 411.2}}, m, False)
    far = launch.check_peak({"peak": {"evidence": "E5", "at_s": 420.0}}, m, False)
    other = launch.check_peak({"peak": {"evidence": "E2", "at_s": 411.0}}, m, False)
    none = launch.check_peak({}, m, False)
    off = launch.check_peak({"peak": {"evidence": "E5", "at_s": 411.2}}, m, True)
    return (good == (411.2, []) and far[0] is None and "within" in far[1][0] and other[0] is None
            and "not one of" in other[1][0] and none == (None, []) and off == (None, []))


# --- launchtest.py lines 940-958 at 505fd65 ---
def stand_in_voice(path, root):
    """Every line 5.8 s, shared by its beats; a 1.5 s loop ending."""
    script = json.loads(Path(path).read_text(encoding="utf-8"))
    lines = [[5.8 / len(l["beats"])] * len(l["beats"]) for l in script["lines"]]
    return {"total_s": 5.8 * len(lines), "lines": lines, "loop_s": 1.5, "first": (0, 0), "behind": {}}


def stand_in_explainer(resolved, out):
    script = json.loads(Path(resolved).read_text(encoding="utf-8"))
    visuals = [{"line": n + 1, "source": f"{b['file']}@{b['at']}", "seconds": 5.8 / len(l["beats"]),
                "source_start_s": float(b["at"]), "loop_tail": False}
               for n, l in enumerate(script["lines"]) for b in l["beats"]]
    (Path(out) / "log.json").write_text(json.dumps({"visuals": visuals, "durations": {"video_s": 24.0}}), encoding="utf-8")
    made = launch.subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=108x192:d=1",
                                  "-f", "lavfi", "-i", "sine=f=440:d=1", "-c:v", "libx264", "-c:a", "aac", "-shortest",
                                  str(Path(out) / "short.mp4")], capture_output=True)
    return made.returncode == 0


# --- launchtest.py lines 973-1098 at 505fd65 ---
@check
@nothing_heard
def a_narrated_short_plays_its_moment_on_and_is_logged():
    """render() with a stand-in voice and explainer: the footage plays on from beat to beat (each starts where the
    one before ended) with its game sound, the timed check passes, claims.txt lists every line with its evidence,
    upload.txt has the title, description and hashtags, title.txt the title alone, render.json says READY, the shown footage is logged in
    _used_footage.json, and review.html shows the video, the starred hook, the evidence and the commands"""
    pick = chase_pick()
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = run_folder_with(tmp, [pick], [good_narrated(pick)])
        data = launch.render(folder, shorts_dir=shorts, today=TODAY, log=lambda m: None, facts=FACTS, checker=None,
                             timing=stand_in_voice, narrated_render=stand_in_explainer, indexes=[made_up_idx()],
                             engine="v1")
        entry = data["shorts"][0]
        out = Path(entry["folder"])
        script = json.loads((out / "script_resolved.json").read_text(encoding="utf-8"))
        claims = (out / "claims.txt").read_text(encoding="utf-8")
        upload = (out / "upload.txt").read_text(encoding="utf-8")
        title = (out / "title.txt").read_text(encoding="utf-8")
        used = json.loads((shorts / footage_short.USED_FOOTAGE).read_text(encoding="utf-8"))
        page = (folder / "review.html").read_text(encoding="utf-8")
    ats = [float(b["at"]) for l in script["lines"] for b in l["beats"]]
    steps = [b - a for a, b in zip(ats, ats[1:])]
    return (entry["status"] == "READY" and ats[0] == pick["window"][0] and all(s > 0 for s in steps)
            and all(b.get("sound") is True for l in script["lines"] for b in l["beats"])
            and script["voice"] == "am_puck" and "Line 5 (on_screen): Then a police car crashes into a wall." in claims
            and "REPORTED" in claims and "My FIRST real chase went wrong fast" in upload and "#GTAVI" in upload
            and title == "My FIRST real chase went wrong fast\n" and used["shorts"][0]["spans"][0][0] == "rec_a" and "<video" in page and "&#11088; The cops" in page
            and "--hook 2" in page and any(f.startswith("REPORTED FACT") for f in entry["flags"]))


@check
@nothing_heard
def a_short_that_breaks_a_rule_is_not_rendered_and_says_why():
    """a narrated Short whose line names a crash it can't show is FAILED with the reason on the review page and in
    render.json, nothing is logged as used, and the other Short still renders; a dry run logs nothing either"""
    pick = chase_pick()
    second = dict(pick, short=2, id="M2")
    bad = good_narrated(pick)
    bad["lines"][1]["say"] = "A police car crashes right behind me."
    good = dict(good_narrated(second), short=2, moment="M2")
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = run_folder_with(tmp, [pick, second], [bad, good])
        data = launch.render(folder, shorts_dir=shorts, today=TODAY, log=lambda m: None, facts=FACTS, checker=None,
                             timing=stand_in_voice, narrated_render=stand_in_explainer, indexes=[made_up_idx()],
                             engine="v1")
        page = (folder / "review.html").read_text(encoding="utf-8")
        used = json.loads((shorts / footage_short.USED_FOOTAGE).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = run_folder_with(tmp, [pick], [good_narrated(pick)], dry=True)
        launch.render(folder, shorts_dir=shorts, today=TODAY, log=lambda m: None, facts=FACTS, checker=None,
                      timing=stand_in_voice, narrated_render=stand_in_explainer, indexes=[made_up_idx()],
                             engine="v1")
        dry_logged = (shorts / footage_short.USED_FOOTAGE).exists()
        dry_page = (folder / "review.html").read_text(encoding="utf-8")
    first, second_e = data["shorts"]
    return (first["status"] == "FAILED" and any("\"crash" in p for p in first["problems"])
            and second_e["status"] == "READY" and len(used["shorts"]) == 1 and "NOT RENDERED" in page
            and "Problems (not rendered)" in page and not dry_logged and "DRY RUN" in dry_page)


def made_up_footage(path, seconds=60):
    """A real video with sound: a moving test picture and a tone with loud bursts."""
    return launch.subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30:d={seconds}", "-f", "lavfi",
         "-i", f"sine=f=330:d={seconds}", "-af", "volume='if(lt(mod(t,10),1),8,1)':eval=frame",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
         str(path)], capture_output=True).returncode == 0


@check
@testkit.full
@nothing_heard
def an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak():
    """render() of an ACTION CLIP on a real made-up video: the clip is cut to 1080x1920, the starred hook is burned
    in, the auto peak gives a cold open (the Short is longer than its window by the cold open) and is flagged AUTO
    PEAK with the command to drop it; the music bed is mixed under the game sound; the true peak is under -1.0 dBTP;
    --short 1 --no-cold-open renders it again without the cold open, and --hook 1 swaps in the first hook.
    launch-fixes: this is the old way (no voice), kept only behind --engine v2; /launch's default is v3"""
    with tempfile.TemporaryDirectory() as tmp:
        src, music = Path(tmp) / "rec_b.mp4", Path(tmp) / "bed.wav"
        if not made_up_footage(src):
            return False
        launch.subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=40", str(music)],
                              capture_output=True)
        pick = {"id": "M1", "short": 1, "type": "action", "video": "rec_b", "path": str(src), "mode": "hud",
                "window": [20.0, 38.0], "flags": [], "type_why": "made up", "span": [0.0, 60.0],
                "evidence": [{"id": "E1", "kind": "event", "value": "crash", "from_s": 28.0, "to_s": 34.0,
                              "numbers": [], "source": "made up \"car crashes\""}],
                "peak_options": [{"evidence": "E1", "from_s": 28.0, "to_s": 34.0}]}
        short = {"short": 1, "type": "action", "hooks": ["He did not see that", "Wait for the crash", "That wall came fast"],
                 "star": 1, "peak": {"evidence": "E1", "at_s": 30.0}, "title": "This CRASH came out of absolutely nowhere",
                 "description": "A drive ends against a wall. It all happens in one second.",
                 "hashtags": ["#GTA6", "#GTAVI", "#Shorts"]}
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = run_folder_with(tmp, [pick], [short])
        old = launch.pick_music
        launch.pick_music = lambda seconds, seed: (music, "made up")
        try:
            first = launch.render(folder, shorts_dir=shorts, today=TODAY, log=lambda m: None, facts=FACTS,
                                  checker=None, indexes=[], engine="v2")["shorts"][0]
            tp = safety.true_peak(first["files"]["short.mp4"]) if first["status"] == "READY" else None
            size = launch.subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                          "stream=width,height", "-of", "csv=p=0", first["files"]["short.mp4"]],
                                         capture_output=True, text=True).stdout.strip()
            again = launch.render(folder, 1, None, True, shorts_dir=shorts, today=TODAY, log=lambda m: None,
                                  facts=FACTS, checker=None, indexes=[], engine="v2")["shorts"][0]
            swapped = launch.render(folder, 1, 1, False, shorts_dir=shorts, today=TODAY, log=lambda m: None,
                                    facts=FACTS, checker=None, indexes=[], engine="v2")["shorts"][0]
        finally:
            launch.pick_music = old
    return bool(first["status"] == "READY" and first["hook"] == "Wait for the crash" and first["cold_open"]
                and first["length_s"] > 18.0 + 0.5 and tp is not None and tp < -1.0 and size == "1080,1920"
                and any(f.startswith("AUTO PEAK") for f in first["flags"]) and first["music"] == "bed.wav"
                and any(f.startswith("CRASH") for f in first["flags"])
                and again["status"] == "READY" and again["cold_open"] is None and abs(again["length_s"] - 18.0) < 0.2
                and swapped["hook"] == "He did not see that" and swapped["cold_open"])


# --- topictest.py lines 461-505 at 505fd65 ---
def spread_words(script):
    """Every line 5.8 s, its words spread evenly over it, as explainer's timing and log give them."""
    words, t = [], 0.0
    for line in script["lines"]:
        toks = str(line["say"]).split()
        step = 5.8 / len(toks)
        for k, tok in enumerate(toks):
            words.append({"text": tok.strip(".,;:?!").upper(), "start_s": round(t + k * step, 3),
                          "end_s": round(t + (k + 0.8) * step, 3)})
        t += 5.8
    return words


def stand_in_timing(path, root):
    """Every line 5.8 s, shared by its beats; a 1.5 s loop ending; the words spread over their lines."""
    script = json.loads(Path(path).read_text(encoding="utf-8"))
    lines = [[5.8 / len(l["beats"])] * len(l["beats"]) for l in script["lines"]]
    return {"total_s": 5.8 * len(lines), "lines": lines, "loop_s": 1.5, "first": (0, 0), "behind": {},
            "words": spread_words(script)}


def stand_in_render(made):
    """explainer.render's stand-in: a tiny short.mp4 and a log with the words and every visual where the stand-in
    timing puts them."""
    def render(resolved, out):
        script = json.loads(Path(resolved).read_text(encoding="utf-8"))
        made["script"] = script
        visuals, t = [], 0.0
        for n, line in enumerate(script["lines"], 1):
            for b in line["beats"]:
                seconds = 5.8 / len(line["beats"])
                visuals.append({"line": n, "source": f"{b['file']}@{b['at']}", "start_s": round(t, 3),
                                "seconds": seconds, "source_start_s": float(b["at"]), "layout": "full",
                                "beat": b["beat"], "loop_tail": False})
                t += seconds
        (Path(out) / "log.json").write_text(json.dumps({"durations": {"video_s": round(t, 3)},
                                                        "music": {"file": "C:/made_up/bed.mp3"},
                                                        "word_times": spread_words(script), "visuals": visuals}),
                                            encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=108x192:d=1", "-f", "lavfi",
                        "-i", "sine=f=440:d=1", "-c:v", "libx264", "-c:a", "aac", "-shortest",
                        str(Path(out) / "short.mp4")], capture_output=True)
    return render


# --- topictest.py lines 521-657 at 505fd65 ---
def stand_in_hud6(path, a, b, prof):
    """The made-up recording's HUD: 2 red stars all along; 3 icons until 14 s, then 2."""
    return [(round(a + k / 2, 2), 2, "red", 3 if a + k / 2 < 14.0 else 2) for k in range(int((b - a) * 2) + 1)]


def run_folder(tmp, picks, shorts):
    folder = Path(tmp) / "launch-2026-11-19"
    folder.mkdir(parents=True)
    cand = {"game": "gta6", "game_name": "GTA 6", "dry_run": False, "picks": picks, "settings": {"library": str(tmp)},
            "recordings": [{"name": "rec_z.mp4", "path": picks[0]["path"], "duration_s": 40.0, "mode": "hud",
                            "hud_check": None}],
            "calibration": {"profile": "gta6", "why": "made up"}, "timing_s": {"index": 1.0}}
    (folder / "candidates.json").write_text(json.dumps(cand), encoding="utf-8")
    (folder / "shorts.json").write_text(json.dumps({"shorts": shorts}), encoding="utf-8")
    return folder


def big_video(path, seconds=30):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1920x1080:r=30:d={seconds}",
                           "-f", "lavfi", "-i", f"sine=f=330:d={seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                          capture_output=True).returncode == 0


def v3_index(video):
    idx = made_up_index("rec_z", [seg(0, 40, "chase", stars=2, police=True)], 40.0,
                        made_up_timeline([2] * 80))
    idx["video"]["path"] = str(video)
    idx["profile"] = {"name": "gta6"}
    return idx


def render_v3_with(tmp, short, pick, video, checker, shorts_name="shorts", used=None):
    shorts = Path(tmp) / shorts_name
    shorts.mkdir()
    if used:
        footage_short.save_used(shorts, "earlier@launch-2026-11-18", used)
    made = {}
    folder = run_folder(Path(tmp) / f"run_{shorts_name}", [pick], [dict(short, short=pick["short"])])
    old = launch.render_one

    def render_one(*a, **kw):                        # the made-up HUD reader, as render() has no hook for it
        kw["hud6"] = stand_in_hud6
        return old(*a, **kw)
    launch.render_one = render_one
    try:
        data = launch.render(folder, shorts_dir=shorts, today=TODAY, log=lambda m: None, facts=FACTS, checker=checker,
                             timing=stand_in_timing, v3_render=stand_in_render(made), indexes=[v3_index(video)],
                             engine="v3")      # PR 30: render() now defaults to v4, as main() does
    finally:
        launch.render_one = old
    return data["shorts"][0], made, shorts


@check
@testkit.full
@nothing_heard
def engine_v3_makes_full_screen_shorts_and_checks_every_caption():
    """render() with engine v3 (named: v4 is the default since PR 30; a made-up voice, render, HUD reader and vision
    model): the hook card from the starred hook, am_puck, music, sound effects and the end pill; every beat is a 1080x1920 full-screen clip of the
    recording; the insets are timed to the words that name the stars and icons (and added where a line names them
    without one); explainer.py reads the script; 100 % of the Short is full-screen gameplay; every caption check
    passes and is kept in checks.json; the Short is READY and its footage is logged as used"""
    import explainer
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "rec_z.mp4"
        if not big_video(video):
            return False
        entry, made, shorts = render_v3_with(tmp, topic_short(), topic_pick(video), video, StandInChecker())
        script = made.get("script") or {}
        files = [b["file"] for l in script.get("lines", []) for b in l["beats"]]
        sizes = {(s["width"], s["height"]) for f in files[:3] for s in probe(f).get("streams", [])
                 if s["codec_type"] == "video"}
        out = Path(entry.get("folder", tmp))
        loaded = explainer.load_script(out / "script_resolved.json", launch.GTA_ROOT) if (
            out / "script_resolved.json").is_file() else None
        checks = json.loads((out / "checks.json").read_text(encoding="utf-8")) if (out / "checks.json").is_file() else {}
        used = json.loads((shorts / footage_short.USED_FOOTAGE).read_text(encoding="utf-8"))
        plans = [json.loads(Path(f).with_suffix(".json").read_text(encoding="utf-8")) for f in files]
    caps = checks.get("caption_checks") or []
    insets = [p["inset"] for p in plans if p.get("inset")]
    return (entry["status"] == "READY" and script.get("open_card") == "WHAT DO THESE|ICONS MEAN?"
            and script.get("voice") == "am_puck" and script.get("music") == "auto" and script.get("sfx") is True
            and script.get("end_pill") == launch.END_PILL and all(b["beat"] == "full" for l in script["lines"]
                                                                   for b in l["beats"])
            and sizes == {(1080, 1920)} and loaded is not None and checks.get("full_screen") == 1.0
            and len(insets) >= 5 and all(i["t1"] - i["t0"] <= proof.INSET_MAX_S + 1e-6 for i in insets)
            and caps and all(c["ok"] for c in caps)
            and any(c["rule"] == "the HUD is on screen" for c in caps)
            and any(c["rule"] == "police in the frame" for c in caps)
            and entry["checks"]["full_screen"] == 1.0
            and not any(f.startswith("SOUND") for f in entry["flags"])
            and used["shorts"] and all(s[0] == "rec_z" for s in used["shorts"][0]["spans"])), (
        entry.get("problems"), [c for c in caps if not c["ok"]])


@check
@testkit.full
def engine_v3_refuses_cards_plain_clips_late_payoffs_and_used_footage():
    """engine v3 refuses what the owner's rules don't allow, before anything is made: a card or a compare (gameplay
    as a small box over a blurred background), an action Short with no lines (no raw gameplay: every Short has a
    voice), a payoff outside 45-85 % of the Short, a beat far from the pick's window, a label naming what its line's
    evidence doesn't show, footage an earlier Short showed, and no vision model to check the captions"""
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "rec_z.mp4"
        if not big_video(video, 30):
            return False
        pick = topic_pick(video)
        action = dict(pick, id="M2", short=2, type="action", format_options=[])
        plain = {"short": 2, "moment": "M2", "type": "action", "hooks": ["He did not see that", "Wait for the crash",
                                                                         "That wall came fast"], "star": 1,
                 "title": "This CRASH came out of absolutely nowhere",
                 "description": "A drive ends against a wall. It all happens in one second.",
                 "hashtags": ["#GTA6", "#GTAVI", "#Shorts"]}
        card = topic_short()
        card["lines"][1]["beats"][0] = {"beat": "card", "at": 6.0}
        compare = topic_short()
        compare["lines"][3]["beats"] = [{"beat": "compare", "top": {"at": 10.0}, "bottom": {"at": 16.0}}]
        late = topic_short()
        late["lines"][3]["payoff"] = False
        late["lines"][1]["payoff"] = True            # the payoff in line 2: 20 % in
        far = topic_short()
        far["lines"][4]["beats"] = [{"beat": "full", "at": 300.0}]
        crash = topic_short()
        crash["lines"][2]["beats"][0]["label"] = "A huge crash"
        cases = [(plain, action, StandInChecker(), None), (card, pick, StandInChecker(), None),
                 (compare, pick, StandInChecker(), None), (late, pick, StandInChecker(), None),
                 (far, pick, StandInChecker(), None), (crash, pick, StandInChecker(), None),
                 (topic_short(), pick, StandInChecker(), [["rec_z", 9.0, 12.0]]), (topic_short(), pick, None, None)]
        results = [render_v3_with(tmp, s, p, video, c, f"s{k}", u)[0] for k, (s, p, c, u) in enumerate(cases)]
    has = lambda r, words: r["status"] == "FAILED" and any(words in p for p in r["problems"])
    return (has(results[0], "every Short has a voice") and has(results[1], "small box over a blurred background")
            and has(results[2], "small box over a blurred background") and has(results[3], "payoff")
            and has(results[4], "far from") and has(results[5], "label") and has(results[6], "earlier Short")
            and has(results[7], "vision model isn't running")), [r["problems"] for r in results]


# --- topictest.py lines 831-855 at 505fd65 ---
@check
def insets_are_timed_to_the_words_that_name_them():
    """place_insets: a written inset is moved to the words of its beat that name the HUD, never over 2 s; a line
    that names the icons on a beat with no inset gets one (the icon row boxed); a line that names nothing keeps its
    beats plain"""
    short = {"lines": [{"say": "Watch the three icons here now"}, {"say": "A calm drive in the city"}]}
    plan = [[{"own": True, "inset": {"zoom": "stars"}, "video": "v"}, {"own": True, "inset": None, "video": "v"}],
            [{"own": True, "inset": None, "video": "v"}]]
    words = [{"text": t, "start_s": s, "end_s": s + 0.3} for t, s in
             (("WATCH", 0.0), ("THE", 0.4), ("THREE", 0.8), ("ICONS", 1.2), ("HERE", 3.1), ("NOW", 3.5),
              ("A", 5.8), ("CALM", 6.2), ("DRIVE", 6.6), ("IN", 7.0), ("THE", 7.4), ("CITY", 7.8))]
    times = {"lines": [[3.0, 2.8], [5.8]], "words": words}
    words2 = [dict(w) for w in words]
    words2[4] = {"text": "ICONS", "start_s": 3.1, "end_s": 3.4}       # "icons" again, in the second beat
    plan2 = [[{"own": True, "inset": {"zoom": "stars"}, "video": "v"}, {"own": True, "inset": None, "video": "v"}],
             [{"own": True, "inset": None, "video": "v"}]]
    notes = launch.place_insets(short, plan, times)
    notes2 = launch.place_insets({"lines": [{"say": "Watch the three icons, icons now"}, short["lines"][1]]}, plan2,
                                 dict(times, words=words2))
    first = plan[0][0]["inset"]
    return bool(0.4 <= first["start"] <= 0.6 and first["start"] + first["length"] <= 3.0 and first["length"] <= 2.0
                and plan[0][1]["inset"] is None and plan[1][0]["inset"] is None and notes == []
                and plan2[0][1]["inset"] and plan2[0][1]["inset"]["box"] == "icons" and notes2), (first, plan2[0][1])


# --- topictest.py lines 872-888 at 505fd65 ---
@check
def the_hook_card_and_beats_for_lines_that_name_none():
    """open_card_text: the starred hook in capitals, 2-3 lines of at most 13 characters ("CAN COPS|FORGET YOU?"), or
    nothing when a word is too long or it needs 4 lines; auto_beats: a line that names no beats gets full-screen
    footage at its evidence, with the stars as an inset (the icon row boxed) for a heat item; 2 beats for a line of 7
    words or more"""
    by_id = {"E1": {"id": "E1", "kind": "heat", "from_s": 14.0, "to_s": 14.0, "at_s": 14.0},
             "E2": {"id": "E2", "kind": "activity", "from_s": 2.0, "to_s": 30.0}}
    one = launch.auto_beats({"say": "An icon goes.", "evidence": ["E1"]}, by_id, 1, False)
    two = launch.auto_beats({"say": "The chase goes on for a long, long time.", "evidence": ["E2"]}, by_id, 1, False)
    return (launch.open_card_text("Can cops forget you?") == "CAN COPS|FORGET YOU?"
            and launch.open_card_text("Incomprehensibly fast") is None
            and launch.open_card_text("one two three four five six seven eight nine ten eleven twelve") is None
            and one == [{"beat": "full", "at": 14.0, "inset": {"zoom": "stars", "box": "icons"}}]
            and len(two) == 2 and all(b["beat"] == "full" for b in two)), (one, two)


# --- spreadtest.py lines 1-2 at 505fd65 ---
"""Unit checks for --spread (what ends an action sequence) and for make_rating_page.py's choice of clips, on made-up
scores and clips. No footage, ffmpeg or run folders are needed.


# --- spreadtest.py lines 14-14 at 505fd65 ---
import make_rating_page as page


# --- spreadtest.py lines 139-186 at 505fd65 ---
# --- make_rating_page.py: which clips get rated ---

def run_of(video, *clips):
    """(run_dir, scores) with clips given as (start, end)."""
    return f"run_{video}_{clips[0][0]}", {"input": f"C:\\x\\{video}.webm", "clips": [
        {"start_s": s, "end_s": e, "peak_time_s": s + 5, "file": f"clip_{s}.mp4"} for s, e in clips]}


def rating(start, end):
    return {"start_s": start, "end_s": end, "peak_s": start + 5, "postable": True, "rated": "2026-11-04", "run": "x/1"}


@check
def a_clip_in_two_runs_comes_once():
    """the same clip in the old and the new run is rated once; the other clips stay, in source-time order"""
    got = page.clips_to_rate([run_of("v", (100, 120), (300, 320)), run_of("v", (100, 120), (50, 70))], False)
    return [c["start_s"] for _, c, _ in got] == [50, 100, 300]


@check
def unrated_only_leaves_out_rated_clips():
    """--unrated-only drops a clip that has a rating by eval.py's rule, here another cut with a peak 2 s away"""
    rated = {"v": [rating(102, 125)]}
    got = page.clips_to_rate([run_of("v", (100, 120), (300, 320))], True, lambda video: rated.get(video, []))
    return [c["start_s"] for _, c, _ in got] == [300]


@check
def every_clip_stays_without_unrated_only():
    """without --unrated-only a rated clip is still on the page, as for the held-out test"""
    got = page.clips_to_rate([run_of("v", (100, 120))], False, lambda video: [rating(100, 120)])
    return len(got) == 1


@check
def videos_stay_apart():
    """the same times in two recordings are two clips, grouped by recording"""
    got = page.clips_to_rate([run_of("b", (100, 120)), run_of("a", (100, 120))], False)
    return [v for v, _, _ in got] == ["a", "b"]


@check
def page_shows_nothing_about_the_pick():
    """the page template holds no score, peak, rank, run or tool wording"""
    t = page.TEMPLATE.lower()
    return not any(w in t for w in ("score", "peak", "rank", "gta-clipper", "spread", "scores.json"))


# --- banktest.py lines 604-622 at 505fd65 (ported to engine v4 (launchtest.stand_in_v4); this is its engine v1 form) ---
@check
@lt.nothing_heard
def a_ready_render_is_rendered_not_posted():
    """launch.render with the stand-in voice: a READY Short's footage is logged with status "rendered" and is not locked,
    so a later run may offer it again"""
    pick = dict(lt.chase_pick(), bank_id="1119-120000-0100")
    with tempfile.TemporaryDirectory() as tmp:
        shorts = Path(tmp) / "shorts"
        shorts.mkdir()
        folder = lt.run_folder_with(tmp, [pick], [lt.good_narrated(pick)])
        data = launch.render(folder, shorts_dir=shorts, today=lt.TODAY, log=quiet, facts=lt.FACTS, checker=None,
                             timing=lt.stand_in_voice, narrated_render=lt.stand_in_explainer, indexes=[lt.made_up_idx()],
                             engine="v1")
        used = footage_short.load_used(shorts)["shorts"]
        locked = launch.all_used_spans(shorts)
        status, name = bank.status_of(moment(110, 130), bank.status_spans(shorts))
    e = data["shorts"][0]
    return (e["status"] == "READY" and e["bank_id"] == "1119-120000-0100" and [s["status"] for s in used] == ["rendered"]
            and used[0]["spans"] and locked == [] and status == "rendered" and name == used[0]["name"])


# --- explainertest.py lines 2411-2446 at 505fd65 (trimmed: its edit2 and launch.END_PILL assertions were archived; this is its whole form) ---
@check
def an_end_pill_names_the_channels_real_handle():
    """rule 8 (Nov 26): the channel is @NeonGetawayYT, and some end cards said @NeonGetaway. A pill that names any other
    @handle is refused by explainer and by edit2, the right handle named; @NeonGetawayYT and a pill with no handle ("TEST
    ONLY ...") pass; /launch's own pill, every example script and the commands' examples say @NeonGetawayYT"""
    import edit2
    import launch
    assets()

    def problems(pill):
        try:
            ex.load_script(write_script("handle.json", title="Handle", end_pill=pill,
                                        lines=[{"say": "One two three.", "visuals": ["shot.png"]}]), ROOT)
            return ""
        except ex.ScriptError as e:
            return str(e)

    def v2(pill):
        raw = json.loads((HERE / "examples" / "s4_sample.json").read_text(encoding="utf-8"))
        raw["end_pill"] = pill
        try:
            edit2.load(raw)
            return ""
        except edit2.EditError as e:
            return str(e)
    wrong, right = problems("@NeonGetaway • Subscribe"), problems("@NeonGetawayYT • Subscribe")
    plain, other = problems("TEST ONLY • not for posting"), problems("@SomeoneElse • Subscribe")
    v2_wrong = v2("@NeonGetaway • Subscribe")
    files = [*(HERE / "examples").rglob("*.json"), *(HERE / ".claude" / "commands").glob("*.md"), HERE / "launch.py",
             HERE / "explainer.py", HERE / "edit2.py"]
    stale = [f.name for f in files if re.search(r"@NeonGetaway(?!YT)", f.read_text(encoding="utf-8"))]
    print(f"       wrong: {wrong[-120:]!r}; files still naming @NeonGetaway: {stale}")
    return ("the channel is @NeonGetawayYT" in wrong and "names @NeonGetaway;" in wrong and right == "" and plain == ""
            and "@SomeoneElse" in other and "the channel is @NeonGetawayYT" in v2_wrong
            and "the channel is" not in v2("@NeonGetawayYT • Subscribe")
            and launch.END_PILL == "@NeonGetawayYT • Subscribe" and stale == [])
