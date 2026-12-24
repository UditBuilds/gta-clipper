"""Where somebody offers, bets, asks, threatens, orders or gives a choice (Dec 24): watch.py puts these moments in its first group. It goes by the
speech-to-text in review\\<day>\\<name>\\transcripts (one .json a file; "<stem>.loud.json" is a second listen). A help, not a proof: a machine
heard the words, songs and the radio count too, and what nobody says aloud is missed. Reads only."""
import json
import re

SPAN_S = 30.0        # talk looked at together, from its first word: what is offered and what comes of it
ENOUGH = 4.0         # points: one strong phrase (3) alone isn't enough
NUM = r"(?:\d[\d,\.]*|a|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand|couple(?: of)?|few|some)"
WORDS = {            # kind: [(points, phrases)]
    "money": [
        (3, rf"\$ ?\d|\b{NUM} (?:hundred |thousand |million )?(?:bucks|dollars|grand|k)\b"),
        (2, r"\bhow much\b|\bfor free\b|\bfree of charge\b|\bon the house\b|\bfor sale\b|\bspare (?:some )?change\b|\bany (?:cash|change|money)\b"),
        (1, r"\b(?:cash|money|bucks|dollars|paid|pay|pays|paying|price|cost|costs|cheap|discount|broke|rent|debt|loan|worth|wallet|tip|fee|refund)\b")],
    "offer": [
        (3, r"\bwith your name on it\b|\b(?:grab|have|take|got) (?:some|something|one|a \w+) if you want\b|"
         r"\b(?:you should|come|gotta|you can) (?:stop|come|swing|drop) (?:by|over|in)\b|\bcome to my\b|\byou can be (?:my|the|our)\b|"
         r"\b(?:wanna|want to) (?:be|see|hear|know) (?:my|in|something|a)\b|\blet me (?:give|pay|buy|get|offer|make|cut|hook) (?:you|it)\b|"
         r"\b(?:got|have) (?:something|a job|some work|a little something|an offer|a proposition) for you\b|\bfirst one(?:'s| is) free\b|"
         r"\bfree sample\b|\blooking for (?:work|a job|a good time|a ride|somebody|someone)\b|"
         r"\bI(?:'ll| will|'d| would|'m gonna| can) (?:give|pay|trade|sell|hook you|cut you|throw in|make it|let you|buy you)\b|"
         r"\bmake (?:you )?an offer\b|\boffer(?:ing|ed)? you\b|\byou want me to\b|"
         r"\b(?:should|shall|can|could) I (?:help|show|tell|give|get|take|drive|bring) you\b"),
        (2, r"\b(?:you |d'you |do you )?(?:want|wanna) (?:to )?(?:buy|make some|make a|earn|try|see something|go for|a ride|some|one|in on|join|hang|party|race|play|smoke|drink)\b|"
         r"\binterest(?:ed)? (?:you )?in\b|\bcan I (?:interest|offer|get you|buy|give)\b|\bhow about (?:you|I|we|a)\b|\bwhat (?:do you )?say\b|"
         r"\byou (?:in|down|game)\?|\bcare (?:to|for)\b|\btake it or leave it\b|\b(?:you'd|would you|you) rather\b|\bjoin (?:us|me)\b|\ball yours\b|"
         r"\bhelp yourself\b|\btake one\b|\bwant (?:some|one|it|this|in)\?|\bcome (?:with me|inside|on in|party|see)\b|"
         r"\byou look like (?:a|the|you)\b|\bif you(?:'re| are) interested\b")],
    "deal": [
        (3, r"\b(?:it's a|got a|have a|make a|cut a|a) deal\b|\bdeal\?|\bcut you in\b|\bfifty[- ]fifty\b|\b50[/ -]50\b|\bsplit (?:it|the)\b|"
         r"\bin (?:return|exchange)\b|\btrade you\b|\bshake on\b|\bon one condition\b")],
    "bet": [
        (3, r"\bsays (?:you|I|he|she|we) (?:can't|can|won't|don't|will)\b|\b(?:wanna|want to|I'll) bet\b|"
         r"\bbet you \w+ (?:bucks|dollars|hundred|thousand|can't|won't)\b|\bdouble or nothing\b|\bI dare you\b|\bdare you\b|\bwager\b|"
         r"\bplace your bets?\b"),
        (2, r"\bbets?\b|\bbetting\b|\brace me\b|\bodds\b|\bprove it\b|\bchallenge\b|\bbeat me\b|\bthink you can\b|"
         r"\byou can't (?:beat|do|even|hit|catch|take|knock)\b")],
    "favour": [
        (3, r"\bI need you to (?:give|get|bring|take|find|help|do|go|listen|hold|drive|pick)\b|"
         r"\b(?:can|could|would|will) you (?:run|go|grab|fetch|bring|pick|find|deliver|carry|fix|follow|cover|distract|lend|spot)\b|"
         r"\bdo you have what I\b|\bwhat I asked for\b|\b(?:grab|get|bring|fetch) (?:me )?(?:a|some|the) .{1,30} for me\b|"
         r"\byou(?:'ll| will)? have to .{1,40} first\b|\bnot .{1,30} until (?:he|she|you|they|I)\b|\bmake yourself useful\b|\bwill you help\b|"
         r"\bhelp (?:a |me )?(?:feller|fella|stranger|sister|dude|me out)\b|\bcan I (?:borrow|get a ride|ask you)\b|"
         r"\bI need (?:someone|somebody|a favor|your help)\b|\b(?:let me|need to|could I|I need a) borrow\b|\b(?:do|doing) me (?:a|one|this)\b|"
         r"\b(?:need|want|ask)(?: you)? (?:a|for a|one) favou?r\b|\bgive me a (?:ride|lift|hand)\b|"
         r"\b(?:need|want) a (?:ride|lift|hand|driver|partner)\b|\bhelp a (?:brother|guy|girl|lady|man)\b|"
         r"\bcould you (?:do|help|give|take|get|drive|hold|watch)\b"),
        (2, r"\bfavou?r\b|\bneed (?:your|some|a little|you to) \w+|\bcan you (?:help|do|get|take|give|drive|watch|hold|move|please|spare|just)\b|"
         r"\bwould you (?:mind|please|help)\b|\bhelp me out\b|\bdrop me\b|\btake me (?:to|home)\b|\bI need you to\b")],
    "reward": [
        (3, r"\brewards?\b|\bbounty\b|\bworth your (?:while|time)\b|\bfor your (?:trouble|help|time)\b|\b(?:as a|by way of) thanks?\b|"
         r"\bowe you (?:one|big)\b|\btake this\b|\bhere,? (?:take|have)\b|\bkeep the change\b|\bit's yours\b|\byou(?:'ve)? earned\b")],
    "choice": [
        (3, r"\bwhich (?:one )?(?:do|would|will|did) you (?:want|like|rather|prefer|choose|pick)\b|\bwhat(?:'ll| will) it be\b|\byes or no\b|"
         r"\b(?:heads|left) or (?:tails|right)\b|\byour (?:call|choice)\b|\bup to you\b|\bpick (?:one|a|your)\b|\bchoose\b|\btake your pick\b|"
         r"\bwhich one\b|\b(?:either|cash) .{1,40}\bor\b|\byou can (?:have|take|get) .{1,50}\bor\b|\bthe (?:money|cash) or\b")],
    "threat": [
        (3, r"\b(?:tell|show) me (?:where|who|what|how|everything)\b|\bjust be cool\b|\bdon't (?:shoot|hurt|kill) (?:me|us)\b|\bthat's all I know\b|"
         r"\bstart talking\b|\btalk or\b|\bput (?:the|that|your) (?:gun|weapon|hands)\b|\bhands up\b|\byou don't want (?:to|no|any)\b|\bpay up\b|"
         r"\bor (?:I'll|I will|I'm gonna|else|I swear|you(?:'re| are|'ll) (?:dead|gonna|going|getting))\b|\bunless you\b|"
         r"\bgive me (?:your|the|all|that|my)\b|\bhand (?:it|that|them|the) ?\w* ?over\b|\bdon't make me\b|\blast (?:chance|warning)\b|"
         r"\b(?:on|to) (?:the count of )?three\b|\byou (?:got|have) \w+ seconds\b"),
        (2, r"\bif you (?:don't|do not|ever|want|give|help|can|let|tell|come|touch|move)\b|\bget (?:out of|off) my\b")],
    "order": [
        (3, r"\byou need (?:a |an |my |our )?(?:\w+ )?(?:permission|permit|warrant|licen[sc]e|ticket)\b|\byou(?:'re| are) not allowed\b|"
         r"\byou can't (?:be (?:in )?here|film|park|come in|go in)\b|\b(?:stop|quit) (?:filming|recording|following)\b"),
        (2, r"\b(?:back|step) (?:up|off|away|back)\b|\bget (?:back|away from)\b|\bstay (?:back|away|out)\b|\bmove along\b")],
}
WORDS = {kind: [(points, re.compile(words, re.IGNORECASE)) for points, words in rows] for kind, rows in WORDS.items()}


def score(text):
    """How much somebody offers, asks or threatens in this talk: each phrase once, 6 points at most a kind, 1.5 for each kind more. Money
    alone is only a price: 0 unless another kind speaks too."""
    got = {}
    for kind, rows in WORDS.items():
        said = {m.group(0).lower(): points for points, words in reversed(rows) for m in words.finditer(text)}
        if said:
            got[kind] = min(sum(said.values()), 6)
    return sum(got.values()) + 1.5 * (len(got) - 1) if set(got) - {"money"} else 0


def heard(root):
    """{file stem: [(from_s, score)]}: the SPAN_S of talk from each sentence on (every 10 s of a long one). Files of another shape are passed over."""
    out = {}
    for path in sorted(root.glob("review/????-??-??/*/transcripts/*.json")):
        try:
            said = [[(float(w[0]), str(w[2])) for w in s.get("words") or [(s["a"], s["b"], s["text"])]]
                    for s in json.loads(path.read_text(encoding="utf-8"))["segments"]]
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue
        starts = [a for s in said for n, (a, _) in enumerate(s) if not n or int(a - s[0][0]) // 10 > int(s[n - 1][0] - s[0][0]) // 10]
        words = [w for s in said for w in s]
        out.setdefault(path.stem.removesuffix(".loud"), []).extend(
            (a, score(" ".join(w for t, w in words if a <= t < a + SPAN_S))) for a in starts)
    return out


def ask_near(m, places):
    """(score, from_s) of a bank moment's strongest talk: it begins at most SPAN_S before the moment, as an offer comes before what happens."""
    near = [(s, a) for a, s in places.get(m["video"], ()) if s and a < m["end_s"] and m["start_s"] < a + SPAN_S]
    return max(near, key=lambda x: (x[0], -x[1]), default=(0, None))
