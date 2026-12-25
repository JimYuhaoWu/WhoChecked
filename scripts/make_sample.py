"""
scripts/make_sample.py
----------------------
Rebuild the frozen reports behind /sample and the pages under it by running the
site's examples against the live services. Everything in them is public: each
example's own paper, and the works that cite it.

    python scripts/make_sample.py [model] [dataset] [assay]
    python scripts/make_sample.py full-text PAPER.pdf ...

With no argument, rebuilds the first three. The full-text sample takes the
papers to add, uploaded as a visitor would; only papers under CC BY belong
there, since the sample publishes sentences from them. Reads the OpenAlex key from the environment,
as the server does.
"""

import io
import json
import sys
import tempfile
from pathlib import Path

from whochecked import deposits, github, jobs, web


def add_papers(result: dict, papers: list[str]) -> dict:
    """The report after `papers` are uploaded to it, through the site itself."""
    with tempfile.TemporaryDirectory() as d:
        store = jobs.Store(Path(d))
        job_id = store.submit("sample", [])
        store.finish(job_id, result=result)
        r = web.create_app(store).test_client().post(
            f"/r/{job_id}/papers", content_type="multipart/form-data",
            data={"papers": [(io.BytesIO(Path(p).read_bytes()), Path(p).name)
                             for p in papers]})
        assert r.status_code == 303, r.status
        return store.get(job_id)["result"]


def main() -> int:
    kinds, papers = sys.argv[1:], []
    if kinds[:1] == ["full-text"]:
        kinds, papers = kinds[:1], kinds[1:]
        if not papers:
            raise SystemExit("full-text needs the papers to add")
    for ex in [*web.EXAMPLES, web.FULLTEXT_EXAMPLE]:
        if ex["kind"] not in (kinds or ["model", "dataset", "assay"]):
            continue
        # A fresh cache, so the sample's date is the day it was made.
        with tempfile.TemporaryDirectory() as d:
            result = web.run(Path(d))(ex["query"], [ex["names"]],
                                      github.parse_repo(ex["repo"]),
                                      deposits.parse_link(ex["weights"]))
        if papers:
            result = add_papers(result, papers)
        ex["file"].write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8", newline="\n")
        print(f"{ex['file'].name}: {len(result['rows'])} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
