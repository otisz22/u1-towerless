# Lab notes

Everything here was measured on one Snapmaker U1 (0.4 mm nozzles, textured PEI, bed 65 °C, PLA).
Times come from the read-only Moonraker logger (`u1_swaplog.py`, 0.2 s sampling). Print quality was
judged by eye from phone photos and videos (about 10-45 px/mm), so gaps below roughly 0.5 mm are not
visible. Nothing below is an A/B print of a real model yet.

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
Per-strip notes: `data/2026-12-20_round1_visual.csv`. Pictures: `docs/round1_starts_hu.jpg`,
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
Pictures: `docs/round2_overview.jpg`, `docs/round2_highlights_hu.jpg`,
`docs/round2_frame_first_use_and_long_idle.jpg`.

## What we take from it so far

- In these tests the priming job of the tower was not needed after idle times up to 3.5 minutes,
  except for the first use of each head.
- Priming into the waste bin made the starts worse twice, in both the slow and the quick form.
- The brush wipe did not help and costs 2.4 s.
- A later preheat is free.
- A stringy filament needs its start hidden inside the part, not more priming.

## Still open

- A/B print of a real model, tower on vs off, with logged times and weighed waste.
- Higher layers and other materials: everything above is first layer, PLA.
- Hidden start (begin each tool's section on a hidden feature) is not implemented yet.
- Logger: several short sample gaps (1.5-8 s) in round 2; affected toolchanges were left out.
