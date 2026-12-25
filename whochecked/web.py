"""
whochecked/web.py
-----------------
The server, M3. A query is submitted by POST, becomes a job, and the job's
page is the bookmarkable link: it refreshes itself until the report is ready.

    python -m whochecked.web [--port 8000] [--jobs jobs] [--cache-dir cache]

Needs the [server] extra, and reads OPENALEX_API_KEY from the environment.

What keeps a query private, from ROADMAP's job design:

* It travels in a POST body, so it is in no URL, no access log and no
  referrer. The job's link is a random id (whochecked.jobs).
* No cookie is set, and nothing is kept about who submitted.
* Every response sends `Referrer-Policy: no-referrer`, so following a DOI
  out of a report does not hand the report's link to the publisher.
* A paper supplied to a report is held in memory, never on disk, and only the
  evidence read from it is kept, in the job (whochecked.fulltext).

What keeps one visitor, or another site's form, from spending everyone's
OpenAlex budget:

* At most PAPERS_PER_HOUR papers are accepted an hour, counted across
  everyone from the jobs on disk. A limit per visitor would need their
  address, and the server keeps nothing about who submitted.
* A job starts only when OpenAlex's reported daily budget can pay for the
  costliest query; until then it waits in the queue instead of failing.
"""

from __future__ import annotations

import argparse
import collections
import io
import json
import math
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, Request, abort, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from whochecked import deposits, fulltext, github, jobs, openalex
from whochecked.report import (GAP_RULE, MATCHING_RULE, SCORING_RULE, VERDICTS,
                               build_rows, overlap_counts, sections)
from whochecked.score import MIN_NAME, usable_names

# Longer than any DOI or title; a cap on what one form can make the worker do.
MAX_QUERY = 500

# Papers of one resource in a job: a preprint and its journal version, say.
MAX_PAPERS = 5

# Papers accepted an hour, from everyone together. A cold walk costs a few
# requests and at most 51, so 30 an hour stays well inside a 10,000-a-day key
# for ordinary papers; the budget check covers the rest.
PAPERS_PER_HOUR = 30
LIMIT_WINDOW = timedelta(hours=1)

# Stage 2, papers a user supplies (docs/stage2-spec.md). Sized to a server with
# under 1 GB of memory: a request is held in memory whole, and files are read
# one at a time, from every visitor together.
MAX_UPLOAD_FILES = 10
MAX_UPLOAD = 50 * 1024 * 1024
MAX_SUPPLIED = 50
FILES_PER_HOUR = 60

# Each example's report, frozen by scripts/make_sample.py: a job's link expires,
# and the help pages need sample output that does not.
SAMPLE = Path(__file__).with_name("sample.json")
DATASET_SAMPLE = Path(__file__).with_name("sample_dataset.json")
ASSAY_SAMPLE = Path(__file__).with_name("sample_assay.json")
FULLTEXT_SAMPLE = Path(__file__).with_name("sample_fulltext.json")

# Public papers, so trying the tool needs nothing of the visitor's own.
EXAMPLES = [{"label": "ChromBPNet, a deep-learning model of chromatin "
                      "accessibility (2024 preprint)",
             "query": "10.1101/2024.12.25.630221", "names": "ChromBPNet",
             "repo": "https://github.com/kundajelab/chrombpnet",
             "weights": "https://zenodo.org/records/7443683",
             "kind": "model", "endpoint": "sample", "file": SAMPLE},
            {"label": "scPerturb, a harmonized single-cell perturbation "
                      "dataset (2024 paper)",
             "query": "10.1038/s41592-023-02144-y", "names": "scPerturb",
             "repo": "https://github.com/sanderlab/scPerturb",
             "weights": "https://zenodo.org/records/7041849",
             "kind": "dataset", "endpoint": "sample_dataset",
             "file": DATASET_SAMPLE},
            {"label": "CHANGE-seq, an assay that finds CRISPR off-target "
                      "sites (2020 paper)",
             "query": "10.1038/s41587-020-0555-7", "names": "CHANGE-seq",
             "repo": "https://github.com/tsailabSJ/changeseq", "weights": "",
             "kind": "assay", "endpoint": "sample_assay",
             "file": ASSAY_SAMPLE}]

# A report with citing papers added (stage 2). Not among EXAMPLES, whose buttons
# start a check: a visitor would have to hold the papers. Only papers under
# CC BY go in, since their sentences are published with the site.
FULLTEXT_EXAMPLE = {"query": "10.1101/2023.10.01.560349", "names": "SaProt",
                    "repo": "https://github.com/westlake-repl/SaProt",
                    "weights": "https://huggingface.co/westlake-repl/SaProt_650M_AF2",
                    "kind": "full-text", "file": FULLTEXT_SAMPLE}


def budget_ready() -> bool:
    """Whether OpenAlex's reported budget can pay for the costliest job."""
    return openalex.budget_allows(MAX_PAPERS * openalex.MAX_QUERY_REQUESTS)


def run(cache_dir: Path):
    """
    The walk a job runs, returning what its page renders. Each line of the
    query is a paper of one resource, and they make one report: a work citing
    two of them is one row, and overlap is against all of their authors.
    """
    def go(query: str, names: list[str], repo: str | None = None,
           weights: str | None = None) -> dict:
        papers, works, cites = [], {}, {}
        try:
            for q in query.splitlines():
                primary, how = openalex.resolve(q)
                if primary is None:
                    papers.append({"n": len(papers) + 1, "found": False,
                                   "how": how, "query": q})
                    continue
                oa_id = openalex.short_id(primary)
                if any(p.get("id") == oa_id for p in papers):
                    continue                     # two inputs, one work
                citing, total, fetched = openalex.cached_citing(oa_id, cache_dir)
                n = len(papers) + 1
                papers.append({"n": n, "found": True, "how": how, "id": oa_id,
                               "title": primary.get("title"),
                               "year": primary.get("publication_year"),
                               "doi": primary.get("doi"),
                               "authors": openalex.authors(primary),
                               "total": total, "read": len(citing),
                               "fetched": fetched[:10]})
                for w in citing:
                    works[openalex.short_id(w)] = w
                    cites.setdefault(openalex.short_id(w), []).append(n)
        except openalex.FetchError as exc:
            # FetchError's messages name no query, so they are safe to show.
            raise jobs.FailedJob(str(exc)) from None
        found = [p for p in papers if p["found"]]
        if not found:
            return {"found": False,
                    "how": papers[0]["how"] if len(papers) == 1 else None}
        # A version citing another version is not an evaluation of the resource.
        ids = {p["id"] for p in found}
        citing = [w for i, w in works.items() if i not in ids]
        forms, dropped = usable_names(names)
        rows = build_rows([a for p in found for a in p["authors"]], citing, forms)
        # Sharing nobody with the known authors says nothing about the unknown
        # ones, so with any paper's authors missing, no work is independent.
        incomplete = len(found) < len(papers) or not all(p["authors"] for p in found)
        for row in rows:
            row["cites"] = cites[row["id"]]
            if incomplete and row["verdict"] == "independent":
                row["verdict"] = "unknown"
        return {"found": True, "papers": papers, "name_forms": sorted(forms),
                "dropped": dropped, "rows": rows,
                "repo": github.licence(repo) if repo else None,
                "weights": deposits.licence(weights) if weights else None,
                "n_found": len(found), "authors_incomplete": incomplete,
                "n_between": len(ids & set(works))}
    return go


class MemoryRequest(Request):
    """
    Keeps an uploaded file in memory. Werkzeug otherwise spools any request
    over 500 KB to a temporary file, and an upload may be a manuscript under
    embargo that must never touch the disk (docs/stage2-spec.md).
    """
    def _get_file_stream(self, total_content_length, content_type,
                         filename=None, content_length=None):
        return io.BytesIO()


def bold_name(text: str, forms: list[str]) -> Markup:
    """A quote with the resource's name in bold, everything else escaped."""
    out, at = Markup(), 0
    for a, b in sorted(fulltext.name_spans(forms, text)
                       + fulltext.name_spans(forms, text, numbered=True)):
        if a >= at:                              # one name can hold another
            out += escape(text[at:a]) + Markup("<b>") + escape(text[a:b]) + Markup("</b>")
            at = b
    return out + escape(text[at:])


def supplied_view(r: dict) -> dict:
    """The papers a user supplied, read ones ranked by full-text score."""
    rows = {w["id"]: w for w in r["rows"]}
    got = [{**e, "w": rows.get(e.get("row"))} for e in r.get("supplied", [])]
    return {"read": sorted((e for e in got if e["state"] == "read"),
                           key=lambda e: -e["ft_score"]),
            "unread": [e for e in got if e["state"] != "read"],
            "n": len(got)}


def report_context(r: dict) -> dict:
    """What job.html needs to render a found result."""
    return {"r": r, "s": sections(r["rows"]), "supplied": supplied_view(r),
            "verdicts": VERDICTS,
            "counts": overlap_counts(r["rows"]), "gap_rule": GAP_RULE,
            "scoring_rule": SCORING_RULE, "matching_rule": MATCHING_RULE,
            "min_name": MIN_NAME}


def landing_view(ex: dict = EXAMPLES[0]) -> dict:
    """The landing page's excerpt of one example's sample report."""
    r = json.loads(ex["file"].read_text(encoding="utf-8"))
    return {"name": ex["names"], "kind": ex["kind"], "endpoint": ex["endpoint"],
            "total": r["papers"][0]["total"],
            "fetched": r["papers"][0]["fetched"], "verdicts": VERDICTS,
            "counts": overlap_counts(r["rows"])[0],
            "top": sections(r["rows"])["ranked"][:3]}


def create_app(store: jobs.Store) -> Flask:
    app = Flask(__name__)
    app.request_class = MemoryRequest
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    app.add_template_filter(bold_name)
    landings = [landing_view(ex) for ex in EXAMPLES]
    n_sample_papers = len(json.loads(
        FULLTEXT_SAMPLE.read_text(encoding="utf-8"))["supplied"])
    # When each supplied file was taken, from everyone: kept in memory only,
    # since a restart losing it costs at most an hour's limit.
    taken, taken_lock = collections.deque(), threading.Lock()
    # One PDF is read at a time across all requests: each child may use
    # fulltext.CHILD_MEMORY, and the server has under 1 GB.
    reading = threading.Lock()

    @app.context_processor
    def retention():
        return {"retention_days": jobs.RETENTION.days,
                "papers_per_hour": PAPERS_PER_HOUR,
                "max_papers": MAX_PAPERS, "landings": landings,
                "n_sample_papers": n_sample_papers,
                "max_upload_files": MAX_UPLOAD_FILES,
                "max_file_mb": fulltext.MAX_FILE // 2**20,
                "max_upload_mb": MAX_UPLOAD // 2**20,
                "max_pages": fulltext.MAX_PAGES, "max_supplied": MAX_SUPPLIED,
                "max_sentences": fulltext.MAX_SENTENCES,
                "files_per_hour": FILES_PER_HOUR}

    @app.after_request
    def headers(resp):
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; font-src 'self'; "
            "form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'")
        # A job page is someone's query; no shared cache may keep it.
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/")
    def index():
        return render_template("index.html", examples=EXAMPLES,
                               max_query=MAX_QUERY)

    @app.post("/jobs")
    def submit():
        # One paper a line, never a comma: a title can hold a comma.
        lines = list(dict.fromkeys(ln.strip() for ln
                                   in request.form.get("query", "").splitlines()
                                   if ln.strip()))
        names = [n.strip() for n in request.form.get("names", "").split(",")
                 if n.strip()]
        link = request.form.get("repo", "").strip()
        repo = github.parse_repo(link) if link else None
        deposit = request.form.get("weights", "").strip()
        weights = deposits.parse_link(deposit) if deposit else None
        problem = ("Enter a DOI, an arXiv id or a title." if not lines
                   else f"Enter at most {MAX_PAPERS} papers, one a line."
                   if len(lines) > MAX_PAPERS
                   else f"A line is longer than {MAX_QUERY} characters."
                   if any(len(ln) > MAX_QUERY for ln in lines)
                   else "The code repository must be a github.com link, such "
                        "as https://github.com/owner/name."
                   if link and repo is None
                   else "Model weights must be a huggingface.co model link, or "
                        "a Zenodo link or DOI."
                   if deposit and weights is None else None)
        if problem:
            return render_template("index.html", examples=EXAMPLES,
                                   max_query=MAX_QUERY, problem=problem), 400
        now = datetime.now(timezone.utc)
        recent = store.submitted_since(now - LIMIT_WINDOW)
        if len(recent) + len(lines) > PAPERS_PER_HOUR:
            # Enough places are free once this paper turns an hour old.
            wait = recent[len(recent) + len(lines) - PAPERS_PER_HOUR - 1] \
                + LIMIT_WINDOW - now
            minutes = max(1, math.ceil(wait.total_seconds() / 60))
            resp = app.make_response((render_template(
                "index.html", examples=EXAMPLES, max_query=MAX_QUERY,
                problem=(f"WhoChecked takes {PAPERS_PER_HOUR} papers an hour, "
                         f"from everyone together, and this would go over. "
                         f"Try again in {minutes} "
                         f"minute{'s' if minutes != 1 else ''}.")), 429))
            resp.headers["Retry-After"] = str(minutes * 60)
            return resp
        # 303: the browser fetches the job page with GET, so a reload of it
        # does not resubmit.
        return redirect(url_for("job", job_id=store.submit("\n".join(lines), names,
                                                           repo, weights)), 303)

    def job_page(job_id: str, problem: str | None = None, status: int = 200):
        j = store.get(job_id)
        if j is None:
            abort(404)
        ctx = {"job": j, "job_id": job_id, "problem": problem}
        if j["state"] == "queued":
            ctx["ahead"] = store.position(job_id)
            if not budget_ready():
                ctx["resumes"] = openalex.budget_resets.strftime("%H:%M UTC")
        r = j.get("result")
        if r and r["found"]:
            ctx.update(report_context(r))
        return render_template("job.html", **ctx), status

    @app.get("/r/<job_id>")
    def job(job_id):
        return job_page(job_id)

    @app.post("/r/<job_id>/papers")
    def supply(job_id):
        j = store.get(job_id)
        if j is None:
            abort(404)
        r = j.get("result")
        if j["state"] != "done" or not (r and r["found"]):
            return job_page(job_id, "Papers can be added once the report is "
                                    "ready.", 409)
        # A FileStorage is false when the browser sent an empty file field.
        files = [f for f in request.files.getlist("papers") if f]
        have = len(r.get("supplied", []))
        problem = ("Choose at least one PDF or text file." if not files
                   else f"Add at most {MAX_UPLOAD_FILES} files at a time."
                   if len(files) > MAX_UPLOAD_FILES
                   else f"A report holds at most {MAX_SUPPLIED} supplied "
                        f"papers; this one has {have}."
                   if have + len(files) > MAX_SUPPLIED else None)
        if problem:
            return job_page(job_id, problem, 400)
        now = datetime.now(timezone.utc)
        with taken_lock:
            while taken and taken[0] <= now - LIMIT_WINDOW:
                taken.popleft()
            if len(taken) + len(files) > FILES_PER_HOUR:
                wait = taken[len(taken) + len(files) - FILES_PER_HOUR - 1] \
                    + LIMIT_WINDOW - now
                minutes = max(1, math.ceil(wait.total_seconds() / 60))
                return job_page(job_id, (
                    f"WhoChecked reads {FILES_PER_HOUR} supplied papers an "
                    f"hour, from everyone together, and this would go over. "
                    f"Try again in {minutes} minute{'s' if minutes != 1 else ''}."),
                    429)
            taken.extend([now] * len(files))
        found = [p for p in r["papers"] if p["found"]]
        forms = set(r["name_forms"])
        entries = []
        for f in files:
            data = f.stream.read(fulltext.MAX_FILE + 1)
            e = {"added": now.isoformat()}
            if len(data) > fulltext.MAX_FILE:
                e["state"] = "too_large"
            else:
                with reading:
                    x = fulltext.extract(data)
                e["state"] = x["state"]
                if x["state"] == "read":
                    row, how, doi = fulltext.match_row(x["pages"], r["rows"])
                    e.update(row=row and row["id"], match=how, doi_found=doi,
                             pages=len(x["pages"]), truncated=x["truncated"],
                             **fulltext.read(x["pages"], found, forms))
            del data
            entries.append(e)
        store.add_papers(job_id, entries)
        return redirect(url_for("job", job_id=job_id) + "#supplied", 303)

    @app.errorhandler(413)
    def too_large(_):
        job_id = (request.view_args or {}).get("job_id")
        if job_id and store.get(job_id):
            return job_page(job_id, f"One upload can be at most "
                                    f"{MAX_UPLOAD // 2**20} MB in all.", 413)
        return "Request too large.", 413

    def frozen(ex: dict):
        r = json.loads(ex["file"].read_text(encoding="utf-8"))
        return render_template("job.html", job={"state": "done", "result": r},
                               sample=ex["kind"], **report_context(r))

    @app.get("/sample")
    def sample():
        return frozen(EXAMPLES[0])

    @app.get("/sample/dataset")
    def sample_dataset():
        return frozen(EXAMPLES[1])

    @app.get("/sample/assay")
    def sample_assay():
        return frozen(EXAMPLES[2])

    @app.get("/sample/full-text")
    def sample_fulltext():
        return frozen(FULLTEXT_EXAMPLE)

    @app.get("/help")
    def help_page():
        return render_template("help.html", gap_rule=GAP_RULE, scoring_rule=SCORING_RULE,
                               matching_rule=MATCHING_RULE)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("404.html"), 404

    return app


def main() -> int:
    ap = argparse.ArgumentParser(prog="whochecked.web")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--jobs", type=Path, default=Path("jobs"))
    ap.add_argument("--cache-dir", type=Path, default=Path("cache"))
    args = ap.parse_args()
    if not openalex.OPENALEX_KEY:
        print("no OPENALEX_API_KEY -- running on the keyless budget")

    store = jobs.Store(args.jobs, cache_dir=args.cache_dir)
    stop = threading.Event()
    threading.Thread(target=jobs.work, args=(store, run(args.cache_dir), stop),
                     kwargs={"ready": budget_ready},
                     daemon=True).start()
    from waitress import serve
    # Waitress, like Werkzeug, spools a large request body to a temporary file;
    # these keep an upload in memory, where it is dropped once read.
    serve(create_app(store), host=args.host, port=args.port,
          inbuf_overflow=MAX_UPLOAD + 2**20,
          max_request_body_size=MAX_UPLOAD + 2**20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
