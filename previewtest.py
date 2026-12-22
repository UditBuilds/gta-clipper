"""Checks for make_short.py SCRIPT --preview FOLDER (Dec 22): a Short made to be watched before its facts are confirmed and its
seconds approved, with everything pretended kept in memory, and needs.json saying what the owner would have to confirm and approve.

Everything is made up, in temporary folders: a tiny video, a made-up index and facts, a stand-in for the render, the safety
question and Whisper (shorttest.py's).

Usage:  .venv-tts\\Scripts\\python.exe previewtest.py
"""
import contextlib
import copy
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path

import bank
import facts as facts_file
import heavy
import make_short
import shorttest
import testkit
from shorttest import FACTS, GAME, GAME_STEM, GameChecker

CHECKS = []
CUT = [("driving", 0.0, 9.0), ("cutscene", 9.0, 11.0), ("driving", 11.0, 20.0)]        # the shot, 10.0-11.6 s, runs into it
RUMOUR = "The map is twice the size."


def check(fn):
    CHECKS.append(fn)
    return fn


def script(rumour=True, approved=None, **changes):
    """shorttest's script on the owner's recording; line 3 states an unverified fact."""
    out = shorttest.short_script(**changes)
    out["lines"][0]["beats"][0] = {"beat": "full", "file": GAME, "at": "0:10.0"}
    if rumour:
        out["lines"][2]["facts"] = ["rumour"]
    if approved is not None:
        out["approved"] = approved
    return out


def preview(tmp, given=None, folder="p", **more):
    """make_short.make_short(..., preview_dir=<tmp>/review/<folder>), with the needs it wrote."""
    review = Path(tmp) / "review"
    run = shorttest.gameplay_run(tmp, script=given or script(), preview_dir=review / folder, review_root=review, measure=False, **more)
    needs = review / folder / "needs.json"
    run["needs"] = json.loads(needs.read_text(encoding="utf-8")) if needs.is_file() else None
    run["folder"] = review / folder
    run["log"] = json.loads((review / folder / "log.json").read_text(encoding="utf-8")) if (review / folder / "log.json").is_file() else None
    return run


def real(tmp, given, **more):
    return shorttest.gameplay_run(tmp, script=given, **more)


def tree(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}


@check
def a_preview_is_made_and_lists_every_fact_to_confirm_and_every_span_to_approve():
    """a script with an unverified fact, on seconds the index calls a cutscene: a real run refuses it; the preview is made, says
    nothing else stops it, and needs.json has the fact (ID, claim, reason) and the seconds (file, from, to, reason)"""
    with tempfile.TemporaryDirectory() as t:
        got = preview(Path(t) / "a", segments=CUT)
        refused = real(Path(t) / "b", script(), segments=CUT)
        blocked = real(Path(t) / "c", script(rumour=False), segments=CUT)
    needs = got["needs"] or {}
    facts, spans = needs.get("facts") or [], needs.get("approvals") or []
    ok = (got["error"] is None and got["ready"] and len(got["rendered"]) == 1
          and [(f["id"], f["claim"]) for f in facts] == [("rumour", RUMOUR)] and "unverified" in facts[0]["reason"] and facts[0]["lines"] == [3]
          and len(spans) == 1 and spans[0]["file"] == GAME and spans[0]["from_s"] <= 8.0 and spans[0]["to_s"] >= 12.1
          and "cutscene" in spans[0]["reason"] and needs.get("finished") is True
          and refused["error"] and "unverified" in refused["error"] and not blocked["ready"] and "cutscene" in blocked["why"])
    return ok, (got["error"], got["ready"], needs, got["lines"][-3:], refused["error"], blocked["why"][:200])


@check
def the_seconds_it_lists_are_enough_and_can_not_be_pasted_as_approvals():
    """needs.json's seconds, given a "why" by the owner, make the same script READY for real; as the file has them they are refused
    before anything renders (no "why": only the owner can say what they saw), and so is a "why" that says it is pretended"""
    with tempfile.TemporaryDirectory() as t:
        spans = preview(Path(t) / "a", script(rumour=False), segments=CUT)["needs"]["approvals"]
        whole = [{"file": x["file"], "from_s": x["from_s"], "to_s": x["to_s"], "why": "I watched it: her own drive"} for x in spans]
        enough = real(Path(t) / "b", script(rumour=False, approved=whole), segments=CUT)
        pasted = real(Path(t) / "c", script(rumour=False, approved=spans), segments=CUT)
        said = [real(Path(t) / f"d{n}", script(rumour=False, approved=[{**whole[0], "why": why}]), segments=CUT)
                for n, why in enumerate(("SIMULATED for a review render", "pretended: not approved by the owner"))]
    ok = (enough["ready"] and pasted["error"] and "approved" in pasted["error"] and not pasted["rendered"]
          and all(r["error"] and not r["rendered"] and "approved[1]" in r["error"] for r in said))
    return ok, (spans, enough["why"], pasted["error"], [r["error"] for r in said])


@check
def the_seconds_it_lists_leave_room_for_the_next_voice():
    """the voice comes out a little different every time, and a shot with it (Dec 22: two previews of one script listed 6:50.8 and
    6:50.9): approved as listed, a real render whose shot is 0.15 s longer than the preview's is READY"""
    label = [("driving", 0.0, 9.0), ("cutscene", 9.0, 13.0), ("driving", 13.0, 20.0)]         # it goes on after the shot
    longer = [{"line": 1, "source": f"{GAME}@0:10.0, focus 0.5", "source_start_s": 10.0, "seconds": 1.75, "start_s": 0.0},
              {"line": 1, "source": "card:19 NOV", "behind": f"rockstar/{shorttest.DEER}", "seconds": 1.85, "start_s": 1.75},
              {"line": 7, "source": f"rockstar/{shorttest.GATOR}", "behind": None, "seconds": 1.0, "start_s": 33.5}]
    with tempfile.TemporaryDirectory() as t:
        spans = preview(Path(t) / "a", script(rumour=False), segments=label)["needs"]["approvals"]
        whole = [{"file": x["file"], "from_s": x["from_s"], "to_s": x["to_s"], "why": "I watched it: her own drive"} for x in spans]
        got = real(Path(t) / "b", script(rumour=False, approved=whole), segments=label, visuals=longer)
    return got["ready"], (spans, got["error"], got["why"])


@check
def nothing_pretended_reaches_a_script_the_facts_or_the_records():
    """after a preview the script, the facts (the file, the made-up ones it was given) and the shorts folder's records are as they
    were; the preview's own script.json is the script as given, and none of its files says approved or CONFIRMED"""
    facts_before = facts_file.FACTS_FILE.read_bytes()
    given, table = script(), copy.deepcopy(FACTS)
    with tempfile.TemporaryDirectory() as t:
        used = {"shorts": [{"name": "x", "status": "posted", "spans": [["other", 0.0, 1.0]]}]}
        got = preview(t, given, segments=CUT, facts_used=table, used=used)
        source = json.loads((Path(t) / "script.json").read_text(encoding="utf-8"))
        folder = got["folder"]
        read = lambda name: (folder / name).read_text(encoding="utf-8") if (folder / name).is_file() else ""
        names = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
        own, resolved = json.loads(read("script.json") or "null"), json.loads(read("script_resolved.json") or "null")
        claims, safety_txt = read("claims.txt"), read("safety.txt")
        shorts = sorted(p.name for p in got["shorts"].iterdir())
        record = got["used"]
    ok = (got["ready"] and source == given and own == given and table == FACTS and facts_file.FACTS_FILE.read_bytes() == facts_before
          and "approved" not in own and "approved" not in resolved and "approved" not in got["log"]
          and "[rumour]  UNVERIFIED" in claims and "[rumour]  CONFIRMED" not in claims and "APPROVED BY YOU" not in claims
          and "APPROVED:" not in safety_txt and "NEEDS YOUR APPROVAL" in safety_txt
          and shorts == ["_used_footage.json"] and record == used and "NOT-POSTABLE.txt" in names)
    return ok, (got["error"], names, shorts, claims[:300], safety_txt[:300], (got["log"] or {}).keys())


@check
def a_preview_can_never_be_marked_posted():
    """bank.py posted refuses a preview's folder, --posted-anyway too, also when its NOT-POSTABLE.txt and NOT READY.txt are gone and
    it was copied among the finished Shorts; its log.json says ready: false though nothing else stopped it"""
    import shutil
    with tempfile.TemporaryDirectory() as t:
        got = preview(t, segments=CUT)
        copied = got["shorts"] / "2026-12-22-a-short"
        if got["folder"].is_dir():
            shutil.copytree(got["folder"], copied)
        for name in ("NOT-POSTABLE.txt", "NOT READY.txt"):
            (copied / name).unlink(missing_ok=True)
        said, before = [], tree(got["shorts"])
        (Path(t) / "posted_topics.json").write_text(json.dumps({"topics": []}), encoding="utf-8")
        for folder in (got["folder"], copied):
            for anyway in (False, True):
                try:
                    bank.mark_posted(str(folder), name="a", kind="info", shorts_dir=got["shorts"], bank_dir=Path(t) / "bank",
                                     posted_file=Path(t) / "posted_topics.json", root=Path(t) / "gta", anyway=anyway, log=lambda *a: None)
                    said.append("POSTED")
                except bank.BankError as e:
                    said.append(str(e))
        same = tree(got["shorts"]) == before and json.loads((Path(t) / "posted_topics.json").read_text()) == {"topics": []}
    log = got["log"] or {}
    ok = (got["ready"] and log.get("ready") is False and "PREVIEW" in " ".join(log.get("not_ready") or []) and same
          and all("review render" in s or "preview" in s.lower() for s in said) and "preview" in said[-1].lower())
    return ok, (got["ready"], log.get("ready"), log.get("not_ready"), said)


@check
def a_preview_writes_only_in_its_own_folder_inside_review():
    """a folder outside review, review itself, and a folder there that holds something else (a Short's files with no
    NOT-POSTABLE.txt) are refused before anything is written; an earlier preview's folder is used again"""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        review = t / "review"
        foreign = review / "mine"
        foreign.mkdir(parents=True)
        (foreign / "short.mp4").write_bytes(b"the owner's")
        args = dict(review_root=review, measure=False, segments=CUT)
        got = {name: shorttest.gameplay_run(t / name, script=script(), preview_dir=folder, **args)
               for name, folder in (("out", t / "elsewhere"), ("shorts", t / "shorts" / "shorts" / "x"), ("top", review), ("mine", foreign))}
        nothing = (not (t / "elsewhere").exists() and not (t / "shorts" / "shorts" / "x").exists()
                   and [p.name for p in review.rglob("*")] == ["mine", "short.mp4"] and (foreign / "short.mp4").read_bytes() == b"the owner's")
        twice = [shorttest.gameplay_run(t / "again", script=script(), preview_dir=review / "p", **args) for _ in range(2)]
    ok = (all(r["error"] and not r["rendered"] for r in got.values()) and nothing and all(r["ready"] for r in twice))
    return ok, ({k: r["error"] for k, r in got.items()}, nothing, [r["error"] for r in twice])


@check
def what_no_approval_lets_through_still_stops_a_preview():
    """a menu, a loading screen, posted footage, a child near harm on the bank's list, a black screen the safety question saw: the
    preview is NOT READY for it, as a real render, and needs.json doesn't offer it"""
    posted = {"shorts": [{"name": "x", "status": "posted", "spans": [[GAME_STEM, 9.0, 12.0]]}]}
    never = [{"id": "m1", "video": GAME_STEM, "start_s": 9.0, "end_s": 12.0, "why": ["a child near harm"]}]
    cases = {"menu": dict(segments=[("driving", 0.0, 9.0), ("menu_map", 9.0, 11.0), ("driving", 11.0, 20.0)]),
             "loading": dict(segments=[("driving", 0.0, 9.0), ("loading", 9.0, 11.0), ("driving", 11.0, 20.0)]),
             "posted": dict(used=posted), "never": dict(never=never), "black": dict(checker=GameChecker({10.0: {"loading_or_black": True}})),
             "no answer": dict(checker=GameChecker({10.0: {"menu_or_map": True, "note": "The pause menu is open."}}))}
    with tempfile.TemporaryDirectory() as t:
        got = {k: preview(Path(t) / str(n), script(rumour=False), **v) for n, (k, v) in enumerate(cases.items())}
    ok = all(r["error"] is None and not r["ready"] and r["needs"]["approvals"] == [] and r["needs"]["stops"] for r in got.values())
    return ok, {k: (r["error"], r["ready"], r["needs"]) for k, r in got.items()}


@check
def what_the_safety_question_and_the_banks_list_say_is_listed_too():
    """footage the index calls clean: the safety question's phone, the bank's saved "cutscene" answer, and a full-screen map (with
    "map": true) are each a span to approve; given a why, those spans make the real render READY; an approval the script already
    has is not listed again"""
    a_map = {"menu_or_map": True, "note": "The full-screen map of the city is open."}
    never = [{"id": "m1", "video": GAME_STEM, "start_s": 9.0, "end_s": 12.0, "why": ["cutscene"]}]
    phone = {10.0: {"phone_screen": True}}
    cases = {"phone": dict(checker=lambda: GameChecker(phone)), "never": dict(never=never), "map": dict(checker=lambda: GameChecker({10.0: a_map}))}
    made = {}
    with tempfile.TemporaryDirectory() as t:
        for n, (k, v) in enumerate(cases.items()):
            fresh = lambda v=v: {a: (b() if callable(b) else b) for a, b in v.items()}
            one = preview(Path(t) / f"{n}", script(rumour=False), **fresh())
            spans = (one["needs"] or {}).get("approvals") or []
            mine = [{**{a: b for a, b in x.items() if a in ("file", "from_s", "to_s", "map")}, "why": "I watched it"} for x in spans]
            two = real(Path(t) / f"{n}r", script(rumour=False, approved=mine or None), **fresh())
            three = preview(Path(t) / f"{n}p", script(rumour=False, approved=mine or None), **fresh())
            made[k] = (one["ready"], spans, two["error"], two["ready"], (three["needs"] or {}).get("approvals"))
    ok = (all(o and len(s) == 1 and r and again == [] for o, s, _, r, again in made.values())
          and made["map"][1][0].get("map") is True and "map" not in made["phone"][1][0] and "phone" in made["phone"][1][0]["reason"]
          and "cutscene" in made["never"][1][0]["reason"])
    return ok, made


@check
def a_fact_that_is_out_of_date_is_listed_with_its_last_check():
    """a confirmed fact that changes from day to day, last checked over 3 days ago, stops a real render; a preview goes on and lists
    it to check again, and claims.txt keeps the real date"""
    with tempfile.TemporaryDirectory() as t:
        got = preview(t, script(rumour=False), today="2026-11-20")
        claims = (got["folder"] / "claims.txt").read_text(encoding="utf-8") if got["folder"].is_dir() else ""
    facts = {f["id"]: f for f in (got["needs"] or {}).get("facts") or []}
    ok = (got["ready"] and set(facts) == {"date", "size"} and "2026-11-11" in facts["date"]["reason"] and "checked: 2026-11-11" in claims
          and "checked: 2026-11-20" not in claims)
    return ok, (got["error"], facts, claims[:300])


@check
def a_preview_that_stops_half_way_never_looks_finished():
    """a render that breaks leaves NOT-POSTABLE.txt and a needs.json that says it isn't finished, not an earlier preview's"""
    def breaks(resolved_path, out):
        raise make_short.ShortError("the encoder broke")
    with tempfile.TemporaryDirectory() as t:
        first = preview(t, segments=CUT)
        again = preview(t, segments=CUT, render=breaks)
        there = (again["folder"] / "NOT-POSTABLE.txt").is_file()
    ok = (first["needs"]["finished"] is True and "encoder broke" in str(again["error"]) and there
          and again["needs"]["finished"] is False and again["log"]["ready"] is False)
    return ok, (first["needs"], again["error"], there, again["needs"])


@check
def the_command_line_takes_preview_and_check_preview():
    """--preview FOLDER is passed on; with --review or --compare it is refused; --check --preview renders and writes nothing, prints
    the needs, and waits for no other job"""
    class Screen(io.StringIO):
        def reconfigure(self, **kw):
            pass
    calls, real_run = [], make_short.make_short

    def fake(*args, **kw):
        calls.append((args, kw))
        return None, True

    def run(*argv):
        old, err = sys.argv, Screen()
        sys.argv = ["make_short.py", *argv]
        make_short.make_short = fake
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(Screen()):
                make_short.main()
        except SystemExit as e:
            return e.code, err.getvalue()
        finally:
            sys.argv, make_short.make_short = old, real_run
    plain, both = run("s.json", "--preview", "f"), run("s.json", "--preview", "f", "--review", "g")
    passed = calls[0][1].get("preview_dir") if calls else None
    with tempfile.TemporaryDirectory() as t:
        dry = preview(t, segments=CUT, check_only=True)
        written = dry["folder"].exists()
    text = "\n".join(dry["lines"])
    ok = (plain[0] == 0 and passed == "f" and len(calls) == 1 and both[0] == 2 and make_short.only_checks(["s.json", "--check", "--preview", "f"])
          and not make_short.only_checks(["s.json", "--preview", "f"]) and dry["error"] is None and not dry["rendered"] and not written
          and "rumour" in text and RUMOUR in text)
    return ok, (plain, both, passed, dry["error"], text[-400:])


# --- Repeats (repeats.py): only ever a warning ---

def others(tmp, topics=(), **scripts):
    """A made-up examples folder and posted_topics.json, as make_short's repeats_from."""
    folder = Path(tmp) / "examples" / "series"
    folder.mkdir(parents=True, exist_ok=True)
    for name, given in scripts.items():
        (folder / f"{name}.json").write_text(given if isinstance(given, str) else json.dumps(given), encoding="utf-8")
    posted = Path(tmp) / "posted_topics.json"
    posted.write_text(json.dumps({"topics": list(topics)}), encoding="utf-8")
    return {"examples": folder.parent, "posted": posted}


def other(title, at, file=GAME, seconds=2.0, say="Something else is said here."):
    return {"title": title, "lines": [{"say": say, "facts": [], "beats": [{"beat": "full", "file": file, "at": at, "seconds": seconds}]}]}


def told(run):
    return [x for x in run["lines"] if "REPEATS" in x]


@check
def the_same_seconds_or_the_same_idea_is_a_warning_and_never_a_stop():
    """a script whose shot is in another example (under the recording's name, and under a saved clip's of the same minutes), in a
    rendered Short's footage, whose title is about the same thing as an example's, or whose words fit a posted topic: one warning
    each, with the file and the seconds or the words; the Short is READY all the same, and a preview's needs.json has them too"""
    import subprocess
    clip = "marked/Grand Theft Auto VI_20261101115955.mp4"                  # 10 s that end 5 s before the recording does
    topic = {"name": "the old one", "posted": "2026-12-01", "rules": [{"all_words": ["launches", "november"]}]}
    used = {"shorts": [{"name": "an older one", "status": "rendered", "spans": [[GAME_STEM, 11.0, 14.0]]}]}
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "gta" / "marked").mkdir(parents=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x36:d=10:r=5", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", str(Path(t) / "gta" / clip)], check=True)
        given = script(rumour=False)
        near = others(t, [topic], same=other("Nothing like it", "0:09.0"), cut=other("Nor this", "0:05.5", file=clip),
                      idea=other(given["title"] + " Again", "0:01.0", file="input/x.mp4"), far=other("Quite another", "0:16.0"))
        got = real(t, given, used=used, repeats_from=near)
        pre = preview(t, given, used=used, repeats_from=near)
    said = told(got)
    has = lambda *words: sum(all(w in x for w in words) for x in said) == 1
    ok = (got["ready"] and len(said) == 5 and has("series/same.json", "0:10.0") and has("series/cut.json", "same seconds") and has("series/idea.json", "titles")
          and has("the old one", "launches, november") and has("an older one", "rendered") and len(pre["needs"].get("repeats") or []) == 5)
    return ok, (got["error"], got["why"], said, pre["needs"])


@check
def a_script_does_not_repeat_itself_or_what_only_looks_alike():
    """the script's own file and a copy of it, its own renders of today and of an earlier day, shots side by side, the series' title formula ("Things I TESTED
    ... Part 3"), a posted topic of one word said once in passing, and a topic whose rule is about a moment's labels: no warning; a
    file in examples that isn't a script is passed over"""
    given = script(rumour=False, title="Things I TESTED in GTA 6 With My Car")
    topics = [{"name": "stand somewhere", "rules": [{"all_words": ["regions"]}]}, {"name": "x", "rules": [{"topic": ["wanted-system"], "words": ["launches"]}]}]
    own = {"shorts": [{"name": f"2026-11-{day}-things-i-tested-in-gta-6-with-my-car", "status": "rendered",
                       "spans": [[GAME_STEM, 9.0, 14.0]]} for day in ("11", "09")]}
    with tempfile.TemporaryDirectory() as t:
        got = real(t, given, used=own, repeats_from=others(t, topics, copy=given, part3=other("Things I TESTED in GTA 6 Part 3", "0:18.0"),
                                                             beside=other("Another", "0:11.8"), broken="{not json", a_list="[1, 2]"))
    return got["ready"] and told(got) == [], (got["error"], got["why"], told(got))


def main():
    heavy.main_guard("previewtest.py")    # one heavy job at a time: it makes tiny videos with ffmpeg
    sys.exit(0 if testkit.run(CHECKS) else 1)


if __name__ == "__main__":
    main()
