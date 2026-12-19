"use strict";
const $ = (s) => document.querySelector(s),
  modal = $("#modal");
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const pages = ["Comparison", "Library", "Insights", "Research map", "Outline"];
let data,
  tab = 0,
  visible = [],
  group,
  axes = [],
  selected,
  hits = [],
  timer,
  version = 0;
const byId = (id) => data.papers.find((p) => p.id === +id);
const field = (id) => data.fields.find((f) => f.id === +id);
const button = (a, t, id = "", cls = "") =>
  `<button type="button" class="${cls}" data-act="${a}" data-id="${id}">${t}</button>`;
const input = (k, t, v = "") =>
  `<label>${t}<input id="${k}" value="${esc(v)}"></label>`;
const choose = (id, val) =>
  `<select aria-label="Parameter" id="${id}">${data.fields.map((f) => `<option value="${f.id}" ${val == f.id ? "selected" : ""}>${esc(f.name)}</option>`).join("")}</select>`;
function toast(s) {
  let el = $("#toast");
  (modal.open ? modal : document.body).append(el);
  el.hidden = false;
  el.textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), 6500);
}
function popup(title, html, wide = false) {
  $("#dialogTitle").textContent = title;
  $("#content").innerHTML = html;
  modal.classList.toggle("wide", wide);
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function closeModal() {
  modal.close();
  selected = null;
}
async function api(
  url,
  body,
  method = body === undefined ? "GET" : "POST",
  raw = false,
) {
  const file = body instanceof FormData;
  const res = await fetch(url, {
    method,
    headers: {
      "X-ResearchLens": "1",
      ...(!file && body ? { "Content-Type": "application/json" } : {}),
    },
    body: file ? body : JSON.stringify(body),
  });
  if (!res.ok) {
    let message = await res.text();
    try {
      message = JSON.parse(message).detail;
    } catch {}
    throw Error(message || "Request failed");
  }
  return raw ? res : res.json();
}
async function refresh() {
  data = await api("/state");
  if (!field(group)) group = data.fields[0].id;
  axes = [1, 2, 6].map((j, i) =>
    field(axes[i])
      ? axes[i]
      : (data.fields[j] || data.fields[i] || data.fields[0]).id,
  );
  await draw();
}
const info = (p) =>
  `<div class="meta">${esc([p.authors, p.year].filter(Boolean).join(" · "))}</div>`;
const ids = () => ({ ids: visible.map((p) => p.id), group });
function intro() {
  return `<div class="intro"><div class="hero"><small>Start a collection</small><div class="big">Compare papers.<br>Check the evidence.</div>
 <p>Bring in your Mendeley or Zotero references and PDFs. Choose what to compare, then follow each value back to its source.</p>
 <div class="actions">${button("import", "Import files", "", "primary")}${button("demo", "Explore demo →")}</div></div>
 <div class="art"><svg viewBox="0 0 400 338" aria-hidden="true">
 <g transform="rotate(-9 170 150)" stroke="#679c8c"><rect x="42" y="41" width="199" height="249" rx="8" fill="#edf8f0"/>
 <path stroke-width="6" d="M65 72h125M65 98h157M65 114h101M65 130h145M65 232h145"/></g>
 <rect x="121" y="32" width="211" height="264" rx="10" fill="#fff" stroke="#5c9486"/>
 <path stroke="#136458" stroke-width="10" d="M147 65h133M147 84h81"/>
 <path stroke="#bad0c9" stroke-width="6" d="M147 111h157M147 128h143M147 145h148M147 162h128M147 213h136M147 230h146M147 247h100"/>
 <circle cx="241" cy="186" r="69" fill="#f9fefb" stroke="#0e514b" stroke-width="10"/>
 <path d="M290 236l59 59" stroke="#0e514b" stroke-width="18" stroke-linecap="round"/>
 <path d="M186 186h110" stroke="#ffdd75" stroke-width="23"/><path d="M193 186h94M204 159h75M206 212h72" stroke="#438478" stroke-width="7"/>
 </svg></div></div>`;
}
async function draw() {
  const rev = ++version;
  const demo = $("#scope").value === "demo",
    q = $("#search").value.toLowerCase().trim();
  visible = data.papers.filter(
    (p) =>
      !!p.demo === demo &&
      [
        p.title,
        p.authors,
        p.year,
        p.doi,
        p.abstract,
        ...Object.values(p.cells).map((c) => c.value),
      ]
        .join(" ")
        .toLowerCase()
        .includes(q),
  );
  $("nav").innerHTML = pages
    .map((t, i) => button("tab", t, i, i === tab ? "selected" : ""))
    .join("");
  $("#title").textContent = pages[tab];
  $("#filter").hidden = !data.papers.length;
  $("#count").textContent = visible.length + " studies in view";
  $("#eyebrow").textContent = demo
    ? "SYNTHETIC DEMO · FICTIONAL DATA"
    : "LOCAL WORKSPACE";
  $("#actions").innerHTML =
    button("fields", "Parameters") +
    (visible.length ? button("export", "Export ↓") : "");
  let v = $("#view");
  if (!visible.length) {
    v.innerHTML = q
      ? `<div class="card">No matches. ${button("reset", "Clear search")}</div>`
      : intro();
    return;
  }
  const banner = demo
    ? `<div class="callout">These examples are fictional and kept separate from your papers. &nbsp; ${button("clear", "Remove demo", "", "link")}</div>`
    : "";
  let html = "";
  if (tab === 0) html = matrix();
  if (tab === 1) html = library();
  if (tab === 2) html = await insights();
  if (tab === 3) html = mapView();
  if (tab === 4) {
    let md = await (await api("/output/md", ids(), "POST", true)).text();
    html = `<div class="row">Group by ${choose("group", group)}${button("download", "Download Markdown", "md")}</div><pre class="card">${esc(md)}</pre>`;
  }
  if (rev === version) v.innerHTML = banner + html;
}
function matrix() {
  let total = visible.length * data.fields.length;
  let checked = visible
    .flatMap((p) => Object.values(p.cells))
    .filter((c) => c.reviewed).length;
  return `<div class="legend"><strong>${checked} / ${total} reviewed</strong> · Open a value to inspect the PDF. All automatic matches need review. Missing means no selected evidence.</div>
 <div class="scroll"><table class="matrix"><thead><tr><th>Study</th>${data.fields.map((f) => `<th>${esc(f.name)}</th>`).join("")}</tr></thead><tbody>${visible
   .map(
     (p) =>
       `<tr><td>${button("metadata", esc(p.title), p.id, "link")}${info(p)}${!p.pages ? button("attach", "Attach PDF", p.id) : !p.searchable ? "OCR needed" : ""}</td>${data.fields
         .map((f) => {
           let c = p.cells[f.id];
           let tone =
             c.status === "Conflicting"
               ? "warn"
               : c.reviewed
                 ? "ok"
                 : !c.value
                   ? "dim"
                   : "";
           return `<td class="cell">${button("inspect", `<span class="val">${esc(c.value || "—")}</span><span class="tag ${tone}">${c.reviewed ? "✓ " : ""}${esc(c.status)}${c.page ? " · p. " + c.page : ""}</span>`, p.id + "-" + f.id)}</td>`;
         })
         .join("")}</tr>`,
   )
   .join("")}</tbody></table></div>`;
}
function library() {
  return visible
    .map(
      (p) =>
        `<div class="card"><div class="top"><div><h3>${esc(p.title)}</h3>${info(p)}${esc(p.doi)}</div><div class="actions">${p.pages ? `<a class="btn" target="_blank" rel="noopener" href="/pdf/${p.id}">PDF · ${p.pages} pp ↗</a>` : button("attach", "Attach PDF", p.id)}${button("metadata", "Edit", p.id)}${button("remove", "Remove", p.id, "danger")}</div></div>${p.abstract ? `<details><summary>Abstract</summary>${esc(p.abstract)}</details>` : ""}${p.pages && !p.searchable ? '<div class="callout">No searchable text. Run OCR on the original and reimport.</div>' : ""}</div>`,
    )
    .join("");
}
async function insights() {
  const [a, b, outcome] = axes;
  let intro = `<div class="row"><label>First condition${choose("axis0", a)}</label><label>Second condition${choose("axis1", b)}</label><label>Finding${choose("axis2", outcome)}</label></div>`;
  if (new Set(axes).size < 3)
    return intro + "Choose three different parameters.";
  const r = await api("/output/analysis", { ...ids(), a, b, outcome });
  const pair = (x, y) => `<strong>${esc(x)} &nbsp; × &nbsp; ${esc(y)}</strong>`;
  return (
    intro +
    `<p class="hint">Based on the filtered studies, including unreviewed suggestions. Missing and conflicting values are excluded from matching. Values must use consistent units and wording.</p>
 <div class="grid"><div class="card"><small>Observed pairs</small><h2>${r.groups.length}</h2></div><div class="card"><small>Unobserved pairs</small><h2>${r.total}</h2></div><div class="card"><small>Possible disagreements</small><h2>${r.conflicts.length}</h2></div></div>
 ${coverage(r, a, b)}<div class="card"><h3>Opposing findings to check</h3><p class="hint">Matches simple opposing labels such as increased and decreased, or yes and no. Other conditions may differ.</p>
 ${r.conflicts.map(([x, y, items]) => `<div>${pair(x, y)}${items.map(([id, v]) => button("inspect", esc(byId(id).title) + " · " + esc(v || "Missing"), id + "-" + outcome, "node")).join("")}</div>`).join("<hr>") || "No opposite labels detected."}</div>
 <div class="card"><h3>Combinations absent from this collection</h3><p class="hint">Up to 100 combinations of observed values. Check feasibility and wider literature before claiming a gap.</p>
 ${r.gaps.map(([x, y]) => `<div class="tag">${pair(x, y)}</div>`).join(" ") || "No missing combinations identified."}</div>`
  );
}
function mapView() {
  let groups = new Map();
  for (let p of visible) {
    let c = p.cells[group],
      k =
        c.status === "Conflicting"
          ? "Conflicting"
          : c.value.trim().toLowerCase() || "Missing";
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(p);
  }
  return `<div class="row">Connect by ${choose("group", group)}<span class="hint">Shared values include suggestions. Open a study to review its evidence.</span></div>
 <div class="grid">${[...groups]
   .map(
     ([
       label,
       ps,
     ]) => `<div class="card"><small>${ps.length} of ${visible.length} studies</small><h3>${esc(label)}</h3><div class="bar" style="width:${(ps.length / visible.length) * 100}%"></div>
 <details open><summary>Linked papers</summary><div class="branch">${ps.map((p) => button("inspect", esc(p.title) + info(p), p.id + "-" + group, "node")).join("")}</div></details></div>`,
   )
   .join("")}</div>`;
}
function importBox(target = "") {
  popup(
    target ? "Attach a PDF" : "Import papers",
    `<p>${target ? esc(byId(target).title) : "In Mendeley Reference Manager, use File → Export All and choose BibTeX or RIS. Zotero exports in those formats work too."}</p>
 <div class="drop" id="drop"><strong>Drop ${target ? "a PDF" : "files"} here or choose below</strong><input aria-label="Select files" id="files" type="file" ${target ? 'accept=".pdf"' : 'multiple accept=".pdf,.ris,.bib"'}></div>
 <p class="hint">${target ? "Check that the document belongs to this reference." : "Import references and PDFs together or separately. A unique DOI match links a PDF to a reference. Otherwise attach from Library. Bibliography files contain metadata only."} Up to 60 MB per file.</p><div id="progress"></div>`,
  );
  const drop = $("#drop");
  drop.ondragover = (e) => e.preventDefault();
  drop.ondrop = (e) => {
    e.preventDefault();
    upload(e.dataTransfer.files, target).catch(report);
  };
  $("#files").onchange = (e) => upload(e.target.files, target).catch(report);
}
let busy = false;
async function upload(files, target) {
  if (busy) return;
  const list = [...files].sort(
    (a, b) => Number(/\.pdf$/i.test(a.name)) - Number(/\.pdf$/i.test(b.name)),
  );
  if (!list.length) return;
  if (target && list.length > 1) throw Error("Choose just one PDF.");
  const progress = $("#progress");
  busy = true;
  let messages = [];
  try {
    for (let [index, file] of list.entries()) {
      progress.textContent = `Indexing ${index + 1} / ${list.length} · ${file.name}`;
      let fd = new FormData();
      fd.append("file", file);
      try {
        let r = await api("/import" + (target ? "?target=" + target : ""), fd);
        messages.push(file.name + " — " + r.message);
      } catch (err) {
        messages.push(file.name + " — " + err.message);
      }
    }
    $("#scope").value = "real";
    $("#search").value = "";
    await refresh();
    if (progress.isConnected) {
      progress.innerHTML =
        messages.map((m) => `<p>${esc(m)}</p>`).join("") +
        button("close", "Done", "", "primary");
    } else toast(messages.join("\n"));
  } finally {
    busy = false;
  }
}
function metadata(p) {
  popup(
    "Study details",
    input("pTitle", "Title", p.title) +
      input("pAuthors", "Authors", p.authors) +
      input("pYear", "Year", p.year) +
      input("pDOI", "DOI", p.doi) +
      button("saveMeta", "Save details", p.id, "primary"),
  );
}
function parameters() {
  popup(
    "Comparison parameters",
    `<p class="hint">Parameters apply to all studies, including the demo. Add a name and optional phrases to search every indexed paper.</p>
 ${input("fName", "Parameter name")}${input("fKeys", "Other terms, separated by commas")}${button("addField", "Add parameter", "", "primary")}<hr>
 ${data.fields.map((f) => `<div class="top"><strong>${esc(f.name)}</strong>${button("dropField", "Remove", f.id, "danger")}</div><p class="hint">${esc(f.aliases)}</p>`).join("")}`,
  );
}
async function inspect(code) {
  const [i, f] = code.split("-").map(Number),
    p = byId(i),
    c = p.cells[f];
  if (!p.pages) return importBox(i);
  selected = { i, f, line: c.line, page: c.page || 1, text: c.text };
  popup(
    field(f).name,
    `<div class="split"><div><h3>${esc(p.title)}</h3><p class="hint">${c.reviewed ? "Reviewed entry" : "Unreviewed suggestion. Confirm it against the PDF before citing."}</p>
 <div id="source"></div>
 ${input("val", "Comparison value", c.value)}
 <label>Evidence type<select id="status">${data.statuses.map((s) => `<option ${c.status === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
 <label>Notes or calculation<textarea id="note">${esc(c.note)}</textarea></label>
 ${button("save", "Save review", "", "primary")}
 <hr><div class="row"><input type="search" id="q" placeholder="Search for another passage" aria-label="Find text in PDF">${button("find", "Find")}</div>
 <div id="hits" class="hits"></div>
 <details><summary>Optional AI suggestion</summary><p class="hint">Sends up to 12 matching lines to Ollama on this computer. Use only an installed offline model you trust. Suggestions require verification.</p>
 ${input("model", "Installed local model")}${button("ai", "Suggest from matches")}</details>
 </div><div class="preview"><div class="row">${button("prev", "←")}<span id="pageNo"></span>${button("next", "→")}<a class="btn" id="openPdf" target="_blank" rel="noopener">Original PDF ↗</a></div>
 <img id="preview" alt="PDF page with selected evidence highlighted"></div></div>`,
    true,
  );
  $("#q").onkeydown = (e) => {
    if (e.key === "Enter") find().catch(report);
  };
  preview();
  await find();
}
function preview() {
  const { i, page, line, text } = selected;
  $("#source").innerHTML = text
    ? `<blockquote>${esc(text)}</blockquote>`
    : "<p class='hint'>Choose a match below to link a passage.</p>";
  $("#pageNo").textContent = `${page} / ${byId(i).pages}`;
  $("#preview").src =
    `/page/${i}/${page}` + (line === null ? "" : "?line=" + line);
  $("#openPdf").href = `/pdf/${i}#page=${page}`;
}
async function find() {
  let current = selected;
  const { i, f } = current;
  const q = $("#q").value;
  const matches = await api(`/hits/${i}/${f}?q=${encodeURIComponent(q)}`);
  if (selected !== current || !$("#q") || q !== $("#q").value) return;
  hits = matches;
  showHits();
}
function showHits() {
  $("#hits").innerHTML =
    hits
      .map((h, j) =>
        button(
          "pick",
          "p. " + h.page + " · " + esc(h.text),
          j,
          "hit " + (selected.line === h.line ? "active" : ""),
        ),
      )
      .join("") ||
    "<p class='hint'>No matching lines. Try a shorter keyword or check for scanned pages.</p>";
}
function pick(h) {
  Object.assign(selected, { page: h.page, line: h.line, text: h.text });
  $("#val").value = h.value;
  $("#status").value = h.status || "Reported";
  $("#note").value = h.note || "";
  showHits();
  preview();
}
async function act(a, id, b) {
  if (a === "pair") pairStudies(+id);
  if (a === "close") closeModal();
  if (a === "import") importBox();
  if (a === "attach") importBox(id);
  if (a === "tab") {
    tab = +id;
    await draw();
  }
  if (a === "reset") {
    $("#search").value = "";
    await draw();
  }
  if (a === "demo") {
    await api("/demo", {});
    $("#scope").value = "demo";
    $("#search").value = "";
    tab = 0;
    await refresh();
  }
  if (
    a === "clear" &&
    confirm("Remove only the synthetic studies and their reviews?")
  ) {
    await api("/demo", undefined, "DELETE");
    $("#scope").value = "real";
    await refresh();
  }
  if (a === "fields") parameters();
  if (a === "addField") {
    await api("/fields", {
      name: $("#fName").value,
      aliases: $("#fKeys").value,
    });
    await refresh();
    parameters();
  }
  if (
    a === "dropField" &&
    confirm("Remove this parameter and its reviews from every paper?")
  ) {
    await api("/fields/" + id, undefined, "DELETE");
    await refresh();
    parameters();
  }
  if (a === "metadata") metadata(byId(id));
  if (a === "saveMeta") {
    await api("/papers/" + id, {
      title: $("#pTitle").value,
      authors: $("#pAuthors").value,
      year: $("#pYear").value,
      doi: $("#pDOI").value,
    });
    closeModal();
    await refresh();
  }
  if (
    a === "remove" &&
    confirm(
      "Remove this entry, stored PDF and reviews from ResearchLens? Your original file is unaffected.",
    )
  ) {
    await api("/papers/" + id, undefined, "DELETE");
    await refresh();
  }
  if (a === "inspect") await inspect(id);
  if (a === "find") await find();
  if (a === "pick") pick(hits[+id]);
  if (a === "prev" || a === "next") {
    selected.page = Math.min(
      byId(selected.i).pages,
      Math.max(1, selected.page + (a === "prev" ? -1 : 1)),
    );
    preview();
  }
  if (a === "ai") {
    let current = selected;
    const { i, f } = current;
    b.disabled = true;
    b.textContent = "Checking evidence…";
    try {
      let result = await api(`/infer/${i}/${f}`, {
        model: $("#model").value,
        q: $("#q").value,
      });
      if (selected !== current) return;
      let h = hits.find((h) => h.line === result.line);
      if (!h) throw Error("Refresh matches and try again.");
      pick({ ...h, ...result });
    } finally {
      b.disabled = false;
      b.textContent = "Suggest from matches";
    }
  }
  if (a === "save") {
    const { i, f, line } = selected;
    await api(`/review/${i}/${f}`, {
      line,
      value: $("#val").value,
      status: $("#status").value,
      note: $("#note").value,
    });
    closeModal();
    await refresh();
    toast("Review saved locally.");
  }
  if (a === "export")
    popup(
      "Export current view",
      `<p>Includes ${visible.length} studies matching your filters. Unreviewed suggestions are marked [check].</p><div class="actions">${button("download", "Excel · .xlsx", "xlsx", "primary")}${button("download", "LaTeX · .tex", "tex")}${button("download", "Outline · .md", "md")}</div><p class="hint">The workbook includes comparison and evidence sheets. Use the Outline tab to choose how to group the Markdown file.</p>`,
    );
  if (a === "download") {
    let res = await api("/output/" + id, ids(), "POST", true),
      link = document.createElement("a");
    link.href = URL.createObjectURL(await res.blob());
    link.download =
      "ResearchLens" + ($("#scope").value === "demo" ? "-demo" : "") + "." + id;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }
  if (a === "help")
    popup(
      "Review guide",
      `<h3>1 · Build your collection</h3><p>Import a Mendeley or Zotero export and attach searchable PDFs. Check the DOI and title of each match. Synthetic examples stay separate.</p>
 <h3>2 · Define your comparison</h3><p>Add parameters and synonyms. The local matcher looks for labels and matching lines. Open each cell to verify or replace the evidence. A check mark means you saved a review.</p>
 <h3>3 · Assess the evidence</h3><p>Use Reported for a direct statement, Calculated for a derived value with working, AI-inferred for a model interpretation, Conflicting for unresolved alternatives, or Missing if no evidence was selected.</p>
 <h3>4 · Synthesize</h3><p>Use consistent units and short labels. Insights flags simple opposite directions under two matched conditions. This is a screening aid. Review other variables and check the original papers before drawing conclusions.</p>${button("demo", "Explore synthetic demo")}`,
    );
}
function report(e) {
  toast(e.message || "Something went wrong.");
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  if (b.dataset.act === "demo") closeModal();
  act(b.dataset.act, b.dataset.id, b).catch(report);
});
$("#search").oninput = () => draw().catch(report);
document.addEventListener("change", (e) => {
  let id = e.target.id;
  if (id === "scope") $("#search").value = "";
  else if (id === "group") group = +e.target.value;
  else if (id.startsWith("axis")) axes[+id.slice(-1)] = +e.target.value;
  else return;
  draw().catch(report);
});
refresh().catch(report);

// Render the intersections of two fields, retaining links to evidence.
let mapCells = [];
function coverage(results, a, b) {
  mapCells = results.groups;
  const xs = [...new Set(mapCells.map((row) => row[0]))].sort();
  const ys = [...new Set(mapCells.map((row) => row[1]))].sort();
  if (!mapCells.length) return "";
  if (xs.length * ys.length > 625)
    return '<p class="hint">Narrow the search to show a coverage grid of at most 625 combinations.</p>';
  const index = new Map(
    mapCells.map(([x, y], i) => [JSON.stringify([x, y]), i]),
  );
  return `<h3>Coverage by study count</h3><div class="scroll"><table class="heat"><thead><tr><th>${esc(field(a).name)} ↓ / ${esc(field(b).name)} →</th>${ys.map((y) => `<th>${esc(y)}</th>`).join("")}</tr></thead><tbody>
 ${xs
   .map(
     (x) =>
       `<tr><td>${esc(x)}</td>${ys
         .map((y) => {
           const k = index.get(JSON.stringify([x, y]));
           let n = k === undefined ? 0 : mapCells[k][2].length;
           return `<td>${n ? button("pair", String(n), k, n > 1 ? "primary" : "selected") : "·"}</td>`;
         })
         .join("")}</tr>`,
   )
   .join("")}</tbody></table></div>`;
}
function pairStudies(k) {
  const [x, y, papers] = mapCells[k];
  popup(
    "Studies in this combination",
    `<h3>${esc(x)} × ${esc(y)}</h3>${papers.map(([id, val]) => button("inspect", esc(byId(id).title) + " · " + esc(val || "Missing"), id + "-" + axes[2], "node")).join("")}`,
  );
}
