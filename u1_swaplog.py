#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 toolchange logger: real toolchange and idle times from Moonraker. READ-ONLY.

While a print runs, it polls the active tool, the real toolhead position and the
temperatures every 0.2 s and writes every sample to <name>_raw.csv.
When the print ends, it runs u1_swaptime.py on that file, which writes:
  <name>_swaptime.csv  one row per toolchange (lift to lowering, time at the prime tower)
  <name>_uses.csv      one row per tool use: use_idx, tool, swap_s, idle_s (idle time)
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import u1_swaptime  # noqa: E402

QUERY = ("/printer/objects/query?toolhead=extruder&motion_report=live_position&print_stats"
         "&extruder=temperature,target,state&extruder1=temperature,target,state"
         "&extruder2=temperature,target,state&extruder3=temperature,target,state")
NAMES = ["extruder", "extruder1", "extruder2", "extruder3"]


def poll(base):
    with urllib.request.urlopen(base + QUERY, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))["result"]["status"]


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
    count = 0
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
            count += 1
            if count % 25 == 0:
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
    print("Samples: %d -> %s_raw.csv" % (count, a.out))
    try:
        u1_swaptime.main([a.out + "_raw.csv", "--dock-y", str(a.dock_y)])
    except SystemExit as e:
        if e.code not in (0, None):
            print(e.code)
    return 0


if __name__ == "__main__":
    sys.exit(main())
