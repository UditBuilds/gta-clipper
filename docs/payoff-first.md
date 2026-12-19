# Payoff first: info Shorts open on the result (Nov 30)

**Dec 19: the flash is on request.** A marked payoff no longer opens the Short by itself: add `"open_on": "payoff"` (the script,
or its series) for everything below. Without it the Short opens on line 1's own shot and the payoff plays where the script has it
([series.md](series.md), section 8).

The owner's rule after Gemini's whole-repo review of Nov 29: **open on the action**. The review said every Short wastes its
first 2-4 s, even the overpass jump. Checked on the posted files before any change (numbers below): **confirmed**. Each
info Short shows the result it promises 23.8-30.4 s in. In the first second the picture moves less than the meme rule 2
bar; only the voice makes it count as alive. The overpass jump (/launch, frozen) spends about 4 s getting out of a truck
and walking before the run starts.

This changes `make_short.py`, the narrated Shorts made from the owner's own footage, only. /launch (frozen), meme Shorts
and `footage_short.py` are unchanged; explainer.py gains two settings that default to what was there before.

## What a script says

The beat whose footage shows the result is marked, and nothing else changes:

```json
{"beat": "full", "file": "input/Grand Theft Auto VI_20261128131054.webm", "at": "2:16.0", "payoff": true}
```

- `"payoff": true`: this shot shows the result the Short promises (the "+11%" notice, the stars gone, driving off
  with no stars). It must be footage (a video file), not a picture or a text card. Exactly one shot is marked. It
  can't be in line 1 (the hook). It may be the Short's last shot: since Nov 30 (D2) the tool then adds the closing
  shot itself (see the ending).
- `"payoff_at"`: the second the result is on screen, when that is later than the shot's own `"at"` (the gym: the
  squat ends at 18:26.0, and the notice is up at 18:28.6).
- `"payoff_focus"`: where the result is across the frame, when it is not where the shot's own `"focus"` points (the
  gym's notice is at the right, 0.88).
- `"payoff_flash_s"` (on the script): how long the opening shows it, 1.5-2.5 s, 2.0 when left out.
- `"closing_s"` (on the script): how long the closing shot the tool adds is, 1.0-2.0 s, 1.5 when left out (D2).

**The hook may say the result** (D1, the owner, Nov 30). "Hooks never reveal the result" is a rule for meme and stunt
Shorts only. An info Short opens on its result and may say it ("the stars vanish", "+11%"). make_short.py never checked
result words. The only check in code was /launch's `cutplan.hook_text_problems`, and it now skips them for a topic
Short (`editortest.d1_an_info_short_may_tell_its_result_and_a_stunt_short_still_may_not`).

These are make_short's own settings; explainer.py never sees them.

## What the Short does

1. **0:00 to 2.0 s: the payoff.** The flash plays the marked footage from `payoff_at` (or `at`), framed on
   `payoff_focus` (or the shot's `focus`), with its own sound if the shot has `"sound": true`. A payoff shown as a
   16:9 card flashes as that card, the whole picture framed, unless `payoff_focus` asks for a full-frame crop (GR#11:
   the cops Short's stars, at the right of its close-up, were cropped off at focus 0.5). explainer.py gives it
   exactly that long (a beat's new `"seconds"`). The hook line is spoken over it. The voice's first word must start
   by 0.3 s: Kokoro's first word is at 0.03-0.06 s in every posted info Short.
2. **Then line 1's own shots**, in the rest of the hook line's time, and **the how-to beats** in the script's order.
3. **The full payoff where the script has it**, near the end, from the shot's own `at`, with its line.
4. **A closing shot, then the loop.** There is no loop ending (`"loop_ending": false`). When the script ends on the
   payoff, the tool adds the closing shot (D2, below).

**The ending, and why.** explainer.py's loop ending shows the first shot again in the last 1.5 s, so the last frame
leads into the first. With a payoff at 0:00 the end would run like this:

- the full payoff;
- the loop ending, which is the payoff's lead-in again;
- after the loop, the payoff at 0:00.

That is the payoff three times in about 4 s, back to back. So, in payoff-first mode:

- **The loop ending is dropped**: the last line keeps its own shots to the end.
- **A closing shot after the payoff**: on the loop, the closing shot runs into the payoff flash, never the payoff into
  the payoff. Until D2 (the owner, Nov 30) the script had to have one. Now, when the script ends on the payoff, the
  tool adds it (`closing_shot`):
  - "Ends on the payoff" means the last shot is the marked payoff, or footage of the same file starting between the
    payoff shot's own `at` and the end of the flash's seconds. The gym's last shot (18:28.6) is the notice itself.
  - The closing shot is `closing_s` (1.5 s; 1.0-2.0) of the same recording. It runs on from where that last shot stops
    (explainer.py's `"follows": true`) and never starts inside the flash's seconds. The log names it
    (`payoff_first.closing`, with the seconds it showed).
  - It is checked after the render like every shot: the index, the footage locks, the bank's never-shown list and the
    safety question (`gameplay_checks`).
  - It never takes the last line's own shots off screen (R2#3, [fixes-2026-11-30b.md](fixes-2026-11-30b.md)). It carries
    `"min_seconds": 1.0`, so explainer.py shortens it, down to 1.0 s, until the line's other shots have 1.0 s each.
    A shot of the last line that still gets no frames is NOT READY (`last_line_problems`). A picture counts as on
    screen only in its own line, so the opening flash no longer stands in for the payoff shot at the end.
  - NOT READY only when there is no such shot: the recording runs out under it (explainer.py would hold its last
    frame), or the last line is too short to give it 1.0 s. The reason says so (`closing_problems`).
  - A script that already ends on another shot gets nothing added.
- **The last shot may not show any of the flash's seconds again** (same footage, overlapping seconds): that is NOT
  READY.
- **The pacing stays what the author tuned**: the flash adds one cut and dropping the loop ending removes one.

Two costs:

- **The last line gets the loop ending's 1.5 s back.** If that leaves a shot up over 3 s, the existing gap check says
  NOT READY, and the author adds a shot.
- **The flash takes 2 s of the hook line.** The gym's hook line is 3.25 s, so its two own shots (the bench and the
  `reps-2.png` card) get about 0.6 s each, too short to read a card. That is a visible warning, not NOT READY: `WARNING:
  payoff first: line 1's ... is up only 0.6 s after the flash`, also in `log.json` (`payoff_first.squeezed`). The
  author's fix: fewer shots in line 1.

**Checked after the render, from its own log.json** (`opening_problems`). Each of these is NOT READY:

- the first shot isn't the payoff;
- the first shot doesn't start at 0:00, or doesn't start from the payoff's second;
- the flash is outside 1.5-2.5 s;
- the first word comes after 0.3 s;
- the Short has a loop ending;
- the last shot repeats the flash's seconds;
- the payoff shot near the end (not the flash) never gets on screen or is up under 1.0 s, or a shot of the last line
  is up under 1.0 s (`on_screen_problems`, Dec 1: until then one frame counted;
  [fixes-2026-12-01.md](fixes-2026-12-01.md)).

## When there is no payoff

A script with no marked shot keeps the old opening (line 1's own shots, the loop ending). It says so, never silently:

- `WARNING: NO PAYOFF BEAT: ...` among the warnings before the render;
- the same warning again just above READY / NOT READY;
- `log.json` gets `"payoff_first": {"used": false, "why": "NO PAYOFF BEAT: ..."}`.

A marking that breaks a rule stops the Short before anything renders, with the reason. Those rules are:

- two payoffs;
- a picture or a text card;
- the hook line;
- the last shot;
- no time;
- a bad flash length or focus;
- `payoff_at` or `payoff_focus` without the payoff.

## What keeps working unchanged

- **The flash is the owner's footage like any shot.** `footage_short.shown_spans` reads it from the log. So the index,
  the footage locks (posted or rejected footage is NOT READY), the bank's never-shown list, the safety question and the
  first-7-s blood and subtitle checks all cover it.
- **A READY Short records its seconds**: "rendered", which locks nothing.
- The captions (v4 white + accent, or the script's style), the voice (`am_puck` at the script's speed), facts only from
  `facts.json` or the footage, and no hashtag in a title: none of these are touched.
- explainer.py's `"seconds"` and `"loop_ending"` default to before. Every existing script renders frame for frame as it
  did, and `testdata/v4_commands.json` (engine v4's pinned commands) is unchanged.

## Review renders (`--review`)

```powershell
.\.venv-tts\Scripts\python.exe make_short.py <script.json> --review C:\AI\gta\review\<day>\payoff-first\<name>-after
.\.venv-tts\Scripts\python.exe make_short.py --compare <...>\<name>-before <...>\<name>-after
```

`--review` renders into a folder that must be inside `C:\AI\gta\review`; any other folder is refused. Every check a real
render runs still runs: a re-render of a posted Short is NOT READY because its footage is posted. It writes
`NOT-POSTABLE.txt` and `opening.json` (the numbers below). It records nothing, even when READY: no footage lock, no
`_used_footage.json`, no `_used_media.json`, no `posted_topics.json`, nothing in the bank.

Its safety answers are cached in the review folder (`_safety_cache`), never in the library's cache. A real render's
safety question writes new answers to `C:\AI\gta\library\_cache`; a review render must write nothing outside its folder.
So a review render asks Ollama afresh for every look: a few minutes more each.

Outside its folder it writes only temporary files (deleted when it ends) and heavy.py's lock. Real renders have no way to
skip a check.

`--compare` puts two review renders side by side in `<name>-opening-compare.txt`. It finds the "before" payoff by the
"after" script's marking.

## Before and after

The before/after renders need the recordings in `C:\AI\gta\input`. This session was told never to read that folder,
because the owner was copying files into it. So they were **not made**. `C:\AI\gta\review\2026-11-30\payoff-first\run.ps1`
makes all six in one go. The "after" scripts are in `examples/payoff-first/`: each is the posted script plus the marking
(cops: plus its end pill's handle, below),
nothing else.

**Before, measured on the posted files** (`opening_numbers` on each `short.mp4` and its `log.json`). "First second" is
meme rule 2 measured: the picture change of the busiest 0.2 s of second 1, against what it needs.

| Short | payoff on screen at | first word | first second | first shot |
|---|---|---|---|---|
| gym (Strength Workout +11%) | 23.8 s of 27.4 | 0.029 s | 2.27 vs 3.56: alive by the voice only | the bench at 17:12, 1.6 s |
| robbery (driving off, no stars; the posted 10b draft) | 25.7 s of 30.4 | 0.054 s | 5.19 vs 5.44: the voice only | walking up at 0:08.5, 2.4 s |
| cops (the stars vanish) | 30.4 s of 35.1 | 0.058 s | 5.83 vs 6.81: the voice only | driving at 0:01.5, 3.0 s |

**After**, by construction and proved on real frames by `explainertest.payoff_first_opens_on_the_payoff_on_real_frames`
(Kokoro, explainer.py and ffmpeg on a made-up recording, red that turns green at 40 s):

- the payoff on screen at **0.0 s** for 2.0 s (the frame at 0.5 s is the green payoff, at 2.6 s line 1's red shot);
- the first word at 0.029 s;
- no loop ending; v4 captions; READY.

The real pairs' numbers come from run.ps1.

**The gym, re-rendered with D2 (Nov 30, after the gym Short's footage was locked as posted):**
`C:\AI\gta\review\2026-11-30\payoff-first\gym-after-d2`, from `examples/payoff-first/gym-after.json` unchanged.

- **The closing shot:** the tool added 1.5 s of `_123932` at 1110.633-1112.133 s. That runs on from the last shot
  (18:28.6 = 1108.6 s, up 2.033 s) and starts after the flash's seconds (1108.6-1110.6). On the frames, the camera pans
  across the gym after the set. The "+11%" notice is still up at its start and gone by its last frame.
- **Pacing:** the longest gap is now 2.3 s (it was 3.5 s, over the 3 s limit), and the last shot no longer repeats the
  flash. 27.4 s long; the payoff on screen at 0.0 s; the first word at 0.029 s; the first second passes rule 2 on
  picture and sound.
- **Still NOT READY, for two reasons, neither from D2:**
  - posted footage (9 shots): the gym Short's footage is locked since step 5;
  - "not clean footage in the index" (10 shots, the closing one too): the index labels 994.0-1156.5 s of `_123932`, the
    whole gym session, "cutscene". The first gym-after render had the same reasons.
  - That label is most likely a false cutscene (the workout view). Only the owner can say. Re-indexing was off-limits,
    and make_short has no per-script approval for it (meme mode's `approved_side_encounter` is the nearest).
- The squeezed-hook WARNING stays (bench and `reps-2.png`, 0.6 s each).

**Expected verdicts of the "after" renders** (written before D2: the gym's two expected reasons below are fixed now).

- **gym: NOT READY, for two real reasons.**
  - Its posted last shot (18:28.6, the notice) *is* the payoff, so the loop would run payoff into payoff.
  - With no loop ending, that shot stays up 3.5 s (the gap limit is 3 s).
  - To post it, end line 8 on another shot (the owner's pick).
- **robbery and cops**: their posted endings already close on another shot (the smoke-shop payout; driving at 2:25).
- **cops, both renders**: the posted script's end pill says `@NeonGetaway`. explainer.py has refused that handle since
  Nov 26, so the posted script can't render as it is. `examples/payoff-first/cops-before.json` is the posted script with
  only the handle corrected, and `cops-after.json` is that plus the marking. It was rendered on Nov 19, so other rules
  added since may stop it too; that can't be checked without its footage.
- **All six** say NOT READY anyway, because a re-render of a posted Short shows posted footage. The gym Short has no
  posted entry in `_used_footage.json`, so its re-render isn't blocked by that.

## Checks

- **shorttest** (9):
  - `payoff_first_opens_on_the_payoff_and_ends_without_the_loop_ending`
  - `a_review_render_keeps_its_safety_answers_in_its_own_folder`
  - `a_hook_line_squeezed_by_the_flash_is_warned_about_not_stopped`
  - `a_script_with_no_payoff_keeps_the_old_opening_and_says_so_loudly`
  - `a_payoff_marking_that_breaks_a_rule_stops_the_short_before_the_render`
  - `a_payoff_first_render_that_does_not_open_on_the_payoff_is_not_ready`
  - `the_flash_can_frame_the_result_and_the_last_shot_never_repeats_it`
  - `the_opening_flash_is_checked_like_every_other_second_of_footage` (a guard: it passes on the old code too)
  - `a_review_render_writes_only_its_own_folder_and_records_nothing`
- **explainertest** (2): `a_shot_with_fixed_seconds_gets_exactly_them_and_the_loop_ending_can_be_left_out` (quick) and
  `payoff_first_opens_on_the_payoff_on_real_frames` (full, Kokoro).
- Every one but the guard failed on the code before the change.
