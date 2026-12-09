# Event memes: plan (Dec 9, 2026)

The owner decided on Dec 9 to add a third meme kind, `"event"`: one escalating NPC encounter, 40-70 s long. "gag" and
"dialogue" and their 8 rules stay exactly as they are. Source: docs/post-freeze-plan-2026-12-07.md, section (f).

## The spec

```json
{"recording": "Grand Theft Auto VI_...", "kind": "event", "from_s": 50.0, "to_s": 98.0,
 "parts": [{"from_s": 50.0, "to_s": 64.0},
           {"from_s": 64.0, "to_s": 82.0, "speed": 3},
           {"from_s": 82.0, "to_s": 95.0},
           {"from_s": 93.5, "to_s": 95.0, "speed": 0.5, "replay": true},
           {"from_s": 95.0, "to_s": 98.0, "zoom": 1.2, "hold_s": 0.4}],
 "cold_open": {"from_s": 93.8, "to_s": 94.8},
 "motion_s": 50.2, "punchline_s": 94.0, "reaction_end_s": 97.0, "heard": [...], "layout": "letterbox", "focus": [0.5, 0.5],
 "captions": [...], "star": 0, "swap": null, "music": null, "title": "..."}
```

The Short is 1 + 14 + 6 + 13 + 3 + 3 + 0.4 = 40.4 s: the cold open, 14 s at 1x, 18 s at 3x (6 s, silent), 13 s at 1x,
the payoff again at 0.5x (3 s), and the reaction zoomed with a 0.4 s freeze. It ends 1.4 s after the reaction.

- `from_s` and `to_s` are the first part's start and the last part's end. bank.py's `meme_entry` locks
  `from_s`-`to_s` when the owner posts, so every part, the cold open and the replay are locked with no change to bank.py.
  The cut stretches between parts are locked too: claiming more is safe.
- `parts`, in recording seconds:
  - `speed`: 1 (default), 0.5 (slow-mo) or 2-4 (fast-forward);
  - `zoom`: 1.0 (default) to 1.35, toward `focus`;
  - `hold_s`: 0 (default) to 1.0, a freeze on the part's last frame.
  - The parts are in time order and never overlap.
  - Each part plays a whole number of frames, rounded down, so it never shows a frame past its own `to_s`.
- One part may be `"replay": true`:
  - it plays at 0.5x;
  - it re-shows seconds that earlier parts showed, including seconds of the part just before it;
  - there is at most one.
- `cold_open`: 0.5-1.5 s, shown at 0:00 at 1x with its sound. Its seconds must be shown again later by a 1x or 0.5x
  part (the payoff in full).
- `edit` stays null: an event's edits are its parts.

## Sound

- A 1x part keeps the game's sound.
- A slow part's sound is slowed an octave down (as the replay is today).
- A fast part is silent, and may never cover a line in `heard`.
- A held frame is silent.
- The music bed ducks under every showing of a heard line: the cold open, slow parts (twice as long) and the replay.

## Rules

- **Event only:**
  - rule 1 is 40-70 s, the event's own hard cap (HARD_CAP_S stays 30);
  - rule 2's "punchline at 2-6 s" is for gags only;
  - rule 6's one-edit limit is replaced by the part limits above.
- **Shared, unchanged:**
  - rule 2: motion by 1.0 s or the first line by 0.5 s, in the Short's own seconds (the cold open counts);
  - rule 3: one caption, the swap after the payoff;
  - rule 4: layout, plus `focus` when a part zooms;
  - rule 5: the sound;
  - rule 7: the hard cut 0.5-1.5 s after the last showing of the punchline or the reaction;
  - rule 8: the title.
- **Rule 9** runs over every second shown:
  - the index is clean;
  - nothing is used, posted or rejected;
  - nothing the bank never shows;
  - the vision model's safety question;
  - the never-shown pairing across parts;
  - blood in the Short's first 7 s, mapped through the cold open and the parts' speeds;
  - the true peak.

  The cut stretches are not looked at: they are not shown.

## What changes in meme_short.py

- New: `event_problems`, `pieces`, `event_timeline`, `event_inputs`, `event_graph`, `event_heard`, `event_series`,
  `shown_spans`, `first_spans`.
- Branches for `kind == "event"` at the top of `problems`, `timeline`, `short_heard`, `short_series`,
  `footage_problems`, `vision_checks` and `render`'s inputs and graph. `key_problems` accepts `parts`/`cold_open` only
  for an event.
- The gag and dialogue code paths run as on main. `KINDS` is untouched, because meme_marked reads it.
- meme.json gains `"shown"` (every piece's real seconds) for events only.

## Risks

- **Locks:** a part showing a frame past `to_s` would be missed by the lock. Play frames are rounded down, and a check
  proves the real shown end is inside what bank.py locks.
- **Safety over a long window:**
  - the first 7 s now include the cold open's payoff (often the violent bit);
  - a child in part 1 and shooting in part 4 must still pair;
  - the looks cover each shown span, not just the first.
- **Gag and dialogue drift:** they are checked against main's meme_short.py, loaded as a second module, on every example
  spec and memetest's specs:
  - `problems`, `timeline`, `graph`, `ass_document`, `short_heard`;
  - render's ffmpeg arguments.
- **Rule 2 measured on an event:** it is approximated per piece. Fast parts are measured at their real frame step,
  slow ones repeated, and holds and fast parts count as silent.
- **The example:** none of the three candidates is indexed (`hear` needs an index), `_230327` sits in `import-unsure`,
  and Ollama is off. The example may stop at `hear`; if it does, the exact message and the index command are reported.

## Tests (memetest; written first and seen failing)

- **Each limit refused when broken:**
  - length 40-70;
  - order and overlap;
  - speed, zoom, hold;
  - cold open length and its re-show;
  - one replay at 0.5x after its seconds;
  - a fast part over a heard line;
  - `from_s`/`to_s` equal to the window;
  - `edit` null;
  - event keys on a gag.
- **The timeline:** exact Short lengths and times, and the shown seconds for slow, fast and held parts. The real
  shown end sits inside bank.py's lock (`bank.meme_entry` on an event's meme.json).
- **Safety:**
  - looks only at shown spans;
  - a phone in a part blocks, a phone in a cut stretch doesn't;
  - blood in the cold open blocks the first 7 s;
  - a child and shooting in different parts pair.
- **Music** ducks under the cold open's, slow parts' and replay's lines.
- **A tiny real render of the graph** (quick):
  - a slow part advances half as fast;
  - a fast part 4x;
  - a hold repeats the exact last frame;
  - the sound is slowed, muted and silent.
- **One 40 s event through `render()`** (full tier).
