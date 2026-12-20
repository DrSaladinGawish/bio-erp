"""R6-1 route-level tests for POST /data-quality/audit (G9 leak measurement).

Standalone: sys.path bootstrap, placeholder DATABASE_URL env vars set before
importing anything from the app package, no app.main import, no DB. Run with
--noconftest (tests/conftest.py performs DDL).

Test (a) is written against the REQUIRED behaviour: an empty request must not
return a perfect score or a pass, and must state that data is missing. As of
Round 5's read of router.py the route has no such guard, so (a) is expected
to FAIL before the fix; running it records the prediction as a measurement.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")
os.environ.setdefault("DATABASE_URL_READONLY", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.organs.scm_diagnosis_organ.router import router  # noqa: E402

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_empty_request_is_not_a_pass():
    resp = client.post("/data-quality/audit", json={})
    assert resp.status_code == 422, resp.text
    detail = str(resp.json().get("detail", ""))
    assert detail.startswith("missing input:"), detail
    for name in ("accounts", "transactions", "journal_entries"):
        assert name in detail, detail


def test_valid_rows_report_score_skips_and_threshold():
    payload = {
        "accounts": [
            {"code": "1001", "coa_mapped": True},
            {"code": "1002", "coa_mapped": False},
        ],
        "transactions": [
            {"invoice_no": "INV/1", "vendor_id": 7, "amount": 50.0}
        ],
        "journal_entries": [
            {"id": 1, "amount": 10.0},
            {"id": 2, "amount": 12.0},
            {"id": 3, "amount": 11.0},
            {"id": 4, "amount": 9.0},
        ],
    }
    resp = client.post("/data-quality/audit", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for key in ("overall_quality_score", "rows_skipped", "quality_threshold_used"):
        assert key in body, key
