"""
tests/test_web.py
-----------------
The server's pages, offline: OpenAlex is never called, and every query is
invented.

    python -m unittest discover tests
"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from whochecked import deposits, fulltext, github, jobs, openalex, web

QUERY = "10.0000/example.private"
FETCHED = "2026-01-02T03:04:05+00:00"
REPO = "some-owner/a-repo"
LINK = f"https://github.com/{REPO}"
MODEL = "huggingface.co/some-owner/a-model"


def work(n, title, names, abstract=None):
    return {"id": f"https://openalex.org/W{n}", "doi": None, "title": title,
            "publication_year": 2024, "type": "article",
            "authorships": [{"author": {"display_name": a}} for a in names],
            "abstract_inverted_index": ({w: [i] for i, w in enumerate(abstract.split())}
                                        if abstract else None)}


PRIMARY = work(1, "A widget model", ["Ana Lund", "Kofi Osei"])
CITING = [work(2, "Benchmarking widget models", ["Tom Xu"], "we compare tools"),
          work(3, "<script>alert(1)</script> fails", ["A. Lund", "Mia Brandt"]),
          work(4, "Rivers", ["Kwame Osei"], "about rivers")]


class Web(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = jobs.Store(Path(self.tmp.name))
        self.client = web.create_app(self.store).test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def submit(self, query=QUERY, names="", repo="", weights=""):
        return self.client.post("/jobs", data={"query": query, "names": names,
                                               "repo": repo, "weights": weights})

    def finish(self, primary=PRIMARY, citing=CITING, licence=None, deposit=None):
        job_id = self.store.next_queued()
        with mock.patch.object(openalex, "resolve", return_value=(primary, "doi")), \
             mock.patch.object(openalex, "cached_citing",
                               return_value=(citing, 3, FETCHED)), \
             mock.patch.object(github, "licence", return_value=licence), \
             mock.patch.object(deposits, "licence", return_value=deposit):
            job = self.store.get(job_id)
            self.store.finish(job_id, result=web.run(Path(self.tmp.name))(
                job["query"], job["names"], job["repo"], job["weights"]))
        return job_id

    def test_query_is_in_no_url(self):
        r = self.submit()
        self.assertEqual(r.status_code, 303)
        self.assertRegex(r.headers["Location"], r"^/r/[A-Za-z0-9_-]{22}$")
        self.assertNotIn("example", r.headers["Location"])

    def test_headers_on_every_page(self):
        for r in (self.client.get("/"), self.client.get("/help"), self.submit(),
                  self.client.get("/r/" + "a" * 22)):
            self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            self.assertNotIn("Set-Cookie", r.headers)

    def test_landing_shows_licence_and_example(self):
        text = self.client.get("/").get_data(as_text=True)
        self.assertIn("MIT licence", text)
        self.assertIn(web.EXAMPLES[0]["query"], text)

    def test_empty_and_long_queries_are_refused(self):
        self.assertEqual(self.submit("  ").status_code, 400)
        self.assertEqual(self.submit("x" * (web.MAX_QUERY + 1)).status_code, 400)
        self.assertEqual(list(Path(self.tmp.name).glob("*.json")), [])

    def test_pending_page_refreshes_and_survives_a_reload(self):
        loc = self.submit().headers["Location"]
        for _ in range(2):
            text = self.client.get(loc).get_data(as_text=True)
            self.assertIn("Queued", text)
            self.assertIn('http-equiv="refresh"', text)

    def test_report(self):
        loc = self.submit(names="Widgetron").headers["Location"]
        self.finish()
        r = self.client.get(loc)
        text = r.get_data(as_text=True)
        self.assertNotIn('http-equiv="refresh"', text)
        self.assertIn("A widget model", text)
        self.assertIn("Benchmarking widget models", text)
        self.assertIn("A. Lund", text)
        self.assertIn("(weak: initial only)", text)
        self.assertIn("cannot appear below", text)
        self.assertIn("citing works in OpenAlex on\n  2026-01-02", text)

    def test_titles_are_escaped(self):
        loc = self.submit().headers["Location"]
        self.finish()
        text = self.client.get(loc).get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", text)
        self.assertIn("&lt;script&gt;", text)

    def test_not_found_is_unknown_not_absent(self):
        loc = self.submit().headers["Location"]
        job_id = self.store.next_queued()
        with mock.patch.object(openalex, "resolve", return_value=(None, "doi")):
            self.store.finish(job_id, result=web.run(Path(self.tmp.name))(QUERY, []))
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("does not have every paper", text)

    def test_a_failed_fetch_shows_its_message(self):
        loc = self.submit().headers["Location"]
        job_id = self.store.next_queued()
        with mock.patch.object(openalex, "resolve",
                               side_effect=openalex.FetchError("no answer")):
            with self.assertRaises(jobs.FailedJob):
                web.run(Path(self.tmp.name))(QUERY, [])
        self.store.finish(job_id, error="no answer")
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("no answer", text)
        self.assertIn("Try again", text)

    def test_submissions_past_the_hourly_limit_are_refused(self):
        for _ in range(web.PAPERS_PER_HOUR):
            self.assertEqual(self.submit().status_code, 303)
        r = self.submit()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.headers["Retry-After"], "3600")
        self.assertIn("Try again in 60 minutes", r.get_data(as_text=True))
        self.assertEqual(len(list(Path(self.tmp.name).glob("*.json"))),
                         web.PAPERS_PER_HOUR)

    def test_each_paper_counts_against_the_limit(self):
        three = "10.0000/a\n10.0000/b\n10.0000/c"
        for _ in range(web.PAPERS_PER_HOUR // 3):
            self.assertEqual(self.submit(three).status_code, 303)
        self.assertEqual(self.submit().status_code, 429)

    def test_several_papers_are_bounded(self):
        many = "\n".join(f"10.0000/{i}" for i in range(web.MAX_PAPERS + 1))
        self.assertEqual(self.submit(many).status_code, 400)
        long = "x" * (web.MAX_QUERY + 1)
        self.assertEqual(self.submit(f"10.0000/a\n{long}").status_code, 400)

    def test_blank_and_repeated_lines_are_dropped(self):
        loc = self.submit("10.0000/a\r\n\r\n10.0000/a\r\n10.0000/b\r\n").headers["Location"]
        self.assertEqual(self.store.get(loc.rsplit("/", 1)[-1])["query"],
                         "10.0000/a\n10.0000/b")

    def merged(self, papers):
        """A report for the papers, given as {query: (work or None, citing)}."""
        def resolve(q):
            return papers[q][0], "doi"

        def citing(oa_id, _):
            return next(c for w, c in papers.values()
                        if w and openalex.short_id(w) == oa_id), 3, FETCHED
        with mock.patch.object(openalex, "resolve", side_effect=resolve), \
             mock.patch.object(openalex, "cached_citing", side_effect=citing):
            return web.run(Path(self.tmp.name))("\n".join(papers), [])

    def test_several_papers_make_one_report(self):
        both = work(5, "Cites both", ["Tom Xu"])
        journal = work(6, "A widget model, published", ["Ana Lund", "Rae Quinn"])
        r = self.merged({"a": (PRIMARY, [both, journal]), "b": (journal, [both])})
        self.assertEqual([x["id"] for x in r["rows"]], ["W5"])
        self.assertEqual(r["rows"][0]["cites"], [1, 2])
        self.assertEqual(r["n_between"], 1)

    def test_overlap_is_against_every_paper(self):
        coauthor = work(5, "By the second paper's author", ["Rae Quinn"])
        journal = work(6, "A widget model, published", ["Rae Quinn"])
        r = self.merged({"a": (PRIMARY, [coauthor]), "b": (journal, [])})
        self.assertEqual(r["rows"][0]["verdict"], "same-group")

    def test_a_missing_paper_leaves_independence_unknown(self):
        outside = work(5, "Outside", ["Tom Xu"])
        sharer = work(7, "Sharer", ["Ana Lund"])
        r = self.merged({"a": (PRIMARY, [outside, sharer]), "b": (None, None)})
        self.assertEqual([x["verdict"] for x in r["rows"]], ["unknown", "same-group"])
        self.assertTrue(r["authors_incomplete"])
        self.assertEqual(len(r["papers"]), 2)

    def test_a_paper_with_no_authors_leaves_independence_unknown(self):
        noauthors = work(6, "No list", [])
        r = self.merged({"a": (PRIMARY, [work(5, "Outside", ["Tom Xu"])]),
                         "b": (noauthors, [])})
        self.assertEqual(r["rows"][0]["verdict"], "unknown")

    def test_a_merged_report_renders(self):
        job_id = self.submit("a\nb").headers["Location"].rsplit("/", 1)[-1]
        self.store.next_queued()
        both = work(5, "Cites both", ["Tom Xu"])
        self.store.finish(job_id, result=self.merged(
            {"a": (PRIMARY, [both]), "b": (None, None)}))
        text = self.client.get(f"/r/{job_id}").get_data(as_text=True)
        self.assertIn("2 papers of one resource", text)
        self.assertIn("cites paper 1", text)
        self.assertIn("citing works in OpenAlex on 2026-01-02", text)
        self.assertIn("no work can\n  be called independent", text)

    def test_nothing_found_among_several_is_still_unknown(self):
        r = self.merged({"a": (None, None), "b": (None, None)})
        self.assertEqual((r["found"], r["how"]), (False, None))

    def test_the_limit_is_announced(self):
        self.assertIn(f"at most {web.PAPERS_PER_HOUR} papers",
                      self.client.get("/").get_data(as_text=True))
        self.assertIn('id="limits"', self.client.get("/help").get_data(as_text=True))

    def test_a_queued_job_says_when_a_spent_budget_resets(self):
        loc = self.submit().headers["Location"]
        resets = openalex.datetime(2026, 1, 1, 0, 0, tzinfo=openalex.timezone.utc)
        with mock.patch.object(openalex, "budget_allows", return_value=False),              mock.patch.object(openalex, "budget_resets", resets):
            text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("no check starts until it resets, at about 00:00 UTC", text)
        self.assertNotIn("until it resets", self.client.get(loc).get_data(as_text=True))

    def reuse(self, **answer):
        """The report's text when GitHub gives this answer about REPO."""
        loc = self.submit(repo=LINK).headers["Location"]
        self.finish(licence={"repo": REPO, "url": LINK, "checked": "2026-01-03",
                             **answer})
        return self.client.get(loc).get_data(as_text=True)

    def test_a_repository_is_in_no_url(self):
        r = self.submit(repo=LINK)
        self.assertEqual(r.status_code, 303)
        self.assertNotIn("some-owner", r.headers["Location"])
        self.assertEqual(self.store.get(r.headers["Location"].rsplit("/", 1)[-1])["repo"],
                         REPO)

    def test_a_link_to_another_host_is_refused(self):
        r = self.submit(repo="https://gitlab.com/some-owner/a-repo")
        self.assertEqual(r.status_code, 400)
        self.assertIn("must be a github.com link", r.get_data(as_text=True))
        self.assertEqual(list(Path(self.tmp.name).glob("*.json")), [])

    def test_no_repository_is_not_checked(self):
        loc = self.submit().headers["Location"]
        with mock.patch.object(github.requests, "get") as g:
            self.finish()
        self.assertEqual(g.call_count, 0)
        self.assertIn("Not checked: no repository was given.",
                      self.client.get(loc).get_data(as_text=True))

    def test_a_named_licence_is_reported_with_its_date_and_limits(self):
        text = self.reuse(state="licence", spdx="MIT", name="MIT License")
        self.assertIn("MIT License (MIT)", text)
        self.assertIn("on 2026-01-03", text)
        self.assertIn(f'href="{LINK}" rel="noreferrer"', text)
        self.assertIn("weights or data may carry other terms", text)

    def test_an_unidentified_licence_says_to_read_it(self):
        self.assertIn("cannot identify", self.reuse(state="unidentified"))

    def test_every_gap_in_licence_is_unknown(self):
        for state in ("none", "not_found", "no_answer"):
            with self.subTest(state):
                self.assertIn("The terms are", self.reuse(state=state))
                self.assertIn("unknown", self.reuse(state=state))

    def test_github_failing_does_not_fail_the_report(self):
        with mock.patch.object(openalex, "resolve", return_value=(PRIMARY, "doi")), \
             mock.patch.object(openalex, "cached_citing",
                               return_value=(CITING, 3, FETCHED)), \
             mock.patch.object(github.requests, "get",
                               side_effect=github.requests.ConnectionError("x")):
            r = web.run(Path(self.tmp.name))(QUERY, [], REPO)
        self.assertEqual(r["repo"]["state"], "no_answer")
        self.assertEqual(len(r["rows"]), 3)

    def test_github_is_not_asked_when_no_paper_is_found(self):
        with mock.patch.object(openalex, "resolve", return_value=(None, "doi")), \
             mock.patch.object(github.requests, "get") as g:
            web.run(Path(self.tmp.name))(QUERY, [], REPO)
        self.assertEqual(g.call_count, 0)

    def test_trying_again_keeps_the_repository(self):
        loc = self.submit(repo=LINK).headers["Location"]
        self.store.finish(loc.rsplit("/", 1)[-1], error="no answer")
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn(f'name="repo" value="github.com/{REPO}"', text)

    def declared(self, **answer):
        """The report's text when the deposit gives this answer about MODEL."""
        loc = self.submit(weights=MODEL).headers["Location"]
        self.finish(deposit={"host": "Hugging Face", "ref": "some-owner/a-model",
                             "source": "Hugging Face model card",
                             "url": f"https://{MODEL}", "checked": "2026-01-03",
                             **answer})
        return self.client.get(loc).get_data(as_text=True)

    def test_a_weights_link_is_in_no_url(self):
        r = self.submit(weights="https://" + MODEL)
        self.assertEqual(r.status_code, 303)
        self.assertNotIn("some-owner", r.headers["Location"])
        self.assertEqual(self.store.get(r.headers["Location"].rsplit("/", 1)[-1])["weights"],
                         MODEL)

    def test_a_weights_link_to_another_host_is_refused(self):
        r = self.submit(weights="https://huggingface.co/datasets/some-owner/a-set")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Model weights must be", r.get_data(as_text=True))
        self.assertEqual(list(Path(self.tmp.name).glob("*.json")), [])

    def test_no_weights_are_not_checked(self):
        loc = self.submit().headers["Location"]
        with mock.patch.object(deposits.requests, "get") as g:
            self.finish()
        self.assertEqual(g.call_count, 0)
        self.assertIn("Not checked: no model or record was given.",
                      self.client.get(loc).get_data(as_text=True))

    def test_a_declared_licence_says_declared_and_who_declared_it(self):
        text = self.declared(state="declared", licence="apache-2.0")
        self.assertIn("Hugging Face model card declares <strong>apache-2.0", text)
        self.assertIn("on 2026-01-03", text)
        self.assertIn("Nobody\n  checked it against the files", text)

    def test_a_custom_licence_says_to_read_it(self):
        text = self.declared(state="custom", licence="a-community-licence")
        self.assertIn("a-community-licence", text)
        self.assertIn("to see the terms", text)

    def test_every_gap_in_a_declared_licence_is_unknown(self):
        for state in ("none", "not_found", "no_answer"):
            with self.subTest(state):
                self.assertIn("unknown", self.declared(state=state))

    def test_gated_and_embargoed_access_are_shown(self):
        self.assertIn("that the uploader reviews",
                      self.declared(state="declared", licence="mit", gated="manual"))
        self.assertIn("embargoed until\n  2027-04-01",
                      self.declared(state="none", access="embargoed",
                                    embargo="2027-04-01"))

    def test_a_deposit_failing_does_not_fail_the_report(self):
        with mock.patch.object(openalex, "resolve", return_value=(PRIMARY, "doi")), \
             mock.patch.object(openalex, "cached_citing",
                               return_value=(CITING, 3, FETCHED)), \
             mock.patch.object(deposits.requests, "get",
                               side_effect=deposits.requests.ConnectionError("x")):
            r = web.run(Path(self.tmp.name))(QUERY, [], None, MODEL)
        self.assertEqual(r["weights"]["state"], "no_answer")
        self.assertEqual(len(r["rows"]), 3)

    def test_trying_again_keeps_the_weights(self):
        loc = self.submit(weights=MODEL).headers["Location"]
        self.store.finish(loc.rsplit("/", 1)[-1], error="no answer")
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn(f'name="weights" value="{MODEL}"', text)

    def test_the_sample_report_renders_and_says_it_is_frozen(self):
        r = self.client.get("/sample")
        text = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")
        self.assertNotIn('http-equiv="refresh"', text)
        self.assertIn("Sample report.", text)
        self.assertIn("A check of the same paper today can differ", text)
        self.assertIn("Reuse terms", text)

    def test_the_sample_shows_code_and_weights(self):
        sample = json.loads(web.SAMPLE.read_text(encoding="utf-8"))
        self.assertTrue(sample["found"])
        self.assertTrue(sample["repo"]["state"])
        self.assertTrue(sample["weights"]["state"])

    def test_the_dataset_sample_says_using_is_not_checking(self):
        r = self.client.get("/sample/dataset")
        text = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Sample report.", text)
        self.assertIn("scPerturb", text)
        self.assertIn("both can score high. Open the paper to see which it did", text)
        self.assertNotIn("Reading a dataset", self.client.get("/sample").get_data(as_text=True))

    def test_the_assay_sample_says_using_is_not_testing(self):
        r = self.client.get("/sample/assay")
        text = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Sample report.", text)
        self.assertIn("CHANGE-seq", text)
        self.assertIn("Reading an assay's report", text)
        self.assertNotIn("Reading a dataset", text)

    def test_help_and_landing_link_to_every_sample(self):
        for page in ("/", "/help"):
            text = self.client.get(page).get_data(as_text=True)
            self.assertIn('href="/sample"', text)
            self.assertIn('href="/sample/dataset"', text)
            self.assertIn('href="/sample/assay"', text)
            self.assertIn('href="/sample/full-text"', text)

    def test_the_landing_page_shows_an_excerpt_of_the_sample(self):
        view = web.landing_view()
        text = self.client.get("/").get_data(as_text=True)
        self.assertIn("sample report, " + view["fetched"], text)
        self.assertIn("whether or not they\n    evaluate it", text)

    def test_fonts_are_served_from_here_and_nowhere_else(self):
        r = self.client.get("/static/fonts/host-grotesk-400.woff2")
        self.assertEqual(r.status_code, 200)
        r.close()
        self.assertIn("font-src 'self'", self.client.get("/").headers["Content-Security-Policy"])
        css = self.client.get("/static/style.css")
        self.assertNotIn("http", css.get_data(as_text=True))
        css.close()

    def test_only_the_sample_page_calls_itself_a_sample(self):
        loc = self.submit().headers["Location"]
        self.finish()
        self.assertNotIn("Sample report.", self.client.get(loc).get_data(as_text=True))

    def test_unknown_and_malformed_ids_are_404(self):
        for path in ("/r/" + "a" * 22, "/r/..%2F..%2Fetc", "/r/x"):
            self.assertEqual(self.client.get(path).status_code, 404)


# Stage 2: papers a user supplies. Invented throughout.
PAPER = dict(work(1, "Widgetron for fast and sensitive widget profiling",
                  ["Ana Lund", "Kofi Osei"]), doi="https://doi.org/10.0000/widget.1")
CITED_BY = [dict(work(2, "Benchmarking widget profiling methods across labs",
                      ["Tom Xu"], "we compare tools"),
                 doi="https://doi.org/10.0000/bench.2")]
FULL_TEXT = """Benchmarking widget profiling methods across labs
https://doi.org/10.0000/bench.2
Introduction
Several assays exist [1, 2].
Results
We compared Widgetron with older assays and found it fails on low input [3].
References
1. Doe, J. A first paper. (2001).
2. Roe, R. A second paper. (2002).
3. Lund, A. & Osei, K. Widgetron for fast and sensitive widget profiling. (2019).
4. Moe, M. A fourth paper. (2004).
5. Zoe, Z. A fifth paper. (2005).
"""


class Supplied(unittest.TestCase):
    # Web's fixtures, without running Web's tests a second time.
    setUp, tearDown, submit, finish = Web.setUp, Web.tearDown, Web.submit, Web.finish

    def ready(self, names="Widgetron"):
        loc = self.submit(names=names).headers["Location"]
        self.finish(primary=PAPER, citing=CITED_BY)
        return loc

    def supply(self, loc, *files):
        return self.client.post(loc + "/papers", content_type="multipart/form-data",
                                data={"papers": [(io.BytesIO(b), n) for b, n in files]})

    def test_a_supplied_paper_shows_where_it_cites_the_resource(self):
        loc = self.ready()
        r = self.supply(loc, (FULL_TEXT.encode(), "x.txt"))
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["Location"], loc + "#supplied")
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("Read in full: 1", text)
        self.assertIn("as number 3", text)
        self.assertIn("We compared <b>Widgetron</b> with older assays and found "
                      "it fails on low input [3]", text)
        self.assertIn("cites it by number,\n    names it", text)
        self.assertIn("last heading seen: Results", text)
        self.assertIn("after the reference list begins", text)
        self.assertIn("Some may repeat what the developers\nclaimed", text)
        self.assertIn("anyone with this report's link can see it", text)

    def test_a_quote_and_a_name_are_escaped(self):
        self.assertEqual(web.bold_name("<i>A&B</i> ran A&B2", ["A&B"]),
                         "&lt;i&gt;<b>A&amp;B</b>&lt;/i&gt; ran <b>A&amp;B2</b>")

    def test_the_rest_past_the_limit_are_given_by_page(self):
        loc = self.ready()
        with mock.patch.object(fulltext, "MAX_SENTENCES", 1):
            self.supply(loc, (FULL_TEXT.replace(
                "Results\n", "Results\nWidgetron ran.\n").encode(), "x.txt"))
        text = " ".join(self.client.get(loc).get_data(as_text=True).split())
        self.assertIn("The first 1 are listed; the other 1 are on page 1.", text)

    def test_a_name_not_found_or_not_given_is_said(self):
        for names, said in (("Gadgetron", "It could be in a figure, or lost in"),
                            ("", "No resource name was given to look")):
            loc = self.ready(names=names)
            self.supply(loc, (FULL_TEXT.encode(), "x.txt"))
            self.assertIn(said, self.client.get(loc).get_data(as_text=True))

    def test_a_paper_read_before_the_full_list_still_shows(self):
        loc = self.ready()
        self.store.add_papers(loc.rsplit("/", 1)[-1], [{
            "state": "read", "row": None, "match": None, "doi_found": None,
            "pages": 3, "truncated": False, "reference": {"found": False,
            "list_found": True}, "n_cited": 0, "n_named": 14, "scored_on": "names",
            "ft_score": 0.5, "ft_terms": ["compare"], "sentences": [
                {"page": 2, "section": None, "text": "Widgetron ran.", "how": "name"}]}])
        text = " ".join(self.client.get(loc).get_data(as_text=True).split())
        self.assertIn("The first 1 are shown, citations first.", text)
        self.assertIn("<b>Widgetron</b> ran.", text)

    def test_an_upload_never_touches_the_disk_and_its_name_is_not_kept(self):
        loc = self.ready()
        big = FULL_TEXT.encode() + b" " * (600 * 1024)   # over Werkzeug's 500 KB
        def no_disk(*a, **k):
            raise AssertionError("an upload was spooled to disk")
        with mock.patch("tempfile.SpooledTemporaryFile", no_disk), \
             mock.patch("tempfile.TemporaryFile", no_disk), \
             mock.patch("tempfile.NamedTemporaryFile", no_disk):
            self.assertEqual(self.supply(loc, (big, "secret-draft.txt")).status_code, 303)
        on_disk = "".join(f.read_text(encoding="utf-8")
                          for f in Path(self.tmp.name).rglob("*") if f.is_file())
        self.assertNotIn("secret-draft", on_disk)
        self.assertEqual(sorted(f.suffix for f in Path(self.tmp.name).iterdir()),
                         [".json"])

    def test_a_paper_outside_the_citing_set_is_read_with_overlap_unknown(self):
        loc = self.ready()
        other = FULL_TEXT.replace("10.0000/bench.2", "10.0000/elsewhere.7") \
                         .replace("Benchmarking widget", "Profiling widget")
        self.supply(loc, (other.encode(), "x.txt"))
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("A supplied paper OpenAlex does not record as citing", text)
        self.assertIn("10.0000/elsewhere.7, which is not among", text)
        self.assertIn('author overlap <span class="verdict unknown">unknown', text)

    def test_a_paper_with_no_text_is_unknown_not_absent(self):
        loc = self.ready()
        self.supply(loc, (b"   ", "x.txt"))
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("Not read: 1", text)
        self.assertIn("Whether it cites the resource is unknown", text)

    def test_a_reference_not_found_is_unknown(self):
        loc = self.ready(names="")
        self.supply(loc, (b"Benchmarking widget profiling methods across labs\n"
                          b"Nothing cites anything here.\nReferences\n1. Doe. (2001).", "x.txt"))
        text = self.client.get(loc).get_data(as_text=True)
        self.assertIn("Whether it is there is unknown", text)

    def test_a_second_reading_of_a_row_replaces_the_first(self):
        loc = self.ready()
        self.supply(loc, (FULL_TEXT.encode(), "a.txt"))
        self.supply(loc, (FULL_TEXT.encode(), "b.txt"))
        job = self.store.get(loc.rsplit("/", 1)[-1])
        self.assertEqual(len(job["result"]["supplied"]), 1)

    def test_limits(self):
        loc = self.ready()
        many = [(b"x", f"{i}.txt") for i in range(web.MAX_UPLOAD_FILES + 1)]
        self.assertEqual(self.supply(loc, *many).status_code, 400)
        self.assertEqual(self.client.post(loc + "/papers").status_code, 400)
        with mock.patch.object(fulltext, "MAX_FILE", 10):
            self.supply(loc, (b"x" * 11, "x.txt"))
        self.assertIn("A\n  file over", self.client.get(loc).get_data(as_text=True))

    def test_the_hourly_limit_is_shared(self):
        with mock.patch.object(web, "FILES_PER_HOUR", 2):
            self.client = web.create_app(self.store).test_client()
            loc = self.ready()
            self.supply(loc, (b"one", "a.txt"), (b"two", "b.txt"))
            r = self.supply(loc, (b"three", "c.txt"))
        self.assertEqual(r.status_code, 429)
        self.assertIn("2 supplied papers an hour", r.get_data(as_text=True))

    def test_the_upload_box_is_above_the_ranked_list(self):
        loc = self.submit().headers["Location"]
        self.assertIn("When the report opens, you can add PDFs",
                      self.client.get(loc).get_data(as_text=True))
        self.finish()
        text = self.client.get(loc).get_data(as_text=True)
        self.assertLess(text.index('href="#add"'), text.index('type="file"'))
        self.assertLess(text.index('type="file"'), text.index('id="ranked"'))

    def test_papers_wait_for_the_report(self):
        loc = self.submit().headers["Location"]
        self.assertEqual(self.supply(loc, (b"x", "x.txt")).status_code, 409)
        self.assertEqual(self.supply("/r/" + "a" * 22, (b"x", "x.txt")).status_code, 404)

    def test_the_sample_takes_no_papers(self):
        for page in ("/sample", "/sample/dataset", "/sample/assay"):
            self.assertNotIn('id="supplied"', self.client.get(page).get_data(as_text=True))

    def test_the_full_text_sample_quotes_its_papers_and_takes_no_more(self):
        text = self.client.get("/sample/full-text").get_data(as_text=True)
        supplied = json.loads(
            web.FULLTEXT_SAMPLE.read_text(encoding="utf-8"))["supplied"]
        self.assertTrue(supplied)
        self.assertIn("Sample report.", text)
        self.assertIn(f"Read in full: {len(supplied)}", text)
        self.assertIn("CC BY 4.0", text)
        self.assertIn("<b>SaProt</b>", text)
        self.assertNotIn('type="file"', text)

    def test_help_explains_supplied_papers(self):
        text = self.client.get("/help").get_data(as_text=True)
        self.assertIn("Papers you supply", text)
        self.assertIn("never written to\n  disk", text)


if __name__ == "__main__":
    unittest.main()
