#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 swap timer v0.1

From the raw log of u1_swaplog.py (<name>_raw.csv) it computes:
  - how long a toolchange takes (from the lift to lowering again),
  - how much time the toolhead spends at the prime tower before and after a toolchange
    (only if you give the tower location: --tower-box x0,y0,x1,y1).

It only reads a file; it does not talk to the printer.

Usage:
  python3 u1_swaptime.py log/run1_raw.csv
  python3 u1_swaptime.py log/run1_raw.csv --tower-box 212,0,271,62

Accuracy: limited by the sampling interval of the log, so a single value is good to
about one interval.
"""
import argparse
import csv
import statistics
import sys

VERSION = "0.1"


def load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                if not r["y"] or not r["layer"] or int(r["layer"]) < 1:
                    continue
                rows.append((float(r["t"]), int(r["tool"]), float(r["x"]),
                             float(r["y"]), float(r["z"])))
            except (ValueError, KeyError, TypeError):
                continue
    return rows


def analyze(rows, box, lift):
    """Finds toolchanges (the tool number changes) and returns timings for each."""
    T = [r[0] for r in rows]
    TL = [r[1] for r in rows]
    X = [r[2] for r in rows]
    Y = [r[3] for r in rows]
    Z = [r[4] for r in rows]
    n = len(rows)

    def in_tower(k):
        return box is not None and box[0] <= X[k] <= box[2] and box[1] <= Y[k] <= box[3]

    out = []
    for i in range(1, n):
        if TL[i] == TL[i - 1]:
            continue
        zl = Z[i]                       # lifted height at the moment of the toolchange
        a = i
        while a > 0 and Z[a - 1] > zl - lift:
            a -= 1                      # a = first sample of the lifted section
        b = i
        while b < n - 1 and Z[b] > zl - lift:
            b += 1                      # b = first sample after lowering
        if a == 0 or b >= n - 1:
            continue                    # incomplete toolchange at the edge of the log
        mech = T[b] - T[a]              # number of lifted samples x sampling interval (unbiased estimate)
        c = b
        while c < n - 1 and in_tower(c):
            c += 1
        after = T[c] - T[b]
        p = a - 1
        while p > 0 and in_tower(p):
            p -= 1
        before = T[a - 1] - T[p]
        out.append({"idx": len(out) + 1, "from": TL[i - 1], "to": TL[i], "t": T[i],
                    "swap_s": mech, "tower_before_s": before, "tower_after_s": after})
    return out


def stats(v):
    return statistics.median(v), statistics.mean(v), min(v), max(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 swap timer: toolchange and tower time from a log")
    ap.add_argument("raw", help="the <name>_raw.csv file written by u1_swaplog.py")
    ap.add_argument("--tower-box", default=None,
                    help="area around the prime tower: x0,y0,x1,y1 (mm). Without it no tower time is reported.")
    ap.add_argument("--lift", type=float, default=0.75,
                    help="a sample counts as lowered when it is this far below the lifted height (mm)")
    ap.add_argument("--long", type=float, default=10.0,
                    help="toolchanges longer than this are listed separately (first use / dock prime), s")
    a = ap.parse_args(argv)

    box = None
    if a.tower_box:
        try:
            box = [float(v) for v in a.tower_box.split(",")]
            assert len(box) == 4 and box[0] < box[2] and box[1] < box[3]
        except (ValueError, AssertionError):
            sys.exit("ERROR: --tower-box must be x0,y0,x1,y1")

    rows = load(a.raw)
    if len(rows) < 10:
        sys.exit("ERROR: too few usable samples in the log.")
    dt = statistics.median([rows[k + 1][0] - rows[k][0] for k in range(len(rows) - 1)])
    sw = analyze(rows, box, a.lift)
    print("U1 swap timer v%s" % VERSION)
    print("  log: %.1f min, %d samples, sampling about %.1f s" % (
        (rows[-1][0] - rows[0][0]) / 60.0, len(rows), dt))
    if not sw:
        sys.exit("  no complete toolchange in the log.")
    norm = [s for s in sw if s["swap_s"] < a.long]
    longs = [s for s in sw if s["swap_s"] >= a.long]
    print("  toolchanges: %d | regular: %d | long (>= %.0f s, first use or dock prime): %d" % (
        len(sw), len(norm), a.long, len(longs)))
    if norm:
        print("  toolchange, lift to lowering:     median %.1f  mean %.1f  min %.1f  max %.1f s" %
              stats([s["swap_s"] for s in norm]))
        if box:
            print("  at the tower after a toolchange:  median %.1f  mean %.1f  min %.1f  max %.1f s" %
                  stats([s["tower_after_s"] for s in norm]))
            print("  at the tower before a toolchange: median %.1f  mean %.1f  min %.1f  max %.1f s" %
                  stats([s["tower_before_s"] for s in norm]))
            tot = [s["swap_s"] + s["tower_after_s"] + s["tower_before_s"] for s in norm]
            print("  total cost of one toolchange:     median %.1f  mean %.1f s" % (
                statistics.median(tot), statistics.mean(tot)))
            print("  time at the tower in total (logged part): %.1f min" % (
                sum(s["tower_after_s"] + s["tower_before_s"] for s in sw) / 60.0))
    for s in longs:
        print("  long toolchange: #%d T%d->T%d  %.1f s" % (s["idx"], s["from"], s["to"], s["swap_s"]))

    base = a.raw[:-8] if a.raw.endswith("_raw.csv") else a.raw.rsplit(".", 1)[0]
    outp = base + "_swaptime.csv"
    with open(outp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["idx", "from_tool", "to_tool", "t", "swap_s", "tower_before_s", "tower_after_s"])
        for s in sw:
            w.writerow([s["idx"], s["from"], s["to"], "%.1f" % s["t"], "%.1f" % s["swap_s"],
                        "%.1f" % s["tower_before_s"], "%.1f" % s["tower_after_s"]])
    print("  output: %s" % outp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
