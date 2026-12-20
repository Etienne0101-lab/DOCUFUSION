# DOCUFUSION v1.0.0 — Feature Matrix (honest status)

✅ implemented & tested · 🟡 partial · 🗺 roadmap (not claimed)

| Area | Feature | Status | Where |
|---|---|---|---|
| PDF | Render, thumbnails, zoom, search/count, text listing | ✅ | web (PDF.js) |
| PDF | Merge, split, delete, duplicate, rotate, extract, insert blank, reorder, crop | ✅ | web + backend |
| PDF | Watermark, page numbers, header/footer | ✅ | web + backend |
| PDF | Add text / image, extract embedded images | ✅ | web + backend |
| PDF | Highlight/underline/strikeout, sticky note, free text, shapes, stamp | ✅ | backend (+ web highlight/draw) |
| PDF | Freehand drawing, visual signature stamp | ✅ | web |
| PDF | Direct text replacement, underlying glyphs removed | ✅ | backend (redaction-apply) |
| PDF | Redaction, permanent removal | ✅ | backend |
| PDF | AES-256 encryption, print/copy permissions, decrypt w/ password, metadata | ✅ | backend |
| PDF | Font identification/substitution on replacement (serif/sans/mono, size, colour) | 🟡 | backend best-effort |
| PDF | Hyperlink insert/edit | 🗺 | — |
| PDF | Cryptographic digital signature, certification, verification | 🗺 | visual stamp only in v1 |
| Writer | Rich text, headings, lists, alignment, colour, links, images, tables, page break | ✅ | web |
| Writer | TOC from headings, find/replace, word/char count, autosave, snapshots | ✅ | web |
| Writer | DOCX/TXT/MD/HTML import; HTML/TXT/MD/DOCX/PDF export | ✅ | web + backend |
| Writer | Track changes, comments, compare, columns, footnotes/endnotes | 🗺 | — |
| Convert | PDF↔TXT/DOCX/HTML/PNG, DOCX/XLSX/PPTX/CSV/MD/TXT/HTML→PDF, CSV↔XLSX, image formats, SVG→PDF | ✅ | backend |
| Convert | DOC/XLS/PPT/ODT/ODS/ODP/RTF | 🟡 | backend via LibreOffice if installed |
| Convert | EPUB | 🗺 | — |
| OCR | Image→text + confidence, PDF→searchable PDF, multilingual packs | ✅ | backend (Tesseract) |
| OCR | Deskew/enhance, table/handwriting recognition, batch UI | 🗺 | — |
| AI | Summarize/executive/explain/rewrite/grammar/tone/translate/extract/gaps/outline/table/Q&A/draft | ✅ | backend Gemini (`DOCUFUSION_API`) |
| AI | Natural-language PDF commands applied verifiably | ✅ | backend (local parser + Gemini fallback) |
| AI | Offline summarize/outline fallback | ✅ | backend local extractive |
| Collab | Real-time co-editing, shared comments | 🗺 | architecture-ready, not built |
