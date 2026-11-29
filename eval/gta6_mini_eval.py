r"""GTA 6 mini-eval (Nov 29, 2026): two small measurements on data the repo already has, reproducible with one command.
SMALL, AND NOT HELD-OUT: both sets are the regression sets the code was tuned on (eval/GTA6_MINI_EVAL.md says what that
means for each number). It reads the owner's recordings and git history only; it writes nothing.

  .venv\Scripts\python.exe eval\gta6_mini_eval.py            both parts (a needs the owner's recordings in C:\AI\gta\input)
  .venv\Scripts\python.exe eval\gta6_mini_eval.py --part b   only part b: no footage needed, so it runs on any clone

(a) The GTA 6 wanted-star reader (clip.gta6_star_count, which index.py's HUD reading uses too) on the 27 real frames that
    calibtest's gta6_stars_on_real_frames_and_the_robbery_camera_icon labels by eye: 12 with the red security-camera icon
    and no star lit (truth 0), 15 with 1 or 2 real stars from 7 recordings. "before" is the same code with the Nov 28
    camera rule (red_edge) switched off, which is all that commit (0a1577f) changed in the reader; "after" is today's.
(b) payoffs.py's three sentence tests on the labelled sentences in banktest's checks: does a line say an animal attacks
    the player (attack_in), does a note see the player fly or board an aircraft (in_it), is the player on foot and going
    at an aircraft (at_aircraft). "first" is payoffs.py as PR 37 first had it (b689ab6); "now" is today's.
"""
import argparse
import ast
import copy
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(1, str(ROOT))
import clip  # noqa: E402
import fastff  # noqa: E402
import payoffs  # noqa: E402

INPUT = Path("C:/AI/gta/input")
FIRST_PAYOFFS = "b689ab6"        # PR 37: payoffs.py's first version
REVIEW_FIX = "f190c68"           # the PR 37 review's fixes, with the review's break sentences as checks
CAMERA_FIX = "0a1577f"           # Nov 28: red_edge, the security-camera rule
STAR_CHECK = "gta6_stars_on_real_frames_and_the_robbery_camera_icon"


def git_show(rev, path):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def function(src, name):
    return next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == name)


def assigned(fn, name):
    """The value of `name = ...` inside a check, evaluated with no builtins: the labelled data is read from the check
    itself, so this eval and the test can't drift apart."""
    node = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign)
                and any(getattr(t, "id", None) == name for t in n.targets))
    return eval(compile(ast.Expression(node), name, "eval"), {"__builtins__": {}}, {})


# --- (a) the star reader ---

def frame(video, t, vf):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video),
                           "-frames:v", "1", "-vf", vf, "-f", "rawvideo", "-"], capture_output=True, check=True).stdout


def part_a():
    fn = function((ROOT / "calibtest.py").read_text(encoding="utf-8"), STAR_CHECK)
    stems, want = assigned(fn, "stems"), assigned(fn, "want")
    videos = {k: INPUT / f"{v}.webm" for k, v in stems.items()}
    missing = sorted(p.name for p in videos.values() if not p.is_file())
    if missing:
        print(f"(a) not run: {len(missing)} of the {len(videos)} recordings aren't in {INPUT} ({', '.join(missing)})")
        return None
    prof = clip.load_profile("gta6")
    before = copy.copy(prof)
    before.gta6_rule = dict(prof.gta6_rule, red_edge=float("inf"))     # the camera rule off: the reader before 0a1577f
    ffprobe = shutil.which("ffprobe")
    vf = {}
    for k, video in videos.items():
        info = clip.probe(ffprobe, video)
        vf[k] = clip.hud_filter(info, clip.needs_range_fix(info["video_codec"], info["color_range"]), prof)
    rows = []
    for k, t, truth in want:
        raw = frame(videos[k], t, vf[k])
        slots, _ = clip.gta6_slot_features(raw, prof)
        edge = [round(s.get("red_edge", 0.0), 3) for s in slots]
        rows.append({"recording": k, "t": t, "truth": truth, "camera_icon": truth == 0,
                     "before": clip.gta6_star_count(raw, before), "after": clip.gta6_star_count(raw, prof),
                     "red_edge_by_slot": edge})
    return rows


def summary_a(rows):
    cam = [r for r in rows if r["camera_icon"]]
    stars = [r for r in rows if not r["camera_icon"]]
    out = {"frames": len(rows), "camera_frames": len(cam), "star_frames": len(stars),
           "recordings": len({r["recording"] for r in rows}),
           "red_edge_threshold": clip.GTA6_COUNT["red_edge"]}
    for v in ("before", "after"):
        out[v] = {"exact": sum(r[v] == r["truth"] for r in rows),
                  "camera_read_as_a_star": sum(r[v] > 0 for r in cam),
                  "star_frames_exact": sum(r[v] == r["truth"] for r in stars),
                  "too_many": sum(r[v] > r["truth"] for r in rows), "too_few": sum(r[v] < r["truth"] for r in rows)}
    fill_right = clip.GTA6_COUNT["fill_from"] == "right"
    icon = [r["red_edge_by_slot"][-1 if fill_right else 0] for r in cam]                 # the icon sits in the last slot
    lit = [e for r in stars for e in (r["red_edge_by_slot"][-r["truth"]:] if fill_right else r["red_edge_by_slot"][:r["truth"]])]
    out["red_edge_icon"] = [min(icon), max(icon)] if icon else None
    out["red_edge_lit_stars"] = [min(lit), max(lit)] if lit else None
    return out


# --- (b) the payoff sentence tests ---

def first_payoffs():
    mod = types.ModuleType("payoffs_first")
    exec(compile(git_show(FIRST_PAYOFFS, "payoffs.py"), f"payoffs.py@{FIRST_PAYOFFS}", "exec"), mod.__dict__)
    return mod


def sentence_sets():
    """(name, detector, no, yes) with the labels banktest's checks give; the attack lines that PR 37 wrote with its
    first version are kept apart from the ones its review wrote to break it."""
    now = (ROOT / "banktest.py").read_text(encoding="utf-8")
    then = git_show(FIRST_PAYOFFS, "banktest.py")
    own = function(then, "an_animal_on_screen_is_no_attack")
    own_no, own_yes = assigned(own, "no"), assigned(own, "yes")
    seen = function(now, "an_animal_on_screen_is_no_attack")
    near = function(now, "an_attack_that_only_nearly_happens_or_is_on_a_picture_is_none")
    air = function(now, "watching_an_aircraft_or_walking_near_one_is_not_taking_it")
    added_no = [x for x in assigned(seen, "no") if x not in own_no]
    added_yes = [x for x in assigned(seen, "yes") if x not in own_yes]
    return [("attack_in: lines PR 37 wrote with its first version", "attack", own_no, own_yes),
            ("attack_in: lines the PR 37 review wrote to break it", "attack", assigned(near, "no") + added_no,
             assigned(near, "yes") + added_yes),
            ("in_it: notes the review wrote (sees the player fly or board it?)", "in_it", assigned(air, "in_no"),
             assigned(air, "in_yes")),
            ("at_aircraft: on-foot lines the review wrote (going at the aircraft?)", "at_aircraft", assigned(air, "at_no"),
             assigned(air, "at_yes"))]


def detect(mod, kind, text):
    if kind == "attack":
        return bool(mod.attack_in(text)[0])
    if kind == "in_it":
        return bool(mod.in_it(text))
    return bool(mod.at_aircraft({"activity": "on_foot", "vehicle": "none", "notable": text}))


def scores(mod, kind, no, yes):
    tp = sum(detect(mod, kind, x) for x in yes)
    fp = sum(detect(mod, kind, x) for x in no)
    fn, tn = len(yes) - tp, len(no) - fp
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if yes else None,
            "wrong": [x for x in yes if not detect(mod, kind, x)] + [x for x in no if detect(mod, kind, x)]}


def part_b():
    first = first_payoffs()
    return [{"set": name, "sentences": len(no) + len(yes), "positives": len(yes), "negatives": len(no),
             "first": scores(first, kind, no, yes), "now": scores(payoffs, kind, no, yes)}
            for name, kind, no, yes in sentence_sets()]


def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


def main():
    fastff.use()
    ap = argparse.ArgumentParser(description="GTA 6 mini-eval: the star reader and the payoff sentence tests.")
    ap.add_argument("--part", choices=("a", "b", "both"), default="both")
    ap.add_argument("--json", action="store_true", help="print every row as JSON too")
    args = ap.parse_args()
    out = {}
    if args.part in ("a", "both"):
        rows = part_a()
        if rows is not None:
            s = summary_a(rows)
            out["a"] = {"summary": s, "rows": rows}
            print(f"(a) star reader: {s['frames']} frames from {s['recordings']} recordings ({s['camera_frames']} with the "
                  f"camera icon, truth 0; {s['star_frames']} with 1-2 real stars)")
            for v in ("before", "after"):
                x = s[v]
                print(f"    {v:6s}: exact {x['exact']}/{s['frames']}; camera icon read as a star {x['camera_read_as_a_star']}/"
                      f"{s['camera_frames']}; real-star frames exact {x['star_frames_exact']}/{s['star_frames']}; "
                      f"too many {x['too_many']}, too few {x['too_few']}")
            print(f"    red_edge (rule: >= {s['red_edge_threshold']} is a red disc, not a star): camera icon "
                  f"{s['red_edge_icon'][0]:.2f}-{s['red_edge_icon'][1]:.2f}, lit stars "
                  f"{s['red_edge_lit_stars'][0]:.2f}-{s['red_edge_lit_stars'][1]:.2f}")
    if args.part in ("b", "both"):
        res = part_b()
        out["b"] = res
        print(f"(b) payoff sentence tests (first = {FIRST_PAYOFFS}, now = today's payoffs.py)")
        for r in res:
            print(f"    {r['set']}: {r['sentences']} sentences ({r['positives']} yes, {r['negatives']} no)")
            for v in ("first", "now"):
                x = r[v]
                print(f"      {v:5s}: precision {pct(x['precision'])}, recall {pct(x['recall'])} "
                      f"(tp {x['tp']}, fp {x['fp']}, fn {x['fn']}, tn {x['tn']})")
            for w in r["first"]["wrong"]:
                print(f"        first version wrong on: {w!r}")
    if args.json:
        print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
