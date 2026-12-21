# DOCUFUSION — Universal Document Intelligence & Editing Platform

One workspace for creating, importing, editing, converting, annotating,
organising, signing (visual stamp in v1) and exporting professional documents,
with an AI intelligence layer powered by Google Gemini.

**Live web app:** https://etienne0101-lab.github.io/DOCUFUSION/ (GitHub Pages, `web/`)
**Backend API:** https://docufusion-api-c8365.containers.snapdeploy.app (SnapDeploy free tier, Docker; sleeps after ~15 min idle, wakes in ~60–90 s) — FastAPI + PyMuPDF (`backend/`), deployable anywhere with the included Dockerfile.

## Why two layers?

A GitHub repo secret can only be read by GitHub Actions or a deployed server —
never by a static web page (anything shipped to a browser is public). So:

| Layer | Runs where | Does |
|---|---|---|
| `web/` static app | GitHub Pages / any static host, in-browser | PDF viewing, page ops, annotation, drawing, visual signature, watermark, page numbers, full rich-text Writer, DOCX open, HTML/TXT/MD export |
| `backend/` FastAPI | Your server / container (Dockerfile included) | Genuine text replacement & redaction (underlying glyphs removed, not covered), AES-256 encryption, format conversion, OCR (Tesseract), Gemini AI via `DOCUFUSION_API` |

The web app talks to the backend URL set in **Settings** (default: the
SnapDeploy service above). Without a backend it still works for everything
in-browser, and AI summarize/outline fall back to a local extractive engine.

## AI key (`DOCUFUSION_API`)

The Gemini API key is the GitHub repo secret **`DOCUFUSION_API`**. It is used:

1. In **GitHub Actions** (`.github/workflows/ci.yml`) — injected as an env var
   for a secret-presence/AI smoke check; never printed.
2. On the **deployed backend** — set the same name in your host's secret store
   (Render/Fly/Railway/VPS env). The backend reads `DOCUFUSION_API`
   (fallback `GEMINI_API_KEY`) and model `DOCUFUSION_MODEL`
   (default `gemini-3.5-flash-lite`).

It must never be committed, put in `web/`, or sent to the browser.

## Quick start (local)

```bash
# backend
cd backend && pip install -r requirements.txt
DOCUFUSION_API=<your-gemini-key> uvicorn app.main:app --port 8000

# web (any static server)
cd ../web && python3 -m http.server 8080   # open http://localhost:8080

# or everything in Docker (OCR included)
DOCUFUSION_API=<your-gemini-key> docker compose up --build
```

## What's implemented in v1.0.0

See [docs/FEATURE-MATRIX.md](docs/FEATURE-MATRIX.md) for the honest,
per-feature status (implemented / partial / roadmap). Highlights:

- **PDF Studio** — render + thumbnails + search; merge/split/delete/duplicate/
  rotate/reorder/extract/insert-blank/crop; highlight, draw, text boxes,
  visual signature; watermark, page numbers, headers/footers; metadata;
  AES-256 password + permissions; decrypt with the correct password.
- **Genuine text editing** — replacement and redaction use PyMuPDF redaction
  annotations + `apply_redactions()`, permanently removing underlying content
  before inserting new text at the original position/size/colour. No white
  rectangles. (Verified by tests: replaced/redacted terms are absent from
  extracted text.)
- **Writer** — rich text, headings, lists, tables, links, images, page breaks,
  auto TOC, find/replace, word/character counts, autosave, version snapshots,
  DOCX/TXT/MD/HTML import, HTML/TXT/MD/DOCX/PDF export.
- **Convert** — PDF, DOCX, XLSX, PPTX, CSV, HTML, Markdown, TXT and images
  natively; DOC/XLS/PPT/ODT/ODS/ODP/RTF via headless LibreOffice when present.
  Complex layouts are **not** promised lossless — visually verify.
- **OCR** — Tesseract on the server: image → text with mean confidence,
  PDF → searchable PDF with embedded text layer. Multilingual via language packs.
- **AI (Gemini)** — summarize, executive summary, explain, rewrite, grammar,
  professional tone, translate, extract, inconsistencies/gaps, outline, table
  generation, document Q&A, drafting, and natural-language PDF commands
  ("Replace every occurrence of 'Company A' with 'Company B'", "Remove the
  third page", "Change the title to …", "Add watermark DRAFT") that are parsed
  to a plan and applied with a verifiable result.

## Not claimed in v1 (roadmap)

Cryptographic PKCS#7 digital signatures/certification and verification,
real-time collaborative editing/comments, Word-style track changes, EPUB
authoring, handwriting OCR, and pixel-perfect round-trip fidelity for
DOCX/PPTX. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Tests

```bash
pip install -r backend/requirements-dev.txt
python -m pytest tests -q
```

## Docs

- [Architecture](docs/ARCHITECTURE.md) · [Feature matrix](docs/FEATURE-MATRIX.md)
- [Deployment](docs/DEPLOYMENT.md) · [Security](docs/SECURITY.md) · [Roadmap](docs/ROADMAP.md)

MIT licence. Built for EcoGreen Biotech / Etienne0101-lab.
