"""R4-1 acceptance: every ERP adapter must return no_data (never ok, never
error, never an escaping KeyError/TypeError) for each blank shape
None, {}, [], [{}], "" - applied to that adapter's inputs.

Standalone: sys.path bootstrapping, placeholder DATABASE_URL env vars set via
os.environ.setdefault before importing the bridge only, no app.main import,
no DB connection. Run with --noconftest (tests/conftest.py performs DDL).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")
os.environ.setdefault("DATABASE_URL_READONLY", "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder")

_BRIDGE_PATH = PROJECT_ROOT / "app" / "services" / "scm_evidence_bridge.py"
_spec = importlib.util.spec_from_file_location("scm_evidence_bridge_missing_inputs", _BRIDGE_PATH)
bridge = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = bridge
_spec.loader.exec_module(bridge)


SHAPES = [None, {}, [], [{}], ""]


def _cases():
    """(adapter name, callable taking the shape) for the ERP adapters."""
    return {
        "T01 fetch_abc_evidence": lambda s: bridge.fetch_abc_evidence(s, s, s),
        "T02 fetch_value_chain_evidence": lambda s: bridge.fetch_value_chain_evidence(s, s),
        "T03 fetch_target_costing_evidence": lambda s: bridge.fetch_target_costing_evidence(s, s, s),
        "T04 fetch_cost_driver_evidence": lambda s: bridge.fetch_cost_driver_evidence(s),
        "T04 fetch_scm_meta_evidence": lambda s: bridge.fetch_scm_meta_evidence(s),
        "T05 fetch_monte_carlo_evidence": lambda s: bridge.fetch_monte_carlo_evidence(s, s, s),
        "T06 fetch_eva_evidence": lambda s: bridge.fetch_eva_evidence(s, s, s),
        "T06 fetch_dcf_evidence": lambda s: bridge.fetch_dcf_evidence(s, s, s),
        "T07 fetch_vrio_evidence": lambda s: bridge.fetch_vrio_evidence(s),
        "T08 fetch_continuous_audit_evidence": lambda s: bridge.fetch_continuous_audit_evidence(s, s),
        "T12 fetch_data_quality_evidence": lambda s: bridge.fetch_data_quality_evidence(s, s, s),
        "T13 fetch_bsc_evidence": lambda s: bridge.fetch_bsc_evidence(s, s, s, s),
        "T20 fetch_environmental_evidence": lambda s: bridge.fetch_environmental_evidence(s),
    }


@pytest.mark.parametrize("shape", SHAPES, ids=["None", "empty-dict", "empty-list", "list-of-blank-row", "empty-string"])
@pytest.mark.parametrize("adapter_name", list(_cases()), ids=list(_cases()))
def test_adapter_blank_shape_gives_no_data(adapter_name, shape):
    ev = _cases()[adapter_name](shape)
    assert ev.status == "no_data", (adapter_name, shape, ev.status, ev.thesis_note)
    assert ev.error_detail is None
    note = ev.thesis_note or ""
    assert note.startswith("missing input:") or note.startswith("invalid value:"), note
