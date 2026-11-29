# GTA 6 mini-eval (Nov 29, 2026)

Two small measurements of GTA 6 parts of the pipeline, made from data the repo already had. **Both are dev-set
regression checks, not held-out tests.** Each set is the one the code was tuned on, so "now" scores 100 % by
construction. What the numbers do show is how big each bug was before its fix, and how much margin the fix has. They
are not comparable to the [pre-registered GTA V held-out test](BASELINE.md#v8-the-one-time-held-out-test-2026-10-24),
and they make no claim about new footage.

```powershell
.\.venv\Scripts\python.exe eval\gta6_mini_eval.py            # both parts; (a) needs the owner's recordings in C:\AI\gta\input
.\.venv\Scripts\python.exe eval\gta6_mini_eval.py --part b   # (b) only: no footage needed
.\.venv\Scripts\python.exe eval\gta6_mini_eval.py --json     # every frame and sentence, as JSON
```

The script reads its labels from the checks themselves (calibtest's and banktest's source), so the eval and the tests
can't drift apart. It reads recordings and git history and writes nothing. Part (a) takes about 7 s.

## (a) The wanted-star reader and the security-camera icon

During a GTA 6 robbery with no star lit, a red security-camera icon sits where the last wanted star goes. On a light wall
its dark rim passed the reader's outline test, so `clip.gta6_star_count` (which `index.py`'s HUD reading also uses) saw
1 star. The fix (commit `0a1577f`, Nov 28) added one rule, `red_edge`: a slot whose edge band is at least 0.3 strong red
is a red disc, not a star.

The frames: the 27 that calibtest's `gta6_stars_on_real_frames_and_the_robbery_camera_icon` uses, from 9 of the owner's
GTA 6 recordings, one decoded frame each through clip.py's own HUD filter, counted by eye. 12 frames show the camera
icon in two pawn-shop robberies (truth: 0 stars). 15 frames from 7 other recordings show real stars (truth: 1 or 2;
solid red, grey outline, white, white outline). "Before" is today's reader with `red_edge` switched off, which is all
the fix changed. It reproduces the fix commit's own record: 8 of the 12 icon frames read as 1 star.

| | before the fix | after |
|---|---|---|
| frames with the exact star count | 19 / 27 | 27 / 27 |
| camera icon read as a star (false stars) | 8 / 12 | 0 / 12 |
| real-star frames with the exact count | 15 / 15 | 15 / 15 |
| frames read too high / too low | 8 / 0 | 0 / 0 |

Margin: the icon's edge band measures 0.49-0.53 red, lit stars 0.00-0.15, and the threshold is 0.30.

How far this goes:

- **In-sample.** The 0.3 threshold was chosen on these same 27 frames. After the fix, 27 of 27 is expected. The
  independent parts are the "before" count and the width of the gap the threshold sits in.
- **Small and narrow.** 27 frames, 2 robberies at 2 shops, all with the icon on a light background, and stars of 1 or 2
  only. No night robbery, no 3+ stars, and no other red HUD icons were tested.
- On whole recordings, the fix commit reported: `_131054` went from 10 star steps to 0 and `_132609` from 6 to 2. The 2
  that remain are a real white-outline star at 9:41, checked by eye. Those numbers were measured on Nov 28 and not
  re-run here.

## (b) payoffs.py on its deliberate-break sentences

payoffs.py decides from the vision model's own text whether a moment holds an animal attack or the player taking an
aircraft. A payoff also needs two independent looks to agree (the index line and the safety note), and only this text
step is measured here. The sentences are the labelled lists in banktest's checks. PR 37 wrote one set together with the
first version (`b689ab6`). Its review (G37, Nov 27) wrote the rest to break that version ("nearly attacked", an attack on
a billboard, a plane flying overhead). "First" is the first version's `payoffs.py`, loaded from git; "now" is today's.

| sentence test | sentences (yes / no) | first: precision, recall | now: precision, recall |
|---|---|---|---|
| attack: PR 37's own lines | 5 / 24 | 100 %, 100 % | 100 %, 100 % |
| attack: the review's break lines | 10 / 20 | 29 %, 50 % (5 right, 12 false alarms, 5 missed) | 100 %, 100 % |
| sees the player fly or board an aircraft: review lines | 5 / 8 | 46 %, 100 % (6 false alarms) | 100 %, 100 % |
| on foot going at an aircraft: review lines | 4 / 5 | 44 %, 100 % (5 false alarms) | 100 %, 100 % |

What this shows: the first version's keyword rules were perfect on the lines they were written with, and failed on
another person's wordings. It missed "gets bit by a dog", "the alligator as it attacks" and "pounces". It counted "nearly
attacked", "dodges a shark attack", a billboard, a TV, a hot dog and "flies through the windshield".

How far this goes:

- **Constructed and small.** 72 hand-written sentences, not lines the model wrote about real footage, and no one labelled
  real index lines for this. "Now" is 100 % because the fix was made until these checks passed.
- Only the text step is measured. Two checks must still agree on the same seconds before a moment counts.
- On real data, banktest's `the_real_recordings_have_one_attack_and_one_aircraft` runs the whole rule on the owner's own
  indexes and saved answers of 3 recordings. It finds exactly the 2 events the owner confirmed (the gator attack in
  `_143644`, the airliner taken in `_135610`), and none in the pink jet, the swamp after the gator or the biplane. Those
  recordings are where the rules were made, so that result is in-sample too.

## What a real test would need

New GTA 6 recordings opened only after a written plan, like the GTA V test. For the star reader, frames from them
labelled by the owner (night, more robberies, 3+ stars). For payoffs, the model's own lines on that footage, labelled by
the owner before any rule is changed.
