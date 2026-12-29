import contextlib, io, json, os, sys, tempfile, unittest, zipfile
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import refsweeper as R

CJK = "[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]"
TITLE = "A long enough title about the thing we studied in mice"
HIT = {"title": TITLE, "claim": "x", "review": "ai", "list_status": ["correction"], "url": ""}


def info(related=(), updates=(), title="t"):
    return {"title": title, "updates": list(updates), "related": list(related), "published": list(related)}


class T(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(R, "CACHE", os.path.join(self.dir.name, "cache"))
        p.start()
        self.addCleanup(p.stop)

    def write(self, name, data):
        p = os.path.join(self.dir.name, name)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return p

    def dois(self, name, data):
        return [r["doi"] for r in R.from_file(self.write(name, data))[0]]

    def cli(self, *args):
        out = io.StringIO()
        self.err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.err):
            try:
                code = R.main(list(args))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def world(self, records=None, crossref=None, ok=True):
        """假的名单和 Crossref。"""
        def lists(k, refresh):
            return (records if ok else None), R.source(k, R.LISTS[k][0], R.LISTS[k][1], ok=ok, error=None if ok else "down")
        cr = crossref or (lambda ds: ({d: info() for d in ds}, set(), None))
        return mock.patch.multiple(R, load_list=lists, crossref_status=cr)

    def test_clean(self):
        self.assertEqual(R.clean("10.1016/S0140-6736(16)31678-6)."), "10.1016/s0140-6736(16)31678-6")
        self.assertEqual(R.base("10.1101/2024.01.01.123456v2"), "10.1101/2024.01.01.123456")
        self.assertEqual(R.norm("RETRACTED ARTICLE: Some Title"), "some title")

    def test_canon(self):
        for a, b in (("10.1101/2024.05.29.596373v2.full.pdf", "10.1101/2024.05.29.596373"), ("10.1101/gr.123456.111", "10.1101/gr.123456.111"),
                     ("10.1101/2024.05.29.596373v1.full-text", "10.1101/2024.05.29.596373"), ("10.3389/fgene.2020.1/full", "10.3389/fgene.2020.1"),
                     ("10.1038/s41586-020-1?utm=x", "10.1038/s41586-020-1"), ("10.1099/acmi.0.001097.v3", "10.1099/acmi.0.001097.v3")):
            self.assertEqual(R.canon(a), b)

    def test_formats(self):
        self.assertEqual(self.dois("a.bib", "@article{x, title={A {B} c}, doi={10.1000/ABC}}\n@book{y, title={No doi}}"), ["10.1000/abc", ""])
        self.assertEqual(self.dois("a.txt", "One 10.1000/a.\nNo doi\n"), ["10.1000/a", ""])
        self.assertEqual(self.dois("a.ris", "TY  - JOUR\nTI  - One\nDO  - 10.1000/a\nER  - \n\nTY  - JOUR\nTI  - Two\nER  - \n"), ["10.1000/a", ""])
        self.assertEqual(self.dois("a.nbib", "PMID- 1\nTI  - A long\n      title\nLID - S01 [pii]\nLID - 10.1000/a [doi]\n\nPMID- 2\nTI  - Two\n"), ["10.1000/a", ""])
        self.assertEqual(self.dois("a.json", '[{"DOI":"10.1000/a","title":"One"},{"title":"Two","author":[{"family":"X"}]}]'), ["10.1000/a", ""])
        for n in ("a.md", "a.tex"):
            self.assertEqual(self.dois(n, "见 https://doi.org/10.1000/a 和 10.1000/b，重复 10.1000/a"), ["10.1000/a", "10.1000/b"])
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("word/document.xml", "<w:p><w:t>10.10</w:t><w:t>00/a</w:t></w:p>")
            z.writestr("word/_rels/document.xml.rels", '<R Target="https://doi.org/10.1000/b"/>')
        self.assertEqual(self.dois("a.docx", b.getvalue()), ["10.1000/a", "10.1000/b"])

    def test_old_doi_and_empty_entries(self):
        old = "10.1002/(SICI)1096-8644(199704)102:4<437::AID-AJPA1>3.0.CO;2-#"
        self.assertEqual(self.dois("a.ris", f"TY  - JOUR\nDO  - {old}\nER  -\nTY  - GEN\nID  - x\nER  -\n"), [old.lower(), ""])
        self.assertEqual(self.dois("a.json", json.dumps([{"doi": old}, {"id": "x"}])), [old.lower(), ""])
        self.assertEqual(self.dois("a.bib", "@article{x, doi={https://doi.org/%s}}" % old), [old.lower()])
        self.assertEqual(R.parse_csl('[{"title":"T","author":[{"last":"Li"}],"journal":"J"}]')[0]["raw"], "Li. T. J")

    def test_lines(self):
        self.assertEqual(self.dois("a.txt", "References\n1. A https://www.nature.com/articles/s41586-021-03819-2\n参考文献：\n2. B\n"),
                         ["10.1038/s41586-021-03819-2", ""])

    def test_preprint_of_retracted_paper(self):
        up = {"type": "retraction", "doi": "10.1000/r", "date": "2026-01-01"}
        cr = lambda ds: ({d: info(updates=[up]) if d == "10.1000/pub" else info(related=["10.1000/pub"]) for d in ds}, set(), None)
        with self.world({}, cr):
            r = R.check([R.ref("", "10.1101/pre")], False, False)[0][0]
        self.assertEqual((r["status"], r["updates"][0]["applies_to"]), ("retracted", "10.1000/pub"))

    def test_encodings(self):
        self.assertEqual(self.dois("g.txt", "中文题目 10.1000/a".encode("gb18030")), ["10.1000/a"])
        self.assertEqual(self.dois("u.txt", "题目 10.1000/a".encode("utf-16")), ["10.1000/a"])

    def test_json_output(self):
        f = self.write("a.txt", "10.1000/a\n10.1000/b\nno doi\n")
        with self.world({"10.1000/a": HIT}):
            code, out = self.cli("--format", "json", "--file", f)
            d = json.loads(out)
            self.assertEqual(d["version"], R.VERSION)
            self.assertEqual((code, d["ok"], d["complete"]), (0, True, True))
            self.assertEqual([r["status"] for r in d["results"]], ["flagged", "unchecked"])
            self.assertEqual({k: d["summary"][k] for k in ("total", "flagged", "none", "unchecked")},
                             {"total": 3, "flagged": 1, "none": 1, "unchecked": 1})
            self.assertEqual(len(json.loads(self.cli("--format", "json", "--file", f, "--all")[1])["results"]), 3)

    def test_default_markdown_known_case(self):
        # A notice and several flags must retain their evidence but count as one paper.
        doi = "10.1038/s41586-026-10464-0"
        correction = "10.1038/s41586-026-10763-6"
        up = {"type": "correction", "doi": correction, "date": "2026-06-09"}
        f = self.write("known.txt", doi)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.dir.name)
        self.write("探查报告.md", "previous report")
        with self.world({doi: HIT}, lambda ds: ({doi: info(updates=[up])}, set(), None)):
            code, out = self.cli("--file", f, "--lang", "zh")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("# 参考文献探查报告"))
        self.assertIn(f"RefSweeper {R.VERSION} · ", out)
        self.assertIn("## 探查结果", out)
        self.assertIn("## 探查范围与缺口", out)
        self.assertIn("共读取 **1**", out)
        self.assertIn("其中 **1**", out)
        self.assertIn(correction, out)
        self.assertIn("第三方线索", out)
        self.assertEqual(out.count("### [1]"), 1)
        self.assertIn("探查报告-2.md", self.err.getvalue())
        with open("探查报告-2.md", encoding="utf-8") as report:
            self.assertEqual(report.read(), out)
        with open("探查报告.md", encoding="utf-8") as old:
            self.assertEqual(old.read(), "previous report")

    def test_output_modes_and_incomplete_markdown(self):
        f = self.write("refs.txt", "10.1000/a\n")
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.dir.name)
        with self.world({}):
            code, out = self.cli("--file", f, "--all", "-o", "-")
            self.assertEqual(code, 0)
            self.assertIn("https://doi.org/10.1000/a", out)
            self.assertEqual(self.cli("--file", f, "-o", "custom.md"), (0, "custom.md\n"))
            self.assertTrue(os.path.isfile("custom.md"))
            self.assertTrue(json.loads(self.cli("--format=json", "--file", f)[1])["complete"])
        self.assertFalse(os.path.exists("report.md"))
        with self.world(ok=False):
            code, out = self.cli("--file", f)
        self.assertEqual(code, 3)
        self.assertTrue(os.path.isfile("report.md"))
        self.assertIn("Incomplete check", out)
        self.assertIn("down", out)
        self.assertEqual(self.cli("--doi", "bad"), (1, ""))
        self.assertIn("Not a DOI", self.err.getvalue())
        self.assertEqual(self.cli(), (2, ""))

    def test_retraction_wins_and_keeps_flag(self):
        up = {"type": "retraction", "doi": "10.1000/r", "date": "2026-01-01"}
        with self.world({"10.1000/a": HIT}, lambda ds: ({d: info(updates=[up]) for d in ds}, set(), None)):
            r = R.check([R.ref("", "10.1000/a")], False, False)[0][0]
        self.assertEqual(r["status"], "retracted")
        self.assertCountEqual([f["source"] for f in r["flags"]], R.LISTS)

    def test_paperflags_catalog(self):
        front = {"info": {"total": 2, "archive": 1}, "front": [
            {"id": "item", "d": "10.1000/A", "t": TITLE, "h": "query", "s": "Questioned"}]}
        archive = [["r42", "10.1000/b", "Other", "J", "2019", "notice"]]
        with mock.patch.object(R, "get", side_effect=[json.dumps(front), json.dumps(archive)]):
            records = R.fetch_paperflags(R.LISTS["paperflags"][2])
        self.assertEqual(records["10.1000/b"]["list_status"], ["retraction"])
        self.assertEqual(records["10.1000/a"]["url"], "https://paperflags.vercel.app/paper/item")
        with mock.patch.object(R, "get", side_effect=[json.dumps(front), "[]"]):
            with self.assertRaises(ValueError):
                R.fetch_paperflags(R.LISTS["paperflags"][2])

    def test_paperflags_only(self):
        f = self.write("a.txt", "10.1000/a\n10.1000/b")
        def lists(key, refresh):
            return ({"10.1000/a": HIT} if key == "paperflags" else {}), R.source(key, key, "")
        with self.world(), mock.patch.object(R, "load_list", lists), mock.patch.object(R, "get", side_effect=AssertionError):
            p = json.loads(self.cli("--format", "json", "--file", f, "--all")[1])
        self.assertEqual([r["status"] for r in p["results"]], ["flagged", "none"])
        self.assertEqual((p["summary"]["with_flag"], p["summary"]["with_ai_flag"]), (1, 0))
        self.assertEqual(p["not_queried"], ["Science Audit", "PubPeer"])
        self.assertIn("site%3Apubpeer.com", p["results"][1]["pubpeer_search_url"])

    def test_science_audit_verifies_doi(self):
        card = '<li class="paper open-case"><p class="hook">Claim</p><a href="/paper/one">Title</a></li>'
        page = '<p class="results">“10.1000/a” · 1 paper of 14,546 questioned in the last 30 days</p>' + card * 2
        for suffix in ["a", "abc"]:
            detail = f'<p class="meta"><a href="https://doi.org/10.1000/{suffix}">DOI</a></p>'
            with mock.patch.object(R, "get", side_effect=[page, detail]):
                hit = R.science_audit_record("10.1000/a")
                self.assertEqual(bool(hit), suffix == "a")
        with mock.patch.object(R, "get", return_value=page.replace("1 paper", "0 papers").split("<li")[0]):
            self.assertIsNone(R.science_audit_record("10.1000/a"))
        with mock.patch.object(R, "get", return_value="unexpected page"), self.assertRaises(ValueError):
            R.science_audit_record("10.1000/a")

    def test_science_audit_partial_results(self):
        f = self.write("a.txt", "10.1000/a\n10.1000/a\n10.1000/b\nno doi")
        with self.world({}), mock.patch.object(R, "science_audit_record", side_effect=[
                {**HIT, "url": "https://scienceaudit.ai/paper/one"}, OSError("down")]) as lookup:
            code, out = self.cli("--format", "json", "--file", f, "--science-audit")
        p = json.loads(out)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual((code, p["complete"], p["not_queried"]), (3, False, ["PubPeer"]))
        self.assertEqual(p["sources"][-1]["failed_dois"], ["10.1000/b"])
        self.assertEqual(p["sources"][-1]["hits"], 2)
        self.assertEqual(p["summary"]["with_ai_flag"], 0)
        self.assertIn("Science Audit", R.report(p))

    def test_no_doi_skips_doi_services(self):
        f = self.write("a.txt", TITLE)
        with self.world({}), mock.patch.object(R, "get", side_effect=AssertionError):
            p = json.loads(self.cli("--format", "json", "--file", f, "--science-audit")[1])
        self.assertEqual(p["not_queried"], ["Crossref + Retraction Watch", "Science Audit", "PubPeer"])
        self.assertEqual(p["results"][0]["reason"], "no_doi")

    def test_doi_expands_bibliography_only_with_doi_option(self):
        paper = {"message": {"reference": [{"DOI": "10.1000/cited"}]}}
        with self.world({}), mock.patch.object(R, "get", return_value=json.dumps(paper)) as get:
            refs = json.loads(self.cli("--format", "json", "--doi", "10.1000/paper", "--all")[1])
            with mock.patch.object(sys, "stdin", buffer=io.BytesIO(b"10.1000/paper\n")):
                direct = json.loads(self.cli("--format", "json", "--file", "-", "--all")[1])
        self.assertEqual(get.call_count, 1)
        self.assertEqual(refs["results"][0]["doi"], "10.1000/cited")
        self.assertEqual(direct["results"][0]["doi"], "10.1000/paper")

    def test_other_version(self):
        with self.world({"10.1000/pub": HIT}, lambda ds: ({d: info(related=["10.1000/pub"]) for d in ds}, set(), None)):
            f = R.check([R.ref("", "10.1101/pre")], False, False)[0][0]["flags"][0]
        self.assertEqual((f["flagged_doi"], f["matched_by"]), ("10.1000/pub", "related_doi"))

    def test_crossref_split_references_keep_original_numbering(self):
        rows = [
            {"key": "#cr-split#-a.1", "DOI": "10.1101/2021.07.09.450648"},
            {"key": "#cr-split#-a.2", "DOI": "10.1000/spurious",
             "unstructured": "https://doi.org/10.1101/2021.07.09.450648. 2021.07.09.450648"},
            {"key": "b", "DOI": "10.1101/2021.07.09.450648"},
            {"key": "c", "unstructured": "Dataset https://doi.org/10.6084/m9.figshare.123.v1.10.6084/m9.figshare.123.v1"},
            {"key": "#cr-split#-d.1", "DOI": "10.1000/abc"},
            {"key": "#cr-split#-d.2", "unstructured": "https://doi.org/10.1000/xyz"},
        ]
        with mock.patch.object(R, "get", return_value=json.dumps({"message": {"reference": rows}})):
            _, refs = R.from_crossref("10.1000/test")
        self.assertEqual([r["doi"] for r in refs], ["10.1101/2021.07.09.450648"] * 2 +
                         ["10.6084/m9.figshare.123.v1", "10.1000/abc", "10.1000/xyz"])

    def test_title_match_is_local(self):
        cr = lambda ds: ({d: info(title="Author Correction: " + TITLE) for d in ds}, set(), None)
        with self.world({"10.1000/pub": HIT}, cr), mock.patch.object(R, "get", side_effect=AssertionError("network")):
            res = R.check([R.ref("", "", f"Li, X. et al. {TITLE.replace(' the ', ' the' + chr(160))}. J. 1, 2 (2020)."),
                           R.ref("", "10.1000/corr"), R.ref("", "", "Li, X. A long enough title about the thing. J.")], False, False)[0]
        self.assertEqual([(r["status"], r["reason"], [f["matched_by"] for f in r["flags"][:1]]) for r in res],
                         [("flagged", "no_doi", ["title"]), ("flagged", None, ["title"]), ("unchecked", "no_doi", [])])

    def test_failures_are_not_a_clean_result(self):
        f = self.write("a.txt", "10.1000/a\n")
        with self.world(ok=False, crossref=lambda ds: ({}, set(ds), "down")):
            code, out = self.cli("--format", "json", "--file", f)
        d = json.loads(out)
        self.assertEqual((code, d["complete"], d["summary"]["none"], d["results"][0]["reason"]), (3, False, 0, "crossref_unavailable"))

    def test_partial_crossref_failure(self):
        def get(url, tries=3):
            if "filter=" not in url:
                raise OSError("down")
            return json.dumps({"message": {"items": [{"DOI": "10.1000/A", "title": ["t"]}]}})
        with mock.patch.object(R, "get", get):
            got, failed, err = R.crossref_status(["10.1000/a", "10.1000/b"])
        self.assertEqual((list(got), failed), (["10.1000/a"], {"10.1000/b"}))

    def test_list_cache(self):
        recs = {f"10.1000/{i}": HIT for i in range(R.MIN_ROWS)}
        def boom(url):
            raise OSError("down")
        with contextlib.redirect_stderr(io.StringIO()):
            with mock.patch.dict(R.FETCH, mso=lambda u: {"10.1000/a": HIT}):       # 太少，当作格式变了
                self.assertIsNone(R.load_list("mso", False)[0])
            with mock.patch.object(R, "write_cache", lambda p, d: None), mock.patch.dict(R.FETCH, mso=lambda u: recs):
                self.assertTrue(R.load_list("mso", False)[1]["ok"])
            with mock.patch.object(R, "CACHE", self.write("not_a_dir", "x")), mock.patch.dict(R.FETCH, mso=lambda u: recs):
                self.assertTrue(R.load_list("mso", False)[1]["ok"])                 # 缓存写不进去也能用
            with mock.patch.dict(R.FETCH, mso=lambda u: recs):
                R.load_list("mso", False)
            with mock.patch.dict(R.FETCH, mso=boom):
                rec, st = R.load_list("mso", True)
        self.assertEqual((len(rec), st["ok"], st["stale"]), (R.MIN_ROWS, False, True))
        self.assertEqual(st["retrieval"], "fallback")

    def test_refresh_default_and_cache_age(self):
        f = self.write("refs.txt", "10.1000/example\n")
        recs = {f"10.1000/{i}": HIT for i in range(R.MIN_ROWS)}
        fetch = mock.Mock(return_value=recs)
        def run(*options):
            code, out = self.cli("--file", f, "--format", "json", *options)
            return code, json.loads(out)
        with mock.patch.dict(R.FETCH, {k: fetch for k in R.LISTS}), \
                mock.patch.object(R, "crossref_status", return_value=({"10.1000/example": info()}, set(), None)) as crossref, \
                mock.patch.object(R.time, "time", return_value=1800000000) as now:
            _, initial = run()
            now.return_value += 60
            fetch.return_value = {**recs, "10.1000/example": HIT}
            code, updated = run()
            self.assertEqual(code, 0)
            self.assertEqual(fetch.call_count, 2 * len(R.LISTS))
            self.assertEqual(updated["summary"]["flagged"], 1)
            self.assertEqual(initial["summary"]["flagged"], 0)
            self.assertEqual(updated["sources"][0]["retrieval"], "live")
            self.assertEqual(updated["sources"][0]["queried"], 1)
            self.assertTrue(all(s["retrieval"] == "downloaded" and s["papers"] == len(recs) + 1
                                for s in updated["sources"][1:]))
            now.return_value += R.MAX_AGE - 1
            _, cached = run("--use-cache")
            self.assertEqual(fetch.call_count, 2 * len(R.LISTS))
            self.assertEqual(crossref.call_count, 3)
            self.assertTrue(all(s["retrieval"] == "cached" for s in cached["sources"][1:]))
            self.assertIn(updated["sources"][1]["retrieved_at"], R.report(cached))
            now.return_value += 1
            _, expired = run("--use-cache")
            self.assertEqual(fetch.call_count, 3 * len(R.LISTS))
            self.assertEqual(expired["sources"][1]["retrieval"], "downloaded")
            now.return_value += 1
            fetch.side_effect = OSError("down")
            code, stale = run()
            self.assertEqual((code, stale["complete"]), (3, False))
            self.assertEqual(stale["sources"][1]["retrieved_at"], expired["sources"][1]["retrieved_at"])
            self.assertIn("Refresh failed", R.report(stale))
            self.assertEqual(run("--use-cache", "--refresh")[0], 2)

    def test_errors_are_json(self):
        for args, code, name in ((["--file", "nope.txt"], 1, "cannot_read_file"), (["--doi", "abc"], 1, "invalid_doi"),
                                 (["--file", self.write("a.pdf", "x")], 1, "unsupported_format"),
                                 (["--file", self.write("a.doc", b"\xd0\xcf\0\0")], 1, "unsupported_format"),
                                 (["--file", self.write("e.txt", "")], 1, "no_references"),
                                 (["--file", self.write("b.json", "{")], 1, "bad_file"), ([], 2, "bad_usage")):
            got, out = self.cli("--format", "json", *args)
            d = json.loads(out)
            self.assertEqual((got, d["ok"], d["error"]["code"]), (code, False, name))

    def test_report_languages(self):
        f = self.write("a.txt", "10.1000/a\nno doi\n")
        recs = {"10.1000/a": {**HIT, "list_status": [k for k in R.WORDS if k in
                ("authors_responded", "journal_responded", "retraction", "correction", "expression_of_concern", "on_pubpeer")]}}
        with self.world(recs):
            self.assertNotRegex(self.cli("-o", "-", "--file", f, "--format", "md")[1], CJK)
            self.assertIn("无 DOI", self.cli("-o", "-", "--file", f, "--format", "md", "--lang", "zh")[1])

    def test_bibliography_flags_exclude_citing_paper(self):
        paper = {"message": {"reference": [{"DOI": "10.1000/first"}, {"DOI": "10.1000/second"}]}}
        with self.world({"10.1000/paper": HIT, "10.1000/second": HIT}), \
                mock.patch.object(R, "get", return_value=json.dumps(paper)):
            code, out = self.cli("--format", "json", "--doi", "10.1000/paper", "--all")
        p = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(p["summary"]["total"], 2)
        self.assertEqual(p["summary"]["with_flag"], 1)
        self.assertEqual([(r["index"], r["doi"]) for r in p["results"] if r["flags"]], [(2, "10.1000/second")])


if __name__ == "__main__":
    unittest.main()
