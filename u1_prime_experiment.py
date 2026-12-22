#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 prime experiment: how much priming does a toolchange need without a prime tower?

Single-layer test print: every tool use is one strip, 50 mm long and 6 lines wide.
The start of the FIRST line of a strip shows how "empty" the nozzle is after a
toolchange: if a piece is missing at the front-left corner, measure its length (mm).
Idle times come from the order of the strips (there is no artificial waiting):
  - round-robin phase: each tool rests for about 3 steps,
  - pair phase: two tools alternate (about 1 step of rest) while the other two
    rest for a long time, then those two come next (long idle time).
Treatments (TREAT): stock tower-less start, dock prime (stock and fast variant,
+0 / +2 mm), in-part +2 mm.

The toolchange blocks copy real Snapmaker Orca 2.4.1 output; the start and the end
of the print come from a real U1 G-code that uses all 4 tools (the template).

  python3 u1_prime_experiment.py plan    --out DIR [--quick]
  python3 u1_prime_experiment.py gcode   --template real.gcode --out DIR [--quick] [--printer URL]
  python3 u1_prime_experiment.py analyze --results DIR/results.csv [--uses log_uses.csv]
"""
import argparse
import csv
import json
import math
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from u1_towerless import dock_block, wipe_block, FIL_AREA, RE_T, RE_CFG, cfg_list  # noqa: E402

TREAT = {
    "first":  dict(kind="none", extra=0.0, desc="warm-up (not measured)"),
    "none":   dict(kind="none", extra=0.0, desc="stock start, no tower"),
    "dockS2": dict(kind="dock", style="stock", extra=2.0, desc="dock prime, stock macro, +2 mm"),
    "dockF0": dict(kind="dock", style="fast", extra=0.0, desc="dock prime, fast, +0 mm"),
    "dockF2": dict(kind="dock", style="fast", extra=2.0, desc="dock prime, fast, +2 mm"),
    "part2":  dict(kind="part", extra=2.0, desc="in-part +2 mm"),
    # second round: ways to need no prime at all
    "wipe":   dict(kind="wipe", extra=0.0, desc="brush only at the station, nothing extruded"),
    "r5":     dict(kind="none", extra=0.0, rtc=5.0, desc="toolchange retraction 5 mm instead of 10"),
    "jit":    dict(kind="none", extra=0.0, lead=16.0,
                   desc="preheat 16 s before the toolchange instead of 30 s"),
    "dockQ2": dict(kind="dock", style="quick", extra=2.0, desc="dock prime, quick, +2 mm"),
    "combo":  dict(kind="wipe", extra=0.0, rtc=5.0, lead=16.0,
                   desc="brush only + 5 mm retraction + 16 s preheat"),
    # third round: standby temperature while parked (stock profile: -150 C, so about 70 C)
    "sb60":   dict(kind="none", extra=0.0, sb=-60.0, desc="parked at print temp -60 C (stock: -150 C)"),
    "sb30":   dict(kind="none", extra=0.0, sb=-30.0, desc="parked at print temp -30 C"),
    "sb0":    dict(kind="none", extra=0.0, sb=0.0, desc="parked at print temp (no cool-down)"),
}
COST_ORDER = ["none", "jit", "r5", "part2", "wipe", "combo", "dockQ2", "dockF0", "dockF2", "dockS2"]
# Times (s) used ONLY for scheduling; the real values are measured by u1_swaplog.py.
# swap and dock_fast were measured on 2026-12-20 (medians 6.1 and 8.6 s); the rest are estimates.
EST = dict(swap=6.1, dock_stock=12.0, dock_fast=8.6, dock_quick=5.0, wipe=2.0, part=0.4)
PREHEAT_LEAD = 30.0    # s before the toolchange, like the slicer's "preheat time"


def overhead(treat):
    """Extra time a treatment adds to a toolchange (s)."""
    k = TREAT[treat]
    if k["kind"] == "dock":
        return EST["dock_" + k["style"]]
    return EST.get(k["kind"], 0.0)

LENGTH = 50.0      # strip length, mm
N_LINES = 6
PITCH = 0.45
ROW_PITCH = 5.2
COL_PITCH = 62.0
X_MIN, Y_MIN = 12.0, 22.0
ROWS = 44
COLS = 4
BED = 270.0
PALETTE = ["#222222", "#d9d5d0", "#f78e0e", "#e72f1d"]


def e_per_mm(width, height, flow):
    area = (width - height) * height + math.pi * (height / 2.0) ** 2
    return area / FIL_AREA * flow


def build_plan(tools, treatments, levels, long_treat, sparse=False, filler_feed=3000.0):
    t0, t1, t2, t3 = tools
    uses = []

    def add(tool, phase, treat, measured, filler=False):
        uses.append(dict(tool=tool, phase=phase, treat=treat, measured=measured,
                         feed=filler_feed if filler else 3000.0))

    for t in tools:
        add(t, "warmup", "first", False)
    for tr in treatments:
        for t in tools:
            add(t, "rr", tr, True)
    def strip_time(feed):
        return N_LINES * LENGTH / (feed / 60.0) + 1.5

    if sparse:
        # the pair strips only pass the time: plain toolchanges, optionally printed slower
        step = EST["swap"] + strip_time(filler_feed)
    else:
        step = EST["swap"] + strip_time(3000.0) + sum(overhead(tr) for tr in treatments) / len(treatments)
    for li, level in enumerate(levels):
        k = max(3, int(math.ceil(level / step)))
        trs = treatments if li == 0 else long_treat
        for tr in trs:
            for (a, b), (c, d) in (((t0, t1), (t2, t3)), ((t2, t3), (t0, t1))):
                for s in range(k):
                    w = a if s % 2 == 0 else b
                    if sparse:
                        add(w, "pair%d" % level, "none", False, filler=True)
                    elif s < 2:
                        add(w, "pair%d" % level, "none", False)
                    else:
                        add(w, "pair%d" % level, treatments[(s - 2) % len(treatments)], True)
                add(c, "long%d" % level, tr, True)
                add(d, "long%d" % level, tr, True)
    if len(uses) > ROWS * COLS:
        raise SystemExit("ERROR: %d strips do not fit on the bed (max %d). Remove a level or a treatment."
                         % (len(uses), ROWS * COLS))
    # layout + time simulation
    t = 0.0
    last_end = {}
    for i, u in enumerate(uses):
        if i > 0 and uses[i - 1]["tool"] == u["tool"]:
            raise SystemExit("internal error: two consecutive uses with the same tool")
        u["idx"] = i + 1
        u["col"], u["row"] = i // ROWS, i % ROWS
        u["x0"] = X_MIN + u["col"] * COL_PITCH
        u["y0"] = Y_MIN + u["row"] * ROW_PITCH
        dt = 0.0 if i == 0 else EST["swap"] + overhead(u["treat"])
        u["start_s"] = t + dt
        u["end_s"] = u["start_s"] + strip_time(u["feed"])
        u["idle_plan_s"] = (u["start_s"] - last_end[u["tool"]]) if u["tool"] in last_end else None
        last_end[u["tool"]] = u["end_s"]
        t = u["end_s"]
        u["preheat"] = []
    # preheat ahead of the toolchange, like the slicer's "preheat time"; the command is placed
    # in front of the line that is being printed at that moment
    prev_use = {}
    for i, u in enumerate(uses):
        p = prev_use.get(u["tool"], -1)
        lead = TREAT[u["treat"]].get("lead", PREHEAT_LEAD)
        place = None
        if i > 0:
            t_cmd = uses[i - 1]["end_s"] - lead
            for j in range(i - 1, p, -1):
                if uses[j]["start_s"] <= t_cmd:
                    done = int((t_cmd - uses[j]["start_s"]) / (LENGTH / (uses[j]["feed"] / 60.0) + 0.1))
                    place = (j, min(done, N_LINES - 1))
                    break
            if place is None and p >= 0 and p + 1 < i:
                # used again within the preheat time: reheat right away, so the tool does not
                # cool down through a short pause
                place = (p + 1, 0)
        if place:
            uses[place[0]]["preheat"].append((u["tool"], place[1]))
        prev_use[u["tool"]] = i
    # toolchange retraction: a treatment may ask for a shorter one; it is applied when the tool
    # is put away before that use, and refilled by the same amount when it comes back
    nxt = {}
    for u in reversed(uses):
        u["rtc_exit"] = TREAT[nxt[u["tool"]]["treat"]].get("rtc") if u["tool"] in nxt else None
        # standby temperature while the tool is parked before its next use
        u["sb_exit"] = TREAT[nxt[u["tool"]]["treat"]].get("sb") if u["tool"] in nxt else None
        nxt[u["tool"]] = u
    prev = {}
    for u in uses:
        u["rtc_in"] = prev[u["tool"]]["rtc_exit"] if u["tool"] in prev else None
        prev[u["tool"]] = u
    return uses


def write_plan_files(uses, outdir, colors):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "plan.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["idx", "column", "row", "tool", "phase", "treatment", "measured", "planned_idle_s",
                    "x0", "y0"])
        for u in uses:
            w.writerow([u["idx"], u["col"] + 1, u["row"] + 1, u["tool"] + 1, u["phase"], u["treat"],
                        int(u["measured"]),
                        "" if u["idle_plan_s"] is None else round(u["idle_plan_s"]),
                        u["x0"], round(u["y0"], 2)])
    res = os.path.join(outdir, "results.csv")
    if not os.path.exists(res):
        with open(res, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["idx", "column", "row", "tool", "phase", "treatment", "planned_idle_s",
                        "gap_mm", "note"])
            for u in uses:
                if u["measured"]:
                    w.writerow([u["idx"], u["col"] + 1, u["row"] + 1, u["tool"] + 1, u["phase"],
                                u["treat"], round(u["idle_plan_s"]), "", ""])
    # map (SVG): front = bottom, the way you see the bed when standing in front of the machine
    s = 3.4
    W, H = BED * s + 20, BED * s + 200
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
         'font-family="Helvetica,Arial,sans-serif">' % (W, H, W, H),
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         '<rect x="10" y="10" width="%.0f" height="%.0f" fill="#3b3b3b" stroke="#000"/>' % (BED * s, BED * s)]
    for u in uses:
        x = 10 + u["x0"] * s
        y = 10 + (BED - u["y0"] - N_LINES * PITCH) * s
        col = colors[u["tool"] % len(colors)]
        op = "1" if u["measured"] else "0.45"
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" opacity="%s"/>'
                 % (x, y, LENGTH * s, N_LINES * PITCH * s, col, op))
        if u["measured"]:
            lab = "%d  %s  %ds" % (u["idx"], u["treat"], round(u["idle_plan_s"]))
            o.append('<text x="%.1f" y="%.1f" font-size="9.5" fill="#ffffff">%s</text>'
                     % (x + 2, y - 2.5, lab))
            o.append('<circle cx="%.1f" cy="%.1f" r="3" fill="none" stroke="#00e5ff" stroke-width="1.2"/>'
                     % (x, y + N_LINES * PITCH * s))
    yb = BED * s + 30
    o.append('<text x="10" y="%.0f" font-size="15" font-weight="bold">U1 prime experiment: %d strips, '
             '%d of them measured. Front = bottom.</text>' % (yb, len(uses), sum(1 for u in uses if u["measured"])))
    o.append('<text x="10" y="%.0f" font-size="13">Turquoise circle = front-left corner, where the first line '
             'starts. Material missing there? Write its length (mm) into results.csv.</text>' % (yb + 20))
    o.append('<text x="10" y="%.0f" font-size="13">Label: number, treatment, planned idle time. '
             'Faint strip = filler, not measured.</text>' % (yb + 38))
    yy = yb + 58
    used = set(u["treat"] for u in uses)
    for k in [k for k in COST_ORDER if k in used]:
        o.append('<text x="10" y="%.0f" font-size="12">%s = %s</text>' % (yy, k, TREAT[k]["desc"]))
        yy += 16
    o.append("</svg>")
    with open(os.path.join(outdir, "map.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join(o))


def split_template(lines):
    i0 = next(i for i, ln in enumerate(lines) if ln.startswith(";LAYER_CHANGE"))
    i1 = next(i for i in range(i0, i0 + 60) if lines[i].startswith("SET_PRINT_STATS_INFO"))
    pe = max(i for i, ln in enumerate(lines) if ln.startswith("PRINT_END"))
    tb = max(i for i in range(pe) if lines[i].startswith(";TYPE:Custom"))
    if tb < i1:
        raise SystemExit("ERROR: cannot find the closing ';TYPE:Custom' block at the end of the template.")
    return lines[:i0], lines[i0:i1 + 1], lines[tb:]


def gen_gcode(uses, tpl_lines):
    cfg = {}
    for ln in tpl_lines:
        m = RE_CFG.match(ln)
        if m:
            cfg[m.group(1)] = m.group(2)
    if cfg.get("use_relative_e_distances", "1").strip() != "1":
        raise SystemExit("ERROR: the template does not use relative extrusion.")
    head, lc, tail = split_template(tpl_lines)
    initial = 0
    for ln in head:
        m = RE_T.match(ln)
        if m:
            initial = int(m.group(1))
    fed = set(int(x) for ln in head for x in re.findall(r'^SM_PRINT_AUTO_FEED EXTRUDER=(\d+)', ln))
    need = set(u["tool"] for u in uses)
    if not need <= fed:
        raise SystemExit("ERROR: the template's start block only prepares tools %s, the plan needs %s."
                         % (sorted(fed), sorted(need)))
    if uses[0]["tool"] != initial:
        raise SystemExit("ERROR: the first tool of the plan (T%d) is not the template's initial tool (T%d)."
                         % (uses[0]["tool"], initial))
    z = 0.25
    for ln in lc:
        m = re.match(r'^;Z:([\d.]+)', ln)
        if m:
            z = float(m.group(1))
    r0 = 0.0
    for ln in lc:
        m = re.match(r'^G1 E-([\d.]+) F', ln)
        if m:
            r0 = float(m.group(1))
    flow = cfg_list(cfg, "filament_flow_ratio", 0, 0.98)
    epm = e_per_mm(0.5, z, flow)
    ooze = cfg.get("ooze_prevention", "1").strip() == "1"
    delta = cfg_list(cfg, "standby_temperature_delta", 0, -150.0)

    def temp(t):
        return int(cfg_list(cfg, "nozzle_temperature_initial_layer", t,
                            cfg_list(cfg, "nozzle_temperature", t, 220.0)))

    def rtc(t):
        return cfg_list(cfg, "retract_length_toolchange", t, 10.0)

    def rn(t):
        return cfg_list(cfg, "retraction_length", t, 1.5)

    est_min = int(math.ceil(uses[-1]["end_s"] / 60.0)) + 10
    out = []
    for ln in head:
        if ln.startswith("EXCLUDE_OBJECT_DEFINE"):
            continue
        ln = re.sub(r'TOTAL_LAYER=\d+', 'TOTAL_LAYER=1', ln)
        ln = re.sub(r'^; total layer number: \d+', '; total layer number: 1', ln)
        ln = re.sub(r'^M73 P0 R\d+', 'M73 P0 R%d' % est_min, ln)
        out.append(ln)
    body_start = len(out)
    out += [re.sub(r'TOTAL_LAYER=\d+', 'TOTAL_LAYER=1', ln) for ln in lc]
    g = out.append
    g("; === U1 prime experiment: %d strips (generated by u1_prime_experiment.py) ===" % len(uses))
    for t in sorted(need - {initial}):
        g("M104 S%d T%d ; warm up for the first use" % (temp(t), t))
    seen = set()
    end_xy = None
    for i, u in enumerate(uses):
        t = u["tool"]
        d = TREAT[u["treat"]]
        x0, y0 = u["x0"], u["y0"]
        first_use = t not in seen
        g("; --- strip %d: T%d %s %s ---" % (u["idx"], t, u["phase"], u["treat"]))
        if i == 0:
            g("G1 Z%.2f F30000" % (z + 1.0))
            g("G1 X%.3f Y%.3f" % (x0, y0))
            g("G1 Z%.2f" % z)
            if r0 > 0:
                g("G1 E%.3f F1800" % r0)
        else:
            p = uses[i - 1]["tool"]
            ex, ey, sgn = end_xy
            rin = u.get("rtc_in") or rtc(t)
            g("G1 E-%.5f F1800" % ((uses[i - 1].get("rtc_exit") or rtc(p)) - 0.3))
            g(";WIPE_START")
            g("G1 F3000")
            g("G1 X%.3f Y%.3f E-.3" % (ex - 2.0 * sgn, ey))
            g(";WIPE_END")
            g("; filament end gcode ")
            sbx = uses[i - 1].get("sb_exit")
            if sbx is not None:
                if sbx < 0:
                    g("M104 S%d T%d ; set nozzle temperature ;standby %+d C (experiment)" % (temp(p) + sbx, p, sbx))
                else:
                    g("; T%d stays at %d C while parked (experiment)" % (p, temp(p)))
            elif ooze:
                g("M104 S%d T%d ; set nozzle temperature ;cooldown" % (temp(p) + delta, p))
            g("; Change Tool%d -> Tool%d (layer 0)" % (p, t))
            g("G91")
            g("G1 Z1.5 F600")
            g("G90")
            g("G1 F21000")
            g("M104 S%d T%d" % (temp(t), t))
            g("M400")
            g("T%d" % t)
            if t != initial:
                g("SM_PRINT_PREEXTRUDE_FILAMENT INDEX=%d" % t)
            if not first_use:
                # safety net: never start a strip with a tool that is still heating up
                g("TEMPERATURE_WAIT SENSOR=%s MINIMUM=%d" % (
                    "extruder" if t == 0 else "extruder%d" % t, temp(t) - 5))
            if d["kind"] == "dock" and not first_use:
                for b in dock_block(t, temp(t), rin + d["extra"], rn(t), style=d["style"],
                                    dwell_ms=500 if d["style"] == "quick" else 2000, fast_len=rin,
                                    note="experiment %s" % u["treat"]):
                    g(b)
            elif d["kind"] == "wipe" and not first_use:
                for b in wipe_block(t, note="experiment %s" % u["treat"]):
                    g(b)
            g("G90")
            g("M106 P2 S0")
            g("M106 S0")
            g("M104 S%d T%d ; set nozzle temperature" % (temp(t), t))
            if first_use:
                g("M109 T%d S%d" % (t, temp(t)))
                g("G1 E-%.3f F1800" % rn(t))
            g("G1 Z%.2f F30000" % (z + 1.5))
            g("G1 X%.3f Y%.3f" % (x0, y0))
            g("G1 Z%.2f" % z)
            if first_use:
                g("G1 E%.3f F1800" % rn(t))
            elif d["kind"] == "dock":
                g("G1 E%.3f F1800" % rn(t))
            else:
                g("G1 E%.3f F1800" % rin)
                if d["kind"] == "part":
                    g("G1 E%.3f F360" % d["extra"])
        seen.add(t)
        g("SET_VELOCITY_LIMIT ACCEL=500 ACCEL_TO_DECEL=250")
        g(";TYPE:Outer wall")
        g(";WIDTH:0.5")
        g("G1 F%d" % u.get("feed", 3000))
        x, y = x0, y0
        sgn = 1.0
        for k in range(N_LINES):
            for h, at in u["preheat"]:
                if at == k:
                    g("M104 S%d T%d ; preheat T%d" % (temp(h), h, h))
            x2 = x0 + LENGTH if k % 2 == 0 else x0
            sgn = 1.0 if x2 > x else -1.0
            g("G1 X%.3f Y%.3f E%.5f" % (x2, y, abs(x2 - x) * epm))
            x = x2
            if k < N_LINES - 1:
                y += PITCH
                g("G1 X%.3f Y%.3f E%.5f" % (x, y, PITCH * epm))
        end_xy = (x, y, sgn)
    g("G1 E-%.3f F1800" % rn(uses[-1]["tool"]))
    g("G1 Z%.2f F30000" % (z + 5.0))
    g("M106 S0")
    g("M106 P2 S0")
    body_end = len(out)
    out += tail
    return out, (body_start, body_end)


def validate(lines, rng):
    a, b = rng
    absolute = True
    n_t = 0
    for i in range(a, b):
        ln = lines[i]
        if len(ln) > 250:
            raise SystemExit("line too long: %d" % (i + 1))
        if ln == "G90":
            absolute = True
        elif ln == "G91":
            absolute = False
        elif RE_T.match(ln):
            n_t += 1
        elif ln.startswith("G1 ") and absolute:
            for ax, val in re.findall(r'([XY])(-?[\d.]+)', ln.split(";")[0]):
                v = float(val)
                if not (5.0 <= v <= 265.0):
                    raise SystemExit("ERROR: %s=%.2f is off the bed (line %d): %s" % (ax, v, i + 1, ln))
            mz = re.search(r'Z(-?[\d.]+)', ln.split(";")[0])
            if mz and float(mz.group(1)) < 0.2:
                raise SystemExit("ERROR: Z too low (line %d): %s" % (i + 1, ln))
        if "nan" in ln.lower() and not ln.startswith(";"):
            raise SystemExit("ERROR: NaN in line %d" % (i + 1))
    return n_t


def http_json(url, timeout=8):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_printer(base, tools):
    """Read-only: are the macros present, and are all four tools loaded."""
    base = base.rstrip("/")
    need = ["MOVE_TO_DISCARD_FILAMENT_POSITION", "INNER_PREEXTRUDE_FILAMENT", "ROUGHLY_CLEAN_NOZZLE",
            "INNER_CUTOFF_BASE_DISCARD", "INNER_ROUGHLY_CLEAN_NOZZLE_BASE_DISCARD",
            "INNER_DISCARD_FILAMENT_BASE_DISCARD", "SAVE_GCODE_STATE", "RESTORE_GCODE_STATE"]
    helpd = http_json(base + "/printer/gcode/help")["result"]
    missing = [n for n in need if n not in helpd]
    st = http_json(base + "/printer/objects/query?print_task_config&print_stats")["result"]["status"]
    ptc = st["print_task_config"]
    info = {"missing_macros": missing, "state": st["print_stats"]["state"], "tools": []}
    colors = list(PALETTE)
    for t in tools:
        rgba = ptc["filament_color_rgba"][t]
        colors[t] = "#" + rgba[:6]
        info["tools"].append(dict(tool=t + 1, exist=ptc["filament_exist"][t], type=ptc["filament_type"][t],
                                  sub=ptc["filament_sub_type"][t], soft=ptc["filament_soft"][t],
                                  color="#" + rgba[:6]))
    return info, colors


def analyze(a):
    rows = []
    with open(a.results, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            v = (r.get("gap_mm") or "").strip().replace(",", ".")
            if v == "":
                continue
            r["gap"] = float(v)
            r["idle"] = float(r.get("planned_idle_s"))
            r["phase"] = r.get("phase")
            r["treatment"] = r.get("treatment")
            rows.append(r)
    if not rows:
        raise SystemExit("No gap_mm value is filled in in the results file.")
    if a.uses:
        act = {}
        with open(a.uses, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("idle_s"):
                    act[int(r["use_idx"])] = float(r["idle_s"])
        hit = 0
        for r in rows:
            if int(r["idx"]) in act:
                r["idle"] = act[int(r["idx"])]
                hit += 1
        # away_s in that file is only the time in the dock zone, not the whole toolchange;
        # the toolchange time is measured by u1_swaptime.py, so it is not taken from here.
        print("Real idle time from the log: %d / %d rows." % (hit, len(rows)))
    epm = e_per_mm(0.5, 0.25, 0.98)
    groups = {}
    for r in rows:
        lvl = "short" if r["phase"].startswith("pair") else ("medium" if r["phase"] == "rr" else r["phase"])
        groups.setdefault((lvl, r["treatment"]), []).append(r)
    table = []
    print("\n%-10s %-9s %3s %9s %9s %8s" % ("level", "treatment", "n", "idle_s", "gap_mean", "gap_max"))
    for (lvl, tr), rs in sorted(groups.items(), key=lambda kv: (sum(x["idle"] for x in kv[1]) / len(kv[1]), kv[0][1])):
        idle = sum(x["idle"] for x in rs) / len(rs)
        gm = sum(x["gap"] for x in rs) / len(rs)
        gx = max(x["gap"] for x in rs)
        table.append(dict(level=lvl, treat=tr, n=len(rs), idle_s=round(idle, 1), gap_mean=round(gm, 2),
                          gap_max=round(gx, 2)))
        print("%-10s %-9s %3d %9.0f %9.2f %8.2f" % (lvl, tr, len(rs), idle, gm, gx))
    # calibration from the 'none' rows: gap (mm of line) -> missing filament (mm), with a safety factor
    pts = [[0.0, 0.0]]
    for t in sorted((x for x in table if x["treat"] == "none"), key=lambda x: x["idle_s"]):
        need = t["gap_max"] * epm * a.safety
        pts.append([t["idle_s"], round(max(need, pts[-1][1]), 3)])
    best = {}
    for t in table:
        cur = best.get(t["level"])
        key = (t["gap_mean"], COST_ORDER.index(t["treat"]) if t["treat"] in COST_ORDER else 9)
        if cur is None or key < cur[0]:
            best[t["level"]] = (key, t["treat"])
    cal = {
        "source": "measured %s %s" % (time.strftime("%Y-%m-%d"), os.path.basename(a.results)),
        "points": pts,
        "per_tool": {},
        "prime_feed": 360,
        "max_extra_mm": 8.0,
        "best_treatment_by_level": {k: v[1] for k, v in best.items()},
        "table": table,
        "note": "points: largest gap of the stock (none) start x line cross-section x %.1f safety" % a.safety,
    }
    dst = a.out or os.path.join(os.path.dirname(os.path.abspath(a.results)), "calibration.json")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(cal, f, indent=1, ensure_ascii=False)
    print("\nCalibration points (idle s -> extra filament mm): %s" % pts)
    print("Best treatment per level: %s" % cal["best_treatment_by_level"])
    print("Saved: %s" % dst)


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 prime experiment")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "gcode"):
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
        p.add_argument("--quick", action="store_true", help="short gate test: 3 treatments, 120 s level")
        p.add_argument("--round2", action="store_true",
                       help="second round: brush only, 5 mm retraction, later preheat, quick dock prime, combination")
        p.add_argument("--ooze", action="store_true",
                       help="third round: standby temperature while parked (stock, -60, -30, 0 C), 300 s idle level")
        p.add_argument("--sparse", action="store_true",
                       help="the alternating strips only pass the time and are not measured")
        p.add_argument("--filler-feed", type=float, default=3000.0,
                       help="print speed of those time-passing strips, mm/min")
        p.add_argument("--treatments", default="none,dockS2,dockF0,dockF2,part2")
        p.add_argument("--levels", default="120,240")
        p.add_argument("--long-treat", default="none,dockF2")
        p.add_argument("--tools", default="0,1,2,3")
        p.add_argument("--printer", default=None, help="Moonraker address, read-only (pre-flight check)")
        if name == "gcode":
            p.add_argument("--template", required=True)
    p = sub.add_parser("analyze")
    p.add_argument("--results", required=True)
    p.add_argument("--uses", default=None, help="the *_uses.csv output of u1_swaplog.py")
    p.add_argument("--safety", type=float, default=1.5)
    p.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "analyze":
        return analyze(a)

    tools = [int(x) for x in a.tools.split(",")]
    if len(tools) != 4:
        raise SystemExit("Exactly 4 tools are needed (e.g. --tools 0,1,2,3).")
    treatments = [x for x in a.treatments.split(",") if x]
    levels = [int(x) for x in a.levels.split(",") if x]
    long_treat = [x for x in a.long_treat.split(",") if x]
    if a.quick:
        treatments, levels, long_treat = ["none", "dockF2", "part2"], [120], ["none", "dockF2"]
    if a.round2:
        treatments = ["none", "wipe", "r5", "jit", "dockQ2", "combo"]
        levels, long_treat = [150], list(treatments)
        a.sparse, a.filler_feed = True, 1500.0
    if a.ooze:
        treatments = ["none", "sb60", "sb30", "sb0"]
        levels, long_treat = [300], list(treatments)
        a.sparse, a.filler_feed = True, 1500.0
    for x in treatments + long_treat:
        if x not in TREAT:
            raise SystemExit("Unknown treatment: %s" % x)
    uses = build_plan(tools, treatments, levels, long_treat, a.sparse, a.filler_feed)
    colors = list(PALETTE)
    if a.printer:
        info, colors = check_printer(a.printer, tools)
        print("Printer state: %s" % info["state"])
        for t in info["tools"]:
            print("  tool %(tool)d: %(type)s %(sub)s %(color)s loaded=%(exist)s soft=%(soft)s" % t)
        if info["missing_macros"]:
            raise SystemExit("ERROR: macros missing on the machine: %s" % info["missing_macros"])
        if not all(t["exist"] for t in info["tools"]):
            raise SystemExit("ERROR: not all 4 tools have filament loaded.")
        if any(t["type"] != "PLA" or t["soft"] for t in info["tools"]):
            print("  WARNING: not all PLA / a soft filament is loaded - the template temperatures may not fit.")
        print("  All required macros are present on the machine.")
    write_plan_files(uses, a.out, colors)
    n_meas = sum(1 for u in uses if u["measured"])
    print("Plan: %d strips (%d measured), estimated print time %.0f min + start-up." % (
        len(uses), n_meas, uses[-1]["end_s"] / 60.0))
    if a.cmd == "gcode":
        with open(a.template, encoding="utf-8", errors="replace") as f:
            tpl = f.read().replace("\r\n", "\n").split("\n")
        lines, rng = gen_gcode(uses, tpl)
        n_t = validate(lines, rng)
        name = "TowerLess_prime_test_%dstrips.gcode" % len(uses)
        dst = os.path.join(a.out, name)
        with open(dst, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
        print("G-code: %s (%d lines, %d toolchanges in the body, bounds OK)" % (
            dst, len(lines), n_t))
    print("Output: %s (plan.csv, results.csv, map.svg)" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
