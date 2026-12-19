"""Import text and page coordinates. Never follow attachment links from metadata."""

import re
from io import BytesIO
from pathlib import Path

import bibtexparser
import pdfplumber
import rispy
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

DOI = re.compile(r'10\.\d{4,9}/[^\s"<>]+', re.IGNORECASE)


def clean(text):
    return " ".join(str(text or "").split())


def doi(text):
    m = DOI.search(text)
    return m[0].rstrip(".,;").lower() if m else ""


def references(data, suffix):
    text = data.decode("utf-8-sig")
    if suffix == ".bib":
        entries = bibtexparser.loads(text).entries
    elif suffix == ".ris":
        entries = rispy.loads(text)
    else:
        raise ValueError("Choose a PDF, BibTeX or RIS file.")
    rows = []
    for e in entries:
        title = (
            clean(e.get("title") or e.get("primary_title"))
            .replace("{", "")
            .replace("}", "")
        )
        if not title:
            continue
        authors = e.get("author") or "; ".join(e.get("authors", []))
        year = clean(e.get("year") or e.get("publication_year") or e.get("date"))[:4]
        rows.append(
            {
                "title": title,
                "authors": clean(authors),
                "year": year,
                "doi": doi(e.get("doi", "")),
                "abstract": clean(e.get("abstract") or e.get("notes_abstract")),
            }
        )
    if not rows:
        raise ValueError(
            "No titled references found. Use a UTF-8 BibTeX or RIS export."
        )
    return rows


def read_pdf(data, name):
    lines = []
    with pdfplumber.open(BytesIO(data)) as doc:
        count = len(doc.pages)
        if not 1 <= count <= 500:
            raise ValueError("Choose a PDF with 1–500 pages.")
        for n, p in enumerate(doc.pages, 1):
            for item in p.extract_text_lines(return_chars=False):
                content = clean(item["text"])
                if content:
                    box = [
                        round(float(item[k]), 2) for k in ("x0", "top", "x1", "bottom")
                    ]
                    lines.append({"text": content, "page": n, "box": box})
            p.close()
        title = clean(doc.metadata.get("Title")) or Path(name).stem
        authors = clean(doc.metadata.get("Author"))
    first = "\n".join(x["text"] for x in lines if x["page"] == 1)
    # A DOI in the bibliography should never silently link two records.
    identifier = doi(first.split("References")[0][:2000])
    return {
        "title": title,
        "authors": authors,
        "doi": identifier,
        "year": "",
        "abstract": "",
        "pages": count,
        "lines": lines,
    }


def render(data, page, box):
    with pdfplumber.open(BytesIO(data)) as doc:
        p = doc.pages[page - 1]
        image = p.to_image(width=1120, antialias=True)
        if box:
            image.draw_rect(
                box, fill=(255, 218, 48, 105), stroke=(239, 159, 0, 225), stroke_width=2
            )
        buf = BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()


def examples():
    """Produce real, searchable files for a fictional methods exercise."""
    rows = [
        (
            "A",
            "Roof suction during vortex passage",
            "LES",
            "0.4",
            "0.5 m/s",
            "WALE",
            "20",
            "increased",
        ),
        (
            "B",
            "Pressure taps in a scaled wind tunnel",
            "Wind tunnel",
            "0.6",
            "1.0 m/s",
            "",
            "10",
            "decreased",
        ),
        (
            "C",
            "Sensitivity to vortex translation",
            "LES",
            "0.4",
            "0.5 m/s",
            "Smagorinsky",
            "30",
            "decreased",
        ),
        (
            "D",
            "A stationary vortex benchmark",
            "Wind tunnel",
            "0.8",
            "0 m/s",
            "",
            "",
            "unchanged",
        ),
        (
            "E",
            "Mesh sensitivity in a translating flow",
            "LES",
            "0.6",
            "1.0 m/s",
            "WALE",
            "25",
            "increased",
        ),
    ]
    for key, title, method, swirl, speed, model, n, trend in rows:
        buf = BytesIO()
        c = Canvas(buf, pagesize=(540, 680))
        c.setTitle(title)
        c.setAuthor("Synthetic study " + key)
        for page in (1, 2):
            c.setFillColorRGB(0.03, 0.38, 0.34)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(
                42,
                630,
                "RESEARCHLENS     /     SYNTHETIC STUDY "
                + key
                + "     /     FICTIONAL DATA",
            )
            c.setFillColorRGB(0.09, 0.16, 0.21)
            c.setFont("Times-Bold", 22)
            c.drawString(42, 566, title if page == 1 else "Results and interpretation")
            c.setFont("Helvetica", 13)
            y = 517
            body = (
                [
                    "Method: " + method,
                    "Swirl ratio: " + swirl,
                    "Translation speed: " + speed,
                    "Turbulence model: " + model if model else "",
                    "Realizations: " + n if n else "",
                    "Assumptions: Rigid roof and fixed approach direction.",
                ]
                if page == 1
                else [
                    "Peak suction: " + trend,
                    "These data are fictional. No scientific conclusion can be drawn from this demonstration.",
                    "Compare the settings before interpreting the direction of change.",
                ]
            )
            for s in body:
                for line in simpleSplit(s, "Helvetica", 13, 450):
                    c.drawString(42, y, line)
                    y -= 25
                y -= 12
            c.drawString(42, 38, f"Example only   /   {page}")
            c.showPage()
        c.save()
        yield "example-" + key + ".pdf", buf.getvalue()
