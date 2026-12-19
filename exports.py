"""Export the selected studies, preserving suggestions and provenance."""

import re
from collections import defaultdict
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def overview(papers, fields):
    yield ["Study", "Authors", "Year", "DOI"] + [f["name"] for f in fields]
    for p in papers:
        row = [p["title"], p["authors"], p["year"], p["doi"]]
        for f in fields:
            c = p["cells"][str(f["id"])]
            row.append(
                (c["value"] or "Missing")
                + (" [check]" if not c["reviewed"] else "")
                + (
                    " [" + c["status"] + "]"
                    if c["status"] not in ("Missing", "Reported")
                    else ""
                )
            )
        yield row


def evidence(papers, fields):
    yield [
        "Study",
        "Field",
        "Value",
        "Status",
        "Reviewed",
        "PDF page",
        "Passage",
        "Note",
    ]
    for p in papers:
        for f in fields:
            c = p["cells"][str(f["id"])]
            yield [
                p["title"],
                f["name"],
                c["value"],
                c["status"],
                "Yes" if c["reviewed"] else "No",
                str(c.get("page", "")),
                c.get("text", ""),
                c["note"],
            ]


def excel(papers, fields):
    wb = Workbook()
    for sheet, rows in (
        (wb.active, overview(papers, fields)),
        (wb.create_sheet("Evidence"), evidence(papers, fields)),
    ):
        if sheet == wb.active:
            sheet.title = "Comparison"
        for i, row in enumerate(rows, 1):
            for j, text in enumerate(row, 1):
                cell = sheet.cell(i, j)
                cell.value = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", " ", text)
                cell.data_type = "s"
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if i == 1:
                    cell.fill = PatternFill("solid", fgColor="125B52")
                    cell.font = Font(color="FFFFFF", bold=True)
                    sheet.column_dimensions[get_column_letter(j)].width = (
                        45 if j in (1, 7) else 24
                    )
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
    data = BytesIO()
    wb.save(data)
    return data.getvalue()


def tex(text):
    specials = {ch: "\\" + ch for ch in "&%$#_{}"}
    specials.update(
        {
            "\\": r"\textbackslash{}",
            "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}",
        }
    )
    return "".join(specials.get(c, c) for c in text.replace("\n", " "))


def latex(papers, fields):
    # Vertical layout stays legible with many papers and wide passages.
    output = [
        r"% Use LuaLaTeX with \usepackage{longtable}. [check] means unreviewed.",
    ]
    # Three columns per panel leave room for variable-length labels.
    for start in range(0, len(fields), 2):
        chunk = fields[start : start + 2]
        output.append(
            r"\begin{longtable}{p{.34\linewidth}"
            + r"p{.25\linewidth}" * len(chunk)
            + "}"
        )
        for j, row in enumerate(overview(papers, chunk)):
            output.append(" & ".join(map(tex, [row[0], *row[4:]])) + r" \\ \hline")
            if not j:
                output.append(r"\endhead")
        output.append(r"\end{longtable}")
    output.append(r"\begin{longtable}{p{.30\linewidth}p{.60\linewidth}}")
    for row in list(evidence(papers, fields))[1:]:
        study, field, value, status, reviewed, page, quote, note = row
        label = f"{study} / {field}"
        entry = f"{value} ({status})" + (" [check]" if reviewed == "No" else "")
        if page:
            entry += f" p. {page}" + " -- " + quote
        if note:
            entry += " / " + note
        output.append(tex(label) + " & " + tex(entry) + r" \\ \hline")
    return "\n".join(output + [r"\end{longtable}"])


def outline(papers, fields, group):
    sections = defaultdict(list)
    for i, p in enumerate(papers, 1):
        c = p["cells"][str(group)]
        sections[c["value"] or "Unclassified"].append((i, p))
    out = [
        "# Literature review outline",
        "",
        "## Scope",
        f"Compare {len(papers)} records. Verify all [check] entries against the source before citing.",
        "",
    ]
    for label, items in sections.items():
        out += ["## " + label, ""]
        for i, p in items:
            out += [
                f"### [{i}] " + p["title"],
                p["authors"] + " " + p["year"] + " " + p["doi"],
                "",
            ]
            for f in fields:
                c = p["cells"][str(f["id"])]
                ref = f", p. {c['page']}" if "page" in c else ""
                out.append(
                    "- "
                    + f["name"]
                    + " — "
                    + (c["value"] or "Missing")
                    + f" ({c['status']}{ref})"
                    + (" [check]" if not c["reviewed"] else "")
                )
            out.append("")
    out += [
        "## Synthesis",
        "- Compare assumptions, definitions and units across study groups.",
        "- Check apparently opposing results against their experimental conditions.",
        "- Separate missing reporting from combinations absent from this collection.",
    ]
    return "\n".join(out)
