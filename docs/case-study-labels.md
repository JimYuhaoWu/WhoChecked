# Case study — label definitions

Frozen 2026-11-17, before any item was labelled. A change after this is
recorded here with its date and the items it touches; the definitions above
the change still apply to labels written before it.

Each item on `labels/case_study_sheet.tsv` is a work that cites one of the 24
resources. Read its title and abstract and give it **one** label for what it
does **with that resource**, not for what kind of paper it is. A reader does not
see its score, its rank, whether it was drawn at random, or its author overlap
with the resource's paper; `labels/case_study_key.tsv` holds those and is not
opened until both readers are done.

## The labels

**evaluates** — the work measures how well the resource does what it claims,
and reports the result. Its abstract says, or makes plain, that the resource
is one of the things measured.

- A benchmark that runs the resource against others on shared data.
- A comparison of an assay with another assay on the same samples.
- A study of where the resource fails: errors, bias, poor reproducibility,
  missing coverage, wrong annotations.
- A new method that reports beating the resource on a stated measure, when
  the resource is named as a baseline.

**uses** — the work relies on the resource to get its own results, without
measuring the resource.

- Running the model to score variants; taking markers from the database;
  profiling samples with the assay.
- Building on the resource (a new model on its architecture, a database
  importing its records) without reporting how well it does.

**mentions** — the work cites the resource without using or measuring it, or
the abstract gives no sign of either.

- Reviews, perspectives, and introductions that list it among others.
- A paper whose abstract is about something else entirely.

**unclear** — the abstract cannot tell evaluates, uses and mentions apart for
this resource. Write why in `note`.

## Rules for the hard cases

1. **The abstract decides, not the reader's knowledge.** A paper the reader
   knows to be a benchmark, whose abstract does not say so, is *unclear*, with
   the knowledge written in `note`. The finding is about what the tool can
   surface from what OpenAlex holds.
2. **A benchmark of many** counts as *evaluates* only if the abstract names
   this resource, or names its class so that this resource must be in it
   ("all published single-cell protocols"; "deep learning models of chromatin
   accessibility" is not enough on its own). Otherwise *unclear*.
3. **Beating a baseline** is *evaluates* when the resource is named as the
   thing beaten. "Outperforms existing methods" with no names is *unclear*.
4. **Using and measuring.** When a work does both, *evaluates* wins only if
   the measurement is reported as a result, not as a check in passing ("we
   confirmed DeepSEA's predictions with a reporter assay for three variants"
   is *uses*).
5. **An update or a protocol of the same resource**, by its own authors, that
   reports how well the resource does is still *evaluates*. Who wrote it is
   not the label's business: independence comes from author overlap, which
   the tool derives afterwards.
6. **Not in English, or no abstract on the sheet** — *unclear*, noted. The
   sheet should hold none without an abstract; report any.
7. **One label.** If torn between two, take the one the abstract supports
   more plainly and write the other in `note`.

## What the labels are used for

The finding counts *evaluates* works and the time from each resource's paper
to the first one by an independent group, per kind of resource, never as a
ranking of resources. Precision in the top 10 and the share of *evaluates*
among the random 5 measure the ranking. Every number keeps *unclear* apart:
an item that could not be labelled is unknown, not a no.

## Amendment, 2026-12-03 — labels from two texts

Nothing above is changed. This adds how the labels were in the end made, and
why.

**Why.** Reading the sheet, the first reader found that most abstracts
would be *unclear* under rule 1: an abstract rarely says what a paper did with
one of the many works it cites. Labels that are mostly *unclear* measure how
little an abstract says, not who checked a resource.

**What changed.** Every item is labelled twice, by the same definitions:

| Labels | By | Text read |
|---|---|---|
| A | the first reader, by hand | title and abstract |
| B | three language models, majority vote | title and abstract |
| C | the same three models, majority vote | the full text, where the reader could obtain it (339 of 360); otherwise the title and abstract |

B against C measures what full text adds, with the labeller and definitions
held fixed. A against B measures the models against a person on the same
text. A is the plan as frozen. Each set is reported apart, never pooled.

**The definitions given to the models** are the ones above, in a prompt,
with these changes of wording only: "the abstract" reads "the text given";
`note` reads the reply's `reason`; rule 5 drops its last sentence; rule 6
reads "no usable text". The prompt is `labels/case_study_prompt.txt`. The
models were `deepseek-flash`, `glm-flash` and `Qwen` on a local
OpenAI-compatible endpoint, at temperature 0. A full text over 300,000
characters is read in parts, each with the reference list, and the item
takes its strongest label across parts (*evaluates*, then *uses*, then
*mentions*).

**A run that does not count.** A first full-text run, on 2026-11-30, used
definitions written for that run, not these: it took *evaluates* whenever a
work both used and measured the resource, took it whenever the resource was
run as a baseline in a results table, whether or not it was named as beaten,
and had no rule for benchmarks of many. It was rerun on these
definitions and is not reported as a result.

**What the first reader saw.** The first reader saw that run's votes, for all
360 items, before labelling A, and checked 29 of its full-text labels by hand.
The reader reports not recalling the votes while labelling. A is therefore
not strictly blind to C, and the write-up says so.

**A person's label overrides the vote.** Where the first reader labelled an
item blind against the models' text and disagreed with the vote, the
reader's label stands in C, and the vote is kept beside it. Two items:
R02-09 and R21-12, both voted *evaluates*. Items the vote leaves without a
majority are labelled by a person the same way.

**Full texts are not committed.** They were obtained by the first reader and
are the publishers' to publish. Their sources are recorded per item.

## Set A as labelled, 2026-12-06

The first reader labelled all 360 items by hand from title and abstract, and
found it confusing and hard. The labels are kept as written: they are what a
careful reader can tell when only the title and abstract are shown, and
changing any after seeing set C would end their blindness to it.

What they show, beside C (`scripts/case_study_compare.py`):

- **279 of 360 are *unclear*.** An abstract seldom says what a paper did with
  one of the works it cites. A benchmark need not name every model it ran in
  its abstract, and an analysis need not name the model or database it used.
- **All 44 *evaluates* have a benchmarking word in the title** (benchmark,
  evaluate, compare, assess). The full text confirms 6. A benchmark title
  says a paper evaluates something, not that it evaluates this resource.
  That is the signal WhoChecked's score rests on, which is why benchmark
  papers fill its top 10.
- **Some labels look like slips**, a title naming the resource as the thing
  benchmarked labelled *mentions* (R17-12, R20-01). The sheet shows each
  resource by its paper's title, not its name (CITE-seq appears as
  "Simultaneous epitope and transcriptome measurement in single cells"),
  which left the reader to make that link item by item. They stand as
  labelled.
- **No item carries a note**, though the definitions ask for one with every
  *unclear*.
- **A agrees with C on 30 of 360 items**, about what chance gives from their
  counts, which bears out that A was labelled without recalling the first
  run's votes.

## Further readers, 2026-12-06

Fixed before any further reader has labelled. Co-authors label part of the
sample, as readers 2 to 5; more may join, as readers 6 on.

**What each reads.** About 30 items from the title and abstract, as set A,
and about 30 from the full text, as set C, never the same item both ways.
The title-and-abstract sheet comes first and is not changed once the
full-text one is begun. Within each way, a reader has 20 items no one before
them had and 10 from the reader before them; reader 2 has 30 new ones. So
every reader's labels can be set beside another person's on the same text.

**Which items.** `scripts/case_study_assign.py`, seed 20261206, writes
`labels/case_study_readers.tsv`. New items are dealt in turn from one queue
per way. The first 90 places of the full-text queue hold all 30 items set C
labels *evaluates* from the full text, and R19-10, which the vote split on;
the first 90 of the title-and-abstract queue hold the seven the vote split on
from the abstract. The rest of each queue is random. *Evaluates* is about one
item in eleven, so a plain random draw would check it on three items per
reader; this checks every one. Results from these items are reported knowing
how they were chosen, never as a random sample. A reader added later is dealt
from where the queues stopped, and changes no earlier reader's items.

**What each sees.** The definitions above, without these amendments, and
instructions to read "the abstract" as the whole text on the full-text sheet.
The full text is the one the models read, with the publisher's PDF where one
was saved. Each sheet now shows the resource's own name beside its paper's
title, which set A's sheet did not. No reader sees another's labels, the
votes, or the key.

**The split items.** The eight items the vote split on are labelled by the
reader they are dealt to as new, and that label fills B or C. A second
reader's label on the same item counts only toward agreement. The first
reader's set A labels do not fill B: they come from the same text, and would
make A and B agree on those items by construction.
