# Approved seconds and the safety question; 60:00 files (Dec 1 b)

Branch `fix/approved-safety-2026-12-01`. Build freeze: both fixes unblock posting the Scooter Bros Short. Each came with
a check seen failing on the code before it.

## a. Inside approved seconds, the safety question's phone and cutscene answers are flags (make_short.py)

**Why.** Since Dec 1 (docs/cleanup-2026-12-01.md, step 1) a script's `"approved"` seconds let the *index's* "cutscene"
and "phone" labels through. The safety question still blocked its own `phone_screen` and `cutscene` answers there, so the
Scooter Bros app (a phone screen the owner watched) could never be READY. The owner asked for the follow-up offered then.

**What it does** (`make_short.gameplay_checks`):

- A safety sheet with an answer that lies **wholly inside** an approval of its file: its "phone on screen" and
  "cutscene" answers are `FLAG: APPROVED: ... the safety question saw ... inside seconds you approved, so a flag, not a
  block`, naming the approval. As meme mode's `approved_side_encounter` does for "cutscene".
- Still NOT READY there: the safety question's "menu or map" and "loading or black screen", a sheet with no usable
  answer, the never-shown rules (a child near guns, shooting, a body or blood; a body with blood), blood or swearing in
  the first 7 s, the footage locks. Blood after the first 7 s stays a flag, as everywhere.
- Outside approved seconds nothing changes. A sheet that reaches outside an approval (one second of it) blocks as before.
- Nothing in the code checks nudity, with or without an approval (the safety question has no such question). Not built:
  freeze.
- `APPROVED_ONLY`, printed before the render and written to claims.txt, says so. log.json's `"approved"` entry is as before.

**Checks** (shorttest):

- New, seen failing first: `dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags_not_blocks`.
- **Expected value changed by this rule:** `dec1_1_approved_seconds_let_the_index_s_cutscene_and_phone_labels_through_inside_them_only`
  had a safety-question "cutscene" answer inside an approved span as NOT READY. That is now a flag (the new check covers
  it), so the case uses a "menu or map" answer, which must still stop the Short. Nothing else in it changed.

## b. A file of exactly 60:00 is a recording (import_ps5.py)

**Why.** Since Dec 1 a file of exactly 3, 5, 15, 30 or 60 min went to `marked` as a "Save recent gameplay" save. The
owner: 60:00 is a Start New Recording that hit the PS5's 1-hour limit, so it is a recording and goes to `input`.

**What it does:** `RECORDING_LIMIT_S` (3600 s, within 0.5 s) is a recording, alone, holding another file's time, or (in
theory) inside another's; it is no longer in `LONG_SAVES_S`. Unchanged: 3/5/15/30-min files go to `marked`, a lone 30 s
file to `marked`, a lone 15 s or 60 s file to `import-unsure`. The cost: a 60-minute "Save recent gameplay" save, if the
owner ever made one, would go to `input`. Docs: import_ps5.py's docstring, CLAUDE.md, docs/meme-shorts.md.

**Checks** (importtest):

- New, seen failing first: `dec1b_b_a_60_minute_file_is_a_recording_that_hit_the_limit_and_3_to_30_minute_saves_stay_clips`.
- **Expected value changed by this rule:** `dec1_4_a_save_recent_gameplay_length_goes_to_marked_and_a_lone_15_or_60_s_file_stays_unsure`
  had its lone 60:00 file (3600.2 s) as a clip in marked; it is a recording now. Nothing else in it changed.

Counts: shorttest 79, importtest 11; `MINIMUM` quick 670, ci 659. `--quick` 670/670 PASS after this step.

## The Short: "Your PHONE Fixes Wrecked Cars in GTA 6"

Script `examples/2026-12-01-scooter-bros.json`, rendered with this branch's code into
`C:\AI\gta\shorts\2026-12-01-your-phone-fixes-wrecked-cars-in-gta-6\` (`--folder-date 2026-12-01`): **READY**, 19.0 s,
76 words, 12 shots (11 cuts, 5.8 per 10 s, longest 2.3 s). Not posted; `bank.py posted` not run.

- **Facts.** Six own-footage facts, added unverified and confirmed by the owner (`facts.py confirm`):
  own-scooter-bros-crash, -app-repair, -daily-credits, -delivered, -courier-kick-scooter, and own-car-is-a-95-cheetah
  (not in the owner's list; added because "'95" in line 2 counts as a number).
- **Lines.** The owner's five lines, plus "It was badly damaged." (line 2), "Just pick your car and hit repair." (line 3)
  and "Right onto the highway." (line 4), the owner's choice ("confirmed + B"): the five lines alone are 15.2 s at 1.20,
  under the 18 s floor. Whisper on short.mp4 heard all 76 words as written.
- **Title.** "Your PHONE Fixes Wrecked Cars in GTA 6": the title rule needs one or two ALL CAPS words; the owner agreed.
- **Opening.** Payoff first, 1.7 s of 2:55.0: the delivered '95 Cheetah on the highway, the courier beside it, Jason
  running to it. The owner's "roof, then the delivered car" can't be done: payoff first makes the first shot the payoff.
- **Shots** (file seconds of `_20261130131254`, Short seconds): flash 175.0-176.7 (0-1.7); phone home screen
  164.2-165.4 (1.7-2.9); guardrail hit and flip 153.7-155.2, nose to roof 155.9-157.37, Jason crawls out of the wreck
  159.45-160.68 (2.9-7.1); the game's tip "Use the Scooter Bros app ... repair your vehicle." 162.05-163.78 (focus 0.16,
  so the whole tip is in the crop); home, splash, My Vehicles 165.32-167.59 (7.1-11.1); list, then "Repair 2 / 3,
  Credits refresh daily." 167.65-168.95 (11.1-12.4, on screen at "repair credits every day"); the payoff again
  175.0-177.03; Jason on the highway 177.75-179.62 (12.4-16.3); Jason looking down the road after the courier
  179.85-180.98; the car catches up with the courier on his kick scooter 190.6-192.2 (16.3-19.03, the last shot).
- **Flags** (safety.txt): six APPROVED index-label flags and three APPROVED "phone on screen" flags (this branch's fix a),
  all inside the owner's approvals. No blocks: the safety question saw no menu, map, loading screen, gore or swearing
  on any planned second, and nothing never-shown.
- **Known nits.** Line 1's shot and line 3's second shot share 0.08 s of the static home screen (164.20-165.40 and
  165.32-167.59). At the end the courier is medium-sized and clear (teal helmet, kick scooter), not close up.
