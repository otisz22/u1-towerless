# U1 TowerLess

Multi-colour printing on the Snapmaker U1 without a prime tower: G-code post-processing tools, plus the measurement kit used to calibrate them.

> **Status (2026-12-20): work in progress.**
> The strip test has run once on a physical U1, and the fast dock prime works in the middle of a print. The strips have not been evaluated yet, and no real model has been printed with processed G-code. Treat everything as experimental.

## Why

On the U1 every toolchange is followed by a visit to the prime tower. On a real 4-colour print (see "Measured so far") the machine spent about twice as long at the tower as on the toolchange itself.

The U1 already has a discard and cleaning station next to each dock, and the stock start G-code uses it. TowerLess primes there (or inside hidden infill) after a toolchange, and sizes the prime by how long the tool has been idle.

## What is in the repository

| File | Purpose |
|---|---|
| `u1_towerless.py` | Post-processor. Takes G-code sliced **with the prime tower disabled** and adds idle-time-aware priming after each toolchange. |
| `u1_prime_experiment.py` | Generates a single-layer strip test print and turns your measurements into a calibration file. |
| `u1_swaplog.py` | Read-only Moonraker logger: active tool, live position, temperatures. |
| `u1_swaptime.py` | Computes toolchange duration, time at the prime tower and per-use idle times from a log. |
| `u1_swapless.py` | Experimental. Lets one tool print several layers in its own region before the next tool takes over, where colours are far enough apart. Verifies its own output and writes nothing if a check fails. |
| `OLVASSEL.md` | Hungarian notes with the step-by-step test procedure. |

Python 3, standard library only.

## Priming modes (`u1_towerless.py`)

- `dock`: after picking up the tool, de-retract and prime at the discard station next to the dock, let the machine clean the nozzle, then travel to the part. Built from macros found in the stock firmware: `MOVE_TO_DISCARD_FILAMENT_POSITION`, `INNER_CUTOFF_BASE_DISCARD`, `INNER_ROUGHLY_CLEAN_NOZZLE_BASE_DISCARD`, `INNER_DISCARD_FILAMENT_BASE_DISCARD` (or `INNER_PREEXTRUDE_FILAMENT` with `--dock-style stock`).
- `part`: the extra material goes into the part. It is only hidden if the first feature after the toolchange is infill.
- `auto` (default): `part` if the first feature after the toolchange is sparse infill, otherwise `dock`.

Files sliced with the prime tower enabled, and files that were already processed, are refused.

## Usage

```bash
# Slice in Snapmaker Orca with the prime tower switched off, export the G-code, then:
python3 u1_towerless.py model.gcode              # -> model_towerless.gcode + a CSV report
python3 u1_towerless.py --mode dock model.gcode
python3 u1_towerless.py --cal test_dir/calibration.json model.gcode

# Calibration strip test. Needs one real tower-less U1 G-code as a template for the start/end blocks.
python3 u1_prime_experiment.py gcode --template real.gcode --out test_dir --quick
python3 u1_prime_experiment.py analyze --results test_dir/results.csv --uses log/run1_uses.csv

# Read-only logging during any print, then timing analysis.
export U1_PRINTER=http://PRINTER_IP:7125
python3 u1_swaplog.py --out log/run1
python3 u1_swaptime.py log/run1_raw.csv --tower-box 212,0,271,62   # adjust the box to your tower position

# Experimental: fewer toolchanges.
python3 u1_swapless.py model.gcode -o model_sw.gcode
python3 u1_towerless.py --mode dock model_sw.gcode -o model_sw_tl.gcode
```

![Layout of the quick strip test](docs/strip_map_quick.svg)

## Measured so far

Read-only log of a 4-colour PLA print sliced with the prime tower (67 toolchanges in the file, 100.5 min print time), 2026-12-20. The log covers 88.7 minutes and 65 toolchanges, 0.5 s sampling:

| | Median | Mean | Range |
|---|---|---|---|
| Toolchange, from lift to lowering again (64 regular ones) | 5.6 s | 5.8 s | 5.0–6.9 s |
| Time at the prime tower after a toolchange | 10.7 s | 12.2 s | 10.1–24.0 s |
| Total cost of one toolchange with the tower | 17.2 s | 18.8 s | |

- 14.2 of the 88.7 logged minutes (16%) were spent at the prime tower.
- 5.87 g of the 41.29 g of filament (14%) went into the prime tower. This is calculated from the G-code, not weighed; the same calculation reproduces the slicer's per-tool totals.
- A tool waited between 81 and 495 s (median 211 s) before it was used again.

First strip test print (64 strips, 2026-12-20), logged the same way:

- It ran without an error: 63 toolchanges, 64 tool uses, 16.8 minutes for the strips.
- Plain toolchange (46 of them): median 6.1 s (4.3–6.6 s).
- Toolchange with the fast dock prime (14 of them): median 14.7 s (13.2–17.2 s), so the dock prime adds about 8.6 s.
- The measured strips saw idle times of 19–170 s. The strips have not been evaluated yet.

The per-toolchange tables behind these numbers are in `data/`.

## Second round (prepared, not printed yet)

`python3 u1_prime_experiment.py gcode --round2 --template real.gcode --out test_round2` generates a 148-strip test (48 measured strips, about 44 minutes) that asks whether the prime can be avoided altogether. Each treatment is used on all four tools at two idle levels, about 50–65 s and 180–225 s:

- `none`: stock start without a tower (baseline)
- `wipe`: brush the nozzle at the station, extrude nothing
- `r5`: 5 mm toolchange retraction instead of 10 mm
- `jit`: preheat 16 s before the toolchange instead of 30 s
- `dockQ2`: quicker dock prime, +2 mm
- `combo`: brush + 5 mm retraction + 16 s preheat

![Layout of the second-round strip test](docs/strip_map_round2.svg)

## Offline checks

- `u1_towerless.py` on a real tower-less U1 G-code with 18 toolchanges: every toolchange de-retract was found and rewritten, and per-tool extrusion totals differ from the original only by the planned extra prime. A second run on its own output is refused.
- `u1_swapless.py` on the same file: 18 toolchanges became 9. The built-in verification passed: all 46,787 extruding moves are present with the same tool, height and path; the retraction state is consistent; no travel passes close to higher, already printed material; the largest height difference while printing is 0.40 mm.
- On a synthetic file with objects placed close together, a deliberately broken variant (safety lift disabled) was rejected by the verifier.
- `u1_towerless.py` runs on SwapLess output.

## Not done yet, known limits

- No real model has been printed with processed G-code yet. The fast dock priming sequence has run 14 times in the strip test without an error; the print quality after it has not been evaluated.
- The default calibration curve is a placeholder, not a measurement. Run the strip test first.
- Time: the fast dock prime adds about 8.6 s to a toolchange, while the prime tower cost about 11 s per toolchange in the logged print. `dock` mode therefore saves only about 2–3 s per toolchange; `part` mode saves the whole tower time.
- The `u1_swapless.py` defaults `--clear-radius 8` and `--max-dz 0.6` are unmeasured placeholders. They depend on how far the nozzle tip protrudes below the rest of the toolhead.
- `u1_swapless.py` does not merge layers where colours touch, and never changes the first layer.
- Idle time is estimated from the G-code without acceleration.
- Only tried with G-code from Snapmaker Orca 2.4.1 (relative extrusion).

## Safety

These tools change G-code that moves a real machine, and they call firmware macros in the middle of a print. Stay at the printer for first runs, start with the strip test on an empty bed, and use at your own risk.

## Prior art

Printing several layers per tool before swapping (interlayer tool clustering) was described by Petsiuk et al. in the Rapid Prototyping Journal (2024). `u1_swapless.py` is an independent G-code post-processor written for the U1's Orca output.

## License

MIT, see `LICENSE`.

## Lab notes and the savings estimator

- [`LAB_NOTES.md`](LAB_NOTES.md): every measurement so far (tower cost, two strip-test rounds), with data files and pictures.
- `u1_savings.py`: reads a sliced G-code file and reports how much filament goes into the prime tower (computed from the file) and an estimate of the time spent there (toolchanges x a measured per-toolchange value, 11.2 s by default).

      python3 u1_savings.py model.gcode

- `tools/analyze_strip_log.py`: the per-treatment timing table for a strip test, from the logger's raw file and the plan (its output labels are in Hungarian for now).
