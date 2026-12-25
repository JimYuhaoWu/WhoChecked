# Exact-word results in papers read in full

Drafted, agreed and built 2026-12-21. The three decisions are settled as
proposed and listed at the end, with what changed while building.

## What it is for

A report says who tested a resource. It does not say how the resource did,
which is the reader's next question. For a paper the user supplies, WhoChecked
will show every place the paper names the resource, in the paper's own words,
with the page. This is what a reader does by hand with Ctrl+F, done for all the
supplied papers at once.

It quotes; it does not summarise, pick or judge. That keeps it on the right
side of the rule that WhoChecked reports and does not conclude.

## What the report did before

Measured on one live report: a protein language model, with its ten top-ranked
citing works supplied. On a first reading, seven of the ten test the model.

- **Sentences are left out.** At most 12 are kept per paper, citing sentences
  first. One paper had 22, and the 10 left out were on its later pages. They
  held most of its results on the model, favourable and not, including the one
  sentence saying it generalised less well than a larger model.
- **Some quotes do not show the name.** Each is cut to its first 600
  characters. In 5 quotes the cut fell before any use of the name. Three of
  them were the results tables of a paper whose results are only in tables.
- **A name with a number attached is missed.** A superscript citation can be
  glued on in extraction ("Name61"), and the search wants a whole word. One
  paper lost at least two sentences this way.
- **Section labels can be wrong.** A label is the last heading recognised, and
  many headings are not ("5 Experiments", "Discussion & conclusion"). One
  paper's results were labelled Introduction.
- **Numeric tables read as noise.** A table comes out as a run of numbers with
  its rows and columns lost.

## What changes

One list per paper, in page order, replaces today's list. It holds every
sentence that cites the resource's paper, as now, and every sentence that names
the resource.

    Named in 9 sentences, on pp. 2, 5, 8, 9; cited in 1 of them.

    p. 5 · cites it by number, names it
      **Examplenet** [12] was run with its default settings.
    p. 8 · names it · Table 2 is on this page
      **Examplenet** ranked third on the held-out set.
    p. 8 · in numbers that look like a table · Table 2 is on this page
      Not quoted: rows and columns are lost in extraction. Read it in your copy.

1. **Every hit is counted and its page listed**, whether or not it is quoted.
   Up to 40 are listed per paper (Decision 3). Past that the report says how
   many were not listed and on which pages.
2. **Page order, no selection.** Nothing marks a sentence as a result, as good
   or as bad, and nothing is moved up for looking like one.
3. **Every quote shows the name**, in bold. A sentence over 600 characters is
   shown as the text around the name, with "…" where it was cut.
4. **A name with digits attached is shown and marked**: "the name with a number
   attached: a citation, or another version". It is not silently counted as the
   name, because "Smart-seq" is not "Smart-seq2".
5. **Tables and figures get a pointer.** Each hit lists the captions found on
   its page. That says where to look, not that the hit is in that table.
6. **The section label becomes "last heading seen: …"**, which is what it is.
7. **The full-text score does not change**, nor does the order of the papers.
   It is computed on the same sentences as today, not on the longer list.
8. **After the reference list begins, only pages are given.** An appendix there
   cannot be told from the list, so nothing is quoted from it.

Matching otherwise stays as it is: the names the user gave, ignoring case. A
name that is also an ordinary word will bring in ordinary uses of it; the bold
makes those quick to skip.

## What the report must say beside the list

- "These are the paper's words. A paper may be repeating the developers' own
  claim, so check the page before reading a sentence as this paper's result."
  One of the seven does exactly this.
- "A result can be in a figure, or in a sentence that does not use the name.
  Neither is found here." One of the seven has its results only in a figure.
- With no hit: "The name was not found in the extracted text. That is unknown,
  not absent." Never "not tested".
- With no name given: "No resource name was given to look for", as now.

## Not in this version

- Screenshots. They would put publishers' figures on a link anyone can open,
  and mean storing images when the site says it keeps only extracted text.
- Rebuilding tables, reading figures, OCR.
- Any tally of favourable and unfavourable sentences, any summary, any new
  score.
- Works the user did not supply. Those have only a title and an abstract.

## Privacy and storage

More of each paper is shown than today, to anyone with the report's link. So:

- the upload form and the help page say "every sentence that names or cites the
  resource, up to 40 a paper", in place of "the sentences that cite";
- the quotes are stored in the job and deleted with it after 7 days, as now;
- the file is still never written to disk, so **a report made before this
  change does not gain the new list**. Its papers have to be supplied again.
  Old entries must still render until they expire.

## Where the change goes

- `whochecked/fulltext.py`: `read()` returns the full list, the counts and the
  pages. The score's input is left alone.
- `whochecked/templates/job.html`: the list, the notes and the form's warning.
- `whochecked/templates/help.html`: what is shown, and how much.
- `tests/test_fulltext.py`, `tests/test_web.py`: invented papers only.

## How it was checked

**Tests, on invented text:** every hit is listed; past 40 the pages are given; a
long sentence keeps the name; "Name61" is shown and marked; a block of numbers
gives a pointer and a short numeric result is still quoted; a name after the
reference list gives its page; no hit reads as unknown; an entry stored in the
old form still renders; a name holding HTML is escaped inside the bold.

**On real papers, on 2026-12-21**, with the `pypdf` version whose counts match
the live server's. A second PDF reader listed the pages naming the resource, and
the two lists were compared.

- **The ten papers above.** No page was missed. The paper with 22 hits shows all
  22. The paper with results only in tables points to Tables 1-3 on pp. 8-10.
  The paper with results only in a figure shows its methods sentences.
- **Fifteen case-study papers:** six citing a dataset, nine citing an assay.
  One page was missed, where extraction had run the words together. One paper
  passed the limit of 40, with 42.

Not checked: whether the fifteen test their resource. They were taken because
their files were to hand, so they check the search, not the reading of results.

## Found on the way

- **Fixed: a range in square brackets was taken for a citation.** In one of the
  ten papers a table of residue ranges such as `[21-35]` was read as citing
  reference 29. The score was computed on that table, and the true citation,
  "Name,29", was not recognised as one. Its score went from 0.00 to 2.00; the
  other nine did not change.
- **Fixed: a hyphenated name split at a line's end was lost**, because joining
  the line drops the hyphen. This can add sentences to the score of a paper
  with no citation found.
- **Open: a DOI can pick up the text after it.** One was read as `…715152doi`,
  which would stop a paper matching its row. It did not cause the unmatched
  paper here, whose row carries the journal's DOI and not the preprint's.

## Decisions, settled 2026-12-21

1. **Every hit is shown.** Picking out the sentences that look like results needs
   a word list, and a word list would have chosen a repeated developers' claim.
   The cost is more to skim.
2. **A numeric table is pointed to, not printed.** Its numbers without their
   columns can be read as the wrong metric. The rule is that at least a quarter
   of the characters are digits **and** there are at least 12 numbers. The
   second half was added while building: without it "scored 0.912, 0.845 and
   0.771" would have been hidden as a table.
3. **Up to 40 a paper**, so that a follow-up paper naming the resource on every
   page is not largely reproduced on a public link.
