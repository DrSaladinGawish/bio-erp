"""Intake profiler (D14 profiling part only) — pure Python, no DB/network/route.

profile_workbook(path) -> JSON-serialisable dict containing NO cell values:
only part names, sheet/header text, counts, names, flags, candidate links
(state always "proposed"), fixed inquiry templates, and preliminary adapter
statuses. Every heuristic below is a PROTOTYPE constant; nothing here confirms
anything (D14: propose, never confirm; D13: missing info keeps its flag).

Privacy contract (Round 9 Part B): text from ordinary sheet cells is emitted
only when it equals — trimmed, case-insensitive — an entry of the fixed
vocabulary constant (adapter input keys plus the English/Arabic synonyms listed
in this file). Any other cell text is replaced by ``col_<LETTER>:<type>``.
Names read from XML schema parts (pivot fields, table columns, data-field
names) are emitted as they are. Connection names and paths are never emitted;
only counts.
"""

from __future__ import annotations

import hashlib
import os
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

# The bridge import chain reads settings at import time; placeholder URLs keep
# this module importable without any database (same pattern as the tests).
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)
os.environ.setdefault(
    "DATABASE_URL_READONLY",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)

from app.services import scm_evidence_bridge as bridge  # noqa: E402

# prototype: package-part prefixes that decide workbook shape detection
MODEL_PART_PREFIX = "xl/model/"  # prototype
TABLE_PART_PREFIX = "xl/tables/"  # prototype
EXTERNAL_PARTS = ("xl/connections.xml", "xl/externalLinks/")  # prototype

# prototype: header-scan window for emitted text
HEADER_ROW_SCAN = 5  # prototype: look for the header in the first rows only

# prototype: word lists for structure detection (en + ar) — also part of the
# fixed emission vocabulary (English/Arabic synonyms listed in this file)
DATE_WORDS = {"date", "تاريخ"}  # prototype
AMOUNT_WORDS = {"amount", "value", "مبلغ", "قيمة"}  # prototype
DEBIT_CREDIT_WORDS = {"debit", "credit", "مدين", "دائن"}  # prototype
ACCOUNT_WORDS = {"account", "accountcode", "account_id", "حساب", "الحساب"}  # prototype
COST_WORDS = {"cost", "تكلفة"}  # prototype

# prototype: fixed D14 inquiry table (role + bilingual text), keyed by flag
INQUIRY_TABLE = {
    "summary_level_only": {
        "role": "financial manager",
        "en": "Are the underlying transactions (date, party, amount, account code) available? Please export them.",
        "ar": "هل المعاملات التفصيلية (التاريخ، الطرف، المبلغ، كود الحساب) متاحة؟ يرجى تصديرها.",
    },
    "unreadable_part": {
        "role": "financial manager",
        "en": "Part of this file (an embedded data model or external connection) cannot be read. Can you export that table to CSV or Excel?",
        "ar": "جزء من الملف (نموذج بيانات مدمج أو اتصال خارجي) لا يمكن قراءته. هل يمكنك تصدير هذا الجدول إلى CSV أو Excel؟",
    },
    "sign_convention_assumed": {
        "role": "cost accountant",
        "en": "Some measures hold both positive and negative values. Which sign means income and which means expense or outflow?",
        "ar": "بعض المقاييس فيها قيم موجبة وسالبة. أي إشارة تعني الإيراد وأيها تعني المصروف أو التدفق الخارج؟",
    },
    "structure_assumed": {
        "role": "financial manager",
        "en": "The structure was detected as {kind} by rule {rule}. Is that right?",
        "ar": "اكتُشف الهيكل على أنه {kind} بالقاعدة {rule}. هل هذا صحيح؟",
    },
    "unconfirmed_mapping": {
        "role": "cost accountant",
        "en": "These columns look like inputs of technique {t}: {list}. Confirm or correct each.",
        "ar": "هذه الأعمدة تبدو مدخلات للتقنية {t}: {list}. أكّد كل واحد أو صحّحه.",
    },
}


def _clean_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[\s_\-]+", str(name).strip().lower()) if t]


def _canon(name: str) -> str:
    return "_".join(_tokens(name))


def _input_names_by_technique() -> dict[str, list[str]]:
    names: dict[str, list[str]] = {}
    for tid, specs in bridge.ERP_ADAPTERS.items():
        required: list[str] = []
        for _fn, req, optional in specs:
            required.extend(req)
            required.extend(optional.keys())
        names[tid] = required
    return names


def _match(header: str, input_name: str) -> str | None:
    hc, ic = _canon(header), _canon(input_name)
    if not hc or not ic:
        return None
    if hc == ic:
        return "exact"
    ht, it = set(_tokens(header)), set(_tokens(input_name))
    if ht and it and (ht <= it or it <= ht):
        return "plausible"
    if ic in hc or hc in ic:
        return "plausible"
    return None


# ---------------------------------------------------------------------------
# Privacy layer (Part B): vocabulary-gated emission for ordinary cell text
# ---------------------------------------------------------------------------

_VOCAB_LOWER: frozenset[str] | None = None


def _cell_vocab() -> frozenset[str]:
    """Fixed emission vocabulary: adapter input keys + synonyms in this file."""
    global _VOCAB_LOWER
    if _VOCAB_LOWER is not None:
        return _VOCAB_LOWER
    vocab: set[str] = set()
    for names in _input_names_by_technique().values():
        for name in names:
            vocab.add(str(name))
            vocab.add(_canon(str(name)))
    for words in (DATE_WORDS, AMOUNT_WORDS, DEBIT_CREDIT_WORDS, ACCOUNT_WORDS, COST_WORDS):
        vocab.update(words)
    _VOCAB_LOWER = frozenset(v.lower() for v in vocab)
    return _VOCAB_LOWER


def _col_letter(idx: int) -> str:
    """0-based column index -> spreadsheet letter (A, B, ... AA)."""
    letters = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _cell_type(value: Any) -> str:
    if value is None or value == "":
        return "blank"
    if isinstance(value, bool):
        return "text"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, (date, datetime)):
        return "date"
    return "text"


def _emit_cell(idx: int, value: Any) -> str:
    """Emit ordinary cell text only when in-vocabulary; else col_<L>:<type>."""
    text = _clean_text(value)
    if text and text.lower() in _cell_vocab():
        return text
    return f"col_{_col_letter(idx)}:{_cell_type(value)}"


def _part_kind(name: str) -> str:
    if name.startswith("xl/worksheets/"):
        return "worksheets"
    if name.startswith("xl/pivotTables/"):
        return "pivot_tables"
    if name.startswith("xl/pivotCache/"):
        return "pivot_cache"
    if name.startswith(TABLE_PART_PREFIX):
        return "tables"
    if name == EXTERNAL_PARTS[0] or name.startswith(EXTERNAL_PARTS[1]):
        return "connections" if "connection" in name.lower() else "external_links"
    if name.startswith(MODEL_PART_PREFIX):
        return "model"
    if name.startswith("xl/theme") or name.startswith("xl/styles"):
        return "styles"
    return "other"


# prototype: XML schema-part name patterns (single or double quotes).
# Only field-defining tags are read; member/item/pageField values (which can
# carry client names) are never matched.
_PIVOT_NAME_RE = re.compile(
    r"<(cacheField|dataField|field|measure|pivotField)\b[^>]*?\bname=[\"']([^\"']+)[\"']",
    re.I,
)
_BRACKET_RE = re.compile(r"\[([^\]]+)\]")
_TABLE_COL_RE = re.compile(r"<tableColumn[^>]*?\bname=[\"']([^\"']+)[\"']", re.I)


def _norm_pivot_name(raw: str, is_measure_hint: bool) -> tuple[str, bool] | None:
    """Normalise a schema-part name to (field_name, is_measure).

    ``[Measures].[Sum of Net_VAT]`` -> ("Net_VAT", True);
    ``[Append1].[Client].[Client]`` -> ("Client", False);
    plain names pass through (measures lose a leading "Sum of ").
    """
    name = raw.strip()
    if name.startswith("[Measures]."):
        inner = name[len("[Measures].") :]
        segs = _BRACKET_RE.findall(inner)
        base = segs[-1] if segs else inner.strip("[]")
        if base.startswith("Sum of "):
            base = base[len("Sum of ") :]
        return (base, True) if base else None
    if name.startswith("["):
        segs = _BRACKET_RE.findall(name)
        if len(segs) < 2:
            return None
        base = segs[1]
        return (base, False) if base else None
    is_measure = is_measure_hint or name.startswith("Sum of ")
    if name.startswith("Sum of "):
        name = name[len("Sum of ") :]
    return (name, is_measure) if name else None


def _read_sheets(path: Path) -> tuple[list[dict], dict[str, dict], list[tuple[str, str]], dict[str, list[tuple[int, Any]]]]:
    from openpyxl import load_workbook

    sheets: list[dict] = []
    sign: dict[str, dict] = {}
    header_corpus: list[tuple[str, str]] = []
    header_entries: dict[str, list[tuple[int, Any]]] = {}
    wb = load_workbook(filename=str(path), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            header_cells: list[str] = []
            header_raw: list[tuple[int, Any]] = []
            header_map: dict[int, Any] = {}
            scanned = 0
            for row in ws.iter_rows(min_row=1, max_row=HEADER_ROW_SCAN):
                scanned += 1
                cells = [_clean_text(c.value) for c in row]
                non_empty = [c for c in cells if c]
                if non_empty and not header_cells:
                    header_cells = non_empty
                    for idx, c in enumerate(row):
                        if _clean_text(c.value):
                            header_raw.append((idx, c.value))
                            header_map[idx] = c.value
                if scanned >= HEADER_ROW_SCAN:
                    break
            state = str(getattr(ws.sheet_state, "visible", "visible") or "visible")
            sheets.append(
                {
                    "name": ws.title,
                    "state": state,
                    "max_row": ws.max_row or 0,
                    "max_col": ws.max_column or 0,
                    "header_text": header_cells,
                }
            )
            header_entries[ws.title] = header_raw
            for cell in header_cells:
                header_corpus.append((f"sheet:{ws.title}", cell))
            for row in ws.iter_rows(min_row=1):
                for idx, cell in enumerate(row):
                    value = cell.value
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        continue
                    if idx in header_map:
                        key = _emit_cell(idx, header_map[idx])
                    else:
                        key = f"col_{_col_letter(idx)}:number"
                    bucket = sign.setdefault(
                        key, {"positive": 0, "negative": 0, "zero": 0}
                    )
                    if value > 0:
                        bucket["positive"] += 1
                    elif value < 0:
                        bucket["negative"] += 1
                    else:
                        bucket["zero"] += 1
    finally:
        wb.close()
    return sheets, sign, header_corpus, header_entries


def _pivot_field_names(path: Path) -> tuple[list[str], list[str], list[str]]:
    """Names only, parsed from pivot part XML attributes (prototype).

    Schema-part names (pivot cache fields, data-field names) are emitted
    verbatim — they are structure, not cell values.

    Returns (dimensions, measures, pivot_data_fields):
    - measures: names derived from the pivot cache (``xl/pivotCache/``).
    - pivot_data_fields: the pivot table's displayed fields
      (``xl/pivotTables/`` dataField names), kept separate per spec.
    """
    dimensions: list[str] = []
    measures: list[str] = []
    pivot_data_fields: list[str] = []
    seen_d: set[str] = set()
    seen_m: set[str] = set()
    seen_p: set[str] = set()
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if not name.endswith(".xml"):
                continue
            if name.startswith("xl/pivotCache/"):
                bucket = "cache"
            elif name.startswith("xl/pivotTables/"):
                bucket = "table"
            else:
                continue
            raw = zf.read(name).decode("utf-8", errors="replace")
            for tag, field_name in _PIVOT_NAME_RE.findall(raw):
                tag_l = tag.lower()
                hint = "datafield" in tag_l or "measure" in tag_l
                norm = _norm_pivot_name(field_name, hint)
                if norm is None:
                    continue
                base, is_measure = norm
                if is_measure and bucket == "cache":
                    if base not in seen_m:
                        seen_m.add(base)
                        measures.append(base)
                elif is_measure:
                    if base not in seen_p:
                        seen_p.add(base)
                        pivot_data_fields.append(base)
                elif base not in seen_d:
                    seen_d.add(base)
                    dimensions.append(base)
    return dimensions, measures, pivot_data_fields


def _table_columns(path: Path) -> list[str]:
    """Table column names from xl/tables/*.xml schema parts (verbatim)."""
    names: list[str] = []
    with zipfile.ZipFile(path) as zf:
        for part in zf.namelist():
            if not part.startswith(TABLE_PART_PREFIX) or not part.endswith(".xml"):
                continue
            raw = zf.read(part).decode("utf-8", errors="replace")
            names.extend(_TABLE_COL_RE.findall(raw))
    return sorted(set(names))


def _core_fields(technique_id: str) -> dict:
    """Core linkage for a candidate (display only, no scoring — A8)."""
    try:
        from app.organs.scm_diagnosis_organ import core as _core
    except Exception:
        return {"core_technique": None, "core_key_indicators": None, "core_basis": "none"}
    core = _core.try_load_core()
    if core is None:
        return {"core_technique": None, "core_key_indicators": None, "core_basis": "none"}
    technique = core.technique_index.get(technique_id)
    if technique is None:
        return {"core_technique": None, "core_key_indicators": None, "core_basis": "none"}
    return {
        "core_technique": {"id": technique.id, "name": technique.name},
        "core_key_indicators": (
            list(technique.key_indicators) if technique.key_indicators is not None else None
        ),
        "core_basis": "core",
    }


def profile_workbook(path: str | os.PathLike[str]) -> dict:
    """Profile one workbook. Emits no cell values (names/counts/flags only)."""
    from openpyxl import load_workbook  # noqa: F401  (import guarded for clarity)

    file_path = Path(path)
    raw = file_path.read_bytes()
    parts: dict[str, int] = {}
    entry_count = 0
    with zipfile.ZipFile(file_path) as zf:
        for part_name in zf.namelist():
            entry_count += 1
            kind = _part_kind(part_name)
            if kind == "external_links" and part_name.endswith(".rels"):
                continue  # relationship parts are not links
            parts[kind] = parts.get(kind, 0) + 1
        # connections live as <connection> elements inside one part; count
        # elements (never names) so the profile reports real connection count.
        if "xl/connections.xml" in zf.namelist():
            conn_raw = zf.read("xl/connections.xml").decode("utf-8", errors="replace")
            parts["connections"] = len(re.findall(r"<connection[ >]", conn_raw))
    parts_total = entry_count  # zip entries; by_kind.connections counts elements
    has_pivot = parts.get("pivot_tables", 0) > 0
    has_model = parts.get("model", 0) > 0
    has_table = parts.get("tables", 0) > 0
    has_external = parts.get("connections", 0) > 0 or parts.get("external_links", 0) > 0

    sheets, sign_profile, header_corpus_raw, header_entries = _read_sheets(file_path)
    dimensions, measures, pivot_data_fields = _pivot_field_names(file_path)
    table_columns = _table_columns(file_path)

    # Vocabulary-gated emission: ordinary cell text leaves only via _emit_cell;
    # schema-part names (pivot/table) stay verbatim.
    header_corpus: list[tuple[str, str]] = []
    emitted_sheets: list[dict] = []
    for s in sheets:
        entries = header_entries.get(s["name"], [])
        emitted_texts = [_emit_cell(idx, val) for idx, val in entries]
        emitted_sheets.append({**s, "header_text": emitted_texts})
        for text in emitted_texts:
            header_corpus.append((f"sheet:{s['name']}", text))
    sheets = emitted_sheets

    header_words = {t for _src, cell in header_corpus_raw for t in _tokens(cell)}
    second_header_block = (
        len({tuple(s["header_text"]) for s in sheets if s["header_text"]}) > 1
    )

    # prototype precedence: mixed > pivot_summary > ledger > transaction_level > unknown
    if has_pivot and (has_table or second_header_block):
        structure_kind, structure_rule = (
            "mixed",
            "prototype rule: pivot part present AND (table part present OR a second header block exists)",
        )
    elif has_pivot:
        structure_kind, structure_rule = (
            "pivot_summary",
            "prototype rule: pivot part present and no table part / second header block",
        )
    elif bool(header_words & DEBIT_CREDIT_WORDS) and bool(header_words & ACCOUNT_WORDS):
        structure_kind, structure_rule = (
            "ledger",
            "prototype rule: headers contain debit/credit words AND account words, no pivot part",
        )
    elif (
        bool(header_words & DATE_WORDS)
        and bool(header_words & AMOUNT_WORDS)
        and not has_pivot
    ):
        structure_kind, structure_rule = (
            "transaction_level",
            "prototype rule: headers contain a date word AND an amount word, no pivot part",
        )
    else:
        structure_kind, structure_rule = ("unknown", "prototype rule: no rule fired")

    readable_state = (
        "partly_readable"
        if (has_model or has_external)
        else "fully_readable"
    )
    readable_reason = (
        "prototype rule: embedded data model or external connection part present"
        if readable_state == "partly_readable"
        else "prototype rule: no model/external part detected"
    )

    names_by_tech = _input_names_by_technique()
    corpus = header_corpus + [("pivot:measure", m) for m in measures]
    candidates: list[dict] = []
    for tid, input_names in names_by_tech.items():
        for input_name in input_names:
            for source, text in corpus:
                match = _match(text, input_name)
                if match:
                    candidates.append(
                        {
                            "input": input_name,
                            "technique": tid,
                            "column": f"{source}::{text}",
                            "match": match,
                            "state": "proposed",
                            **_core_fields(tid),
                        }
                    )

    flags: list[dict] = []
    transaction_sheet = any(
        {t for cell in s["header_text"] for t in _tokens(cell)} & DATE_WORDS
        and {t for cell in s["header_text"] for t in _tokens(cell)} & AMOUNT_WORDS
        for s in sheets
    )
    if structure_kind in ("pivot_summary", "mixed") and not transaction_sheet:
        flags.append(
            {
                "flag": "summary_level_only",
                "reason": "prototype rule: summary structure detected and no sheet carries transaction-level headers",
            }
        )
    if readable_state == "partly_readable":
        flags.append({"flag": "unreadable_part", "reason": readable_reason})
    if any(
        v["positive"] and v["negative"] for v in sign_profile.values()
    ):
        flags.append(
            {
                "flag": "sign_convention_assumed",
                "reason": "prototype rule: a numeric column holds both positive and negative values (counts only)",
            }
        )
    if structure_kind != "unknown":
        flags.append(
            {
                "flag": "structure_assumed",
                "reason": f"prototype rule: structure_kind={structure_kind} decided by: {structure_rule}",
            }
        )
    if candidates:
        flags.append(
            {
                "flag": "unconfirmed_mapping",
                "reason": "prototype rule: candidate column-to-input links exist; all remain proposed, unconfirmed",
            }
        )

    per_technique_columns: dict[str, list[str]] = {}
    for c in candidates:
        per_technique_columns.setdefault(c["technique"], []).append(c["column"])
    inquiries: list[dict] = []
    for entry in flags:
        template = INQUIRY_TABLE.get(entry["flag"])
        if not template:
            continue
        if entry["flag"] == "structure_assumed":
            en = template["en"].format(kind=structure_kind, rule=structure_rule)
            ar = template["ar"].format(kind=structure_kind, rule=structure_rule)
        elif entry["flag"] == "unconfirmed_mapping":
            for tid, columns in per_technique_columns.items():
                en = template["en"].format(t=tid, list=", ".join(columns))
                ar = template["ar"].format(t=tid, list=", ".join(columns))
                inquiries.append(
                    {"flag": entry["flag"], "role": template["role"], "en": en, "ar": ar}
                )
            continue
        else:
            en, ar = template["en"], template["ar"]
        inquiries.append(
            {"flag": entry["flag"], "role": template["role"], "en": en, "ar": ar}
        )
    inquiries = inquiries[:8]  # prototype cap

    preliminary: list[dict] = []
    for rec in bridge.collect_all_evidence({}):
        if rec.layer != "erp":
            continue
        missing: list[str] = []
        for source in rec.evidence_sources:
            detail = source.detail or ""
            marker = "missing required inputs: "
            if marker in detail:
                missing.extend(
                    p.strip() for p in detail.split(marker, 1)[1].split(",") if p.strip()
                )
        note = rec.thesis_note or ""
        if note.startswith("missing input: "):
            missing.extend(
                p.strip() for p in note.split("missing input: ", 1)[1].split(",") if p.strip()
            )
        preliminary.append(
            {
                "technique_id": rec.technique_id,
                "status": rec.status,
                "missing_inputs": sorted(set(missing)),
            }
        )

    return {
        "file_name": file_path.name,
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "parts": {"total": parts_total, "by_kind": parts},
        "sheets": sheets,
        "structure_kind": structure_kind,
        "structure_rule": structure_rule,
        "readable_state": readable_state,
        "measures": measures,
        "pivot_data_fields": pivot_data_fields,
        "dimensions": dimensions,
        "table_columns": table_columns,
        "sign_profile": sign_profile,
        "flags": flags,
        "candidates": candidates,
        "inquiries": inquiries,
        "preliminary": preliminary,
    }
