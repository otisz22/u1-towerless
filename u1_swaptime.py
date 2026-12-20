#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 cseremero v0.1

Az u1_swaplog.py nyers naplojabol (<nev>_raw.csv) kiszamolja:
  - mennyi ideig tart egy fejcsere (az emelestol a visszaeresztesig),
  - mennyi idot tolt a fej a prime toronynal a csere elott es utan
    (csak ha megadod a torony helyet: --tower-box x0,y0,x1,y1).

Csak fajlt olvas, a nyomtatohoz nem nyul.

Hasznalat:
  python3 u1_swaptime.py naplo/valami_raw.csv
  python3 u1_swaptime.py naplo/valami_raw.csv --tower-box 212,0,271,62

Pontossag: a naplo mintavetele (alapbol 0.5 mp) a korlat, egy ertek kb. +-0.5 mp.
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
    """Csereket keres (a fej szama valtozik), es mindegyikhez idoket ad."""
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
        zl = Z[i]                       # a csere pillanataban emelt magassag
        a = i
        while a > 0 and Z[a - 1] > zl - lift:
            a -= 1                      # a = az emelt szakasz elso mintaja
        b = i
        while b < n - 1 and Z[b] > zl - lift:
            b += 1                      # b = az elso visszaeresztett minta
        if a == 0 or b >= n - 1:
            continue                    # csonka csere a naplo szelen
        mech = T[b] - T[a]              # emelt mintak szama x mintavetel (torzitatlan becsles)
        c = b
        while c < n - 1 and in_tower(c):
            c += 1
        after = T[c] - T[b]
        p = a - 1
        while p > 0 and in_tower(p):
            p -= 1
        before = T[a - 1] - T[p]
        out.append({"idx": len(out) + 1, "from": TL[i - 1], "to": TL[i], "t": T[i],
                    "csere_s": mech, "torony_elotte_s": before, "torony_utana_s": after})
    return out


def stats(v):
    return statistics.median(v), statistics.mean(v), min(v), max(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 cseremero: fejcsere es toronyido a naplobol")
    ap.add_argument("raw", help="az u1_swaplog.py <nev>_raw.csv fajlja")
    ap.add_argument("--tower-box", default=None,
                    help="a prime torony kornyeke: x0,y0,x1,y1 (mm). Nelkule nincs toronyido.")
    ap.add_argument("--lift", type=float, default=0.75,
                    help="ennyivel az emelt magassag alatt szamit visszaeresztettnek (mm)")
    ap.add_argument("--long", type=float, default=10.0,
                    help="ennel hosszabb csere kulon sorba kerul (elso hasznalat / dokk-prime), mp")
    a = ap.parse_args(argv)

    box = None
    if a.tower_box:
        try:
            box = [float(v) for v in a.tower_box.split(",")]
            assert len(box) == 4 and box[0] < box[2] and box[1] < box[3]
        except (ValueError, AssertionError):
            sys.exit("HIBA: --tower-box formatuma x0,y0,x1,y1")

    rows = load(a.raw)
    if len(rows) < 10:
        sys.exit("HIBA: tul keves hasznalhato minta a naploban.")
    dt = statistics.median([rows[k + 1][0] - rows[k][0] for k in range(len(rows) - 1)])
    sw = analyze(rows, box, a.lift)
    print("U1 cseremero v%s" % VERSION)
    print("  naplo: %.1f perc, %d minta, mintavetel kb. %.1f mp" % (
        (rows[-1][0] - rows[0][0]) / 60.0, len(rows), dt))
    if not sw:
        sys.exit("  nincs teljes fejcsere a naploban.")
    norm = [s for s in sw if s["csere_s"] < a.long]
    longs = [s for s in sw if s["csere_s"] >= a.long]
    print("  fejcsere: %d | rendes: %d | hosszu (>= %.0f mp, elso hasznalat vagy dokk-prime): %d" % (
        len(sw), len(norm), a.long, len(longs)))
    if norm:
        print("  csere, emelestol visszaeresztesig: median %.1f  atlag %.1f  min %.1f  max %.1f mp" %
              stats([s["csere_s"] for s in norm]))
        if box:
            print("  torony a csere utan:               median %.1f  atlag %.1f  min %.1f  max %.1f mp" %
                  stats([s["torony_utana_s"] for s in norm]))
            print("  torony a csere elott:              median %.1f  atlag %.1f  min %.1f  max %.1f mp" %
                  stats([s["torony_elotte_s"] for s in norm]))
            tot = [s["csere_s"] + s["torony_utana_s"] + s["torony_elotte_s"] for s in norm]
            print("  egy csere teljes ara toronnyal:    median %.1f  atlag %.1f mp" % (
                statistics.median(tot), statistics.mean(tot)))
            print("  ebbol a torony osszesen (a naplozott reszben): %.1f perc" % (
                sum(s["torony_utana_s"] + s["torony_elotte_s"] for s in sw) / 60.0))
    for s in longs:
        print("  hosszu csere: #%d T%d->T%d  %.1f mp" % (s["idx"], s["from"], s["to"], s["csere_s"]))

    base = a.raw[:-8] if a.raw.endswith("_raw.csv") else a.raw.rsplit(".", 1)[0]
    outp = base + "_swaptime.csv"
    with open(outp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["idx", "fejrol", "fejre", "t", "csere_s", "torony_elotte_s", "torony_utana_s"])
        for s in sw:
            w.writerow([s["idx"], s["from"], s["to"], "%.1f" % s["t"], "%.1f" % s["csere_s"],
                        "%.1f" % s["torony_elotte_s"], "%.1f" % s["torony_utana_s"]])
    print("  kimenet: %s" % outp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
