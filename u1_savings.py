#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
U1 savings estimator v0.1: how much time and filament does the prime tower cost in this file?

Reads a sliced G-code file (Snapmaker Orca, prime tower enabled) and reports:
  - the number of real toolchanges,
  - the filament that goes into the prime tower (grams, per tool and in total),
  - the estimated time spent at the tower.

The filament figure is computed from the file itself. The time figure is an ESTIMATE:
toolchanges x seconds-per-toolchange, where the default (11.2 s) is the median measured
on one Snapmaker U1 (tower visit before + after a toolchange). Measure your own with
u1_swaplog.py and pass it with --tower-s.

It only reads a file; it does not talk to the printer.

Usage:
  python3 u1_savings.py model.gcode
  python3 u1_savings.py model.gcode --tower-s 11.2 --hu
"""
import argparse
import math
import re
import sys

VERSION = "0.1"
RW = re.compile(r"([XYZEF])(-?\d*\.?\d+)")
RT = re.compile(r"^T(\d+)\s*$")

TXT = {
    "en": dict(
        file="File", changes="Toolchanges", time="Slicer time estimate", total="Filament in the file",
        tower="Filament in the prime tower", pertool="  per tool (g)", tsave="Estimated time at the tower",
        basis="(%d toolchanges x %.1f s; measured default, see --tower-s)", notower="No prime tower found in this file.",
        box="Tower footprint", note="Time is an estimate, filament is computed from the file.",
        of="of", none="unknown"),
    "hu": dict(
        file="Fájl", changes="Fejcserék", time="A szeletelő időbecslése", total="Szál a fájlban",
        tower="Szál a törlőtoronyban", pertool="  fejenként (g)", tsave="Becsült idő a toronynál",
        basis="(%d fejcsere x %.1f mp; mért alapérték, lásd --tower-s)", notower="Ebben a fájlban nincs törlőtorony.",
        box="A torony helye", note="Az idő becslés, a szálmennyiség a fájlból számolt érték.",
        of="/", none="ismeretlen"),
}


def header_list(lines, key, cast=float):
    for l in lines:
        if l.startswith("; " + key + " =") or l.startswith("; " + key + ":"):
            raw = re.split(r"[=:]", l, maxsplit=1)[1].strip()
            out = []
            for p in re.split(r"[;,]", raw):
                try:
                    out.append(cast(p.strip()))
                except ValueError:
                    pass
            if out:
                return out
    return []


def slicer_seconds(lines):
    for l in lines:
        m = re.search(r"estimated printing time.*?=\s*(.*)$", l)
        if m:
            s = 0
            for v, u in re.findall(r"(\d+)\s*([dhms])", m.group(1)):
                s += int(v) * dict(d=86400, h=3600, m=60, s=1)[u]
            return s
    return None


def analyze(path):
    lines = open(path, encoding="utf-8", errors="ignore").read().split("\n")
    dens = header_list(lines, "filament_density") or [1.24]
    dia = header_list(lines, "filament_diameter") or [1.75]
    tool, typ, x, y = 0, None, None, None
    changes, seen_tool = 0, False
    e_tool, e_tower = {}, {}
    box = [1e9, 1e9, -1e9, -1e9]
    for l in lines:
        if l.startswith(";TYPE:"):
            typ = l[6:].strip()
            continue
        m = RT.match(l)
        if m:
            t = int(m.group(1))
            if t < 16:
                if seen_tool and t != tool:
                    changes += 1
                tool, seen_tool = t, True
            continue
        if l[:3] not in ("G1 ", "G0 "):
            continue
        w = {k: float(v) for k, v in RW.findall(l.split(";", 1)[0])}
        nx, ny = w.get("X", x), w.get("Y", y)
        e = w.get("E", 0.0)
        if e > 0 and ("X" in w or "Y" in w) and typ:
            e_tool[tool] = e_tool.get(tool, 0.0) + e
            if "tower" in typ.lower():
                e_tower[tool] = e_tower.get(tool, 0.0) + e
                for px, py in ((x, y), (nx, ny)):
                    if px is not None and py is not None:
                        box[0], box[1] = min(box[0], px), min(box[1], py)
                        box[2], box[3] = max(box[2], px), max(box[3], py)
        x, y = nx, ny

    def grams(mm, t):
        d = dia[t] if t < len(dia) else dia[0]
        rho = dens[t] if t < len(dens) else dens[0]
        return mm * math.pi * (d / 2) ** 2 * rho / 1000.0

    g_tool = {t: grams(v, t) for t, v in e_tool.items()}
    g_tower = {t: grams(v, t) for t, v in e_tower.items()}
    return dict(changes=changes, g_tool=g_tool, g_tower=g_tower, seconds=slicer_seconds(lines),
                box=box if box[0] < 1e8 else None)


def fmt_time(s):
    s = int(round(s))
    return "%d h %02d min" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%d min %02d s" % (s // 60, s % 60)


def main(argv=None):
    ap = argparse.ArgumentParser(description="U1 savings estimator: time and filament the prime tower costs")
    ap.add_argument("gcode")
    ap.add_argument("--tower-s", type=float, default=11.2,
                    help="seconds at the prime tower per toolchange (default: median measured on one U1)")
    ap.add_argument("--hu", action="store_true", help="Hungarian output")
    a = ap.parse_args(argv)
    T = TXT["hu" if a.hu else "en"]
    r = analyze(a.gcode)
    total, tower = sum(r["g_tool"].values()), sum(r["g_tower"].values())
    print("%s: %s" % (T["file"], a.gcode))
    print("%s: %d" % (T["changes"], r["changes"]))
    print("%s: %s" % (T["time"], fmt_time(r["seconds"]) if r["seconds"] else T["none"]))
    print("%s: %.2f g" % (T["total"], total))
    if tower <= 0:
        print(T["notower"])
        return 0
    print("%s: %.2f g %s %.2f g (%.1f%%)" % (T["tower"], tower, T["of"], total, 100 * tower / total))
    print("%s: %s" % (T["pertool"], ", ".join("T%d %.2f" % (t + 1, g) for t, g in sorted(r["g_tower"].items()))))
    ts = r["changes"] * a.tower_s
    pct = (" (%.1f%%)" % (100 * ts / r["seconds"])) if r["seconds"] else ""
    print("%s: %s%s" % (T["tsave"], fmt_time(ts), pct))
    print("  " + T["basis"] % (r["changes"], a.tower_s))
    b = r["box"]
    print("%s: X %.0f-%.0f, Y %.0f-%.0f mm" % (T["box"], b[0], b[2], b[1], b[3]))
    print(T["note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
