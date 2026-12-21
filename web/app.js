"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
if (window.pdfjsLib) pdfjsLib.GlobalWorkerOptions.workerSrc =
  "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";

/* ---------- tabs + backend ---------- */
$$("#tabs button").forEach(b => b.onclick = () => {
  $$("#tabs button").forEach(x => x.classList.toggle("active", x === b));
  $$(".tab").forEach(t => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
});
const DEFAULT_BACKEND = "https://docufusion-api-c8365.containers.snapdeploy.app";
const backend = () => (localStorage.getItem("docufusion-backend") || DEFAULT_BACKEND).replace(/\/$/, "");
$("#backend-url").value = backend();
async function checkBackend() {
  try {
    const r = await fetch(backend() + "/api/health");
    const h = await r.json();
    $("#backend-status").textContent = `backend: online · AI ${h.ai_configured ? "Gemini ready" : "no key (local fallback)"} · OCR ${h.ocr_available ? "ready" : "n/a"}`;
    $("#backend-detail").textContent = JSON.stringify(h);
    return h;
  } catch {
    $("#backend-status").textContent = "backend: offline (in-browser features still work)";
    $("#backend-detail").textContent = "Could not reach " + backend() + " — start the backend or set its URL.";
    return null;
  }
}
$("#backend-save").onclick = () => { localStorage.setItem("docufusion-backend", $("#backend-url").value.trim()); checkBackend(); };
checkBackend();

function download(bytes, name, type = "application/pdf") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
async function backendFetch(path, options = {}) {
  // Free-tier containers sleep; the host may answer with a wake-up HTML page.
  // Poll health until the app itself responds, then retry the real request.
  for (let attempt = 0; attempt < 4; attempt++) {
    const r = await fetch(backend() + path, options);
    const type = r.headers.get("content-type") || "";
    if (!type.includes("text/html")) return r;
    const peek = await r.clone().text().catch(() => "");
    if (!/waking up/i.test(peek)) return r;
    for (let i = 0; i < 18; i++) {
      await new Promise(res => setTimeout(res, 5000));
      try { const h = await fetch(backend() + "/api/health");
            if ((h.headers.get("content-type") || "").includes("json")) break; } catch {}
    }
  }
  return fetch(backend() + path, options);
}
async function backendFile(path, form, outName) {
  const r = await backendFetch(path, { method: "POST", body: form });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || ("HTTP " + r.status));
  const blob = await r.blob();
  download(await blob.arrayBuffer(), outName, blob.type);
  return r;
}
const pdfForm = (extra = {}) => {
  const f = new FormData();
  f.append("file", new Blob([state.pdfBytes], { type: "application/pdf" }), state.pdfName);
  Object.entries(extra).forEach(([k, v]) => f.append(k, v));
  return f;
};

/* ---------- PDF studio (pdf.js render + pdf-lib editing) ---------- */
const state = { pdfBytes: null, pdfName: "document.pdf", doc: null, page: 1, pages: 0,
                scale: 1.2, tool: null, strokes: [], highlights: [], texts: [], signPng: null };
const { PDFDocument, rgb, StandardFonts, degrees } = window.PDFLib || {};

async function loadPdf(bytes, name) {
  state.pdfBytes = bytes; state.pdfName = name || state.pdfName; state.page = 1;
  state.strokes = []; state.highlights = []; state.texts = [];
  state.doc = await pdfjsLib.getDocument({ data: bytes.slice() }).promise;
  state.pages = state.doc.numPages;
  $("#pdf-download").disabled = false;
  $("#pdf-info").textContent = `${state.pdfName} · ${state.pages} page(s)`;
  await renderThumbs(); await renderPage();
}
$("#pdf-file").onchange = async (e) => { const f = e.target.files[0]; if (f) loadPdf(new Uint8Array(await f.arrayBuffer()), f.name); };

async function renderThumbs() {
  const box = $("#thumbs"); box.innerHTML = "";
  for (let i = 1; i <= state.pages; i++) {
    const page = await state.doc.getPage(i);
    const vp = page.getViewport({ scale: 0.22 });
    const c = document.createElement("canvas"); c.width = vp.width; c.height = vp.height;
    c.title = "Page " + i; if (i === state.page) c.className = "current";
    c.onclick = () => { state.page = i; renderPage(); renderThumbs(); };
    box.appendChild(c);
    await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
  }
}
async function renderPage() {
  if (!state.doc) return;
  const page = await state.doc.getPage(state.page);
  const vp = page.getViewport({ scale: state.scale });
  const c = $("#page-canvas"), o = $("#overlay-canvas");
  c.width = o.width = vp.width; c.height = o.height = vp.height;
  o.style.width = c.style.width = vp.width + "px"; o.style.height = c.style.height = vp.height + "px";
  await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
  $("#page-label").textContent = `Page ${state.page} / ${state.pages}`;
  const tc = await page.getTextContent();
  const ul = $("#page-text"); ul.innerHTML = "";
  tc.items.filter(i => i.str.trim()).slice(0, 120).forEach(item => {
    const li = document.createElement("li"); li.textContent = item.str;
    li.onclick = () => { $("#find-text").value = item.str; $("#replace-text").focus(); };
    ul.appendChild(li);
  });
  drawOverlay();
}
$("#prev-page").onclick = () => { if (state.page > 1) { state.page--; renderPage(); renderThumbs(); } };
$("#next-page").onclick = () => { if (state.page < state.pages) { state.page++; renderPage(); renderThumbs(); } };
$("#zoom").oninput = (e) => { state.scale = e.target.value / 100; renderPage(); };

function drawOverlay() {
  const o = $("#overlay-canvas"), ctx = o.getContext("2d");
  ctx.clearRect(0, 0, o.width, o.height);
  const k = state.scale;
  state.highlights.filter(h => h.page === state.page).forEach(h => {
    ctx.fillStyle = "rgba(255,212,0,.45)"; ctx.fillRect(h.x * k, h.y * k, h.w * k, h.h * k);
  });
  ctx.strokeStyle = "#d33"; ctx.lineWidth = 2;
  state.strokes.filter(s => s.page === state.page).forEach(s => {
    ctx.beginPath(); s.points.forEach((p, i) => i ? ctx.lineTo(p[0] * k, p[1] * k) : ctx.moveTo(p[0] * k, p[1] * k)); ctx.stroke();
  });
  ctx.fillStyle = "#111"; ctx.font = `${14 * k}px sans-serif`;
  state.texts.filter(t => t.page === state.page).forEach(t => ctx.fillText(t.text, t.x * k, t.y * k));
}
/* overlay interaction: coordinates stored in PDF points (top-left origin) */
let drag = null;
const overlayPos = (e) => { const r = $("#overlay-canvas").getBoundingClientRect();
  return [(e.clientX - r.left) / state.scale, (e.clientY - r.top) / state.scale]; };
$("#overlay-canvas").addEventListener("pointerdown", async (e) => {
  if (!state.doc) return;
  const [x, y] = overlayPos(e);
  if (state.tool === "text") {
    const text = prompt("Text to insert:"); if (text) { state.texts.push({ page: state.page, x, y, text, size: 14 }); drawOverlay(); }
  } else if (state.tool === "sign" && state.signPng) {
    await stampSignature(x, y); state.tool = null;
  } else if (state.tool === "draw") { drag = { points: [[x, y]] }; }
  else if (state.tool === "highlight") { drag = { x, y }; }
});
$("#overlay-canvas").addEventListener("pointermove", (e) => {
  if (!drag) return; const [x, y] = overlayPos(e);
  if (state.tool === "draw") { drag.points.push([x, y]);
    state.strokes = state.strokes.filter(s => s !== drag.stroke);
    drag.stroke = { page: state.page, points: drag.points }; state.strokes.push(drag.stroke); drawOverlay(); }
});
$("#overlay-canvas").addEventListener("pointerup", (e) => {
  if (!drag) return; const [x, y] = overlayPos(e);
  if (state.tool === "highlight") {
    state.highlights.push({ page: state.page, x: Math.min(drag.x, x), y: Math.min(drag.y, y),
                            w: Math.abs(x - drag.x), h: Math.abs(y - drag.y) });
    drawOverlay();
  }
  drag = null;
});
const setTool = (t) => { state.tool = state.tool === t ? null : t;
  $("#pdf-info").textContent = state.tool ? `Tool: ${t} — click/drag on the page.` : "Tool off."; };
$("#tool-text").onclick = () => setTool("text");
$("#tool-highlight").onclick = () => setTool("highlight");
$("#tool-draw").onclick = () => setTool("draw");

async function editedBytes() {
  const doc = await PDFDocument.load(state.pdfBytes);
  const font = await doc.embedFont(StandardFonts.Helvetica);
  for (const t of state.texts) {
    const p = doc.getPage(t.page - 1);
    p.drawText(t.text, { x: t.x, y: p.getHeight() - t.y, size: t.size, font, color: rgb(0.05, 0.05, 0.05) });
  }
  for (const h of state.highlights) {
    const p = doc.getPage(h.page - 1);
    p.drawRectangle({ x: h.x, y: p.getHeight() - h.y - h.h, width: h.w, height: h.h, color: rgb(1, 0.85, 0), opacity: 0.4 });
  }
  for (const s of state.strokes) {
    const p = doc.getPage(s.page - 1), H = p.getHeight();
    for (let i = 1; i < s.points.length; i++)
      p.drawLine({ start: { x: s.points[i - 1][0], y: H - s.points[i - 1][1] },
                   end: { x: s.points[i][0], y: H - s.points[i][1] }, thickness: 1.8, color: rgb(0.85, 0.15, 0.15) });
  }
  return doc.save();
}
$("#pdf-download").onclick = async () => download(await editedBytes(), state.pdfName.replace(/\.pdf$/i, "") + "-edited.pdf");

async function mutate(fn, msg) {
  if (!state.pdfBytes) return alert("Open a PDF first.");
  const doc = await PDFDocument.load(await editedBytes());
  await fn(doc);
  await loadPdf(await doc.save(), state.pdfName);
  if (msg) $("#pdf-info").textContent = msg;
}
$$("[data-pageop]").forEach(b => b.onclick = () => mutate(async (doc) => {
  const i = state.page - 1;
  if (b.dataset.pageop === "delete") { if (doc.getPageCount() === 1) return alert("Cannot delete the only page."); doc.removePage(i); state.page = Math.max(1, i); }
  if (b.dataset.pageop === "duplicate") { const [copy] = await doc.copyPages(doc, [i]); doc.insertPage(i + 1, copy); }
  if (b.dataset.pageop === "rotate") { const p = doc.getPage(i); p.setRotation(degrees((p.getRotation().angle + 90) % 360)); }
  if (b.dataset.pageop === "blank") { const s = doc.getPage(i).getSize(); doc.insertPage(i + 1, [s.width, s.height]); }
}));
$("#pdf-extract").onclick = () => mutate(async (doc) => {
  const out = await PDFDocument.create();
  const [p] = await out.copyPages(doc, [state.page - 1]); out.addPage(p);
  download(await out.save(), `page-${state.page}.pdf`);
  throw new Error("extract-only"); // keep current doc open
}).catch(e => { if (e.message !== "extract-only") alert(e.message); });
$("#pdf-merge-file").onchange = async (e) => {
  const f = e.target.files[0]; if (!f || !state.pdfBytes) return alert("Open a PDF first, then merge.");
  const other = await PDFDocument.load(await f.arrayBuffer());
  await mutate(async (doc) => { (await doc.copyPages(other, other.getPageIndices())).forEach(p => doc.addPage(p)); }, "Merged " + f.name);
};
$("#pdf-watermark").onclick = async () => {
  const text = prompt("Watermark text:", "DRAFT"); if (!text) return;
  await mutate(async (doc) => {
    const font = await doc.embedFont(StandardFonts.HelveticaBold);
    doc.getPages().forEach(p => p.drawText(text, { x: p.getWidth() * 0.18, y: p.getHeight() * 0.45,
      size: 54, font, color: rgb(0.55, 0.55, 0.55), opacity: 0.22, rotate: degrees(32) }));
  }, "Watermark added.");
};
$("#pdf-numbers").onclick = () => mutate(async (doc) => {
  const font = await doc.embedFont(StandardFonts.Helvetica);
  doc.getPages().forEach((p, i) => { const label = `Page ${i + 1} of ${doc.getPageCount()}`;
    p.drawText(label, { x: (p.getWidth() - font.widthOfTextAtSize(label, 10)) / 2, y: 24, size: 10, font, color: rgb(0.3, 0.3, 0.3) }); });
}, "Page numbers added.");

/* backend-backed PDF operations */
async function backendPdf(path, extra, outName, doneMsg) {
  if (!state.pdfBytes) return alert("Open a PDF first.");
  try { await backendFile(path, pdfForm(extra), outName); $("#pdf-info").textContent = doneMsg; }
  catch (e) { alert("Backend operation failed: " + e.message + "\n(Is the backend running? See Settings.)"); }
}
$("#pdf-replace").onclick = () => backendPdf("/api/pdf/replace-text",
  { find: $("#find-text").value, replace: $("#replace-text").value },
  "edited.pdf", "Replaced — underlying text removed by the backend engine, not covered.");
$("#pdf-redact").onclick = () => backendPdf("/api/pdf/redact", { terms: $("#find-text").value },
  "redacted.pdf", "Redacted permanently (content removed from the file).");
$("#pdf-split").onclick = () => backendPdf("/api/pdf/split", {}, "pages.zip", "Split into per-page PDFs (zip).");
$("#pdf-encrypt").onclick = () => { const pw = prompt("Set a password for this PDF:");
  if (pw) backendPdf("/api/pdf/encrypt", { user_password: pw }, "protected.pdf", "Password-protected (AES-256)."); };
$("#pdf-search-btn").onclick = async () => {
  if (!state.doc) return; const q = $("#pdf-search").value.toLowerCase(); let hits = 0;
  for (let i = 1; i <= state.pages; i++) {
    const tc = await (await state.doc.getPage(i)).getTextContent();
    hits += tc.items.filter(it => it.str.toLowerCase().includes(q)).length;
  }
  $("#pdf-info").textContent = `"${$("#pdf-search").value}": ${hits} matching text item(s) across ${state.pages} page(s).`;
};

/* signature */
const signCanvas = $("#sign-canvas"), sctx = signCanvas.getContext("2d");
sctx.lineWidth = 2.4; sctx.lineCap = "round"; let signing = false;
signCanvas.addEventListener("pointerdown", e => { signing = true; sctx.beginPath(); sctx.moveTo(e.offsetX, e.offsetY); });
signCanvas.addEventListener("pointermove", e => { if (signing) { sctx.lineTo(e.offsetX, e.offsetY); sctx.stroke(); } });
signCanvas.addEventListener("pointerup", () => signing = false);
$("#tool-sign").onclick = () => { if (!state.pdfBytes) return alert("Open a PDF first."); $("#sign-modal").hidden = false; };
$("#sign-clear").onclick = () => sctx.clearRect(0, 0, signCanvas.width, signCanvas.height);
$("#sign-cancel").onclick = () => $("#sign-modal").hidden = true;
$("#sign-apply").onclick = () => {
  signCanvas.toBlob(async (blob) => { state.signPng = new Uint8Array(await blob.arrayBuffer());
    $("#sign-modal").hidden = true; state.tool = "sign";
    $("#pdf-info").textContent = "Click where the signature should go."; });
};
async function stampSignature(x, y) {
  await mutate(async (doc) => {
    const img = await doc.embedPng(state.signPng);
    const p = doc.getPage(state.page - 1);
    p.drawImage(img, { x, y: p.getHeight() - y - 52, width: 150, height: 52 });
  }, "Signature placed (visual stamp).");
}

/* ---------- Writer ---------- */
const editor = $("#editor");
editor.innerHTML = localStorage.getItem("docufusion-draft") || editor.innerHTML;
function writerStats() {
  const text = editor.innerText.trim();
  const words = text ? text.split(/\s+/).length : 0;
  $("#w-stats").textContent = `${words} words · ${text.length} characters · autosaved`;
  localStorage.setItem("docufusion-draft", editor.innerHTML);
}
editor.addEventListener("input", writerStats); writerStats();
$$("[data-cmd]").forEach(b => b.onclick = () => { document.execCommand(b.dataset.cmd); editor.focus(); writerStats(); });
$("#w-style").onchange = (e) => { document.execCommand("formatBlock", false, e.target.value); editor.focus(); };
$("#w-color").oninput = (e) => document.execCommand("foreColor", false, e.target.value);
$("#w-link").onclick = () => { const u = prompt("Link URL:"); if (u) document.execCommand("createLink", false, u); };
$("#w-table").onclick = () => {
  const rows = +prompt("Rows:", 3), cols = +prompt("Columns:", 3); if (!rows || !cols) return;
  let html = "<table>" + Array.from({ length: rows }, () =>
    "<tr>" + "<td>cell</td>".repeat(cols) + "</tr>").join("") + "</table><p></p>";
  document.execCommand("insertHTML", false, html); writerStats();
};
$("#w-image").onchange = (e) => { const f = e.target.files[0]; if (!f) return;
  const r = new FileReader(); r.onload = () => document.execCommand("insertImage", false, r.result); r.readAsDataURL(f); };
$("#w-pagebreak").onclick = () => document.execCommand("insertHTML", false, '<hr style="page-break-after:always"><p></p>');
$("#w-toc").onclick = () => {
  const heads = $$("#editor h1,#editor h2,#editor h3").map(h =>
    `<li style="margin-left:${(h.tagName[1] - 1) * 18}px">${h.innerText}</li>`).join("");
  document.execCommand("insertHTML", false, `<h2>Contents</h2><ul>${heads || "<li>(add headings first)</li>"}</ul>`);
  writerStats();
};
$("#w-find-replace").onclick = () => {
  const find = $("#w-find").value; if (!find) return;
  const before = editor.innerHTML;
  editor.innerHTML = before.split(find).join($("#w-replace").value);
  $("#w-stats").textContent = `Replaced occurrences of "${find}".`; writerStats();
};
$("#w-open").onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  if (f.name.endsWith(".docx") && window.mammoth) {
    const { value } = await mammoth.convertToHtml({ arrayBuffer: await f.arrayBuffer() });
    editor.innerHTML = value;
  } else if (f.name.endsWith(".html") || f.name.endsWith(".htm")) editor.innerHTML = await f.text();
  else editor.innerHTML = (await f.text()).split(/\n\n+/).map(p => `<p>${p.replace(/</g, "&lt;")}</p>`).join("");
  writerStats();
};
$("#w-snapshot").onclick = () => {
  const versions = JSON.parse(localStorage.getItem("docufusion-versions") || "[]");
  versions.push({ at: new Date().toISOString(), html: editor.innerHTML });
  localStorage.setItem("docufusion-versions", JSON.stringify(versions.slice(-20)));
  refreshVersions(); alert("Version snapshot saved (" + versions.length + " total).");
};
function refreshVersions() {
  const versions = JSON.parse(localStorage.getItem("docufusion-versions") || "[]");
  $("#w-versions").innerHTML = '<option value="">Versions…</option>' +
    versions.map((v, i) => `<option value="${i}">${v.at.slice(0, 16).replace("T", " ")}</option>`).join("");
}
refreshVersions();
$("#w-versions").onchange = (e) => {
  const versions = JSON.parse(localStorage.getItem("docufusion-versions") || "[]");
  if (versions[e.target.value]) { editor.innerHTML = versions[e.target.value].html; writerStats(); }
};
$$("[data-export]").forEach(b => b.onclick = async () => {
  const kind = b.dataset.export;
  if (kind === "html") return download(new TextEncoder().encode(
    `<!doctype html><html><head><meta charset="utf-8"><title>Document</title></head><body>${editor.innerHTML}</body></html>`),
    "document.html", "text/html");
  if (kind === "txt") return download(new TextEncoder().encode(editor.innerText), "document.txt", "text/plain");
  if (kind === "md") return download(new TextEncoder().encode(
    editor.innerHTML.replace(/<h1[^>]*>(.*?)<\/h1>/gi, "# $1\n").replace(/<h2[^>]*>(.*?)<\/h2>/gi, "## $1\n")
      .replace(/<h3[^>]*>(.*?)<\/h3>/gi, "### $1\n").replace(/<li[^>]*>(.*?)<\/li>/gi, "- $1\n")
      .replace(/<[^>]+>/g, "").replace(/\n{3,}/g, "\n\n")), "document.md", "text/markdown");
  const form = new FormData();
  form.append("file", new Blob([editor.innerHTML], { type: "text/html" }), "document.html");
  form.append("target", kind);
  try { await backendFile("/api/convert", form, "document." + kind); }
  catch (e) { alert("Export failed: " + e.message); }
});

/* ---------- Convert / OCR ---------- */
let convFile = null, ocrFile = null;
$("#conv-file").onchange = (e) => { convFile = e.target.files[0]; $("#conv-name").textContent = convFile?.name || "no file"; };
$("#conv-go").onclick = async () => {
  if (!convFile) return alert("Choose a file first.");
  const target = $("#conv-target").value;
  const form = new FormData(); form.append("file", convFile); form.append("target", target);
  try { await backendFile("/api/convert", form, convFile.name.replace(/\.[^.]+$/, "") + "." + target);
        $("#conv-msg").textContent = "Converted — verify layout visually; complex formatting may shift."; }
  catch (e) { $("#conv-msg").textContent = "Failed: " + e.message; }
};
$("#ocr-file").onchange = (e) => { ocrFile = e.target.files[0]; $("#ocr-name").textContent = ocrFile?.name || "no file"; };
$("#ocr-go").onclick = async () => {
  if (!ocrFile) return alert("Choose an image first (PDFs: use searchable-PDF).");
  const form = new FormData(); form.append("file", ocrFile); form.append("lang", $("#ocr-lang").value);
  try {
    const r = await backendFetch("/api/ocr", { method: "POST", body: form });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || r.status);
    $("#ocr-out").value = data.text;
    $("#ocr-meta").textContent = `${data.engine} · ${data.word_count} words · mean confidence ${data.mean_confidence ?? "n/a"}% — correct low-confidence words before use.`;
  } catch (e) { $("#ocr-meta").textContent = "OCR failed: " + e.message; }
};
$("#ocr-pdf").onclick = async () => {
  if (!ocrFile) return alert("Choose a PDF first.");
  const form = new FormData(); form.append("file", ocrFile); form.append("lang", $("#ocr-lang").value);
  try { await backendFile("/api/ocr/searchable-pdf", form, "searchable.pdf"); }
  catch (e) { $("#ocr-meta").textContent = "Failed: " + e.message; }
};
$("#ocr-to-writer").onclick = () => {
  editor.innerHTML = $("#ocr-out").value.split(/\n\n+/).map(p => `<p>${p.replace(/</g, "&lt;")}</p>`).join("");
  writerStats(); document.querySelector('[data-tab="writer"]').click();
};

/* ---------- AI ---------- */
$("#ai-from-writer").onclick = () => $("#ai-input").value = editor.innerText;
$("#ai-from-pdf").onclick = async () => {
  if (!state.doc) return alert("Open a PDF first.");
  let text = "";
  for (let i = 1; i <= state.pages; i++) {
    const tc = await (await state.doc.getPage(i)).getTextContent();
    text += tc.items.map(it => it.str).join(" ") + "\n\n";
  }
  $("#ai-input").value = text;
};
$("#ai-run").onclick = async () => {
  $("#ai-meta").textContent = "Working…";
  try {
    const form = new FormData();
    form.append("action", $("#ai-action").value);
    form.append("text", $("#ai-input").value);
    form.append("instruction", $("#ai-instruction").value);
    form.append("language", $("#ai-instruction").value);
    const r = await backendFetch("/api/assistant", { method: "POST", body: form });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || r.status);
    $("#ai-out").value = data.result; $("#ai-meta").textContent = "Engine: " + data.engine;
  } catch (e) { $("#ai-meta").textContent = "AI failed: " + e.message + " (backend running? DOCUFUSION_API set on it?)"; }
};
$("#ai-to-writer").onclick = () => {
  editor.innerHTML += $("#ai-out").value.split(/\n\n+/).map(p => `<p>${p.replace(/</g, "&lt;")}</p>`).join("");
  writerStats(); document.querySelector('[data-tab="writer"]').click();
};
$("#ai-command-run").onclick = async () => {
  if (!state.pdfBytes) return alert("Open a PDF in PDF Studio first.");
  try {
    await backendFile("/api/ai/command", pdfForm({ command: $("#ai-command").value }), "command-edited.pdf");
    $("#ai-command-msg").textContent = "Command applied — edited PDF downloaded. Verify the result.";
  } catch (e) { $("#ai-command-msg").textContent = "Command failed: " + e.message; }
};

/* ---------- feature matrix (honest) ---------- */
$("#matrix").innerHTML = `<h3>What v1.0.0 actually does</h3><table class="matrix">
<tr><th>Area</th><th>Status</th></tr>
<tr><td>PDF view, thumbnails, search, zoom</td><td>✅ in-browser</td></tr>
<tr><td>Page ops: merge, delete, duplicate, rotate, blank, extract, split, watermark, numbers</td><td>✅</td></tr>
<tr><td>Annotate: highlight, draw, text boxes, visual signature</td><td>✅ in-browser (+ backend highlight/note/stamp)</td></tr>
<tr><td>Text replacement &amp; redaction with underlying content removed</td><td>✅ backend (PyMuPDF redaction-apply)</td></tr>
<tr><td>Encryption AES-256, permissions, decrypt with password, metadata</td><td>✅ backend</td></tr>
<tr><td>Writer: rich text, tables, lists, TOC, find/replace, snapshots, DOCX open</td><td>✅</td></tr>
<tr><td>Convert PDF/DOCX/XLSX/PPTX/CSV/HTML/MD/TXT/images; legacy office via LibreOffice</td><td>✅ backend (verify layout)</td></tr>
<tr><td>OCR + searchable PDF + confidence</td><td>✅ backend when Tesseract installed</td></tr>
<tr><td>AI: summarize, rewrite, translate, extract, Q&amp;A, NL edit commands (Gemini)</td><td>✅ backend with DOCUFUSION_API; local fallback for summarize/outline</td></tr>
<tr><td>Cryptographic digital signatures / certification, real-time collaboration, track-changes</td><td>🗺 roadmap — not claimed in v1</td></tr>
</table>`;
