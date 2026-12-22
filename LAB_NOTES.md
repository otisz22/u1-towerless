# Lab notes

All of this was done on a single Snapmaker U1 that is also the author's working printer for other
jobs, so every test had to fit between other prints. That is why the sample sizes are small (one
A/B pair of a real model, two strip-test rounds) and why some measurements are by eye or with a
kitchen scale rather than with lab equipment.

Everything here was measured on one Snapmaker U1 (0.4 mm nozzles, textured PEI, bed 65 °C, PLA).
Times come from the read-only Moonraker logger (`u1_swaplog.py`, 0.2 s sampling). Print quality was
judged by eye from phone photos and videos (about 10-45 px/mm), so gaps below roughly 0.5 mm are not
visible. The A/B print of a real model is at the end.

## 2026-12-20, morning: what the prime tower costs (stock print, tower on)

4-colour print, 67 toolchanges, 100.5 min, 41.3 g. Logged 88.7 min of it.

| | median |
|---|---|
| toolchange itself (lift to lowering) | 5.6 s |
| time at the tower after a toolchange | 10.7 s |
| time at the tower before a toolchange | 0.5 s |
| total cost of one toolchange with the tower | 17.2 s |

14.2 min (16 %) of the logged time was spent at the tower. The tower took 5.87 g of 41.29 g (14 %),
computed from the G-code. Data: `data/2026-12-20_tower_print_swaptime.csv`.

## 2026-12-20, afternoon: strip test, round 1 (64 strips, 17 min)

Every tool use is one 50 x 2.7 mm strip; the start of its first line shows how well the nozzle
starts after an idle time. Filaments: 2x Snapmaker SnapSpeed PLA (black, white), one third-party
silk PLA (gold), one third-party matte PLA (red). Idle times: 19-30 s, 49-81 s, 108-170 s.

| start treatment | strips | result at the start of the first line |
|---|---|---|
| nothing (plain toolchange) | 20 (+12 filler strips) | no gap on any; slight excess on 8, a small knot on 1 |
| dock prime (+2 mm into the waste bin) | 14 | gap of about 1-3.5 mm on 7, string or curl on 3, clean on 4 |
| in-part prime (+2 mm at the start point) | 14 | a blob on all 14 |

The dock prime also added 8.6 s per toolchange (14.7 s vs 6.1 s).
Per-strip notes: `data/2026-12-20_round1_visual.csv`. Pictures: `docs/round1_starts.jpg`,
`docs/round1_frame_starts.jpg`.

## 2026-12-20, evening: strip test, round 2 (148 strips, 44 min)

Same filaments. Idle times 47-67 s and 168-214 s. All 148 tool uses matched the plan; no strip
started below 212 °C.

| start treatment | toolchange, median | vs plain |
|---|---|---|
| nothing | 5.8-6.8 s | - |
| shorter toolchange retraction (5 mm instead of 10) | 5.2-6.3 s | no real difference |
| later preheat (19-25 s lead instead of 33-39 s) | 5.8-6.1 s | none; all 8 starts at 220 °C |
| brush wipe before going to the part | 8.4-8.5 s | +2.4 s |
| quick dock prime (+2 mm) | 10.8 s | +4.8 s |
| brush wipe + shorter retraction + later preheat | 7.6-8.5 s | about +2 s |

Start quality on the three non-silk heads (6 measured strips per treatment):

| start treatment | clean | not clean |
|---|---|---|
| nothing | 4 | 1 small knot, 1 gap (see "first use" below) |
| shorter retraction | 6 | - |
| later preheat | 6 | - |
| brush wipe | 5 | 1 small string |
| combined | 5 | 1 small defect |
| quick dock prime | 2 | 4 (string loop, lump, tear) |

Silk head (12 measured strips): excess or a blob at the start with every treatment, worst after the
brush wipe. Its problem is ooze and stringing, not missing material.

**First use.** The first use of a head in a print needs a real prime. The warm-up strips of two
heads came out almost empty, and the next strip of the same heads still had a short first-line gap,
while the same heads started cleanly later after 3 minutes of idle. (The link between the two is an
inference, not a separate measurement.)

Data: `data/2026-12-20_round2_*.csv`, per-strip notes in `data/2026-12-20_round2_visual.csv`.
Pictures: `docs/round2_overview.jpg`, `docs/round2_highlights.jpg`,
`docs/round2_frame_first_use_and_long_idle.jpg`.

## 2026-12-20, night: the same cost on a second print (tower on)

From here on all four heads had Snapmaker SnapSpeed PLA (black, white, yellow, red).

A full plate of New Year headband parts (headband, glasses, eight number tiles, six temples),
70 toolchanges, sliced with the prime tower on.

| | median |
|---|---|
| toolchange itself | 5.7 s |
| time at the tower after a toolchange | 10.8 s |
| total cost of one toolchange with the tower | 17.4 s |

Measured print time 2 h 25 min 36 s (the slicer said 2 h 25 min 49 s). 15.9 min (11 %) was spent at
the tower. Tower filament, computed from the G-code: 5.87 g of 64.57 g (9.1 %).
Data: `data/2026-12-20_F_plate_tower_swaptime.csv`.

## 2026-12-21: a real model, tower on vs tower off

A 4-colour kid's headband with the number tiles "2027". The same model and the same filaments,
sliced twice with Snapmaker Orca 2.4.1; the only difference is the prime tower setting.

| | tower on | tower off |
|---|---|---|
| slicer time | 1 h 0 min 30 s | 44 min 6 s |
| slicer filament | 23.78 g | 17.91 g |
| toolchanges | 70 | 70 |

**Tower on, measured:** print time 1 h 0 min 37 s. Toolchange 5.6 s, time at the tower after a
toolchange 10.8 s, total cost of one toolchange 17.3 s (medians). 16.0 min of the 61 min (26 %)
was spent at the tower. On a kitchen scale (1 g resolution): headband with the numbers 18 g,
tower 6 g. The computed values were 17.91 g and 5.87 g.
Data: `data/2026-12-21_kids_headband_tower_swaptime.csv`.

**Tower off, measured:** print time 43 min 33 s (the slicer said 44 min 6 s). The printer's own
extrusion counter gives 17.9 g, against 23.7 g for the tower-on print. On the kitchen scale the
headband with the numbers weighed 18 g, the same as the tower-on one. All four number tiles, the
stars and the band printed; no strings, blobs or missing parts are visible on the photos.
The logger found 63 of the 70 toolchanges on this print; toolchange median 4.7 s.
Data: `data/2026-12-21_kids_headband_no_tower_swaptime.csv`.

| | tower on | tower off | difference |
|---|---|---|---|
| measured print time | 1 h 0 min 37 s | 43 min 33 s | 17 min 4 s (28 % less) |
| filament (printer counter) | 23.7 g | 17.9 g | 5.8 g (25 % less) |
| part on the scale | 18 g | 18 g | - |
| prime tower on the scale | 6 g | - | - |

Picture: `docs/headband_tower_on_vs_off.jpg`. Quality was compared by eye on phone photos.

Across the three logged prints with a tower, one toolchange cost 17.2, 17.4 and 17.3 s (median),
and the slicer's time estimate was within 13 s of the measured print time on both checked prints.

## 2026-12-21, evening: strip test, round 3 (164 strips, 49 min): longer idle, standby temperature

Four Snapmaker SnapSpeed PLAs (black, white, yellow, red). Question: does a head that has been
parked for about 6 minutes still start cleanly, and does it help to keep it warmer while it waits?
The stock profile cools a parked head by 150 °C (target 70 °C) and reheats it before its next use.
Three warmer settings were compared with it: parked at 160 °C, at 190 °C and at 220 °C (no
cool-down). Each setting was measured on all four heads at two idle levels.

All 164 tool uses matched the plan; every strip started at 220-221 °C; 163 toolchanges, median 5.6 s.

| idle before the strip | standby setting | lowest nozzle temperature while parked | toolchange, median |
|---|---|---|---|
| 48-63 s | stock (-150 °C) | 198 °C (178-199) | 6.2 s |
| 48 s | parked at 160 °C | 200 °C (199-201) | 6.3 s |
| 48 s | parked at 190 °C | 200 °C (199-201) | 6.2 s |
| 47-48 s | parked at 220 °C | 220 °C | 6.0 s |
| 317-361 s | stock (-150 °C) | 70 °C | 5.9 s |
| 346-353 s | parked at 160 °C | 160 °C | 5.9 s |
| 342-360 s | parked at 190 °C | 190 °C | 5.4 s |
| 345-357 s | parked at 220 °C | 220 °C | 5.8 s |

With the three cool-down settings the reheating started 32-39 s before the strip.

Start quality, from a 4K phone video (about 14 px/mm) and two photos:

- **No gap on any of the 32 measured strips**, at either idle level and with any standby setting.
- After 47-63 s of idle the four settings looked the same.
- After 5-6 minutes of idle:

| head | stock cool-down | parked at 160 °C | parked at 190 °C | parked at 220 °C |
|---|---|---|---|---|
| black | small lump | clean | small lump | lump / curl |
| white | clean | clean | slight excess | clean |
| yellow | clean | clean | clean | clean |
| red | clean | blob | blob | larger blob |

  The red head left a blob at the start with every warmer setting and none with the stock
  cool-down. The black head leaves a small lump on many of its strips, also after short idle, so
  only its curl at 220 °C stands out.
- **First use again.** The first strips of the white, yellow and red heads came out thin for about
  14, 33 and 41 mm of their 50 mm. The first strip of the black head, the first tool of the print,
  was at full width; whether the printer's start sequence had primed it was not checked.
- **Position on the plate.** Every strip in the right-most column (X 198-248) is thinner and more
  translucent than the rest, also the short-idle ones, so this is not an effect of idle time. Bed
  levelling before the print was switched off; a lower first layer on that side is the likely
  cause (not measured). All four "parked at 220 °C" long-idle strips are in that column, so for
  them only the start of the strip can be compared, not its body.

Data: `data/2026-12-21_round3_*.csv`, `data/2026-12-21_round3_summary.txt`. Pictures:
`docs/round3_overview.jpg`, `docs/round3_long_idle_starts.jpg`, `docs/round3_first_use.jpg`.
Map: `docs/strip_map_round3.svg`.

## What we take from it so far

- In the strip tests the priming job of the tower was not needed after idle times up to 6 minutes,
  except for the first use of each head.
- Keeping a parked head warmer than the stock profile did not help the start and added blobs on
  one head. The stock cool-down to 70 °C, with reheating about half a minute ahead, was enough.
- Priming into the waste bin made the starts worse twice, in both the slow and the quick form.
- The brush wipe did not help and costs 2.4 s.
- A later preheat is free.
- A stringy filament needs its start hidden inside the part, not more priming.
- On a real 4-colour model the tower took about a quarter of the print time and of the filament
  (16 of 61 min; 6 of 24 g on the scale). Printed without the tower, the same model took
  17 min less and 6 g less filament, with no visible loss of quality.

## Still open

- Idle times beyond 6 minutes, and why the right-most column of round 3 printed thinner.
- More real models: one A/B pair so far, 6 mm tall, PLA only.
- Per-head rule (tower or hidden start only for the heads that need it) and the photo evaluation
  of a strip test are not written yet.
- Strip tests are first layer only; the real-model prints are 30 layers (6 mm). PLA only.
- Logger: on the long prints it found 69 of the 70 toolchanges, and the idle times derived from it
  are wrong on those prints, so they are not reported. Short sample gaps (up to 8 s) also occur.
