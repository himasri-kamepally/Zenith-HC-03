"""ICD-10 code normalization and clinical abbreviation mapping using official icd10_reference.csv."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from h3_readmission.config import get_paths

# Conservative mapping of common clinical abbreviations / free-text entries observed in H3 data
# to standard WHO ICD-10 codes in icd10_reference.csv.
ABBREVIATION_TO_ICD10: dict[str, str] = {
    "# ANKLE": "S82.6",
    "# DER": "S52.5",
    "# HUMERUS": "S42.2",
    "# IT": "S72.1",
    "# NOF": "S72.0",
    "# RADIUS": "S52.5",
    "# SHAFT FEMUR": "S72.3",
    "# TIBIA": "S82.2",
    "ABM": "G00.9",
    "ABORTION": "O03.9",
    "ABSCESS": "L02.4",
    "ACS": "I21.4",
    "ACUTE APPENDICITIS": "K35.8",
    "ACUTE CHOLECYSTITIS": "K81.0",
    "ACUTE PANCREATITIS": "K85.9",
    "ADHF": "I50.0",
    "AECOPD": "J44.1",
    "AF": "I48.9",
    "AFI": "B34.9",
    "AGE": "A09.0",
    "AKI": "N17.9",
    "ALA": "A06.4",
    "ALC HEPATITIS": "K70.1",
    "ALC WITHDRAWAL": "F10.3",
    "AMI": "I21.9",
    "ANEMIA": "D50.9",
    "ANEMIA IN PREG": "O99.0",
    "AP": "K85.9",
    "APD": "K29.7",
    "APN": "N10",
    "ARF": "N17.9",
    "ASPIRATION": "J69.0",
    "ASTHMA": "J45.9",
    "AVF": "Z49.0",
    "AVH": "B15.9",
    "AWMI": "I21.0",
    "BA": "J45.9",
    "C/T": "Z51.1",
    "CAP": "J18.9",
    "CCF": "I50.0",
    "CELLULITIS": "L03.1",
    "CHEMO": "Z51.1",
    "CHF": "I50.0",
    "CKD": "N18",
    "CKD 3": "N18.3",
    "CKD 4": "N18.4",
    "CKD 5": "N18.5",
    "CKD-5D": "N18.5",
    "CLD": "K74.6",
    "COPD": "J44.9",
    "CVA": "I64",
    "DENGUE": "A97.9",
    "DF": "A97.0",
    "DHF": "A97.1",
    "DKA": "E11.1",
    "DM": "E11",
    "DM FOOT": "E11.5",
    "ECLAMPSIA": "O15.0",
    "ECTOPIC": "O00.9",
    "EM LSCS": "O82.1",
    "ENTERIC FEVER": "A01.0",
    "EPILEPSY": "G40.9",
    "ESRD": "N18.5",
    "FIBROID": "D25.9",
    "FTND": "O80.0",
    "FTNVD": "O80.0",
    "GASTRITIS": "K29.7",
    "GDM": "O24.4",
    "GE": "A09.9",
    "GI BLEED": "K92.2",
    "GSD": "K80.2",
    "HAEMATEMESIS": "K92.0",
    "HD": "Z99.2",
    "HEATSTROKE": "T67.0",
    "HEPATIC ENCEPH": "K72.9",
    "HF": "I50.9",
    "HHS": "E11.0",
    "HTN": "I10",
    "HTN URGENCY": "I10",
    "HYPEREMESIS": "O21.1",
    "HYPERKALAEMIA": "E87.5",
    "HYPO": "E16.2",
    "HYPOGLYCAEMIA": "E16.2",
    "HYPOGLYCEMIA": "E16.2",
    "HYPOKALAEMIA": "E87.6",
    "HYPONATRAEMIA": "E87.1",
    "HYPONATREMIA": "E87.1",
    "HYPOTHYROID": "E03.9",
    "IDA": "D50.9",
    "IH": "K40.9",
    "IHD": "I25.1",
    "ILEUS": "K56.7",
    "INCOMPLETE ABORTION": "O03.4",
    "INGUINAL HERNIA": "K40.9",
    "INTESTINAL OBST": "K56.6",
    "IWMI": "I21.1",
    "KOCHS": "A16.2",
    "LBP": "J18.1",
    "LIVER ABSCESS": "K75.0",
    "LRTI": "J18.9",
    "LSCS": "O82.1",
    "LTT": "Z30.2",
    "MALARIA": "B54",
    "MALENA": "K92.1",
    "MALIGNANCY": "C50.9",
    "MENINGITIS": "G00.9",
    "MS": "I05.0",
    "NSTEMI": "I21.4",
    "NVD": "O80.0",
    "OA KNEE": "M17.1",
    "OBSTRUCTED HERNIA": "K40.3",
    "OP POISONING": "T60.0",
    "OPC POISONING": "T60.0",
    "PERFORATED APPENDIX": "K35.3",
    "PF MALARIA": "B50.9",
    "PNEUMONIA": "J18.9",
    "PPH": "O72.1",
    "PTB": "A15.0",
    "PUERPERAL SEPSIS": "O85",
    "PV MALARIA": "B51.9",
    "RENAL CALCULUS": "N20.0",
    "RHD": "I05.0",
    "SAIO": "K56.6",
    "SBP": "K65.0",
    "SCORPION STING": "T63.2",
    "SCRUB TYPHUS": "A75.3",
    "SDH": "S06.5",
    "SECONDARY PPH": "O72.2",
    "SEIZURE": "G40.9",
    "SEPSIS": "A41.9",
    "SEVERE ANAEMIA": "D64.9",
    "SEVERE PE": "O14.1",
    "SNAKE BITE": "T63.0",
    "SSI": "T81.4",
    "STATUS EPILEPTICUS": "G41.9",
    "STEMI": "I21.9",
    "STROKE": "I63.9",
    "T2DM": "E11.9",
    "TB PLEURISY": "A16.5",
    "TBM": "A17.0",
    "TL": "Z30.2",
    "TVD": "I25.1",
    "TYPHOID": "A01.0",
    "UA": "I20.0",
    "UGI BLEED": "K92.2",
    "UMBILICAL HERNIA": "K42.9",
    "UNCONTROLLED DM": "E11.6",
    "URETERIC CALCULUS": "N20.1",
    "UTI": "N39.0",
    "VARICEAL BLEED": "I85.0",
    "VIRAL FEVER": "B34.9",
    "WOUND GAPING": "T81.3",
    "WOUND INFECTION": "O86.0",
}

LEGACY_CODE_MAP: dict[str, str] = {
    "A90": "A97.9",
    "A91": "A97.1",
}


@dataclass(frozen=True)
class NormalizedDx:
    raw: str
    normalized_code: str
    category_3char: str
    chapter: str
    quality_flag: str


class ICD10Normalizer:
    """Deterministic ICD-10 normalizer backed by official icd10_reference.csv."""

    def __init__(self, ref_path: Path | None = None) -> None:
        path = ref_path or get_paths().icd10_csv
        ref = pd.read_csv(path)
        self.ref_df = ref
        self.exact_codes: set[str] = set(ref["icd10_code"].astype(str).str.strip().str.upper())
        self.nodot_to_code: dict[str, str] = {
            c.replace(".", ""): c for c in self.exact_codes
        }
        self.code_to_chapter: dict[str, str] = dict(
            zip(ref["icd10_code"].astype(str).str.strip().str.upper(), ref["chapter"].astype(str))
        )
        self.desc_to_code: dict[str, str] = {
            str(d).strip().lower(): str(c).strip().upper()
            for c, d in zip(ref["icd10_code"], ref["description"])
        }

    def normalize_code(self, raw_code: str | float | None, desc: str | float | None = None) -> NormalizedDx:
        if raw_code is None or (isinstance(raw_code, float) and pd.isna(raw_code)):
            return NormalizedDx("", "MISSING", "MISSING", "MISSING", "missing")
        raw_str = str(raw_code).strip()
        if not raw_str:
            return NormalizedDx("", "MISSING", "MISSING", "MISSING", "missing")

        upper = re.sub(r"\s+", " ", raw_str.upper())
        nodot = upper.replace(".", "")

        # 1. Exact match in reference
        if upper in self.exact_codes:
            if upper in LEGACY_CODE_MAP:
                canon = LEGACY_CODE_MAP[upper]
                return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "legacy_code")
            flag = "standard" if raw_str == upper else "format_variant"
            return NormalizedDx(raw_str, upper, upper[:3], self.code_to_chapter.get(upper, "UNKNOWN"), flag)

        # 2. Dotless ICD-10 variant (e.g. I509 -> I50.9)
        if nodot in self.nodot_to_code:
            canon = self.nodot_to_code[nodot]
            if canon in LEGACY_CODE_MAP:
                canon = LEGACY_CODE_MAP[canon]
                return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "legacy_code")
            return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "format_variant")

        # 3. Exact WHO description match FIRST when available (more specific than generic abbreviation)
        desc_low = str(desc).strip().lower() if desc is not None and not (isinstance(desc, float) and pd.isna(desc)) else ""
        if desc_low in self.desc_to_code:
            canon = self.desc_to_code[desc_low]
            return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "desc_mapped")

        # 4. Description-assisted disambiguation for LSCS (elective vs emergency)
        if upper == "LSCS" and "elective" in desc_low:
            canon = "O82.0"
            return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "abbreviation_mapped")

        # 5. Known clinical abbreviation table fallback
        if upper in ABBREVIATION_TO_ICD10:
            canon = ABBREVIATION_TO_ICD10[upper]
            return NormalizedDx(raw_str, canon, canon[:3], self.code_to_chapter.get(canon, "UNKNOWN"), "abbreviation_mapped")

        # 6. Fallback: extract 3-char ICD prefix if it looks like an ICD code
        m = re.match(r"^([A-Z]\d{2})", nodot)
        if m:
            cat3 = m.group(1)
            chap = self.code_to_chapter.get(cat3, "UNKNOWN")
            return NormalizedDx(raw_str, upper, cat3, chap, "unmapped_icd_like")

        return NormalizedDx(raw_str, "UNMAPPED", "UNMAPPED", "UNKNOWN", "unmapped")

    def normalize_secondary_list(self, raw_sec: str | float | None) -> list[NormalizedDx]:
        if raw_sec is None or (isinstance(raw_sec, float) and pd.isna(raw_sec)):
            return []
        s = str(raw_sec).strip()
        if not s:
            return []
        return [self.normalize_code(tok.strip()) for tok in s.split(";") if tok.strip()]
