# Factory plan: from footage to "post or skip" (Dec 22, 2026)

A plan only; nothing here is built. The goal: one command from new footage to a few previews, and one review a day for the owner. Numbers are
from today's test (`C:\AI\gta\review\2026-12-22\factory\runlog.md`).

## 1. The steps today

| Step | Done by | By hand today |
|---|---|---|
| Copy from the PS5 stick | `import_ps5.py` | the owner runs it; clips it can't place wait in `import-unsure` |
| Index the new files | `bank.py build --only` | choosing the files; moving clips out of `import-unsure`; a file under 15 s is refused (tonight's was 14.6 s) |
| Choose 48 clips, cut them | `pool.py` (scratch, not in the repo) | the whole list of files and seconds |
| Gemini watches, writes notes | `agy_batch.sh` (scratch) | each prompt, each start, reading the quota |
| Check the notes against frames | nothing | all of it |
| Pick the Shorts | Gemini's top 10 | the final choice, and the search for repeats |
| Draft script, facts, framing | `cut_pack.py`, `make_short.py --check` | all the writing, by Claude and 3 helpers |
| Render previews | `make_short.py`, through `review_if_approved.py` (scratch) | the list of pretend approvals |
| Check: a fresh helper, then Gemini as a stranger | `checkpack.sh` (scratch) | the brief, the fixes, the report |

The scratch scripts did real work and are not in the repo. That is the first thing to fix.

## 2. Where the owner is needed

Today he moves unsure clips, confirms facts by ID, approves seconds, watches, uploads, and runs `bank.py posted`.

**The change: one page a day.** For each preview it shows the video, the title, each fact in plain words beside its frame, and the seconds to
approve with their reason. His answer is **post**, **skip**, or "post, but this fact is wrong".

- **post** confirms exactly the facts and approves exactly the seconds shown for that Short, then makes the real render.
- A fact he strikes out stops that Short. **skip** changes nothing: the footage stays free.
- Still his alone: the final look, the upload, and pasting the link so the footage gets locked.

## 3. Gemini budget

| Measured | 5-hour quota | Week |
|---|---|---|
| Watching 49 clips (7 calls, one also ranked) | 160 %: about 3.3 % a clip | 41 %: about 0.84 % a clip |
| A batch of 8 | 21-35 % | 5-9 % |
| Ranking all notes, one call | 10 % | 2 % |
| Six finished Shorts as a stranger, one call | 10 % | 2 % |

- **One 5-hour window:** about 24 clips (3 batches), with little left over.
- **One week:** about 120 clips if it only watched; about 85 with a ranking and a stranger check every day (4 % a day).
- **So plan 10 clips a day.** That uses about 87 % of the week and leaves the rest for repeats.
- **This week is tighter:** 54 % is left until Dec 29, so about 4 clips a day.
- **Which clips:** (1) new saved clips, because the owner pressed save for a reason; (2) the bank's best new moments with a payoff; (3) never a
  whole recording. Cut to 60 s or less. Leave out before Gemini: locked, rejected, never-shown, missions, already drafted, already watched.

## 4. Today's mistakes, and what would have caught each

| Mistake | The check |
|---|---|
| A hard blur block over most of film-the-cops; both checkers missed it | A rule: a blurred subtitle band without `"tighter"` stops the preview. The checker gets phone-size frames (720 px, not 270) and the question "is any part blurred, flat or black?" |
| Lucia's line given to the man at the car | Every quoted line keeps the picture of its subtitle. A second reader writes down the speaker's name from that picture alone; a difference stops it |
| "I FILMED The Cops In GTA 6 And They Got MAD" | For the title and each line, the checker names the second that proves it. "Because", "made" or "got" with no such second is rewritten as "this, then this" |
| Gemini's no. 3 pick was already a finished draft from Dec 18 | Before drafting, compare its seconds and its idea with every script in `examples`, the open PRs and `posted_topics.json` |
| Gemini described a chase that is in no clip | Three frames at the payoff second go to a reader who has not seen the note: "what happens here?" If they disagree, the clip is watched again or dropped |

Tonight adds one: in the old Part 4 the car's hood flying off passed for the driver. The same three-frame check covers it.

## 5. Build order: three small PRs

**PR 1, `watch`: footage to a ranked list.** Chooses clips by the rules above, cuts them, runs Gemini in batches, checks the notes against frames.
Useful alone: a list of ideas every morning. Its tests must prove:
- a locked, rejected or never-shown second never gets in, and no recording is changed;
- no batch starts with under 40 % of the 5-hour quota left (one cost 35 %), and a stopped run goes on without watching a clip twice;
- a note that disagrees with its frames is not ranked. (The tests use a pretend Gemini: no quota is spent.)

**PR 2, `check`: a script to a checked preview.** Moves the preview render into the repo and adds the checks of section 4, plus black bars, the red
"wasted" screen, and shots that run over a camera cut. Useful alone for every Short. Its tests must prove:
- each of today's five mistakes, rebuilt in small, is caught, and a good script passes;
- a pretend approval can never reach a script, `facts.json` or a folder that can be posted.

**PR 3, `review`: the page and the answer.** Then one command runs all three. Its tests must prove:
- without "post", nothing is confirmed, approved or rendered for real;
- an answer for an older version of a script is refused;
- it never uploads, and never locks footage without a link.

Writing the script stays with Claude, between `watch` and `check`. The one Short posted today was the owner's own script.

## 6. Unsure about

- **Can AI judge at all?** Gemini and the checker put the same Short last and second. Keep the owner's answers and YouTube's numbers beside their
  scores, and look again after about 20 Shorts.
- **Is one "post" enough care for the facts?** It is quick, so it is easy to click through. He may want a tick for each fact.
- **The quota numbers are one day's**, and Google can change the limit.
- **Main story or side quest** is still a guess for every tool here. Only the owner knows.
- **Some days may give nothing.** 8 of 48 clips passed the brief, so 10 a day may give 1 or 2 ideas.
