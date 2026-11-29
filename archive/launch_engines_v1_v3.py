"""ARCHIVED, not run: /launch's render engines v1, v2 and v3, and the helpers only they used, moved verbatim out of
launch.py on Nov 29, 2026 (docs/archive.md). Engine v4 (launch.render_v4) is the only one /launch has.

  v1 (PR 25): an ACTION CLIP cut by clip.py's rules with hooks.py's banner, cold open and zoom (render_action), or a
      NARRATED Short through explainer.py (render_narrated).
  v2 (PR 26): the story layer through edit2.py (render_story; edit2.py is archive/edit2.py).
  v3 (launch-fixes): every Short the Step 0 sample's way: hook card, full-screen beats, insets (plan_v3, render_v3).

Each block below is exactly what launch.py had at commit 505fd65 (the last commit where these engines ran, with their
checks), at the line numbers given. They use launch.py's own globals, so this file does not import or run on its own:
to bring an engine back, check launch.py out of 505fd65.
"""

# --- launch.py lines 2080-2084 at 505fd65 ---
END_PILL = "@NeonGetawayYT • Subscribe"   # Nov 26: the channel's handle (explainer.HANDLE)
NARRATED_LENGTH = (20.0, 35.0)
GAME_LUFS, MUSIC_LUFS = -14.0, -28.0     # an ACTION CLIP: the game's sound (as loud as every Short), the music bed 14 LU under it
MIX_LIMIT_DB = -1.5                      # the final mix goes through a true-peak limiter at this; the guard wants < -1
MUSIC_FADE_IN_S, MUSIC_FADE_OUT_S = 0.5, 1.0

# --- launch.py lines 2086-2087 at 505fd65 ---
PEAK_SLACK_S = 1.0                       # an AUTO PEAK must lie this close to the evidence it names
HOOK_SECONDS = 3.0

# --- launch.py lines 2161-2181 at 505fd65 ---
def check_peak(short, m, no_cold_open):
    """(peak in the recording's seconds or None, problems). The peak must name an evidence item of the moment's
    peak_options and lie within PEAK_SLACK_S of it, inside the clip."""
    peak = short.get("peak")
    if no_cold_open or peak is None:
        return None, []
    if not isinstance(peak, dict) or not isinstance(peak.get("at_s"), (int, float)) or isinstance(peak.get("at_s"), bool):
        return None, ["peak: {\"evidence\": \"E4\", \"at_s\": seconds in the recording}, or null for no cold open"]
    at = float(peak["at_s"])
    opts = [o for o in m.get("peak_options", []) if o["evidence"] == peak.get("evidence")]
    if not opts:
        names = ", ".join(o["evidence"] for o in m.get("peak_options", [])) or "none: this moment gets no cold open"
        return None, [f"peak: evidence {peak.get('evidence')!r} is not one of this moment's peak options ({names})"]
    o = opts[0]
    w0, w1 = m["window"]
    if not (o["from_s"] - PEAK_SLACK_S <= at <= o["to_s"] + PEAK_SLACK_S and w0 + 0.5 <= at <= w1 - 0.8):
        return None, [f"peak: {at:.1f} s is not within {PEAK_SLACK_S:g} s of {o['evidence']} "
                      f"({o['from_s']:.1f}-{o['to_s']:.1f} s) inside the clip ({w0:.1f}-{w1:.1f} s)"]
    return round(at, 2), []

# --- launch.py lines 2196-2364 at 505fd65 ---
def tools():
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise LaunchError("ffmpeg and ffprobe must be on PATH")
    return ffmpeg, ffprobe


def pick_music(seconds, seed):
    import explainer
    music, note = explainer.pick_music("auto", GTA_ROOT, seconds, seed)
    return (Path(music) if music else None), note


def mix_music(src, music, dst, seconds, has_game):
    """dst = src's picture as it is, with the game's sound at GAME_LUFS and a music bed MUSIC_LUFS under it (faded in
    and out), through the true-peak limiter. No music: the game alone; no game sound: the music alone, a little up."""
    inputs = ["-i", str(src)] + (["-stream_loop", "-1", "-i", str(music)] if music else [])
    fade = (f"afade=t=in:d={MUSIC_FADE_IN_S:g},afade=t=out:st={max(0.0, seconds - MUSIC_FADE_OUT_S):.3f}:"
            f"d={MUSIC_FADE_OUT_S:g}")
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    parts = []
    if has_game:
        parts.append(f"[0:a]{fmt},loudnorm=I={GAME_LUFS:g}:TP=-2:LRA=11,{fmt}[g]")
    if music:
        level = MUSIC_LUFS if has_game else GAME_LUFS - 4
        parts.append(f"[1:a]{fmt},atrim=0:{seconds:.3f},loudnorm=I={level:g}:TP=-2:LRA=11,{fmt},{fade}[m]")
    if has_game and music:
        parts.append(f"[g][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                     f"{safety_checks.limiter(MIX_LIMIT_DB)}[a]")
    elif has_game or music:
        parts.append(f"[{'g' if has_game else 'm'}]{safety_checks.limiter(MIX_LIMIT_DB)}[a]")
    else:
        shutil.copyfile(src, dst)
        return
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "0:v",
                           "-c:v", "copy", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                           "-t", f"{seconds:.3f}", "-movflags", "+faststart", str(dst)], capture_output=True, text=True)
    if done.returncode:
        raise RenderProblem(f"ffmpeg could not mix the music in: {done.stderr.strip()[-400:]}")


def render_action(short, m, out_dir, hook, peak, log=print):
    """An ACTION CLIP: the window cut to 1080x1920 exactly as clip.py cuts its clips, then hooks.py's banner (3 s),
    cold open and punch-in zoom at the auto peak, then the music bed under the game's sound and the limiter. Returns
    what was done."""
    import hooks
    ffmpeg, ffprobe = tools()
    video = Path(m["path"])
    info = clip.probe(ffprobe, video)
    range_fix = clip.needs_range_fix(info["video_codec"], info["color_range"])
    encoder, enc_args = clip.pick_encoder(ffmpeg)
    w0, w1 = m["window"]
    raw = out_dir / "clip_01.mp4"
    clip.render(ffmpeg, video, {"start_s": w0, "duration_s": round(w1 - w0, 3)}, raw, False, enc_args,
                info["has_audio"], range_fix)
    typed = hook + (f" | peak: {peak - w0:.2f}" if peak is not None else "")
    opts = {"style": hooks.DEFAULT_STYLE, "seconds": HOOK_SECONDS, "cold_open": True, "zoom": True}
    try:
        plan = hooks.plan_clip({"rank": 1, "file": raw.name}, typed, out_dir, ffmpeg, ffprobe, opts)
        hooks.burn_clip(plan, out_dir, ffmpeg, enc_args)
    except hooks.HookError as e:
        raise RenderProblem(f"the hook could not be burned in: {e}") from None
    final = out_dir / f"{plan['cid']}_final.mp4"
    music, note = pick_music(plan["final_s"], short.get("title", ""))
    mix_music(final, music, out_dir / "short.mp4", plan["final_s"], plan["has_game"])
    for f in (raw, final, out_dir / f"{plan['cid']}_hook.ass"):
        f.unlink(missing_ok=True)
    return {"length_s": round(plan["final_s"], 2), "cold_open": plan["cold"], "zoom_at_s": plan["zoom"],
            "music": music.name if music else None, "music_note": note, "encoder": encoder,
            "shown": [[Path(m["path"]).stem, w0, w1]]}


WORDS_PER_BEAT = 7          # the voice says about 4 words a second, so a beat of about 7 words lasts 1.5-2 s


def layout(line, n, by_id):
    """A narrated line's beats: a line about the stars floats the footage as one 16:9 card (the HUD stays in view);
    the others switch between full screen and a card about every WORDS_PER_BEAT words (the explainer's 1.5-2 s), at
    least twice, starting with a different one on every other line, so the picture keeps changing."""
    stars = any(by_id.get(i, {}).get("kind") == "stars" for i in line.get("evidence", []))
    if stars:
        return ["card"]
    count = max(2, math.ceil(len(str(line.get("say", "")).split()) / WORDS_PER_BEAT))
    kinds = ("full", "card") if n % 2 == 0 else ("card", "full")
    return [kinds[k % 2] for k in range(count)]


def narrated_script(short, m, ats=None):
    """The explainer.py script for a narrated Short: the voice (am_puck), captions, music, sound effects and the
    subscribe pill as every Short, over the moment's footage playing on in real time: each beat starts where the one
    before it ended. ats: the start of every beat, per line; None puts every beat at the window's start (only for
    timing, which doesn't depend on it)."""
    by_id = {e["id"]: e for e in m["evidence"]}
    lines = []
    for n, line in enumerate(short["lines"]):
        beats = []
        for k, kind in enumerate(layout(line, n, by_id)):
            at = ats[n][k] if ats else m["window"][0]
            beat = {"beat": kind, "file": m["path"], "at": f"{at:.3f}", "sound": True}
            if kind == "card":
                beat["card_aspect"] = "16:9"
            beats.append(beat)
        out = {"say": line["say"], "beats": beats}
        for key in ("green", "red"):
            if isinstance(line.get(key), list):
                out[key] = line[key]
        lines.append(out)
    speed = short.get("speed", 1.0)
    return {"title": short["title"], "voice": "am_puck", "speed": speed if isinstance(speed, (int, float)) else 1.0,
            "music": "auto", "sfx": True, "end_pill": END_PILL, "lines": lines}


def render_narrated(short, m, out_dir, facts, today, indexes, log=print, timing=None, render=None):
    """A NARRATED Short: time the voice, put each beat's footage where the one before ended, check every line
    against the evidence on screen while it is spoken, render with explainer.py, then check what got on screen."""
    import explainer
    w0, w1 = m["window"]
    path = out_dir / "script_timing.json"
    path.write_text(json.dumps(narrated_script(short, m), indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        times = (timing or explainer.timing)(path, GTA_ROOT)
    except explainer.ScriptError as e:
        raise RenderProblem(f"explainer.py can't read the script: {e}") from None
    finally:
        path.unlink(missing_ok=True)
    total = times["total_s"]
    words = footage_short.make_short.spoken_words({"lines": short["lines"]})
    problems = []
    room = w1 - w0
    top = min(NARRATED_LENGTH[1], room)
    if not NARRATED_LENGTH[0] <= total <= top:
        rate = words / max(total, 1.0)
        change = round((min(max(total, NARRATED_LENGTH[0] + 2), top - 1) - total) * rate)
        problems.append(f"the voice comes to {total:.1f} s with {words} words; this Short can be {NARRATED_LENGTH[0]:g}-"
                        f"{top:.0f} s (its clean footage is {room:.0f} s). {'Add' if change > 0 else 'Cut'} about "
                        f"{abs(change)} words")
    ats, spans, t = [], [], w0
    for n, line_lengths in enumerate(times["lines"]):
        ats.append([])
        start = t
        for seconds in line_lengths:
            ats[-1].append(round(t, 3))
            t += seconds
        spans.append((round(start, 2), round(t, 2)))
    more, flags, claims = truth.check_short(short, m, facts, today, spans)
    problems += more
    if problems:
        raise RenderProblem("\n  ".join(problems))
    script = narrated_script(short, m, ats)
    resolved = out_dir / "script_resolved.json"
    resolved.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    if render:
        render(resolved, out_dir)
    else:
        try:
            explainer.render(resolved, GTA_ROOT, SHORTS_DIR, run_dir=out_dir)
        except explainer.ScriptError as e:
            raise RenderProblem(f"explainer.py can't render it: {e}") from None
    run_log = json.loads((out_dir / "log.json").read_text(encoding="utf-8"))
    shown = footage_short.shown_spans(run_log, [m["path"]])
    bad = footage_short.unclean(shown, indexes)
    if bad:
        raise RenderProblem("what got on screen is not all clean footage:\n  " + "\n  ".join(bad))
    (out_dir / "claims.txt").write_text(truth.claims_text(short, m, claims, facts), encoding="utf-8")
    return {"length_s": round((run_log.get("durations") or {}).get("video_s", total), 2), "flags": flags,
            "line_spans": spans, "music": Path((run_log.get("music") or {}).get("file") or "").name or None,
            "shown": [[Path(s["video"]).stem, s["start_s"], s["end_s"]] for s in shown]}

# --- launch.py lines 2365-2534 at 505fd65 ---
# --- Engine v2 (PR 26): the story layer ---

STORY_LENGTH = (25.0, 40.0)              # a narrated story Short's length (the formats' 25-40 s)
ENGINES = ("v4", "v3", "v2", "v1")             # v3 (launch-fixes, default): the Step 0 sample's way, both types;
                                         # v2: PR 26's story layer (narrated only); v1: PR 25's explainer.py render
# Words that never anchor a line to a 'seen' item, however often the model's own lines use them.
ANCHOR_STOP = {"with", "from", "into", "that", "this", "there", "their", "they", "then", "than", "what", "when",
               "where", "while", "your", "have", "been", "just", "like", "over", "onto", "through", "right", "behind",
               "front", "some", "also", "very", "still", "here", "game", "gta", "screen", "shows", "seen", "view",
               "camera", "player", "character", "scene", "image", "frame", "appears", "visible", "near", "next"}


def compare_of(m, short):
    """The F1 other side this pick offers, or None. Only an F1 Short uses it: a pick that could also be F1 but is made
    as F3 shows none of it, so it gets no stand-in flag and its GTA 5 clip is not logged as shown."""
    if short.get("format") != "F1":
        return None
    return next((f["compare"] for f in m.get("format_options") or [] if f["format"] == "F1"), None)


def line_anchors(line, by_id):
    """The words of an on_screen line that name one of its own footage evidence items, each with that item's time:
    edit2 puts the item on screen within 0.5 s of the word (the owner's rule 4). Star, police, crash ... words go by
    truth.WORDS; other words by the item's own words ('seen' lines), leaving out ANCHOR_STOP."""
    if line.get("claim") != "on_screen":
        return []
    items = [by_id[i] for i in line.get("evidence", []) if i in by_id and by_id[i]["kind"] not in ("rockstar", "compare")]
    out, used = [], set()
    for w in truth.words_of(line.get("say", "")):
        low = w.lower().strip("'’")
        family = next((tuple(words) for words, _ in truth.WORDS if low in words), None)
        if low in used or low in ANCHOR_STOP or (family and family in used):
            continue                         # one anchor per thing a line names ("wanted ... stars" is one thing)
        named = [e for e in items if truth.names_item(low, e)]
        if named:                            # the item of the word's own kind first ("police" -> police seen), then the
            e = min(named, key=lambda e: (anchor_rank(low, e), e["to_s"] - e["from_s"]))   # most exact time
            out.append({"word": w, "from_s": e["from_s"], "to_s": e["to_s"], "evidence": e["id"]})
            used.update({low, family} - {None})
    return out


def anchor_rank(word, item):
    """0 when the item is of the kind a word's family is mainly about (a star word and a HUD star item, a police word
    and a police item), else 1."""
    for words, kinds in truth.WORDS:
        if word in words:
            kind, value = kinds[0]
            return 0 if item["kind"] == kind and (value is None or item["value"] == value) else 1
    return 0


def story_script(short, m, folder, dry_run):
    """The edit2 script for a narrated story Short: the moment's window as one continuous event, each line's anchors,
    its pops (an F1 pip or split gets the other side's file, label and the DRYRUN STAND-IN note), the break, the
    yellow captions, am_puck and the silent subscribe pill."""
    by_id = {e["id"]: e for e in m["evidence"]}
    side = compare_of(m, short)
    profile = Path(folder) / "profiles" / f"{m['profile']}.json"
    lines = []
    for line in short["lines"]:
        pops = []
        for p in line.get("pops", []) or []:
            p = {k: v for k, v in p.items() if k not in ("compare",)}
            if p.get("kind") == "pip" and line_compare(line) and side:
                p.update(file=side["file"], at=side["at"], label=side["label"])
                if side.get("note"):
                    p["note"] = side["note"]
            pops.append(p)
        lines.append({"say": line["say"], "anchors": line_anchors(line, by_id), "pops": pops,
                      "payoff": bool(line.get("payoff")), "loop": bool(line.get("loop"))})
    script = {"title": short["title"], "voice": "am_puck", "caption_style": short.get("caption_style", "yellow"),
              "music": "auto", "game_audio": True, "end_pill": END_PILL,
              "profile": str(profile if profile.is_file() else m["profile"]),
              "moment": {"file": m["path"], "window": list(m["window"]), "focus": short.get("focus", 0.5),
                         "action_s": m.get("anchor_s")}, "lines": lines}
    brk = short.get("break")
    if isinstance(brk, dict):
        brk = {k: v for k, v in brk.items() if k not in ("compare", "evidence")}
        if brk.get("kind") == "split" and side:
            own = "GTA 5" if side["label"] == "GTA 6" else "GTA 6"
            brk.update(file=side["file"], at=side["at"], label=brk.get("label") or own,
                       bottom_label=brk.get("bottom_label") or side["label"])
            if side.get("note"):
                brk["note"] = side["note"]
        if brk.get("kind", "freeze") == "freeze" and short["break"].get("evidence") in by_id and "at_s" not in brk:
            e = by_id[short["break"]["evidence"]]       # the first moment the detail is on screen
            brk["at_s"] = e.get("at_s", min(e["from_s"] + 0.5, e["to_s"]))
        script["break"] = brk
    return script


def line_compare(line):
    return any(str(i).startswith(("R", "C")) for i in line.get("evidence", []))


def story_spans(tl, m, side):
    """What a v2 render puts on screen, for the clean-footage check and the used-footage log: every footage shot,
    the loop ending and the freeze's frame from the moment, and an F1 clip from the GTA 5 library."""
    stem = Path(m["path"]).stem
    out = []
    for s in tl["shots"]:
        end = s["src"] + (s["frames"] / 30.0 if s["kind"] != "break" else 0.04)
        what = {"footage": "a background shot", "loop": "the loop ending", "break": "the break"}[s["kind"]]
        out.append({"video": m["path"], "stem": stem, "start_s": round(s["src"], 3), "end_s": round(end, 3),
                    "line": None, "what": what})
    if side and not side.get("standin"):
        out.append({"video": side["file"], "stem": Path(side["file"]).stem, "start_s": side["at"],
                    "end_s": side["at"] + 6.0, "line": None, "what": "the GTA 5 side"})
    return out


def render_story(short, m, out_dir, facts, today, indexes, folder, dry_run, log=print, synth=None, v2_render=None):
    """A NARRATED story Short through edit2 (engine v2): the script is checked (truth.py, the story rules), the voice
    is made and the timeline planned (one moment in order, every named thing on screen within 0.5 s of its word, the
    setup first), then the timing rules (25-40 s, the payoff at 45-75 %), then it renders and what got on screen is
    checked against the index."""
    import edit2
    side = compare_of(m, short)
    if side and side.get("standin") and not dry_run:
        raise RenderProblem("a DRYRUN STAND-IN is never used outside a dry run")
    script = story_script(short, m, folder, dry_run)
    try:
        loaded = edit2.load(script)
        tl = edit2.plan(loaded, synth)
    except (edit2.EditError, explainer_error()) as e:
        raise RenderProblem(f"edit2 can't make it: {e}") from None
    problems = list(tl["problems"])
    total = tl["total_s"]
    if not STORY_LENGTH[0] <= total <= STORY_LENGTH[1]:
        words = sum(len(edit2.line_tokens(l["say"])) for l in short["lines"])
        problems.append(f"the Short comes to {total:.1f} s with {words} words; a story Short is {STORY_LENGTH[0]:g}-"
                        f"{STORY_LENGTH[1]:g} s ({'add' if total < STORY_LENGTH[0] else 'cut'} words)")
    payoff = next((k for k, l in enumerate(short["lines"]) if l.get("payoff")), None)
    payoff_at = None
    if payoff is not None:
        payoff_at = round(tl["line_starts"][payoff] / total, 3)
        if not truth.PAYOFF_AT[0] <= payoff_at <= truth.PAYOFF_AT[1]:
            problems.append(f"line {payoff + 1}: the payoff starts {payoff_at:.0%} into the Short; it belongs at "
                            f"{truth.PAYOFF_AT[0]:.0%}-{truth.PAYOFF_AT[1]:.0%} (move words before or after it)")
    more, flags, claims = truth.check_short(short, m, facts, today, tl["line_spans"])
    problems += more
    if problems:
        raise RenderProblem("\n  ".join(dict.fromkeys(problems)))
    (out_dir / "script_v2.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        data = (v2_render or edit2.render_plan)(loaded, tl, out_dir, log=lambda s: log("  " + s))
    except edit2.EditError as e:
        raise RenderProblem(f"edit2 can't render it: {e}") from None
    shown = story_spans(tl, m, side)
    bad = footage_short.unclean(shown, indexes)
    if bad:
        raise RenderProblem("what got on screen is not all clean footage:\n  " + "\n  ".join(bad))
    if side and side.get("standin"):
        flags.append(f"DRYRUN STAND-IN: the GTA 6 side of this F1 is Rockstar's official picture "
                     f"({Path(side['file']).name}), only for the dry run")
    skipped = [p for p in data.get("pops", []) if p.get("skipped")]
    if skipped:
        flags.append("CIRCLE LEFT OUT: " + "; ".join(f"line {p['line']} on {p['word']!r}" for p in skipped)
                     + " (its target couldn't be followed)")
    gaps = data.get("gaps_over_2s") or []
    (out_dir / "claims.txt").write_text(truth.claims_text(short, m, claims, facts), encoding="utf-8")
    return {"length_s": round(data.get("length_s", total), 2), "flags": flags, "format": short.get("format"),
            "payoff_at": payoff_at, "line_spans": tl["line_spans"], "music": Path((data.get("music") or {}).get("file")
                                                                                   or "").name or None,
            "anchors": [{k: x[k] for k in ("line", "word", "shown_s", "from_s", "to_s", "ok")} for x in tl["anchors"]],
            "gaps_over_2s": gaps, "pops": len(data.get("pops", [])) - len(skipped),
            "pop_interval_s": data.get("pop_interval_s"), "background_avg_s": (data.get("background") or {}).get("average_s"),
            "shown": [[s["stem"], s["start_s"], s["end_s"]] for s in shown]}

# --- launch.py lines 2548-2550 at 505fd65 ---
ENGINE_V3_BEATS = ("full", "banner")
TOPIC_LENGTH = (25.0, 39.0)              # a narrated (topic) Short's length
ACTION_V3_LENGTH = (16.0, 32.0)          # an action Short's

# --- launch.py lines 2552-2553 at 505fd65 ---
PAYOFF_V3 = (0.45, 0.85)                 # the payoff line starts this far in (the owner's sample: about 80 %)
BEAT_NEAR_S = 60.0                       # a beat of the pick's own recording stays this near its window

# --- launch.py lines 2591-2768 at 505fd65 ---
def auto_beats(line, by_id, n, action):
    """Beats for a line that names none: full-screen footage at each cited evidence item (time order), with the stars
    as an inset for a star, heat or star-look item (the icon row boxed for heat); at least 2 for a line of 7 words or
    more."""
    items = sorted((by_id[i] for i in line.get("evidence", []) if i in by_id), key=lambda e: e["from_s"])
    beats = []
    for e in items:
        at = e.get("at_s", e["from_s"])
        if e["kind"] in ("stars", "heat", "star_look"):
            beats.append({"beat": "full", "at": at,
                          "inset": {"zoom": "stars", "box": "icons" if e["kind"] == "heat" else "stars"}})
        else:
            beats.append({"beat": "full", "at": at + 0.5})
    want = 2 if len(str(line.get("say", "")).split()) >= 7 else 1
    while beats and len(beats) < want:
        beats.append({"beat": "full", "at": beats[-1]["at"] + 2.0})
    return beats


def beat_key(spec):
    import hashlib
    return hashlib.sha1(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def compose_beat(video, at, out_dir, prof, frame, inset=None, focus=None, sound=False, info=None):
    """One beat's 1080x1920 clip (proof.CLIP_S long, reused when the same beat was made before): the recording from
    `at`, full screen, the 9:16 window following the action (or held at `focus`, 0-1), with the inset on top. Returns
    (clip path, its plan: the window's keys and the inset's rect, box and times)."""
    import proof
    info = info or clip.probe(shutil.which("ffprobe"), Path(video))
    shown_w, shown_h = proof.shown_size(info)
    cw = proof.crop_width(shown_h)
    ins = None
    if inset:
        rect, detail = proof.inset_rect(inset.get("zoom", "stars"), prof, frame)
        box = inset.get("box")
        if isinstance(box, str):
            box = proof.hud_box(box, prof)
        elif box is None and detail is not None:
            box = detail
        t0 = float(inset.get("start", proof.INSET_START_S))
        ins = {"rect": rect, "zoom": inset.get("zoom", "stars"), "t0": t0,
               "t1": round(t0 + float(inset.get("length", proof.INSET_LEN_S)), 3),
               "from_s": float(inset.get("at", at + t0)), "box": proof.box_in_inset(box, rect) if box else None,
               "box_name": inset.get("box") if isinstance(inset.get("box"), str) else ("detail" if box else None)}
    spec = {"video": str(video), "at": round(at, 3), "inset": ins, "focus": focus, "sound": bool(sound),
            "clip_s": proof.CLIP_S, "v": 1}
    path = Path(out_dir) / "beats" / f"{beat_key(spec)}.mp4"
    plan_file = path.with_suffix(".json")
    if path.is_file() and plan_file.is_file():
        return path, json.loads(plan_file.read_text(encoding="utf-8"))
    if focus is not None:
        keys = [(0.0, min(max(0, round(focus * shown_w - cw / 2)), shown_w - cw))]
    else:
        frames, fw, fh = proof.gray_frames(video, at, proof.CLIP_S, proof.FOLLOW_FPS, proof.FOLLOW_W, info)
        keys = proof.crop_keys(proof.follow_track(frames, fw, fh, cw / shown_w), proof.FOLLOW_FPS, shown_w, cw)
    proof.vertical_clip(video, at, proof.CLIP_S, path, keys, ins, sound, info)
    plan = {"keys": keys, "crop_w": cw, "shown": [shown_w, shown_h], "inset": ins}
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    return path, plan


def plan_v3(short, m, videos=None):
    """(plan, problems): every beat of every line as a spec, checked, nothing made yet. plan: per line, per beat
    {"kind", "video", "path", "from_s", "own", "inset" (as written, or None), "focus", "sound", "label", "text",
    "weight"}. videos: {recording stem: path} for B-roll from another recording ("video")."""
    import proof
    action = m["type"] == "action"
    by_id = {e["id"]: e for e in m["evidence"]}
    problems, plan = [], []
    w0, w1 = m["window"]
    videos = dict(videos or {}, **{m["video"]: m["path"]})
    for n, line in enumerate(short.get("lines") or [], 1):
        raw = line.get("beats") or auto_beats(line, by_id, n, action)
        lp = []
        for k, b in enumerate(raw, 1):
            where = f"line {n}, beat {k}"
            kind = b.get("beat", "full") if isinstance(b, dict) else None
            if kind in ("card", "compare"):
                problems.append(f"{where}: a {kind} puts the gameplay in a small box over a blurred background; use a "
                                "full beat (a HUD close-up goes in its \"inset\", for at most 2 s)")
                continue
            if kind not in ENGINE_V3_BEATS:
                problems.append(f"{where}: \"beat\" is one of {', '.join(ENGINE_V3_BEATS)}")
                continue
            at = b.get("at")
            if isinstance(at, bool) or not isinstance(at, (int, float)):
                problems.append(f"{where}: \"at\" is the second of the recording it shows")
                continue
            stem = b.get("video") or m["video"]
            if stem not in videos:
                problems.append(f"{where}: no recording {stem!r} in the library")
                continue
            own = stem == m["video"]
            if own and not w0 - BEAT_NEAR_S <= at <= w1 + BEAT_NEAR_S:
                problems.append(f"{where}: at {at:.1f} s is far from this pick's window ({w0:.0f}-{w1:.0f} s); "
                                "B-roll from elsewhere names its \"video\"")
                continue
            inset = b.get("inset")
            if inset is not None:
                if not isinstance(inset, dict):
                    problems.append(f"{where}: \"inset\" is {{\"zoom\": \"stars\", \"box\": \"icons\"}} or similar")
                    continue
                if not own:
                    problems.append(f"{where}: an inset shows the pick's own HUD; it can't go on B-roll from "
                                    "another recording")
                    continue
                length, start = inset.get("length"), inset.get("start")
                if length is not None and (isinstance(length, bool) or not isinstance(length, (int, float))
                                           or not 0.5 <= length <= proof.INSET_MAX_S):
                    problems.append(f"{where}: an inset shows for 0.5-{proof.INSET_MAX_S:g} s (\"length\")")
                    continue
                if start is not None and (isinstance(start, bool) or not isinstance(start, (int, float))
                                          or start < 0):
                    problems.append(f"{where}: an inset's \"start\" is the seconds into its beat it appears")
                    continue
            focus = b.get("focus")
            if focus is not None and (isinstance(focus, bool) or not isinstance(focus, (int, float))
                                      or not 0 <= focus <= 1):
                problems.append(f"{where}: \"focus\" is 0-1 (where across the picture the window sits)")
                continue
            if kind == "banner" and not str(b.get("text") or "").strip():
                problems.append(f"{where}: a banner has \"text\" (1-3 words)")
                continue
            lp.append({"kind": kind, "video": stem, "path": videos[stem], "from_s": round(at, 2), "own": own,
                       "inset": dict(inset) if inset else None, "focus": focus, "sound": bool(b.get("sound", action)),
                       "label": b.get("label"), "text": b.get("text"), "weight": b.get("weight")})
        plan.append(lp)
    return plan, problems


def v3_script(short, plan, files=None):
    """The explainer script for a plan. files: per line, per beat, the composed clip (played from its start); without
    them every beat points at its recording at its second (enough for explainer.timing)."""
    lines = []
    for n, (line, lp) in enumerate(zip(short.get("lines") or [], plan)):
        beats = []
        for k, e in enumerate(lp):
            clip_file = files[n][k] if files else None
            out = {"beat": e["kind"], "file": str(clip_file or e["path"]), "at": "0" if clip_file else f"{e['from_s']:.3f}"}
            if e["sound"]:
                out["sound"] = True
            if e["kind"] == "banner":
                out["text"] = str(e["text"])
            elif e.get("label"):
                out["label"] = e["label"]
            if e.get("weight"):
                out["weight"] = e["weight"]
            beats.append(out)
        out_line = {"say": line.get("say", ""), "beats": beats}
        for key in ("green", "red"):
            if isinstance(line.get(key), list):
                out_line[key] = line[key]
        lines.append(out_line)
    hooks = short.get("hooks") or []
    star = short.get("star")
    hook = hooks[star] if isinstance(star, int) and 0 <= star < len(hooks) else None
    script = {"title": short.get("title") or "Short", "voice": "am_puck",
              "speed": short.get("speed", 1.0) if isinstance(short.get("speed"), (int, float)) else 1.0,
              "music": "auto", "sfx": True, "end_pill": END_PILL, "lines": lines}
    card = short.get("open_card") or (open_card_text(hook) if hook else None)
    if card:
        script["open_card"] = card
    return script


def beat_slots(times):
    """Per line, per beat: (start on the Short's timeline, seconds on screen), from explainer.timing."""
    out, t = [], 0.0
    for lengths in times["lines"]:
        row = []
        for seconds in lengths:
            row.append((round(t, 3), seconds))
            t += seconds
        out.append(row)
    return out

# --- launch.py lines 2786-2861 at 505fd65 ---
def place_insets(short, plan, times):
    """Engine v3: each inset is timed to the words that name what it shows: from just before the first HUD word of
    its beat to just after the last, at most proof.INSET_MAX_S (an inset written with "start" keeps it). A line that
    names the HUD on a beat of its own footage with no inset gets one there (the stars, the icon row boxed for icons
    or heat). Returns notes for the log."""
    import proof
    words = times.get("words") or []
    slots = beat_slots(times)
    notes = []
    line_ends = [row[-1][0] + row[-1][1] if row else 0.0 for row in slots]
    for n, (line, lp) in enumerate(zip(short.get("lines") or [], plan)):
        lo = slots[n][0][0] if slots[n] else 0.0
        hi = line_ends[n]
        mine = [w for w in words if lo <= w["start_s"] < hi]
        need = [mine[k] for k in hud_words(mine, line.get("say", ""))]
        for k, (e, (start, seconds)) in enumerate(zip(lp, slots[n])):
            inside = [w for w in need if start <= w["start_s"] < start + seconds]
            ins = e.get("inset")
            if ins is None and inside and e["own"]:
                toks = word_tokens(line.get("say", ""))
                ins = e["inset"] = {"zoom": "stars",
                                    "box": "icons" if any(x in ("icon", "icons", "heat") for x in toks) else "stars"}
                notes.append(f"line {n + 1}, beat {k + 1}: added the stars' inset for "
                             + ", ".join(f'"{w["text"]}"' for w in inside))
            if ins is None:
                continue
            if ins.get("start") is None:
                if inside:
                    t0 = max(0.0, inside[0]["start_s"] - start - 0.25)
                    t1 = min(seconds, max(t0 + 0.8, inside[-1]["end_s"] - start + 0.35))
                else:
                    t0, t1 = proof.INSET_START_S, min(seconds, proof.INSET_START_S + proof.INSET_LEN_S)
                ins["start"], ins["length"] = round(t0, 2), round(max(0.5, min(proof.INSET_MAX_S, t1 - t0)), 2)
            elif ins.get("length") is None:
                ins["length"] = proof.INSET_LEN_S
    return notes


def compose_plan(plan, out_dir, prof, frame, log=print):
    """Every beat's full-screen clip (compose_beat); fills each plan entry's "clip" and "inset" (as made). Returns
    (files per line per beat, problems)."""
    import proof
    files, problems = [], []
    for n, lp in enumerate(plan, 1):
        row = []
        for k, e in enumerate(lp, 1):
            try:
                path, cplan = compose_beat(e["path"], e["from_s"], out_dir, prof, frame, e.get("inset"), e["focus"],
                                           e["sound"])
            except (proof.ProofError, clip.ProfileError) as err:
                problems.append(f"line {n}, beat {k}: {err}")
                row.append(None)
                continue
            e["clip"], e["inset"] = str(path), cplan.get("inset")
            if cplan.get("inset"):
                problems += proof.safe_zone_problems(proof.inset_screen_rect(), f"line {n}, beat {k}: the inset")
            row.append(path)
        files.append(row)
    return files, problems


def v3_spans(plan, times):
    """Per line, the pick's own recording seconds on screen while it is spoken (B-roll from another recording left
    out), and every beat: ([(from_s, to_s) or None per line], [(line, video, from_s, to_s, seconds) per beat])."""
    line_spans, beats = [], []
    for n, (lp, lengths) in enumerate(zip(plan, times["lines"]), 1):
        own = []
        for entry, seconds in zip(lp, lengths):
            span = (n, entry["video"], entry["from_s"], round(entry["from_s"] + seconds, 2), seconds)
            beats.append(span)
            if entry["own"]:
                own.append(span)
        line_spans.append((min(s[2] for s in own), max(s[3] for s in own)) if own else None)
    return line_spans, beats

# --- launch.py lines 3111-3117 at 505fd65 ---
def full_screen_share(run_log):
    """The share of the Short whose picture is gameplay full screen (explainer's "full" layout, insets included)."""
    total = ((run_log.get("durations") or {}).get("video_s")) or sum(v["seconds"] for v in run_log.get("visuals") or [])
    full = sum(v["seconds"] for v in run_log.get("visuals") or [] if v.get("layout") == "full")
    return round(min(1.0, full / total), 3) if total else 0.0

# --- launch.py lines 3148-3235 at 505fd65 ---
def render_v3(short, m, out_dir, facts, today, indexes, used=(), log=print, timing=None, render=None, checker=None,
              hud6=None):
    """One Short with engine v3 (both types). Before anything is made: every beat (plan_v3), the voice's timing, the
    lines (truth.check_short on that timing), every beat's footage clean in the index and not shown by an earlier
    Short. Then the insets are timed to their words, the full-screen clips are made, and every beat must be bright,
    full and free of game text under YouTube's title (beat_checks). After the render: every caption against its frame
    (caption_checks). A Short that fails any check is FAILED, with the checks kept for the report."""
    import explainer
    out_dir = Path(out_dir)
    prof = clip.load_profile(m["profile"]) if m.get("profile") else clip.load_profile("gta6")
    frame = tuple(prof.frame)
    videos = {i["video"]["stem"]: i["video"]["path"] for i in indexes or []}
    plan, problems = plan_v3(short, m, videos)
    if problems:
        raise RenderProblem("\n  ".join(dict.fromkeys(problems)))
    path = out_dir / "script_v3.json"
    path.write_text(json.dumps(v3_script(short, plan), indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        times = (timing or explainer.timing)(path, GTA_ROOT)
    except explainer.ScriptError as e:
        raise RenderProblem(f"explainer.py can't read the script: {e}") from None
    total = times["total_s"]
    lo, hi = TOPIC_LENGTH if m["type"] == "narrated" else ACTION_V3_LENGTH
    if not lo <= total <= hi:
        words = footage_short.make_short.spoken_words({"lines": short.get("lines") or []})
        change = round(((lo + hi) / 2 - total) * words / max(total, 1.0))
        problems.append(f"the voice comes to {total:.1f} s with {words} words; a{'n action' if m['type'] == 'action' else ' narrated'} "
                        f"Short is {lo:g}-{hi:g} s: {'add' if change > 0 else 'cut'} about {abs(change)} words")
    line_spans, beats = v3_spans(plan, times)
    pay = [n for n, l in enumerate(short.get("lines") or []) if l.get("payoff")]
    if pay and total > 0:
        at = sum(sum(x) for x in times["lines"][:pay[0]]) / total
        if not PAYOFF_V3[0] <= at <= PAYOFF_V3[1]:
            problems.append(f"the payoff (line {pay[0] + 1}) starts {at:.0%} into the Short; it belongs at "
                            f"{PAYOFF_V3[0]:.0%}-{PAYOFF_V3[1]:.0%}: move lines before or after it")
    paths = dict(videos, **{m["video"]: m["path"]})
    shown = [{"video": paths.get(v, v), "start_s": a, "end_s": b, "line": n, "what": "footage"}
             for n, v, a, b, _ in beats]
    problems += footage_short.unclean(shown, indexes)
    for n, v, a, b, _ in beats:
        if any(u == v and a < e and st < b for u, st, e in used):
            problems.append(f"line {n}: the footage of {v[-6:]} at {hms(a)}-{hms(b)} was shown by an earlier Short: "
                            "move that beat")
    more, flags, claims = truth.check_short(short, m, facts, today, line_spans, engine="v3")
    problems += more
    if problems:
        raise RenderProblem("\n  ".join(dict.fromkeys(problems)))
    if checker is None:
        raise RenderProblem("the vision model isn't running, so the B-roll and caption checks can't run: open Ollama "
                            "and render again")
    for note in place_insets(short, plan, times):
        log("  " + note)
    files, more = compose_plan(plan, out_dir, prof, frame, log)
    if more:
        raise RenderProblem("\n  ".join(dict.fromkeys(more)))
    script = v3_script(short, plan, files)
    more, rejected, beat_flags = beat_checks(plan, times, out_dir, checker, log)
    flags += beat_flags
    checks = {"rejected_shots": rejected, "caption_checks": [], "full_screen": None}
    if more:
        raise V3Failed("\n  ".join(dict.fromkeys(more)), checks)
    resolved = out_dir / "script_resolved.json"
    resolved.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    path.unlink(missing_ok=True)
    if render:
        render(resolved, out_dir)
    else:
        try:
            explainer.render(resolved, GTA_ROOT, SHORTS_DIR, run_dir=out_dir)
        except explainer.ScriptError as e:
            raise RenderProblem(f"explainer.py can't render it: {e}") from None
    run_log = json.loads((out_dir / "log.json").read_text(encoding="utf-8"))
    checks["full_screen"] = full_screen_share(run_log)
    checks["caption_checks"] = caption_checks(run_log, plan, script["lines"], checker, v3_hud(plan, m, prof, hud6),
                                              out_dir, log)
    (out_dir / "checks.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False), encoding="utf-8")
    bad = [c for c in checks["caption_checks"] if not c["ok"]]
    if bad:
        raise V3Failed("\n  ".join(f"caption \"{c['word']}\" at {c['t']:.1f} s (line {c['line']}): {c['why']}"
                                   for c in bad), checks)
    (out_dir / "claims.txt").write_text(truth.claims_text(short, m, claims, facts), encoding="utf-8")
    sound = any(e["sound"] for lp in plan for e in lp)
    used_spans = sorted({(v, a, b) for _, v, a, b, _ in beats})
    return {"length_s": round((run_log.get("durations") or {}).get("video_s", total), 2), "flags": flags,
            "line_spans": line_spans, "music": Path((run_log.get("music") or {}).get("file") or "").name or None,
            "shown": [list(x) for x in used_spans], "engine": "v3", "game_sound": sound, "checks": checks}

# --- launch.py lines 3479-3483 at 505fd65 ---
def explainer_error():
    import explainer
    return explainer.ScriptError
