#!/usr/bin/env python3
"""Compute Figma-migration progress from figma-migration-ledger.json.

The percentage is DERIVED here rather than written by hand anywhere, so it cannot
drift between reports -- the failure mode that produced five stale counts in the
review artifacts of 2026-08-22.

Usage:  python openspec/metrics/figma-progress.py
"""
import json
import pathlib

LEDGER = pathlib.Path(__file__).with_name("figma-migration-ledger.json")


def main() -> None:
    d = json.loads(LEDGER.read_text(encoding="utf-8"))
    total = done = 0
    print(f"{'lote':6s} {'hecho':>7s} {'total':>7s} {'%':>6s}  items")
    print("-" * 62)
    for b in d["batches"]:
        bt = sum(i["points"] for i in b["items"])
        bd = sum(i["points"] for i in b["items"] if i["status"] == "done")
        total += bt
        done += bd
        pct = 100 * bd / bt if bt else 0.0
        n_done = sum(1 for i in b["items"] if i["status"] == "done")
        print(f"{b['id']:6s} {bd:7d} {bt:7d} {pct:5.1f}%  {n_done}/{len(b['items'])}  {b['name']}")
    print("-" * 62)
    pct = 100 * done / total if total else 0.0
    print(f"{'TOTAL':6s} {done:7d} {total:7d} {pct:5.1f}%")
    oos = d.get("out_of_scope", {})
    for name, info in oos.items():
        print(f"\nfuera de alcance: {name} ({info['frames']} frames) -- {info['reason'][:80]}")
    in_prog = [i for b in d["batches"] for i in b["items"] if i["status"] == "in_progress"]
    report_blocked(d, total, done)
    if in_prog:
        print("\nen curso:")
        for i in in_prog:
            print(f"  {i['ref']:6s} {i['name']} ({i['points']} pts)")



def report_blocked(d, total, done):
    """Split the denominator by what can actually be built now.

    The raw percentage misrepresents batch F: most of its points cannot be built
    yet, and that is a backend/design fact rather than a matter of effort. Without
    this split the number looks like it stalls on F for reasons nobody can name.
    """
    items = [i for b in d["batches"] for i in b["items"]]
    blocked = [i for i in items if i.get("blocked_by")]
    # Match the explicit field, never the note prose: the first version of this
    # matched a phrase and found 1 of 4 navbar variants, because three of them say
    # "same as F.32" rather than repeating the sentence.
    tied = [i for i in items if not i.get("blocked_by") and i.get("defer_to_consumer")]
    bp = sum(i["points"] for i in blocked)
    tp = sum(i["points"] for i in tied)
    buildable = total - bp - tp
    print("-" * 62)
    print(f"bloqueados por backend/dato inexistente: {bp:3d} pts ({100 * bp / total:.1f}%)")
    for i in blocked:
        print(f"    {i['ref']:6s} {i['name'][:38]:38s} {i['blocked_by'][:42]}")
    print(f"atados al lote que los consume:          {tp:3d} pts ({100 * tp / total:.1f}%)")
    print(f"CONSTRUIBLE AHORA:                       {buildable:3d} pts ({100 * buildable / total:.1f}%)")
    if buildable:
        print(f"  avance sobre lo construible: {100 * done / buildable:.1f}%")


if __name__ == "__main__":
    main()
