# ResearchLens

**Compare research papers and trace each value back to a highlighted PDF passage.**

ResearchLens is a local, single-user literature review app for researchers who use Mendeley or Zotero. It works with searchable PDFs and standard bibliography exports. The initial parameters target wind engineering. Change them for any discipline.

**v0.1.0 · Early release · MIT license**
No subscription or model is required. Download the source and run it on your computer. This repository does not host a live service.

## Start on Windows

1. Install Python 3.12 with the Windows Python launcher.
2. [Download the main branch](https://github.com/abidhasan17/ResearchLens/archive/refs/heads/main.zip), extract the ZIP, then double-click **Start-ResearchLens.bat**. The first run installs dependencies in a project-specific virtual environment.
3. Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in a modern browser. Keep the terminal open. Press Ctrl+C there to stop.
4. Choose **Explore demo** for five synthetic papers, or **Import papers** to start your own collection.

If the launcher is unavailable, open PowerShell in the extracted folder and run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## Start on Linux or macOS

Use Python 3.12 from inside the repository.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Dependency installation needs an internet connection. Standard review features work offline afterwards. After a source update, run the install command again before launching.

## Bring in your library

- **Mendeley Reference Manager** — Choose **File → Export All**, then BibTeX or RIS. See the [Mendeley export guide](https://static.mendeley.com/md-stitch/releases/live/08-exporting-references.8527ec45.html).
- **Zotero** — Export a collection as BibTeX or RIS.
- **ResearchLens** — Select the UTF-8 bibliography file and one or more PDFs. The app processes references first. It ignores file links inside exports. There is no account login, synchronization or write-back.
- The importer checks the first 2,000 characters of page one for a DOI and links a unique matching reference without a PDF. Check every match. For a paper without a reliable DOI, use **Library → Attach PDF** on the metadata record before importing the PDF separately. Remove a duplicate standalone record first if needed. Identical PDF bytes are skipped.
- Searchable PDFs up to 60 MB and 500 pages each are supported. Run OCR separately for scanned pages. Two-column layouts, tables, formulas and hyphenation can interrupt text matching. Page numbers count PDF pages starting at one.

## Review a paper

1. **Parameters** adds a column and searches all indexed papers for its name and comma-separated alternatives. Try “Sampling frequency” with “sampling rate, acquisition frequency”. Removing a parameter deletes its reviews across both collections.
2. **Comparison** shows ranked suggestions based on labels, keywords and lines of text. Open a cell to see the highlighted PDF and original passage. Search for another keyword if needed. Selecting a different passage replaces the suggested value and note. Edit the value, record units or conditions and save.
3. **Insights** compares two conditions and one finding across the visible studies. Open a count in the coverage grid to see the underlying papers. The demo uses swirl ratio, translation speed and peak suction. Its six empty combinations and two disagreements are intentional.
4. **Research map** connects studies by a shared parameter value. Expand groups and open their source passages. **Outline** groups papers for a Markdown literature review draft.
5. **Export** applies the current search and collection. Excel includes a comparison matrix and evidence sheet. The LaTeX fragment includes comparison tables and an evidence appendix. Load the longtable package and use a Unicode-capable engine for international text. Check journal column widths and glyphs before submission.

### How to read a cell

| Type | Meaning |
| --- | --- |
| Reported | Direct statement or match proposed for review |
| Calculated | A reviewer supplied a derived value and a calculation note |
| AI-inferred | An interpretation suggested by a model or labeled by the reviewer |
| Missing | No passage selected. The paper may still contain relevant information |
| Conflicting | Multiple candidate values or unresolved alternatives |

A check mark indicates a saved human review. Each nonmissing cell keeps one source line, page and bounding box. Use notes for other conditions or passages. Saving overwrites the previous review. Automatic matches can be wrong even when the highlighted passage is real.

**Interpretation limits.** The grid uses observed values, trims whitespace and ignores case. Normalize equivalent terms and units manually. Missing and conflicting conditions are excluded. Opposite labels such as “increased” and “decreased” under two matching conditions trigger a flag. Other conditions may differ. Unreviewed suggestions participate. Empty combinations apply only to the filtered collection. They cannot establish a field-wide research gap. The app does not search external literature or validate citations.

### Optional local AI

In a cell, open **Optional AI suggestion** and enter the name of an installed local Ollama model. The app sends up to 12 matching lines and the parameter name to the local Ollama generation endpoint on port 11434. Use a trusted offline model with cloud features disabled for sensitive material. A response must point to one of the candidate lines. Check the value against the original before saving. No API key is required. The integration has automated tests with simulated responses.

## Storage and development

The SQLite database, including copies of papers and reviews, lives in `~/.researchlens/library.db`. On Windows, look in `%USERPROFILE%\.researchlens`. Stop the app before copying that file for backup. Set the `RESEARCHLENS_DB` environment variable to use a separate database path. Protect the database like the original papers. It is unencrypted. Use a trusted computer and trusted inputs. Keep the server on loopback. Do not expose the app to a network.

| File | Responsibility |
| --- | --- |
| `sources.py` | Reference import, PDF indexing, highlighted rendering and fictional sample generation |
| `analysis.py` | Defaults, matching, screening logic and optional local inference |
| `app.py` | API, SQLite persistence and local server |
| `exports.py` | Excel, LaTeX and Markdown |
| `web/` | HTML, CSS and plain JavaScript interface |

To run the tests in an activated development environment, use the following commands.

```sh
python -m pip install -r requirements-dev.txt
python -m unittest -v
```

The tests create isolated temporary libraries. Demo papers are entirely fictional. Keep copyrighted papers and personal library exports out of commits and bug reports. The MIT license covers this project's code. Imported papers retain their own rights.
