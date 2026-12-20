#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 TowerLess v0.2 - multi-colour printing on the Snapmaker U1 without a prime tower.

Post-processor for G-code sliced by Snapmaker Orca (2.4.x) with the prime tower
DISABLED. At every toolchange it:
  1. estimates how long the tool being picked up has been idle,
  2. reads the extra prime it needs from the calibration curve,
  3. and decides where that prime goes:
     - "part": inside the part, if the first feature after the change is hidden (infill),
     - "dock": at the machine's own discard/cleaning station next to the dock
               (MOVE_TO_DISCARD_FILAMENT_POSITION + the stock cleaning macros),
               so the nozzle is clean and under pressure when it reaches the part.

The structure it relies on (checked against real U1 G-code, 2026-12-20):
  ; filament end gcode
  M104 S70 T1 ; ... ;cooldown
  ; Change Tool1 -> Tool0 (layer 1)
  ...
  M104 S220 T0
  M400
  T0
  [SM_PRINT_PREEXTRUDE_FILAMENT INDEX=n]
  G90
  M106 ...
  G1 Z.. / G1 X.. Y.. / G1 Z..
  G1 E10 F1800          <- de-retract of the toolchange retraction
  ;TYPE:Inner wall

Usage:
  python3 u1_towerless.py file.gcode                 -> file_towerless.gcode
  python3 u1_towerless.py --mode dock file.gcode
  python3 u1_towerless.py --cal calibration.json file.gcode
  python3 u1_towerless.py --inplace file.gcode       (as an Orca post-processing script)
Uses the Python standard library only.
"""
import argparse
import csv
import json
import math
import os
import re
import sys

VERSION = "0.2"
MARK = "; TOWERLESS v"

RE_T = re.compile(r'^T(\d+)\s*$')
RE_CHANGE = re.compile(r'^; Change Tool(\d+) -> Tool(\d+) \(layer (-?\d+)\)')
RE_WORD = re.compile(r'([XYZEFPSIJ])(-?\d*\.?\d+)')
RE_TYPE = re.compile(r'^;TYPE:(.+?)\s*$')
RE_CFG = re.compile(r'^; ([a-zA-Z_0-9]+) = (.*)$')
RE_M104 = re.compile(r'^M104 S(\d+) T(\d+)')

MOVES = ("G0 ", "G1 ", "G2 ", "G3 ")  # arcs are estimated by their chord length
FIL_AREA = math.pi * (1.75 / 2.0) ** 2  # mm2

# UNMEASURED defaults: they only let the program run without a calibration.
# The real curve is written by the "analyze" step of u1_prime_experiment.py.
DEFAULT_CAL = {
    "source": "default-unmeasured",
    "swap_time_s": 6.0,   # measured 2026-12-20: 27 toolchanges, median 5.6 s (u1_swaptime.py)
    "prime_feed": 360,
    "points": [[0, 0.0], [30, 0.5], [120, 1.5], [300, 3.0]],
    "per_tool": {},
    "max_extra_mm": 8.0,
}


def load_cal(path):
    cal = dict(DEFAULT_CAL)
    if path:
        with open(path, encoding="utf-8") as f:
            cal.update(json.load(f))
    return cal


def cal_extra(cal, idle_s, tool):
    """Extra prime (mm of filament) as a function of idle time, linearly interpolated."""
    pts = cal.get("per_tool", {}).get(str(tool)) or cal["points"]
    pts = sorted((float(a), float(b)) for a, b in pts)
    if idle_s <= pts[0][0]:
        v = pts[0][1]
    elif idle_s >= pts[-1][0]:
        v = pts[-1][1]
    else:
        v = pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= idle_s <= x1:
                v = y0 + (y1 - y0) * (idle_s - x0) / (x1 - x0) if x1 > x0 else y1
                break
    return max(0.0, min(float(cal.get("max_extra_mm", 8.0)), v))


def cfg_list(cfg, key, idx, default):
    raw = cfg.get(key)
    if raw is None:
        return default
    parts = [p.strip().strip('"') for p in re.split(r'[;,]', raw) if p.strip() != ""]
    if not parts:
        return default
    val = parts[idx] if idx < len(parts) else parts[-1]
    try:
        return float(val)
    except ValueError:
        return default


def dock_block(tool, temp, length, retract, style="fast", feed=360, dwell_ms=2000,
               clean_action=1, note="", fast_len=0.0):
    """G-code for priming and cleaning at the discard station next to the dock.

    style="stock": the machine's own INNER_PREEXTRUDE_FILAMENT macro (5 s cooling,
                   long cleaning) - slower, but the unchanged factory routine.
    style="fast":  a shorter sequence assembled from the same factory building blocks.
    style="quick": like "fast", but the first fast_len mm (the toolchange retraction) are
                   refilled at the normal de-retract speed, and the temperature check does
                   not wait for the heater to settle. Not yet measured on the printer.
    """
    out = ["; TOWERLESS_DOCK_BEGIN T%d len=%.2f retract=%.2f %s" % (tool, length, retract, note)]
    if style == "stock":
        out.append("INNER_PREEXTRUDE_FILAMENT TEMP=%d LENGTH=%.2f SPEED=%d RETRACT_LENGTH=%.2f"
                   % (temp, length, feed, retract))
    elif style == "quick":
        quick = min(length, max(0.0, fast_len))
        out += [
            "SAVE_GCODE_STATE NAME=towerless",
            "MOVE_TO_DISCARD_FILAMENT_POSITION",
            "TEMPERATURE_WAIT SENSOR=%s MINIMUM=%d" % ("extruder" if tool == 0 else "extruder%d" % tool, temp - 5),
            "M83",
        ]
        if quick > 0:
            out.append("G1 E%.3f F1800" % quick)
        if length - quick > 0.0005:
            out.append("G1 E%.3f F%d" % (length - quick, feed))
        out += [
            "G1 E-%.3f F1800" % retract,
            "M400",
            "M106 S255",
            "G4 P%d" % dwell_ms,
            "INNER_CUTOFF_BASE_DISCARD",
            "INNER_ROUGHLY_CLEAN_NOZZLE_BASE_DISCARD ACTION=%d" % clean_action,
            "INNER_DISCARD_FILAMENT_BASE_DISCARD",
            "MOVE_TO_XY_IDLE_POSITION_EXTRUDER",
            "M400",
            "RESTORE_GCODE_STATE NAME=towerless",
        ]
    else:
        out += [
            "SAVE_GCODE_STATE NAME=towerless",
            "MOVE_TO_DISCARD_FILAMENT_POSITION",
            "M109 S%d" % temp,
            "M83",
            "G1 E%.3f F%d" % (length, feed),
            "G1 E-%.3f F1800" % retract,
            "M400",
            "M106 S255",
            "G4 P%d" % dwell_ms,
            "INNER_CUTOFF_BASE_DISCARD",
            "INNER_ROUGHLY_CLEAN_NOZZLE_BASE_DISCARD ACTION=%d" % clean_action,
            "INNER_DISCARD_FILAMENT_BASE_DISCARD",
            "MOVE_TO_XY_IDLE_POSITION_EXTRUDER",   # leave the station straight out, like the stock macro
            "M400",
            "RESTORE_GCODE_STATE NAME=towerless",
        ]
    out.append("; TOWERLESS_DOCK_END")
    return out


def wipe_block(tool, note=""):
    """Brushes the nozzle at the station next to the dock without extruding anything.

    ROUGHLY_CLEAN_NOZZLE is the stock macro (move to the station + brush); afterwards the
    tool leaves the station straight out, like after the stock cleaning in the start G-code.
    """
    return ["; TOWERLESS_WIPE_BEGIN T%d %s" % (tool, note),
            "SAVE_GCODE_STATE NAME=towerless",
            "ROUGHLY_CLEAN_NOZZLE ACTION=1",
            "MOVE_TO_XY_IDLE_POSITION_EXTRUDER",
            "M400",
            "RESTORE_GCODE_STATE NAME=towerless",
            "; TOWERLESS_WIPE_END"]


def words(line):
    code = line.split(";", 1)[0]
    return {k: float(v) for k, v in RE_WORD.findall(code)}


def process(lines, cal, mode="auto", dock_style="fast", hidden=("Sparse infill",),
            dwell_ms=2000, dock_min_idle=0.0, force=False):
    """Returns (new_lines, records, summary)."""
    cfg = {}
    for ln in lines:
        m = RE_CFG.match(ln)
        if m:
            cfg[m.group(1)] = m.group(2)
    if any(ln.startswith(MARK) for ln in lines):
        raise SystemExit("ERROR: this file has already been processed (it contains a TOWERLESS marker).")
    if cfg.get("use_relative_e_distances", "1").strip() != "1":
        raise SystemExit("ERROR: the file does not use relative extrusion; that is not supported.")
    tower_on = cfg.get("enable_prime_tower", "0").strip() == "1"
    if tower_on and not force:
        raise SystemExit("ERROR: the file was sliced with the prime tower ENABLED. Slice without the "
                         "tower (enable_prime_tower = 0), or use --force.")

    try:
        body_start = next(i for i, ln in enumerate(lines) if ln.startswith(";LAYER_CHANGE"))
    except StopIteration:
        raise SystemExit("ERROR: no ;LAYER_CHANGE in the file - is this Orca G-code?")
    body_end = len(lines)
    for i in range(len(lines) - 1, body_start, -1):
        if lines[i].startswith("PRINT_END") or lines[i].startswith("; EXECUTABLE_BLOCK_END"):
            body_end = i
    swap_time = float(cal.get("swap_time_s", 6.0))
    prime_feed = int(cal.get("prime_feed", 360))

    # initial tool: the last T before the body
    cur = 0
    for ln in lines[:body_start]:
        m = RE_T.match(ln)
        if m:
            cur = int(m.group(1))

    pos = [None, None, None]
    feed = 3000.0
    clock = 0.0
    net = {}           # per tool: E relative to the "primed" state (<= 0)
    last_ext = {}      # per tool: time of the last real extrusion
    last_ext[cur] = 0.0
    records = []
    insert_after = {}  # line index -> lines to insert
    replace = {}       # line index -> new line
    layer = 0

    i = body_start
    while i < body_end:
        ln = lines[i]
        if ln.startswith(";LAYER_CHANGE"):
            layer += 1
        elif ln[:3] in MOVES:
            w = words(ln)
            if "F" in w and w["F"] > 0:
                feed = w["F"]
            new = [w.get("X", pos[0]), w.get("Y", pos[1]), w.get("Z", pos[2])]
            dist = 0.0
            if any(k in w for k in "XYZ"):
                d2 = 0.0
                for a, b in zip(pos, new):
                    if a is not None and b is not None:
                        d2 += (b - a) ** 2
                dist = math.sqrt(d2)
            e = w.get("E", 0.0)
            has_xy = ("X" in w) or ("Y" in w)
            if dist == 0.0 and e != 0.0:
                dist = abs(e)
            if feed > 0:
                clock += dist / (feed / 60.0)
            pos = new
            if e > 0 and has_xy:
                net[cur] = 0.0
                last_ext[cur] = clock
            elif e != 0.0:
                net[cur] = min(0.0, net.get(cur, 0.0) + e)
        elif ln.startswith("G4"):
            w = words(ln)
            clock += w.get("P", 0.0) / 1000.0 + w.get("S", 0.0)
        else:
            m = RE_T.match(ln)
            if m and int(m.group(1)) != cur:
                new_tool = int(m.group(1))
                rec = {"line": i + 1, "layer": layer, "from": cur, "to": new_tool,
                       "idle_s": None, "extra_mm": 0.0, "mode": "skip", "first_type": "",
                       "note": ""}
                # temperature from the toolchange block
                temp = None
                for j in range(i - 1, max(body_start, i - 12), -1):
                    mm = RE_M104.match(lines[j])
                    if mm and int(mm.group(2)) == new_tool:
                        temp = int(mm.group(1))
                        break
                # look ahead: pre-extrude line, de-retract, first feature
                pre_idx = i + 1 if lines[i + 1].startswith("SM_PRINT_PREEXTRUDE_FILAMENT") else None
                deret_idx, deret_val, first_type = None, None, ""
                for j in range(i + 1, min(body_end, i + 120)):
                    lj = lines[j]
                    mt = RE_TYPE.match(lj)
                    if mt and mt.group(1) != "Custom" and not first_type:
                        first_type = mt.group(1)
                    if lj[:3] in MOVES:
                        wj = words(lj)
                        ej = wj.get("E", 0.0)
                        xy = ("X" in wj) or ("Y" in wj)
                        if ej > 0 and not xy and "Z" not in wj:
                            deret_idx, deret_val = j, ej
                        if ej > 0 and xy:
                            break
                    if RE_T.match(lj):
                        break
                rec["first_type"] = first_type
                expected = -net.get(new_tool, 0.0)
                normal = cfg_list(cfg, "retraction_length", new_tool, 1.5)
                if new_tool not in last_ext:
                    rec["note"] = "first use - handled by the machine's own pre-extrusion"
                elif temp is None:
                    rec["note"] = "tool temperature not found in the toolchange block"
                elif deret_idx is None or abs(deret_val - expected) > 0.25:
                    rec["note"] = "de-retract could not be identified (expected %.2f, found %s)" % (
                        expected, "-" if deret_val is None else "%.2f" % deret_val)
                elif expected < normal + 0.5:
                    rec["note"] = "no toolchange retraction (%.2f mm)" % expected
                else:
                    idle = clock - last_ext[new_tool] + swap_time
                    extra = cal_extra(cal, idle, new_tool)
                    rec["idle_s"] = round(idle, 1)
                    rec["extra_mm"] = round(extra, 3)
                    m_eff = mode
                    if mode == "auto":
                        m_eff = "part" if first_type in hidden else "dock"
                    if m_eff == "dock" and idle < dock_min_idle:
                        m_eff = "part"
                    if m_eff == "dock":
                        blk = dock_block(new_tool, temp, expected + extra, normal, style=dock_style,
                                         feed=prime_feed,
                                         dwell_ms=min(dwell_ms, 500) if dock_style == "quick" else dwell_ms,
                                         fast_len=expected,
                                         note="idle=%.0fs extra=%.2f" % (idle, extra))
                        at = pre_idx if pre_idx is not None else i
                        insert_after[at] = blk
                        replace[deret_idx] = "G1 E%.3f F1800 ; TOWERLESS (after dock)" % normal
                        rec["mode"] = "dock"
                    elif m_eff == "part":
                        if extra > 0.0005:
                            insert_after[deret_idx] = [
                                "G1 E%.3f F%d ; TOWERLESS part prime idle=%.0fs" % (extra, prime_feed, idle)]
                        rec["mode"] = "part"
                    else:
                        rec["mode"] = "off"
                clock += swap_time
                cur = new_tool
                pos = [None, None, pos[2]]
                records.append(rec)
        i += 1

    out = []
    for idx, ln in enumerate(lines):
        if idx == body_start:
            out.append("%s%s mode=%s dock=%s cal=%s" % (MARK, VERSION, mode, dock_style,
                                                       cal.get("source", "?")))
        out.append(replace.get(idx, ln))
        if idx in insert_after:
            out.extend(insert_after[idx])

    done = [r for r in records if r["mode"] in ("dock", "part")]
    prime_vol = cfg_list(cfg, "prime_volume", 0, 45.0)
    summary = {
        "swaps": len(records),
        "dock": sum(1 for r in records if r["mode"] == "dock"),
        "part": sum(1 for r in records if r["mode"] == "part"),
        "skipped": sum(1 for r in records if r["mode"] == "skip"),
        "extra_mm_total": round(sum(r["extra_mm"] for r in done), 2),
        "tower_prime_mm_equiv": round(len(records) * prime_vol / FIL_AREA, 1),
        "prime_volume_cfg": prime_vol,
        "calibration": cal.get("source", "?"),
        "is_infill_first": cfg.get("is_infill_first", "?"),
        "print_time_est_s": round(clock),
    }
    return out, records, summary


def e_balance(lines):
    """Total E per tool from the move lines (for verification)."""
    cur, tot = 0, {}
    for ln in lines:
        m = RE_T.match(ln)
        if m:
            cur = int(m.group(1))
        elif ln[:3] in MOVES:
            e = words(ln).get("E")
            if e is not None:
                tot[cur] = tot.get(cur, 0.0) + e
    return tot


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 TowerLess post-processor")
    ap.add_argument("gcode")
    ap.add_argument("--mode", choices=["auto", "dock", "part", "off"], default="auto")
    ap.add_argument("--dock-style", choices=["fast", "quick", "stock"], default="fast",
                    help="quick is experimental: not yet measured on the printer")
    ap.add_argument("--dwell-ms", type=int, default=2000)
    ap.add_argument("--dock-min-idle", type=float, default=0.0)
    ap.add_argument("--hidden", default="Sparse infill",
                    help="comma-separated ;TYPE: names that count as hidden")
    ap.add_argument("--cal", default=None, help="calibration JSON")
    ap.add_argument("--inplace", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("-o", "--out", default=None)
    a = ap.parse_args(argv)

    with open(a.gcode, encoding="utf-8", errors="replace", newline="") as f:
        raw = f.read()
    nl = "\r\n" if "\r\n" in raw[:4000] else "\n"
    lines = raw.split(nl)
    cal = load_cal(a.cal)
    hidden = tuple(s.strip() for s in a.hidden.split(",") if s.strip())
    out, recs, summ = process(lines, cal, a.mode, a.dock_style, hidden, a.dwell_ms,
                              a.dock_min_idle, a.force)

    inplace = a.inplace or bool(os.environ.get("SLIC3R_PP_OUTPUT_NAME"))
    dst = a.gcode if inplace else (a.out or re.sub(r'(\.gcode)?$', '_towerless.gcode', a.gcode, 1))
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(nl.join(out))
    rep = re.sub(r'\.gcode$', '', dst) + ".towerless.csv"
    with open(rep, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["line", "layer", "from", "to", "idle_s", "extra_mm",
                                           "mode", "first_type", "note"])
        wr.writeheader()
        wr.writerows(recs)

    b0, b1 = e_balance(lines), e_balance(out)
    print("TowerLess v%s  ->  %s" % (VERSION, dst))
    print("  toolchanges: %(swaps)d | dock primes: %(dock)d | in-part primes: %(part)d | skipped: %(skipped)d" % summ)
    print("  extra prime in total: %.2f mm of filament (%.2f g PLA)" % (
        summ["extra_mm_total"], summ["extra_mm_total"] * FIL_AREA * 1.24 / 1000.0))
    print("  for comparison (calculated): a tower with %d toolchanges x %.0f mm3 = %.1f mm of filament" % (
        summ["swaps"], summ["prime_volume_cfg"], summ["tower_prime_mm_equiv"]))
    print("  calibration: %s%s" % (summ["calibration"],
          "  <-- UNMEASURED default!" if summ["calibration"] == "default-unmeasured" else ""))
    if a.mode in ("auto", "part") and summ["is_infill_first"].strip() != "1":
        print("  WARNING: is_infill_first = %s. For in-part priming, slice with "
              "'Print infill first' enabled." % summ["is_infill_first"])
    print("  G1 E balance per tool (before -> after, mm):")
    for t in sorted(set(b0) | set(b1)):
        print("    T%d: %.2f -> %.2f (difference %+.2f)" % (t, b0.get(t, 0), b1.get(t, 0),
                                                           b1.get(t, 0) - b0.get(t, 0)))
    print("  details: %s" % rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
