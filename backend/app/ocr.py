"""OCR via Tesseract (local, open source) when installed on the server.

Honest boundary: without the tesseract binary this module reports that
clearly instead of faking recognition. Searchable-PDF output uses
Tesseract's own PDF renderer, which embeds an invisible text layer.
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import tempfile

import pymupdf


def tesseract_available() -> bool:
    return bool(shutil.which("tesseract"))


def _require():
    if not tesseract_available():
        raise ValueError(
            "OCR needs the Tesseract binary on the server (not installed here). "
            "Install tesseract-ocr (plus language packs, e.g. tesseract-ocr-spa) and retry.")


def ocr_image(data: bytes, lang: str = "eng") -> dict:
    _require()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.png")
        with open(src, "wb") as fh:
            fh.write(data)
        tsv = subprocess.run(["tesseract", src, "stdout", "-l", lang, "tsv"],
                             capture_output=True, text=True, timeout=180)
        if tsv.returncode != 0:
            raise ValueError(f"Tesseract failed: {tsv.stderr[:300]}")
        words, confs = [], []
        for row in csv.DictReader(io.StringIO(tsv.stdout), delimiter="\t", quoting=csv.QUOTE_NONE):
            if row.get("text", "").strip() and float(row.get("conf") or -1) >= 0:
                words.append(row["text"])
                confs.append(float(row["conf"]))
        text = subprocess.run(["tesseract", src, "stdout", "-l", lang],
                              capture_output=True, text=True, timeout=180).stdout
        return {"text": text, "word_count": len(words),
                "mean_confidence": round(sum(confs) / len(confs), 1) if confs else None,
                "lang": lang, "engine": "tesseract"}


def ocr_pdf_searchable(data: bytes, lang: str = "eng", dpi: int = 250) -> bytes:
    """Rasterise each page, OCR it, merge Tesseract's text-layer PDFs."""
    _require()
    doc = pymupdf.open(stream=data, filetype="pdf")
    out = pymupdf.open()
    with tempfile.TemporaryDirectory() as tmp:
        for i, page in enumerate(doc):
            img = os.path.join(tmp, f"p{i}.png")
            page.get_pixmap(dpi=dpi).save(img)
            base = os.path.join(tmp, f"p{i}")
            subprocess.run(["tesseract", img, base, "-l", lang, "pdf"],
                           check=True, capture_output=True, timeout=300)
            out.insert_pdf(pymupdf.open(base + ".pdf"))
    return out.tobytes(garbage=3, deflate=True)
