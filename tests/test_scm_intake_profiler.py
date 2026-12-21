"""Intake profiler tests (privacy contract version). Workbooks are built here
with openpyxl + zipfile; no owner data is used. Standalone, --noconftest.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)
os.environ.setdefault(
    "DATABASE_URL_READONLY",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)

_PROFILER = PROJECT_ROOT / "app" / "organs" / "scm_diagnosis_organ" / "intake" / "profiler.py"
_spec = importlib.util.spec_from_file_location("scm_intake_profiler_tests", _PROFILER)
profiler = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = profiler
_spec.loader.exec_module(profiler)


def _write_xlsx(path: Path, sheets: list[tuple[str, list[list[object]]]]) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    wb.save(str(path))
    return path


def _inject_parts(path: Path, parts: dict[str, bytes]) -> Path:
    tmp = path.with_suffix(".injected.xlsx")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        for name, payload in parts.items():
            dst.writestr(name, payload)
    tmp.replace(path)
    return path


def test_plain_transaction_table(tmp_path):
    p = _write_xlsx(
        tmp_path / "plain.xlsx",
        [("Trnx", [["date", "amount", "account"], ["2026-01-01", 10.0, "1001"], ["2026-01-02", -5.0, "1002"]])],
    )
    out = profiler.profile_workbook(p)
    assert out["structure_kind"] == "transaction_level"
    assert out["readable_state"] == "fully_readable"
    assert all(f["flag"] != "unreadable_part" for f in out["flags"])


def test_pivot_and_model_parts(tmp_path):
    p = _write_xlsx(tmp_path / "piv.xlsx", [("Summary", [["region", "total"], ["north", 1.0]])])
    p = _inject_parts(
        p,
        {
            "xl/pivotTables/pivotTable1.xml": b"<x><field name='RegionField'/><dataField name='TotalMeasure'/></x>",
            "xl/model/item.data": b"model",
        },
    )
    out = profiler.profile_workbook(p)
    assert out["structure_kind"] in ("pivot_summary", "mixed")
    assert out["readable_state"] == "partly_readable"
    flag_names = {f["flag"] for f in out["flags"]}
    assert {"summary_level_only", "unreadable_part"} <= flag_names
    inquiry_flags = {i["flag"] for i in out["inquiries"]}
    assert {"summary_level_only", "unreadable_part"} <= inquiry_flags


def test_privacy_unique_cell_text_is_masked(tmp_path):
    p = _write_xlsx(
        tmp_path / "priv.xlsx",
        [
            ("Sheet1", [["XCLI-77-UNIT-9d3f", "date"], ["XCLI-88-ROW-42ab", 1.0]]),
            ("Pivot", [["ZPIV-66-LABEL-31cc", "amount"], [7.0, 2.0]]),
        ],
    )
    blob = json.dumps(profiler.profile_workbook(p), ensure_ascii=False)
    for token in ("XCLI-77-UNIT-9d3f", "XCLI-88-ROW-42ab", "ZPIV-66-LABEL-31cc"):
        assert token not in blob


def test_vocabulary_headers_are_emitted(tmp_path):
    p = _write_xlsx(tmp_path / "vocab.xlsx", [("S", [["date", "amount", "مبلغ"], [1, 2, 3]])])
    out = profiler.profile_workbook(p)
    header_text = [t for s in out["sheets"] for t in s["header_text"]]
    for token in ("date", "amount", "مبلغ"):
        assert token in header_text


def test_pivot_field_names_are_emitted_verbatim(tmp_path):
    p = _write_xlsx(tmp_path / "pf.xlsx", [("S", [["a", "b"], [1, 2]])])
    p = _inject_parts(
        p,
        {
            "xl/pivotCache/pivotCacheDefinition1.xml": b"<x><field name='Client'/><field name='Trnx_Source'/><dataField name='Net_VAT'/></x>",
            "xl/pivotTables/pivotTable1.xml": b"<x><dataField name='VAT'/><dataField name='Gross'/></x>",
        },
    )
    out = profiler.profile_workbook(p)
    assert out["measures"] == ["Net_VAT"]
    assert out["pivot_data_fields"] == ["VAT", "Gross"]
    assert {"Client", "Trnx_Source"} <= set(out["dimensions"])


def test_cost_header_candidate_carries_real_core_fields(tmp_path):
    p = _write_xlsx(
        tmp_path / "cost.xlsx",
        [("Costs", [["cost", "amount"], [10.0, 20.0]])],
    )
    out = profiler.profile_workbook(p)
    assert "cost" in [t for s in out["sheets"] for t in s["header_text"]]
    t01 = [c for c in out["candidates"] if c["technique"] == "T01"]
    assert t01
    cand = t01[0]
    assert cand["state"] == "proposed"
    assert cand["core_technique"]["id"] == "T01"
    assert cand["core_technique"]["name"]
    assert cand["core_key_indicators"]
    assert cand["core_basis"] == "core"


def test_pivot_data_fields_split_from_cache_measures(tmp_path):
    p = _write_xlsx(tmp_path / "pdf.xlsx", [("S", [["a", "b"], [1, 2]])])
    p = _inject_parts(
        p,
        {
            "xl/pivotCache/pivotCacheDefinition1.xml": (
                b"<x><cacheField name='[Append1].[Client].[Client]'/>"
                b"<cacheField name='[Measures].[Sum of Net_VAT]'/>"
                b"<cacheField name='[Measures].[Sum of Bnk_EGP_Amt]'/></x>"
            ),
            "xl/pivotTables/pivotTable1.xml": (
                b"<x><dataField name='VAT'/><dataField name='Gross'/>"
                b"<dataField name='Sum of Bnk_EGP_Amt'/></x>"
            ),
        },
    )
    out = profiler.profile_workbook(p)
    assert out["measures"] == ["Net_VAT", "Bnk_EGP_Amt"]
    assert out["pivot_data_fields"] == ["VAT", "Gross", "Bnk_EGP_Amt"]
    assert "Client" in out["dimensions"]


def test_cost_header_candidate_carries_core_fields(tmp_path):
    p = _write_xlsx(tmp_path / "costhdr.xlsx", [("S", [["cost", "note"], [1.0, "x"]])])
    out = profiler.profile_workbook(p)
    t01 = [c for c in out["candidates"] if c["technique"] == "T01"]
    assert t01
    for c in t01:
        assert c["core_basis"] == "core"
        assert c["core_technique"]["id"] == "T01"
        assert c["core_technique"]["name"]
        assert "core_key_indicators" in c


def test_profiler_source_has_no_privacy_marker_word():
    source = _PROFILER.read_text(encoding="utf-8")
    assert "sentinel" not in source.lower()


def test_exact_candidate_is_proposed_only_with_core_fields(tmp_path):
    p = _write_xlsx(
        tmp_path / "cand.xlsx",
        [("Cands", [["abc_cost_pool_total", "note"], [123.0, "XNOTE-99-UNIQUE"]])],
    )
    out = profiler.profile_workbook(p)
    exact = [
        c for c in out["candidates"]
        if c["match"] == "exact" and c["input"] == "abc_cost_pool_total"
    ]
    assert exact and all(c["state"] == "proposed" for c in exact)
    for c in out["candidates"]:
        assert "core_technique" in c and "core_key_indicators" in c and "core_basis" in c
        assert c["state"] == "proposed"


def test_inquiries_shape(tmp_path):
    p = _write_xlsx(tmp_path / "inq.xlsx", [("S", [["date", "amount"], [1, 2]])])
    out = profiler.profile_workbook(p)
    assert out["inquiries"]
    assert len(out["inquiries"]) <= 8
    for i in out["inquiries"]:
        assert set(i) >= {"flag", "role", "en", "ar"}


def test_preliminary_eleven_no_data(tmp_path):
    p = _write_xlsx(tmp_path / "empty.xlsx", [("Blank", [])])
    out = profiler.profile_workbook(p)
    assert len(out["preliminary"]) == 11
    assert all(e["status"] == "no_data" for e in out["preliminary"])
    t01 = next(e for e in out["preliminary"] if e["technique_id"] == "T01")
    assert "abc_activity_data" in t01["missing_inputs"]
