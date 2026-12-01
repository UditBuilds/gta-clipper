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
