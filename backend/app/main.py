"""DOCUFUSION API — universal document intelligence & editing backend.

Run:  DOCUFUSION_API=<gemini-key> uvicorn app.main:app --port 8000
The key comes from the environment only (GitHub repo secret DOCUFUSION_API
injected into Actions / the host). It is never returned by any endpoint.
"""
from __future__ import annotations

import json
import os

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from . import __version__, ai, convert as conv, ocr, pdf_ops

app = FastAPI(title="DOCUFUSION API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("DOCUFUSION_CORS", "*").split(","),
    allow_methods=["*"], allow_headers=["*"],
)
MAX_BYTES = int(os.environ.get("DOCUFUSION_MAX_MB", "50")) * 1024 * 1024


async def read(file: UploadFile) -> bytes:
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_BYTES // 1024 // 1024} MB limit")
    if not data:
        raise HTTPException(400, "Empty file")
    return data


def download(data: bytes, filename: str, mime: str = "application/pdf") -> Response:
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def stem(name: str) -> str:
    return (name or "document").rsplit(".", 1)[0]


@app.get("/api/health")
def health():
    return {"status": "ok", "version": __version__, "ai_configured": ai.ai_configured(),
            "ai_model": ai.DEFAULT_MODEL if ai.ai_configured() else None,
            "ocr_available": ocr.tesseract_available(),
            "libreoffice_available": conv.libreoffice_available()}


@app.post("/api/pdf/info")
async def pdf_info(file: UploadFile = File(...), password: str = Form("")):
    try:
        return pdf_ops.info(await read(file), password)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/pdf/text")
async def pdf_text(file: UploadFile = File(...), password: str = Form("")):
    try:
        return {"text": pdf_ops.extract_text(await read(file), password)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/pdf/replace-text")
async def pdf_replace(file: UploadFile = File(...), find: str = Form(...), replace: str = Form(...),
                      password: str = Form("")):
    try:
        out, hits = pdf_ops.replace_text(await read(file), find, replace, password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not hits:
        raise HTTPException(404, f"No occurrence of {find!r} found (scanned/image PDFs need OCR first)")
    resp = download(out, f"{stem(file.filename)}-edited.pdf")
    resp.headers["X-Replacements"] = str(hits)
    return resp


@app.post("/api/pdf/redact")
async def pdf_redact(file: UploadFile = File(...), terms: str = Form(...), password: str = Form("")):
    term_list = [t.strip() for t in terms.split(",") if t.strip()]
    try:
        out, hits = pdf_ops.redact(await read(file), term_list, password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    resp = download(out, f"{stem(file.filename)}-redacted.pdf")
    resp.headers["X-Redactions"] = str(hits)
    return resp


@app.post("/api/pdf/add-text")
async def pdf_add_text(file: UploadFile = File(...), page: int = Form(1), x: float = Form(72),
                       y: float = Form(72), text: str = Form(...), size: float = Form(12),
                       color: str = Form("#000000")):
    return download(pdf_ops.add_text(await read(file), page, x, y, text, size, color),
                    f"{stem(file.filename)}-edited.pdf")


@app.post("/api/pdf/add-image")
async def pdf_add_image(file: UploadFile = File(...), image: UploadFile = File(...),
                        page: int = Form(1), x: float = Form(72), y: float = Form(72),
                        width: float = Form(200), height: float = Form(120)):
    return download(pdf_ops.add_image(await read(file), page, x, y, width, height, await read(image)),
                    f"{stem(file.filename)}-edited.pdf")


@app.post("/api/pdf/extract-images")
async def pdf_extract_images(file: UploadFile = File(...)):
    return download(pdf_ops.extract_images(await read(file)), f"{stem(file.filename)}-images.zip",
                    "application/zip")


@app.post("/api/pdf/merge")
async def pdf_merge(files: list[UploadFile] = File(...)):
    if len(files) < 2:
        raise HTTPException(400, "Merge needs at least two PDFs")
    return download(pdf_ops.merge([await read(f) for f in files]), "merged.pdf")


@app.post("/api/pdf/split")
async def pdf_split(file: UploadFile = File(...)):
    return download(pdf_ops.split(await read(file)), f"{stem(file.filename)}-pages.zip", "application/zip")


@app.post("/api/pdf/pages")
async def pdf_pages(file: UploadFile = File(...), op: str = Form(...), pages: str = Form("1"),
                    angle: int = Form(90), password: str = Form("")):
    try:
        page_list = [int(p) for p in pages.replace(" ", "").split(",") if p]
        out = pdf_ops.page_op(await read(file), op, page_list, password, angle, order=page_list)
    except (ValueError, IndexError) as e:
        raise HTTPException(400, str(e))
    return download(out, f"{stem(file.filename)}-{op}.pdf")


@app.post("/api/pdf/watermark")
async def pdf_watermark(file: UploadFile = File(...), text: str = Form("DRAFT")):
    return download(pdf_ops.watermark(await read(file), text), f"{stem(file.filename)}-watermarked.pdf")


@app.post("/api/pdf/page-numbers")
async def pdf_numbers(file: UploadFile = File(...), fmt: str = Form("Page {n} of {total}")):
    return download(pdf_ops.page_numbers(await read(file), fmt), f"{stem(file.filename)}-numbered.pdf")


@app.post("/api/pdf/header-footer")
async def pdf_hf(file: UploadFile = File(...), header: str = Form(""), footer: str = Form("")):
    return download(pdf_ops.header_footer(await read(file), header, footer),
                    f"{stem(file.filename)}-hf.pdf")


@app.post("/api/pdf/annotate")
async def pdf_annotate(file: UploadFile = File(...), kind: str = Form(...), page: int = Form(1),
                       term: str = Form(""), text: str = Form(""), color: str = Form("#ffd400")):
    try:
        out = pdf_ops.annotate(await read(file), kind, page, term, text, color=color)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return download(out, f"{stem(file.filename)}-annotated.pdf")


@app.post("/api/pdf/encrypt")
async def pdf_encrypt(file: UploadFile = File(...), user_password: str = Form(...),
                      allow_print: bool = Form(True), allow_copy: bool = Form(True)):
    return download(pdf_ops.encrypt(await read(file), user_password,
                                    allow_print=allow_print, allow_copy=allow_copy),
                    f"{stem(file.filename)}-protected.pdf")


@app.post("/api/pdf/decrypt")
async def pdf_decrypt(file: UploadFile = File(...), password: str = Form(...)):
    try:
        out = pdf_ops.decrypt(await read(file), password)
    except ValueError as e:
        raise HTTPException(401, str(e))
    return download(out, f"{stem(file.filename)}-unlocked.pdf")


@app.post("/api/pdf/metadata")
async def pdf_metadata(file: UploadFile = File(...), title: str = Form(""), author: str = Form(""),
                       subject: str = Form(""), keywords: str = Form("")):
    fields = {k: v for k, v in dict(title=title, author=author, subject=subject,
                                    keywords=keywords).items() if v}
    return download(pdf_ops.set_metadata(await read(file), fields), f"{stem(file.filename)}-meta.pdf")


@app.post("/api/convert")
async def convert_file(file: UploadFile = File(...), target: str = Form(...)):
    try:
        out, mime = conv.convert(await read(file), file.filename or "file", target)
    except ValueError as e:
        raise HTTPException(400, str(e))
    ext = "zip" if mime == "application/zip" else target.lower().lstrip(".")
    return download(out, f"{stem(file.filename)}.{ext}", mime)


@app.post("/api/ocr")
async def ocr_endpoint(file: UploadFile = File(...), lang: str = Form("eng")):
    try:
        return ocr.ocr_image(await read(file), lang)
    except ValueError as e:
        raise HTTPException(501, str(e))


@app.post("/api/ocr/searchable-pdf")
async def ocr_pdf(file: UploadFile = File(...), lang: str = Form("eng")):
    try:
        out = ocr.ocr_pdf_searchable(await read(file), lang)
    except ValueError as e:
        raise HTTPException(501, str(e))
    return download(out, f"{stem(file.filename)}-searchable.pdf")


@app.post("/api/assistant")
@app.post("/api/ai")  # alias; some free-tier proxies intercept the exact /api/ai path
async def ai_endpoint(request: Request):
    # Accept JSON or form data. Form posts are what the web app sends: some
    # free-tier proxies intercept JSON POSTs with a wake-up page.
    if "application/json" in request.headers.get("content-type", ""):
        payload = await request.json()
    else:
        payload = dict(await request.form())
    text = (payload.get("text") or "")[:200_000]
    if not text.strip() and payload.get("action") != "draft":
        raise HTTPException(400, "Provide document text (or action=draft with an instruction)")
    try:
        return await ai.run_action(payload.get("action", "summarize"), text,
                                   payload.get("instruction", ""), payload.get("language", ""))
    except RuntimeError as e:
        # 400, not 502/503: the free-tier proxy replaces 502/503 bodies with its own page.
        raise HTTPException(400, str(e))


@app.post("/api/ai/command")
async def ai_command(file: UploadFile = File(...), command: str = Form(...)):
    """Natural-language edit command -> plan -> applied, verifiable result."""
    data = await read(file)
    plan = await ai.parse_command(command)
    op = plan.get("operation")
    try:
        if op == "replace_all":
            out, hits = pdf_ops.replace_text(data, plan["find"], plan["replace"])
            if not hits:
                return JSONResponse({"plan": plan, "applied": False,
                                     "detail": f"No occurrence of {plan['find']!r} found"})
            resp = download(out, f"{stem(file.filename)}-edited.pdf")
            resp.headers["X-Plan"] = json.dumps(plan)[:500]
            resp.headers["X-Replacements"] = str(hits)
            return resp
        if op == "remove_page":
            page = plan["page"]
            if page == -1:
                page = pdf_ops.info(data)["page_count"]
            return download(pdf_ops.page_op(data, "delete", [page]), f"{stem(file.filename)}-edited.pdf")
        if op == "set_title":
            return download(pdf_ops.set_metadata(data, {"title": plan["title"]}),
                            f"{stem(file.filename)}-edited.pdf")
        if op == "add_watermark":
            return download(pdf_ops.watermark(data, plan["text"]), f"{stem(file.filename)}-edited.pdf")
        if op == "summarize":
            return await ai.run_action("summarize", pdf_ops.extract_text(data))
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))
    return JSONResponse({"plan": plan, "applied": False,
                         "detail": "Command not mapped to a supported operation; nothing was changed."})
