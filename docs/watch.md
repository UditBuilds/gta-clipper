# watch.py: from footage to a short list of Short ideas (Dec 23)

In Windows PowerShell, in the repo, with Ollama running:

    .\.venv\Scripts\python.exe watch.py --dry-run     what it would watch, and what it leaves out and why; changes nothing
    .\.venv\Scripts\python.exe watch.py               the whole run; then open C:\AI\gta\review\<day>\watch\ideas.html
    .\.venv\Scripts\python.exe watch.py --clips 4     the same with at most 4 clips
    .\.venv\Scripts\python.exe watch.py --page        only makes the last page again (what you posted since leaves it)

If it stops (quota, a failed call, a closed window, a restart), run the same command again: it goes on, and no clip is watched twice.
Only one watch.py runs at a time, also across midnight.

**What it does**
1. **Chooses and cuts,** at most 75 s of each.
   - One list of your saved clips (`marked`) and the bank's "new" moments, in this order (your call, Dec 24):
     1. **Police and reactions:** police, cop, officer or SWAT is in the bank's text, or the bank calls it a reaction, also where it calls the
        moment a plain drive or crash. With subtitles first; then without; last a drive or a chase without subtitles.
        **Somebody offers, bets, asks, threatens or gives a choice** (Dec 24 b, `asks.py`): these moments are in this group too, the strongest talk
        first, two of them for each one of the others. Such a clip starts where the talk does. Only files with a transcript in
        `review\<day>\<name>\transcripts` have it; it goes by a machine's words, so a song or the radio can get in.
     2. **Your other saves,** newest first.
     3. **The bank's other moments.**
     4. **Last:** what repeats a posted topic, also with police in it, and plain crashes and drives, saved or not. A topic that fits more than
        1 % of the bank's new moments ("wanted stars", "stand in the road") is too broad to hold anything back; the page still says "May
        repeat". A moment whose text only says that somebody drives is a plain drive.
   - **One place a run is for your newest save** (your call, Dec 24) that is free: no second of it was watched, it isn't taken (posted, rejected,
     a draft shows it) and it doesn't repeat a posted topic. A plain drive isn't a repeat. It is chosen before the others, counts in the limits
     below, and stands where the list has it (so mostly near the end). If there is no such save, the place goes to the next in the list.
     One watched second is enough to lose this place for good (a save of 15 min with 50 s watched can't get it); its other moments still come
     by the list. A save that was posted or rejected in part can still get it, with a part that is free.
   - In a run at most 2 clips of a category and 2 of a recording, your saves counted too. A save that has to wait, or is left out, waits whole:
     the bank's other moments in it don't come in its place.
   - A save of 75 s or less is watched whole. The best bank moment in it that is still free only decides its place in the list.
   - "Subtitles" is what the bank's local model answered. It can take a hint box of the game for speech (1 of the first 10 clips on Dec 24), so
     now and then a silent chase comes early.
   - A save longer than 75 s is cut around its best free moment in the bank, 10 s on each side, one a run: the others stay free for later
     runs. Only a save in which the bank found no moment is watched at its end: the last 75 s before the picture freezes, however long it
     has been frozen.
   - Never a posted, rejected, never-shown or watched second, under any file name of that gameplay, nor a clip a draft already shows for 2 s
     or more (each second counted once, as it is, without a lock's half second of room). A clip whose origin or never-shown seconds aren't
     known is left out.
2. **Gemini watches** (`agy`, 8 clips a call). It gets the brief, the names of your posted topics (`posted_topics.json`) and the titles of the
   drafts (`examples`), the clips and nothing else. No call starts under 40 % of the 5-hour quota; the week is spread over the days to its
   reset; 10 clips a day at most. It may read, list and search inside its own folder. A call whose trace shows anything else (a command, the
   browser, a sub-agent, a file outside its folder) is rejected: none of its notes counts. Only the clips it opened are spent then; the others
   wait for one more call, unless the trace can't show what was opened. A clip goes into 2 calls at most. A call that is rejected, stops or
   ends with an error stops the run: no other call starts, not even to rank, until you run the command again. Notes that such an error came
   after still count.
3. **The picture is checked against the note.** A local model that hasn't seen the note says what 3 frames around the payoff show. If the
   two don't fit, the idea stays on the page with a clear badge: "The picture may not match this note", or "Not checked".
4. **Ranks** what is left: at most 5 ideas, 1 car, 2 of a kind, no payoff under 6, and nothing that Gemini calls already obvious (what nearly
   every GTA player knows). The call that watches also ranks, at its end, so with up to 8 clips there is no second call; if it leaves no
   ranking, the scores decide. Only the notes of two or more calls are ranked by a call of its own (it costs as much as three clips); if
   that call fails, the scores decide, and the next run asks once more, 2 calls at most for the same notes.
   Each idea says what a viewer learns from it. "No good idea today" is a valid answer. An idea that shares
   its words with a posted topic or a draft says "May repeat" and which words; words can't tell meaning, so you decide.

**Yours to change:** `docs/watch-brief.md`, what Gemini is told. The next run uses it.

**MAYBE STORY** means that Gemini or the index saw something of a mission. No tool can tell main story from a side quest: you decide.

**How good is the frame check?** **Not reliable yet.** It caught 18 of 20 notes paired with a wrong clip (the aim: 16 or more), and the one note that
really was wrong. But it also flagged 8 of 48 good notes (the aim: 6 or fewer), so it only warns and never removes an idea (since Dec 23 b).
Measured by `watch_proof.py` on Dec 22's notes. When a prompt (`prompts/watch_*.txt`) or the rule changes, the page says "not reliable yet"
until it is measured again.

**What it keeps:** `C:\AI\gta\watched.json` (every second Gemini has watched; in the nightly backup) and the day's folder. It never changes a recording or a record of yours.

**Tried for real with this brief (Dec 24):** one run, one call, 3 clips (the quota's share of that day), a clean trace. Each note answered "Viewer
takeaway" and "Already obvious?", and the same call wrote `ranking.json`. All three were "already obvious", so that ranking was empty and the page
said "No good idea today". Not tried yet: a watching call that has two or more real ideas to put in order.
