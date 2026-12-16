"""Tags for the test suites' checks: which tier a check is in and what it needs. run_tests.py picks the tier.
Standard library only, so every suite can import it under either Python.

    @check                     a quick check: logic, or a render small enough to run while working
    @check
    @full                      only in the full tier: a real render, the Kokoro voice, a long made-up video
    @check
    @needs("kokoro")           needs something GitHub's machines don't have (NEEDS): left out of the CI tier

A suite run on its own (python explainertest.py) runs every check, as it always has: the tier is "full" unless
run_tests.py sets GTA_TEST_TIER to "quick" (the checks not tagged full) or "ci" (the quick ones that need nothing).

Importing this switches the test guard on (testguard.py, Dec 16): from then on nothing in this process, or in a program it
starts, can change the owner's real folders. Only tests import it.
"""
import os
import pathlib
import sys
import tempfile
from contextlib import contextmanager

import testguard

testguard.start()

TIERS = ("quick", "full", "ci")
NEEDS = {"kokoro": "the Kokoro voice model (C:\\AI\\gta\\models\\kokoro)",
         "whisper": "the faster-whisper model (C:\\AI\\gta\\models\\whisper)",
         "gta": "the owner's own files under C:\\AI\\gta (recordings, Rockstar's pictures)",
         "nvenc": "an NVIDIA graphics card (h264_nvenc)"}


def tier():
    """The tier this run is for: full unless run_tests.py says otherwise."""
    name = os.environ.get("GTA_TEST_TIER", "full")
    if name not in TIERS:
        raise SystemExit(f"GTA_TEST_TIER is {name!r}; it is one of {', '.join(TIERS)}")
    return name


def full(fn):
    """Tag a check for the full tier only."""
    fn.tier = "full"
    return fn


def needs(*what):
    """Tag a check with what it needs that GitHub's machines don't have: it stays out of the CI tier."""
    unknown = [w for w in what if w not in NEEDS]
    if unknown:
        raise ValueError(f"needs {unknown}; it is one of {', '.join(NEEDS)}")

    def tag(fn):
        fn.needs = what
        return fn
    return tag


def runs_in(fn, name):
    """Whether a check is in a tier."""
    if name == "full":
        return True
    return getattr(fn, "tier", "quick") != "full" and not (name == "ci" and getattr(fn, "needs", ()))


def selected(checks):
    """The checks of this run's tier, in their own order."""
    return [fn for fn in checks if runs_in(fn, tier())]


@contextmanager
def half_written(name, when=lambda text: True):
    """While this is on, writing the file called `name` breaks half way (OSError "the disk is full"), under its own name or
    in any temp file beside it whose name has it in: Path.write_text, and the write of a tempfile.NamedTemporaryFile
    (index.write_text's, Dec 15). when(text): only the writes of such a text. Yields the names the breaks went to, so a
    check can see that one happened."""
    real_write, real_temp, broke = pathlib.Path.write_text, tempfile.NamedTemporaryFile, []

    def stop(write, where, text):
        write(text[:len(text) // 2])
        broke.append(where)
        raise OSError("the disk is full")

    def write_text(self, text, *args, **kwargs):
        if name in self.name and when(text):
            stop(lambda half: real_write(self, half, *args, **kwargs), self.name, text)
        return real_write(self, text, *args, **kwargs)

    def named_temp(*args, **kwargs):
        f = real_temp(*args, **kwargs)
        where, write = pathlib.Path(f.name).name, f.write
        if name in where:
            f.write = lambda text: stop(write, where, text) if when(text) else write(text)
        return f
    pathlib.Path.write_text, tempfile.NamedTemporaryFile = write_text, named_temp
    try:
        yield broke
    finally:
        pathlib.Path.write_text, tempfile.NamedTemporaryFile = real_write, real_temp


def is_bool(x):
    """True or False, Python's or numpy's (a comparison of arrays gives numpy.bool_; numpy isn't imported here)."""
    return isinstance(x, bool) or (type(x).__module__ == "numpy" and type(x).__name__ in ("bool", "bool_"))


def verdict(got):
    """(passed, why) for what a check returned. A check returns True or False, or (ok, what it got) with ok True or
    False. Anything else fails (Nov 29, G#5c): a suite that asked bool() of it passed "SKIP", a list, an and-chain ending
    on a list and every (ok, what) pair, so those checks could never fail."""
    if isinstance(got, tuple):
        if len(got) == 2 and is_bool(got[0]):
            return bool(got[0]), "" if got[0] else f"  (got {got[1]})"
        first = type(got[0]).__name__ if got else "nothing"
        return False, f"  (returned a tuple of {len(got)} whose first item is {first}, not (True or False, what it got))"
    if is_bool(got):
        return bool(got), ""
    return False, f"  (returned {type(got).__name__} {str(got)[:80]!r}, not True or False: a check must say pass or fail)"


def run(checks, limit=900):
    """The one loop every suite's main() runs (G#5c): each check of this tier, a PASS or FAIL line with its docstring
    (and why it failed), then the RESULT line run_tests.py reads. A check that raises fails, and so does one that tried to
    change the owner's real folders, whatever it returned: the test guard refused that (Dec 16). Returns whether all
    passed."""
    ok, chosen, suite = True, selected(checks), pathlib.Path(sys.argv[0] or "python").stem
    for fn in chosen:
        before, was = len(testguard.lines()), testguard.at(f"{suite}: {fn.__name__}")
        try:
            good, why = verdict(fn())
        except Exception as e:           # a missing function or field is a failure of this check, not of the run
            good, why = False, f"  ({type(e).__name__}: {e})"
        finally:
            testguard.at(was)
        refused = testguard.lines()[before:]
        if refused and testguard.State.refuse:
            good, why = False, f"  (TEST GUARD: {refused[0].split(' | ', 1)[-1]}; {len(refused)} in all)" + why
        ok &= good
        print(f"  {'PASS' if good else 'FAIL'} {fn.__name__}: {' '.join((fn.__doc__ or '').split())}{why[:limit]}",
              flush=True)
    ok &= testguard.clean()              # also what was refused outside the checks, or by a program that outlived one
    print(f"RESULT: {'PASS' if ok else 'FAIL'} ({len(chosen)} checks)", flush=True)
    return ok
