"""Focused acceptance tests for the T04 routing/sufficiency fix (Round 3, G14).

Standalone by design:
  * inserts the project root into sys.path itself;
  * sets placeholder DATABASE_URL / DATABASE_URL_READONLY via
    os.environ.setdefault BEFORE importing the bridge (config never loads a
    real database here);
  * never imports app.main, never opens a DB connection, and must be run
    with --noconftest because tests/conftest.py performs DDL against the
    test database.

Run:  pytest --noconftest tests/test_scm_diagnosis_t04.py -q
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")
os.environ.setdefault("DATABASE_URL_READONLY", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")

_BRIDGE_PATH = PROJECT_ROOT / "app" / "services" / "scm_evidence_bridge.py"
_spec = importlib.util.spec_from_file_location("scm_evidence_bridge_standalone", _BRIDGE_PATH)
bridge = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = bridge
_spec.loader.exec_module(bridge)


COST_DRIVERS = [
    {"name": "Batch setup", "type": "structural", "rate": 2.0, "volume": 3.0},
    {"name": "Rework", "type": "executional", "rate": 4.0, "volume": 5.0},
]


def _metric(record, name):
    for m in record.metrics:
        if m.name == name:
            return m.value
    return None


def _record(results, tid):
    return next(r for r in results if r.technique_id == tid)


def test_t04_empty_input_returns_no_data():
    results = bridge.collect_all_evidence({})
    assert len(results) == 29

    t04 = _record(results, "T04")
    assert t04.status == "no_data"
    # G10 transparency: T04 must explicitly carry meta_only_insufficient=True
    # whenever the only available source is the derived meta-analysis.
    assert _metric(t04, "meta_only_insufficient") is True
    assert _metric(t04, "meta_source_is_derived") is True

    # G9 (documented, deferred): T12 with NO keys at all is no_data ...
    assert _record(results, "T12").status == "no_data"


def test_t04_with_cost_drivers_returns_ok():
    results = bridge.collect_all_evidence({"cost_drivers": COST_DRIVERS})
    t04 = _record(results, "T04")

    assert t04.status == "ok"
    assert _metric(t04, "total_cost_drivers") == 2
    assert _metric(t04, "structural_drivers") == 1
    assert _metric(t04, "executional_drivers") == 1
    assert _metric(t04, "total_driven_cost") == 26.0
    assert _metric(t04, "meta_only_insufficient") is False
    assert _metric(t04, "meta_source_is_derived") is True

    sources = {s.adapter: s for s in t04.evidence_sources}
    assert set(sources) == {
        "fetch_cost_driver_evidence",
        "fetch_scm_meta_evidence",
    }
    for src in sources.values():
        assert src.status == "ok"

    # G13: endpoint transparency on both sources.
    assert sources["fetch_cost_driver_evidence"].endpoint == (
        "/api/v1/cost-management/abc/calculate-rate"
    )
    assert sources["fetch_scm_meta_evidence"].endpoint == (
        "/api/v1/scm-diagnosis/meta/diagnose"
    )


def test_t12_empty_harvest_lists_are_not_quality_evidence():
    """G9 CLOSED in Round 4 (R4-1): empty harvest shapes give no_data.

    Feeding EMPTY dq_* lists (as opposed to omitting the keys) used to make the
    engine treat an empty ledger as a perfect one (ok / 100 / PASS). Under the
    R4-1 missing-input rules an empty container is a missing input, so both the
    key-absent and the empty-list shapes return no_data; the historical ok/100/
    PASS behaviour no longer exists in this repository.
    """
    ev = bridge.fetch_data_quality_evidence(
        accounts=[],
        transactions=[],
        journal_entries=[],
    )
    assert ev.status == "no_data"
    assert ev.error_detail is None
    assert ev.thesis_note is not None and ev.thesis_note.startswith("missing input:")
    assert _metric(ev, "overall_quality_score") is None
