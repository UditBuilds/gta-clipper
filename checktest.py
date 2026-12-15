"""Checks for make_short.py --check (Dec 15): it runs nothing heavy and waits for no other job, and it says without a render
what would be NOT READY: posted, rejected or never-shown footage, index labels nobody approved, a Short too long or short.

The example script is a real one (examples/2026-12-11-stand-in-road.json, posted Dec 11) on a made-up recording of its name
in a temporary folder. No Ollama, no Kokoro, no Whisper, nothing under C:\\AI\\gta.

Usage:  .venv-tts\\Scripts\\python.exe checktest.py
"""
import contextlib
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import explainer
import facts as facts_file
import heavy
import index
import make_short
import safety
import shorttest
import speech
import testkit
import vlm

CHECKS = []
HERE = Path(make_short.__file__).resolve().parent
EXAMPLE = HERE / "examples" / "2026-12-11-stand-in-road.json"
REC = "Grand Theft Auto VI_20261211161242"          # the recording the example names
TODAY = "2026-12-15"


def check(fn):
    CHECKS.append(fn)
    return fn


class Heavy(Exception):
    """Something heavy was started."""


@contextlib.contextmanager
def no_heavy(seen):
    """Anything heavy raises while this is on: ffmpeg but for "-version" and a run that only reads made-up input and writes
    no file (explainer.measure, which measures a label's letters), Ollama (any HTTP call), Kokoro, Whisper, the safety
    question, and taking heavy.py's lock. seen gets the name of every program that was started."""
    real = subprocess.Popen

    class Popen(real):
        def __init__(self, args, *a, **k):
            words = [str(x) for x in args] if isinstance(args, (list, tuple)) else str(args).split()
            name = Path(words[0]).stem.lower()
            seen.append(name)
            made_up = all(words[i - 2:i] == ["-f", "lavfi"] for i, w in enumerate(words) if w == "-i")
            if name != "ffprobe" and not (name == "ffmpeg" and ("-version" in words or made_up and words[-3:]
                                                                == ["-f", "null", "-"])):
                raise Heavy(f"it started {' '.join(words)[:200]}")
            super().__init__(args, *a, **k)

    def stop(what):
        def run(*a, **k):
            raise Heavy(f"it used {what}")
        return run
    swaps = [(subprocess, "Popen", Popen), (urllib.request, "urlopen", stop("the network (Ollama)")),
             (vlm, "http_json", stop("Ollama")), (index, "ask_model", stop("the vision model")),
             (safety, "Checker", stop("the safety question")), (explainer, "load_kokoro", stop("the Kokoro voice")),
             (speech, "load", stop("Whisper")), (speech, "words", stop("Whisper")), (speech, "audio", stop("Whisper's sound")),
             (heavy, "acquire", stop("heavy.py's lock"))]
    old = [(m, n, getattr(m, n)) for m, n, _ in swaps]
    try:
        for m, n, new in swaps:
            setattr(m, n, new)
        yield seen
    finally:
        for m, n, was in old:
            setattr(m, n, was)


def world(tmp, used=None, never=(), segments=(("on_foot", 0.0, 75.0),), name=REC):
    """A made-up C:\\AI\\gta: the example's recording (75 s, tiny), its index, the locks and the bank."""
    root = Path(tmp) / "gta"
    for folder in ("input", "marked", "shorts", "bank", "music"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    video = root / "input" / f"{REC}.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=192x108:r=10:d=75", "-c:v", "libvpx-vp9",
                    "-deadline", "realtime", "-cpu-used", "8", str(video)], check=True)
    lib = root / "library" / REC
    lib.mkdir(parents=True)
    (lib / "index.json").write_text(json.dumps({
        "video": {"stem": REC, "path": str(video), "duration_s": 75.0}, "profile": {"name": "gta6_bigmap", "game": "GTA 6"},
        "every": 6.0, "sheets": [], "segments": [{"start_s": a, "end_s": b, "activity": k, "never_use": k in index.NEVER_USE}
                                                 for k, a, b in segments]}), encoding="utf-8")
    (root / "shorts" / "_used_footage.json").write_text(json.dumps(used or {"shorts": []}), encoding="utf-8")
    (root / "bank" / "content_bank.json").write_text(json.dumps({"moments": [], "never_used": list(never)}), encoding="utf-8")
    return root


def example(**changes):
    return {**json.loads(EXAMPLE.read_text(encoding="utf-8")), **changes}


def run_check(root, script=None, **more):
    """make_short.py's --check on a script (default: the example as it is) in a made-up C:\\AI\\gta, with everything heavy
    raising: {"ready", "error", "text", "last", "seen"}."""
    path = EXAMPLE
    if script is not None:
        path = root.parent / "script.json"
        path.write_text(json.dumps(script), encoding="utf-8")
    lines, seen = [], []
    with no_heavy(seen):
        try:
            out, ready = make_short.make_short(path, check_only=True, shorts_dir=root / "shorts", root=root, today=TODAY,
                                               tags={}, log=lines.append, library_dir=root / "library",
                                               bank_file=root / "bank" / "content_bank.json", **more)
            error = None if out is None else f"it gave a folder: {out}"
        except make_short.ShortError as e:
            ready, error = False, str(e)
    return {"ready": ready, "error": error, "text": "\n".join(lines), "last": lines[-1] if lines else "", "seen": seen}


def snapshot(root):
    return {str(p): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
            for p in sorted(Path(root).rglob("*"))}


def lock(a, b, video=REC, **fields):
    return {"shorts": [{"name": "an-older-short", "spans": [[video, a, b]], "status": "posted", **fields}]}


@check
def check_runs_nothing_heavy_and_writes_nothing():
    """--check on a real example script with ffmpeg encodes, Ollama, Kokoro, Whisper, the safety question and heavy.py's lock
    all set to raise: it passes (CHECK OK), having started ffprobe and nothing else but ffmpeg measuring letters; no file
    is written or changed. The same traps do stop a render of it, so they work"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        before = snapshot(tmp)
        got = run_check(root)
        same = snapshot(tmp) == before
        trapped = None
        try:
            with no_heavy([]):
                make_short.make_short(EXAMPLE, shorts_dir=root / "shorts", root=root, today=TODAY, tags={}, log=lambda *a: None,
                                      library_dir=root / "library", bank_file=root / "bank" / "content_bank.json")
        except Heavy as e:
            trapped = str(e)
    return (got["ready"] is True and got["error"] is None and got["last"].startswith("CHECK OK") and same
            and "ffprobe" in got["seen"] and set(got["seen"]) <= {"ffprobe", "ffmpeg"} and bool(trapped)), (
        got["last"], got["error"], same, sorted(set(got["seen"])), trapped)


@check
def check_does_not_wait_for_a_heavy_job_and_a_render_still_does():
    """while another process holds heavy.py's lock: make_short.py --check runs to its own end (here: a script that isn't
    there, exit 2), and so does meme_short.py check (a spec that isn't there); make_short.py without --check, with
    --review or with --compare stops at the lock (exit 3) before anything else, as before"""
    with tempfile.TemporaryDirectory() as tmp:
        lock_file = Path(tmp) / "lock.json"
        lock_file.write_text(json.dumps({"pid": os.getpid(), "what": "bank.py build", "token": "someone else's",
                                         "started": "now"}), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != heavy.ENV}
        env.update(GTA_HEAVY_LOCK=str(lock_file), PYTHONIOENCODING="utf-8")

        def run(*args):
            done = subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", env=env, cwd=HERE)
            return done.returncode, done.stderr
        gone = str(Path(tmp) / "no-script.json")
        got = {"check": run("make_short.py", gone, "--check"), "meme": run("meme_short.py", "check", gone),
               "render": run("make_short.py", gone), "review": run("make_short.py", gone, "--review", tmp),
               "compare": run("make_short.py", "--compare", tmp, tmp, "--check")}
        held = json.loads(lock_file.read_text(encoding="utf-8"))["what"] == "bank.py build"
    return (held and got["check"][0] == 2 and "can't read the script" in got["check"][1] and got["meme"][0] == 2
            and "can't be read" in got["meme"][1]
            and all(got[k][0] == 3 and "another heavy job is running: bank.py build" in got[k][1]
                    for k in ("render", "review", "compare"))), {k: (c, e[-160:]) for k, (c, e) in got.items()}


@check
def a_locked_shot_fails_the_check():
    """a shot (the example's 46.7-48.1 s) on posted footage, on a span the owner rejected, on a moment the bank never shows,
    or on seconds posted under the name of a saved clip of the same gameplay: --check ends NOT READY and names the line
    and why; a Short that was only rendered locks nothing, nor does this Short's own entry when it is made again"""
    clip = "Grand Theft Auto VI_20261211161220"                 # ended 22 s before the recording did: its 33-53 s
    cases = {"posted": dict(used=lock(47.0, 47.5)), "rejected": dict(used={"shorts": [], "rejected": [
                 {"id": "x", "spans": [[REC, 48.0, 49.0]]}]}),
             "never": dict(never=[{"id": "m1", "video": REC, "start_s": 47.0, "end_s": 49.0, "why": ["a body with blood"]}]),
             "by time": dict(used=lock(14.0, 14.5, clip)), "rendered": dict(used=lock(47.0, 47.5, status="rendered")),
             "itself": dict(used={"shorts": [{"name": f"{TODAY}-{make_short.slug_of(example()['title'])}", "status": "posted",
                                              "spans": [[REC, 47.0, 47.5]]}]})}
    got = {}
    for name, how in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            root = world(tmp, **how)
            if name == "by time":
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:r=5:d=20", "-c:v",
                                "libx264", str(root / "marked" / f"{clip}.mp4")], check=True)
            got[name] = run_check(root)
    bad = ("posted", "rejected", "never", "by time")
    return (all(got[k]["ready"] is False and got[k]["last"].startswith("NOT READY (--check, nothing rendered): line 4: ")
                and got[k]["last"].count("line ") == 1 for k in bad)
            and all("posted or rejected footage" in got[k]["last"] for k in ("posted", "rejected", "by time"))
            and "the bank never shows m1: a body with blood" in got["never"]["last"]
            and all(got[k]["ready"] is True for k in ("rendered", "itself"))), {k: g["last"] or g["error"] for k, g in got.items()}


@check
def an_unapproved_cutscene_shot_fails_the_check():
    """the index calls the example's 46-49 s a cutscene (or the phone): --check is NOT READY; with those seconds in the
    script's "approved" list it passes and prints the FLAG; a menu there fails with the approval too"""
    approved = [{"file": f"input/{REC}.webm", "from_s": 45, "to_s": 50, "why": "he only shouts at me"}]
    labelled = lambda what: (("on_foot", 0.0, 46.0), (what, 46.0, 49.0), ("on_foot", 49.0, 75.0))
    got = {}
    for name, what, ok in (("cutscene", "cutscene", None), ("phone", "phone", None), ("approved", "cutscene", approved),
                           ("menu", "menu_map", approved)):
        with tempfile.TemporaryDirectory() as tmp:
            got[name] = run_check(world(tmp, segments=labelled(what)), example(**({"approved": ok} if ok else {})))
    return (all(got[k]["ready"] is False and "line 4: " in got[k]["last"] and "is not clean footage in the index" in
                got[k]["last"] for k in ("cutscene", "phone", "menu"))
            and "your approval lets only the cutscene and phone labels through" in got["menu"]["last"]
            and got["approved"]["ready"] is True and "FLAG: APPROVED: line 4" in got["approved"]["text"]
            and "he only shouts at me" in got["approved"]["text"]), {k: g["last"] or g["error"] for k, g in got.items()}


@check
def a_script_too_long_or_too_short_fails_the_check():
    """the length is the words at the measured rate of the voice's speed: the example (69 words, speed 1) is about 19 s and
    passes; 190 words at speed 0.7 (over 60 s even at the fastest rate) and the 69 words at speed 1.3 (under 18 s even at
    the slowest) fail with the seconds and the limits; 190 words at speed 1 may run over, so it only warns"""
    base = example()
    more = [dict(base["lines"][4], say="These plain words only fill the time for this count.") for _ in range(12)]
    long = base["lines"] + [dict(x, say=x["say"] + " Again.") for x in more[:11]]          # 69 + 11 * 11 = 190 words
    got = {}
    for name, fields in (("example", {}), ("slow", dict(lines=long, speed=0.7)), ("fast", dict(speed=1.3)),
                         ("near", dict(lines=long))):
        with tempfile.TemporaryDirectory() as tmp:
            got[name] = run_check(world(tmp), example(**fields))
    last = {k: g["last"] or g["error"] for k, g in got.items()}
    return (got["example"]["ready"] is True and "Length, estimated: about 19 s (18-24 s; 69 spoken words at speed 1, measured"
            in got["example"]["text"]
            and got["slow"]["ready"] is False and "the Short is too long by its word count" in last["slow"]
            and "190 spoken words" in last["slow"] and "the limits are 18-60 s" in last["slow"]
            and "scaled from speed 1, not measured" in last["slow"]
            and got["fast"]["ready"] is False and "the Short is too short by its word count" in last["fast"]
            and got["near"]["ready"] is True and "WARNING: the Short may be too long" in got["near"]["text"]), last


@check
def the_word_rates_never_fail_a_finished_short():
    """the length check passes every info Short that was finished and READY (its words, speed and real length, from their
    log.json), and its range holds the real length of each; a rate at a speed no Short has is the nearest one's, scaled"""
    done = [(144, 1.0, 37.67), (130, 1.0, 35.07), (69, 1.0, 18.67), (113, 1.0, 35.13), (68, 1.0, 23.23), (105, 1.1, 34.73),
            (105, 1.1, 38.6), (115, 1.2, 30.27), (104, 1.2, 25.3), (102, 1.2, 27.37), (76, 1.2, 19.03)]
    limits = (explainer.MIN_TOTAL_S, explainer.MAX_TOTAL_S)
    failed = [x for x in done if make_short.length_check(x[0], x[1], limits)[0]]
    outside = [(n, v, s) for n, v, s in done
               if not n / make_short.word_rate(v)[2] - 0.2 <= s <= n / make_short.word_rate(v)[0] + 0.2]
    slow, usual, fast, near = make_short.word_rate(1.5)
    return (not failed and not outside and near == 1.2 and abs(usual - 3.9 * 1.5 / 1.2) < 1e-9 and slow < usual < fast
            and all(a <= b <= c for a, b, c in make_short.WORD_RATES.values())), (failed, outside)


@check
def the_estimated_shots_are_the_ones_the_posted_short_showed():
    """the example's shots estimated without the voice against what the posted Short really showed (its log.json of Dec 11):
    the same 11 shots, each from the same second of the recording, each end within 0.3 s; one with "seconds" exact"""
    real = [(16.0, 17.8), (17.9, 19.7), (19.7, 21.267), (21.6, 23.667), (28.3, 30.4), (33.4, 35.5), (35.9, 38.167),
            (40.1, 41.1), (46.7, 48.1), (51.4, 52.433), (52.62, 54.153)]
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        resolved = make_short.check_script(example(), facts_file.load_facts(), {}, today=TODAY, root=root)["resolved"]
        visuals = make_short.planned_log(resolved, root, make_short.word_rate(1.0)[1])["visuals"]
    got = [(v["source_start_s"], round(v["source_start_s"] + v["seconds"], 3)) for v in visuals]
    fixed = [not v["estimated"] for v in visuals]
    return (len(got) == len(real) and all(abs(a - x) < 1e-6 and abs(b - y) <= (0.02 if f else 0.3)
                                          for (a, b), (x, y), f in zip(got, real, fixed))
            and fixed == [True, True, False, False, True, True, False, True, True, False, False]), (got, fixed)


@check
def a_lock_near_an_estimated_end_is_a_warning():
    """line 2's only shot is estimated to run from 21.6 to about 23.5 s, and may stop up to 1.0 s sooner or 0.8 s later:
    posted footage from 23.2 s or 23.9 s doesn't fail the check, as the shot may not get there, but is warned about; from
    22.1 s it fails; from 26 s it is neither"""
    got = {}
    for at in (22.1, 23.2, 23.9, 26.0):
        with tempfile.TemporaryDirectory() as tmp:
            got[at] = run_check(world(tmp, used=lock(at, at + 1.0)))
    warned = {at: [x for x in g["text"].splitlines() if "WARNING: near where a shot is estimated to stop" in x]
              for at, g in got.items()}
    return ([g["ready"] for g in got.values()] == [False, True, True, True]
            and [len(w) for w in warned.values()] == [0, 1, 1, 0] and "line 2: " in got[22.1]["last"]
            and all("line 2: " in warned[at][0] and "posted or rejected" in warned[at][0] for at in (23.2, 23.9))), (
        {at: g["last"] for at, g in got.items()}, warned)


@check
def a_check_that_can_not_run_is_never_a_pass():
    """under a Python without explainer.py's needs (.venv has no numpy), the length and the footage can't be planned: --check
    is NOT READY and says to run it with .venv-tts, never CHECK OK"""
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp)
        old = sys.modules["explainer"]
        try:
            sys.modules["explainer"] = None          # an import of it raises ImportError
            lines = []
            _, ready = make_short.make_short(EXAMPLE, check_only=True, shorts_dir=root / "shorts", root=root, today=TODAY,
                                             tags={}, log=lines.append, library_dir=root / "library",
                                             bank_file=root / "bank" / "content_bank.json")
        finally:
            sys.modules["explainer"] = old
    return ready is False and lines[-1].startswith("NOT READY (--check") and ".venv-tts" in lines[-1], lines[-2:]


@check
def check_and_render_ask_the_same_rules():
    """gameplay_checks on one log, light (--check) and whole (a render): the index, lock and never-shown reasons are word for
    word the same; light asks no safety question and no Whisper, and the whole one still asks both"""
    visuals = [{"line": 1, "source": f"input/{REC}.webm@0:10.0", "start_s": 0.0, "seconds": 2.0, "source_start_s": 10.0},
               {"line": 2, "source": f"input/{REC}.webm@0:30.0", "start_s": 2.0, "seconds": 2.0, "source_start_s": 30.0},
               {"line": 3, "source": f"input/{REC}.webm@0:50.0", "start_s": 4.0, "seconds": 2.0, "source_start_s": 50.0}]
    asked = []

    class Checker(shorttest.GameChecker):
        def look(self, path, a, b, every, work):
            asked.append((a, b))
            return super().look(path, a, b, every, work)
    with tempfile.TemporaryDirectory() as tmp:
        root = world(tmp, used=lock(11.0, 12.0), never=[{"id": "m1", "video": REC, "start_s": 31.0, "end_s": 32.0, "why": ["x"]}],
                     segments=(("on_foot", 0.0, 49.0), ("cutscene", 49.0, 75.0)))
        run = lambda **more: make_short.gameplay_checks(
            {"visuals": copy.deepcopy(visuals)}, [f"input/{REC}.webm"], Path(tmp) / "short.mp4", root, root / "shorts", "me",
            library_dir=root / "library", bank_file=root / "bank" / "content_bank.json", log=lambda *a: None, **more)
        light = run(light=True)
        quiet = not asked
        whole = run(checker=lambda game: Checker(), hear=lambda p: asked.append("hear") or {"early": [], "later": []})
    return (len(light[0]) == 3 and light[0] == whole[0] and quiet and "hear" in asked and len(asked) > 3 and light[2] == []
            and len(whole[2]) == 3), (light, whole[0], asked)


def main():
    heavy.main_guard("checktest.py")      # one heavy job at a time: it makes tiny videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
