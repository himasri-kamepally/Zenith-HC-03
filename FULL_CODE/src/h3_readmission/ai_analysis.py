"""Grounded AI clinical analysis helper using optional Groq LLM synthesis with deterministic SHAP fallback.

Note: Never fabricates clinical data or alters calibrated CatBoost discharge probabilities.
Demographic attributes such as sex are omitted from LLM prompts to enforce zero narrative bias.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


def _deterministic_synthesis(summary: dict[str, Any], fallback_reason: str | None = None) -> dict[str, Any]:
    risk_pct = float(summary.get("calibrated_risk_score", 0.0)) * 100.0
    cat = summary.get("clinical_risk_category") or {}
    cat_label = cat.get("category_label", "General Clinical Care")
    cat_reason = cat.get("category_reason", "")
    pos = summary.get("top_risk_increasing") or []
    drivers_txt = ", ".join(p.get("readable", "") for p in pos[:3] if p.get("readable")) or "baseline discharge profile"
    outcome = summary.get("post_discharge_outcome") or {}
    traj = outcome.get("symptom_trajectory")
    outcome_note = (
        f" Post-discharge trajectory recorded as '{traj}' (reporting: {outcome.get('reporting_status', 'unknown')})."
        if traj
        else ""
    )

    return {
        "analysis_source": "deterministic_shap_grounded",
        "model": None,
        "fallback_reason": fallback_reason,
        "why_high_risk": (
            f"Calibrated 30-day unplanned readmission probability is {risk_pct:.1f}% based on recorded discharge drivers "
            f"({drivers_txt}).{outcome_note}"
        ),
        "surgical_or_clinical_focus": cat_reason or f"Categorized under {cat_label}.",
        "bias_neutrality_note": "Evaluated strictly on recorded diagnoses, surgical procedures, utilization history, medications, and labs without sex/gender weighting.",
        "recommended_watchpoints": (
            "Escalate urgent clinician check for surgical wound, fluid overload, or worsening symptoms."
            if cat.get("category_code") == "SURGICAL_OPERATION" or traj == "worsening"
            else "Complete scheduled outreach follow-up and monitor post-discharge symptom check-ins."
        ),
    }


def synthesize_clinical_explanation(summary: dict[str, Any], *, timeout_sec: float = 5.0) -> dict[str, Any]:
    """Generate structured grounded AI clinical notes via Groq API when GROQ_API_KEY is configured."""
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        return _deterministic_synthesis(summary, fallback_reason="GROQ_API_KEY not configured")

    model = os.environ.get("H3_GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL
    # Strip demographic identifiers (sex/payer) before LLM prompt to prevent spurious narrative bias.
    safe_context = {
        "calibrated_risk_pct": round(float(summary.get("calibrated_risk_score", 0.0)) * 100.0, 2),
        "clinical_risk_category": summary.get("clinical_risk_category"),
        "primary_dx": summary.get("primary_dx"),
        "department": summary.get("department"),
        "procedures": summary.get("procedures"),
        "medications_count": summary.get("n_discharge_medications"),
        "prior_admissions_6m": summary.get("prior_admissions_6m"),
        "followup_scheduled": summary.get("followup_scheduled"),
        "top_risk_increasing_shap": summary.get("top_risk_increasing", [])[:4],
        "top_protective_shap": summary.get("top_protective", [])[:2],
        "post_discharge_outcome": summary.get("post_discharge_outcome"),
    }

    system_prompt = (
        "You are a hospital clinical decision-support explainer for synthetic discharge data. "
        "Explain ONLY the facts in the JSON context. Never invent measurements, never diagnose, "
        "and never reference gender, sex, or demographic stereotypes. Focus clearly on surgical/operative "
        "vs complex medical vs mild febrile risk distinction, why the ML risk arose, and clear watchpoints. "
        "Return strict JSON with keys: why_high_risk, surgical_or_clinical_focus, bias_neutrality_note, recommended_watchpoints."
    )
    payload = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": 800,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(safe_context)},
        ],
    }

    try:
        resp = httpx.post(
            GROQ_ENDPOINT,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=timeout_sec,
        )
        resp.raise_for_status()
        raw = resp.json()
        content = raw["choices"][0]["message"]["content"]
        parsed = json.loads(content)

        def _as_text(val: Any) -> str:
            if isinstance(val, list):
                return "; ".join(str(x).strip() for x in val if str(x).strip())
            return str(val or "").strip()

        return {
            "analysis_source": "groq_llm_grounded",
            "model": model,
            "fallback_reason": None,
            "why_high_risk": _as_text(parsed.get("why_high_risk")),
            "surgical_or_clinical_focus": _as_text(parsed.get("surgical_or_clinical_focus")),
            "bias_neutrality_note": _as_text(parsed.get("bias_neutrality_note")),
            "recommended_watchpoints": _as_text(parsed.get("recommended_watchpoints")),
        }
    except (httpx.HTTPError, KeyError, IndexError, ValueError, OSError) as exc:
        return _deterministic_synthesis(summary, fallback_reason=f"Groq fallback: {type(exc).__name__}")
