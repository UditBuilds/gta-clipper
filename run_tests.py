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
    suite("shorttest", ".venv", 101),
    suite("calibtest", ".venv", 40),
    suite("hooktest", ".venv", 3),
    suite("importtest", ".venv", 11),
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
    suite("seriestest", ".venv-tts", 82),                    # series.json, game-audio shots, map approvals, deep lock-ons (Dec 16 d, 17), one story (Dec 18), the review of PR 69 (Dec 18 b), of PR 71 (Dec 18 c), a tighter shot, the game's words (Dec 22)
    suite("previewtest", ".venv-tts", 13),                    # make_short.py --preview, the repeats warning (Dec 22)
    suite("checkpacktest", ".venv-tts", 8),                   # checkpack.py: what a fresh checker of a Short gets (Dec 22)
    suite("stopstest", ".venv-tts", 16),                      # stops.py: blur, black bars, "wasted", a dark start (Dec 22)
    suite("tagtest", ".venv-tts", 10),                        # bank.py tags, dark not black, screenshots, scout by series (Dec 17 c)
    suite("watchtest", ".venv", 44),                         # watch.py: what Gemini may watch, its trace, its notes, the page (Dec 23)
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
    MINIMUM[_tier] += 1                  # + of Dec 21 (the channel renamed to @ProofinVice, the old handle refused: explainertest)
    MINIMUM[_tier] += 2                  # + of Dec 22 (a tighter full-screen shot, "tighter": seriestest)
    MINIMUM[_tier] += 1                  # + of Dec 22 (the game's captioned words count towards 55-200: seriestest)
    MINIMUM[_tier] += 11                 # + of Dec 22 b (a preview before the facts and seconds are approved: previewtest)
    MINIMUM[_tier] += 14                 # + of Dec 22 b (the four stops on the finished picture: stopstest)
    MINIMUM[_tier] += 2                  # + of Dec 22 b (repeats: previewtest)
    MINIMUM[_tier] += 8                  # + of Dec 22 b (the check pack: checkpacktest)
    MINIMUM[_tier] += 31                 # + of Dec 23 (watch.py: watchtest)
    MINIMUM[_tier] += 8                  # + of Dec 23 b (Gemini's review of PR 88: watchtest)
    MINIMUM[_tier] += 4                  # + of Dec 23 c (watch.py finished: watchtest)
