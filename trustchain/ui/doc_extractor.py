"""Income document parser & Groq Vision/LLM extraction helper for TrustChain AI."""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any, Dict, Optional

import requests
from PIL import Image
from pypdf import PdfReader

from .llm_explainer import DEFAULT_GROQ_MODEL, resolve_groq_key

GROQ_VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"

_EXTRACT_SYSTEM = (
    "You extract loan-application financial fields from an uploaded income document (payslip, bank statement, or summary). "
    "Return ONLY a valid JSON object with these exact keys: "
    '{"monthly_income": number_or_null, "existing_emi": number_or_null, '
    '"employment_years": number_or_null, "credit_score": integer_or_null}. '
    "Convert annual salary to monthly by dividing by 12 only if explicitly labeled annual; otherwise use monthly net/gross income. "
    "If a field is not present in the document, return null for that key. Output JSON only, no markdown fences."
)


def _to_number(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[^\d.]", "", str(val).replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _normalize_extracted(raw: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    inc = _to_number(raw.get("monthly_income"))
    if inc is not None and inc > 0:
        out["monthly_income"] = round(inc, 2)

    emi = _to_number(raw.get("existing_emi"))
    if emi is not None and emi >= 0:
        out["existing_emi"] = round(emi, 2)

    yrs = _to_number(raw.get("employment_years"))
    if yrs is not None and 0.0 <= yrs <= 60.0:
        out["employment_years"] = round(yrs, 2)

    cs = _to_number(raw.get("credit_score"))
    if cs is not None and 300 <= cs <= 900:
        out["credit_score"] = int(round(cs))

    return out


def _parse_json_response(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(0)
    data = json.loads(cleaned)
    return _normalize_extracted(data if isinstance(data, dict) else {})


def _regex_extract_fields(text: str) -> Dict[str, Any]:
    """Deterministic fallback regex extraction for structured text/PDF documents."""
    patterns = {
        "monthly_income": r"(?:monthly[_\s]*income|net[_\s]*pay|gross[_\s]*salary|salary|income)\s*[:=\-]\s*(?:₹|INR|Rs\.?|\$)?\s*([\d,]+(?:\.\d+)?)",
        "existing_emi": r"(?:existing[_\s]*emi|monthly[_\s]*emi|emi|loan[_\s]*deduction)\s*[:=\-]\s*(?:₹|INR|Rs\.?|\$)?\s*([\d,]+(?:\.\d+)?)",
        "employment_years": r"(?:employment[_\s]*years|tenure|experience|years[_\s]*of[_\s]*service)\s*[:=\-]\s*([\d]+(?:\.\d+)?)",
        "credit_score": r"(?:credit[_\s]*score|cibil)\s*[:=\-]\s*(\d{3})",
    }
    raw: Dict[str, Any] = {}
    for field, pat in patterns.items():
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            raw[field] = match.group(1)
    return _normalize_extracted(raw)


def _extract_with_groq_text(text: str, api_key: str) -> Dict[str, Any]:
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": DEFAULT_GROQ_MODEL,
            "messages": [
                {"role": "system", "content": _EXTRACT_SYSTEM},
                {"role": "user", "content": f"Document text:\n\n{text[:12000]}"},
            ],
            "temperature": 0.0,
            "max_tokens": 300,
        },
        timeout=30,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _parse_json_response(content)


def _extract_with_groq_vision(image_bytes: bytes, api_key: str) -> Dict[str, Any]:
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((1600, 1600))
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": GROQ_VISION_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _EXTRACT_SYSTEM},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }
            ],
            "temperature": 0.0,
            "max_tokens": 300,
        },
        timeout=35,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _parse_json_response(content)


def extract_fields_from_document(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Extract income, EMI, tenure (and optional credit score) from an uploaded document."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    groq_key = resolve_groq_key()

    if ext == "json":
        try:
            parsed = json.loads(file_bytes.decode("utf-8"))
            if isinstance(parsed, dict) and isinstance(parsed.get("case"), dict):
                parsed = parsed["case"]
            if isinstance(parsed, dict) and isinstance(parsed.get("monthly_income"), list):
                vals = [_to_number(x.get("value")) for x in parsed["monthly_income"] if isinstance(x, dict)]
                vals = [v for v in vals if v is not None]
                if vals:
                    parsed = {**parsed, "monthly_income": sum(vals) / len(vals)}
            fields = _normalize_extracted(parsed if isinstance(parsed, dict) else {})
            return {"ok": True, "fields": fields, "method": "Structured JSON parser"}
        except Exception as exc:
            return {"ok": False, "error": f"Invalid JSON document: {exc}", "fields": {}}

    if ext in {"png", "jpg", "jpeg", "webp"}:
        if not groq_key:
            return {
                "ok": False,
                "error": "Image OCR requires GROQ_API_KEY in .env (or upload a .pdf / .txt / .json file).",
                "fields": {},
            }
        try:
            fields = _extract_with_groq_vision(file_bytes, groq_key)
            return {"ok": True, "fields": fields, "method": f"Groq Vision ({GROQ_VISION_MODEL})"}
        except Exception as exc:
            return {"ok": False, "error": f"Vision extraction failed: {exc}", "fields": {}}

    # PDF or plain-text/CSV/Markdown
    text = ""
    if ext == "pdf":
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
        except Exception as exc:
            return {"ok": False, "error": f"Could not read PDF: {exc}", "fields": {}}
        if not text:
            return {
                "ok": False,
                "error": "No selectable text found in PDF (scanned image PDFs can be uploaded as PNG/JPG).",
                "fields": {},
            }
    else:
        text = file_bytes.decode("utf-8", errors="ignore").strip()

    regex_fields = _regex_extract_fields(text)
    if groq_key and text:
        try:
            llm_fields = _extract_with_groq_text(text, groq_key)
            merged = {**regex_fields, **llm_fields}
            return {"ok": True, "fields": merged, "method": f"Groq LLM ({DEFAULT_GROQ_MODEL}) + parser"}
        except Exception:
            pass

    return {"ok": True, "fields": regex_fields, "method": "Local text/regex parser"}
