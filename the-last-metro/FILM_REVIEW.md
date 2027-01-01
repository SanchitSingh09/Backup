# The Last Metro — review of the blocking pass

Written from the current frames (`3d/frames4`, 400×225, 3 samples, two frames per shot) and the
shot list in `film4.py`. Every number below is measured from those frames; every judgement is mine
and is grounded in a specific frame rather than in the intent of the shot's docstring.

**Note added after the fact (§146):** the per-shot means in this review are the mean of *frame 1
of each shot*, not of the whole shot -- the two-frame blocking pass varies by up to 3.8x within a
single shot. The grade that followed re-measured over both frames, and the reel now sits at 43-68
(1.57x) against this review's 5.7x spread. The judgements below stand; the exact figures are
superseded by `CREATURE_PIPELINE_STATUS.md` §146.

**What this is:** 25 shots, 2,904 frames, **2 minutes 1 second at 24 fps**. It is a short, not a
feature. Three samples and 400×225 means noise and softness are not evidence of anything — I am not
judging image quality, only shot content, exposure and continuity.

---

## 1. The one thing that most needs fixing is not any single shot: the exposure curve

| shot | sec | mean | | shot | sec | mean |
|---|---|---|---|---|---|---|
| s01 | 4.5 | 37.5 | | s14 | 5.5 | 86.3 |
| s02 | 3.5 | 33.9 | | s15 | 4.0 | 98.0 |
| s03 | 5.0 | 49.0 | | s16 | 5.0 | 73.9 |
| s04 | 5.5 | **125.4** | | s17 | 5.5 | 27.5 |
| s05 | 3.5 | **117.6** | | s18 | 6.0 | 50.2 |
| s06 | 4.5 | 35.5 | | s19 | 5.0 | **104.1** |
| s07 | 4.0 | 37.0 | | s20 | 4.0 | 66.6 |
| s08 | 5.5 | 62.4 | | s21 | 5.0 | 71.4 |
| s09 | 4.5 | **22.0** | | s22 | 5.5 | 68.2 |
| s10 | 5.5 | **25.2** | | s23 | 5.0 | 93.8 |
| s11 | 4.0 | 67.5 | | s24 | 7.0 | **27.1** |
| s12 | 5.0 | 67.6 | | s25 | 4.0 | 37.0 |
| s13 | 4.5 | 65.2 | | | | |

**A 5.7× range across 25 cuts.** The reel opens at 34–49 for seven shots, jumps to **125** and **118**
for two (s04, s05), drops to **22** and **25** for two more (s09, s10), climbs back through the 60s and
70s, and ends in the dark at 27 and 37. Watch it as a sequence and the eye never settles: s03 → s04 is a
2.5× jump in one cut, s08 → s09 is a 2.8× drop, s19 is at 104 sitting between a 50 and a 71.

This is the single change that would do most for the film, and it is not a modelling problem: it is
one grade pass, lifting s09/s10/s17/s24 and pulling s04/s05/s19 until neighbours are within about
1.5× of each other. Every individual shot was designed to look right *on its own*, which is exactly
how a reel ends up with no through-line.

## 2. Shots that work

- **s01, s03, s06, s07** — the station with the crowd in it. Legible depth, pillars giving scale, a
  consistent 34–49 exposure between them, and figures that now carry skin tone after §139/§141.
  These four are the film's most convincing minute.
- **s13** — the carriage interior with passengers at the windows. After the grey fix the faces read,
  the yellow grab rails give the frame its colour, and the shot has foreground, middle and background.
- **s17** — after §142/§143 the train has a mouth to come out of and the mouth has an edge. The
  best-shot exterior in the reel.
- **s22** — the creature on the carriage roof against the lit shopfront band. Compositionally the
  cleanest creature image in the film: silhouette, horizon, and nothing else competing.
- **s08** — the creature emerging with a crowd backing away: the only shot where the scale
  relationship between the creature and people is unambiguous.

## 3. Shots that do not

- **s05** — the creature on a **white studio table**, the brightest-looking thing in a film whose
  station sits at 35. It reads as a product turntable dropped into a narrative. Nothing in the shot
  places it in the film's world.
- **s09, s10** — near-black at 22 and 25. The carriage is only suggested; a viewer cannot tell what
  is happening, and these are the two shots where the film is supposed to be tense.
- **s19** — dominated by **pale untextured panels**; the creature is secondary to two blank cards.
- **s12, s16** — a pale limb reads as a bare arm rather than as creature anatomy, because at this
  exposure the limb's material and the background separate into two flat tones.
- **s23** — an empty platform, clean and bright, with nothing in it. It may be deliberately empty as
  a "second station", but as a frame it has no subject and follows a 71 with a 94.
- **s24** — 7 seconds, the longest shot in the film, at 27 mean. The creature is a silhouette on a
  pole for most of it.

## 4. Continuity, in order of how much it costs

1. **Creature scale has no consistent language.** s08 shows it human-sized among a crowd; s18 makes
   it a giant between towers; s20 has it the size of a bench; s22 puts it on a carriage roof at 3.5 m.
   Each shot was judged alone and each is defensible; together the creature has no size.
2. **The station appears twice at opposite exposures** — s01–s07 at 34–49, s23 at 94. If s23 is the
   same place later, the light has to be motivated.
3. **The crowd and the creature are not the same kind of image.** The crowd is a real scanned avatar
   asset with a flat, now-fixed skin treatment; the creature is detailed and lit for silhouette. Cut
   between them and the two look like they came from different productions, which at this stage they
   partly did.
4. **s04/s05 read as belonging to a different film** (see §1 and §3): one very bright arrival and one
   white table.

## 5. What I would do next, in order

1. **One grade pass to an exposure curve**, target a 1.5× neighbour ratio. Cheap, measurable, and it
   changes the perceived quality of the whole reel more than any asset work left on the list.
2. **Restage s05** into the film's world — the creature on the platform, or on the roof at night,
   rather than on a white table. It is currently the one shot that breaks the film.
3. **Decide the creature's size and make every shot agree.** Write down a height, then check s08,
   s18, s20 and s22 against it.
4. **Give s09 and s10 a light source the audience can see** — a lamp, a window, an open door — so
   darkness reads as darkness rather than as an underexposed frame.
5. **s19's panels and s12's limb**: material and texture, the same class of defect as the clipped
   lamp tubes, now that the mechanism for finding them is understood.

## 6. What has actually changed in this pass

Worth stating, because a review this blunt can obscure it: the film now renders end to end with no
missing or black frames, the crowd has skin tone and no missing-texture errors, the lamps stop
clipping, the street fires are fires, the shopfronts are glazed, s17 has a tunnel and a camera that
can see it, and the shader-contract audit catches its own regressions. Those are foundations. What
remains is not foundations — it is the difference between 25 correct shots and one film.
