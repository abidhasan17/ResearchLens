"""Run with python -m unittest -v. No external accounts or model required."""

import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image, ImageChops
from reportlab.pdfgen.canvas import Canvas

import analysis
import app


def make_pdf(*lines):
    b = BytesIO()
    c = Canvas(b)
    c.setTitle("Test paper")
    for n, t in enumerate(lines):
        c.drawString(35, 730 - 22 * n, t)
    c.showPage()
    c.save()
    return b.getvalue()


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch.object(app, "DB", Path(tmp.name) / "library.db")
        db.start()
        self.addCleanup(db.stop)
        app.init()
        self.api = TestClient(
            app.app, base_url="http://127.0.0.1:8765", headers={"X-ResearchLens": "1"}
        )
        self.addCleanup(self.api.close)

    def load(self, name, data, query=""):
        return self.api.post("/import" + query, files={"file": (name, data)})

    def test_mendeley_and_zotero_formats(self):
        bib = b"@article{ex, title={{A} test}, author={Example, A}, year={2020}, doi={10.1234/EXAMPLE}}"
        ris = b"TY  - JOUR\nTI  - A test\nAU  - Example, A\nPY  - 2020/01\nDO  - https://doi.org/10.1234/example\nER  - \n"
        for name, data in [("a.bib", bib), ("a.ris", ris)]:
            self.assertEqual(self.load(name, data).status_code, 200)
        self.assertEqual(len(app.state()["papers"]), 1)
        pdf = make_pdf("DOI: 10.1234/example", "Swirl ratio: 0.4")
        self.load("paper.pdf", pdf)
        self.load("same.pdf", pdf)
        papers = app.state()["papers"]
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["title"], "A test")
        self.assertEqual(papers[0]["cells"]["2"]["value"], "0.4")
        self.assertEqual(papers[0]["year"], "2020")

    def test_highlight_and_persistence(self):
        pdf = make_pdf("Translation speed: 0.2 m/s", "Translation speed: 0.3 m/s")
        self.load("test.pdf", pdf)
        cell = app.state()["papers"][0]["cells"]["3"]
        self.assertEqual(cell["status"], "Conflicting")
        images = [
            Image.open(BytesIO(self.api.get("/page/1/1" + s).content)).convert("RGB")
            for s in ("", "?line=1")
        ]
        self.assertIsNotNone(ImageChops.difference(*images).getbbox())
        result = self.api.post(
            "/review/1/3",
            json={
                "value": "0.3 m/s",
                "line": 1,
                "status": "Reported",
                "note": "Case B",
            },
        )
        self.assertEqual(result.status_code, 200)
        app.init()
        c = app.state()["papers"][0]["cells"]["3"]
        self.assertTrue(c["reviewed"])
        self.assertEqual(c["text"], "Translation speed: 0.3 m/s")
        self.assertEqual(self.api.get("/pdf/1").content, pdf)

    def test_validation(self):
        self.assertEqual(self.load("bad.pdf", b"not PDF").status_code, 400)
        self.load("ok.pdf", make_pdf("test"))
        for line, status in [
            (8, "Reported"),
            (None, "Reported"),
            (0, "Calculated"),
            (-1, "AI-inferred"),
        ]:
            self.assertEqual(
                self.api.post(
                    "/review/1/1", json={"line": line, "value": "123", "status": status}
                ).status_code,
                400,
            )
        self.assertEqual(self.api.get("/page/1/20").status_code, 400)
        self.assertEqual(
            self.api.post(
                "/demo", headers={"Origin": "https://example.org"}
            ).status_code,
            403,
        )

    def test_synthetic_insights_and_removal(self):
        self.load("paper.pdf", make_pdf("Research"))
        self.api.post("/demo")
        self.api.post("/demo")
        self.assertEqual(len(app.state()["papers"]), 6)
        payload = {"ids": [2, 3, 4, 5, 6], "a": 2, "b": 3, "outcome": 7}
        insight = self.api.post("/output/analysis", json=payload).json()
        self.assertEqual(insight["total"], 6)
        self.assertEqual(len(insight["conflicts"]), 2)
        self.api.delete("/demo")
        self.assertEqual(len(app.state()["papers"]), 1)

    def test_custom_and_scanned(self):
        self.load("text.pdf", make_pdf("Mesh: 3.4 million"))
        self.load("scan.pdf", make_pdf())
        self.api.post("/fields", json={"name": "Grid size", "aliases": "Mesh"})
        a, b = app.state()["papers"]
        self.assertFalse(b["searchable"])
        self.assertEqual(a["cells"]["8"]["value"], "3.4 million")
        self.assertEqual(b["cells"]["8"]["status"], "Missing")
        self.assertEqual(self.api.get("/hits/1/8?q=million").json()[0]["page"], 1)
        self.api.delete("/fields/8")
        self.assertNotIn("8", app.state()["papers"][0]["cells"])

    def test_export(self):
        self.load("case.pdf", make_pdf("Method: =SUM(1,2)", "Assumptions: A & B_1"))
        app.demo()

        def export(kind):
            return self.api.post(
                "/output/" + kind, json={"ids": [1], "group": 1}
            ).content

        book = load_workbook(BytesIO(export("xlsx")))
        self.assertEqual(book.active.max_row, 2)
        self.assertEqual(book.active["E2"].data_type, "s")
        self.assertEqual(book["Evidence"]["G2"].value, "Method: =SUM(1,2)")
        self.assertIn(b"[check]", export("md"))
        self.assertIn(rb"A \& B\_1", export("tex"))

    def test_manual_attachment(self):
        self.load("paper.bib", b"@article{example,title={Sample},doi={10.1234/sample}}")
        self.assertEqual(
            self.load(
                "wrong.pdf", make_pdf("DOI: 10.1234/other"), "?target=1"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.load("paper.pdf", make_pdf("Method: LES"), "?target=1").status_code,
            200,
        )
        self.assertEqual(len(app.state()["papers"]), 1)
        self.assertEqual(app.state()["papers"][0]["pages"], 1)

    def test_local_model_must_cite_a_candidate(self):
        with patch.object(analysis, "build_opener") as op:
            for line in [8, 2]:
                value = json.dumps({"value": "LES", "line": line})
                op.return_value.open.return_value = BytesIO(
                    json.dumps({"response": value}).encode()
                )

                def suggest():
                    return analysis.infer(
                        [{"line": 2, "text": "Method: LES"}],
                        {"name": "Method"},
                        "example",
                    )

                if line == 8:
                    with self.assertRaises(ValueError):
                        suggest()
                else:
                    self.assertEqual(suggest()["status"], "AI-inferred")
