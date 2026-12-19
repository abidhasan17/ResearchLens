"""ResearchLens single-user, loopback-only application."""

import hashlib
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import analysis as engine
import exports
import sources

WEB = Path(__file__).parent / "web"
DB = Path(
    os.getenv("RESEARCHLENS_DB", str(Path.home() / ".researchlens" / "library.db"))
)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
lock = threading.RLock()


@contextmanager
def database():
    with lock:
        DB.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()


def init():
    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS papers(
          id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,authors TEXT,year TEXT,doi TEXT,
          abstract TEXT,pages INTEGER DEFAULT 0,lines TEXT DEFAULT '[]',pdf BLOB,
          digest TEXT, demo INTEGER DEFAULT 0,cells TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS fields(id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT UNIQUE COLLATE NOCASE, aliases TEXT);
        """)
        if not db.execute("SELECT 1 FROM fields").fetchone():
            db.executemany(
                "INSERT INTO fields(name,aliases) VALUES(?,?)", engine.DEFAULTS
            )


@app.middleware("http")
async def local(request: Request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if (
        not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", host)
        or origin
        and origin != "http://" + host
        or request.method != "GET"
        and request.headers.get("x-researchlens") != "1"
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
def bad_request(req, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


def fields(db):
    return [dict(f) for f in db.execute("SELECT * FROM fields ORDER BY id")]


def paper(db, i):
    p = db.execute("SELECT * FROM papers WHERE id=?", (i,)).fetchone()
    if not p:
        raise ValueError("Study no longer exists.")
    return dict(p)


def store_cells(db, i, cells):
    db.execute("UPDATE papers SET cells=? WHERE id=?", (json.dumps(cells), i))


def add_pdf(db, data, name, target=None, demo=False):
    digest = hashlib.sha256(data).hexdigest()
    if db.execute(
        "SELECT 1 FROM papers WHERE digest=? AND demo=?", (digest, demo)
    ).fetchone():
        return "Duplicate PDF skipped"
    try:
        p = sources.read_pdf(data, name)
    except Exception as err:
        raise ValueError(
            "Unreadable PDF. Check page count, encryption or file damage."
        ) from err
    if target is not None:
        existing = paper(db, target)
        if existing["pages"] or existing["demo"]:
            raise ValueError("This paper already has a PDF.")
        if existing["doi"] and p["doi"] and existing["doi"] != p["doi"]:
            raise ValueError(
                "The PDF DOI differs from this reference. Check the document."
            )
    elif p["doi"] and not demo:
        found = db.execute(
            "SELECT id FROM papers WHERE doi=? AND pages=0 AND demo=0", (p["doi"],)
        ).fetchall()
        if len(found) == 1:
            target = found[0][0]
    if target is None:
        target = db.execute(
            "INSERT INTO papers(title,authors,doi,year,abstract,demo) VALUES(?,?,?,'','',?)",
            (p["title"], p["authors"], p["doi"], demo),
        ).lastrowid
    db.execute(
        "UPDATE papers SET lines=?,pdf=?,pages=?,digest=? WHERE id=?",
        (json.dumps(p["lines"]), data, p["pages"], digest, target),
    )
    store_cells(
        db, target, {str(f["id"]): engine.propose(p["lines"], f) for f in fields(db)}
    )
    if not p["lines"]:
        return "PDF added without searchable text. OCR required."
    return "PDF indexed"


def add_refs(db, refs):
    count = 0
    for p in refs:
        match = db.execute(
            """SELECT id,pages FROM papers WHERE demo=0 AND
            ((?<>'' AND doi=?) OR ((?='' OR doi='') AND lower(title)=lower(?) AND (year=? OR year='' OR ?='')))""",
            (p["doi"], p["doi"], p["doi"], p["title"], p["year"], p["year"]),
        ).fetchall()
        if len(match) == 1:
            db.execute(
                """UPDATE papers SET title=:title,authors=coalesce(nullif(:authors,''),authors),
                year=coalesce(nullif(:year,''),year),doi=coalesce(nullif(:doi,''),doi),
                abstract=coalesce(nullif(:abstract,''),abstract) WHERE id=:id""",
                dict(p, id=match[0]["id"]),
            )
            continue
        i = db.execute(
            "INSERT INTO papers(title,authors,year,doi,abstract) VALUES(:title,:authors,:year,:doi,:abstract)",
            p,
        ).lastrowid
        store_cells(db, i, {str(f["id"]): engine.propose([], f) for f in fields(db)})
        count += 1
    return f"{count} references added, {len(refs) - count} matched"


@app.post("/import")
def ingest(file: UploadFile, target: int | None = None):
    data = file.file.read(60 * 1024 * 1024 + 1)
    if len(data) > 60 * 1024 * 1024:
        raise ValueError("File exceeds 60 MB.")
    name = file.filename or ""
    suffix = Path(name).suffix.lower()
    with database() as db:
        if suffix == ".pdf":
            message = add_pdf(db, data, name, target)
        elif target is not None:
            raise ValueError("Choose a PDF.")
        else:
            message = add_refs(db, sources.references(data, suffix))
    return {"message": message}


@app.post("/demo")
def demo():
    with database() as db:
        if not db.execute("SELECT 1 FROM papers WHERE demo=1").fetchone():
            for name, data in sources.examples():
                add_pdf(db, data, name, demo=True)
    return {"message": "Five synthetic papers loaded"}


@app.delete("/demo")
def clear_demo():
    with database() as db:
        db.execute("DELETE FROM papers WHERE demo=1")
    return {}


@app.delete("/papers/{i}")
def remove(i: int):
    with database() as db:
        db.execute("DELETE FROM papers WHERE id=?", (i,))
    return {}


@app.post("/papers/{i}")
def edit(i: int, body: dict):
    with database() as db:
        paper(db, i)
        params = [
            sources.clean(body.get(k))[:1500]
            for k in ("title", "authors", "year", "doi")
        ]
        if not params[0]:
            raise ValueError("Enter a title.")
        db.execute(
            "UPDATE papers SET title=?,authors=?,year=?,doi=? WHERE id=?", (*params, i)
        )
    return {}


@app.post("/fields")
def new_field(body: dict):
    name = sources.clean(body.get("name"))
    aliases = sources.clean(body.get("aliases"))
    if not name or len(name) > 80 or len(aliases) > 500:
        raise ValueError(
            "Use a short, unique name and up to 500 characters of keywords."
        )
    with database() as db:
        try:
            i = db.execute(
                "INSERT INTO fields(name,aliases) VALUES(?,?)", (name, aliases)
            ).lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("That parameter already exists.")
        for row in db.execute("SELECT id,lines,cells FROM papers"):
            cells = json.loads(row["cells"])
            cells[str(i)] = engine.propose(
                json.loads(row["lines"]), {"name": name, "aliases": aliases}
            )
            store_cells(db, row["id"], cells)
    return {}


@app.delete("/fields/{i}")
def delete_field(i: int):
    with database() as db:
        if len(fields(db)) <= 1:
            raise ValueError("Keep at least one parameter.")
        db.execute("DELETE FROM fields WHERE id=?", (i,))
        for r in db.execute("SELECT id,cells FROM papers"):
            cells = json.loads(r["cells"])
            cells.pop(str(i), None)
            store_cells(db, r["id"], cells)
    return {}


def context(db, i, f):
    p = paper(db, i)
    field = next((k for k in fields(db) if k["id"] == f), None)
    if field is None:
        raise ValueError("Parameter no longer exists.")
    return json.loads(p["lines"]), field, json.loads(p["cells"])


@app.get("/hits/{i}/{f}")
def hits(i: int, f: int, q: str = ""):
    with database() as db:
        lines, field, _cells = context(db, i, f)
        return engine.candidates(lines, field, q[:200].strip() or None)


@app.post("/infer/{i}/{f}")
def suggest(i: int, f: int, body: dict):
    with database() as db:
        lines, field, _ = context(db, i, f)
    matches = engine.candidates(
        lines, field, str(body.get("q", ""))[:200].strip() or None
    )
    model = str(body.get("model", "")).strip()
    if not re.fullmatch(r"[\w./:-]{1,100}", model) or "cloud" in model.lower():
        raise ValueError("Enter an installed local model name.")
    return engine.infer(matches, field, model)


@app.post("/review/{i}/{f}")
def review(i: int, f: int, body: dict):
    with database() as db:
        lines, _field, cells = context(db, i, f)
        status = body.get("status")
        line = body.get("line")
        value = sources.clean(body.get("value"))[:1500]
        note = sources.clean(body.get("note"))[:3000]
        if status not in engine.STATUSES:
            raise ValueError("Select an evidence type.")
        if status == "Missing":
            line, value = None, ""
        elif not value or type(line) is not int or not 0 <= line < len(lines):
            raise ValueError("Select a source passage and enter a value.")
        if status == "Calculated" and not note:
            raise ValueError("Record the calculation in the note.")
        cells[str(f)] = {
            "status": status,
            "line": line,
            "value": value,
            "note": note,
            "reviewed": True,
        }
        store_cells(db, i, cells)
    return {}


@app.get("/page/{i}/{n}")
def page(i: int, n: int, line: int | None = None):
    with database() as db:
        p = paper(db, i)
        if not 1 <= n <= p["pages"]:
            raise ValueError("Invalid page.")
        lines = json.loads(p["lines"])
        box = None
        if line is not None and 0 <= line < len(lines) and lines[line]["page"] == n:
            box = lines[line]["box"]
        return Response(sources.render(p["pdf"], n, box), media_type="image/png")


@app.get("/pdf/{i}")
def pdf(i: int):
    with database() as db:
        p = paper(db, i)
        if not p["pages"]:
            raise ValueError("No PDF attached.")
        return Response(
            p["pdf"],
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="study-{i}.pdf"'},
        )


def state(ids=None):
    papers = []
    with database() as db:
        for row in db.execute(
            "SELECT id,title,authors,year,doi,abstract,pages,lines,cells,demo FROM papers ORDER BY id"
        ):
            if ids is not None and row["id"] not in ids:
                continue
            p = dict(row)
            lines = json.loads(p.pop("lines"))
            p["searchable"] = bool(lines)
            p["cells"] = json.loads(p["cells"])
            for c in p["cells"].values():
                if c["line"] is not None:
                    c.update(lines[c["line"]])
            papers.append(p)
        return {"fields": fields(db), "papers": papers, "statuses": engine.STATUSES}


@app.get("/state")
def library():
    return state()


@app.post("/output/{kind}")
def output(kind: str, body: dict):
    s = state(set(body.get("ids", [])))
    papers, fs = s["papers"], s["fields"]
    if not papers:
        raise ValueError("Select at least one paper.")
    if kind == "xlsx":
        return Response(
            exports.excel(papers, fs),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    if kind == "tex":
        return Response(exports.latex(papers, fs), media_type="text/plain")
    valid = [f["id"] for f in fs]
    group = body.get("group", valid[0])
    if group not in valid:
        raise ValueError("Select a grouping field.")
    if kind == "md":
        return Response(exports.outline(papers, fs, group), media_type="text/plain")
    if kind == "analysis" and all(body.get(k) in valid for k in ("a", "b", "outcome")):
        return engine.insights(papers, body["a"], body["b"], body["outcome"])
    raise ValueError("Check parameters.")


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


app.mount("/web", StaticFiles(directory=WEB), name="web")

if __name__ == "__main__":
    init()
    print("ResearchLens   http://127.0.0.1:8765")
    uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
