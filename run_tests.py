"""Runs the test suites, one at a time, each under its own Python (the suites that render need .venv-tts).
Standard library only.

  .\\.venv\\Scripts\\python.exe run_tests.py --quick     while working: logic checks and tiny renders, under 2 minutes
  .\\.venv\\Scripts\\python.exe run_tests.py --full      before calling anything safe to merge: every check
  python run_tests.py --ci                            GitHub: the quick checks that need no GPU, voice or footage

  --only launchtest editortest   just these suites      --installed-ffmpeg   use the installed ffmpeg, untimed (below)
  --frozen                       also the suites that test only /launch (frozen since Dec 1): left out of the local
                                 --quick and --full otherwise; GitHub's --ci always runs them; --only can name them

One line per suite: checks passed, seconds, interpreter; then a total. Exit code 0 only when every suite said RESULT:
PASS, no check failed, and as many checks passed as are expected (a suite that checks nothing, or loses a check, fails
the run). --quick and --full write their part of docs/test-timings-after.md (not with --frozen or --only).

Which ffmpeg: on the owner's laptop one ffmpeg.exe (211 MB) can take about 1.9 s to start, every time, and the full
tier starts it over a thousand times; until Dec 1 that was the installed one and a byte-identical copy started in 0.03 s,
and on Dec 1 it was the other way round (fastff.py says why). So when the installed one is slow to start, the copy
production uses is made (fastff.FOLDER, its SHA-256 checked, made here when it is missing or the installed file
changed); then both are timed once and the faster one is used for the whole run, said in one line: the copy first on
the suites' own PATH, or the installed one as it is. The suites get the choice in fastff.CHECKED, so the programs they
start don't time it again. Nothing else on the PC changes.

The test guard (testguard.py, Dec 16) is on for the whole run: no suite, and no program a suite starts, can change anything
in the owner's real folders (C:\\AI\\gta, C:\\AI\\gta-backups, backup.py's destination). What it refused is in
test-guard.log beside the suites' logs, and one line there fails the run.

A suite can always be run on its own, and then runs every check:  .\\.venv-tts\\Scripts\\python.exe editortest.py
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import fastff
import heavy
import testguard
import testkit

HERE = Path(__file__).resolve().parent
VENVS = {v: HERE / v / "Scripts" / "python.exe" for v in (".venv", ".venv-tts")}
CACHE = fastff.FOLDER                     # the fast copy of ffmpeg: the same one production uses
TIMINGS = HERE / "docs" / "test-timings-after.md"
LOGS = Path(tempfile.gettempdir()) / "gta-clipper-tests"
CHECK_LINE = re.compile(r"\s+(PASS|FAIL|SKIP)\s+(.+)")   # how every suite prints a check


def suite(name, venv, checks, tiers=testkit.TIERS, frozen=False):
    """checks: how many the full tier runs (fewer fails the run). tiers: where the suite runs at all; inside it, the
    checks' own tags (testkit.py) decide. frozen: it tests only /launch, frozen since Dec 1 (CLAUDE.md): left out of the
    local --quick and --full unless --frozen is given or --only names it; GitHub's --ci always runs it."""
    return SimpleNamespace(name=name, venv=venv, checks=checks, tiers=tiers, frozen=frozen)


# Light ones first, so a plain mistake shows in seconds.
SUITES = [
    suite("runnertest", ".venv", 14),
    suite("evaltest", ".venv", 21),
    suite("spreadtest", ".venv", 8),
    suite("vlmtest", ".venv", 39),
    suite("varietytest", ".venv", 14),
    suite("banktest", ".venv", 106),
    suite("memetest", ".venv", 101),
    suite("indextest", ".venv", 64),
    suite("shorttest", ".venv", 103),
    suite("calibtest", ".venv", 40),
    suite("hooktest", ".venv", 3),
    suite("importtest", ".venv", 13),
    suite("backuptest", ".venv", 8),
    suite("guardtest", ".venv", 29),                         # testguard.py (Dec 16)
    suite("cutpacktest", ".venv-tts", 17),                   # cut_pack.py (Dec 15)
    suite("scouttest", ".venv-tts", 19),                     # day_scan.py scout (Dec 16)
    suite("hudtest", ".venv", 9, ("quick", "full")),         # the owner's recordings
    suite("footagetest", ".venv-tts", 34),
    suite("launchtest", ".venv-tts", 47),
    suite("topictest", ".venv-tts", 21),
    suite("storytest", ".venv-tts", 7, frozen=True),        # /launch's story rules and gate (Dec 1: frozen)
    suite("editortest", ".venv-tts", 83),
    suite("checktest", ".venv-tts", 10),                     # make_short.py --check without a render (Dec 15)
    suite("seriestest", ".venv-tts", 87),                    # series.json, game-audio shots, map approvals, deep lock-ons (Dec 16 d, 17), one story (Dec 18), the review of PR 69 (Dec 18 b), of PR 71 (Dec 18 c), a tighter shot, the game's words (Dec 22)
    suite("previewtest", ".venv-tts", 13),                    # make_short.py --preview, the repeats warning (Dec 22)
    suite("checkpacktest", ".venv-tts", 8),                   # checkpack.py: what a fresh checker of a Short gets (Dec 22)
    suite("stopstest", ".venv-tts", 16),                      # stops.py: blur, black bars, "wasted", a dark start (Dec 22)
    suite("tagtest", ".venv-tts", 10),                        # bank.py tags, dark not black, screenshots, scout by series (Dec 17 c)
    suite("watchtest", ".venv", 61),                         # watch.py: what Gemini may watch, its trace, its notes, the page (Dec 23)
    suite("explainertest", ".venv-tts", 115),                 # + 1 of Dec 21 (the channel renamed: the old handle refused)
    suite("selftest", ".venv", 3, ("full",)),                # clip.py on a 3-minute video
]
MINIMUM = {"quick": 755, "ci": 744}      # fewer checks than this in all, and the run fails (the real counts: Dec 1, the
                                         # clean-up's 14 new checks in, storytest's 7 out of --quick, + 2 of Dec 1 b,
                                         # + 1 of Dec 6, + 5 of Dec 8 (top banner, line hits), + 6 of Dec 8 b (review
                                         # fixes: facts, banner size, sound spacing, banner text,
                                         # make_short's real --check; its 2 render checks are full only), + 20 of
                                         # Dec 9 (the event meme kind; its 40 s render check is full only), + 3 of
                                         # Dec 10 (GTA 6's big-minimap layout: indextest), + 3 of Dec 10 (bank.py's
                                         # layouts and re-index: banktest), + 2 of Dec 10 (the game whatever its
                                         # profile: memetest, footagetest), + 4 of Dec 11 (the big
                                         # minimap while wanted: indextest), + 1 of Dec 11 (--reindex-all-since:
                                         # banktest), + 5 of Dec 13 (saved clips: their origin, locks
                                         # through a cut, the dry run, indexing: shorttest, memetest, banktest),
                                         # + 15 of Dec 14 (locks by gameplay time, no second copy of a cut in the bank, marked
                                         # mode and source_and_index place a saved clip first, origin edges,
                                         # Gemini #6 #10 #11 #14, the dry run's lock warnings:
                                         # shorttest, memetest, banktest), + 3 of Dec 14 b (a saved clip's own
                                         # index is no recording that left input, and the lock checks list
                                         # it once however its path is spelled: banktest, shorttest), + 17 of
                                         # Dec 15 (cut packs: cutpacktest);
                                         # docs/archive.md lists every check retired on Nov 29)
FROZEN_MINIMUM = {"quick": 7}            # what --frozen adds to --quick's minimum (storytest); --ci has it already

for _tier in MINIMUM:
    MINIMUM[_tier] += 10                 # + 10 of Dec 15 (make_short.py --check: checktest)
    MINIMUM[_tier] += 19                 # + of Dec 15 b (owner records: backups 1, safe writes 3, the records' lock 3,
                                         # NOT READY posting 2, strict library reads 2,
                                         # registered once 2, never-shown moments kept 1,
                                         # the index's lines on a cut 1, the small ones 3,
                                         # footage_short.py retired 1)
    MINIMUM[_tier] += 13                  # + of Dec 15 c (the review of PR 64's 12 findings)
    MINIMUM[_tier] += 24                 # + of Dec 16 (the scout: scouttest 19; bank.py build --only and --marked-only:
                                         # banktest 5)
    MINIMUM[_tier] += 13                 # + of Dec 16 b (the test guard: guardtest)
    MINIMUM[_tier] += 16                 # + of Dec 16 c (the review of PR 68: guardtest)
    MINIMUM[_tier] += 27                 # + of Dec 16 d (the series, game-audio shots, map approvals, the opening report: seriestest)
    MINIMUM[_tier] += 18                 # + of Dec 17 (the review of PR 69: seriestest)
    MINIMUM[_tier] += 6                  # + of Dec 17 b (payoffs people can see: seriestest)
    MINIMUM[_tier] += 9                  # + of Dec 17 c (footage by series: tagtest)
    MINIMUM[_tier] += 1                  # + of Dec 17 c (an approval and the bank's cutscene: seriestest)
    MINIMUM[_tier] += 1                  # + of Dec 17 c (bank.html shows the series and the owner's marks: tagtest)
    MINIMUM[_tier] += 9                  # + of Dec 18 (one story, the opening's card and light, hiding subtitles: seriestest)
    MINIMUM[_tier] += 6                  # + of Dec 18 b (Gemini's review of PR 69, findings 1-6: seriestest)
    MINIMUM[_tier] += 6                  # + of Dec 18 c (Gemini's review of PR 71, findings a-f: seriestest)
    MINIMUM[_tier] += 2                  # + of Dec 19 (a line's "pronounce": explainertest)
    MINIMUM[_tier] += 5                  # + of Dec 19 (the payoff flash on request, the 3 s opening warning: shorttest 2, seriestest 3)
    MINIMUM[_tier] += 4                  # + of Dec 24 (the owner says what looks like blood isn't: shorttest 2; "inset": seriestest 2)
    MINIMUM[_tier] += 1                  # + of Dec 21 (the channel renamed to @ProofinVice, the old handle refused: explainertest)
    MINIMUM[_tier] += 2                  # + of Dec 22 (a tighter full-screen shot, "tighter": seriestest)
    MINIMUM[_tier] += 1                  # + of Dec 22 (the game's captioned words count towards 55-200: seriestest)
    MINIMUM[_tier] += 11                 # + of Dec 22 b (a preview before the facts and seconds are approved: previewtest)
    MINIMUM[_tier] += 14                 # + of Dec 22 b (the four stops on the finished picture: stopstest)
    MINIMUM[_tier] += 2                  # + of Dec 22 b (repeats: previewtest)
    MINIMUM[_tier] += 8                  # + of Dec 22 b (the check pack: checkpacktest)
    MINIMUM[_tier] += 31                 # + of Dec 23 (watch.py: watchtest)
    MINIMUM[_tier] += 8                  # + of Dec 23 b (Gemini's review of PR 88: watchtest)
    MINIMUM[_tier] += 14                 # + of Dec 23 c (watch.py finished: watchtest)
    MINIMUM[_tier] += 7                  # + of Dec 24 (watch.py's one list, and a place for the newest save: watchtest)
    MINIMUM[_tier] += 3                  # + of Dec 25 ("brighten", a gamma lift on the footage alone: seriestest)
    MINIMUM[_tier] += 2                  # + of Dec 24 (ffprobe is asked again before a file is called unreadable: importtest)
MINIMUM["quick"] += 1                    # + of Dec 23: watchtest's look at Dec 22's nine real traces (needs C:\AI\gta)
MINIMUM["quick"] += 1                    # + of Dec 17: seriestest's look at the real music folder needs C:\AI\gta (not on GitHub)
MINIMUM["quick"] += 2                    # + of Dec 22 b: stopstest's looks at real deaths and at the posted Shorts (need C:\AI\gta)
MINIMUM["quick"] += 1                    # + of Dec 18: the dark limit is measured on the owner's posted Shorts (needs C:\AI\gta)


def chosen(tier, only=None, frozen=False):
    """The suites a run takes, in SUITES' order: those of its tier (and of --only); a frozen one only on GitHub (--ci),
    with --frozen, or named in --only."""
    return [s for s in SUITES if tier in s.tiers and (not only or s.name in only)
            and (not s.frozen or tier == "ci" or frozen or bool(only and s.name in only))]


start_seconds = fastff.start_seconds


def fast_ffmpeg(log=print):
    """The folder of the copy of ffmpeg, or None when the installed one starts fast and there is no copy (see the top).
    The copy is the one production uses (fastff.py); it is made here when it is missing. Which one runs is
    ffmpeg_for_suites'."""
    return fastff.make(CACHE, log, start_seconds)


def ffmpeg_for_suites(tier, installed=False, log=print, start=None):
    """(the folder to put first on the suites' PATH or None, what they get in fastff.CHECKED or None). The copy and the
    installed ffmpeg are timed once for the whole run and the faster is used (fastff.choose, Dec 1: the copy had become
    the slow one). --installed-ffmpeg: the installed one, untimed. --ci: as before, nothing (GitHub has no copy)."""
    if tier == "ci":
        return None, None
    if installed:
        log("ffmpeg: the installed one is used (--installed-ffmpeg)")
        return None, fastff.INSTALLED
    folder = fast_ffmpeg(log)
    exe = fastff.installed("ffmpeg", CACHE)
    if folder is None or exe is None or not (Path(folder) / exe.name).is_file():
        log("ffmpeg: the installed one is used: it starts fast, so there is no copy")
        return None, fastff.INSTALLED
    if fastff.choose(Path(folder) / exe.name, exe, start or start_seconds, log):
        return folder, str(folder)
    return None, fastff.INSTALLED


def run_suite(s, env, log_file):
    """Runs one suite; returns its name, interpreter, counts, seconds, the checks with their seconds, and problems."""
    out = SimpleNamespace(name=s.name, venv=s.venv, passed=0, failed=0, skipped=0, seconds=0.0, checks=[], problems=[],
                          ok=False)
    python = VENVS[s.venv]
    if not python.is_file():
        out.problems.append(f"{python} is missing (README: how to make {s.venv})")
        return out
    t0 = last = time.perf_counter()
    result, tail = None, []
    with open(log_file, "w", encoding="utf-8") as log:
        p = subprocess.Popen([str(python), "-u", f"{s.name}.py"], cwd=HERE, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            log.write(line + "\n")
            tail = (tail + [line])[-8:]
            now = time.perf_counter()
            m = CHECK_LINE.match(line)
            if m:
                word = {"PASS": "passed", "FAIL": "failed", "SKIP": "skipped"}[m.group(1)]
                setattr(out, word, getattr(out, word) + 1)
                out.checks.append((now - last, m.group(2).split(":")[0][:90]))
                last = now
                if word == "failed":
                    out.problems.append("FAIL " + m.group(2)[:300])
            elif line.startswith("RESULT"):
                result = line
        p.wait()
    out.seconds = time.perf_counter() - t0
    if p.returncode or not (result or "").startswith("RESULT: PASS"):
        out.problems.append(f"exit code {p.returncode}, {result or 'no RESULT line'}")
        out.problems += ["  " + line[:200] for line in tail]
    elif not out.passed:
        out.problems.append("it checked nothing")
    out.ok = not out.problems and not out.failed
    return out


def failures(tier, results, only=False, frozen=False):
    """What makes this run fail, a line each: a suite with a problem; in the full tier a suite with fewer checks passed
    than SUITES says; fewer checks in all than MINIMUM (unless only some suites were asked for), plus FROZEN_MINIMUM
    when --frozen added the frozen suites back."""
    expected = {s.name: s.checks for s in SUITES}
    out = []
    for r in results:
        if tier == "full" and r.passed < expected.get(r.name, 0) and r.ok:
            r.problems.append(f"{r.passed} checks passed; {expected[r.name]} are expected")
            r.ok = False
        if not r.ok:
            out.append(r.name)
    n = sum(r.passed for r in results)
    need = MINIMUM.get(tier, 0) + (FROZEN_MINIMUM.get(tier, 0) if frozen and tier != "ci" else 0)
    if not only and n < need:
        out.append(f"only {n} checks passed (--{tier}{' --frozen' if frozen else ''} has at least {need})")
    return out


def unlisted(folder=HERE):
    """Suites in the repo that SUITES doesn't know: nobody would run them."""
    return sorted({p.stem for p in folder.glob("*test.py")} - {s.name for s in SUITES})


def write_timings(tier, results, total_s, path=TIMINGS):
    """This tier's part of docs/test-timings-after.md, between its own marks; the other tiers' parts stay."""
    n = sum(r.passed for r in results)
    lines = [f"## --{tier}: {n} checks in {total_s / 60:.1f} min ({date.today():%b %d, %Y})", "",
             "| suite | interpreter | checks | seconds | slowest check |", "|---|---|---:|---:|---|"]
    for r in results:
        slow = max(r.checks, default=(0.0, "-"))
        lines.append(f"| {r.name} | {r.venv} | {r.passed}/{r.passed + r.failed + r.skipped} | {r.seconds:.1f} | "
                     f"{slow[1]} ({slow[0]:.1f} s) |")
    lines += [f"| **all** | | **{n}** | **{total_s:.1f}** | |", "", "Slowest checks:", ""]
    every = sorted(((sec, r.name, name) for r in results for sec, name in r.checks), reverse=True)[:10]
    lines += [f"- {sec:.1f} s {name}: {check}" for sec, name, check in every]
    start, end = f"<!-- {tier} -->", f"<!-- /{tier} -->"
    part = start + "\n" + "\n".join(lines) + "\n" + end
    text = path.read_text(encoding="utf-8") if path.is_file() else (
        "# Test timings after PR 31\n\nWritten by run_tests.py: each tier's part is replaced by its latest complete run. "
        "The seconds of a check that makes something other checks share (a render, a video) hold that too.\n")
    if start in text and end in text:
        text = text[:text.index(start)] + part + text[text.index(end) + len(end):]
    else:
        text = text.rstrip("\n") + "\n\n" + part + "\n"
    path.write_text(text, encoding="utf-8")


def main():
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description="Runs the test suites, one at a time, each under its own Python.")
    which = ap.add_mutually_exclusive_group(required=True)
    for t in testkit.TIERS:
        which.add_argument(f"--{t}", dest="tier", action="store_const", const=t)
    ap.add_argument("--only", nargs="+", metavar="SUITE", help="just these suites")
    ap.add_argument("--installed-ffmpeg", action="store_true", help="use the installed ffmpeg, untimed")
    ap.add_argument("--frozen", action="store_true", help="also run the suites that test only /launch (frozen): "
                                                          + ", ".join(s.name for s in SUITES if s.frozen))
    args = ap.parse_args()
    suites = chosen(args.tier, args.only, args.frozen)
    unknown = [n for n in args.only or [] if n not in {s.name for s in suites}]
    left_out = [s.name for s in SUITES if s.frozen and args.tier in s.tiers and s not in suites and not args.only]
    if unlisted():
        ap.error(f"add to SUITES: {', '.join(unlisted())}")
    if unknown:
        ap.error(f"no such suite in --{args.tier}: {', '.join(unknown)}")
    if args.tier == "ci":
        os.environ.setdefault("GTA_HEAVY_LOCK", str(Path(tempfile.gettempdir()) / "gta_heavy_job.json"))
        heavy.LOCK = Path(os.environ["GTA_HEAVY_LOCK"])
    testguard.start()                                    # for the whole run; not left to testkit's import, and after --ci's lock
    heavy.main_guard(f"run_tests.py --{args.tier}")      # one heavy job at a time; the suites inherit it
    LOGS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GTA_TEST_TIER=args.tier, PYTHONIOENCODING="utf-8")
    folder, checked = ffmpeg_for_suites(args.tier, args.installed_ffmpeg)      # timed once for the whole run (Dec 1)
    if folder:
        env["PATH"] = str(folder) + os.pathsep + env.get("PATH", "")
    if checked:
        env[fastff.CHECKED] = checked
    if left_out:
        print(f"Left out, /launch only (frozen; --frozen runs them, GitHub's --ci always does): {', '.join(left_out)}")
    t0, results = time.perf_counter(), []
    for s in suites:
        r = run_suite(s, env, LOGS / f"{args.tier}_{s.name}.log")
        results.append(r)
        failures(args.tier, [r], only=True)
        total = r.passed + r.failed + r.skipped
        print(f"{r.name:14s} {r.passed:3d}/{total:<3d} {r.seconds:7.1f} s  {r.venv:9s} {'' if r.ok else 'FAIL'}".rstrip(),
              flush=True)
        for line in r.problems:
            print(f"    {line}", flush=True)
    total_s = time.perf_counter() - t0
    n, bad = sum(r.passed for r in results), failures(args.tier, results, bool(args.only), args.frozen)
    if testguard.clean():                                # (it says each refusal, whatever the suite did with it)
        print(f"Test guard: nothing was refused ({testguard.State.log})")
    else:
        bad.append("the test guard")
    print(f"TOTAL: {n} checks passed in {len(results)} suites, {total_s / 60:.1f} min ({total_s:.0f} s)"
          + (f"; FAILED: {', '.join(bad)}" if bad else ""))
    if not args.only and args.tier != "ci" and not bad and not args.installed_ffmpeg and not args.frozen:
        write_timings(args.tier, results, total_s)
    print(f"RESULT: {'FAIL' if bad else 'PASS'} (logs: {LOGS})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
