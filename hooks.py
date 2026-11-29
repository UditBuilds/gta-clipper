"""Text for libass subtitles and hook cards: what explainer.py and truth.py share. Standard library only.

  clean_hook(raw)   -> (text, emoji removed?)   emoji, control characters and doubled spaces out (truth.py's hook rule)
  escape_ass(text)  -> text libass draws exactly as typed
  ass_time(seconds) -> an .ass time, H:MM:SS.cc

The rest of the old hooks.py (clip.py --burn-hooks: hooks.txt, banners, cold opens, zooms, voiceovers on clip.py's
clips) was archived on Nov 29, 2026: archive/hooks_burner.py, docs/archive.md.
"""

import re
import unicodedata

_EMOJI_CORE = "\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\U000E0020-\U000E007F"
_EMOJI = re.compile(f"[{_EMOJI_CORE}](?:[{_EMOJI_CORE}\uFE0E\uFE0F\u20E3]|\u200D)*")
_EMOJI_LEFTOVER = re.compile("[\uFE0E\uFE0F\u20E3]")  # the keycap in 1\uFE0F\u20E3 leaves the 1


def clean_hook(raw):
    """(text, emoji removed?). libass can only draw emoji as one-colour outlines, and some come out wrong (a flag as two
    letters), so they go. Control characters go too and spaces collapse. A ZWJ stays unless it joins emoji, as Hindi
    uses it."""
    text, count = _EMOJI.subn(" ", raw)
    text, leftover = _EMOJI_LEFTOVER.subn("", text)
    kept = []
    for ch in text:
        kind = unicodedata.category(ch)
        if kind in ("Cc", "Zl", "Zp"):
            kept.append(" ")
        elif kind != "Cf" or ch in "\u200C\u200D":
            kept.append(ch)
    return " ".join("".join(kept).split()), bool(count or leftover)


def escape_ass(text):
    """Text that libass draws exactly as typed. { starts a style command and \\N, \\n and \\h are commands, in one pass
    so the fixes can't touch each other. Doubling a backslash does not escape it: libass still sees the \\N after it, so
    an invisible U+2060 goes between them. Commas, quotes, ; and : need nothing: Text is the last field of the line."""
    return re.sub(r"[\\{}]", lambda m: "\\\u2060" if m.group() == "\\" else "\\" + m.group(), text)


def ass_time(seconds):
    cs = round(seconds * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
