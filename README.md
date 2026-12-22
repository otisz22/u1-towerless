# U1 TowerLess

**How much does the prime tower cost on a Snapmaker U1, and when can you print without it?**
Measured on a real U1, with the tools to measure your own.

![Same model, same filaments: the tower is a quarter of the job](docs/chart_headband_ab.png)

## In short

- **The prime tower is expensive.** On three logged prints, every toolchange cost 17.2-17.4 s with the tower, against about 5 s for the toolchange itself. On a real 4-colour model the tower took **16 of 61 minutes (26 %)** and **6 of 24 g of filament (25 %)**.
- **On the U1 it can often go.** The same model printed without the tower took **43 min 33 s instead of 1 h 0 min 37 s**, used **6 g less filament**, and came out with no visible difference.
- **Why it works:** each U1 tool waits in its own dock with its filament loaded, and the stock profile reheats it about half a minute before its next use, so it comes back full and at temperature. In three strip tests (376 starts after idle times of 18 s to 6 min) plain toolchanges started as cleanly as any priming method, and priming into the waste bin was the worst option.
- **Where it doesn't:** the first use of each head in a print needs a real prime, and a stringy filament (silk PLA in our tests) needs its start hidden inside the part. A 15-minute strip test in this repository shows which case your filaments are.
- **Tools:** a read-only toolchange logger, a strip-test generator, and `u1_savings.py`, which tells you from any sliced file how much filament and time its tower will cost.

## Why this matters

The U1 is a 4-toolhead toolchanger. The slicer adds a prime tower by default, because on single-nozzle multi-colour printers it is needed: the nozzle must be flushed from the old colour to the new one. On a toolchanger there is nothing to flush. Each colour has its own nozzle, which waits in its dock at a standby temperature. The tower's remaining job is to refill a nozzle that may have oozed or cooled while parked.

That job has a price, paid on every toolchange of every multi-colour print, and nobody had measured it on the U1. Users on the Snapmaker forum ask how to shrink or remove the tower ("U1 how to minimize prime tower in Orca?", 40 replies, about 8,900 views) without data on what it costs or what happens without it. This project measures both.

## What we measured

All tests were done on one Snapmaker U1 (0.4 mm nozzles, textured PEI plate, bed 65 °C, PLA, Snapmaker Orca 2.4.1) between 20 and 21 December 2026. Every number below links to a data file. Full details: [`LAB_NOTES.md`](LAB_NOTES.md).

### 1. The tower costs about 11-12 s per toolchange, every time

A read-only logger (`u1_swaplog.py`) samples the printer through Moonraker every 0.2 s: active tool, live position, temperatures. `u1_swaptime.py` finds each toolchange in the log and splits its time into the change itself and the visit to the tower.

![One toolchange costs about 17 s with the tower](docs/chart_toolchange_cost.png)

| Print | Toolchanges | Toolchange itself | At the tower (before + after) | Total per toolchange | Tower share of the print |
|---|---|---|---|---|---|
| 4-colour test print | 67 | 5.6 s | 11.6 s | 17.2 s | 16 % of 88.7 logged min |
| New Year plate (2 h 26 min) | 70 | 5.7 s | 11.7 s | 17.4 s | 11 % (15.9 min) |
| Kid's headband, tower on | 70 | 5.6 s | 11.7 s | 17.3 s | 26 % (16.0 min) |
| Kid's headband, tower off | 70 | 4.7 s | - | 4.7 s | - |

Medians. The tower time per toolchange is the same on very different prints, so the cost of a tower is predictable: toolchanges x about 14 s on average (the average is higher than the median because a few tower visits are much longer, up to 63 s). The smaller the model, the larger the tower's share, because the tower does not shrink with the model.

Data: `data/2026-12-20_tower_print_swaptime.csv`, `data/2026-12-20_F_plate_tower_swaptime.csv`, `data/2026-12-21_kids_headband_tower_swaptime.csv`, `data/2026-12-21_kids_headband_no_tower_swaptime.csv`.

### 2. A parked U1 nozzle starts cleanly without priming

To see what happens without a tower, `u1_prime_experiment.py` generates a single-layer test print of short strips. Each strip is one use of one head after a planned idle time, started with a chosen treatment. The start of each strip's first line shows whether material was missing (a gap), extra (a blob) or dragged (a string).

**Round 1** (64 strips, 17 min, idle times 19-170 s):

| Start treatment | Strips | Result |
|---|---|---|
| nothing (plain toolchange) | 20 | no gap on any strip; slight excess on 8, a small knot on 1 |
| prime 2 mm into the waste bin | 14 | gap of about 1-3.5 mm on 7, string or curl on 3 |
| prime 2 mm at the start point in the part | 14 | a blob on all 14 |

The bin prime also added 8.6 s per toolchange.

![Strip starts in round 1](docs/round1_starts.jpg)

**Round 2** (148 strips, 44 min, idle times 47-67 s and 168-214 s) tested six ways of starting, each on all heads at both idle levels:

![The free options started as cleanly as any prime](docs/chart_strip_test_round2.png)

- The three options that cost nothing (plain toolchange, shorter toolchange retraction, later preheat) gave 16 clean starts out of 18. One of the two defects followed a starved first use of that head (see below).
- The quick prime into the waste bin was the worst again: 2 clean out of 6, with string loops, a lump and a tear, and +4.8 s per toolchange.
- The brush wipe did not improve anything and added 2.4 s.
- With the preheat started 19-25 s before the toolchange instead of 33-39 s, all heads were at 220 °C when they started printing, also after 3.5 minutes of idle. No strip in either round started below 212 °C.

**The silk filament was different.** The head loaded with a third-party silk PLA left excess or a blob at the start of all 12 measured strips, whatever the treatment, and the brush wipe made it worse. Its problem is ooze and stringing, not missing material, so more priming cannot fix it.

**First use needs a prime.** The first strip of two heads came out almost empty, and their next strip still started late, while the same heads started cleanly later, after 3 minutes of idle. The slicer's tower-off output calls the firmware's own pre-extrude macro (`SM_PRINT_PREEXTRUDE_FILAMENT`) after toolchanges, and the tower-off headband printed cleanly; what that macro does on a first use was not measured separately.

![Selected cases from round 2](docs/round2_highlights.jpg)

**Round 3** (164 strips, 49 min, four SnapSpeed PLAs) went on to longer waits and asked whether a parked head should be kept warm. The stock profile cools a parked head to 70 °C and reheats it 32-39 s before its next use. We compared it with parking at 160, 190 and 220 °C, on all four heads, after 47-63 s and after 5-6 minutes of idle.

![Starts after 5-6 minutes of idle, by standby temperature](docs/round3_long_idle_starts.jpg)

- **None of the 32 measured strips started with a gap**, also after 6 minutes with the nozzle cooled to 70 °C in between. Every strip started at 220-221 °C.
- **Keeping the head warm did not help.** After 5-6 minutes the red head left a blob at the start with all three warmer settings and none with the stock cool-down, and the black head curled at 220 °C. After 47-63 s the four settings looked the same.
- **First use again:** the first strips of the white, yellow and red heads were thin for 14-41 mm of their 50 mm (`docs/round3_first_use.jpg`).
- Strips in the right-most column of the plate were thinner whatever their idle time, most likely a first-layer height effect (bed levelling was switched off for this print; not measured). The 220 °C long-idle strips are in that column, so only their starts can be compared.

Per-strip notes: `data/2026-12-20_round1_visual.csv`, `data/2026-12-20_round2_visual.csv`, `data/2026-12-21_round3_visual.csv`. Plans, timings and pictures: `data/` and `docs/`.

### 3. A real model, with and without the tower

The kid's headband with the number tiles "2027": four colours, 70 toolchanges, 30 layers. Sliced twice with Snapmaker Orca 2.4.1, the only difference being the prime tower setting, and printed with the same four Snapmaker SnapSpeed PLA filaments.

| | Tower on | Tower off | Difference |
|---|---|---|---|
| Measured print time | 1 h 0 min 37 s | 43 min 33 s | **17 min 4 s (28 % less)** |
| Filament (printer counter) | 23.7 g | 17.9 g | **5.8 g (25 % less)** |
| Part on the scale | 18 g | 18 g | - |
| Prime tower on the scale | 6 g | - | - |
| Slicer estimate | 1 h 0 min 30 s | 44 min 6 s | |

![The two headbands](docs/headband_tower_on_vs_off.jpg)

All four number tiles, the stars and the band printed in both versions. On the photos there is no visible difference in quality, and no strings or blobs on the tower-off part.

### 4. The numbers can be predicted before printing

The slicer's time estimate was within 13 s of the measured print time on the two tower-on prints we checked and within 33 s on the tower-off print, and its filament figures matched the kitchen scale within its 1 g resolution. `u1_savings.py` reads a sliced file and reports what its tower will cost:

```
$ python3 u1_savings.py kids_headband_tower.gcode
Toolchanges: 70
Slicer time estimate: 1 h 00 min
Filament in the file: 23.78 g
Filament in the prime tower: 5.87 g of 23.78 g (24.7%)
Estimated time at the tower: 16 min 06 s (26.6%)
```

The measured values for this print were 16.0 min and 6 g.

## Conclusions

1. **The prime tower costs about 11-12 s and a fixed amount of filament per toolchange on the U1.** For small multi-colour models that is a quarter or more of the time and the filament.
2. **For PLA in the tested idle range (up to 6 min in the strip tests), the U1 does not need the tower to refill its nozzles.** A parked tool keeps its filament loaded and is reheated before its next use; keeping it warm while it waits only added blobs. In our tests a plain toolchange started as cleanly as priming did, and the tower-off print of a real model matched the tower-on print.
3. **Priming into the waste bin is not a good substitute.** It was slower and made the starts worse in both rounds.
4. **The real limits are the first use of each head and stringy filaments.** The first use needs a real prime (the slicer's tower-off output calls the firmware's pre-extrude macro, and our tower-off print came out clean); stringy filament needs its start hidden inside the part, or the tower kept for that head only.
5. **Check before you switch.** Run `u1_savings.py` to see what you would gain, and the 15-minute strip test to see whether your filaments start cleanly without a tower.

### Practical recommendation for U1 users

- PLA that starts cleanly in the strip test: slice with the prime tower switched off in Snapmaker Orca.
- Silk or other stringy filament: keep the tower, or print that colour's starts on hidden features.
- Idle times of up to 6 minutes between uses of a head started cleanly in the strip test (first layer, PLA). Longer waits were not tested; keep the tower for those until they are.
- Leave the standby temperature of parked tools at the stock setting.

## What changed in our own plan

The project started as a G-code post-processor (`u1_towerless.py`) that replaces the tower with a prime at the waste bin, sized by idle time. The measurements showed that this prime makes the starts worse and costs time, while doing nothing worked better. We report that result as it is. The post-processor and its `dock` mode stay in the repository for reference and further experiments, but **we do not recommend `--mode dock`** on the basis of our data. The next steps are a per-head rule (tower or hidden start only for the heads that need it) and an automatic evaluation of strip-test photos.

## Tools in this repository

| File | What it does |
|---|---|
| `u1_savings.py` | Reads a sliced G-code file and reports the tower's filament (computed from the file) and time (toolchanges x 13.8 s, the average measured on the U1). |
| `u1_swaplog.py` | Read-only Moonraker logger: active tool, live position, temperatures, every 0.2 s. Sends nothing to the printer. |
| `u1_swaptime.py` | Splits each toolchange in a log into the change itself and the time at the tower. |
| `u1_prime_experiment.py` | Generates the strip test (round 1: `--quick`, round 2: `--round2`) from a real U1 G-code template, and checks it before you print. |
| `tools/analyze_strip_log.py` | Per-treatment timing table of a strip test from the log and the plan. |
| `u1_towerless.py` | Experimental post-processor for tower-off G-code (dock prime, in-part prime). See "What changed in our own plan". |
| `u1_swapless.py` | Experimental: lets one tool print several layers before the next takes over, where colours are far apart. Verifies its own output. |

Python 3, standard library only.

### Usage

```bash
# What would I save on this file?
python3 u1_savings.py model.gcode

# Log any print (read-only), then split the toolchange times.
export U1_PRINTER=http://PRINTER_IP:7125
python3 u1_swaplog.py --out log/run1
python3 u1_swaptime.py log/run1_raw.csv --tower-box 204,8,267,71   # your tower's area on the bed

# Strip test: needs one real tower-off U1 G-code as a template for the start and end blocks.
python3 u1_prime_experiment.py gcode --template real.gcode --out test_dir --quick
# (--ooze instead of --quick: the round 3 test of standby temperatures and 5-minute waits)
python3 tools/analyze_strip_log.py log/run1_raw.csv test_dir/plan.csv
```

## Limitations

- **One printer.** Everything was measured on a single U1, which is also the author's working printer for other jobs. Every test had to fit between other prints, so the sample sizes are small: one A/B pair of a real model, three strip-test rounds, four logged prints. The results show what happened on this machine; they are not a statistical guarantee.
- **One A/B model.** The headband is 6 mm tall (30 layers). Tall prints were not tested, and idle times between uses of a head only up to 6 minutes, on single-layer strips.
- **PLA only.** Other materials, especially PETG and TPU, may ooze more while parked.
- **Different filaments in the two parts of the study.** Rounds 1 and 2 of the strip test used two Snapmaker SnapSpeed PLAs plus a third-party silk and a third-party matte PLA; round 3 and the real-model prints used four Snapmaker SnapSpeed PLAs.
- **Quality by eye.** Strip starts and parts were judged from phone photos and videos (about 10-45 px/mm), so gaps below about 0.5 mm are not visible. Weights are from a kitchen scale with 1 g resolution.
- **Logger gaps.** On the long prints the logger missed 1-7 of the 70 toolchanges and has short sample gaps; affected values are left out, and per-use idle times on those prints are not reported.

## Safety

`u1_swaplog.py`, `u1_swaptime.py` and `u1_savings.py` only read. `u1_prime_experiment.py`, `u1_towerless.py` and `u1_swapless.py` produce G-code that moves a real machine and calls firmware macros in the middle of a print. Stay at the printer for first runs, start with an empty bed, and use them at your own risk.

## Prior art

Printing several layers per tool before swapping (interlayer tool clustering) was described by Petsiuk et al. in the Rapid Prototyping Journal (2024). `u1_swapless.py` is an independent implementation for the U1's Orca output. The measurement method and the U1 results in this repository are original.

## License

MIT, see `LICENSE`.
