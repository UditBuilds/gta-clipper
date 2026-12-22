"""What make_short.py SCRIPT --preview FOLDER pretends, and the list of it (Dec 22): a Short can be watched before the owner has
confirmed its facts and approved its seconds.

Everything pretended lives in memory, for that one run:
  - facts: a copy of the facts table in which the script's unverified facts count as confirmed, and its out-of-date ones as
    checked today. facts.json is never written; claims.txt keeps every fact's real status and date.
  - approvals: seconds that only the owner's "approved" could let through (the index's cutscene or phone label, the safety
    question's phone or cutscene answer, the game's map) are let through by make_short.gameplay_checks and written down. They
    never go into the script, the resolved script, log.json's "approved" or claims.txt.
needs.json lists both, with the reasons: what the owner would have to confirm and approve before the real render. An entry has no
"why" (only the owner can say what they saw), so it can't be pasted into a script as it is: make_short.approvals_of refuses it.
Menus, loading screens, posted footage, the never-shown list and every other check stop a preview as they stop a render.

A preview can't be posted: its folder is inside C:\\AI\\gta\\review and has NOT-POSTABLE.txt, its log.json says "ready": false and
"preview", and bank.py posted refuses either, --posted-anyway too.

Standard library only.
"""
import json
import math
import re
from pathlib import Path

import facts as facts_file

NEEDS_FILE = "needs.json"
MARK = "NOT-POSTABLE.txt"
ONLY_A_PREVIEW = ("PREVIEW: made to be watched, never to be uploaded. The facts to confirm and the seconds to approve are in "
                  "needs.json; then make the real Short without --preview")
PRETEND_WHY = "pretended for this preview: the owner has not approved these seconds"
SAID_PRETENDED = re.compile(r"\s*(simulated|pretended)\b", re.IGNORECASE)       # a "why" that starts so is nobody's approval
NOT_POSTABLE = """NOT POSTABLE: a preview (make_short.py --preview), made to be watched, never uploaded.

It may state facts you have not confirmed and show seconds you have not approved: needs.json lists them, with the reasons.
Every other check a real render runs was run; its verdict is in the last line it printed, in log.json and in safety.txt.
It recorded nothing: no footage lock, no _used_footage.json, no _used_media.json, no posted_topics.json and nothing in the
bank, and it changed neither facts.json nor the script. bank.py posted refuses this folder, --posted-anyway too.
"""


def is_preview(folder):
    """Whether a folder's log.json says a preview wrote it. One that can't be read says nothing here (bank.py posted reads it again,
    strictly, where it needs it)."""
    try:
        got = json.loads((Path(folder) / "log.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    return isinstance(got, dict) and bool(got.get("preview"))


def may_use(folder):
    """Why a preview can't be written into this folder, or None: one that holds something else is never written over."""
    folder = Path(folder)
    if folder.is_file():
        return f"{folder} is a file"
    if folder.is_dir() and any(folder.iterdir()) and not (folder / MARK).is_file():
        return f"{folder} already holds something that is not a preview (it has no {MARK}): give a new folder"
    return None


def facts_listed(script):
    """{fact ID: [line numbers]} of a script, in the order it uses them."""
    out = {}
    for n, line in enumerate(script.get("lines") if isinstance(script.get("lines"), list) else [], 1):
        ids = line.get("facts") if isinstance(line, dict) else None
        for name in dict.fromkeys(i for i in ids if isinstance(i, str)) if isinstance(ids, list) else []:
            out.setdefault(name, []).append(n)
    return out


def pretend_facts(script, facts, today):
    """(a copy of facts, what is pretended in it): the script's unverified facts count as confirmed and its out-of-date ones
    as checked today. The facts given are not changed. A fact that isn't there at all stays a problem."""
    table, needs = dict(facts), []
    for name, lines in facts_listed(script).items():
        fact = facts.get(name)
        if fact is None:
            continue
        if fact.get("status") == "unverified":
            why = "unverified: you haven't confirmed it"
        elif facts_file.stale_facts([{"line": lines[0], "facts": [fact]}], today):
            why = (f"it changes from day to day and was last checked on {fact.get('checked_on') or 'no day at all'}: check it "
                   "again")
        else:
            continue
        table[name] = {**fact, "status": "confirmed" if fact.get("status") == "unverified" else fact["status"], "checked_on": today}
        needs.append({"id": name, "claim": fact.get("claim"), "lines": lines, "reason": why})
    return table, needs


def real_claims(claims, facts):
    """check_script's claims with every fact as it really is, for claims.txt."""
    return [{**c, "facts": [facts.get(f["id"], f) for f in c["facts"]]} for c in claims]


def span(file, start, end, room, as_map=False):
    """The approval that would be needed for start..end of a file with `room` seconds on each side, to 0.1 s outward."""
    return {"file": file, "from_s": max(0.0, math.floor(round((start - room) * 10, 4)) / 10),
            "to_s": math.ceil(round((end + room) * 10, 4)) / 10, **({"map": True} if as_map else {})}


VOICE_S = 0.2                    # the next voice may hold a shot this much longer (two previews of one script: up to 0.1 s apart)


def approvals_needed(pretended):
    """needs.json's "approvals": the pretended spans, each VOICE_S longer, those of one file that touch or overlap joined into one."""
    out = []
    pretended = [{**p, "to_s": round(p["to_s"] + VOICE_S, 1)} for p in pretended]
    for p in sorted(pretended, key=lambda p: (p["file"], p["from_s"], p["to_s"])):
        last = out[-1] if out else None
        if last and last["file"] == p["file"] and p["from_s"] <= last["to_s"] + 1e-6:
            last["to_s"] = max(last["to_s"], p["to_s"])
            last["lines"] = sorted({*last["lines"], p["line"]})
            last["reasons"] += [p["reason"]] if p["reason"] not in last["reasons"] else []
            if p.get("map"):
                last["map"] = True
        else:
            out.append({**{k: p[k] for k in ("file", "from_s", "to_s")}, **({"map": True} if p.get("map") else {}),
                        "lines": [p["line"]], "reasons": [p["reason"]]})
    clock = lambda s: f"{int(s // 60)}:{s % 60:04.1f}"
    return [{**{k: v for k, v in x.items() if k != "reasons"}, "clock": f"{clock(x['from_s'])}-{clock(x['to_s'])}",
             "reason": "; ".join(x["reasons"])} for x in out]


def needs(script, facts, pretended, stops=(), finished=True, repeats=()):
    """What needs.json holds."""
    return {"about": "What you would have to confirm and approve before this Short is made for real. Nothing here is confirmed "
                     "or approved: a preview only pretended it.",
            "title": script.get("title"), "finished": finished, "facts": facts, "approvals": approvals_needed(pretended),
            "stops": list(stops), "repeats": list(repeats)}


def write(out, got):
    import index
    index.write_text(Path(out) / NEEDS_FILE, json.dumps(got, indent=2, ensure_ascii=False) + "\n")


def lines(got):
    """The needs in words, for the screen."""
    out = [f"NEEDS from you before the real render: {len(got['facts'])} fact(s) to confirm, {len(got['approvals'])} span(s) of "
           "seconds to approve"]
    out += [f"  FACT {f['id']} (line {', '.join(map(str, f['lines']))}): \"{f['claim']}\" ({f['reason']})" for f in got["facts"]]
    out += [f"  SECONDS {x['file']} {x['clock']} ({x['from_s']:g}-{x['to_s']:g} s{', a map' if x.get('map') else ''}; line "
            f"{', '.join(map(str, x['lines']))}): {x['reason']}" for x in got["approvals"]]
    return out
