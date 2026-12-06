"""
scripts/case_study_compare.py
-----------------------------
The case study's three label sets side by side (docs/case-study-labels.md,
"Amendment, 2026-12-03"): A, the first reader on title and abstract; B, the
models on title and abstract; C, the models on the full text.

    python scripts/case_study_compare.py

Prints each set's counts, each pair cross-tabulated, and per kind of resource
the works labelled evaluates and the resources with at least one by an
independent group. Items without a label (a split vote not yet labelled by a
person) are counted apart, never as a no.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

LABELS = Path("labels/case_study_labels.tsv")
KEY = Path("labels/case_study_key.tsv")
RUNS = Path("labels/case_study_runs.tsv")
ORDER = ("evaluates", "uses", "mentions", "unclear", "")
SETS = {"A": "first reader, title and abstract", "B": "models, title and abstract",
        "C": "models, full text"}


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    labels = read(LABELS)
    key = {r["item"]: r for r in read(KEY)}
    kind = {r["resource"]: r["kind"] for r in read(RUNS)}
    name = lambda l: l or "no label yet"

    for s, what in SETS.items():
        c = Counter(r[s] for r in labels)
        print(f"{s} ({what}): " + ", ".join(f"{name(l)} {c[l]}" for l in ORDER if c[l]))

    for x, y in (("A", "B"), ("B", "C"), ("A", "C")):
        print(f"\n{x} down, {y} across: " + " | ".join(name(l) for l in ORDER))
        for a in ORDER:
            row = [sum(r[x] == a and r[y] == b for r in labels) for b in ORDER]
            if sum(row):
                print(f"  {name(a):13}" + "".join(f"{n:>6}" for n in row))
        print(f"  same label: {sum(r[x] == r[y] for r in labels)} of {len(labels)}")

    print("\nLabelled evaluates, top 10 / random 5, and resources with one by an "
          "independent group (author overlap, from the key):")
    for k in ("model", "dataset", "assay"):
        items = [r for r in labels if kind[r["item"][:3]] == k]
        n_res = len({r["item"][:3] for r in items})
        parts = []
        for s in SETS:
            ev = [r for r in items if r[s] == "evaluates"]
            top = sum(key[r["item"]]["draw"] == "top" for r in ev)
            ind = {r["item"][:3] for r in ev if key[r["item"]]["overlap"] == "independent"}
            parts.append(f"{s} {top}/{len(ev) - top}, {len(ind)} of {n_res}")
        print(f"  {k:8} " + "; ".join(parts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
