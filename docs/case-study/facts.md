# gta-clipper: facts for a case study

Raw facts only, not the case study. Collected on 2026-12-21 from `main` at `f4b6126` (the merge of PR #81).

**How to read this file**

- Every fact names its proof: a file in this repo, a commit, a PR number, or the command that was run.
- Paths are relative to the repo's root. The owner's data folder sits beside the repo, so it is written `../gta/...`.
- "not found" means the repo, its PRs and its history don't show it. Nothing is rounded up.
- Numbers marked **owner, YouTube Studio** come from the owner's YouTube Studio. They are not in the repo and were not
  checked here.
- Who did what: the owner writes the briefs, makes the decisions, records the footage, confirms the facts and posts every
  Short. Claude Code writes the code. Gemini reviews pull requests read-only. The owner doesn't write code by hand
  (owner's statement; see part 5 for what the repo shows).

## 1. What it does

1. It turns the owner's own PS5 recordings of GTA 6 into YouTube Shorts: the files come off a USB stick, get indexed by a
   local vision model, and wait in a "content bank" of labelled moments. (Proof: `README.md` lines 3-6; `CLAUDE.md`,
   "Today's workflow", step 1; `import_ps5.py`; `bank.py`.)
2. Two kinds of Short come out: a meme Short cut around a moment the owner marked while playing, and an info Short from a
   script whose every fact the owner confirmed. Each is cut, voiced or given the game's own sound, captioned and checked.
   (Proof: `README.md` lines 41-51; `meme_short.py`; `make_short.py`; `CLAUDE.md`, steps 2-3.)
3. A Short that passes every check is marked READY and the owner watches it and uploads it by hand; nothing is uploaded
   automatically, and posting locks its footage so it is never used twice. (Proof: `README.md` line 8; `CLAUDE.md`, step 4;
   `bank.py posted`.)
