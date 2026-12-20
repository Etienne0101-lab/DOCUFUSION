"""Genuine PDF editing on PyMuPDF.

Text replacement and redaction use redaction annotations + apply_redactions(),
which permanently removes the underlying glyphs/images from the content
stream before new text is inserted -- not a white rectangle over old text.
"""
from __future__ import annotations

import io
import zipfile

import pymupdf


def open_pdf(data: bytes, password: str = "") -> pymupdf.Document:
    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            raise ValueError("PDF is password-protected; supply the correct password.")
    return doc


def save(doc: pymupdf.Document, **kw) -> bytes:
    kw.setdefault("garbage", 3)
    kw.setdefault("deflate", True)
    return doc.tobytes(**kw)


def info(data: bytes, password: str = "") -> dict:
    doc = open_pdf(data, password)
    pages = []
    for i, page in enumerate(doc):
        pages.append({
            "page": i + 1, "width": round(page.rect.width, 1), "height": round(page.rect.height, 1),
            "rotation": page.rotation, "images": len(page.get_images()),
            "words": len(page.get_text("words")),
        })
    return {"page_count": doc.page_count, "metadata": doc.metadata, "encrypted": doc.is_encrypted,
            "pages": pages, "toc": doc.get_toc()}


def extract_text(data: bytes, password: str = "") -> str:
    doc = open_pdf(data, password)
    return "\n\n".join(f"--- Page {i + 1} ---\n{p.get_text()}" for i, p in enumerate(doc))


def _span_style(page, rect):
    """Best-effort original font size/colour at a rect, for faithful replacement."""
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if pymupdf.Rect(span["bbox"]).intersects(rect):
                    color = span["color"]
                    return span["size"], ((color >> 16 & 255) / 255, (color >> 8 & 255) / 255, (color & 255) / 255), span["font"]
    return 11.0, (0, 0, 0), ""


def _font_code(font_name: str, bold=False, italic=False) -> str:
    name = (font_name or "").lower()
    base = "ti" if ("times" in name or "serif" in name or "roman" in name) else \
           "co" if ("courier" in name or "mono" in name) else "he"
    suffix = "bi" if bold and italic else "bo" if bold else "it" if italic else ""
    return base + suffix if base != "he" or suffix else "helv"


def replace_text(data: bytes, find: str, replace: str, password: str = "",
                 font_size: float = 0, color: str = "") -> tuple[bytes, int]:
    """Remove every occurrence of `find` from the content stream, insert `replace` in its place."""
    if not find:
        raise ValueError("find text must not be empty")
    doc = open_pdf(data, password)
    hits = 0
    placements = []  # (page_no, rect, size, rgb, font) collected before redaction destroys spans
    for pno, page in enumerate(doc):
        for rect in page.search_for(find):
            size, rgb, font = _span_style(page, rect)
            placements.append((pno, rect, font_size or size, rgb, font))
            page.add_redact_annot(rect, fill=False)
            hits += 1
    if not hits:
        return data, 0
    for page in doc:
        page.apply_redactions()
    for pno, rect, size, rgb, font in placements:
        if color:
            rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        # shrink to fit the original box width when the replacement is longer
        fs = size
        while fs > 5 and pymupdf.get_text_length(replace, fontname=_font_code(font), fontsize=fs) > rect.width * 1.6:
            fs -= 0.5
        doc[pno].insert_text((rect.x0, rect.y1 - rect.height * 0.18), replace,
                             fontsize=fs, fontname=_font_code(font), color=rgb)
    return save(doc), hits


def redact(data: bytes, terms: list[str], password: str = "") -> tuple[bytes, int]:
    doc = open_pdf(data, password)
    hits = 0
    for page in doc:
        for term in terms:
            for rect in page.search_for(term):
                page.add_redact_annot(rect, fill=(0, 0, 0))
                hits += 1
        page.apply_redactions()  # permanently removes glyphs + intersecting images
    return save(doc), hits


def add_text(data, page_no, x, y, text, size=12, color="#000000", font="helv", password=""):
    doc = open_pdf(data, password)
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    doc[page_no - 1].insert_text((x, y), text, fontsize=size, fontname=font, color=rgb)
    return save(doc)


def add_image(data, page_no, x, y, width, height, image: bytes, password=""):
    doc = open_pdf(data, password)
    doc[page_no - 1].insert_image(pymupdf.Rect(x, y, x + width, y + height), stream=image, keep_proportion=True)
    return save(doc)


def extract_images(data, password="") -> bytes:
    doc = open_pdf(data, password)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        n = 0
        for pno, page in enumerate(doc):
            for img in page.get_images(full=True):
                xref = img[0]
                pix = pymupdf.Pixmap(doc, xref)
                if pix.n > 4:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                n += 1
                z.writestr(f"page{pno + 1}-image{n}.png", pix.tobytes("png"))
    return buf.getvalue()


def merge(parts: list[bytes]) -> bytes:
    out = pymupdf.open()
    for part in parts:
        out.insert_pdf(open_pdf(part))
    return save(out)


def split(data, password="") -> bytes:
    doc = open_pdf(data, password)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(doc.page_count):
            one = pymupdf.open()
            one.insert_pdf(doc, from_page=i, to_page=i)
            z.writestr(f"page-{i + 1}.pdf", save(one))
    return buf.getvalue()


def page_op(data, op: str, pages: list[int], password="", angle=90, order=None) -> bytes:
    doc = open_pdf(data, password)
    idx = [p - 1 for p in pages]
    if op == "delete":
        for i in sorted(idx, reverse=True):
            doc.delete_page(i)
    elif op == "duplicate":
        for i in sorted(idx, reverse=True):
            doc.copy_page(i, i + 1)
    elif op == "rotate":
        for i in idx:
            doc[i].set_rotation((doc[i].rotation + angle) % 360)
    elif op == "extract":
        doc.select(idx)
    elif op == "reorder":
        doc.select([p - 1 for p in (order or pages)])
    elif op == "insert_blank":
        for i in sorted(idx, reverse=True):
            r = doc[min(i, doc.page_count - 1)].rect
            doc.new_page(pno=i, width=r.width, height=r.height)
    elif op == "crop":
        for i in idx:
            r = doc[i].rect
            doc[i].set_cropbox(pymupdf.Rect(r.x0 + 36, r.y0 + 36, r.x1 - 36, r.y1 - 36))
    else:
        raise ValueError(f"Unknown page operation: {op}")
    if doc.page_count == 0:
        raise ValueError("Operation would leave the document with no pages")
    return save(doc)


def watermark(data, text, opacity=0.18, size=48, password=""):
    doc = open_pdf(data, password)
    for page in doc:
        r = page.rect
        pivot = pymupdf.Point(r.width / 2, r.height / 2)
        page.insert_text((r.width * 0.12, r.height * 0.58), text, fontsize=size,
                         fontname="hebo", color=(0.45, 0.45, 0.45),
                         morph=(pivot, pymupdf.Matrix(32)), overlay=True)
        # NOTE: PyMuPDF text opacity needs an ExtGState; visual weight is via grey+size in v1.
    return save(doc)


def page_numbers(data, fmt="Page {n} of {total}", position="bottom-center", size=10, password=""):
    doc = open_pdf(data, password)
    for i, page in enumerate(doc):
        label = fmt.format(n=i + 1, total=doc.page_count)
        w = pymupdf.get_text_length(label, fontsize=size)
        x = (page.rect.width - w) / 2 if "center" in position else page.rect.width - w - 36
        y = page.rect.height - 24 if position.startswith("bottom") else 30
        page.insert_text((x, y), label, fontsize=size, color=(0.25, 0.25, 0.25))
    return save(doc)


def header_footer(data, header="", footer="", size=10, password=""):
    doc = open_pdf(data, password)
    for page in doc:
        if header:
            page.insert_text((36, 30), header, fontsize=size, color=(0.25, 0.25, 0.25))
        if footer:
            page.insert_text((36, page.rect.height - 24), footer, fontsize=size, color=(0.25, 0.25, 0.25))
    return save(doc)


def annotate(data, kind, page_no, term="", text="", rect=None, color="#ffd400", password=""):
    doc = open_pdf(data, password)
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    if kind in ("highlight", "underline", "strikeout") and term:
        for page in doc:
            for r in page.search_for(term):
                annot = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                         "strikeout": page.add_strikeout_annot}[kind](r)
                annot.set_colors(stroke=rgb)
                annot.update()
    else:
        page = doc[page_no - 1]
        r = pymupdf.Rect(*(rect or [72, 72, 300, 140]))
        if kind == "note":
            page.add_text_annot((r.x0, r.y0), text or "Note")
        elif kind == "freetext":
            page.add_freetext_annot(r, text or "", fontsize=12, text_color=rgb)
        elif kind == "rect":
            a = page.add_rect_annot(r); a.set_colors(stroke=rgb); a.set_border(width=2); a.update()
        elif kind == "line":
            a = page.add_line_annot((r.x0, r.y0), (r.x1, r.y1)); a.set_colors(stroke=rgb); a.set_border(width=2); a.update()
        elif kind == "stamp":
            page.add_stamp_annot(r, stamp=0)
        else:
            raise ValueError(f"Unknown annotation kind: {kind}")
    return save(doc)


def encrypt(data, user_password, owner_password="", allow_print=True, allow_copy=True, password=""):
    doc = open_pdf(data, password)
    perms = 0
    if allow_print:
        perms |= pymupdf.PDF_PERM_PRINT
    if allow_copy:
        perms |= pymupdf.PDF_PERM_COPY
    perms |= pymupdf.PDF_PERM_ACCESSIBILITY
    return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=user_password,
                       owner_pw=owner_password or user_password, permissions=perms)


def decrypt(data, password):
    doc = open_pdf(data, password)  # raises on wrong password: removal only when authorised
    return save(doc)


def set_metadata(data, fields: dict, password=""):
    doc = open_pdf(data, password)
    meta = {k: v for k, v in fields.items() if k in
            ("title", "author", "subject", "keywords", "creator", "producer") and v is not None}
    doc.set_metadata({**doc.metadata, **meta})
    return save(doc)


def render_pages(data, dpi=130, password="") -> bytes:
    doc = open_pdf(data, password)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, page in enumerate(doc):
            z.writestr(f"page-{i + 1}.png", page.get_pixmap(dpi=dpi).tobytes("png"))
    return buf.getvalue()
