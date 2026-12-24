"""How good is watch.py's frame check? Measured on Dec 22's hand-made run (docs/watch.md): 48 notes that belong to their clips, 20 notes
paired with a wrong clip, and the one note of that day that really was wrong (008-wrong-note.md).

    .\\.venv\\Scripts\\python.exe watch_proof.py pairs     choose the 20 wrong pairs, by a fixed seed; done once, before any run
    .\\.venv\\Scripts\\python.exe watch_proof.py run       ask the local model (about 10 minutes); a stopped run goes on

The rules of the test: the prompts, the rule and the pairs are committed before the run; it is run once for a version of the check; and
its numbers are written down as they come out (prompts/watch_check_proof.json), good or bad. watch.py reads them and says "not
reliable yet" on its page when they miss the owner's bar, or when a prompt or the rule was changed since.
It only reads Dec 22's folder; its own answers go to C:\\AI\\gta\\review\\2026-12-23\\watch\\proof. Standard library only.
"""
import hashlib
import json
import random
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import fastff
import heavy
import index
import saved_clips
import watch

DAY = watch.ROOT / "review" / "2026-12-22" / "factory"
OUT = watch.ROOT / "review" / "2026-12-23" / "watch" / "proof"
PAIRS = watch.HERE / "prompts" / "watch_check_pairs.json"
SEED, WRONG = 20261223, 20
AT_ONCE = 6                              # notes for each time heavy.py's lock is held, so another job gets its turn


def load():
    """{"001": (note text, clip path, its length)}"""
    clips = {r["clip"]: DAY / "clips" / f"{r['clip']}.mp4" for r in index.read_json(DAY / "clips" / "clips.json")}
    return {c: ((DAY / "notes" / f"{c}.md").read_text(encoding="utf-8"), p, saved_clips.duration_of(p)) for c, p in sorted(clips.items())}


def choose_pairs(day, seed=SEED, count=WRONG):
    """[[note, clip], ...]: every note and every clip at most once, never its own, and the note's payoff second is inside the wrong
    clip, so that the length alone never gives it away. Nothing else is looked at: some pairs show much the same place."""
    rng, notes, out, used = random.Random(seed), sorted(day), [], set()
    rng.shuffle(notes)
    for n in notes:
        second = watch.read_note(day[n][0])["payoff_s"]
        fit = [c for c in sorted(day) if c != n and c not in used and second + 2 <= day[c][2]]
        if fit and len(out) < count:
            clip = rng.choice(fit)
            used.add(clip)
            out.append([n, clip])
    return out


def cached(ask, folder):
    """ask, with every answer kept in folder: a stopped run goes on, and one note's claim is asked for once."""
    folder.mkdir(parents=True, exist_ok=True)

    def one(name, fill, properties, jpeg=None):
        what = [name, watch.vlm.load_prompt(name)[1], fill, list(properties), hashlib.sha256(Path(jpeg).read_bytes()).hexdigest() if jpeg else None]
        path = folder / (hashlib.sha256(json.dumps(what).encode()).hexdigest()[:24] + ".json")
        if not path.is_file():
            index.write_json(path, ask(name, fill, properties, jpeg))
        return json.loads(path.read_text(encoding="utf-8"))
    return one


def cases(day, pairs):
    wrong = (DAY / "scratch" / "008-wrong-note.md").read_text(encoding="utf-8")
    return ([("good", c, c, day[c][0]) for c in day] + [("wrong", n, c, day[n][0]) for n, c in pairs] + [("008", "008-wrong-note", "008", wrong)])


@contextmanager
def turn(log=print):
    """heavy.py's lock for a few notes; another job that has it is waited for, not refused."""
    while True:
        try:
            token = heavy.acquire("watch_proof.py: the frame check")
            break
        except heavy.Busy as e:
            log(f"  waiting: {str(e).splitlines()[0]}")
            time.sleep(20)
    try:
        yield
    finally:
        heavy.release(token)
        time.sleep(2)


def run(ask=watch.ask_local, log=print):
    day, pairs, rows = load(), index.read_json(PAIRS)["pairs"], []
    todo, ask = cases(day, pairs), cached(ask, OUT / "answers")
    (OUT / "frames").mkdir(parents=True, exist_ok=True)
    for start in range(0, len(todo), AT_ONCE):
        with turn(log):
            for kind, note, clip, text in todo[start:start + AT_ONCE]:
                _, mp4, length = day[clip]
                got = watch.check_note(text, mp4, length, OUT / "frames" / f"{kind}-{note}-{clip}.jpg", ask)
                rows.append({"kind": kind, "note": note, "clip": clip, "fits": got["fits"], "why": got["why"]})
                log(f"{kind:5} note {note} clip {clip}: {got['fits']}  {got['why']}")
    index.write_json(OUT / "results.json", rows)
    count = lambda kind, *fits: sum(1 for r in rows if r["kind"] == kind and r["fits"] in fits)
    proof = {"about": "watch_proof.py: how watch.py's frame check did on Dec 22's notes. A note that couldn't be checked counts against it.",
             "check": watch.prompts_hash(), "good": count("good", True, False, None), "flagged": count("good", False, None),
             "wrong": count("wrong", True, False, None), "caught": count("wrong", False), "known_wrong_caught": count("008", False) == 1,
             "flagged_notes": [r["note"] for r in rows if r["kind"] == "good" and r["fits"] is not True],
             "missed_pairs": [[r["note"], r["clip"]] for r in rows if r["kind"] == "wrong" and r["fits"] is not False]}
    index.write_json(watch.PROOF, proof)
    log(json.dumps(proof, indent=1))
    log(watch.reliable()[1] + (": reliable enough" if watch.reliable()[0] else ": NOT RELIABLE YET"))


def main(argv=None):
    what = (argv or sys.argv[1:] or [""])[0]
    fastff.use()
    if what == "pairs":
        if PAIRS.is_file():
            print(f"{PAIRS} is there: the pairs are chosen once")
            return 1
        index.write_json(PAIRS, {"about": "The 20 wrong pairs of watch_proof.py, [note, clip] of Dec 22, chosen by seed before any run.",
                                 "seed": SEED, "pairs": choose_pairs(load())})
        return 0
    if what == "run":
        try:
            run()
        finally:
            watch.vlm.unload(watch.READER)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
