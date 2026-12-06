"""
scripts/case_study_assign.py
----------------------------
Assign the case study's items to further readers (docs/case-study-labels.md,
"Further readers, 2026-12-06").

Each reader labels about 30 items from the title and abstract and about 30
from the full text, never the same item both ways. Within each way, a reader's
items are 20 new ones and 10 taken from the reader before, so that every
reader's labels can be set beside another person's; the first reader of the
chain has 30 new ones.

New items are dealt from one queue per way, fixed by the seed. The first 90
places of the full-text queue hold every item the models labelled evaluates
from the full text, and the one item they split on; those of the abstract
queue hold the seven the models split on from the abstract. The rest of each
queue is the other items in random order. Readers are dealt in turn, so adding
a reader never changes an earlier reader's items.

    python scripts/case_study_assign.py READERS PAPERS

READERS is how many readers to deal to (4 to start). PAPERS is the folder of
full texts the models read, one folder per work, kept outside this repository.

Writes:
  labels/case_study_readers.tsv  reader, way, item, new or repeat
  cache/readers/<reader>/        each reader's two sheets, their full texts,
                                 and the definitions. In cache/ because the
                                 abstracts and full texts are the publishers'.
"""

from __future__ import annotations

import csv
import random
import shutil
import sys
from pathlib import Path

LABELS = Path("labels/case_study_labels.tsv")
RUNS = Path("labels/case_study_runs.tsv")
OUT = Path("labels/case_study_readers.tsv")
READING = Path("cache/case_study_reading.xlsx")
DEFS = Path("docs/case-study-labels.md")
CACHE = Path("cache/readers")
SEED = 20261206
FIRST, NEW, REPEAT = 30, 20, 10
HEAD = FIRST + 3 * NEW  # new items dealt to the first four readers
FT, AB = "full text", "title and abstract"

# Given to each reader with the frozen definitions, in place of the amendments
# after them, which name items and the labels others gave.
HOWTO = """
## How to label, for readers after the first

1. Do `1_title_and_abstract.xlsx` first and `2_full_text.xlsx` after. Do not
   change the first sheet once you have started the second.
2. On the first sheet, read only the title and abstract shown, as above.
3. On the second sheet, read the paper in `fulltext/`. The `.txt` is what was
   given to the language models; a `.pdf` beside it is the same paper as
   published. Read the definitions above with "the abstract" meaning the
   whole text: rule 1, the text decides, not what you know of the paper;
   rule 6, a text that cannot be read is *unclear*.
4. Write one of *evaluates*, *uses*, *mentions*, *unclear* in `label`, and in
   `note` why, for every *unclear* and wherever you were torn.
5. Until you have handed both sheets back, do not open `labels/` in the
   WhoChecked repository, run WhoChecked on these resources, or talk over
   items with another reader. Other readers' labels are kept from you so
   that yours can be set beside theirs.
6. The full texts are the publishers'. Keep them to yourself, and delete
   them when you are done.
"""


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def queue(rng: random.Random, items: list[str], first: list[str]) -> list[str]:
    rest = [i for i in items if i not in first]
    rng.shuffle(rest)
    head = first + rest[:HEAD - len(first)]
    rng.shuffle(head)
    return head + rest[HEAD - len(first):]


def assign(n: int, labels: list[dict]) -> list[tuple[str, str, str, str]]:
    rng = random.Random(SEED)
    ft_items = [r["item"] for r in labels if r["C_text"] == FT]
    ft_first = [r["item"] for r in labels if r["C_text"] == FT and r["C"] in ("evaluates", "")]
    ab_first = [r["item"] for r in labels if r["B"] == ""]
    queues = {FT: queue(rng, ft_items, ft_first),
              AB: queue(rng, [r["item"] for r in labels], ab_first)}
    rows, prev = [], {FT: [], AB: []}
    for k in range(n):
        reader = f"reader{k + 2}"
        mine: set[str] = set()
        for way in (FT, AB):
            # a repeat is never an item this reader has in the other way
            pool = [i for i in prev[way] if i not in mine]
            rep = rng.sample(pool, min(REPEAT, len(pool))) if k else []
            want = FIRST if k == 0 else NEW
            new = [i for i in queues[way] if i not in mine][:want]
            for i in new:
                queues[way].remove(i)
            mine |= set(new) | set(rep)
            rows += [(reader, way, i, "new") for i in new]
            rows += [(reader, way, i, "repeat") for i in rep]
            prev[way] = new
    return rows


def sheets(rows: list[tuple[str, str, str, str]], labels: list[dict], papers: Path) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font

    names = {r["resource"]: r["names"] for r in read(RUNS)}
    work = {r["item"]: r["work"] for r in labels}
    src = openpyxl.load_workbook(READING).worksheets[0]
    info = {r[0]: r for r in src.iter_rows(min_row=2, values_only=True)}
    rng = random.Random(SEED + 1)
    for reader in sorted({r[0] for r in rows}, key=lambda s: int(s[6:])):
        d = CACHE / reader
        if d.exists():
            shutil.rmtree(d)
        (d / "fulltext").mkdir(parents=True)
        frozen = DEFS.read_text(encoding="utf-8").split("\n## Amendment")[0]
        (d / "definitions.md").write_text(frozen.rstrip() + "\n" + HOWTO, encoding="utf-8")
        for way, fname in ((AB, "1_title_and_abstract.xlsx"), (FT, "2_full_text.xlsx")):
            items = [r[2] for r in rows if r[0] == reader and r[1] == way]
            rng.shuffle(items)
            items.sort(key=lambda i: i[:3])  # by resource, shuffled within
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "labels"
            head = ["item", "resource name", "resource paper", "citing work", "doi",
                    "year", "citing title", "abstract" if way == AB else "read",
                    "label", "note"]
            ws.append(head)
            for i in items:
                _, res, w, doi, year, title, abstract, *_ = info[i]
                if way == FT:
                    abstract = ", ".join(copy_text(papers / work[i], i, d / "fulltext"))
                ws.append([i, names.get(i[:3], ""), res, w, doi, year, title,
                           abstract, None, None])
            widths = (8, 18, 30, 13, 22, 6, 40, 80 if way == AB else 24, 12, 40)
            for col, wd in zip("ABCDEFGHIJ", widths):
                ws.column_dimensions[col].width = wd
            for row in ws.iter_rows():
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
            for c in ws[1]:
                c.font = Font(bold=True)
            ws.freeze_panes = "B2"
            wb.save(d / fname)


def copy_text(work: Path, item: str, to: Path) -> list[str]:
    """The text the models read, and the publisher's PDF where one was saved."""
    got = []
    for name, ext in (("source.pdf", ".pdf"), ("browser.pdf", ".pdf"), ("fulltext.txt", ".txt")):
        f = work / name
        if f.exists() and not (to / f"{item}{ext}").exists():
            shutil.copy(f, to / f"{item}{ext}")
            got.append(f"fulltext/{item}{ext}")
    return got


def main() -> int:
    n, papers = int(sys.argv[1]), Path(sys.argv[2])
    labels = read(LABELS)
    rows = assign(n, labels)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["reader", "way", "item", "role"])
        w.writerows(rows)
    sheets(rows, labels, papers)
    for reader in sorted({r[0] for r in rows}, key=lambda s: int(s[6:])):
        mine = [r for r in rows if r[0] == reader]
        print(reader, ", ".join(
            f"{way} {sum(r[1] == way for r in mine)} "
            f"({sum(r[1] == way and r[3] == 'repeat' for r in mine)} repeat)"
            for way in (AB, FT)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
