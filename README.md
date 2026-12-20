# U1 TowerLess

Multi-colour printing on the Snapmaker U1 without a prime tower: G-code post-processing tools, plus the measurement kit used to calibrate them.

> **Status (2026-12-20): work in progress. Nothing here has been validated by a print yet.**
> The code has been checked offline against real Snapmaker Orca G-code for the U1, and the timing numbers below were measured read-only on a physical U1. Processed G-code has not been printed. Treat everything as experimental.

## Why

On the U1 every toolchange is followed by a visit to the prime tower. On a real 4-colour print (see "Measured so far") the machine spent about twice as long at the tower as on the toolchange itself.

The U1 already has a discard and cleaning station next to each dock, and the stock start G-code uses it. TowerLess primes there (or inside hidden infill) after a toolchange, and sizes the prime by how long the tool has been idle.

## What is in the repository

| File | Purpose |
|---|---|
| `u1_towerless.py` | Post-processor. Takes G-code sliced **with the prime tower disabled** and adds idle-time-aware priming after each toolchange. |
| `u1_prime_experiment.py` | Generates a single-layer strip test print and turns your measurements into a calibration file. |
| `u1_swaplog.py` | Read-only Moonraker logger: active tool, live position, temperatures. |
| `u1_swaptime.py` | Computes toolchange duration and time spent at the prime tower from a log. |
| `u1_swapless.py` | Experimental. Lets one tool print several layers in its own region before the next tool takes over, where colours are far enough apart. Verifies its own output and writes nothing if a check fails. |
| `OLVASSEL.md` | Hungarian notes with the step-by-step test procedure. |

Python 3, standard library only. Console messages and code comments are currently in Hungarian.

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
python3 u1_towerless.py --cal kalibracio.json model.gcode

# Calibration strip test. Needs one real tower-less U1 G-code as a template for the start/end blocks.
python3 u1_prime_experiment.py gcode --template real.gcode --out test_dir --quick
python3 u1_prime_experiment.py analyze --results test_dir/eredmeny.csv --uses log/run1_uses.csv

# Read-only logging during any print, then timing analysis.
export U1_PRINTER=http://PRINTER_IP:7125
python3 u1_swaplog.py --out log/run1
python3 u1_swaptime.py log/run1_raw.csv --tower-box 212,0,271,62   # adjust the box to your tower position

# Experimental: fewer toolchanges.
python3 u1_swapless.py model.gcode -o model_sw.gcode
python3 u1_towerless.py --mode dock model_sw.gcode -o model_sw_tl.gcode
```

![Layout of the quick strip test](docs/terkep_gyors.svg)

## Measured so far

Read-only log of a 4-colour PLA print sliced with the prime tower (67 toolchanges in the file), 2026-12-20. First 38 minutes of the print, 27 regular toolchanges, 0.5 s sampling:

| | Median | Mean | Range |
|---|---|---|---|
| Toolchange, from lift to lowering again | 5.6 s | 5.8 s | 5.1–6.8 s |
| Time at the prime tower after a toolchange | 10.6 s | 12.9 s | 10.3–24.0 s |
| Total cost of one toolchange with the tower | 17.2 s | 19.4 s | |

6.5 of the 38 logged minutes were spent at the prime tower.

## Offline checks

- `u1_towerless.py` on a real tower-less U1 G-code with 18 toolchanges: every toolchange de-retract was found and rewritten, and per-tool extrusion totals differ from the original only by the planned extra prime. A second run on its own output is refused.
- `u1_swapless.py` on the same file: 18 toolchanges became 9. The built-in verification passed: all 46,787 extruding moves are present with the same tool, height and path; the retraction state is consistent; no travel passes close to higher, already printed material; the largest height difference while printing is 0.40 mm.
- On a synthetic file with objects placed close together, a deliberately broken variant (safety lift disabled) was rejected by the verifier.
- `u1_towerless.py` runs on SwapLess output.

## Not done yet, known limits

- No print has been made with processed G-code. The dock priming sequence is assembled from stock macros, but has not run in the middle of a print.
- The default calibration curve is a placeholder, not a measurement. Run the strip test first.
- The duration of the dock prime is not measured, so the net time saving is unknown.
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
