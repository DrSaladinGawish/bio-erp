"""Core v0 loader tests — read-only consultant reference contract.

Standalone, --noconftest. Uses the real vendored ``core/data`` release plus a
tampered temp copy for the integrity check. No database, no network.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

_CORE_PKG = PROJECT_ROOT / "app" / "organs" / "scm_diagnosis_organ" / "core"
_spec = importlib.util.spec_from_file_location(
    "scm_core_pkg_tests", _CORE_PKG / "__init__.py",
    submodule_search_locations=[str(_CORE_PKG)],
)
core = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = core
_spec.loader.exec_module(core)

DATA_DIR = _CORE_PKG / "data"


def test_load_succeeds_counts_equal_manifest():
    release = core.load_core()
    manifest_counts = release.manifest["node_counts"]
    for key in ("techniques", "concepts", "questions"):
        assert release.counts[key] == manifest_counts[key]
    assert release.counts["techniques"] == 29
    assert release.counts["concepts"] == 251
    assert release.counts["questions"] == 145


def test_tampered_copy_raises_integrity_error(tmp_path):
    tampered = tmp_path / "data"
    shutil.copytree(DATA_DIR, tampered)
    victim = tampered / "concepts.json"
    raw = bytearray(victim.read_bytes())
    raw[10] ^= 0xFF
    victim.write_bytes(bytes(raw))
    with pytest.raises(core.CoreIntegrityError) as exc:
        core.load_core(tampered)
    assert "concepts.json" in str(exc.value)


def test_no_write_function_and_mutation_raises():
    release = core.load_core()
    # frozen dataclasses reject attribute mutation
    with pytest.raises(dataclasses.FrozenInstanceError):
        release.techniques[0].id = "T99"
    # MappingProxyType mappings reject item assignment
    with pytest.raises(TypeError):
        release.manifest["release"] = "evil"
    # no public write API exists on the package surface
    for name in ("save_core", "write_core", "update_core", "put_core", "delete_core"):
        assert not hasattr(core, name)


def test_rule_empty_ref_code_rejected():
    with pytest.raises(ValueError):
        core.Rule(id="r1", technique_id="T01", statement="s", ref_code="")
    with pytest.raises(ValueError):
        core.Rule(id="r2", technique_id="T01", statement="s", ref_code="   ")


def test_followup_empty_ref_code_rejected():
    with pytest.raises(ValueError):
        core.FollowUp(
            parent_question_id="q1", child_question_id="q2",
            trigger="t", ref_code="",
        )


def test_rules_for_returns_no_basis_exact_text():
    core.load_core()
    for tid in ("T01", "T28", "T99"):
        result = core.rules_for(tid)
        assert isinstance(result, core.NoBasis)
        assert result.en == "No basis in the Core"
        assert result.ar == "لا يوجد أساس في الـ Core"


def test_key_indicators_verbatim_from_file():
    core.load_core()
    payload = json.loads(
        (DATA_DIR / "diagnostic_questions_29_techniques.json").read_text(
            encoding="utf-8-sig"
        )
    )
    blocks = payload["diagnostic_questions"]
    assert core.key_indicators_for("T01")
    for tid, block in blocks.items():
        expected = block.get("key_indicators")
        got = core.key_indicators_for(tid)
        if expected is None:
            assert got is None
        else:
            assert got == list(expected)


def test_load_report_unresolved_present():
    release = core.load_core()
    assert isinstance(release.load_report.unresolved, tuple)
    assert isinstance(release.load_report.notes, tuple)
