# Helmet-swap evidence: `_20261130131254`, 9:00 to the end (Dec 4)

Recording: `C:\AI\gta\input\Grand Theft Auto VI_20261130131254.webm`. It is 655.8 s long, so "11:00" means its
end at **10:55.8**. Read only: its size and modified time were the same before and after every step.

**What I looked at** (all in `C:\AI\gta\review\2026-12-04\helmet\`; names are the recording second):
- `frames\` 152 frames, 9:40.0 to 10:55.5, 2 per second (`t0580.0.jpg` ... `t0655.5.jpg`). This is the main set.
- `frames-before\` 9:00 to 9:39, 1 per second, to see how the wanted level started.
- `fine\start` 9:01 to 9:10, 4 per second. `fine\mask-on` 9:06.5 to 9:08.0, `fine\swap` 10:26.8 to 10:29.3 and
  `fine\stars-clear` 10:29.8 to 10:31.0 are every frame (about 60 per second). Times there have 3 decimals.
- `sheets\` labelled contact sheets of all of these (overview, top-right HUD crops, wheel tiles, minimap).
- Gemini's 1 fps frames (`review\2026-12-01\gemini-shots\131254`) only to cross-check: they show the same events.
  Their file `f_N` shows about second N-1 (f_0629 = helmet ON, which I see at 10:28.4; f_0636 = "Clean Getaway",
  which I first see at 10:35.0). One per second can't show the 0.08 s and 0.85 s gaps below.

**Words used here**
- **Stars:** the wanted stars, top right. There were always **two**, drawn as **hollow white outlines**. None was solid in any frame
  I checked: 9:04 to 10:30.3 at 1 to 2 per second, and every frame from 10:29.8 to 10:31.0. I saw no flashing at
  those rates.
- **Head icon:** the red circle with a head in it, under the stars. This is the "suspect icon" in the brief.
- **Gun icon:** the red circle with a pistol, next to it.
- **Item wheel:** the WEAPONS / ITEMS wheel. The game behind it is blurred while it is open.
- **Mask:** Jason visibly wears a **black balaclava**. The wheel's mask tile shows a **red bandana-like icon**, and
  its centre text says "EMPTY / MASKS" whether the tile reads "ON" or "OFF" (9:07.0, 10:27.5). The wheel never
  shows a name for the mask.
- **Helmet:** the wheel calls it "IRIDESCENT GREEN & GOLD / HEADGEAR". On Jason it is a green and gold motocross helmet.

## a. Timeline

"Cops" means police seen in the frame. Before 10:25.0 I saw none in any frame I checked.

| Time (recording s) | Stars | Head icon | Gun icon | Cops in view | Jason | On-screen text |
|---|---|---|---|---|---|---|
| 9:00.0-9:03.75 (540-543.75) | none | off | off | no | Unmasked, in sunglasses, with an SMG, in a back room. He shoots a man in an orange shirt at a back door (9:01.75-9:02.5; ammo 40 -> 34). The man is slumped at the door by 9:03.0 | ammo "40 212" -> "34 212"; an "EXIT" sign over the door |
| 9:04.0 (544.0) | **2 hollow** (first frame; none at 9:03.75) | off | **on** | no | Unmasked, walking in the room | - |
| 9:06.0-9:07.2 (546.0-547.2) | 2 hollow | off | on | no | Item wheel open: "UNSAVED EYEWEAR / EYEWEAR" ("TAKE OFF"), then the mask tile. **Mask tile "OFF" -> "ON" at 9:07.018** | "WEAPONS / ITEMS", "EMPTY / MASKS", "PUT ON" |
| 9:07.685 (547.685) | 2 hollow | **on** (first frame) | on | no | Masked (black balaclava), indoors. The head icon comes 0.67 s after the mask went on | - |
| 9:12-9:17 (552-557) | HUD hidden | - | - | no | The picture turns grey, with some vehicles shown in orange. He walks outside and back in (index: cutscene 9:11.5-9:19.5) | - |
| 9:18-9:31 (558-571) | 2 hollow | on | on | no | Masked, fighting inside the bowling alley. Bodies and blood (bank: never use 9:20-9:31) | "Kingpin Bowling" under the minimap (9:21-9:23) |
| 9:32 (572) | HUD hidden | - | - | no | (index: cutscene 9:31.5-9:34.0) | - |
| 9:33-9:55 (573-595) | 2 hollow | on | on | no | Masked, shooting and picking up cash. Bodies and blood (bank: never use 9:39.75-9:55) | cash counter climbs to "$7,110" (9:54.5) |
| 9:55.5-9:57.0 (595.5-597.0) | HUD hidden | - | - | no | Overhead camera: he picks up a rifle (index: cutscene 9:55.5-9:58.5) | a pickup prompt |
| 9:57.5-10:06.5 (597.5-606.5) | 2 hollow | on | on | no | Masked, walking out through the alley, a hallway and a back room to a door with an exit sign | "$7,110" |
| 10:07.0 (607.0) | 2 hollow | on | on | no | Steps outside into daylight. The **minimap turns blue all over** | "Port Gellhorn" (10:07.5-10:10.0) |
| 10:14.0 (614.0) | 2 hollow | on | on | no | Weapon wheel open for a moment (index: on_foot) | "$202,712", "$6,339", "$7,110" |
| 10:14.5-10:19.5 (614.5-619.5) | 2 hollow | on | on | no | Masked, runs through an overgrown lot to a road | - |
| 10:19.5-10:20.5 (619.5-620.5) | 2 hollow | on | on | no | Gets on a motorbike | "MAIBATSU SANCHEZ" (10:20.5) |
| 10:21.0-10:22.5 (621.0-622.5) | 2 hollow | on | on | no | Wheel open: **"UNARMED / IN HAND"** (10:21.5). The SMG tile has a small red gun badge. He switches to ITEMS (10:22.0) and closes the wheel. **Still masked afterwards** (index: cutscene 10:21.0-10:23.5) | "WEAPONS / ITEMS", "UNARMED", "IN HAND", "PUT ON" |
| 10:23.0-10:24.5 (623.0-624.5) | 2 hollow | on | on | no | Masked, riding along the road | "MAIBATSU SANCHEZ" |
| 10:25.0 (625.0) | 2 hollow | on | on | **yes, far**: a parked white car with flashing red/blue roof lights, far up the road by two trucks | Masked, riding. From 10:25.5 the blue minimap area has a **curved edge just ahead of his arrow** | - |
| 10:26.9-10:27.67 (626.9-627.67) | 2 hollow | on | on | (wheel open) | Item wheel, ITEMS. Mask tile "ON". "DIDIER SACHS CAP / HEADWEAR" is "OFF". The cursor moves to the mask | "PUT ON" |
| **10:27.682** (627.682) | 2 hollow | on | on | (wheel open) | **Mask tile "OFF"** (a small grey head badge shows on it, as at 9:06 when it was off) | "EMPTY / MASKS" |
| 10:28.0 (628.0) | 2 hollow | on | on | (wheel open) | Cursor on the helmet: "OFF", "1 / 2" | "IRIDESCENT GREEN & GOLD / HEADGEAR" |
| **10:28.449** (628.449) | 2 hollow | on | on | (wheel open) | **Helmet tile "ON"** | "WEAR STYLE (1/2)", "TAKE OFF" |
| **10:28.533** (628.533) | 2 hollow | **off** (last seen 10:28.516) | on | (wheel open) | Wheel still open. It closes at 10:28.92-10:28.95 (index: cutscene 10:26.5-10:29.5) | - |
| 10:29.0-10:30.30 (629.0-630.30) | 2 hollow | off | on | yes, far: the same police car far ahead (seen at 10:30.0) | Rides with the green helmet on. Compass bar at the top is **blue**. His arrow is still inside the blue minimap area | - |
| 10:30.318 (630.318) | 2 hollow | off | on | yes, far | In one frame the **blue minimap area jumps away**, leaving his arrow outside it. He didn't ride across its edge | - |
| **10:30.351-10:30.485** | **fading -> gone** at 10:30.485 | off | **fading -> gone** | yes, far | Riding. The **compass bar turns grey at 10:30.351**. The last of the blue area is gone by 10:31.5 | no message |
| 10:31.0 (631.0) | none | off | off | yes, far: a person in a dark uniform (likely an officer) by the trucks ahead | Riding | - |
| 10:32.0-10:32.5 (632.0-632.5) | none | off | off | **yes, close**: the police car parked across the left lanes ahead, "POLICE" on its side, roof light on | Rides toward it and past it | "POLICE" |
| 10:33.0-10:33.5 (633.0-633.5) | none | off | off | **yes, very close**: two officers standing at the left kerb, a few metres from him | Rides straight past them. Nothing changes on the HUD | - |
| 10:35.0-10:38.5 (635.0-638.5) | none | off | off | no | Riding down the road | **"Clean Getaway"** with a small horned-face icon, right of the screen (not there at 10:34.5 or 10:39.0) |
| 10:38.5-10:49.0 (638.5-649.0) | none | off | off | no | Riding | "$202,712", "$6,339", "$7,110" top right; "MAIBATSU SANCHEZ" (to 10:49.0) |
| 10:45.0-10:48.5 (645.0-648.5) | none | off | off | no | Riding into a residential street | **"Lethal"** with a small horned-face icon, right of the screen |
| 10:49.5-10:55.8 (649.5-655.8) | none | off | off | no | Rides along the street and stops at the kerb under a palm (from 10:52). The recording ends | - |

## b. How the wanted level started and how it ended

**Started at 9:04.0** (544.0), with two hollow stars and the gun icon. This was about 1.5 s after Jason, **unmasked** and
in sunglasses, shot a man at a back door (9:01.75-9:02.5). No police were in view, and nothing on screen says why
the stars came. He was inside a mission at "Kingpin Bowling". The **head icon came later, at 9:07.685**, 0.67 s after
he put the **mask on** in the item wheel (9:07.018). So the head icon was not there for the shooting itself. It
appeared once he was masked.

**Ended at 10:30.351-10:30.485** (gone at 10:30.485). The two stars and the gun icon faded out together while he rode
the motorbike with the helmet on, 1.8 s after the head icon had gone (10:28.533). At the same moment, the compass bar
at the top turned from blue to grey (10:30.351). One frame earlier (10:30.318), the blue area on the minimap jumped
away from his arrow. No message came with the clear. "Clean Getaway" appeared 4.5 s later, at 10:35.0. In all, he was
wanted for about 86.5 s, and the head icon was lit for 80.8 s.

## c. Other possible reasons the head icon or the stars cleared

1. **The mask coming off, not the helmet going on** (for the head icon). *For:* the icon came 0.67 s after the mask
   went on (9:07.018 -> 9:07.685). It went 0.85 s after the mask came off (10:27.682 -> 10:28.533). The lags are the
   same size, so the mask alone explains the timing. *Against:* the helmet went on 0.08 s before the icon went
   (10:28.449), so it can't be ruled out either. The Nov 19 recording (`_014828`) also lost its head icon after a cap came
   off (fact own-hud-heat-icons-go, not yet confirmed by the owner).
2. **Line of sight broken.** *Against:* the stars were hollow from start to end and never went solid, so nothing on
   screen shows the police seeing him and then losing him. A police car was in frame far ahead from 10:25.0 (while he
   was still masked and the head icon was lit) and stayed in view through the clear. The HUD did not change when it
   came into view, nor when he passed right by the car and two officers (10:32-10:33.5). This is not supported.
3. **Distance / leaving an area.** *For:* the minimap was blue all over from 10:07.0, after he left the building. From
   10:25.5 that blue area's edge was just ahead of him as he rode away. The stars went 0.03 s after the area jumped off
   his arrow (10:30.318 -> 10:30.351). *Unsure:* the game doesn't say what the blue area is. It may be the police
   search area, but that is a guess. He didn't ride over its edge (it moved in one frame), so I can't tell whether the
   jump caused the clear or was part of it. **This is the strongest other cause.**
4. **Time passing.** About 86.5 s wanted, head icon lit for 80.8 s. One clip can't rule out a timer.
5. **A hiding spot.** *Against:* he was on an open main road in daylight the whole time (10:23-10:30.5). Ruled out.
6. **Changing to a vehicle.** *Against* for the head icon: he got on the motorbike at 10:19.5-10:20.5, and the head
   icon stayed for 8 more seconds. No car icon showed at any point. Its effect on the stars can't be told.
7. **Putting the gun away.** *Against:* "UNARMED / IN HAND" at 10:21.5, yet the gun icon stayed for another 8.9 s.
   It went only with the stars.
8. **The mission.** *Possible:* this was inside a mission (Kingpin Bowling, with a route line on the minimap). The game
   later showed "Clean Getaway" and "Lethal" in the same style, which may be ratings for the job. A scripted end
   can't be ruled out.
9. **Time spent in the wheel.** The item wheel was open for 2 s (10:26.9-10:28.9), with the game blurred behind it. I
   can't tell whether time slows inside it. Probably minor.

## d. What this clip proves and what it does not

**It proves (on screen):**
- While Jason wore the mask, a red head icon was lit under his two stars.
- Within 0.85 s of the mask coming off, and 0.08 s after the helmet went on, that head icon went away. The stars and
  the gun icon stayed.
- 1.8 s later, the stars and the gun icon went too, while he rode with the helmet on.
- Two seconds after that, he rode right past a parked police car and two officers with no stars coming back, and the
  game showed "Clean Getaway".

**It does NOT prove:**
- **That the helmet did anything.** This was not a plain helmet swap. The mask came off 0.77 s before the helmet went
  on, and he wore no helmet before. The head icon's lag after the mask went on (0.67 s) matches its lag after the mask
  came off (0.85 s). Taking the mask off may have been enough.
- **That the swap cleared the stars.** The stars went 1.8 s after the head icon, while the gun icon was still lit.
  Nothing on screen links the two events.
- **That the cops "forgot" him because of a disguise.** The stars never showed the police seeing him (always hollow).
  His last 0.03 s inside the blue minimap area came just before the clear.
- **What "Clean Getaway" means.** It is not explained on screen, and it looks like "Lethal".
- **Anything about outfit or car changes.** The outfit never changed, no hanger or car icon ever showed, and the
  motorbike was taken 8 s before the swap.
- **Anything at 1 star or outside a mission.** This was 2 stars, during a mission.

## e. Candidate shots for a payoff-first Short

"Clean" = inside the index's usable stretches with footage_short's 0.5 s guard. For 9:58.5 onward these are
**9:59.0-10:20.5, 10:24.0-10:26.0 and 10:30.0-10:55.3**.

| # | From-to | What's on screen | Clean |
|---|---|---|---|
| 1 | **10:31.5-10:34.0** (631.5-634.0) | Helmeted Jason, no stars, rides toward and past the parked police car (10:32.0-10:32.5) and two officers at the kerb (10:33.0-10:33.5). Nothing on the HUD changes | **yes** |
| 2 | 10:30.0-10:30.7 (630.0-630.7) | Helmeted Jason riding. Top right: 2 hollow stars and the gun icon fade out (10:30.351-10:30.485), and the compass bar turns grey. Only 0.35 s of stars shows before the fade, and the stars sit at the far top right (x 1690-1890), so they won't share a centred 9:16 crop with Jason. This needs a HUD inset or card | yes |
| 3 | 10:34.5-10:38.5 (634.5-638.5) | Riding. "Clean Getaway" at the right (x about 1590-1760) from 10:35.0, also outside a centred 9:16 crop | yes |
| 4 | 10:24.0-10:26.0 (624.0-626.0) | The "before": masked Jason on the motorbike, 2 hollow stars plus the head and gun icons. The police car shows far ahead from 10:25.0 | yes |
| 5 | 10:07.0-10:10.0 (607.0-610.0) | Another "before": masked Jason with an SMG steps out of the building. Stars and both icons lit. "Port Gellhorn" | yes |
| 6 | 10:27.0-10:28.9 (627.0-628.9) | The swap itself in the item wheel: mask "ON" -> "OFF", helmet "OFF" -> "ON", head icon goes at 10:28.533. The clearest proof | **no**: index says "cutscene" 10:26.5-10:29.5, and the frames show a menu (see below) |
| 7 | 9:07.3-9:08.5 (547.3-548.5) | Masked Jason indoors with 2 hollow stars and the gun icon. The head icon appears at 9:07.685, just after the mask went on | yes (index shootout 9:05.0-9:11.5). The stars appearing at 9:04.0 are not clean (index "cutscene" 5:55-9:05), and the mask going on at 9:06.0-9:07.2 is a menu |

**Best payoff shot: #1, 10:31.5-10:34.0.** Jason in the helmet, with no stars, rides right past a police car and two
officers.

Shot #6 is a menu in the frames, but the index calls it "cutscene". An owner approval would let the index's
"cutscene" label through. The safety question that make_short asks of the frames would still block them if it
answers "menu", because menus block even inside approved seconds. Whether this span may be used is **the owner's
call**. I have not added or suggested an approval.

## f. Draft facts (unconfirmed; only the owner confirms)

Written in the style of the Scooter Bros facts. Times are seconds of `_20261130131254`.

1. `own-helmet-mask-head-icon-on`: "The game shows two hollow wanted stars and a gun icon from 9:04.0 of _131254.
   Jason turns the mask tile ("EMPTY / MASKS") from "OFF" to "ON" in the item wheel at 9:07.0, and a red head icon appears under the stars at 9:07.7."
   Footage 546.5-548.0. Wording: "when I put the mask on, a head icon showed up under my stars".
2. `own-helmet-swap-in-wheel`: "The game shows the item wheel at 10:27.0-10:28.9 of _131254. The mask tile ("EMPTY /
   MASKS") turns from "ON" to "OFF" at 10:27.7, and "IRIDESCENT GREEN & GOLD / HEADGEAR" turns "ON" at 10:28.4." Footage
   627.0-628.9. Wording: "I took the mask off and put a bike helmet on".
3. `own-helmet-head-icon-gone`: "The game shows the red head icon under the wanted stars until 10:28.5 of _131254 and
   gone from 10:28.53, while the two hollow stars and the gun icon stay lit." Footage 627.5-629.5. Wording: "the head
   icon went, but the stars stayed".
4. `own-helmet-stars-fade`: "The game shows the two wanted stars and the gun icon fade out at 10:30.35-10:30.49 of
   _131254 while Jason rides the motorbike with the helmet on. The compass bar at the top turns from blue to grey at
   10:30.35." Footage 629.8-631.0. Wording: "two seconds later my stars were gone".
5. `own-helmet-past-police`: "The game shows Jason in the helmet, with no wanted stars, riding past a parked police
   car (10:32.0-10:32.5 of _131254) and two police officers at the roadside (10:33.0-10:33.5)." Footage 631.5-634.0.
   Wording: "I rode right past the cops".
6. `own-helmet-clean-getaway`: "The game shows the text "Clean Getaway" at the right of the screen at 10:35.0-10:38.5
   of _131254." Footage 634.5-639.0. Wording: "the game called it a clean getaway".
7. `own-helmet-police-car-ahead`: "The game shows a parked police car with flashing roof lights far up the road from
   10:25.0 of _131254, while Jason is still masked and the two hollow stars, the head icon and the gun icon are lit."
   Footage 624.5-626.5. Wording: "a cop car was already up the road".
8. `own-helmet-stars-hollow`: "The game shows the two wanted stars as hollow white outlines in every frame checked
   from 9:04.0 to 10:30.35 of _131254. None is solid." Footage 544.0-630.4. Wording: "my stars stayed hollow the
   whole time".
9. `own-helmet-unarmed-gun-icon`: "The game shows the weapon wheel with "UNARMED / IN HAND" at 10:21.5 of _131254.
   The gun icon under the stars stays lit until 10:30.49." Footage 621.0-631.0. Wording: "putting the gun away didn't
   clear the gun icon".

## Odd or unsure

- **The brief's premise:** "swaps his helmet" is really *mask off, then helmet on*, 0.77 s apart. He had no helmet
  before. Tonight's "helmet only" test is a different set-up from this clip. To tell mask from helmet, a run with
  *mask off and no helmet* would be needed (and this clip was 2 stars, not 1).
- **Hollow stars with a lit head icon** don't fit the reported fact `wanted-hollow-star` ("hollow = reported, but no
  description"). In the Nov 19 recording the stars went from solid red to red outlines. Here they were white outlines
  the whole time. I don't know what the white outline means.
- **"Clean Getaway" and "Lethal"** come in the same style with a horned-face icon, 4.5 s and 14.5 s after the clear.
  They may rate the job rather than the escape. Their meaning isn't shown.
- **The index got these wrong** (from the frames):
  - 10:21.0-10:23.5 and 10:26.5-10:29.5 are labelled "cutscene", but they are the weapon/item wheel (a menu).
  - 9:55.5-9:58.5 "cutscene" is an overhead camera for picking up a rifle.
  - The weapon wheel also opens at 10:14.0, inside an "on_foot" span, and the item wheel at 9:06.0-9:07.2, inside a
    "shootout" span.
  - The vehicle is "bicycle" in the index, but the frames show a motorbike ("MAIBATSU SANCHEZ").
  - police_visible is true for all of 10:29.5-10:55.8, but police are in view only at about 10:30-10:33.5.
  - The index's HUD star count flickers between 0, 1 and 2 because it misses hollow stars. I didn't use it.
- **The minimap's blue area** is my reading of the minimap. The game doesn't label it.
- **The posted "cops forget you" Short** (Nov 19) used the same idea (heat icons, outfit and car changes).
- I made all the frames with throwaway commands under heavy.py's lock. Nothing in the repo or the owner's folders changed.
