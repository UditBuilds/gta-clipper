# The minimap while wanted (Dec 11)

## What was wrong

While the player is wanted, GTA 6's big minimap (the layout of Dec 5 on, profiles/gta6_bigmap.json) is drawn flat blue or
flat red, switching about once a second, and the player arrow is usually in its **light look**: a white disc with a dark
pointer and a thin dark rim. The HUD reader often missed that arrow, so real gameplay was labelled "cutscene" (no
minimap) and blocked. Example: `_20261208133204` 11.0-14.5 s and 16.0-19.0 s (the tow of the police pickup, 2 stars).

The flashing colour was not the cause. The cause is where the reader looked:

- The arrow is at about **(242.0, 994.75)** in the 1920x1080 picture, 1.6 px right of gta6_bigmap's centre (240.4, 994.4).
  Both looks agree: the dark look's dark disc and the light look's white disc span x 230.5-253.5 and 232-252 round
  x 242.0 on every clean sample of 3 recordings (centres.py), and the same in `_133204` before, during and after the
  stars.
- The dark look's test still passes 1.6 px off (its dark disc is big, about 11.5 px). The light look's test reads a
  1 px outline band 9.8-10.8 px from the centre (PR 55): measured round the wrong centre, half of that band lies inside
  the white disc, so it reads 0.49-0.52 dark against 0.5 needed. That is PR 55's "thin margin" (0.54 at the median).
- So the light look was missed on 16% of its samples of Dec 5-9 (12% on the blue or red wanted minimap: 356 of 405 and
  376 of 426 seen; 23% on the ordinary map: 391 of 509), and on nearly all of `_133204`'s wanted seconds, where the band
  came out at 0.49-0.51. Wanted levels made it matter because the game shows the light look then; it already failed at 10.0-12.0 s
  of `_133204`, on the grey map, before the blue starts.

The small layout (gta6.json, to Dec 4) is fine: its light disc is within 0.5 px of its centre, its rim reads 0.75 at the
median, and all 357 light-look samples of 4 Nov recordings pass. Its "cutscenes" next to wanted stars are real: every
one viewed has no minimap on screen (frames below). gta6.json is not changed, so its saved readings stay valid.

## What it looks like (full-size frames)

All in `C:\AI\gta\review\2026-12-11\wanted-minimap\frames\` (name: recording_seconds.jpg). The bottom-left corners of all
24 side by side: `..\_minimap_corners.jpg`; the 31x31 px the reader reads, 6x: `..\contact.png`.

| Frame | What is there | Index on main | Now |
|---|---|---|---|
| 20261208133204_0012.5 | red minimap, light arrow, 2 stars | cutscene | seen |
| 20261208133204_0017.5 | blue minimap, light arrow | cutscene | seen |
| 20261208133204_0041.0 | red minimap, light arrow | cutscene | seen |
| 20261208133204_0220.0 | grey map (not flashing), light arrow, 1 star | cutscene | seen |
| 20261207145438_0222.0, _0238.0 | red minimap, light arrow (with a route) | cutscene | seen |
| 20261209141045_0470.0 | blue minimap, light arrow, clock | cutscene | seen |
| 20261205225617_0026.0 | blue minimap, **dark** arrow (the look varies while wanted) | seen | seen |
| 20261209155223_0251.5 | red minimap, light arrow; the vision model says "menu_map" | seen | seen |
| 20261208133204_0061.0, _0129.0 | the item wheel: no minimap | cutscene | cutscene |
| 20261208133204_0156.5 | no HUD | cutscene | cutscene |
| 20261209155223_0580.0 | the weapon wheel: no minimap | cutscene | cutscene |
| 20261208131318_0010.0, _0022.0 | aiming in the store: the game hides the minimap | cutscene | cutscene |
| 20261119014828_0131/0145/0268/0312/0375 | small layout: repair screen, no HUD, item wheel, clothes shop, no HUD | cutscene | (gta6.json, unchanged) |

## What changed

- **index.py**: a profile's minimap may set `"light_centre": [x, y]` (px, inside its box). The light look's middle, ring
  and outline band are then read round that point; the dark look keeps the profile's centre. Without the key (gta6.json)
  the rule is `LIGHT_ARROW` itself, so its saved hud.json fields are unchanged and nothing is read again. Every threshold
  is kept.
- **profiles/gta6_bigmap.json**: `light_centre` [242.0, 994.75] and `light_edge` [10.0, 11.0]. Chosen offline
  (calib.py) from 9 centres within 0.25 px and 3 bands: all saw the 1,194 light-look samples of sure gameplay and none of
  the 238 sure cutscene/menu/loading samples; this pair has the widest margin, the rim's dark share 0.79 at the median and
  0.76 at the 10th percentile (was 0.54 and 0.49).
- **bank.py**: `build --reindex-all-since DAY` indexes again every GTA 6 recording of DAY on, read with the HUD or not
  (`--reindex-nohud-since` only takes the NO-HUD ones). Same copies first, same layout order.
- **Tests**: testdata/gta6_bigmap_minimap_crops.json (29 real 31x31 crops: wanted light look on blue, red and grey, the
  dark look, the store's aiming seconds, sure cutscenes/menus/loading, and the 6 real frames nearest to the rule) and 4
  indextest checks; banktest checks `--reindex-all-since`.

## No new false sightings

Read with index.minimap_seen itself, gta6_bigmap as on main vs now (falsecheck.py, falsecheck.txt):

| Samples (half seconds) | Count | Minimap seen, main | Now |
|---|---|---|---|
| Dec 5-9, the vision model sure it is a cutscene, menu or loading screen | 358 | 56 | 56 (0 new) |
| Nov, every sample, read in the big layout's box (no big arrow is ever there) | 10,222 | 2 | 2 (0 new) |
| The 23 real no-minimap crops of testdata/gta6_minimap_crops.json, in the big box | 23 | 0 | 0 |
| Dec 5-9, the vision model sure it is gameplay | 15,077 | 9,172 | 9,391 (+219) |

The 56 are the same samples before and after; the one viewed (`_155223` 251.5 s) is the model calling a real red
minimap a menu. The same check on what the re-index really wrote (the 21 HUD recordings' hud.json before and after, the
before files made with main's rule): samples inside sure cutscene/menu/loading sheets with the minimap seen 45 of 190
before and after (0 new); inside sure gameplay sheets 7,823 -> 8,042 of 10,043 (+219 half seconds, about 110 s). Inside the index's HUD-made "cutscene" stretches of the 18 gta6_bigmap recordings, 2,315 samples: the
minimap is now seen on 356 (main: 223; a stretch keeps 0.5 s of padding, so some were seen before too); `_133204` 77 of 90 (main: 26), `_145438` 36 of 543, `_141045` 40 of 470. The rest
are real: menus, wheels, aiming, the map, talks.

## Re-index (Dec 11, owner-authorised)

`bank.py build --reindex-all-since 2026-12-01 --no-index` with Ollama on (every vision answer came from the cache;
`--no-index` so a recording imported meanwhile is not picked up half-copied): the 31 GTA 6 recordings of Dec 5-9
(130 min) in 23.8 min (13:56-14:20), bank build included. Copies first: `C:\AI\gta\bank\backups\20261211-135626` (the
tool's) and `C:\AI\gta\review\2026-12-11\wanted-minimap\before-reindex` (the bank, library.json, the 31 recordings'
index files and the owner's records). 21 recordings with the HUD (all gta6_bigmap), 10 NO-HUD: the same split as Dec 10.

Cutscene seconds, all 31: **1,187.7 -> 1,097.2 (-90.5 s)**; none rose. The changes:

| Recording | Before | After |
|---|---:|---:|
| _20261208133204 | 45.0 | 8.5 |
| _20261207145438 | 283.6 | 268.1 |
| _20261206150009 | 17.5 | 3.0 |
| _20261209141045 | 235.0 | 226.0 |
| _20261205123838 | 6.5 | 0.0 |
| _20261206145657 | 168.6 | 163.1 |
| _20261207123500 | 12.0 | 9.0 |

`_133204` 0-21 s is now driving 0-12.5 and chase 12.5-36 (was cutscene 11-14.5 and 16-19). `_131318` 0-32 s is still
cutscene (aiming in the store: real). The bank: 1,133 -> 1,140 moments (77 recordings); every status still agrees with
`_used_footage.json`, which was not written (posted and rejected footage stays locked; the new chase moment on Part 2's
posted seconds of `_133204` is "posted"). Full table: `C:\AI\gta\review\2026-12-11\wanted-minimap\compare.md`.

To go back: copy the files in `C:\AI\gta\bank\backups\20261211-135626` over the live ones (library\<recording>\index.json
and hud.json, library.json, content_bank.json, bank.html).
