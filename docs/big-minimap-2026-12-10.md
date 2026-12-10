# GTA 6's big minimap (Dec 10)

## What went wrong

From Dec 5 the owner's GTA 6 minimap is about 40% bigger (it shows a clock too). The player arrow moved, from
(183, 1014.6) to (240.4, 994.4) in the 1920x1080 picture, and is about 1.19 times bigger. profiles/gta6.json looks for
the arrow where it was, so every recording of Dec 5-9 failed the HUD check in the Dec 9 `bank.py build` and was
indexed NO-HUD (gta6_nohud): no wanted-star counts, labels from the vision model alone. The wanted stars did not move.

## What changed

- **profiles/gta6_bigmap.json**: gta6.json with the minimap box and centre moved. The arrow's dark look passes
  gta6.json's own test unchanged. Its light look (a white disc with a thin dark rim) needs its own outline band
  (`"light_edge": [9.8, 10.8]`, read by index.light_rule; every threshold kept). Its notes say how it was measured.
- **library.LAYOUTS** = `{"gta6": ("gta6", "gta6_bigmap")}`: GTA 6's two layouts. The owner may switch the minimap
  back to the small size, so both stay.
- **bank.py**: a new recording whose HUD check fails with one layout is indexed again with the other before NO-HUD.
  The layout the newest recording in the library used is tried first. The log says which layout each recording used,
  or why it went NO-HUD. The bank keeps gta6_bigmap recordings (it used to keep only profiles called gta6 or
  gta6_nohud).
- **The game name**: a GTA 6 recording is GTA 6 whatever its profile is called (meme_short.py asked the safety question
  about "GTA V" for anything not called "gta6"). A footage script's `"profile": "gta6"` also takes gta6_bigmap footage.
- launch.py (/launch) is not changed. index.py's change only acts on a profile that sets `light_edge`.

## The owner's re-scan (once, after the merge)

Start Ollama first: index.py asks it for the model's digest even when every answer is cached.

```powershell
.\.venv\Scripts\python.exe bank.py build --reindex-nohud-since 2026-12-01 --dry-run
.\.venv\Scripts\python.exe bank.py build --reindex-nohud-since 2026-12-01
```

The dry run lists the recordings it would index again (on Dec 10: 31 recordings of Dec 5-9, 130 min) and changes
nothing. The real run first copies content_bank.json, bank.html, library.json and those recordings' index files to
`C:\AI\gta\bank\backups\<time>`. It then indexes each one again with the layouts tried first, then builds the bank.
The vision model's answers come from its cache: its key holds no profile, and all 1,991 sheets were found there on
Dec 10. Posted and rejected footage stays locked: the locks are seconds of a recording in _used_footage.json, which
the re-scan never opens.

Expected, from the read-only check of Dec 10 (`C:\AI\gta\review\2026-12-10\hud-fix\report.md`): 21 of the 31 pass with
gta6_bigmap. The other 10 go NO-HUD again, because the minimap is off screen in most of what the model calls gameplay
there (on foot indoors, side-encounter talk, binoculars, the map).
