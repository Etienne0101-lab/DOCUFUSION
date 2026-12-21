"""AI document intelligence layer.

Provider-independent interface with a Gemini implementation. The API key is
read ONLY from the server environment: DOCUFUSION_API (the GitHub repo secret
name, injected into Actions / the deployed backend) or GEMINI_API_KEY.
It is never sent to, or stored in, the browser.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter

import httpx

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = os.environ.get("DOCUFUSION_MODEL", "gemini-3.5-flash-lite")

PROMPTS = {
    "summarize": "Summarize the following document faithfully and concisely. Keep names, numbers and dates exact.\n\n",
    "executive_summary": "Write an executive summary (situation, key findings, decisions, risks, next steps) of:\n\n",
    "explain": "Explain the following passage in plain language, defining any jargon:\n\n",
    "rewrite": "Rewrite the following passage for clarity and flow, preserving meaning and facts:\n\n",
    "grammar": "Correct grammar, spelling and punctuation only. Return the corrected text, then a short list of changes:\n\n",
    "tone": "Rewrite the following in a polished professional tone, preserving meaning and facts:\n\n",
    "extract": "Extract the important information (people, organisations, dates, amounts, obligations, deadlines) as a structured list from:\n\n",
    "inconsistencies": "Identify inconsistencies, contradictions and missing information in the following. Quote the conflicting lines:\n\n",
    "outline": "Generate a hierarchical outline (headings and sub-points) for the following document:\n\n",
    "table": "Turn the structured information in the following into a clean Markdown table:\n\n",
    "draft": "Draft a well-structured document section based on this brief:\n\n",
}


def api_key() -> str | None:
    raw = os.environ.get("DOCUFUSION_API") or os.environ.get("GEMINI_API_KEY") or ""
    return raw.strip().strip("\"'") or None


def ai_configured() -> bool:
    return bool(api_key())


async def gemini_generate(prompt: str, model: str | None = None) -> str:
    key = api_key()
    if not key:
        raise RuntimeError(
            "AI is not configured on this server: set the DOCUFUSION_API "
            "environment variable (GitHub repo secret of the same name) on the backend."
        )
    model = model or DEFAULT_MODEL
    url = f"{GEMINI_BASE}/models/{model}:generateContent"
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            url,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}]},
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"Unexpected Gemini response shape: {json.dumps(data)[:300]}") from exc


# --- Local extractive fallback (works offline, no key) -----------------------

def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.replace("\n", " ")) if len(s.strip()) > 25]


def local_summarize(text: str, max_sentences: int = 5) -> str:
    sents = _sentences(text)
    if not sents:
        return text.strip()[:1000]
    words = Counter(w.lower() for w in re.findall(r"[a-zA-Z]{4,}", text))
    scored = sorted(sents, key=lambda s: -sum(words[w.lower()] for w in re.findall(r"[a-zA-Z]{4,}", s)))
    chosen = sorted(scored[:max_sentences], key=sents.index)
    return " ".join(chosen)


def local_outline(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    heads = [ln for ln in lines if len(ln) < 90 and (ln.isupper() or ln.endswith(":") or re.match(r"^(\d+\.)+\s", ln))]
    if not heads:
        heads = [s[:80] for s in _sentences(text)[:8]]
    return "\n".join(f"- {h}" for h in heads[:30])


async def run_action(action: str, text: str, instruction: str = "", language: str = "") -> dict:
    """Run an AI action; fall back to local extractive methods where sensible."""
    if action == "translate":
        prompt = f"Translate the following into {language or 'English'}, preserving formatting and facts:\n\n{text}"
    elif action == "qa":
        prompt = f"Answer the question using ONLY the document below. If it is not answered there, say so.\n\nQuestion: {instruction}\n\nDocument:\n{text}"
    elif action in PROMPTS:
        prompt = PROMPTS[action] + (f"Instruction: {instruction}\n\n" if instruction else "") + text
    else:
        prompt = f"{instruction or 'Help with the following document.'}\n\n{text}"
    if ai_configured():
        return {"engine": f"gemini:{DEFAULT_MODEL}", "result": await gemini_generate(prompt)}
    if action in ("summarize", "executive_summary"):
        return {"engine": "local-extractive (no DOCUFUSION_API key on server)", "result": local_summarize(text)}
    if action == "outline":
        return {"engine": "local-extractive (no DOCUFUSION_API key on server)", "result": local_outline(text)}
    raise RuntimeError(
        f"Action '{action}' needs the AI backend: set DOCUFUSION_API on the server. "
        "Summarize and outline work locally without it."
    )


COMMAND_SCHEMA = (
    'Return ONLY a JSON object, no markdown fences, with keys: '
    '"operation" (one of replace_all, remove_page, set_title, add_watermark, summarize, unknown), '
    '"find", "replace", "page" (1-based integer or null), "title", "text", "explanation". '
    "Command: "
)


def parse_command_local(command: str) -> dict:
    """Deterministic parser for the common commands; used without a key and as a sanity layer."""
    c = command.strip()
    m = re.search(r"replace (?:every occurrence of |all )?['\"](.+?)['\"] with ['\"](.+?)['\"]", c, re.I)
    if m:
        return {"operation": "replace_all", "find": m.group(1), "replace": m.group(2), "explanation": "Replace all occurrences"}
    m = re.search(r"replace (?:every occurrence of |all )?(.+?) with (.+)$", c, re.I)
    if m and "page" not in c.lower():
        return {"operation": "replace_all", "find": m.group(1).strip(" '\""), "replace": m.group(2).strip(" '\""), "explanation": "Replace all occurrences"}
    m = re.search(r"(?:remove|delete) (?:the )?(\d+)(?:st|nd|rd|th)? page", c, re.I)
    if m:
        return {"operation": "remove_page", "page": int(m.group(1)), "explanation": f"Remove page {m.group(1)}"}
    words = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
    m = re.search(r"(?:remove|delete) the (first|second|third|fourth|fifth|last) page", c, re.I)
    if m:
        return {"operation": "remove_page", "page": words[m.group(1).lower()], "explanation": f"Remove the {m.group(1)} page"}
    m = re.search(r"change the title to ['\"]?(.+?)['\"]?$", c, re.I)
    if m:
        return {"operation": "set_title", "title": m.group(1), "explanation": "Set document title metadata"}
    m = re.search(r"(?:add )?(?:a )?watermark ['\"]?(.+?)['\"]?$", c, re.I)
    if m:
        return {"operation": "add_watermark", "text": m.group(1), "explanation": "Add watermark to every page"}
    if "summar" in c.lower():
        return {"operation": "summarize", "explanation": "Summarize the document"}
    return {"operation": "unknown", "explanation": "Could not map this command to a supported operation"}


async def parse_command(command: str) -> dict:
    local = parse_command_local(command)
    if local["operation"] != "unknown" or not ai_configured():
        return {**local, "engine": "local-parser"}
    raw = await gemini_generate(COMMAND_SCHEMA + command)
    try:
        plan = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M))
        plan["engine"] = f"gemini:{DEFAULT_MODEL}"
        return plan
    except json.JSONDecodeError:
        return {**local, "engine": "local-parser", "explanation": "AI plan was not valid JSON; no action taken"}
