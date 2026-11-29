"""Checks for the story rules (PR 26) that are still live: truth.py's story rules and launch.py's quality gate, F1's
other side and shotlist.json's experiments. Engine v2 itself (edit2.py and launch.render_story) was archived on Nov 29,
2026 with 9 of the checks that were here, and one check's v2 half: archive/tests/storytest.py, docs/archive.md.

  .venv-tts\\Scripts\\python.exe storytest.py
"""

import json
import sys
from pathlib import Path

import launch
import testkit
import truth
from launchtest import FACTS, TODAY, chase_pick, made_up_rec

CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


# --- truth.py: the story rules ---

def story_short(pick, **over):
    """A narrated story Short on the launchtest chase that keeps every story rule."""
    first, two, crash = (next(e["id"] for e in pick["evidence"] if e["kind"] == k and v in str(e["value"]))
                         for k, v in (("stars", "0 to 1"), ("stars", "1 to 2"), ("event", "crash")))
    police = next(e["id"] for e in pick["evidence"] if e["kind"] == "police" and e["from_s"] == 108.0)
    late = next(e["id"] for e in pick["evidence"] if e["kind"] == "police" and e["from_s"] >= 130)
    hook = "How fast do the cops come"
    short = {"short": 1, "moment": "M1", "type": "narrated", "hooks": [hook, "Two stars came fast", "The cops came fast"],
             "star": 0, "title": "How FAST the cops come after you in GTA", "description":
             "A police car is on me before the first star. Two stars and a crash follow in seconds.",
             "hashtags": ["#GTA6", "#GTAVI", "#Shorts"], "format": "F3",
             "format_why": "the chase shows the police, two star rises and a crash",
             "lines": [{"say": hook + "?", "claim": "ask", "evidence": [], "answered_by": 3},
                       {"say": "The first wanted star comes with a police car right behind me.", "claim": "on_screen",
                        "evidence": [first, police], "teaches": "the first star comes with the police close"},
                       {"say": "Seconds later the second star is on the HUD.", "claim": "on_screen",
                        "evidence": [two], "teaches": "how fast the second star follows",
                        "pops": [{"kind": "pip", "on": "star", "hud": "stars"}]},
                       {"say": "Then a police car crashes into a wall.", "claim": "on_screen", "evidence": [crash],
                        "teaches": "a chase can end with a police crash", "payoff": True,
                        "pops": [{"kind": "circle", "on": "crashes", "evidence": crash, "box": [900, 500, 80, 60],
                                  "at": 132.0}]},
                       {"say": "And that is how fast", "claim": "on_screen", "evidence": [late],
                        "teaches": "the loop back to the question", "loop": True}]}
    short["hooks"][0] = hook + "?"
    short.update(over)
    return short


@check
def a_story_short_that_keeps_the_rules_passes():
    """truth.check_short(): a question hook answered later, lines that each teach something (with "teaches"), one
    payoff, a hud card on a star word, a circle on the thing its line names and a loop line pass with no problem"""
    pick = chase_pick()
    problems, _, _ = truth.check_short(story_short(pick), pick, FACTS, TODAY)
    return problems == []


@check
def play_by_play_and_missing_story_parts_are_refused():
    """refused, each with a plain reason: a line that narrates what I do ("So I cut across ..."), an on_screen line
    without "teaches", a question no later line answers, no payoff, a last line without "loop" or ending in a full
    stop, a spoken "subscribe", a format the moment doesn't offer, and mission footage with no mission_ok"""
    pick = chase_pick()
    good = story_short(pick)
    bad = json.loads(json.dumps(good))
    bad["lines"][1]["say"] = "So I cut across the road with the police behind me."
    bad["lines"][3].pop("teaches")
    bad["lines"][0]["answered_by"] = None
    bad["lines"][3]["payoff"] = False
    bad["lines"][4]["say"] = "Subscribe for more."
    problems, _, _ = truth.check_short(bad, pick, FACTS, TODAY)
    text = " ".join(problems)
    offered = dict(pick, format_options=[{"format": "F2", "why": "x"}], mission=True)
    p2, _, _ = truth.check_short(good, offered, FACTS, TODAY)
    t2 = " ".join(p2)
    return ("line 2: play-by-play" in text and "line 4: \"teaches\"" in text and "line 1: a question needs" in text
            and "payoff: mark exactly one" in text and "full stop" in text and "line 5: no spoken call to action" in text
            and "format: F3 isn't one this moment offers" in t2 and "mission_ok" in t2)


@check
def overlays_must_name_what_they_show():
    """a circle on a word that doesn't name its evidence, a hud card on a line that cites no stars, and a pill that
    names nothing on screen ("KEEPS GOING") are refused; a freeze label must name its evidence; a badge is F3's
    own count, so any plain number passes and anything else is refused"""
    pick = chase_pick()
    bad = story_short(pick)
    bad["lines"][3]["pops"][0]["on"] = "wall"
    bad["lines"][3]["pops"][0]["evidence"] = next(e["id"] for e in pick["evidence"] if e["kind"] == "stars")
    bad["lines"][1]["pops"] = [{"kind": "pip", "on": "star", "hud": "stars"}, {"kind": "stat", "on": "behind",
                                                                              "text": "keeps going"}]
    bad["lines"][1]["evidence"] = [e for e in bad["lines"][1]["evidence"] if not e.startswith("E7")][:1]
    bad["break"] = {"after_line": 2, "kind": "freeze", "evidence": next(e["id"] for e in pick["evidence"]
                                                                         if e["kind"] == "event"), "label": "wow"}
    problems, _, _ = truth.check_short(bad, pick, FACTS, TODAY)
    text = " ".join(problems)
    counted = story_short(pick)
    counted["lines"][1]["pops"] = [{"kind": "badge", "on": "first", "text": "1"}]
    counted["lines"][2]["pops"] = [{"kind": "badge", "on": "second", "text": "two!"}]
    c_problems, _, _ = truth.check_short(counted, pick, FACTS, TODAY)
    return (not any("line 2" in p and "badge" in p for p in c_problems)
            and any("line 3: a badge is the count's number" in p for p in c_problems)
            and "line 4: a circle names the evidence it rings" in text and "HUD card shows the wanted stars" in text
            and "'keeps going' doesn't name anything" in text and "must name what the freeze shows" in text)


@check
def a_test_says_why_only_when_both_are_on_screen():
    """F2: a line that says why ("so the cops lost me", "by changing cars") is refused unless it cites two items in
    time order (the change, then the result); the same line with both cited passes that rule"""
    pick = chase_pick()
    first, two = (next(e["id"] for e in pick["evidence"] if e["kind"] == "stars" and v in e["value"])
                  for v in ("0 to 1", "1 to 2"))
    short = story_short(pick, format="F2")
    short["lines"][2]["say"] = "The second star came because the police saw me."
    one, _, _ = truth.check_short(short, pick, FACTS, TODAY)
    short["lines"][2]["evidence"] = [first, two]
    both, _, _ = truth.check_short(short, pick, FACTS, TODAY)
    return (any("line 3: says why" in p for p in one) and not any("line 3: says why" in p for p in both))


# --- launch.py: the gate and the formats ---

@check
def the_quality_gate_skips_a_moment_with_no_point():
    """story_gate(): the chase (star rises, police, a crash) offers F3 and an action payoff; a calm drive with
    nothing to teach is skipped with the reason; mission footage passes only with a payoff that needs no story;
    stars that rise and are then all gone offer F2 (a test with its answer on the HUD)"""
    rec = made_up_rec()
    chase = {"video": "rec_a", "start_s": 105.0, "end_s": 135.0, "span": [100.0, 160.0], "score": 5.0,
             "terms": {"action": 2.0}, "category": "chase"}
    calm = {"video": "rec_a", "start_s": 20.0, "end_s": 50.0, "span": [0.0, 100.0], "score": 1.0, "terms": {},
            "category": "driving"}
    ok1, _ = launch.story_gate(rec, chase, "gta5", True)
    formats = [f["format"] for f in chase["format_options"]]
    ok2, why2 = launch.story_gate(rec, calm, "gta5", True)
    mission = dict(calm, safety={"sheets": [{"from_s": 20.0 + 4 * k, "to_s": 24.0 + 4 * k,
                                             "answer": {"subtitles": True}} for k in range(8)]})
    ok3, why3 = launch.story_gate(rec, mission, "gta5", True)
    lost = launch.stars_lost(rec, 110.0, 175.0)
    return (ok1 and "F3" in formats and chase["point"]["action_payoff"] and not ok2 and "no clear point" in why2[0]
            and not ok3 and "mission footage" in why3[0] and lost == 160.0)


@check
@testkit.needs("gta")
def a_dry_run_stand_in_is_flagged():
    """F1's dry-run side is Rockstar's picture with a DRYRUN STAND-IN note (evidence R1). (Nov 29: the half that had
    engine v2's render refuse a stand-in outside a dry run was archived with that engine)"""
    side = launch.compare_side(launch.COMPARE_TOPICS[0], set(), "a city street at night", "gta5", True)
    if side is None:
        return False
    return (side["standin"] and side["note"].endswith("DRYRUN STAND-IN") and side["evidence"][0]["id"] == "R1"
            and Path(side["file"]).is_file())


@check
def the_launch_night_experiments_cover_every_format():
    """shotlist.json's experiments: each names a story format, what to try and what must be on screen as proof, and a
    query library.py accepts; every format has at least one; every F1 lists the GTA 5 footage the library already has;
    the topics stay as they were (nothing here is a claim about GTA 6)"""
    import library
    data = library.load_shotlist()
    exps = data.get("experiments") or []
    for e in exps:
        library.check_query(e["query"])
    return (exps and {e["format"] for e in exps} == set(truth.FORMATS)
            and all(e["format"] in truth.FORMATS and e["try"].strip() and e["proof"].strip() for e in exps)
            and all(e.get("gta5_library") for e in exps if e["format"] == "F1")
            and "claim" not in json.dumps(data["topics"]).lower())


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    import heavy                          # one heavy job at a time (launch-fixes)
    heavy.main_guard("storytest.py")
    main()
