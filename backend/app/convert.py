"""Format conversion.

Native converters (no external service) for txt/md/html/docx/xlsx/pptx/csv/
images/PDF. Legacy/binary office formats (doc, xls, ppt, odt, ods, odp, rtf)
route through headless LibreOffice when it is installed on the server --
that is the honest, fidelity-preserving path for those formats.
"""
from __future__ import annotations

import csv
import html
import io
import os
import re
import shutil
import subprocess
import tempfile

import pymupdf
from PIL import Image

from . import pdf_ops

IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "tiff", "tif", "bmp", "gif"}
LIBRE_EXTS = {"doc", "xls", "ppt", "odt", "ods", "odp", "rtf"}


def ext_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def _html_to_pdf(html_text: str, title: str = "") -> bytes:
    story = pymupdf.Story(html=f"<html><head><title>{html.escape(title)}</title></head><body>{html_text}</body></html>")
    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (48, 48, -48, -48)
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return out.getvalue()


def _md_to_html(md: str) -> str:
    out, in_list = [], False
    for line in md.splitlines():
        line = line.rstrip()
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h{len(m.group(1))}>{html.escape(m.group(2))}</h{len(m.group(1))}>")
        elif re.match(r"^\s*[-*]\s+", line):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{html.escape(re.sub(r'^\s*[-*]\s+', '', line))}</li>")
        elif line.strip():
            if in_list:
                out.append("</ul>"); in_list = False
            text = html.escape(line)
            text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
            text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
            out.append(f"<p>{text}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _docx_html(data: bytes) -> str:
    import docx
    doc = docx.Document(io.BytesIO(data))
    out = []
    for p in doc.paragraphs:
        style = (p.style.name or "").lower()
        text = "".join(
            (f"<b>{html.escape(r.text)}</b>" if r.bold else
             f"<i>{html.escape(r.text)}</i>" if r.italic else html.escape(r.text))
            for r in p.runs) or html.escape(p.text)
        if style.startswith("heading"):
            lvl = style[-1] if style[-1].isdigit() else "2"
            out.append(f"<h{lvl}>{text}</h{lvl}>")
        elif text.strip():
            out.append(f"<p>{text}</p>")
    for table in doc.tables:
        rows = "".join("<tr>" + "".join(f"<td>{html.escape(c.text)}</td>" for c in row.cells) + "</tr>"
                       for row in table.rows)
        out.append(f"<table border='1'>{rows}</table>")
    return "\n".join(out)


def _xlsx_html(data: bytes) -> str:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"<h2>{html.escape(ws.title)}</h2><table border='1'>")
        for row in ws.iter_rows(values_only=True):
            if any(c is not None for c in row):
                out.append("<tr>" + "".join(f"<td>{html.escape('' if c is None else str(c))}</td>" for c in row) + "</tr>")
        out.append("</table>")
    return "\n".join(out)


def _pptx_html(data: bytes) -> str:
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        out.append(f"<h2>Slide {i}</h2>")
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text.strip():
                out.append(f"<p>{html.escape(shape.text)}</p>")
    return "\n".join(out)


def _csv_html(data: bytes) -> str:
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", "replace"))))
    return "<table border='1'>" + "".join(
        "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def to_html(data: bytes, filename: str) -> str:
    ext = ext_of(filename)
    if ext == "html" or ext == "htm":
        return data.decode("utf-8", "replace")
    if ext == "md":
        return _md_to_html(data.decode("utf-8", "replace"))
    if ext == "txt":
        return "".join(f"<p>{html.escape(p)}</p>" for p in data.decode("utf-8", "replace").split("\n\n") if p.strip())
    if ext == "docx":
        return _docx_html(data)
    if ext == "xlsx":
        return _xlsx_html(data)
    if ext == "pptx":
        return _pptx_html(data)
    if ext == "csv":
        return _csv_html(data)
    if ext == "pdf":
        text = pdf_ops.extract_text(data)
        return "".join(f"<p>{html.escape(p)}</p>" for p in text.split("\n\n") if p.strip())
    raise ValueError(f"Cannot convert .{ext} to HTML natively; LibreOffice route may apply.")


def to_pdf(data: bytes, filename: str) -> bytes:
    ext = ext_of(filename)
    if ext == "pdf":
        return data
    if ext in IMAGE_EXTS:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "PDF", resolution=150)
        return buf.getvalue()
    if ext == "svg":
        doc = pymupdf.open(stream=data, filetype="svg")
        return doc.convert_to_pdf()
    if ext in LIBRE_EXTS:
        return libreoffice_convert(data, filename, "pdf")
    return _html_to_pdf(to_html(data, filename), filename)


def pdf_to_docx(data: bytes) -> bytes:
    import docx
    doc_in = pdf_ops.open_pdf(data)
    out = docx.Document()
    for i, page in enumerate(doc_in):
        if i:
            out.add_page_break()
        for block in page.get_text("blocks"):
            text = block[4].strip()
            if text:
                out.add_paragraph(text)
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def html_to_docx(html_text: str) -> bytes:
    import docx
    out = docx.Document()
    for chunk in re.split(r"</(?:p|h\d|li|tr)>", html_text, flags=re.I):
        is_head = re.search(r"<h([1-6])", chunk, re.I)
        text = html.unescape(re.sub(r"<[^>]+>", " ", chunk)).strip()
        text = re.sub(r"\s+", " ", text)
        if not text:
            continue
        if is_head:
            out.add_heading(text, level=int(is_head.group(1)))
        else:
            out.add_paragraph(text)
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def convert_image(data: bytes, target: str) -> bytes:
    img = Image.open(io.BytesIO(data))
    fmt = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
           "bmp": "BMP", "tiff": "TIFF", "gif": "GIF"}[target]
    if fmt in ("JPEG", "BMP") and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def libreoffice_available() -> bool:
    return bool(shutil.which("soffice") or shutil.which("libreoffice"))


def libreoffice_convert(data: bytes, filename: str, target: str) -> bytes:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        raise ValueError(
            f".{ext_of(filename)} conversion needs LibreOffice on the server "
            "(not installed here). Install libreoffice or convert to DOCX/PDF first.")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, os.path.basename(filename))
        with open(src, "wb") as fh:
            fh.write(data)
        subprocess.run([exe, "--headless", "--convert-to", target, "--outdir", tmp, src],
                       check=True, timeout=180, capture_output=True)
        produced = [f for f in os.listdir(tmp) if f.lower().endswith("." + target)]
        if not produced:
            raise ValueError("LibreOffice produced no output for this file")
        with open(os.path.join(tmp, produced[0]), "rb") as fh:
            return fh.read()


def convert(data: bytes, filename: str, target: str) -> tuple[bytes, str]:
    """Returns (bytes, mime)."""
    ext, target = ext_of(filename), target.lower().lstrip(".")
    if target == "pdf":
        return to_pdf(data, filename), "application/pdf"
    if ext == "pdf" and target == "txt":
        return pdf_ops.extract_text(data).encode(), "text/plain"
    if ext == "pdf" and target == "docx":
        return pdf_to_docx(data), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if ext == "pdf" and target == "html":
        return to_html(data, filename).encode(), "text/html"
    if ext == "pdf" and target == "png":
        return pdf_ops.render_pages(data), "application/zip"
    if target == "html":
        return to_html(data, filename).encode(), "text/html"
    if target == "txt":
        text = re.sub(r"<[^>]+>", "\n", to_html(data, filename))
        return html.unescape(re.sub(r"\n{3,}", "\n\n", text)).strip().encode(), "text/plain"
    if target == "docx":
        return html_to_docx(to_html(data, filename)), \
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if ext in IMAGE_EXTS and target in IMAGE_EXTS:
        return convert_image(data, target), f"image/{target}"
    if ext in LIBRE_EXTS or target in LIBRE_EXTS:
        return libreoffice_convert(data, filename, target), "application/octet-stream"
    if ext == "csv" and target == "xlsx":
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        for row in csv.reader(io.StringIO(data.decode("utf-8-sig", "replace"))):
            ws.append(row)
        buf = io.BytesIO(); wb.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if ext == "xlsx" and target == "csv":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        for row in wb.active.iter_rows(values_only=True):
            w.writerow(["" if c is None else c for c in row])
        return buf.getvalue().encode(), "text/csv"
    raise ValueError(f"Conversion .{ext} -> .{target} is not supported in v1. See docs/FEATURE-MATRIX.md")
