"""Free LLM audit summary & explanation helpers for TrustChain AI (Gemini + Groq)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
SUPPORTED_FREE_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]
_ENV_FILES = [
    Path(__file__).resolve().parents[2] / ".env",
    Path(__file__).resolve().parents[1] / ".env",
]

SYSTEM_INSTRUCTION = (
    "You are an objective AI Risk & Compliance Analyst assisting loan underwriters in TrustChain AI. "
    "Summarize the deterministic audit findings concisely in 3 short bulleted sections: "
    "1) Decision Summary, 2) Evidence & Conflict Findings, 3) Recommended Reviewer Action. "
    "Never contradict the final audited decision, never invent data not present in the payload, "
    "and note that the Trust Score is a deterministic heuristic rather than a calibrated probability."
)


def _read_dotenv_value(var_names: Tuple[str, ...]) -> str:
    """Read the first matching non-empty variable from local .env files."""
    for env_path in _ENV_FILES:
        if not env_path.exists():
            continue
        try:
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() in var_names:
                    cleaned = val.strip().strip('"').strip("'")
                    if cleaned:
                        return cleaned
        except OSError:
            continue
    return ""


def _resolve_var(var_names: Tuple[str, ...]) -> str:
    for name in var_names:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    try:
        import streamlit as st

        for name in var_names:
            if name in st.secrets and str(st.secrets[name]).strip():
                return str(st.secrets[name]).strip()
    except Exception:
        pass
    return _read_dotenv_value(var_names)


def resolve_api_key(session_key: Optional[str] = None) -> str:
    """Return a Gemini API key from session input, env vars, secrets, or .env."""
    if session_key and session_key.strip():
        return session_key.strip()
    return _resolve_var(("GEMINI_API_KEY", "GOOGLE_API_KEY"))


def resolve_groq_key() -> str:
    """Return a Groq API key from env vars, secrets, or .env."""
    return _resolve_var(("GROQ_API_KEY",))


def get_active_llm_config() -> Tuple[str, str, str]:
    """Return ``(provider, model_name, api_key)`` preferring Groq if set, else Gemini."""
    groq_key = resolve_groq_key()
    if groq_key:
        return ("groq", DEFAULT_GROQ_MODEL, groq_key)
    gemini_key = resolve_api_key()
    if gemini_key:
        return ("gemini", DEFAULT_GEMINI_MODEL, gemini_key)
    return ("none", DEFAULT_GROQ_MODEL, "")


def _build_audit_prompt(
    case_id: str,
    final_status: str,
    decision: Dict[str, Any],
    evidence: List[Any],
    audit: Any,
) -> str:
    payload = {
        "case_id": case_id,
        "final_audited_decision": final_status,
        "initial_engine_decision": decision.get("decision"),
        "engine_reasons": decision.get("reasons", []),
        "compliant": audit.compliant,
        "heuristic_trust_score_pct": round(float(audit.evidence_quality_score) * 100.0, 1),
        "audit_notes": audit.notes,
        "conflicts": [
            {
                "field": c.field,
                "values": [{"value": e.value, "source": e.source, "reliability": e.reliability_score} for e in c.evidences],
            }
            for c in audit.conflicts
        ],
        "policy_checks": [pc.to_dict() for pc in audit.policy_checks],
        "evidence_summary": [
            {"field": ev.field, "value": ev.value, "source": ev.source, "status": ev.status, "reliability": ev.reliability_score}
            for ev in evidence
        ],
    }
    return (
        "Generate a crisp underwriter audit brief for the following verified TrustChain AI case:\n\n"
        + json.dumps(payload, indent=2)
    )


def generate_groq_explanation(
    case_id: str,
    final_status: str,
    decision: Dict[str, Any],
    evidence: List[Any],
    audit: Any,
    api_key: str,
    model_name: str = DEFAULT_GROQ_MODEL,
) -> Dict[str, Any]:
    """Call Groq OpenAI-compatible Chat Completions API (free tier, no card required)."""
    prompt = _build_audit_prompt(case_id, final_status, decision, evidence, audit)
    t0 = time.perf_counter()
    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model_name,
                "messages": [
                    {"role": "system", "content": SYSTEM_INSTRUCTION},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 500,
            },
            timeout=30,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if resp.status_code >= 400:
            return {
                "ok": False,
                "error": f"Groq API error {resp.status_code}: {resp.text}",
                "model": model_name,
                "provider": "Groq API (Free Tier)",
                "latency_ms": latency_ms,
            }
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return {
            "ok": True,
            "text": text,
            "model": model_name,
            "provider": "Groq API (Free Tier)",
            "latency_ms": latency_ms,
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": False,
            "error": str(exc),
            "model": model_name,
            "provider": "Groq API (Free Tier)",
            "latency_ms": latency_ms,
        }


def generate_gemini_explanation(
    case_id: str,
    final_status: str,
    decision: Dict[str, Any],
    evidence: List[Any],
    audit: Any,
    api_key: str,
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> Dict[str, Any]:
    """Call Gemini Interactions API to generate an audited explanation + token/latency metrics."""
    if not api_key:
        return {
            "ok": False,
            "error": "No Gemini API key configured.",
            "model": model_name,
        }

    try:
        from google import genai
    except ImportError as exc:
        return {
            "ok": False,
            "error": f"google-genai SDK is not installed: {exc}",
            "model": model_name,
        }

    prompt = _build_audit_prompt(case_id, final_status, decision, evidence, audit)
    t0 = time.perf_counter()
    try:
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(
            model=model_name,
            input=prompt,
            system_instruction=SYSTEM_INSTRUCTION,
            store=False,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = getattr(interaction, "usage", None)
        return {
            "ok": True,
            "text": interaction.output_text or "(Empty response returned by Gemini API.)",
            "model": model_name,
            "provider": "Google Gemini API (Free Tier)",
            "latency_ms": latency_ms,
            "input_tokens": getattr(usage, "total_input_tokens", None) if usage else None,
            "output_tokens": getattr(usage, "total_output_tokens", None) if usage else None,
            "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": False,
            "error": str(exc),
            "model": model_name,
            "provider": "Google Gemini API",
            "latency_ms": latency_ms,
        }


def generate_audit_explanation(
    case_id: str,
    final_status: str,
    decision: Dict[str, Any],
    evidence: List[Any],
    audit: Any,
) -> Dict[str, Any]:
    """Generate an underwriter explanation using the active free LLM provider."""
    provider, model_name, api_key = get_active_llm_config()
    if provider == "groq":
        return generate_groq_explanation(
            case_id, final_status, decision, evidence, audit, api_key=api_key, model_name=model_name
        )
    if provider == "gemini":
        return generate_gemini_explanation(
            case_id, final_status, decision, evidence, audit, api_key=api_key, model_name=model_name
        )
    return {
        "ok": False,
        "error": "No GROQ_API_KEY or GEMINI_API_KEY configured in .env or environment.",
        "model": model_name,
    }
