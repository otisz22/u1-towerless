#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 SwapLess v0.1 - several layers per tool, fewer toolchanges (interlayer tool clustering).

Reorders Snapmaker Orca 2.4.x G-code sliced without a prime tower: where the colours
are far apart on the bed (several parts on one plate), one tool prints several
layers in a row and only then hands over. The method follows
Petsiuk et al., "Tool change reduction for multicolor FFF through interlayer
tool clustering", Rapid Prototyping Journal, 2024.

Safety:
  - two colours are only merged if their toolpaths stay at least --clear-radius mm
    apart in every layer of the window,
  - the height difference inside a window is at most --max-dz mm,
  - a tool working lower lifts above the top of the window for every travel that
    passes near another colour,
  - at the end the program simulates its own output again, and only writes a file if
    every extrusion matches the original and no travel passes close to higher,
    already printed material.
The defaults of --clear-radius and --max-dz are UNMEASURED, cautious values.

  python3 u1_swapless.py --batch 3 model.gcode        -> model_swapless.gcode
  python3 u1_towerless.py model_swapless.gcode        (priming afterwards)
"""
import argparse
import collections
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from u1_towerless import RE_T, RE_CFG, cfg_list, words, MOVES  # noqa: E402

VERSION = "0.1"
MARK = "; SWAPLESS v"
LC_PREFIX = (";LAYER_CHANGE", ";Z:", ";HEIGHT:", ";BEFORE_LAYER_CHANGE", ";AFTER_LAYER_CHANGE",
             "G92 E0", "TIMELAPSE_TAKE_FRAME", "DEFECT_DETECTION_DETECT", "SET_PRINT_STATS_INFO",
             ";_SET_FAN_SPEED_CHANGING_LAYER")
RE_NUMCOMMENT = re.compile(r'^;-?[\d.]+\s*$')
RE_OBJ = re.compile(r'^EXCLUDE_OBJECT_(START|END)\b(?:\s+NAME=(\S+))?')


def fmt(v):
    return ("%.3f" % v).rstrip("0").rstrip(".")


def set_word(line, letter, value):
    code, sep, com = line.partition(";")
    code = re.sub(r'%s-?\d*\.?\d+' % letter, "%s%s" % (letter, fmt(value)), code, count=1)
    return code + sep + com


class Chunk(object):
    __slots__ = ("layer", "tool", "pre", "xy", "core", "ret", "wipe", "obj", "open_obj",
                 "fan", "accel", "dur", "cells", "z", "foreign")

    def __init__(self, layer, tool, z):
        self.layer, self.tool, self.z = layer, tool, z
        self.pre, self.core, self.wipe = [], [], []
        self.xy, self.ret, self.obj, self.open_obj = None, None, None, None
        self.fan, self.accel, self.dur, self.cells = (None, None), None, 0.0, set()
        self.foreign = None


def crosses(x0, y0, x1, y1, foreign, cell):
    """True if the travel passes close to (higher) material of another colour."""
    if foreign is None or x0 is None or x1 is None:
        return True
    d = math.hypot(x1 - x0, y1 - y0)
    n = int(d / (cell / 2.0)) + 1
    for k in range(n + 1):
        if (int((x0 + (x1 - x0) * k / n) // cell), int((y0 + (y1 - y0) * k / n) // cell)) in foreign:
            return True
    return False


def parse(lines, b0, b1, initial, cell):
    """Splits the body (b0..b1) into layers and (layer, tool) chunks."""
    layers = []           # dict(z, lc)
    chunks = []
    cur = initial
    state = dict(fan_s=None, fan_p=None, accel=None)
    pend, nxt_obj, last_xy = [], None, None
    ch = None             # chunk being built (core phase)
    prev = None           # last closed chunk (the exit retraction / wipe goes here)
    in_change = False
    in_wipe = False
    init_ret = 0.0
    pos = [None, None]
    feed = 3000.0

    def track(ln):
        if ln.startswith("M106") or ln.startswith("M107"):
            w = words(ln)
            val = 0.0 if ln.startswith("M107") else w.get("S", 255.0)
            if "P" in w and int(w["P"]) == 2:
                state["fan_p"] = val
            else:
                state["fan_s"] = val
            return True
        if ln.startswith("SET_VELOCITY_LIMIT"):
            state["accel"] = ln
            return True
        return False

    def between(ln):
        nonlocal cur, in_change, in_wipe, nxt_obj, last_xy, ch, prev, init_ret, feed
        if in_wipe:
            if prev is not None:
                prev.wipe.append(ln)
            if ln.startswith(";WIPE_END"):
                in_wipe = False
            return
        if in_change:
            m = RE_T.match(ln)
            if m:
                cur = int(m.group(1))
                in_change = False
            return
        if ln.startswith(";LAYER_CHANGE"):
            layers.append(dict(z=None, lc=[ln]))
            return
        if ln.startswith(LC_PREFIX) or RE_NUMCOMMENT.match(ln):
            if layers:
                layers[-1]["lc"].append(ln)
                if ln.startswith(";Z:"):
                    layers[-1]["z"] = float(ln[3:])
            return
        if ln.startswith("; filament end gcode") or ln.startswith(";===== date") \
                or ln.startswith("; Change Tool"):
            in_change = True
            return
        if ln.startswith(";WIPE_START"):
            in_wipe = True
            if prev is not None:
                prev.wipe.append(ln)
            return
        if track(ln) or ln.startswith("M73") or "; preheat" in ln or ";cooldown" in ln:
            return
        if ln.startswith("SM_PRINT_PREEXTRUDE_FILAMENT") or ln == "G90" \
                or ln.endswith("; set nozzle temperature") or ln.startswith("; stop printing object"):
            return
        mo = RE_OBJ.match(ln)
        if mo:
            if mo.group(1) == "START":
                nxt_obj = mo.group(2)
            return
        if ln[:3] in MOVES:
            w = words(ln)
            if "F" in w:
                feed = w["F"]
            e = w.get("E", 0.0)
            xy = ("X" in w) or ("Y" in w)
            if xy:
                last_xy = (w.get("X", last_xy[0] if last_xy else 0.0),
                           w.get("Y", last_xy[1] if last_xy else 0.0))
            if e < 0 and not xy:
                if prev is not None and prev.ret is None:
                    prev.ret = -e
                elif prev is None:
                    init_ret += -e
                return
            if e > 0:
                if not layers:
                    raise SystemExit("ERROR: extrusion before the first ;LAYER_CHANGE.")
                ch = Chunk(len(layers) - 1, cur, layers[-1]["z"])
                ch.pre, ch.xy, ch.obj = list(pend), last_xy, nxt_obj
                ch.fan, ch.accel = (state["fan_s"], state["fan_p"]), state["accel"]
                del pend[:]
                pos[0], pos[1] = last_xy if last_xy else (None, None)
                if xy:      # starts without a de-retract: this is already the first core line
                    core_line(ln)
            return
        if ln.strip():
            pend.append(ln)

    def core_line(ln):
        nonlocal feed, last_xy
        if ln.startswith("M73") or "; preheat" in ln:
            return
        track(ln)
        ch.core.append(ln)
        if ln[:3] in MOVES:
            w = words(ln)
            if "F" in w:
                feed = w["F"]
            nx, ny = w.get("X", pos[0]), w.get("Y", pos[1])
            d = 0.0
            if pos[0] is not None and nx is not None:
                d = math.hypot(nx - pos[0], ny - pos[1])
                if w.get("E", 0.0) > 0 and d > 0:
                    n = int(d / (cell / 2.0)) + 1
                    for k in range(n + 1):
                        ch.cells.add((int((pos[0] + (nx - pos[0]) * k / n) // cell),
                                      int((pos[1] + (ny - pos[1]) * k / n) // cell)))
            if d == 0.0:
                d = abs(w.get("E", 0.0))
            ch.dur += d / (feed / 60.0) if feed > 0 else 0.0
            pos[0], pos[1] = nx, ny
            if ("X" in w) or ("Y" in w):
                last_xy = (nx, ny)

    def close():
        nonlocal ch, prev
        last = -1
        for k, ln in enumerate(ch.core):
            if ln[:3] in MOVES:
                w = words(ln)
                if w.get("E", 0.0) > 0 and (("X" in w) or ("Y" in w) or ln[:2] in ("G2", "G3")):
                    last = k
        trailer = ch.core[last + 1:]
        ch.core = ch.core[:last + 1]
        op = ch.obj
        for ln in ch.core:
            mo = RE_OBJ.match(ln)
            if mo:
                op = mo.group(2) if mo.group(1) == "START" else None
        ch.open_obj = op
        chunks.append(ch)
        prev, ch = ch, None
        for ln in trailer:
            between(ln)

    for i in range(b0, b1):
        ln = lines[i].rstrip("\r")
        if ch is not None:
            if ln.startswith(";LAYER_CHANGE") or ln.startswith("; filament end gcode"):
                close()
                between(ln)
            else:
                core_line(ln)
        else:
            between(ln)
    if ch is not None:
        close()
    return layers, chunks, init_ret


def plan(layers, chunks, batch, max_dz, single, initial, skip_clear=False):
    """Windows and the new order of the chunks."""
    by = collections.defaultdict(list)
    for c in chunks:
        by[(c.layer, c.tool)].append(c)
    tools_in = [sorted(set(t for (l, t) in by if l == j)) for j in range(len(layers))]

    def clear(j0, j1):
        if layers[j1]["z"] - layers[j0]["z"] > max_dz + 1e-6:
            return False
        if skip_clear:
            return True
        cells = collections.defaultdict(set)
        for j in range(j0, j1 + 1):
            for t in tools_in[j]:
                for c in by[(j, t)]:
                    cells[t] |= c.cells
        ts = sorted(cells)
        for a in range(len(ts)):
            near = set()
            for (x, y) in cells[ts[a]]:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        near.add((x + dx, y + dy))
            for b in range(a + 1, len(ts)):
                if near & cells[ts[b]]:
                    return False
        return True

    windows = []
    blocked = [0]
    j = 0
    while j < len(layers):
        k = 1
        if j >= single:
            k = min(batch, len(layers) - j)
            while k > 1 and not clear(j, j + k - 1):
                k -= 1
            if k == 1 and len(tools_in[j]) > 1 and len(layers) - j > 1:
                blocked[0] += 1
        windows.append((j, j + k - 1))
        j += k
    seq = []
    cur = initial
    for wi, (j0, j1) in enumerate(windows):
        present = sorted(set(t for j in range(j0, j1 + 1) for t in tools_in[j]))
        nxt = set(tools_in[windows[wi + 1][0]]) if wi + 1 < len(windows) else set()
        order = [cur] if cur in present else []
        rest = [t for t in present if t != cur]
        rest.sort(key=lambda t: (t in nxt, t))
        order += rest
        if j1 > j0:
            wc = collections.defaultdict(set)
            for j in range(j0, j1 + 1):
                for t in tools_in[j]:
                    for c in by[(j, t)]:
                        wc[t] |= c.cells
            for t in wc:
                f = set()
                for u in wc:
                    if u != t:
                        for (x, y) in wc[u]:
                            for dx in (-1, 0, 1):
                                for dy in (-1, 0, 1):
                                    f.add((x + dx, y + dy))
                for j in range(j0, j1 + 1):
                    for c in by.get((j, t), []):
                        c.foreign = f
        if j0 == j1:
            # single-layer window: the original order is kept
            order = []
            for c in chunks:
                if c.layer == j0 and c.tool not in order:
                    order.append(c.tool)
        for t in order:
            for j in range(j0, j1 + 1):
                seq.extend(by.get((j, t), []))
            cur = t
    return windows, seq, blocked[0]


def emit(layers, seq, init_ret, cfg, initial, hop, cell):
    out = []
    g = out.append
    ooze = cfg.get("ooze_prevention", "1").strip() == "1"
    delta = cfg_list(cfg, "standby_temperature_delta", 0, -150.0)

    def temp(t, layer):
        base = cfg_list(cfg, "nozzle_temperature", t, 220.0)
        return int(cfg_list(cfg, "nozzle_temperature_initial_layer", t, base) if layer == 0 else base)

    def rtc(t):
        return cfg_list(cfg, "retract_length_toolchange", t, 10.0)

    def rn(t):
        return cfg_list(cfg, "retraction_length", t, 1.5)

    retr = collections.defaultdict(float)
    cur = initial
    if init_ret > 0:
        g("G1 E-%s F1800" % fmt(init_ret))
        retr[cur] = init_ret
    fan, accel = [None, None], None
    max_layer, top_z = -1, 0.0
    swaps = 0
    # where to preheat: at least 30 s before the toolchange
    preheat_at = collections.defaultdict(list)
    last_use = {}
    for i, c in enumerate(seq):
        if i > 0 and c.tool != seq[i - 1].tool:
            lo = last_use.get(c.tool, -1) + 1
            acc, pick = 0.0, None
            for j in range(i - 1, lo - 1, -1):
                acc += seq[j].dur
                pick = j
                if acc >= 30.0:
                    break
            if pick is not None and pick > lo - 1 and (acc >= 30.0 or pick == lo):
                preheat_at[pick].append(c.tool)
        last_use[c.tool] = i
    for i, c in enumerate(seq):
        for j in range(max_layer + 1, c.layer + 1):
            for ln in layers[j]["lc"]:
                g(ln)
        max_layer = max(max_layer, c.layer)
        if c.tool != cur:
            g("; filament end gcode ")
            if ooze:
                g("M104 S%d T%d ; set nozzle temperature ;cooldown" % (temp(cur, c.layer) + delta, cur))
            g("; Change Tool%d -> Tool%d (layer %d)" % (cur, c.tool, c.layer))
            g("G91")
            g("G1 Z1.5 F600")
            g("G90")
            g("G1 F21000")
            g("M104 S%d T%d" % (temp(c.tool, c.layer), c.tool))
            g("M400")
            g("T%d" % c.tool)
            if c.tool != initial:
                g("SM_PRINT_PREEXTRUDE_FILAMENT INDEX=%d" % c.tool)
            g("G90")
            g("M104 S%d T%d ; set nozzle temperature" % (temp(c.tool, c.layer), c.tool))
            cur = c.tool
            fan = [None, None]
            swaps += 1
        top_z = max(top_z, c.z)
        below = c.z < top_z - 1e-6
        safe = top_z + hop
        g("; SWAPLESS layer %d T%d z=%s%s" % (c.layer + 1, c.tool, fmt(c.z), " (lower)" if below else ""))
        for ln in c.pre:
            g(ln)
        if c.fan[1] is not None and fan[1] != c.fan[1]:
            g("M106 P2 S%d" % c.fan[1])
        if c.fan[0] is not None and fan[0] != c.fan[0]:
            g("M106 S%d" % c.fan[0])
        fan = [c.fan[0], c.fan[1]]
        if c.accel and c.accel != accel:
            g(c.accel)
            accel = c.accel
        for t in preheat_at.get(i, []):
            g("M104 S%d T%d ; preheat T%d time: 30s" % (temp(t, c.layer), t, t))
        if c.obj:
            g("EXCLUDE_OBJECT_START NAME=%s" % c.obj)
        g("G1 Z%s F30000" % fmt(safe + 0.9))
        if c.xy:
            g("G1 X%s Y%s" % (fmt(c.xy[0]), fmt(c.xy[1])))
        g("G1 Z%s" % fmt(c.z))
        if retr[cur] > 1e-4:
            g("G1 E%s F1800" % fmt(retr[cur]))
            retr[cur] = 0.0
        # core: travels of a chunk working "lower" lift above the top of the window
        cz, modal_f, dirty = c.z, None, False
        px, py = c.xy if c.xy else (None, None)
        for ln in c.core:
            if ln.startswith("M106") or ln.startswith("M107"):
                w = words(ln)
                val = 0.0 if ln.startswith("M107") else w.get("S", 255.0)
                fan[1 if ("P" in w and int(w["P"]) == 2) else 0] = val
            elif ln.startswith("SET_VELOCITY_LIMIT"):
                accel = ln
            if not below or ln[:3] not in MOVES:
                g(ln)
                continue
            w = words(ln)
            e = w.get("E", 0.0)
            xy = ("X" in w) or ("Y" in w)
            arc = ln[:2] in ("G2", "G3")
            has_f = "F" in w
            nx, ny = w.get("X", px), w.get("Y", py)
            if e > 0:
                if cz > c.z + 1e-6:
                    g("G1 Z%s F30000" % fmt(c.z))
                    cz, dirty = c.z, True
                if dirty and not has_f and modal_f:
                    g("G1 F%s" % fmt(modal_f))
                g(ln)
                dirty = False if has_f or dirty else dirty
            elif e == 0 and (xy or arc):
                if "Z" in w:
                    nz = max(w["Z"], safe)
                    g(set_word(ln, "Z", nz))
                    cz = nz
                else:
                    if cz < safe - 1e-6 and crosses(px, py, nx, ny, c.foreign, cell):
                        g("G1 Z%s F30000" % fmt(safe))
                        cz, dirty = safe, True
                    g(ln if has_f or not modal_f else ln.split(";")[0].rstrip() + " F%s" % fmt(modal_f))
                if has_f:
                    dirty = False
            elif e == 0 and "Z" in w and not xy:
                pass        # replaced by our own Z handling
            else:
                g(ln)
                if has_f:
                    dirty = False
            if has_f:
                modal_f = w["F"]
            px, py = nx, ny
        if below and cz > c.z + 1e-6:
            g("G1 Z%s F30000" % fmt(c.z))
        # exit: retraction + the original wipe move
        nxt_swap = (i + 1 < len(seq) and seq[i + 1].tool != cur)
        r_out = rtc(cur) if nxt_swap else rn(cur)
        wsum = 0.0
        for ln in c.wipe:
            if ln[:3] in MOVES:
                wsum += -min(0.0, words(ln).get("E", 0.0))
        first = max(0.0, r_out - wsum)
        if first > 1e-4:
            g("G1 E-%s F1800" % ("%.5f" % first))
        for ln in c.wipe:
            g(ln)
        retr[cur] = first + wsum
        if c.open_obj:
            g("EXCLUDE_OBJECT_END NAME=%s" % c.open_obj)
    return out, swaps


def simulate(lines, b0, b1, initial, cell):
    """Extrusions (tool, z, line) and safety state in the body."""
    cur, z, rel = initial, 0.0, False
    H = {}
    x = y = None
    net = collections.defaultdict(float)
    ext = collections.Counter()
    top, worst_travel, worst_below, bad_e = 0.0, 0.0, 0.0, 0
    for i in range(b0, b1):
        ln = lines[i]
        if ln == "G91":
            rel = True
        elif ln == "G90":
            rel = False
        m = RE_T.match(ln)
        if m:
            cur = int(m.group(1))
            x = y = None
            continue
        if ln[:3] not in MOVES:
            continue
        w = words(ln)
        if "Z" in w:
            z = z + w["Z"] if rel else w["Z"]
        e = w.get("E", 0.0)
        xy = ("X" in w) or ("Y" in w)
        nx, ny = w.get("X", x), w.get("Y", y)
        samples = []
        if xy and not rel and x is not None and y is not None and nx is not None and ny is not None:
            d = math.hypot(nx - x, ny - y)
            n = int(d / (cell / 2.0)) + 1
            samples = [(int((x + (nx - x) * k / n) // cell), int((y + (ny - y) * k / n) // cell))
                       for k in range(n + 1)]
        if xy and not rel:
            x, y = nx, ny
        if e > 0 and xy:
            for key in samples:
                if H.get(key, 0.0) < z:
                    H[key] = z
            if net[cur] < -0.02:
                bad_e += 1
            ext[(cur, round(z, 3), ln.split(";")[0].strip())] += 1
            worst_below = max(worst_below, top - z)
            top = max(top, z)
        elif e != 0:
            net[cur] = net[cur] + e
            if net[cur] > 0.02:
                bad_e += 1
                net[cur] = 0.0
        elif xy and not rel and z < top - 1e-6:
            for (cx, cy) in samples:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        h = H.get((cx + dx, cy + dy), 0.0)
                        if h > z + 1e-6:
                            worst_travel = max(worst_travel, h - z)
    return ext, worst_travel, worst_below, bad_e


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 SwapLess: several layers per tool")
    ap.add_argument("gcode")
    ap.add_argument("--batch", type=int, default=3, help="at most this many layers per tool")
    ap.add_argument("--max-dz", type=float, default=0.6, help="allowed height difference, mm")
    ap.add_argument("--clear-radius", type=float, default=8.0, help="minimum distance between colours, mm")
    ap.add_argument("--single", type=int, default=1, help="this many first layers keep their original order")
    ap.add_argument("--hop", type=float, default=0.6, help="lift above the top of the window for travels, mm")
    ap.add_argument("--swap-time", type=float, default=6.0,
                    help="duration of one toolchange in s (measured: median 5.6, 2026-12-20)")
    ap.add_argument("--unsafe-skip-clearance", action="store_true",
                    help="ONLY for testing the program: skips the colour distance check. NEVER print such a file.")
    ap.add_argument("-o", "--out", default=None)
    a = ap.parse_args(argv)

    with open(a.gcode, encoding="utf-8", errors="replace", newline="") as f:
        raw = f.read()
    nl = "\r\n" if "\r\n" in raw[:4000] else "\n"
    lines = raw.split(nl)
    cfg = {}
    for ln in lines:
        m = RE_CFG.match(ln)
        if m:
            cfg[m.group(1)] = m.group(2)
    if any(ln.startswith(MARK) or ln.startswith("; TOWERLESS v") for ln in lines):
        raise SystemExit("ERROR: the file has already been processed. Run SwapLess on the original G-code and TowerLess afterwards.")
    if cfg.get("enable_prime_tower", "0").strip() == "1":
        raise SystemExit("ERROR: the file was sliced with the prime tower enabled. Slice without the tower.")
    if cfg.get("use_relative_e_distances", "1").strip() != "1":
        raise SystemExit("ERROR: the file does not use relative extrusion.")
    if cfg.get("print_sequence", "by layer").strip() != "by layer":
        raise SystemExit("ERROR: only files with the 'by layer' print sequence are supported.")
    b0 = next(i for i, ln in enumerate(lines) if ln.startswith(";LAYER_CHANGE"))
    pe = max(i for i, ln in enumerate(lines) if ln.startswith("PRINT_END"))
    b1 = max(i for i in range(pe) if lines[i].startswith(";TYPE:Custom"))
    initial = 0
    for ln in lines[:b0]:
        m = RE_T.match(ln)
        if m:
            initial = int(m.group(1))

    layers, chunks, init_ret = parse(lines, b0, b1, initial, a.clear_radius)
    windows, seq, blocked = plan(layers, chunks, a.batch, a.max_dz, a.single, initial,
                                 a.unsafe_skip_clearance)
    body, swaps = emit(layers, seq, init_ret, cfg, initial, a.hop, a.clear_radius)
    out = lines[:b0] + ["%s%s batch=%d max_dz=%s clear=%s" % (MARK, VERSION, a.batch, fmt(a.max_dz),
                                                              fmt(a.clear_radius))] + body
    nb1 = len(out)
    out += ["M106 S0", "M106 P2 S0"] + lines[b1:]

    e0, t0, d0, bad0 = simulate(lines, b0, b1, initial, a.clear_radius)
    e1, t1, d1, bad1 = simulate(out, b0, nb1, initial, a.clear_radius)
    swaps0 = sum(1 for i in range(1, len(chunks)) if chunks[i].tool != chunks[i - 1].tool)
    merged = sum(1 for (j0, j1) in windows if j1 > j0)
    print("SwapLess v%s" % VERSION)
    print("  layers: %d | (layer, tool) chunks: %d | merged windows: %d / %d" % (
        len(layers), len(chunks), merged, len(windows)))
    if blocked and a.batch > 1:
        print("  %d layers could not be merged: the colours are too close to each other, or the height difference is too large." % blocked)
    print("  toolchanges: %d -> %d  (%.1fx fewer, about %.0f min saved at %.0f s per toolchange)" % (
        swaps0, swaps, (swaps0 / float(swaps)) if swaps else 0.0, (swaps0 - swaps) * a.swap_time / 60.0,
        a.swap_time))
    ok = True
    if e0 != e1:
        ok = False
        miss = sum((e0 - e1).values())
        extra = sum((e1 - e0).values())
        print("  ERROR: the extrusions do not match (missing %d, extra %d)." % (miss, extra))
    else:
        print("  check: all %d extruding moves match (tool, height, path)." % sum(e0.values()))
    if bad1 > bad0:
        ok = False
        print("  ERROR: retraction state error in the output (%d, in the original %d)." % (bad1, bad0))
    if t1 > max(t0, 0.0) + 1e-6:
        ok = False
        print("  ERROR: travel close to higher material, %.3f mm below it (in the original %.3f)." % (t1, t0))
    else:
        print("  check: no travel passes close to material that is higher than the nozzle.")
    if d1 > a.max_dz + 1e-6:
        ok = False
        print("  ERROR: printing %.3f mm below the highest level (allowed %.3f)." % (d1, a.max_dz))
    else:
        print("  largest height difference while printing: %.2f mm (allowed %.2f)." % (d1, a.max_dz))
    if not ok:
        raise SystemExit("NO file written: the verification found an error.")
    dst = a.out or re.sub(r'(\.gcode)?$', '_swapless.gcode', a.gcode, 1)
    if a.unsafe_skip_clearance:
        dst = re.sub(r'\.gcode$', '_DO_NOT_PRINT_TEST.gcode', dst)
        out.insert(b0, "; !!! SWAPLESS PROGRAM TEST - the distance check was switched off, DO NOT PRINT !!!")
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(nl.join(out))
    print("  output: %s" % dst)
    print("  WARNING: --clear-radius (%s mm) and --max-dz (%s mm) are unmeasured defaults; measure the "
          "toolhead geometry before printing." % (fmt(a.clear_radius), fmt(a.max_dz)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
