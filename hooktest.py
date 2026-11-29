"""Checks for hooks.py, the libass text helpers explainer.py and truth.py share: emoji out of hook text, and escaping.
Since Nov 29, 2026 hooks.py is only those (clip.py --burn-hooks, its banners, cold opens and zooms are archived with 48
of the checks that were here: archive/tests/hooktest.py, docs/archive.md). One check runs clip.py without a video.

Usage:  python hooktest.py
"""

import subprocess
import sys
from pathlib import Path

import hooks
import testkit

HERE = Path(__file__).resolve().parent
CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


# --- Text and .ass ---

@check
def emoji_go_and_text_stays():
    """emoji, flags, keycaps and joined emoji go; the Rupee sign, Hindi and its joiner stay; spaces collapse"""
    return (hooks.clean_hook("BHAI\U0001F525POLICE") == ("BHAI POLICE", True)
            and hooks.clean_hook("\U0001F1EE\U0001F1F3 OK \U0001F46E\u200D\u2642\uFE0F") == ("OK", True)
            and hooks.clean_hook("1\uFE0F\u20E3 BHAI") == ("1 BHAI", True)
            and hooks.clean_hook("\u20B9500 \u0915\u094D\u200D\u0937") == ("\u20B9500 \u0915\u094D\u200D\u0937", False)
            and hooks.clean_hook("\U0001F525\u2764\uFE0F") == ("", True)
            and hooks.clean_hook(" A\t B\u2028C\x07 ") == ("A B C", False))


@check
def escaping_matches_what_libass_needs():
    """braces get a backslash, a backslash gets U+2060, in one pass; commas and quotes stay"""
    return (hooks.escape_ass("A{B}C") == "A\\{B\\}C"
            and hooks.escape_ass("A\\NB") == "A\\\u2060NB"
            and hooks.escape_ass("\\{") == "\\\u2060\\{"
            and hooks.escape_ass('A, "B" \'C\'; D: E') == 'A, "B" \'C\'; D: E')


# --- clip.py ---

@check
def a_normal_clip_run_still_needs_a_video():
    """a normal clip.py run still needs a video (the --burn-hooks half of this check was archived on Nov 29)"""
    no_video = subprocess.run([sys.executable, str(HERE / "clip.py")], capture_output=True, text=True)
    return no_video.returncode == 2 and "video" in no_video.stderr


def main():
    ok = testkit.run(CHECKS)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
