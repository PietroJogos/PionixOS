#!/usr/bin/env python3
"""Pionix OS - compare two mem-test.py runs (e.g. 0.0.3 and 0.0.4).

Usage: mem-compare.py <before-prefix> <after-prefix> [label-before] [label-after]

Reads <prefix>-snapshots.jsonl written by mem-test.py and prints Markdown
tables: memory in use (MemTotal - MemAvailable), zram, and PSS (MiB) of the
main processes at each measuring point. Only numbers measured by the guest
kernel are printed; nothing is estimated.
"""
import json
import sys

GROUPS = [
    ("labwc", lambda p: p["comm"] == "labwc"),
    ("pionix-shell", lambda p: p["comm"] == "pionix-shell"),
    ("pulseaudio", lambda p: p["comm"] == "pulseaudio"),
    ("pionix-browser (interface)", lambda p: p["comm"] == "pionix-browser"),
    ("WebKitWebProcess (páginas)", lambda p: p["comm"].startswith("WebKitWebProces")),
    ("WebKitNetworkProcess", lambda p: p["comm"].startswith("WebKitNetworkPr")),
]
POINTS = ["idle", "browser-page", "browser-youtube", "after-close"]


def load(prefix):
    out = {}
    for line in open(prefix + "-snapshots.jsonl", encoding="utf-8"):
        d = json.loads(line)
        out[d["label"]] = d
    return out


def mib(kb):
    return f"{kb / 1024:.0f}"


def main():
    a, b = load(sys.argv[1]), load(sys.argv[2])
    la = sys.argv[3] if len(sys.argv) > 3 else "antes"
    lb = sys.argv[4] if len(sys.argv) > 4 else "depois"
    print(f"| Situação | {la}: em uso (MiB) | {lb}: em uso (MiB) | diferença | {la}: zram | {lb}: zram |")
    print("|---|---:|---:|---:|---:|---:|")
    for pt in POINTS:
        if pt not in a or pt not in b:
            continue
        ua, ub = a[pt]["used_kb"], b[pt]["used_kb"]
        za = (a[pt].get("zram") or {}).get("used_kb", 0)
        zb = (b[pt].get("zram") or {}).get("used_kb", 0)
        print(f"| {pt} | {mib(ua)} | {mib(ub)} | {(ub - ua) / 1024:+.0f} | {mib(za)} | {mib(zb)} |")
    print()
    for pt in POINTS:
        if pt not in a or pt not in b:
            continue
        extra = ""
        if "playing" in b[pt] or "playing" in a[pt]:
            extra = f" (vídeo tocando nas verificações: {la} {a[pt].get('playing')}, {lb} {b[pt].get('playing')})"
        print(f"**{pt}**{extra}: PSS por processo (MiB; swap entre parênteses)\n")
        print(f"| Processo | {la} | {lb} |")
        print("|---|---:|---:|")
        for name, pred in GROUPS:
            pa = [p for p in a[pt]["procs"] if pred(p)]
            pb = [p for p in b[pt]["procs"] if pred(p)]
            if not pa and not pb:
                continue
            def fmt(ps):
                if not ps:
                    return "—"
                pss = sum(p.get("pss", 0) for p in ps)
                sw = sum(p.get("swap", 0) for p in ps)
                n = f" ×{len(ps)}" if len(ps) > 1 else ""
                return f"{mib(pss)}{n}" + (f" ({mib(sw)})" if sw >= 1024 else "")
            print(f"| {name} | {fmt(pa)} | {fmt(pb)} |")
        ta = sum(p.get("pss", 0) for p in a[pt]["procs"])
        tb = sum(p.get("pss", 0) for p in b[pt]["procs"])
        print(f"| **total (todos os processos)** | {mib(ta)} | {mib(tb)} |\n")


if __name__ == "__main__":
    main()
