#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 toolchange logger: real toolchange and idle times from Moonraker. READ-ONLY.

While a print runs, it polls the active tool, the real toolhead position and the
temperatures every 0.2 s. away_s is the time spent in the dock zone (Y > 272 mm);
the full toolchange time (from the lift to lowering again) is computed from the
raw log by u1_swaptime.py.
Output:
  <name>_raw.csv   every sample
  <name>_uses.csv  per tool use: use_idx, tool, away_s (time in the dock zone), idle_s (idle time)
use_idx counts from the first layer, so it matches the strip numbers of u1_prime_experiment.py.

  python3 u1_swaplog.py --printer http://PRINTER_IP:7125 --out log/test1
The address can also be given in the U1_PRINTER environment variable.
Stops by itself when the print ends (or Ctrl-C).
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.request

QUERY = ("/printer/objects/query?toolhead=extruder&motion_report=live_position&print_stats"
         "&extruder=temperature,target,state&extruder1=temperature,target,state"
         "&extruder2=temperature,target,state&extruder3=temperature,target,state")
NAMES = ["extruder", "extruder1", "extruder2", "extruder3"]


def poll(base):
    with urllib.request.urlopen(base + QUERY, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))["result"]["status"]


def summarize(samples, dock_y):
    """samples: list of dicts (t, tool, y, layer, state). Returns the list of uses."""
    body = [s for s in samples if s["layer"] >= 1 and s["state"] == "printing"]
    if not body:
        return []
    uses = []
    cur = dict(tool=body[0]["tool"], t_start=body[0]["t"], away_s=None)
    away_from = None
    tool_at_leave = None
    last_leave = {}
    for s in body:
        in_dock = s["y"] is not None and s["y"] > dock_y
        if in_dock and away_from is None:
            away_from = s["t"]
            tool_at_leave = s["tool"]
        elif not in_dock and away_from is not None:
            if s["tool"] != tool_at_leave:
                cur["t_end"] = away_from
                last_leave[cur["tool"]] = away_from
                uses.append(cur)
                cur = dict(tool=s["tool"], t_start=s["t"], away_s=s["t"] - away_from)
            elif cur["away_s"] is not None and away_from - cur["t_start"] < 5.0:
                # dock prime right after a toolchange: counted into the same toolchange
                cur["away_s"] += s["t"] - cur["t_start"]
                cur["t_start"] = s["t"]
            away_from = None
    cur["t_end"] = body[-1]["t"]
    uses.append(cur)
    prev_end = {}
    for i, u in enumerate(uses):
        u["use_idx"] = i + 1
        u["idle_s"] = (u["t_start"] - prev_end[u["tool"]]) if u["tool"] in prev_end else None
        prev_end[u["tool"]] = u["t_end"]
    return uses


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 toolchange logger (read-only)")
    ap.add_argument("--printer", default=os.environ.get("U1_PRINTER", "http://127.0.0.1:7125"),
                    help="Moonraker address; defaults to the U1_PRINTER environment variable")
    ap.add_argument("--out", required=True, help="output name prefix, e.g. log/test1")
    ap.add_argument("--interval", type=float, default=0.2)
    ap.add_argument("--dock-y", type=float, default=272.0)
    ap.add_argument("--max-min", type=float, default=600.0)
    ap.add_argument("--wait-min", type=float, default=30.0, help="how long to wait for the print to start")
    a = ap.parse_args(argv)
    base = a.printer.rstrip("/")
    d = os.path.dirname(a.out)
    if d:
        os.makedirs(d, exist_ok=True)
    samples = []
    seen_printing = False
    t0 = time.time()
    raw = open(a.out + "_raw.csv", "w", encoding="utf-8", newline="")
    w = csv.writer(raw)
    w.writerow(["t", "state", "layer", "tool", "x", "y", "z", "T0", "T0_target", "T1", "T1_target",
                "T2", "T2_target", "T3", "T3_target", "st0", "st1", "st2", "st3"])
    errors = 0
    try:
        while True:
            now = time.time()
            if now - t0 > a.max_min * 60:
                break
            try:
                st = poll(base)
                errors = 0
            except Exception as e:  # network error: keep trying
                errors += 1
                if errors > 150:
                    print("Too many network errors, stopping: %s" % e)
                    break
                time.sleep(a.interval)
                continue
            ps = st["print_stats"]
            state = ps.get("state", "")
            layer = (ps.get("info") or {}).get("current_layer") or 0
            ext = st["toolhead"].get("extruder") or ""
            tool = NAMES.index(ext) if ext in NAMES else -1
            lp = (st.get("motion_report") or {}).get("live_position") or [None, None, None, None]
            row = [round(now, 2), state, layer, tool] + [None if v is None else round(v, 2) for v in lp[:3]]
            for n in NAMES:
                e = st.get(n, {})
                row += [round(e.get("temperature", 0.0), 1), round(e.get("target", 0.0), 0)]
            row += [st.get(n, {}).get("state", "") for n in NAMES]
            w.writerow(row)
            samples.append(dict(t=now, tool=tool, y=lp[1], layer=layer, state=state))
            if len(samples) % 25 == 0:
                raw.flush()
            if state == "printing":
                if not seen_printing:
                    print("Print detected: %s" % ps.get("filename", ""), flush=True)
                seen_printing = True
            elif seen_printing and state in ("complete", "standby", "cancelled", "error"):
                print("The print has ended (%s)." % state)
                break
            elif not seen_printing and now - t0 > a.wait_min * 60:
                print("No print started within %.0f minutes, stopping." % a.wait_min)
                break
            time.sleep(max(0.0, a.interval - (time.time() - now)))
    except KeyboardInterrupt:
        print("Interrupted.")
    finally:
        raw.close()
    uses = summarize(samples, a.dock_y)
    with open(a.out + "_uses.csv", "w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["use_idx", "tool", "t_start", "t_end", "print_s", "away_s", "idle_s"])
        for u in uses:
            wr.writerow([u["use_idx"], u["tool"], round(u["t_start"], 2), round(u["t_end"], 2),
                         round(u["t_end"] - u["t_start"], 2),
                         "" if u["away_s"] is None else round(u["away_s"], 2),
                         "" if u["idle_s"] is None else round(u["idle_s"], 2)])
    aw = sorted(u["away_s"] for u in uses if u["away_s"] is not None)
    print("Samples: %d | tool uses from the first layer: %d" % (len(samples), len(uses)))
    if aw:
        print("Time in the dock zone per toolchange (s): median %.1f | min %.1f | max %.1f | total %.0f" % (
            aw[len(aw) // 2], aw[0], aw[-1], sum(aw)))
    print("Output: %s_raw.csv, %s_uses.csv" % (a.out, a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
