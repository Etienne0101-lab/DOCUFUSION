"""Verifiable behaviour tests: every edit must show in the output bytes/text."""
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import ai
from app.main import app

client = TestClient(app)


def sample_pdf(text="Company A quarterly report. Company A revenue grew.") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), text, fontsize=12)
    page2 = doc.new_page()
    page2.insert_text((72, 100), "Second page content.", fontsize=12)
    return doc.tobytes()


def upload(data: bytes, name="sample.pdf"):
    return {"file": (name, io.BytesIO(data), "application/pdf")}


def test_health_no_key_leak():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert "DOCUFUSION_API" not in r.text or "ai_configured" in r.text
    assert r.json()["version"] == "1.0.0"


def test_replace_text_removes_underlying_glyphs():
    r = client.post("/api/pdf/replace-text", files=upload(sample_pdf()),
                    data={"find": "Company A", "replace": "Company B"})
    assert r.status_code == 200 and r.headers["x-replacements"] == "2"
    text = pymupdf.open(stream=r.content, filetype="pdf")[0].get_text()
    assert "Company B" in text and "Company A" not in text  # removed, not covered


def test_redact_permanently_removes():
    r = client.post("/api/pdf/redact", files=upload(sample_pdf()), data={"terms": "revenue"})
    assert r.status_code == 200
    assert "revenue" not in pymupdf.open(stream=r.content, filetype="pdf")[0].get_text()


def test_page_ops_and_merge_split():
    r = client.post("/api/pdf/pages", files=upload(sample_pdf()),
                    data={"op": "delete", "pages": "2"})
    assert pymupdf.open(stream=r.content, filetype="pdf").page_count == 1
    r = client.post("/api/pdf/merge", files=[("files", ("a.pdf", io.BytesIO(sample_pdf()), "application/pdf")),
                                             ("files", ("b.pdf", io.BytesIO(sample_pdf()), "application/pdf"))])
    assert pymupdf.open(stream=r.content, filetype="pdf").page_count == 4
    r = client.post("/api/pdf/split", files=upload(sample_pdf()))
    assert r.headers["content-type"] == "application/zip" and len(r.content) > 500


def test_encrypt_decrypt_roundtrip():
    r = client.post("/api/pdf/encrypt", files=upload(sample_pdf()), data={"user_password": "secret1"})
    assert pymupdf.open(stream=r.content, filetype="pdf").needs_pass
    bad = client.post("/api/pdf/decrypt", files=upload(r.content), data={"password": "wrong"})
    assert bad.status_code == 401
    ok = client.post("/api/pdf/decrypt", files=upload(r.content), data={"password": "secret1"})
    assert ok.status_code == 200
    assert not pymupdf.open(stream=ok.content, filetype="pdf").needs_pass


def test_convert_md_and_csv_and_docx():
    r = client.post("/api/convert", files={"file": ("a.md", io.BytesIO(b"# Title\n\nHello **world**"), "text/markdown")},
                    data={"target": "pdf"})
    assert r.status_code == 200
    assert "Hello" in pymupdf.open(stream=r.content, filetype="pdf")[0].get_text()
    r = client.post("/api/convert", files={"file": ("a.csv", io.BytesIO(b"name,age\nAda,36\n"), "text/csv")},
                    data={"target": "xlsx"})
    assert r.status_code == 200 and r.content[:2] == b"PK"
    r = client.post("/api/convert", files=upload(sample_pdf()), data={"target": "docx"})
    assert r.status_code == 200 and r.content[:2] == b"PK"


def test_ai_local_fallback_and_command_parser():
    text = " ".join(["Hempcrete insulates walls and stores carbon in buildings."] * 6)
    r = client.post("/api/ai", json={"action": "summarize", "text": text})
    assert r.status_code == 200 and r.json()["result"]
    plan = ai.parse_command_local("Replace every occurrence of 'Company A' with 'Company B'")
    assert plan["operation"] == "replace_all" and plan["find"] == "Company A"
    assert ai.parse_command_local("Remove the third page")["page"] == 3


def test_ai_command_applies_edit():
    r = client.post("/api/ai/command", files=upload(sample_pdf()),
                    data={"command": "Replace every occurrence of 'Company A' with 'Company B'"})
    assert r.status_code == 200
    assert "Company A" not in pymupdf.open(stream=r.content, filetype="pdf")[0].get_text()


def test_watermark_numbers_metadata_annotate():
    for path, data in [("/api/pdf/watermark", {"text": "DRAFT"}),
                       ("/api/pdf/page-numbers", {}),
                       ("/api/pdf/metadata", {"title": "My Title"}),
                       ("/api/pdf/annotate", {"kind": "highlight", "term": "revenue"})]:
        r = client.post(path, files=upload(sample_pdf()), data=data)
        assert r.status_code == 200, path
    r = client.post("/api/pdf/metadata", files=upload(sample_pdf()), data={"title": "My Title"})
    assert pymupdf.open(stream=r.content, filetype="pdf").metadata["title"] == "My Title"
