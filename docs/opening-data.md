# How our posted Shorts open, and who stays (Dec 25, 2026)

15 posted Shorts, measured on each one's `short.mp4`. "Stayed" is YouTube Studio's "stayed to watch", given by the owner on
Dec 25. The rules that follow from it are in docs/series.md, section 8.

| Short | Stayed % | First cut (s) | First new view (s) | Narrator starts (s) | Speed | Light, 1st second | Movement, 1st second | Main subject at 0.5 s (width x height) |
|---|---|---|---|---|---|---|---|---|
| Part 1 (drawbridge) | 83.1 | 1.73 | 3.23 | 0.06 | 1.0 | 111 | 7.0 | car, 75 x 35 % |
| cops forget you | 73.6 | 2.97 | 2.97 | 0.06 | 1.0 | 96 | 6.4 | car, 75 x 40 % |
| film the cops | 71.3 | 2.93 | 2.93 | 0.06 | 1.0 | 106 | 5.0 | officer, 50 x 65 % |
| showroom | 64.8 | 2.00 | 4.03 | 0.06 | 1.0 | 139 | 40.3 | car, 100 x 45 % |
| container | 61.6 | 2.40 | 2.40 | 0.06 | 1.0 | 64 | 12.7 | container, fills the screen |
| stand in the road | 60.6 | 1.80 | 5.17 | 0.06 | 1.0 | 70 | 8.0 | Jason, 30 x 65 % |
| fox | 60.3 | 3.00 | 3.00 | 0.06 | 1.0 | 46 | 5.2 | fox, 95 x 80 % |
| security car | 60.2 | 2.00 | 2.00 | 0.06 | 1.0 | 120 | 16.8 | car, 65 x 40 % |
| garage | 60.0 | 2.00 | 3.83 | 0.06 | 1.0 | 77 | 16.9 | Lucia, 35 x 65 %; the door fills the screen |
| Part 2 (tow winch) | 59.7 | 2.30 | 2.30 | 0.11 | 1.0 | 56 | 14.6 | jeep, 70 x 50 % |
| $1,000 bet | 58.4 | 3.43 | 3.43 | 0.06 | 1.0 | 68 | 7.5 | two men, 80 x 65 % |
| phone fixes cars | 57.7 | 1.70 | 1.70 | 0.03 | 1.2 | 55 | 11.6 | car, 40 x 10 % |
| Part 3 (gas station) | 50.9 | 2.00 | 2.00 | 0.06 | 1.0 | 48 | 15.5 | gas station, fills the screen |
| Starfish Island | 42.6 (first 2.5 h) | 1.00 | 1.00 | 0.03 | 1.15 | 70 | 16.3 | a shooter, 55 x 95 %; no free gun yet |
| psychic | 26.5 | 1.47 | 1.47 | **4.99** | 1.15 | 100 | 9.1 | the psychic, 100 x 95 % |

## How it was measured

- **First cut:** the first time the picture jumps, from the shots in log.json, checked against the pixels of short.mp4 (30 frames a
  second) and by eye on the frames 0.06 s before and after. Shots of one file whose seconds join, with the same framing, are no cut.
- **First new view:** the first cut after which you look at something else. Four Shorts first cut by skipping ahead a moment in the
  same shot, with the subject in the same place: Part 1 (1.73 s), showroom (2.00), stand in the road (1.80, 3.60), garage (2.00).
  Whether a skip counts as a new view is my judgement.
- **Narrator starts:** the first spoken word in log.json, checked on voice.wav. The game's own voices don't count.
- **Light:** the mean grey level (0 black, 255 white) of the first second. **Movement:** the mean grey change over 0.1 s in the first
  second. Both leave out the band where the captions sit. A white flash or a moving camera counts as movement too: showroom's 40 is
  the glass breaking.
- **Main subject:** its share of the screen, read off one frame **by eye**, to about 5-10 %.

## What the best have in common (71 % and more: three Shorts)

- One view for (nearly) the whole first sentence: 2.9-3.2 s until you look at something else.
- Bright daylight: 96-111 of 255.
- One clear subject in the middle, seen whole, and the picture is calm (movement 5-7): a car driving away, or officers facing us.
- The narrator is there from the first moment. Two of the three are about cops; the third is a car heading for a raised bridge.

## What the worst have in common (51 % and less: three Shorts)

- A new view after 1.0-2.0 s, before the question is over.
- **Psychic (26.5 %) also has no narrator for 5 seconds.** It opens on a stranger saying "...angelic entities...", and neither a voice
  nor the words on screen name GTA 6 or ask the viewer anything. No other Short does that, so its 26.5 % can't be put down to its
  speed or its 1.5 s shot.
- Island asks about free guns, but its first picture is somebody shooting in a field. The guns come at 1.0 s.
- Part 3 shows the explosion, its own answer, at 0:00, and it is dark (48).

## The three findings

1. **A new view before 2.9 s costs viewers, or goes with something that does.** The 8 Shorts that keep one view for 2.9 s or more all
   kept 58 % or more (66.5 % on average). The 7 that don't kept 51.3 % on average, and the four lowest of all 15 are among them.
   (The 2.9 s line was drawn after seeing the numbers, so it is a guide, not a border.)
2. **A late first cut is not enough.** The $1,000 bet cuts at 3.43 s and kept 58.4 %; stand in the road holds its view for 5.17 s and
   kept 60.6 %. Among the 12 Shorts at speed 1.0 the link with the first new view is weak (rank correlation 0.27; 0.62 over
   all 15). Light goes with the ranking more there (0.58; 0.45 over all 15).
3. **Speed can't be judged from these Shorts.** Only three are faster than 1.0, and all three also cut before 2 s. The fastest of all
   (phone fixes cars, 1.2) kept 57.7 %, more than Part 3 at 1.0 (50.9 %).

## What we can't conclude

- **Not "speed 1.15 loses viewers".** Speed, first cut, topic and day changed together. To know, the same kind of Short would have to
  go up with only the speed changed.
- **Not "the best three cut first at 2.9-3.2 s"**, taken word by word: Part 1, the best, skips ahead at 1.73 s. What all three keep
  for about 3 s is the view.
- **Not "more movement is better".** The three best are among the calmest, and the link is slightly the other way (-0.38 over all 15).
- **Not "a bigger subject is better".** The psychic is the biggest subject of all.
- 15 Shorts are few. Topic may matter more than any of this: cops and crashes lead the list. Island's number is from its first 2.5
  hours and will move. The number of views behind each percentage isn't in this table.

## The three rules I would keep

1. **One view until the question is over**, about 3 s or longer. Best supported.
2. **The narrator asks at 0:00, and the first picture shows what the question names**, whole and clear. No character speaks first.
3. **Open bright, and not on the answer.** The weakest of the three. Light goes with the ranking, but the fox (46) kept 60.3 %. Four
   Shorts opened on their answer (the payoff flash): showroom 64.8, security car 60.2, phone 57.7, Part 3 50.9. That is 58.4 % on
   average against 59.8 % for the other eleven, so it didn't hurt on average; but none of the four got over 65 %.

Speed 1.0 is a safe habit: 12 of the 15 used it, the best eleven among them. It is not a proven cause.
