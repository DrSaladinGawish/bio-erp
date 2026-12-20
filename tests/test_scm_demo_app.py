"""SCM demo app tests (TestClient). Standalone, --noconftest.

Covers: /core read-only surface, /intake/profile guards (415/413), temp-file
cleanup, and /diagnosis/run shape.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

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

_APP = PROJECT_ROOT / "scripts" / "scm_demo_app.py"
_spec = importlib.util.spec_from_file_location("scm_demo_app_tests", _APP)
demo = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = demo
_spec.loader.exec_module(demo)

from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(demo.app)


def _xlsx_bytes() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Trnx"
    ws.append(["date", "amount", "account"])
    ws.append(["2026-01-01", 10.0, "1001"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_core_summary_200():
    r = client.get("/core/summary")
    assert r.status_code == 200
    body = r.json()
    assert body.get("core") == "available"
    assert body.get("release") == "core-v1.0-seed"
    counts = body.get("counts", {})
    assert counts.get("techniques") == 29
    assert counts.get("concepts") == 251
    assert counts.get("questions") == 145


def test_core_technique_t01_detail():
    r = client.get("/core/techniques/T01")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "T01"
    assert body["concepts"] and body["questions"] and body["key_indicators"]
    assert body["rules"]["basis"] == "none"
    assert body["rules"]["en"] == "No basis in the Core"
    assert body["rules"]["ar"] == "لا يوجد أساس في الـ Core"


def test_core_routes_are_read_only():
    for route in demo.app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/core"):
            methods = {m.upper() for m in getattr(route, "methods", set())}
            assert methods <= {"GET", "HEAD", "OPTIONS"}, f"{path} allows {methods}"


def test_profile_tiny_xlsx():
    r = client.post(
        "/intake/profile",
        files={"file": ("tiny.xlsx", _xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 200
    body = r.json()
    assert "structure_kind" in body and "sheets" in body and "preliminary" in body


def test_profile_txt_rejected_415():
    r = client.post(
        "/intake/profile",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 415


def test_profile_oversized_rejected_413():
    big = b"0" * (25 * 1024 * 1024 + 1)
    r = client.post(
        "/intake/profile",
        files={"file": ("big.xlsx", big, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 413


def test_temp_file_deleted_after_request():
    tmpdir = Path(tempfile.gettempdir())
    before = set(tmpdir.glob("scm_profile_*.xlsx"))
    r = client.post(
        "/intake/profile",
        files={"file": ("tiny.xlsx", _xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 200
    after = set(tmpdir.glob("scm_profile_*.xlsx"))
    assert after == before


def test_diagnosis_run_empty_inputs():
    r = client.post("/diagnosis/run", json={})
    assert r.status_code == 200
    results = r.json()["results"]
    assert len(results) == 29
    assert all("status" in x and "evidence_grade" in x and "flags" in x for x in results)


def test_index_page_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "SCM" in r.text
