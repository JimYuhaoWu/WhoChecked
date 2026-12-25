# WhoChecked

**Has anyone independent evaluated this resource, and may you reuse it?**

Try it at **[whochecked.org](https://whochecked.org)**. There is nothing to
install and no account.

Papers that introduce a model, dataset, assay or tool usually report how well
it works, and those tests were run by the people who made it. WhoChecked helps
you find the papers where someone else tested it.

## How to use it

1. **Give the paper that introduced the resource.** A DOI or an arXiv id works
   best. A title works too, but check that it found the right paper.
2. **Open the report.** It lists the papers that cite the resource, with the
   ones that read most like evaluations at the top. Each one shows how many
   authors it shares with the original paper.
3. **Read the top papers.** WhoChecked goes by the words in titles and
   abstracts, so some of them won't be evaluations.
4. **Add PDFs if you have them.** The report then quotes the sentences that
   cite or name the resource, with page numbers. Anyone with the report's link
   can see them.

If you also give a link to the code, model weights or data, the report shows
the licence GitHub, Hugging Face or Zenodo gives for it.

## Sample reports

| Resource | Type |
|---|---|
| [ChromBPNet](https://whochecked.org/sample) | model |
| [scPerturb](https://whochecked.org/sample/dataset) | dataset |
| [CHANGE-seq](https://whochecked.org/sample/assay) | assay |
| [SaProt](https://whochecked.org/sample/full-text) | model, with PDFs added |

## How to read a report

Each citing paper is labelled by how many of its authors also wrote the
original paper:

| Label | Shared authors |
|---|---|
| independent | none |
| partial | some, under half |
| same-group | half or more |
| unknown | an author list is missing |

Keep these in mind:

- **A citation is not a test.** *Independent* means that no authors are shared.
  You still need to open the paper to see whether it tested the resource.
- **The score only sets the order.** It counts evaluation words such as
  "benchmark". An evaluation that uses none of those words scores zero.
- **The report does not say how good the resource is.** The results are in the
  papers it lists.
- **Papers can be missing.** WhoChecked relies on
  [OpenAlex](https://openalex.org), which does not have every paper or every
  citation. Finding no evaluation does not mean that nobody has done one.

[How to read a report](https://whochecked.org/help) explains the score, the
name matching, privacy and the limits in full.

## Run it yourself

You need Python 3.10 or later, and an [OpenAlex](https://openalex.org) API key
in the environment variable `OPENALEX_API_KEY`. Keep the key out of the code
and out of any issue you open.

```bash
git clone https://github.com/JimYuhaoWu/WhoChecked.git
cd WhoChecked
pip install -e ".[server]"
```

Print a report in the terminal:

```bash
python -m whochecked 10.1038/s41587-020-0555-7 --name CHANGE-seq
```

Or start the website on your own computer, at http://127.0.0.1:8000:

```bash
python -m whochecked.web
```

Run the tests:

```bash
python -m unittest discover -s tests
```

## How it differs from other tools

In a survey on 2026-10-27, updated on 2026-12-20, we found no other tool that
takes any resource, in any field, and shows which of the papers evaluating it
share authors with the people who made it.

<details>
<summary>The tools we compared</summary>

| Tool | What it does | Where it stops |
|---|---|---|
| [scite.ai](https://scite.ai/) | classifies 1.2–1.6B *citation statements* as supporting / mentioning / contrasting | about claims in prose, not about who did the evaluating; subscription |
| [Semantic Scholar](https://www.semanticscholar.org/product/api) | labels the intent of each citation as background, method or result | how a work is cited, not whether it evaluated the resource or who did |
| [CitePrism](https://arxiv.org/pdf/2605.16000) | flags "questionable self-cite" from author overlap plus low relevance | closest mechanism, opposite direction: audits a manuscript's own reference list for integrity, not a resource's validation status |
| self-citation tools ([scholar_citations](https://github.com/rahvis/scholar_citations), Self-Citations Checker) | self-citation rate for an author profile; any shared author counts | author-level bibliometrics; no notion of a resource or of an evaluation |
| [OpenEBench](https://openebench.bsc.es/tool/) (ELIXIR) | platform where communities *run* benchmarks; 34k+ tools from bio.tools | hosts benchmarks. Its own documentation describes a "neutral framework" but records no evaluator independence and computes no conflict-of-interest measure |
| [bio.tools](https://bio.tools/bio.tools) | tool metadata registry | no evaluation-independence field |
| [RRIDs](https://www.rrids.org/) | identifiers written into methods sections, so the papers that used a resource can be listed | records use, not evaluation; no notion of independence |
| [Curate Science](https://curatescience.org/app/replications), [ReplicationWiki](https://blog.repec.org/2020/08/04/a-replication-database-for-economics-and-social-sciences-the-replicationwiki/), FORRT Replication Database | track replications in psychology and economics | their "independence" means independent *samples*, not independent *authors*; field-specific and hand-curated |
| [ModelGo](https://dl.acm.org/doi/10.1145/3589334.3645520), DPExplorer, [REUSE](https://github.com/fsfe/reuse-tool) | ML licence-compliance analysis | licence only; repository or workflow input, not a DOI; no evidence layer |

</details>

## Licence

[MIT](LICENSE)
