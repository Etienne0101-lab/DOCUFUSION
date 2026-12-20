# Architecture

```
Browser (GitHub Pages, web/)                Backend (Docker/host, backend/)
┌──────────────────────────────┐  HTTPS    ┌────────────────────────────────┐
│ PDF.js render + text layer   │ ────────► │ FastAPI                        │
│ pdf-lib page/annotation ops  │  files +  │  pdf_ops.py  PyMuPDF engine    │
│ Writer (contenteditable)     │  JSON     │  convert.py  native + LO route │
│ Convert/OCR/AI panels        │ ◄──────── │  ocr.py      Tesseract         │
└──────────────────────────────┘  results  │  ai.py       Gemini REST       │
  no secrets, works standalone             └──────────────┬─────────────────┘
                                            DOCUFUSION_API env (secret store)
```

- **Editing precision:** text replacement/redaction collect span style, add
  redaction annotations, `apply_redactions()` (removes glyphs/images from the
  content stream), then insert replacement text at the original rect with
  matched size/colour and serif/sans/mono substitution, shrinking to fit.
- **Provider-independent AI:** `ai.run_action()` / `ai.parse_command()` hide the
  provider; Gemini is the v1 implementation, local extractive fallback covers
  summarize/outline offline. Swap providers behind the same interface.
- **Security boundary:** the Gemini key exists only in Actions secrets and the
  backend environment. Uploads are size-capped (`DOCUFUSION_MAX_MB`, default
  50), processed in memory/temp, never persisted by the API.
- **Extensibility:** each engine is one module with pure bytes→bytes functions,
  unit-tested without HTTP; new formats/ops slot into `convert.py`/`pdf_ops.py`.
