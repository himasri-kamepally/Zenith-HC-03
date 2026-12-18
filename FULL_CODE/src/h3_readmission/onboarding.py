"""Intelligent hospital data formatting, CSV/Excel ingestion, column mapping, and validation."""

from __future__ import annotations

import csv
import io
import re
import uuid
import zipfile
from datetime import date, datetime, timedelta
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd

from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.engine import REQUIRED_INPUT_COLS
from h3_readmission.icd10 import ICD10Normalizer
from h3_readmission.preprocessing import LAB_COLS, preprocess_dataframe

# Strict clinical mandatory columns needed before ML prediction; derived/optional columns handled transparently.
MANDATORY_BULK_FIELDS = [
    "age",
    "sex",
    "admit_date",
    "discharge_date",
    "department",
    "primary_dx_code",
    "discharge_disposition",
]

ALL_TARGET_COLUMNS = [*REQUIRED_INPUT_COLS, "primary_dx_desc"]

COLUMN_SYNONYMS: dict[str, list[str]] = {
    "encounter_id": ["encounter_id", "ipd", "ipd_no", "ipd_number", "visit_id", "admission_id", "case_id", "enc_id"],
    "patient_id": ["patient_id", "uhid", "mrn", "patient_uhid", "medical_record_number", "pat_id"],
    "admit_date": ["admit_date", "admission_date", "admit_dt", "doa", "date_of_admission", "admitted_on"],
    "discharge_date": ["discharge_date", "discharge_dt", "dod", "date_of_discharge", "discharged_on"],
    "age": ["age", "age_years", "patient_age", "age_yrs"],
    "sex": ["sex", "gender", "patient_sex"],
    "payer_type": ["payer_type", "payer", "insurance", "insurance_scheme", "payment_mode", "scheme"],
    "admission_type": ["admission_type", "admit_type", "entry_mode", "admission_source"],
    "department": ["department", "dept", "specialty", "ward", "clinical_unit", "service"],
    "primary_dx_code": ["primary_dx_code", "primary_dx", "icd10", "icd_code", "dx_code", "diagnosis_code", "primary_diagnosis_code"],
    "primary_dx_desc": ["primary_dx_desc", "primary_diagnosis", "diagnosis_desc", "diagnosis_description", "dx_description"],
    "secondary_dx_codes": ["secondary_dx_codes", "secondary_dx", "comorbidities", "other_diagnoses", "secondary_icd"],
    "n_secondary_dx": ["n_secondary_dx", "secondary_dx_count", "num_secondary_dx"],
    "procedures": ["procedures", "procedure_notes", "procedures_performed", "interventions_inpatient"],
    "length_of_stay_days": ["length_of_stay_days", "los", "los_days", "stay_days", "hospital_stay_days"],
    "prior_admissions_6m": ["prior_admissions_6m", "prior_admits_6m", "admits_6m", "readmits_6m"],
    "prior_admissions_12m": ["prior_admissions_12m", "prior_admits_12m", "admits_12m", "prior_inpatient_12m"],
    "prior_ed_visits_12m": ["prior_ed_visits_12m", "ed_visits_12m", "er_visits_12m", "emergency_visits_12m"],
    "days_since_last_discharge": ["days_since_last_discharge", "days_since_last_admit", "days_between_stays"],
    "discharge_disposition": ["discharge_disposition", "disposition", "discharge_status", "discharge_type"],
    "n_discharge_medications": ["n_discharge_medications", "discharge_meds", "meds_count", "rx_count", "medication_count"],
    "followup_scheduled": ["followup_scheduled", "followup", "follow_up", "followup_booked", "fup_scheduled"],
    "hb_g_dl": ["hb_g_dl", "hb", "hemoglobin", "haemoglobin", "hgb"],
    "creatinine_mg_dl": ["creatinine_mg_dl", "creatinine", "sr_creatinine", "serum_creatinine", "cr"],
    "sodium_mmol_l": ["sodium_mmol_l", "sodium", "na", "serum_sodium"],
    "potassium_mmol_l": ["potassium_mmol_l", "potassium", "k", "serum_potassium"],
    "albumin_g_dl": ["albumin_g_dl", "albumin", "alb", "serum_albumin"],
    "hba1c_pct": ["hba1c_pct", "hba1c", "a1c", "glycated_hemoglobin"],
    "wbc_10e9_l": ["wbc_10e9_l", "wbc", "total_wbc", "tlc", "white_blood_cells"],
}

SAMPLE_TEMPLATE_ROWS: list[dict[str, Any]] = [
    {
        "encounter_id": "IPD-SYNTH-ONB-001",
        "patient_id": "UHID-SYNTH-ONB-001",
        "admit_date": "2025-11-24",
        "discharge_date": "2025-11-29",
        "age": 68,
        "sex": "M",
        "payer_type": "PM-JAY (Ayushman Bharat)",
        "admission_type": "Emergency",
        "department": "General Medicine",
        "primary_dx_code": "I50.0",
        "primary_dx_desc": "Congestive heart failure",
        "secondary_dx_codes": "E11.9,I10,N18.3",
        "n_secondary_dx": 3,
        "procedures": "IV diuretics; echocardiography",
        "length_of_stay_days": 5,
        "prior_admissions_6m": 1,
        "prior_admissions_12m": 2,
        "prior_ed_visits_12m": 2,
        "days_since_last_discharge": 42,
        "discharge_disposition": "Home",
        "n_discharge_medications": 9,
        "followup_scheduled": "N",
        "hb_g_dl": 10.2,
        "creatinine_mg_dl": 1.65,
        "sodium_mmol_l": 134,
        "potassium_mmol_l": 4.4,
        "albumin_g_dl": 3.1,
        "hba1c_pct": 7.8,
        "wbc_10e9_l": 9.4,
    },
    {
        "encounter_id": "IPD-SYNTH-ONB-002",
        "patient_id": "UHID-SYNTH-ONB-002",
        "admit_date": "2025-11-26",
        "discharge_date": "2025-11-30",
        "age": 54,
        "sex": "F",
        "payer_type": "Self-pay",
        "admission_type": "Elective",
        "department": "Surgery",
        "primary_dx_code": "K80.2",
        "primary_dx_desc": "Calculus of gallbladder without cholecystitis",
        "secondary_dx_codes": "",
        "n_secondary_dx": 0,
        "procedures": "Laparoscopic cholecystectomy",
        "length_of_stay_days": 4,
        "prior_admissions_6m": 0,
        "prior_admissions_12m": 0,
        "prior_ed_visits_12m": 0,
        "days_since_last_discharge": "",
        "discharge_disposition": "Home with self-care advice",
        "n_discharge_medications": 3,
        "followup_scheduled": "Y",
        "hb_g_dl": 12.6,
        "creatinine_mg_dl": 0.85,
        "sodium_mmol_l": 139,
        "potassium_mmol_l": 4.1,
        "albumin_g_dl": "",
        "hba1c_pct": "",
        "wbc_10e9_l": 7.1,
    },
]


def _canonical_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def suggest_column_mapping(source_columns: list[str]) -> dict[str, Any]:
    """Suggest canonical model column names from arbitrary hospital export headers."""
    rev: dict[str, str] = {}
    for target, aliases in COLUMN_SYNONYMS.items():
        for alias in aliases:
            rev[_canonical_header(alias)] = target

    suggested: dict[str, str | None] = {}
    confidence: dict[str, str] = {}
    used_targets: set[str] = set()
    for src in source_columns:
        key = _canonical_header(src)
        target = rev.get(key)
        if target and target not in used_targets:
            suggested[src] = target
            confidence[src] = "exact" if src.strip() == target else "synonym"
            used_targets.add(target)
        else:
            suggested[src] = None
            confidence[src] = "unmapped"

    missing_mandatory = [c for c in MANDATORY_BULK_FIELDS if c not in used_targets]
    return {
        "source_columns": list(source_columns),
        "suggested_mapping": suggested,
        "mapping_confidence": confidence,
        "missing_mandatory_targets": missing_mandatory,
        "available_target_fields": ALL_TARGET_COLUMNS,
        "mandatory_target_fields": MANDATORY_BULK_FIELDS,
    }


def _col_ref_to_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _idx_to_col_letters(idx: int) -> str:
    out = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


MAX_WORKBOOK_BYTES = 20 * 1024 * 1024
MAX_WORKBOOK_PARTS = 512
MAX_WORKSHEET_COLUMNS = 256
MAX_WORKSHEET_ROWS = 2001  # Header plus 2,000 data rows


def _validate_excel_archive(raw_bytes: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as workbook:
            parts = workbook.infolist()
            if len(parts) > MAX_WORKBOOK_PARTS or sum(part.file_size for part in parts) > MAX_WORKBOOK_BYTES:
                raise ValueError("Excel workbook exceeds expanded size or entry limit.")
    except zipfile.BadZipFile as exc:
        raise ValueError("The Excel workbook is invalid. Upload a valid .xlsx file.") from exc


def _read_workbook_xml(workbook: zipfile.ZipFile, name: str) -> ET.Element:
    content = workbook.read(name)
    # OOXML sheets do not need custom XML entity declarations.
    if b"<!DOCTYPE" in content.upper().replace(b"\x00", b""):
        raise ValueError("Excel worksheets with XML document type declarations are unsupported.")
    try:
        return ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError("The Excel workbook contains invalid worksheet XML.") from exc


def _read_xlsx_stdlib(raw_bytes: bytes) -> pd.DataFrame:
    """Minimal standalone OOXML (.xlsx) first-sheet reader using stdlib zipfile + XML."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        names = set(zf.namelist())
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = _read_workbook_xml(zf, "xl/sharedStrings.xml")
            for si in ss_root:
                txt = "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t")
                shared_strings.append(txt)

        sheet_candidates = sorted(
            n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        if not sheet_candidates:
            raise ValueError("Excel workbook has no worksheet XML entries.")
        ws_root = _read_workbook_xml(zf, sheet_candidates[0])

        rows_dict: list[dict[int, str]] = []
        max_col = 0
        for elem in ws_root.iter():
            if not (elem.tag.endswith("}row") or elem.tag == "row"):
                continue
            row_map: dict[int, str] = {}
            fallback_idx = 0
            for cell in elem:
                if not (cell.tag.endswith("}c") or cell.tag == "c"):
                    continue
                ref = cell.attrib.get("r", "")
                c_idx = _col_ref_to_idx(ref) if ref else fallback_idx
                if c_idx >= MAX_WORKSHEET_COLUMNS:
                    raise ValueError("Excel workbook exceeds the 256-column limit.")
                fallback_idx = c_idx + 1
                max_col = max(max_col, c_idx + 1)
                ctype = cell.attrib.get("t", "")
                val_text = ""
                if ctype == "inlineStr":
                    val_text = "".join(t.text or "" for t in cell.iter() if t.tag.endswith("}t") or t.tag == "t")
                else:
                    v_el = next((ch for ch in cell if ch.tag.endswith("}v") or ch.tag == "v"), None)
                    raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                    if ctype == "s" and raw_v != "":
                        s_i = int(float(raw_v))
                        val_text = shared_strings[s_i] if 0 <= s_i < len(shared_strings) else raw_v
                    else:
                        val_text = raw_v
                row_map[c_idx] = val_text
            if any(v != "" for v in row_map.values()):
                rows_dict.append(row_map)
                if len(rows_dict) > MAX_WORKSHEET_ROWS:
                    raise ValueError("Excel workbook exceeds the 2,000-data-row limit.")

        if not rows_dict or max_col == 0:
            return pd.DataFrame()
        headers = [rows_dict[0].get(c, f"col_{c+1}").strip() or f"col_{c+1}" for c in range(max_col)]
        records = []
        for rm in rows_dict[1:]:
            rec = {headers[c]: (rm.get(c, "") if rm.get(c, "") != "" else np.nan) for c in range(max_col)}
            records.append(rec)
        return pd.DataFrame(records, columns=headers)


def parse_tabular_upload(raw_bytes: bytes, filename: str) -> pd.DataFrame:
    """Parse CSV or Excel (.xlsx/.xls) bytes into a raw string-preserving DataFrame."""
    lower = filename.strip().lower()
    if lower.endswith((".xlsx", ".xlsm")):
        _validate_excel_archive(raw_bytes)
        try:
            import openpyxl  # noqa: F401

            df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str, engine="openpyxl", nrows=MAX_WORKSHEET_ROWS)
        except ImportError:
            df = _read_xlsx_stdlib(raw_bytes)
        if len(df.columns) > MAX_WORKSHEET_COLUMNS or len(df) >= MAX_WORKSHEET_ROWS:
            raise ValueError("Excel workbook exceeds the row or column limit.")
        df.columns = [str(c).strip() for c in df.columns]
        return df.dropna(how="all").reset_index(drop=True)

    if lower.endswith(".xls"):
        try:
            df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str)
            df.columns = [str(c).strip() for c in df.columns]
            return df.dropna(how="all").reset_index(drop=True)
        except Exception as exc:
            raise ValueError("Legacy .xls binary format requires openpyxl/xlrd; please save as .xlsx or .csv.") from exc

    # Default CSV
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=True)
            df.columns = [str(c).strip() for c in df.columns]
            return df.dropna(how="all").reset_index(drop=True)
        except UnicodeDecodeError:
            continue
    raise ValueError("Unable to decode CSV file as UTF-8 or Latin-1.")


def generate_onboarding_template_csv() -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=ALL_TARGET_COLUMNS)
    writer.writeheader()
    for row in SAMPLE_TEMPLATE_ROWS:
        writer.writerow({k: row.get(k, "") for k in ALL_TARGET_COLUMNS})
    return buf.getvalue().encode("utf-8")


def generate_onboarding_template_xlsx() -> bytes:
    """Build a valid Excel .xlsx template using openpyxl or standalone OOXML zip."""
    try:
        df = pd.DataFrame(SAMPLE_TEMPLATE_ROWS, columns=ALL_TARGET_COLUMNS)
        out = io.BytesIO()
        with pd.ExcelWriter(out, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="hc03_discharges")
        return out.getvalue()
    except ImportError:
        pass

    rows = [ALL_TARGET_COLUMNS] + [[row.get(k, "") for k in ALL_TARGET_COLUMNS] for row in SAMPLE_TEMPLATE_ROWS]
    sheet_rows_xml: list[str] = []
    for r_idx, row_vals in enumerate(rows, start=1):
        cells_xml: list[str] = []
        for c_idx, val in enumerate(row_vals):
            ref = f"{_idx_to_col_letters(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val != "":
                cells_xml.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
            else:
                s_val = "" if val is None else str(val)
                cells_xml.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(s_val)}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        "</worksheet>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="hc03_discharges" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def _parse_flexible_date(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null", "na"):
        return None
    # Excel serial number support (1900 epoch)
    if re.fullmatch(r"\d+(\.\d+)?", s):
        num = float(s)
        if 25000 <= num <= 70000:
            return (date(1899, 12, 30) + timedelta(days=int(num))).isoformat()
    # Clean ISO prefix
    iso_match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if iso_match:
        return date(int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))).isoformat()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y", "%d %b %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _normalize_sex(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip().upper()
    if not s or s in ("NAN", "NONE", "NULL"):
        return None
    if s in ("M", "MALE", "MAN"):
        return "M"
    if s in ("F", "FEMALE", "WOMAN"):
        return "F"
    if s in ("O", "OTHER", "NON-BINARY", "TRANSGENDER"):
        return "Other"
    return str(val).strip()


def _safe_float(val: Any) -> tuple[float | None, bool]:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None, True
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null", "na", "-", "—"):
        return None, True
    # Strip trailing unit strings if staff entered e.g. "11.4 g/dL"
    m = re.match(r"^([-+]?\d*\.?\d+)", s.replace(",", ""))
    if not m:
        return None, False
    return float(m.group(1)), True


def _safe_int(val: Any) -> tuple[int | None, bool]:
    f, ok = _safe_float(val)
    if not ok:
        return None, False
    if f is None:
        return None, True
    return int(round(f)), True


def _normalize_followup(val: Any) -> Any:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return np.nan
    s = str(val).strip().upper()
    if not s or s in ("NAN", "NONE", "NULL", "MISSING", "UNKNOWN"):
        return np.nan
    if s in ("Y", "YES", "TRUE", "1", "SCHEDULED", "BOOKED"):
        return "Y"
    if s in ("N", "NO", "FALSE", "0", "NOT SCHEDULED", "NONE BOOKED"):
        return "N"
    return str(val).strip()


def format_and_validate_upload(
    raw_df: pd.DataFrame,
    column_mapping: dict[str, str | None] | None = None,
    existing_encounter_ids: set[str] | None = None,
    normalizer: ICD10Normalizer | None = None,
) -> dict[str, Any]:
    """Apply column mapping, normalize formats, run HC-03 cleaning checks, and isolate invalid rows."""
    mapping_info = suggest_column_mapping(list(raw_df.columns))
    eff_map: dict[str, str | None] = dict(mapping_info["suggested_mapping"])
    if column_mapping:
        for src, dst in column_mapping.items():
            if src in eff_map:
                eff_map[src] = dst if dst else None

    # Rename mapped columns into a canonical working dataframe (do not overwrite if duplicate mappings; take first non-null)
    mapped_data: dict[str, pd.Series] = {}
    for target in ALL_TARGET_COLUMNS:
        matching_srcs = [src for src, dst in eff_map.items() if dst == target and src in raw_df.columns]
        if not matching_srcs:
            mapped_data[target] = pd.Series([np.nan] * len(raw_df), index=raw_df.index)
        elif len(matching_srcs) == 1:
            mapped_data[target] = raw_df[matching_srcs[0]]
        else:
            combined = raw_df[matching_srcs[0]].copy()
            for extra in matching_srcs[1:]:
                combined = combined.combine_first(raw_df[extra])
            mapped_data[target] = combined

    work_df = pd.DataFrame(mapped_data, index=raw_df.index)
    existing_ids = set(existing_encounter_ids or set())
    seen_batch_ids: set[str] = set()

    valid_records: list[dict[str, Any]] = []
    preview_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []
    derived_count = 0

    for row_idx in range(len(work_df)):
        row_num = row_idx + 1
        r = work_df.iloc[row_idx]
        row_errors: list[dict[str, str]] = []
        row_warnings: list[str] = []

        enc_raw = "" if pd.isna(r["encounter_id"]) else str(r["encounter_id"]).strip()
        if not enc_raw:
            enc_id = f"ONB-{uuid.uuid4().hex[:8].upper()}"
            row_warnings.append(f"Generated encounter_id={enc_id}")
        else:
            enc_id = enc_raw

        if enc_id in existing_ids:
            row_errors.append({"column": "encounter_id", "reason": f"Encounter ID '{enc_id}' already exists in registry", "raw_value": enc_id})
        elif enc_id in seen_batch_ids:
            row_errors.append({"column": "encounter_id", "reason": f"Duplicate encounter_id '{enc_id}' within uploaded file", "raw_value": enc_id})
        seen_batch_ids.add(enc_id)

        pat_raw = "" if pd.isna(r["patient_id"]) else str(r["patient_id"]).strip()
        pat_id = pat_raw if pat_raw else f"UHID-{enc_id}"
        if not pat_raw:
            row_warnings.append(f"Generated patient_id={pat_id}")

        age_val, age_ok = _safe_int(r["age"])
        if not age_ok or age_val is None or not (18 <= age_val <= 120):
            row_errors.append({"column": "age", "reason": "Age must be an integer between 18 and 120", "raw_value": str(r["age"])})

        sex_val = _normalize_sex(r["sex"])
        if not sex_val:
            row_errors.append({"column": "sex", "reason": "Sex is required (M / F / Other)", "raw_value": str(r["sex"])})

        adm_iso = _parse_flexible_date(r["admit_date"])
        if not adm_iso:
            row_errors.append({"column": "admit_date", "reason": "Invalid or missing admission date", "raw_value": str(r["admit_date"])})

        dis_iso = _parse_flexible_date(r["discharge_date"])
        if not dis_iso:
            row_errors.append({"column": "discharge_date", "reason": "Invalid or missing discharge date", "raw_value": str(r["discharge_date"])})

        if adm_iso and dis_iso and dis_iso < adm_iso:
            row_errors.append({"column": "discharge_date", "reason": f"discharge_date ({dis_iso}) precedes admit_date ({adm_iso})", "raw_value": str(r["discharge_date"])})

        dept_val = "" if pd.isna(r["department"]) else str(r["department"]).strip()
        if not dept_val:
            row_errors.append({"column": "department", "reason": "Clinical department is required", "raw_value": ""})

        dx_val = "" if pd.isna(r["primary_dx_code"]) else str(r["primary_dx_code"]).strip()
        if not dx_val:
            row_errors.append({"column": "primary_dx_code", "reason": "Primary diagnosis ICD-10 code is required", "raw_value": ""})

        disp_val = "" if pd.isna(r["discharge_disposition"]) else str(r["discharge_disposition"]).strip()
        if not disp_val:
            row_errors.append({"column": "discharge_disposition", "reason": "Discharge disposition is required", "raw_value": ""})

        los_val, los_ok = _safe_int(r["length_of_stay_days"])
        if not los_ok or (los_val is not None and los_val < 1):
            row_errors.append({"column": "length_of_stay_days", "reason": "LOS must be >= 1 day", "raw_value": str(r["length_of_stay_days"])})
        elif los_val is None and adm_iso and dis_iso:
            los_val = max(1, (date.fromisoformat(dis_iso) - date.fromisoformat(adm_iso)).days)
            derived_count += 1
            row_warnings.append(f"Derived length_of_stay_days={los_val} from stay dates")

        sec_dx_raw = np.nan if pd.isna(r["secondary_dx_codes"]) or not str(r["secondary_dx_codes"]).strip() else str(r["secondary_dx_codes"]).strip()
        n_sec, n_sec_ok = _safe_int(r["n_secondary_dx"])
        if not n_sec_ok or (n_sec is not None and n_sec < 0):
            row_errors.append({"column": "n_secondary_dx", "reason": "n_secondary_dx must be >= 0", "raw_value": str(r["n_secondary_dx"])})
        elif n_sec is None:
            if isinstance(sec_dx_raw, str):
                tokens = [t.strip() for t in re.split(r"[,;|]+", sec_dx_raw) if t.strip()]
                n_sec = len(tokens)
            else:
                n_sec = 0
            derived_count += 1

        int_defaults: dict[str, int] = {}
        for cnt_col in ("prior_admissions_6m", "prior_admissions_12m", "prior_ed_visits_12m", "n_discharge_medications"):
            cval, cok = _safe_int(r[cnt_col])
            if not cok or (cval is not None and cval < 0):
                row_errors.append({"column": cnt_col, "reason": f"{cnt_col} must be a non-negative integer", "raw_value": str(r[cnt_col])})
            elif cval is None:
                int_defaults[cnt_col] = 0
                row_warnings.append(f"Missing {cnt_col} treated as 0 (verify chart)")
            else:
                int_defaults[cnt_col] = cval

        if int_defaults.get("prior_admissions_12m", 0) < int_defaults.get("prior_admissions_6m", 0):
            int_defaults["prior_admissions_12m"] = int_defaults["prior_admissions_6m"]
            row_warnings.append("Adjusted prior_admissions_12m to match >= prior_admissions_6m")

        days_since_val, days_ok = _safe_float(r["days_since_last_discharge"])
        if not days_ok or (days_since_val is not None and days_since_val < 0):
            row_errors.append({"column": "days_since_last_discharge", "reason": "Must be >= 0 or blank", "raw_value": str(r["days_since_last_discharge"])})

        lab_vals: dict[str, float | None] = {}
        for lcol in LAB_COLS:
            lv, lok = _safe_float(r[lcol])
            if not lok or (lv is not None and lv < 0):
                row_errors.append({"column": lcol, "reason": f"{lcol} must be numeric >= 0 or blank", "raw_value": str(r[lcol])})
            lab_vals[lcol] = np.nan if lv is None else lv

        payer_val = "Self-pay" if pd.isna(r["payer_type"]) or not str(r["payer_type"]).strip() else str(r["payer_type"]).strip()
        if pd.isna(r["payer_type"]) or not str(r["payer_type"]).strip():
            row_warnings.append("Missing payer_type defaulted to Self-pay")
        adm_type_val = "Emergency" if pd.isna(r["admission_type"]) or not str(r["admission_type"]).strip() else str(r["admission_type"]).strip()
        if pd.isna(r["admission_type"]) or not str(r["admission_type"]).strip():
            row_warnings.append("Missing admission_type defaulted to Emergency")

        if row_errors:
            for err in row_errors:
                error_rows.append({"row_number": row_num, "encounter_id": enc_id, **err})
            preview_rows.append(
                {
                    "row_number": row_num,
                    "encounter_id": enc_id,
                    "patient_id": pat_id,
                    "discharge_date": dis_iso or str(r["discharge_date"]),
                    "department": dept_val,
                    "primary_dx_code": dx_val,
                    "age": age_val,
                    "status": "invalid",
                    "errors": [f"{e['column']}: {e['reason']}" for e in row_errors],
                    "warnings": row_warnings,
                }
            )
            continue

        norm_rec = {
            "encounter_id": enc_id,
            "patient_id": pat_id,
            "admit_date": adm_iso,
            "discharge_date": dis_iso,
            "age": int(age_val),  # type: ignore[arg-type]
            "sex": sex_val,
            "payer_type": payer_val,
            "admission_type": adm_type_val,
            "department": dept_val,
            "primary_dx_code": dx_val,
            "secondary_dx_codes": sec_dx_raw,
            "n_secondary_dx": int(n_sec),
            "procedures": np.nan if pd.isna(r["procedures"]) or not str(r["procedures"]).strip() else str(r["procedures"]).strip(),
            "length_of_stay_days": int(los_val),  # type: ignore[arg-type]
            "prior_admissions_6m": int_defaults["prior_admissions_6m"],
            "prior_admissions_12m": int_defaults["prior_admissions_12m"],
            "prior_ed_visits_12m": int_defaults["prior_ed_visits_12m"],
            "days_since_last_discharge": np.nan if days_since_val is None else float(days_since_val),
            "discharge_disposition": disp_val,
            "n_discharge_medications": int_defaults["n_discharge_medications"],
            "followup_scheduled": _normalize_followup(r["followup_scheduled"]),
            **lab_vals,
        }
        valid_records.append(norm_rec)
        preview_rows.append(
            {
                "row_number": row_num,
                "encounter_id": enc_id,
                "patient_id": pat_id,
                "discharge_date": dis_iso,
                "department": dept_val,
                "primary_dx_code": dx_val,
                "age": age_val,
                "status": "warning" if row_warnings else "valid",
                "errors": [],
                "warnings": row_warnings,
            }
        )

    cleaning_stats_dict: dict[str, Any] = {}
    dup_stats_dict: dict[str, Any] = {"high_confidence_pairs": 0, "unique_entities": 0}
    formatted_df = pd.DataFrame(valid_records, columns=REQUIRED_INPUT_COLS) if valid_records else pd.DataFrame(columns=REQUIRED_INPUT_COLS)
    if not formatted_df.empty:
        clean_df, prep_stats = preprocess_dataframe(formatted_df, normalizer=normalizer)
        dedup_df, dup_cands = detect_same_stay_duplicates(clean_df)
        icd_flags = clean_df["primary_dx_quality_flag"].astype(str)
        cleaning_stats_dict = {
            "hb_gl_converted": prep_stats.hb_gl_converted,
            "creatinine_umol_converted": prep_stats.creatinine_umol_converted,
            "sodium_decimal_fixed": prep_stats.sodium_decimal_fixed,
            "potassium_decimal_fixed": prep_stats.potassium_decimal_fixed,
            "hba1c_ifcc_converted": prep_stats.hba1c_ifcc_converted,
            "wbc_ul_converted": prep_stats.wbc_ul_converted,
            "icd10_mapped_rows": int((icd_flags != "UNKNOWN").sum()),
            "icd10_fallback_rows": int((icd_flags == "UNKNOWN").sum()),
        }
        dup_stats_dict = {
            "high_confidence_pairs": sum(1 for c in dup_cands if c.confidence == "HIGH"),
            "medium_confidence_pairs": sum(1 for c in dup_cands if c.confidence == "MEDIUM"),
            "unique_entities": int(dedup_df["entity_patient_id"].nunique()),
        }
        # Surface normalized ICD-10 & discharge week on preview rows
        dx_lookup = dict(zip(dedup_df["encounter_id"], dedup_df["primary_dx_norm"]))
        wk_lookup = dict(zip(dedup_df["encounter_id"], dedup_df["discharge_week_start"]))
        for p in preview_rows:
            if p["status"] != "invalid":
                eid = p["encounter_id"]
                p["primary_dx_norm"] = dx_lookup.get(eid, p["primary_dx_code"])
                p["discharge_week_start"] = wk_lookup.get(eid)

    # Validation error report CSV string
    err_buf = io.StringIO()
    err_writer = csv.DictWriter(err_buf, fieldnames=["row_number", "encounter_id", "column", "reason", "raw_value"])
    err_writer.writeheader()
    for er in error_rows:
        err_writer.writerow(er)

    return {
        "total_rows": len(work_df),
        "valid_count": len(valid_records),
        "invalid_count": len(work_df) - len(valid_records),
        "derived_fields_count": derived_count,
        "column_mapping": {
            **mapping_info,
            "applied_mapping": eff_map,
        },
        "cleaning_summary": cleaning_stats_dict,
        "duplication_summary": dup_stats_dict,
        "preview_rows": preview_rows[:100],
        "error_rows": error_rows,
        "validation_error_report_csv": err_buf.getvalue(),
        "formatted_df": formatted_df,
    }
