"""Whether a script repeats something the channel already has (Dec 22): the same seconds of a recording, or the same idea, in another
script of examples/, in posted_topics.json or in _used_footage.json. Only ever a WARNING: a good moment may be worth telling twice, and
the owner decides. (Posted or rejected seconds still make a Short NOT READY: make_short.gameplay_checks.)

  - Seconds are compared as gameplay time: a saved clip and the recording it was cut from are the same seconds (saved_clips.by_time).
  - The same idea: the words of a posted_topics.json rule are in the title or the spoken lines, or two titles share their words.
    Words can't tell meaning: two Shorts on one thing told in other words are not found.

make_short.py says it on --check and before a render, and a preview's needs.json has it too. Standard library only.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES, POSTED = HERE / "examples", HERE / "posted_topics.json"
OVERLAP_S = 0.3                          # less than this in common is two shots side by side, not a repeat
SPOKEN_RATE = 3.7                        # words a second (make_short.WORD_RATES' usual one), for a shot with no "seconds"
NOT_THE_IDEA = set("""a about all am an and any are as at back be been but by can car cars come did do does don dont drove for from game
get got gta had happens has have he her him his how i if in into is it its just like me my never no not of off on one or out over part
really she so something still that the their them then there these they thing things this to too tested up was way we went what when
where which who why will with would you your 1 2 3 4 5 6 vi actually""".split())


def tokens(text):
    """The words of a text that say what it is about, a plural as its singular."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"['’]", "", str(text or "").lower()))
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words if w not in NOT_THE_IDEA}


def lines_of(script):
    return [x for x in script.get("lines") or [] if isinstance(x, dict)] if isinstance(script.get("lines"), list) else []


def spoken(script):
    return [str(line.get("say") or "") for line in lines_of(script)]


def shots(script):
    """[(line, file, from_s, to_s)] of the recordings a script shows, as it says them itself: a shot with no "seconds" gets its share of
    its line's words."""
    from make_short import seconds_at
    out = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("file"), str) and seconds_at(node.get("at")) is not None:
                yield node
            for v in node.values():
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)
    for n, line in enumerate(lines_of(script), 1):
        beats = [b for key in ("beats", "visuals") for b in (line.get(key) if isinstance(line.get(key), list) else [])]
        given = [length(b) for b in beats if length(b) is not None]
        rest = max(1.0, (len(str(line.get("say") or "").split()) / SPOKEN_RATE - sum(given)) / max(1, len(beats) - len(given)))
        for beat in beats:                               # a text card has its share too; both halves of a split have the beat's
            for f in walk(beat):
                a = seconds_at(f["at"])
                out.append((n, f["file"], a, a + (length(f) or length(beat) or rest)))
    return out


def length(beat):
    """The "seconds" a beat or a shot gives itself, or None."""
    got = beat.get("seconds") if isinstance(beat, dict) else None
    return float(got) if isinstance(got, (int, float)) and not isinstance(got, bool) and got > 0 else None


def everywhere(spans, files):
    """Seconds of a file, and the same gameplay under every other file's name: [(stem, from_s, to_s)]."""
    import saved_clips
    return [*spans, *saved_clips.by_time(spans, files)[0]]


def stem_of(name):
    return re.sub(r"\.(webm|mp4|mkv|mov)$", "", Path(name.replace("\\", "/")).name, flags=re.I)


def common(mine, theirs):
    """[(line, stem, from_s, to_s)]: my shots' seconds that are in theirs [(stem, from_s, to_s)], one entry a shot and file."""
    out = {}
    for n, stem, a, b in mine:
        for other, x, y in theirs:
            lo, hi = max(a, x), min(b, y)
            if stem == other and hi - lo >= OVERLAP_S:
                was = out.get((n, stem, a))
                out[n, stem, a] = (min(lo, was[0]), max(hi, was[1])) if was else (lo, hi)
    return [(n, stem, lo, hi) for (n, stem, _), (lo, hi) in out.items()]


def clock(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def seconds_text(hits):
    said = [f"line {n}: {stem} {clock(lo)}-{clock(hi)}" for n, stem, lo, hi in hits]
    return "; ".join(said[:3]) + (f" and {len(said) - 3} more" if len(said) > 3 else "")


def rule_words(rule, script):
    """The words that make a posted_topics.json rule hold for a script, or None. Only rules made of words alone: the others are about a
    moment's labels. A rule of one word must have it in the title or in two lines ("road" is said in passing in many)."""
    if not isinstance(rule, dict) or not rule or set(rule) - {"words", "all_words"}:
        return None
    title, said = str(script.get("title") or "").lower(), [s.lower() for s in spoken(script)]
    has = lambda w: [bool(re.search(rf"\b{re.escape(w.lower())}", t)) for t in (title, *said)]
    every, anyof = [str(w) for w in rule.get("all_words") or []], [str(w) for w in rule.get("words") or []]
    if not all(any(has(w)) for w in every):
        return None
    hit = [w for w in anyof if any(has(w))]
    if anyof and not hit:
        return None
    if len(every) + len(hit) == 1:
        where = has((every + hit)[0])
        if not where[0] and sum(where) < 2:
            return None
    return every + hit


def same_title(a, b):
    """The words two titles share, when that is what both are about: two or more, and at least two thirds of the shorter one's."""
    x, y = tokens(a), tokens(b)
    both = x & y
    return sorted(both) if len(both) >= 2 and len(both) >= 2 / 3 * min(len(x), len(y)) else []


def scripts(folder):
    """[(path, script)] of the scripts in a folder and below it; a file that isn't one is left out."""
    out = []
    for path in sorted(Path(folder).rglob("*.json")):
        try:
            got = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(got, dict) and isinstance(got.get("lines"), list):
            out.append((path, got))
    return out


def undated(name):
    """A Short's folder name without its day and without "@shorts"."""
    return re.sub(r"^\d{4}-\d\d-\d\d-|@shorts$", "", str(name or ""))


def find(script, path=None, root=r"C:\AI\gta", shorts_dir=None, name=None, examples=EXAMPLES, posted=POSTED, library_dir=None):
    """Warnings, one for each other script, posted topic and used Short this one repeats. path and name: the script's own file and its
    Short's folder name, which are not repeats of it (but a posted Short always is)."""
    import footage_short
    import index
    import saved_clips
    root, shorts_dir = Path(root), Path(shorts_dir or Path(root) / "shorts")
    own = shots(script)
    files = saved_clips.known_files(root, library_dir)[0] if own else []
    mine = [(n, stem, a, b) for n, file, x, y in own for stem, a, b in everywhere([(stem_of(file), x, y)], files)]
    out = []
    for other, theirs in scripts(examples):
        if theirs == script or (path is not None and other.resolve() == Path(path).resolve()):
            continue
        hits = common([(n, stem_of(f), x, y) for n, f, x, y in own], everywhere([(stem_of(f), x, y) for _, f, x, y in shots(theirs)], files))
        words = same_title(script.get("title"), theirs.get("title"))
        if hits or words:
            what = [f"the same seconds ({seconds_text(hits)})"] if hits else []
            what += [f"titles about the same thing ({', '.join(words)}: {theirs.get('title')!r})"] if words else []
            out.append(f"REPEATS {other.relative_to(Path(examples)).as_posix()}: " + "; ".join(what))
    for topic in (index.read_record(posted, "topics") or {"topics": []})["topics"]:
        words = next((w for w in (rule_words(r, script) for r in topic.get("rules") or []) if w), None)
        titles = same_title(script.get("title"), topic.get("name"))
        if words or titles:
            out.append(f"REPEATS the posted {topic.get('name')!r}{' of ' + topic['posted'] if topic.get('posted') else ''}: the same idea by "
                       f"its words ({', '.join(words or titles)})")
    for entry in footage_short.load_used(shorts_dir)["shorts"] if own else []:
        if entry.get("status") != "posted" and name and undated(entry.get("name")) == undated(name):
            continue                                     # this script's own earlier render, whatever its day
        hits = common(mine, [(s[0], float(s[1]), float(s[2])) for s in entry.get("spans") or []])
        if hits:
            out.append(f"REPEATS seconds of {entry.get('name')} ({entry.get('status') or 'rendered'}): {seconds_text(hits)}")
    return out
