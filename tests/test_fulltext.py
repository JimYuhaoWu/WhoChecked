"""
tests/test_fulltext.py
----------------------
Reading a supplied paper, offline. Every paper, author and DOI is invented.

    python -m unittest discover tests
"""

import unittest

from whochecked import fulltext

PRIMARY = [{"n": 1, "doi": "https://doi.org/10.0000/widget.1",
            "title": "Widgetron for fast and sensitive widget profiling",
            "year": 2019, "authors": ["Ana Lund", "Kofi Osei"]}]
ROWS = [{"id": "W2", "doi": "https://doi.org/10.0000/bench.2",
         "title": "Benchmarking widget profiling methods across ten labs"},
        {"id": "W3", "doi": None,
         "title": "A systematic comparison of widget assays in tissue"}]

NUMBERED = """Benchmarking widget profiling methods across ten labs
https://doi.org/10.0000/bench.2
Introduction
Widgets matter. Several assays exist [1, 2]. Widgetron was introduced
recently [3-5]. We followed the kit manual.
Results
We compared Widgetron with two older assays and found it fails on low
input [4]. Other work used chromosome 4 data.
References
1. Doe, J. A first paper. J. Wid. 1, 1 (2001).
2. Roe, R. A second paper. J. Wid. 2, 2 (2002).
3. Poe, P. A third paper. J. Wid. 3, 3 (2003).
4. Lund, A. & Osei, K. Widgetron for fast and sensitive wid-
get profiling. Nat. Wid. 9, 1 (2019).
5. Moe, M. A fifth paper. J. Wid. 5, 5 (2005).
"""

SUPERSCRIPT = """A study
Introduction
Widgetron was reported to be sensitive4. Libraries were made for 4 min.
Results
We measured background as described4,6.
References
1. Doe, J. A first paper. (2001).
2. Roe, R. A second paper. (2002).
3. Poe, P. A third paper. (2003).
4. Lund, A. et al. Widget ron for fast and sen sitive widget proﬁling (2019).
5. Moe, M. A fifth paper. (2005).
6. Zoe, Z. A sixth paper. (2006).
"""

AUTHOR_YEAR = """A study
Methods
Profiles were made with Widgetron (Lund et al., 2019) as described.
References
Doe J. 2001. A first paper.
Lund A, Osei K. 2019. Widgetron for fast and sensitive widget profiling.
"""


def tiny_pdf(lines):
    """A one-page PDF holding `lines` as text, built by hand."""
    body = " T* ".join(f"({ln}) Tj" for ln in lines)
    stream = f"BT /F1 12 Tf 14 TL 72 720 Td {body} ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, xref)
    return out


class Extract(unittest.TestCase):

    def test_plain_text_is_one_page(self):
        self.assertEqual(fulltext.extract(b"hello there"),
                         {"state": "read", "pages": ["hello there"], "truncated": False})

    def test_empty_text_is_unreadable(self):
        self.assertEqual(fulltext.extract(b"  \n"), {"state": "unreadable"})

    def test_a_pdf_is_read_in_a_child_process(self):
        got = fulltext.extract(tiny_pdf(["Widgetron line one", "line two"]))
        self.assertEqual(got["state"], "read")
        self.assertIn("Widgetron line one", got["pages"][0])

    def test_a_broken_pdf_fails_without_raising(self):
        self.assertEqual(fulltext.extract(b"%PDF-1.4 nonsense"), {"state": "failed"})


class Match(unittest.TestCase):

    def test_by_doi_on_the_first_page(self):
        row, how, doi = fulltext.match_row([NUMBERED], ROWS)
        self.assertEqual((row["id"], how, doi), ("W2", "doi", "10.0000/bench.2"))

    def test_by_title_is_marked_a_guess(self):
        row, how, _ = fulltext.match_row(
            ["A Systematic Comparison of Widget Assays in Tissue\nby someone"], ROWS)
        self.assertEqual((row["id"], how), ("W3", "title"))

    def test_no_match_keeps_the_doi_it_found(self):
        self.assertEqual(fulltext.match_row(["doi: 10.0000/other.9."], ROWS),
                         (None, None, "10.0000/other.9"))


class Read(unittest.TestCase):

    def test_numbers_and_ranges(self):
        self.assertEqual(fulltext._numbers("3-5, 9"), {3, 4, 5, 9})
        self.assertEqual(fulltext._numbers("1, 2"), {1, 2})

    def test_bracketed_citations_by_number(self):
        ev = fulltext.read([NUMBERED], PRIMARY, set())
        self.assertEqual(ev["reference"]["number"], 4)
        texts = [s["text"] for s in ev["sentences"]]
        self.assertEqual(ev["n_cited"], 2)
        self.assertTrue(any("[3-5]" in t for t in texts))
        self.assertTrue(any("fails on low input" in t for t in texts))
        # "chromosome 4" is not a citation in a paper that cites in brackets.
        self.assertFalse(any("chromosome" in t for t in texts))
        self.assertEqual(ev["scored_on"], "citations")
        self.assertIn("fails", ev["ft_terms"])

    def test_sections_and_pages_are_kept(self):
        ev = fulltext.read([NUMBERED], PRIMARY, set())
        self.assertEqual({(s["page"], s["section"]) for s in ev["sentences"]},
                         {(1, "Introduction"), (1, "Results")})

    def test_names_and_citations_are_listed_in_page_order(self):
        ev = fulltext.read([NUMBERED], PRIMARY, {"Widgetron", "kit"})
        self.assertEqual([(s["how"], s["named"]) for s in ev["sentences"]],
                         [("number", True), ("name", True), ("number", True)])
        self.assertEqual((ev["n_cited"], ev["n_named"]), (2, 1))

    def test_a_table_of_ranges_is_not_a_citation(self):
        refs = "".join(f"{n}. Doe, J. Paper {n}. (2001).\n" for n in range(1, 30))
        paper = ("Results\nWe compared ESM,2 Widgetron,30 and others.\n"
                 "Linker region [21-35] 0.627 core region [305-358] 0.417.\n"
                 "References\n" + refs
                 + "30. Lund, A. Widgetron for fast and sensitive widget profiling.\n")
        ev = fulltext.read([paper], PRIMARY, set())
        self.assertEqual(ev["reference"]["number"], 30)
        self.assertEqual([(s["how"], "Widgetron,30" in s["text"])
                          for s in ev["sentences"]], [("bare number", True)])

    def test_a_bracketed_paper_keeps_citations_beside_an_interval(self):
        paper = NUMBERED.replace("low\ninput [4]", "low\ninput [4] over [0, 100]") \
                        .replace("Other work", "More [5]. Other work")
        ev = fulltext.read([paper], PRIMARY, set())
        self.assertEqual([s["how"] for s in ev["sentences"]], ["number", "number"])

    def test_superscripts_are_bare_numbers_shown_as_guesses(self):
        ev = fulltext.read([SUPERSCRIPT], PRIMARY, set())
        self.assertEqual(ev["reference"]["number"], 4)
        hows = {s["text"]: s["how"] for s in ev["sentences"]}
        self.assertEqual(set(hows.values()), {"bare number"})
        self.assertTrue(any("sensitive4" in t for t in hows))
        self.assertTrue(any("described4,6" in t for t in hows))
        self.assertFalse(any("4 min" in t for t in hows))

    def test_author_and_year(self):
        ev = fulltext.read([AUTHOR_YEAR], PRIMARY, set())
        self.assertEqual((ev["reference"]["surname"], ev["reference"]["year"]),
                         ("Lund", 2019))
        self.assertEqual([s["how"] for s in ev["sentences"]], ["author and year"])

    def test_a_missing_reference_is_unknown_and_says_so(self):
        ev = fulltext.read(["Intro\nNothing here.\nReferences\n1. Doe. (2001)."],
                           PRIMARY, set())
        self.assertEqual(ev["reference"], {"found": False, "list_found": True})
        self.assertEqual((ev["n_cited"], ev["n_named"], ev["scored_on"]),
                         (0, 0, None))

    def test_no_reference_list_is_reported(self):
        ev = fulltext.read(["Just text, cited [4]."], PRIMARY, set())
        self.assertFalse(ev["reference"]["list_found"])

    def test_sentences_are_bounded(self):
        page = "Results\n" + " ".join(f"Widgetron run {i} worked." for i in range(15))
        ev = fulltext.read([page] * 3, PRIMARY, {"Widgetron"})
        self.assertEqual(ev["n_named"], 45)
        self.assertEqual(len(ev["sentences"]), fulltext.MAX_SENTENCES)
        self.assertEqual((ev["listed_pages"], ev["unlisted_pages"]), ([1, 2, 3], [3]))
        self.assertEqual(ev["scored_on"], "names")

    def test_every_sentence_is_listed_up_to_the_limit(self):
        many = "Results\n" + " ".join(f"Widgetron run {i} worked." for i in range(22))
        ev = fulltext.read([many], PRIMARY, {"Widgetron"})
        self.assertEqual(len(ev["sentences"]), 22)
        self.assertEqual(ev["unlisted_pages"], [])

    def test_a_long_sentence_is_cut_around_the_name(self):
        pad = "we did many other things " * 60
        ev = fulltext.read([f"Results\nFirst {pad} then Widgetron came third {pad} "
                            f"and Widgetron failed {pad} end."],
                           PRIMARY, {"Widgetron"})
        text = ev["sentences"][0]["text"]
        self.assertIn("then Widgetron came third", text)
        self.assertIn("and Widgetron failed", text)
        self.assertTrue(text.startswith("… ") and text.endswith(" …"))
        self.assertLess(len(text), fulltext.MAX_SENTENCE + 10)

    def test_a_long_sentence_full_of_the_name_is_bounded(self):
        for run in ("Widgetron and " * 200, "Widgetron" + "x-Widgetron" * 200):
            text = fulltext.read(["Results\n" + run], PRIMARY,
                                 {"Widgetron"})["sentences"][0]["text"]
            self.assertIn("Widgetron", text)
            self.assertLess(len(text), fulltext.MAX_SENTENCE + 10)

    def test_a_name_with_a_number_attached_is_listed_apart(self):
        ev = fulltext.read(["Results\nWidgetron61 was run on tissue."],
                           PRIMARY, {"Widgetron"})
        self.assertEqual([(s["how"], s["named"]) for s in ev["sentences"]],
                         [("name and number", True)])
        self.assertEqual((ev["n_named"], ev["n_numbered"], ev["scored_on"]),
                         (0, 1, None))

    def test_a_hyphen_lost_at_a_line_end_still_names(self):
        ev = fulltext.read(["Results\nWe ran Widget-\nseq on tissue."],
                           PRIMARY, {"Widget-seq"})
        self.assertEqual(ev["n_named"], 1)

    def test_a_name_after_the_reference_list_is_given_by_page(self):
        ev = fulltext.read([NUMBERED, "Appendix\nWidgetron failed here too.",
                            "Nothing here."], PRIMARY, {"Widgetron"})
        self.assertEqual(ev["after_pages"], [1, 2])      # its reference, then the appendix
        self.assertEqual(ev["listed_pages"], [1])

    def test_a_name_seen_only_with_its_citation_number_is_found(self):
        ev = fulltext.read([SUPERSCRIPT.replace("sensitive4", "sensitive")
                            .replace("Widgetron was", "Widgetron4 was")],
                           PRIMARY, {"Widgetron"})
        self.assertEqual([(s["how"], s["named"]) for s in ev["sentences"]],
                         [("bare number", True), ("bare number", False)])
        self.assertTrue(ev["name_found"])

    def test_a_table_is_pointed_to_and_a_result_is_quoted(self):
        rows = " ".join(f"Method{c} 0.8{i} 0.7{i} 0.6{i}" for i, c in enumerate("ABCDE"))
        ev = fulltext.read(
            [f"Results\nTable 2. Accuracy\nWidgetron 0.912 0.845 {rows}",
             "Results\nWidgetron scored 0.912, 0.845 and 0.771."],
            PRIMARY, {"Widgetron"})
        table, result = [s for s in ev["sentences"] if "Accuracy" not in (s["text"] or "")]
        self.assertEqual((table["text"], table["captions"]), (None, ["Table 2"]))
        self.assertEqual((result["text"], result["captions"]),
                         ("Widgetron scored 0.912, 0.845 and 0.771.", []))

    def test_captions(self):
        page = ("Table 1. One\nFig. 2 | Two\nFigure 3 Three\nTable 1. One\n"
                "Table 4 shows that\nas in Table 5. We")
        self.assertEqual(fulltext._captions(page), ["Table 1", "Fig. 2", "Figure 3"])

    def test_no_name_found_is_reported(self):
        ev = fulltext.read([NUMBERED], PRIMARY, {"Gadgetron"})
        self.assertEqual((ev["n_cited"], ev["name_found"]), (2, False))


if __name__ == "__main__":
    unittest.main()
