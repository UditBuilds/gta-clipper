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
