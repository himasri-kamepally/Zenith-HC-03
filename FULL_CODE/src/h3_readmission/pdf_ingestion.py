"""Secure multi-document text-based PDF parsing, unit normalization, and conflict detection.

Uses pypdf (BSD-3-Clause, pure Python). Uploaded documents are treated strictly as untrusted
data; embedded instructions or directives are never executed, evaluated, or summarized into
unverified clinical claims. Missing clinical values are never invented.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from typing import Any

import pandas as pd
from pypdf import PdfReader

from h3_readmission.icd10 import ICD10Normalizer
from h3_readmission.onboarding import (
    ALL_TARGET_COLUMNS,
    MANDATORY_BULK_FIELDS,
    _normalize_followup,
    _normalize_sex,
    _parse_flexible_date,
    format_and_validate_upload,
)

MAX_PDF_FILE_BYTES = 10 * 1024 * 1024
MAX_PDF_BATCH_BYTES = 25 * 1024 * 1024
MAX_PDF_FILES = 10
MAX_PDF_PAGES = 50
ALLOWED_DOCUMENT_TYPES = {
    "discharge_summary",
    "lab_report",
    "medication_record",
    "admission_discharge",
}

_DIRECTIVE_PATTERN = re.compile(
    r"(?:ignore\s+previous\s+instructions|<script|javascript:|os\.system|subprocess\.|__import__\(|curl\s+http)",
    re.IGNORECASE,
)
_ICD10_TOKEN_RE = re.compile(r"\b([A-TV-Z][0-9]{2}(?:\.[0-9A-TV-Z]{1,4})?)\b", re.IGNORECASE)
_ICD10_PAIR_RE = re.compile(r"\b([A-TV-Z][0-9]{2}(?:\.[0-9A-TV-Z]{1,4})?)\s*(?:[-–:]\s*([^\n\r;]+))?", re.IGNORECASE)


@dataclass(frozen=True)
class FieldCandidate:
    field: str
    value: Any
    unit: str | None
    raw_value: str
    raw_unit: str | None
    document_id: str
    filename: str
    page_number: int
    snippet: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "unit": self.unit,
            "raw_value": self.raw_value,
            "raw_unit": self.raw_unit,
            "document_id": self.document_id,
            "filename": self.filename,
            "page_number": self.page_number,
            "snippet": self.snippet,
        }


def _sanitize_pdf_text(text: str) -> tuple[str, bool]:
    """Remove control characters and detect directive-like payloads without executing them."""
    has_directive = bool(_DIRECTIVE_PATTERN.search(text))
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    return cleaned, has_directive


def _convert_lab_value(field: str, num: float, unit_raw: str | None) -> tuple[float, str]:
    u = (unit_raw or "").strip().lower().replace("µ", "u").replace("μ", "u")
    if field == "hb_g_dl":
        if u in ("g/l", "gm/l"):
            return round(num / 10.0, 2), "g/dL"
        if u in ("mmol/l",):
            return round(num * 1.611, 2), "g/dL"
        return round(num, 2), "g/dL"
    if field == "creatinine_mg_dl":
        if u in ("umol/l", "mcmol/l", "micromol/l"):
            return round(num / 88.4, 2), "mg/dL"
        return round(num, 2), "mg/dL"
    if field == "sodium_mmol_l":
        return round(num, 1), "mmol/L"
    if field == "potassium_mmol_l":
        return round(num, 2), "mmol/L"
    if field == "albumin_g_dl":
        if u in ("g/l", "gm/l"):
            return round(num / 10.0, 2), "g/dL"
        return round(num, 2), "g/dL"
    if field == "hba1c_pct":
        return round(num, 2), "%"
    if field == "wbc_10e9_l":
        if u in ("/ul", "cells/ul", "/mm3", "cmm", "/cumm"):
            return round(num / 1000.0, 2), "10^9/L"
        return round(num, 2), "10^9/L"
    return num, unit_raw or ""


def _extract_candidates_from_page(
    *,
    text: str,
    document_id: str,
    filename: str,
    page_number: int,
) -> list[FieldCandidate]:
    """Deterministically parse clinical ML fields with document/page provenance."""
    found: list[FieldCandidate] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    def _add(field: str, value: Any, unit: str | None, raw_val: str, raw_unit: str | None, snippet: str) -> None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return
        found.append(
            FieldCandidate(
                field=field,
                value=value,
                unit=unit,
                raw_value=raw_val,
                raw_unit=raw_unit,
                document_id=document_id,
                filename=filename,
                page_number=page_number,
                snippet=snippet[:180],
            )
        )

    for line in lines:
        m = re.match(
            r"^(?:Encounter\s*ID|IPD\s*(?:No|Number|ID)?|Visit\s*ID|Admission\s*ID)\s*[:#-]\s*([A-Za-z0-9._-]+)",
            line,
            re.IGNORECASE,
        )
        if m:
            _add("encounter_id", m.group(1).strip(), None, m.group(1), None, line)

        m = re.match(
            r"^(?:Patient\s*ID|UHID|MRN|Medical\s*Record\s*(?:No|Number))\s*[:#-]\s*([A-Za-z0-9._-]+)",
            line,
            re.IGNORECASE,
        )
        if m:
            _add("patient_id", m.group(1).strip(), None, m.group(1), None, line)

        m = re.match(
            r"^(?:Admit\s*Date|Admission\s*Date|Date\s*of\s*Admission|DOA)\s*[:#-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            norm = _parse_flexible_date(m.group(1).strip())
            if norm:
                _add("admit_date", norm, "ISO-8601", m.group(1).strip(), None, line)

        m = re.match(
            r"^(?:Discharge\s*Date|Date\s*of\s*Discharge|DOD)\s*[:#-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            norm = _parse_flexible_date(m.group(1).strip())
            if norm:
                _add("discharge_date", norm, "ISO-8601", m.group(1).strip(), None, line)

        m = re.match(r"^(?:Age|Patient\s*Age)\s*[:#-]\s*(\d{1,3})\b", line, re.IGNORECASE)
        if m:
            age_n = int(m.group(1))
            if 18 <= age_n <= 120:
                _add("age", age_n, "years", m.group(1), "years", line)

        m = re.match(r"^(?:Sex|Gender)\s*[:#-]\s*([A-Za-z-]+)", line, re.IGNORECASE)
        if m:
            sx = _normalize_sex(m.group(1))
            if sx in ("M", "F", "Other"):
                _add("sex", sx, None, m.group(1), None, line)

        m = re.match(r"^(?:Payer(?:\s*Type)?|Insurance(?:\s*Scheme)?|Scheme)\s*[:#-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            _add("payer_type", m.group(1).strip(), None, m.group(1).strip(), None, line)

        m = re.match(r"^(?:Admission\s*Type|Entry\s*Mode)\s*[:#-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            _add("admission_type", m.group(1).strip(), None, m.group(1).strip(), None, line)

        m = re.match(r"^(?:Department|Specialty|Clinical\s*Unit|Ward)\s*[:#-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            _add("department", m.group(1).strip(), None, m.group(1).strip(), None, line)

        m = re.match(r"^(?:Length\s*of\s*Stay(?:\s*\(days\))?|LOS)\s*[:#-]\s*(\d+)\b", line, re.IGNORECASE)
        if m:
            _add("length_of_stay_days", max(1, int(m.group(1))), "days", m.group(1), "days", line)

        m = re.match(
            r"^(?:Discharge\s*Disposition|Disposition|Discharged\s*To)\s*[:#-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            _add("discharge_disposition", m.group(1).strip(), None, m.group(1).strip(), None, line)

        m = re.match(
            r"^(?:Primary\s*Diagnosis(?:\s*Code)?|Primary\s*Dx(?:\s*Code)?)\s*[:#-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            raw_dx = m.group(1).strip()
            dx_match = _ICD10_PAIR_RE.search(raw_dx)
            if dx_match:
                code = dx_match.group(1).upper()
                _add("primary_dx_code", code, "ICD-10", code, None, line)
                if dx_match.group(2) and dx_match.group(2).strip():
                    _add("primary_dx_desc", dx_match.group(2).strip(), None, dx_match.group(2).strip(), None, line)

        m = re.match(
            r"^(?:Secondary\s*Diagnos(?:is|es)(?:\s*Codes)?|Secondary\s*Dx(?:\s*Codes)?|Comorbidities)\s*[:#-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            codes = [c.upper() for c in _ICD10_TOKEN_RE.findall(m.group(1))]
            if codes:
                dedup_codes = list(dict.fromkeys(codes))
                _add("secondary_dx_codes", ",".join(dedup_codes), "ICD-10", m.group(1).strip(), None, line)
                _add("n_secondary_dx", len(dedup_codes), "count", str(len(dedup_codes)), "count", line)

        m = re.match(r"^(?:Procedures(?:\s*Performed)?|Inpatient\s*Procedures)\s*[:#-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            _add("procedures", m.group(1).strip(), None, m.group(1).strip(), None, line)

        m = re.match(r"^(?:Prior\s*Admissions?\s*\(?6m\)?|Admissions?\s*(?:Last|Past)\s*6\s*Months?)\s*[:#-]\s*(\d+)\b", line, re.IGNORECASE)
        if m:
            _add("prior_admissions_6m", int(m.group(1)), "count", m.group(1), "count", line)

        m = re.match(r"^(?:Prior\s*Admissions?\s*\(?12m\)?|Admissions?\s*(?:Last|Past)\s*12\s*Months?)\s*[:#-]\s*(\d+)\b", line, re.IGNORECASE)
        if m:
            _add("prior_admissions_12m", int(m.group(1)), "count", m.group(1), "count", line)

        m = re.match(r"^(?:Prior\s*ED\s*Visits?\s*\(?12m\)?|ED\s*Visits?\s*(?:Last|Past)\s*12\s*Months?)\s*[:#-]\s*(\d+)\b", line, re.IGNORECASE)
        if m:
            _add("prior_ed_visits_12m", int(m.group(1)), "count", m.group(1), "count", line)

        m = re.match(r"^(?:Days\s*Since\s*Last\s*Discharge)\s*[:#-]\s*(\d+)\b", line, re.IGNORECASE)
        if m:
            _add("days_since_last_discharge", float(m.group(1)), "days", m.group(1), "days", line)

        m = re.match(
            r"^(?:(?:Number\s*of\s*)?Discharge\s*Medications(?:\s*Count)?|Medications?\s*Count|Active\s*Meds\s*Listed)\s*[:#-]\s*(\d+)\b",
            line,
            re.IGNORECASE,
        )
        if m:
            _add("n_discharge_medications", int(m.group(1)), "count", m.group(1), "count", line)

        m = re.match(
            r"^(?:Follow[\s-]*up\s*(?:Scheduled|Appointment)?)\s*[:#-]\s*([A-Za-z0-9 _-]+)$",
            line,
            re.IGNORECASE,
        )
        if m:
            fup = _normalize_followup(m.group(1).strip())
            if isinstance(fup, str) and fup in ("Y", "N"):
                _add("followup_scheduled", fup, None, m.group(1).strip(), None, line)

        # Laboratory analytes with unit normalization
        lab_specs = [
            ("hb_g_dl", r"(?:Hemoglobin|Haemoglobin|Hb|Hgb)"),
            ("creatinine_mg_dl", r"(?:Serum\s*Creatinine|Creatinine|Cr)"),
            ("sodium_mmol_l", r"(?:Serum\s*Sodium|Sodium|Na)"),
            ("potassium_mmol_l", r"(?:Serum\s*Potassium|Potassium|K)"),
            ("albumin_g_dl", r"(?:Serum\s*Albumin|Albumin|Alb)"),
            ("hba1c_pct", r"(?:HbA1c|Glycated\s*Hemoglobin|A1c)"),
            ("wbc_10e9_l", r"(?:Total\s*WBC|WBC|White\s*Blood\s*Cells|TLC)"),
        ]
        for field_name, label_pat in lab_specs:
            lm = re.match(
                rf"^(?:{label_pat})\s*[:=-]\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z0-9%/^*µμ]+)?\b",
                line,
                re.IGNORECASE,
            )
            if lm:
                raw_num = float(lm.group(1))
                raw_unit = lm.group(2)
                norm_val, norm_unit = _convert_lab_value(field_name, raw_num, raw_unit)
                _add(field_name, norm_val, norm_unit, lm.group(1), raw_unit, line)

    # Fallback: if an explicit count wasn't printed on a medication sheet, count numbered items under Medication section
    if not any(c.field == "n_discharge_medications" for c in found):
        in_meds = False
        med_items: list[str] = []
        for line in lines:
            if re.match(r"^(?:Discharge\s*Medications|Medication\s*List|Current\s*Medications)\b", line, re.IGNORECASE):
                in_meds = True
                continue
            if in_meds:
                if re.match(r"^(?:Follow[\s-]*up|Laboratory|Diagnos|Hospital|Vital|Instructions)\b", line, re.IGNORECASE):
                    break
                if re.match(r"^(?:\d{1,2}[.)]|[-*])\s+[A-Za-z]", line):
                    med_items.append(line)
        if med_items:
            _add(
                "n_discharge_medications",
                len(med_items),
                "count",
                f"{len(med_items)} numbered items",
                "count",
                f"Counted {len(med_items)} listed medication lines",
            )

    return found


def _values_conflict(field: str, a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) > 0.05
    sa = str(a).strip().upper()
    sb = str(b).strip().upper()
    return sa != sb


def parse_pdf_documents_to_draft(
    files: list[tuple[str, bytes, str]],
    *,
    patient_id_hint: str | None = None,
    encounter_id_hint: str | None = None,
    existing_encounter_ids: set[str] | None = None,
    normalizer: ICD10Normalizer | None = None,
) -> dict[str, Any]:
    """Parse 1..10 text-based PDFs into an editable clinical draft with provenance & conflicts."""
    if not files:
        raise ValueError("Upload at least one PDF document.")
    if len(files) > MAX_PDF_FILES:
        raise ValueError(f"Too many PDF files uploaded (maximum {MAX_PDF_FILES} per draft).")

    total_bytes = sum(len(raw) for _, raw, _ in files)
    if total_bytes > MAX_PDF_BATCH_BYTES:
        raise ValueError("Total uploaded PDF payload exceeds the 25 MB draft limit.")

    draft_id = f"PDFDRAFT-{uuid.uuid4().hex[:8].upper()}"
    documents_meta: list[dict[str, Any]] = []
    all_candidates: list[FieldCandidate] = []

    if patient_id_hint and patient_id_hint.strip():
        all_candidates.append(
            FieldCandidate(
                field="patient_id",
                value=patient_id_hint.strip(),
                unit=None,
                raw_value=patient_id_hint.strip(),
                raw_unit=None,
                document_id="hint",
                filename="staff_hint",
                page_number=0,
                snippet="Patient ID supplied with upload request",
            )
        )
    if encounter_id_hint and encounter_id_hint.strip():
        all_candidates.append(
            FieldCandidate(
                field="encounter_id",
                value=encounter_id_hint.strip(),
                unit=None,
                raw_value=encounter_id_hint.strip(),
                raw_unit=None,
                document_id="hint",
                filename="staff_hint",
                page_number=0,
                snippet="Encounter ID supplied with upload request",
            )
        )

    for filename, raw_bytes, doc_type in files:
        clean_name = (filename or "document.pdf").strip()
        if not clean_name.lower().endswith(".pdf"):
            raise ValueError(f"Unsupported file '{clean_name}'; only .pdf files are accepted.")
        if len(raw_bytes) == 0:
            raise ValueError(f"Uploaded file '{clean_name}' is empty.")
        if len(raw_bytes) > MAX_PDF_FILE_BYTES:
            raise ValueError(f"'{clean_name}' exceeds the 10 MB per-file limit.")
        if not raw_bytes.lstrip().startswith(b"%PDF-"):
            raise ValueError(f"'{clean_name}' is not a valid PDF header (%PDF- missing).")

        doc_type_norm = doc_type.strip().lower() if doc_type else "discharge_summary"
        if doc_type_norm not in ALLOWED_DOCUMENT_TYPES:
            raise ValueError(
                f"Unsupported document_type '{doc_type}'. Allowed: {sorted(ALLOWED_DOCUMENT_TYPES)}."
            )

        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            if reader.is_encrypted:
                raise ValueError(f"'{clean_name}' is password-encrypted; supply an unencrypted synthetic PDF.")
            n_pages = len(reader.pages)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Unable to parse PDF '{clean_name}': {exc}") from exc

        if n_pages == 0 or n_pages > MAX_PDF_PAGES:
            raise ValueError(f"'{clean_name}' must contain between 1 and {MAX_PDF_PAGES} pages.")

        doc_id = f"DOC-{uuid.uuid4().hex[:8].upper()}"
        doc_warnings: list[str] = []
        extracted_chars = 0
        for idx, page in enumerate(reader.pages, start=1):
            raw_txt = page.extract_text() or ""
            sanitized, has_directive = _sanitize_pdf_text(raw_txt)
            extracted_chars += len(sanitized.strip())
            if has_directive:
                doc_warnings.append(
                    f"Page {idx}: Ignored directive-like text safely during factual extraction."
                )
            page_candidates = _extract_candidates_from_page(
                text=sanitized,
                document_id=doc_id,
                filename=clean_name,
                page_number=idx,
            )
            all_candidates.extend(page_candidates)

        has_text_layer = extracted_chars >= 20
        if not has_text_layer:
            doc_warnings.append(
                "No extractable text layer found (likely scanned image PDF). Enter values manually in preview."
            )

        documents_meta.append(
            {
                "document_id": doc_id,
                "filename": clean_name,
                "document_type": doc_type_norm,
                "page_count": n_pages,
                "byte_size": len(raw_bytes),
                "content_sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "has_text_layer": has_text_layer,
                "warnings": doc_warnings,
            }
        )

    # Aggregate candidates into extracted_fields, field_provenance, and conflicts
    by_field: dict[str, list[FieldCandidate]] = {}
    for cand in all_candidates:
        by_field.setdefault(cand.field, []).append(cand)

    extracted_fields: dict[str, Any] = {}
    field_provenance: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []

    for field, cands in by_field.items():
        first = cands[0]
        extracted_fields[field] = first.value
        field_provenance[field] = first.to_dict()

        distinct: list[FieldCandidate] = []
        for c in cands:
            if not any(not _values_conflict(field, c.value, d.value) for d in distinct):
                distinct.append(c)
        if len(distinct) > 1:
            conflicts.append(
                {
                    "field": field,
                    "reason": f"Conflicting values extracted across {len(distinct)} sources/pages.",
                    "candidates": [d.to_dict() for d in distinct],
                }
            )

    # Derived helper only from extracted admit_date & discharge_date
    if "length_of_stay_days" not in extracted_fields and "admit_date" in extracted_fields and "discharge_date" in extracted_fields:
        try:
            from datetime import date as _date

            adm = _date.fromisoformat(str(extracted_fields["admit_date"]))
            dis = _date.fromisoformat(str(extracted_fields["discharge_date"]))
            if dis >= adm:
                extracted_fields["length_of_stay_days"] = max(1, (dis - adm).days)
        except ValueError:
            pass

    missing_mandatory = [f for f in MANDATORY_BULK_FIELDS if f not in extracted_fields]
    missing_optional = [f for f in ALL_TARGET_COLUMNS if f not in MANDATORY_BULK_FIELDS and f not in extracted_fields]

    # Run standard HC-03 validation whenever mandatory fields are present (else report missing fields cleanly)
    validation_errors: list[dict[str, str]] = []
    validation_warnings: list[str] = []
    for doc in documents_meta:
        validation_warnings.extend(doc["warnings"])

    if not missing_mandatory:
        val_row = {col: extracted_fields.get(col) for col in ALL_TARGET_COLUMNS}
        if not val_row.get("payer_type"):
            val_row["payer_type"] = "Self-pay"
        if not val_row.get("admission_type"):
            val_row["admission_type"] = "Emergency"
        if val_row.get("n_secondary_dx") is None:
            val_row["n_secondary_dx"] = 0
        if val_row.get("n_discharge_medications") is None:
            val_row["n_discharge_medications"] = 0
        for pcol in ("prior_admissions_6m", "prior_admissions_12m", "prior_ed_visits_12m"):
            if val_row.get(pcol) is None:
                val_row[pcol] = 0
        fmt = format_and_validate_upload(
            pd.DataFrame([val_row]),
            existing_encounter_ids=existing_encounter_ids,
            normalizer=normalizer,
        )
        validation_errors = list(fmt["error_rows"])
    else:
        for mf in missing_mandatory:
            validation_errors.append(
                {"column": mf, "reason": f"Mandatory field '{mf}' not found in uploaded PDF(s).", "raw_value": ""}
            )

    return {
        "draft_id": draft_id,
        "status": "pending_confirmation",
        "documents": documents_meta,
        "extracted_fields": extracted_fields,
        "field_provenance": field_provenance,
        "conflicts": conflicts,
        "missing_mandatory_fields": missing_mandatory,
        "missing_optional_fields": missing_optional,
        "validation": {
            "valid_for_confirmation": len(validation_errors) == 0 and len(conflicts) == 0,
            "errors": validation_errors,
            "warnings": validation_warnings,
        },
        "library_attribution": {"name": "pypdf", "license": "BSD-3-Clause"},
        "non_fabrication_notice": (
            "All values are extracted strictly from uploaded text layers. "
            "Missing fields are flagged rather than invented, and directive text inside PDFs is ignored."
        ),
    }
