"""
scm_evidence_bridge.py
======================

Unified evidence adapter for the frozen thesis technique list (T01-T29).

Authority
---------
The technique set, names, categories, and references come from:

    D:\\WORD ASSIGENMENTS\\SCM_AI_Research\\technique_list_T01_T29_frozen_v1.0.json

That file is FROZEN. The registry is generated from it by
``scripts/generate_technique_registry.py`` and carries a ``generated_from``
provenance string on every entry. Nothing here invents a technique, and no
adapter is bound to an ID that is not in the frozen list.

Architecture
------------
  BIO-ERP organs (FastAPI sub-apps)
        |
        v
  SCMEvidenceBridge          <- this module
        |
        v
  TechniqueEvidence          <- unified Pydantic output schema
        |
        v
  scm_diagnosis_organ        <- aggregation + thesis mapping

Layer boundary (fixed by the thesis argument)
---------------------------------------------
  ERP layer        : T01-T08, T12, T13, T20  -> computed here from
                     structured transactional data.
  Inference layer  : T09-T11, T14-T19, T21-T29 -> NOT fetched here. ERP is the
                     evidence factory; synthesis happens in SCM_AI_Research.

Non-thesis adapters
-------------------
Eleven working adapters exist that the frozen taxonomy does not include
(TDABC, RCA, Kaizen, Life-Cycle, Benchmarking, Throughput, Variance, Five
Forces, PESTEL, BCG, VaR). They are registered under
``techniques_not_in_thesis`` and are deliberately excluded from
``collect_all_evidence()``. They are retained for the thesis appendix.
"""

from __future__ import annotations

import json
import random
import statistics
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

REGISTRY_PATH = (
    Path(__file__).parent.parent
    / "organs"
    / "scm_diagnosis_organ"
    / "technique_registry.json"
)


class EvidenceMetric(BaseModel):
    """A single numeric or categorical metric extracted from an organ."""

    name: str
    value: Any
    unit: str | None = None
    interpretation: str | None = None


class EvidenceSource(BaseModel):
    """One adapter's contribution to a technique's evidence.

    A frozen technique may require more than one adapter (T04 uses two, T06
    uses two). The output shape therefore supports N sources per technique ID
    and ``collect_all_evidence()`` does not assume 1:1.
    """

    adapter: str
    status: str = Field(..., description="'ok' | 'no_data' | 'error'")
    metrics: list[EvidenceMetric] = Field(default_factory=list)
    detail: str | None = None
    # G13 transparency: full route this source's evidence came from (or the
    # technique-level route when the adapter did not run). Optional and last,
    # so existing serialized payloads stay valid.
    endpoint: str | None = None


class TechniqueEvidence(BaseModel):
    """Unified evidence record for one frozen SCM technique."""

    technique_id: str = Field(..., description="Frozen ID, e.g. 'T01'")
    technique_name: str
    layer: str = Field(..., description="'erp' or 'inference'")
    organ: str
    endpoint_called: str | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: str = Field(
        ..., description="'ok' | 'no_data' | 'error' | 'inference_layer'"
    )
    metrics: list[EvidenceMetric] = Field(default_factory=list)
    evidence_sources: list[EvidenceSource] = Field(default_factory=list)
    raw_summary: dict[str, Any] = Field(default_factory=dict)
    thesis_note: str | None = None
    error_detail: str | None = None


class DataQualityReport(BaseModel):
    """Output schema for the T12 accounting-information-quality audit."""

    audit_period: str
    gl_completeness: dict[str, Any]
    duplicate_transactions: dict[str, Any]
    variance_outliers: dict[str, Any]
    overall_quality_score: float = Field(..., ge=0.0, le=100.0)
    pass_threshold: bool
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # G9 transparency additions (optional, backward compatible):
    rows_skipped: dict[str, int] = Field(default_factory=dict)
    inputs_defaulted: list[str] = Field(default_factory=list)
    quality_threshold_used: float | None = None


# ---------------------------------------------------------------------------
# Registry loaders (cached at module level)
# ---------------------------------------------------------------------------

_registry: dict[str, dict] = {}
_registry_nt: dict[str, dict] = {}


def _load_registry() -> dict[str, dict]:
    """Load the frozen-inherited registry, preserving frozen order."""
    global _registry
    if not _registry:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))
        _registry = {t["id"]: t for t in data["techniques"]}
    return _registry


def _load_non_thesis() -> dict[str, dict]:
    """Load the appendix registry of adapters outside the frozen taxonomy."""
    global _registry_nt
    if not _registry_nt:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))
        _registry_nt = {t["id"]: t for t in data.get("techniques_not_in_thesis", [])}
    return _registry_nt


def _reg(tid: str) -> dict:
    return _load_registry()[tid]


def _reg_nt(nid: str) -> dict:
    return _load_non_thesis()[nid]


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _endpoint_for(r: dict) -> str | None:
    mount = r.get("mount")
    endpoints = r.get("endpoints") or []
    if not mount or not endpoints:
        return None
    return f"{mount}{endpoints[0]['path']}"


def _endpoint_path_for(r: dict, role: str) -> str | None:
    """Full route for one of a technique's endpoints, honouring endpoint mounts.

    Schema 2.1 carries a single technique-level ``organ``/``mount``. When an
    endpoint that evidences the technique is hosted under a different organ
    (T04's cross-technique meta-analysis lives in scm_diagnosis_organ, not
    cost_management_organ), the generated registry annotates that endpoint with
    optional ``mount``/``organ`` keys. Those keys win over the technique-level
    mount; absent them, the technique-level mount applies.
    """
    for ep in r.get("endpoints") or []:
        if ep.get("role") == role:
            return f"{ep.get('mount') or r.get('mount')}{ep['path']}"
    return None


def _base(
    tid: str,
    *,
    status: str,
    metrics: list[EvidenceMetric] | None = None,
    raw_summary: dict | None = None,
    note: str | None = None,
    endpoint: str | None = None,
) -> TechniqueEvidence:
    r = _reg(tid)
    return TechniqueEvidence(
        technique_id=tid,
        technique_name=r["name"],
        layer=r["layer"],
        organ=r["organ"],
        endpoint_called=endpoint or _endpoint_for(r),
        status=status,
        metrics=metrics or [],
        raw_summary=raw_summary or {},
        thesis_note=note,
    )


def _no_data(tid: str, missing: list[str]) -> TechniqueEvidence:
    return _base(
        tid,
        status="no_data",
        note=f"Missing required inputs: {', '.join(sorted(missing))}",
    )


def _error(tid: str, exc: Exception) -> TechniqueEvidence:
    ev = _base(tid, status="error")
    ev.error_detail = f"{type(exc).__name__}: {exc}"
    return ev


def _inference_placeholder(tid: str) -> TechniqueEvidence:
    r = _reg(tid)
    return TechniqueEvidence(
        technique_id=tid,
        technique_name=r["name"],
        layer="inference",
        organ="SCM_AI_Research",
        status="inference_layer",
        thesis_note=(
            f"{r['name']} sits in the inference layer (SCM_AI_Research). "
            "ERP supplies quantitative evidence; synthesis is external. "
            f"Rationale: {r.get('inference_rationale', 'not computable from ERP transactions.')}"
        ),
    )


def _safe_div(numerator: float, denominator: float) -> float:
    """Division that never raises. Empty/zero denominator yields 0.0."""
    return numerator / denominator if denominator else 0.0


# ---------------------------------------------------------------------------
# Input validity shared rules (G9 / Round 4 R4-1)
# ---------------------------------------------------------------------------
# "Missing" means: key/value absent, None, empty string, empty container, or a
# container whose rows are ALL blank/invalid. An explicitly provided 0, 0.0 or
# False is a VALUE, never blank. "Invalid" means the adapter's own validity
# rule rejects the value (e.g. T05 iterations <= 0, a non-numeric score, a
# driver whose type is neither structural nor executional). Both give
# no_data; the note always says which ("missing input" / "invalid value") and
# names the inputs. No adapter may raise KeyError/TypeError outward.


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, tuple, dict, set)):
        return len(value) == 0
    return False


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _blank_names(pairs: tuple[tuple[str, Any], ...]) -> list[str]:
    return [name for name, value in pairs if _is_blank(value)]


def _no_data_missing(tid: str, names: list[str]) -> TechniqueEvidence:
    return _base(
        tid,
        status="no_data",
        note="missing input: " + ", ".join(sorted(names)),
    )


def _no_data_invalid(tid: str, detail: str) -> TechniqueEvidence:
    return _base(tid, status="no_data", note="invalid value: " + detail)


def _clean_rows(
    rows: list[dict],
    required: tuple[str, ...],
    *,
    numeric: tuple[str, ...] = (),
    allow_empty: tuple[str, ...] = (),
    row_rule=None,
) -> tuple[list[dict], int, list[str]]:
    """Drop whole rows that lack or blank a required key; count them.

    ``required`` lists the keys the adapter's code actually reads (owner
    verified), not the docstring. ``numeric`` adds a real-number check.
    ``allow_empty`` lists keys whose EMPTY LIST is a legitimate value (T08
    findings / recommendations); presence is still required. ``row_rule`` is
    an optional per-row callable returning an optional rejection reason.
    """
    valid: list[dict] = []
    skipped = 0
    reasons: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            reasons.append("row is not an object")
            continue
        reject = None
        for key in required:
            if key not in row:
                reject = f"missing row key: {key}"
                break
            value = row[key]
            if key in allow_empty:
                if value is None or isinstance(value, str) and value.strip() == "":
                    reject = f"blank row key: {key}"
                    break
                continue
            if _is_blank(value):
                reject = f"blank row key: {key}"
                break
            if key in numeric and not _is_number(value):
                reject = f"non-numeric row key: {key}"
                break
        if reject is None and row_rule is not None:
            reject = row_rule(row)
        if reject is None:
            valid.append(row)
        else:
            skipped += 1
            reasons.append(reject)
    return valid, skipped, reasons


def _rows_no_data(
    tid: str, input_name: str, skipped: int, reasons: list[str]
) -> TechniqueEvidence:
    sample = "; ".join(dict.fromkeys(reasons[:3]))
    return _no_data_invalid(
        tid,
        f"{input_name}: all rows dropped (rows_skipped={skipped})"
        + (f"; {sample}" if sample else ""),
    )


def _skipped_metric(skipped: int) -> EvidenceMetric | None:
    return EvidenceMetric(name="rows_skipped", value=skipped) if skipped else None


def _defaulted_metric(names: list[str]) -> EvidenceMetric | None:
    return (
        EvidenceMetric(name="inputs_defaulted", value=sorted(names))
        if names
        else None
    )



# ---------------------------------------------------------------------------
# T01 - Activity-Based Costing (ABC)
# ---------------------------------------------------------------------------


def fetch_abc_evidence(
    activity_data: list[dict],
    cost_pool_total: float,
    cost_driver_quantity: float,
) -> TechniqueEvidence:
    """activity_data: list of {"activity": str, "cost": float, "driver_qty": float}."""
    r = _reg("T01")
    try:
        missing = _blank_names(
            (
                ("activity_data", activity_data),
                ("cost_pool_total", cost_pool_total),
                ("cost_driver_quantity", cost_driver_quantity),
            )
        )
        if missing:
            return _no_data_missing("T01", missing)
        for name, value in (
            ("cost_pool_total", cost_pool_total),
            ("cost_driver_quantity", cost_driver_quantity),
        ):
            if not _is_number(value):
                return _no_data_invalid("T01", f"{name} must be numeric")
        if not isinstance(activity_data, (list, tuple)):
            return _no_data_invalid("T01", "activity_data must be a list of rows")
        # Owner-verified required row key: "cost" only (docstring also mentions
        # activity/driver_qty, which the computation never reads).
        rows, skipped, reasons = _clean_rows(
            activity_data, required=("cost",), numeric=("cost",)
        )
        if not rows:
            return _rows_no_data("T01", "activity_data", skipped, reasons)
        driver_rate = _safe_div(cost_pool_total, cost_driver_quantity)
        total_allocated = sum(row["cost"] for row in rows)
        return _base(
            "T01",
            status="ok",
            metrics=[
                EvidenceMetric(
                    name="driver_rate", value=round(driver_rate, 4), unit="cost/unit"
                ),
                EvidenceMetric(
                    name="total_allocated_overhead", value=round(total_allocated, 2)
                ),
                EvidenceMetric(name="activity_count", value=len(rows)),
                *([m] if (m := _skipped_metric(skipped)) else []),
            ],
            raw_summary={
                "cost_pool_total": cost_pool_total,
                "driver_quantity": cost_driver_quantity,
            },
            note="ABC driver rates computed; overhead fully traced to cost objects.",
            endpoint=f"{r['mount']}/abc/full-analysis",
        )
    except Exception as exc:  # noqa: BLE001 - adapter boundary must not raise
        return _error("T01", exc)


# ---------------------------------------------------------------------------
# T02 - Value Chain Analysis
# ---------------------------------------------------------------------------


def fetch_value_chain_evidence(
    primary_activities: list[dict],
    support_activities: list[dict],
) -> TechniqueEvidence:
    """Activities: list of {"name": str, "cost": float, "value_added": float}."""
    r = _reg("T02")
    try:
        missing = _blank_names(
            (("primary_activities", primary_activities), ("support_activities", support_activities))
        )
        if missing:
            return _no_data_missing("T02", missing)
        for name, value in (
            ("primary_activities", primary_activities),
            ("support_activities", support_activities),
        ):
            if not isinstance(value, (list, tuple)):
                return _no_data_invalid("T02", f"{name} must be a list of rows")
        activities = list(primary_activities) + list(support_activities)
        # Owner-verified required row keys: name, cost, value_added.
        rows, skipped, reasons = _clean_rows(
            activities,
            required=("name", "cost", "value_added"),
            numeric=("cost", "value_added"),
        )
        if not rows:
            return _rows_no_data("T02", "primary/support activities", skipped, reasons)
        total_cost = sum(row["cost"] for row in rows)
        total_value = sum(row["value_added"] for row in rows)
        high_leverage = [
            row["name"]
            for row in rows
            if row["cost"] > 0 and _safe_div(row["value_added"], row["cost"]) > 1.5
        ]
        return _base(
            "T02",
            status="ok",
            metrics=[
                EvidenceMetric(name="total_chain_cost", value=round(total_cost, 2)),
                EvidenceMetric(name="total_value_added", value=round(total_value, 2)),
                EvidenceMetric(
                    name="value_cost_ratio",
                    value=round(_safe_div(total_value, total_cost), 4),
                ),
                EvidenceMetric(
                    name="high_leverage_activities", value=len(high_leverage)
                ),
                *([m] if (m := _skipped_metric(skipped)) else []),
            ],
            raw_summary={"high_leverage_activities": high_leverage},
            note="Value chain mapped; high-leverage activities (V/C > 1.5x) identified.",
            endpoint=f"{r['mount']}/value-chain/analyze",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T02", exc)


# ---------------------------------------------------------------------------
# T03 - Target Costing
# ---------------------------------------------------------------------------


def fetch_target_costing_evidence(
    market_price: float,
    desired_profit_margin: float,
    current_cost: float,
) -> TechniqueEvidence:
    r = _reg("T03")
    try:
        missing = _blank_names(
            (
                ("market_price", market_price),
                ("desired_profit_margin", desired_profit_margin),
                ("current_cost", current_cost),
            )
        )
        if missing:
            return _no_data_missing("T03", missing)
        for name, value in (
            ("market_price", market_price),
            ("desired_profit_margin", desired_profit_margin),
            ("current_cost", current_cost),
        ):
            if not _is_number(value):
                return _no_data_invalid("T03", f"{name} must be numeric")
        allowable_cost = market_price * (1 - desired_profit_margin)
        cost_gap = current_cost - allowable_cost
        gap_pct = _safe_div(cost_gap, current_cost) * 100
        return _base(
            "T03",
            status="ok",
            metrics=[
                EvidenceMetric(name="market_price", value=round(market_price, 2)),
                EvidenceMetric(name="allowable_cost", value=round(allowable_cost, 2)),
                EvidenceMetric(name="current_cost", value=round(current_cost, 2)),
                EvidenceMetric(name="cost_gap", value=round(cost_gap, 2)),
                EvidenceMetric(
                    name="gap_pct",
                    value=round(gap_pct, 2),
                    unit="%",
                    interpretation="Positive = cost exceeds target; kaizen/value engineering required.",
                ),
            ],
            note="Target cost derived from market price; gap triggers value engineering.",
            endpoint=f"{r['mount']}/target/calculate",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T03", exc)


# ---------------------------------------------------------------------------
# T04 - Strategic Cost Management (general): cost drivers + meta-analysis
# ---------------------------------------------------------------------------


def fetch_cost_driver_evidence(drivers: list[dict]) -> TechniqueEvidence:
    """drivers: list of {"name": str, "type": "structural"|"executional", "rate": float, "volume": float}."""
    r = _reg("T04")
    try:
        missing = _blank_names((("cost_drivers", drivers),))
        if missing:
            return _no_data_missing("T04", missing)
        if not isinstance(drivers, (list, tuple)):
            return _no_data_invalid("T04", "cost_drivers must be a list of rows")

        def _driver_row_rule(row: dict) -> str | None:
            if row.get("type") not in ("structural", "executional"):
                return "driver type must be structural or executional"
            return None

        # Owner-verified required row keys: type, rate, volume.
        rows, skipped, reasons = _clean_rows(
            drivers,
            required=("type", "rate", "volume"),
            numeric=("rate", "volume"),
            row_rule=_driver_row_rule,
        )
        if not rows:
            return _rows_no_data("T04", "cost_drivers", skipped, reasons)
        structural = [d for d in rows if d["type"] == "structural"]
        executional = [d for d in rows if d["type"] == "executional"]
        total_driven_cost = sum(d["rate"] * d["volume"] for d in rows)
        return _base(
            "T04",
            status="ok",
            metrics=[
                EvidenceMetric(name="total_cost_drivers", value=len(rows)),
                EvidenceMetric(name="structural_drivers", value=len(structural)),
                EvidenceMetric(name="executional_drivers", value=len(executional)),
                EvidenceMetric(
                    name="total_driven_cost", value=round(total_driven_cost, 2)
                ),
                *([m] if (m := _skipped_metric(skipped)) else []),
            ],
            raw_summary={"drivers": rows},
            note="Cost drivers classified as structural vs executional per Shank & Govindarajan.",
            endpoint=f"{r['mount']}/abc/calculate-rate",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T04", exc)


def fetch_scm_meta_evidence(evidence: list[TechniqueEvidence]) -> TechniqueEvidence:
    """Cross-technique meta-analysis over the frozen T01-T29 evidence collection.

    This is T04's second evidence source: the aggregator that turns individual
    technique results into a single SCM diagnosis. It is computed from the
    already-collected records, so it needs no external input.
    """
    r = _reg("T04")
    try:
        if _is_blank(evidence):
            return _no_data_missing("T04", ["evidence (collected technique records)"])
        if not isinstance(evidence, (list, tuple)) or any(
            not isinstance(e, TechniqueEvidence) for e in evidence
        ):
            return _no_data_invalid(
                "T04", "evidence must be a list of collected technique records"
            )
        erp = [e for e in evidence if e.layer == "erp"]
        inference = [e for e in evidence if e.layer == "inference"]
        erp_ok = sum(1 for e in erp if e.status == "ok")
        erp_no_data = sum(1 for e in erp if e.status == "no_data")
        erp_error = sum(1 for e in erp if e.status == "error")
        coverage = _safe_div(erp_ok, len(erp)) * 100
        return _base(
            "T04",
            status="ok",
            metrics=[
                EvidenceMetric(name="techniques_collected", value=len(evidence)),
                EvidenceMetric(name="erp_layer_techniques", value=len(erp)),
                EvidenceMetric(name="erp_layer_ok", value=erp_ok),
                EvidenceMetric(name="erp_layer_no_data", value=erp_no_data),
                EvidenceMetric(name="erp_layer_error", value=erp_error),
                EvidenceMetric(name="inference_layer_techniques", value=len(inference)),
                EvidenceMetric(name="meta_source_is_derived", value=True),
                EvidenceMetric(
                    name="erp_evidence_coverage_pct", value=round(coverage, 2), unit="%"
                ),
            ],
            raw_summary={
                "erp_status": {e.technique_id: e.status for e in erp},
                "inference_ids": [e.technique_id for e in inference],
            },
            note=(
                "Cross-technique SCM diagnosis aggregated over the frozen "
                "T01-T29 collection. Aggregation output alone is NOT sufficient "
                "ERP evidence for T04; the technique also requires its "
                "cost-driver adapter source (see collect_all_evidence)."
            ),
            endpoint=_endpoint_path_for(r, "cross_technique_meta_analysis"),
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T04", exc)


# ---------------------------------------------------------------------------
# T05 - Operations Research: LP / PERT / Monte Carlo
# ---------------------------------------------------------------------------


def fetch_monte_carlo_evidence(
    iterations: int,
    mean_cost: float,
    std_dev: float,
    confidence_level: float | None = None,
) -> TechniqueEvidence:
    """Monte Carlo leg of T05. LP and PERT are not yet adapted (partial)."""
    r = _reg("T05")
    try:
        missing = _blank_names(
            (
                ("iterations", iterations),
                ("mean_cost", mean_cost),
                ("std_dev", std_dev),
            )
        )
        if missing:
            return _no_data_missing("T05", missing)
        defaulted: list[str] = []
        if confidence_level is None:  # sentinel default; value unchanged (0.95)
            confidence_level = 0.95
            defaulted.append("confidence_level")
        try:
            iterations = int(iterations)
        except (TypeError, ValueError):
            return _no_data_invalid("T05", "iterations must be an integer")
        if iterations <= 0:
            return _no_data_invalid("T05", "iterations must be > 0")
        for name, value in (("mean_cost", mean_cost), ("std_dev", std_dev)):
            if not _is_number(value):
                return _no_data_invalid("T05", f"{name} must be numeric")

        random.seed(42)
        samples = [random.gauss(mean_cost, std_dev) for _ in range(iterations)]
        samples.sort()

        var_idx = max(0, min(iterations - 1, int((1 - confidence_level) * iterations)))
        p95_idx = max(0, min(iterations - 1, int(0.95 * iterations)))
        var_value = samples[var_idx]
        p95 = samples[p95_idx]

        return _base(
            "T05",
            status="ok",
            metrics=[
                EvidenceMetric(name="iterations", value=iterations),
                EvidenceMetric(
                    name="mean_simulated_cost",
                    value=round(_safe_div(sum(samples), iterations), 2),
                ),
                EvidenceMetric(name="p95_cost", value=round(p95, 2)),
                EvidenceMetric(
                    name="var_at_confidence",
                    value=round(var_value, 2),
                    unit=f"{int(confidence_level * 100)}% confidence",
                ),
                EvidenceMetric(
                    name="lp_pert_adapted",
                    value=False,
                    interpretation="Partial: LP and PERT are not yet adapted through the evidence bridge.",
                ),
                EvidenceMetric(
                    name="confidence_level_used",
                    value=confidence_level,
                    interpretation=(
                        "Existing code default when omitted (0.95); NOT an approved "
                        "policy value - min_confidence remains open under deferred D4."
                    ),
                ),
                *([m] if (m := _defaulted_metric(defaulted)) else []),
            ],
            note=f"Monte Carlo ({iterations:,} iterations); VaR and P95 cost exposure quantified. LP/PERT partial.",
            endpoint=f"{r['mount']}/monte-carlo/run",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T05", exc)


# ---------------------------------------------------------------------------
# T06 - ERP-Enabled Financial Performance: EVA + DCF
# ---------------------------------------------------------------------------


def fetch_eva_evidence(
    nopat: float, invested_capital: float, wacc: float
) -> TechniqueEvidence:
    """EVA leg of T06."""
    r = _reg("T06")
    try:
        missing = _blank_names(
            (
                ("nopat", nopat),
                ("invested_capital", invested_capital),
                ("wacc", wacc),
            )
        )
        if missing:
            return _no_data_missing("T06", missing)
        for name, value in (
            ("nopat", nopat),
            ("invested_capital", invested_capital),
            ("wacc", wacc),
        ):
            if not _is_number(value):
                return _no_data_invalid("T06", f"{name} must be numeric")
        capital_charge = invested_capital * wacc
        eva = nopat - capital_charge
        return _base(
            "T06",
            status="ok",
            metrics=[
                EvidenceMetric(
                    name="eva",
                    value=round(eva, 2),
                    interpretation="Value created" if eva > 0 else "Value destroyed",
                ),
                EvidenceMetric(name="nopat", value=round(nopat, 2)),
                EvidenceMetric(name="capital_charge", value=round(capital_charge, 2)),
                EvidenceMetric(name="wacc", value=wacc, unit="decimal"),
            ],
            note="EVA = NOPAT - (WACC x Invested Capital). Value-based management anchor.",
            endpoint=f"{r['mount']}/eva/calculate",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T06", exc)


def fetch_dcf_evidence(
    free_cash_flows: list[float],
    discount_rate: float,
    terminal_growth: float,
) -> TechniqueEvidence:
    """DCF leg of T06."""
    r = _reg("T06")
    try:
        missing = _blank_names(
            (
                ("free_cash_flows", free_cash_flows),
                ("discount_rate", discount_rate),
                ("terminal_growth", terminal_growth),
            )
        )
        if missing:
            return _no_data_missing("T06", missing)
        if not isinstance(free_cash_flows, (list, tuple)):
            return _no_data_invalid("T06", "free_cash_flows must be a list")
        for name, value in (("discount_rate", discount_rate), ("terminal_growth", terminal_growth)):
            if not _is_number(value):
                return _no_data_invalid("T06", f"{name} must be numeric")
        skipped = sum(1 for cf in free_cash_flows if not _is_number(cf))
        flows = [cf for cf in free_cash_flows if _is_number(cf)]
        if not flows:
            return _no_data_invalid(
                "T06", f"free_cash_flows: all rows dropped (rows_skipped={skipped})"
            )

        pv_fcfs = [
            cf / (1 + discount_rate) ** (i + 1) for i, cf in enumerate(flows)
        ]

        spread = discount_rate - terminal_growth
        terminal_value = 0.0
        if spread > 0:
            terminal_value = (
                (flows[-1] * (1 + terminal_growth))
                / spread
                / (1 + discount_rate) ** len(flows)
            )
        intrinsic_value = sum(pv_fcfs) + terminal_value

        return _base(
            "T06",
            status="ok",
            metrics=[
                EvidenceMetric(name="intrinsic_value", value=round(intrinsic_value, 2)),
                EvidenceMetric(name="pv_of_fcfs", value=round(sum(pv_fcfs), 2)),
                EvidenceMetric(name="terminal_value", value=round(terminal_value, 2)),
                EvidenceMetric(
                    name="terminal_value_computable",
                    value=spread > 0,
                    interpretation="False when discount rate <= terminal growth.",
                ),
                *([m] if (m := _skipped_metric(skipped)) else []),
            ],
            note="DCF intrinsic value including terminal value.",
            endpoint=f"{r['mount']}/dcf/valuation",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T06", exc)


# ---------------------------------------------------------------------------
# T07 - ERP + Sustainable Competitive Advantage (VRIO)
# ---------------------------------------------------------------------------


def fetch_vrio_evidence(resource_scores: dict[str, dict]) -> TechniqueEvidence:
    """resource_scores: {"resource": {"valuable": bool, "rare": bool, "inimitable": bool, "organised": bool}}."""
    r = _reg("T07")
    try:
        missing = _blank_names((("resource_scores", resource_scores),))
        if missing:
            return _no_data_missing("T07", missing)
        if not isinstance(resource_scores, dict):
            return _no_data_invalid("T07", "resource_scores must be a mapping")
        required_flags = ("valuable", "rare", "inimitable", "organised")
        valid: dict[str, dict] = {}
        skipped = 0
        for name, scores in resource_scores.items():
            if _is_blank(name) or not isinstance(scores, dict):
                skipped += 1
                continue
            if any(flag not in scores or _is_blank(scores[flag]) for flag in required_flags):
                skipped += 1
                continue
            valid[name] = scores
        if not valid:
            return _no_data_invalid(
                "T07",
                f"resource_scores: all entries dropped (rows_skipped={skipped})",
            )
        sustained = [
            name
            for name, s in valid.items()
            if all(s[k] for k in required_flags)
        ]
        return _base(
            "T07",
            status="ok",
            metrics=[
                EvidenceMetric(name="resources_evaluated", value=len(valid)),
                EvidenceMetric(
                    name="sustainable_advantage_count", value=len(sustained)
                ),
                EvidenceMetric(name="sustainable_advantage_resources", value=sustained),
                *([m] if (m := _skipped_metric(skipped)) else []),
            ],
            note="VRIO: resources yielding sustained competitive advantage identified.",
            endpoint=f"{r['mount']}/vrio/analyze",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T07", exc)


# ---------------------------------------------------------------------------
# T08 - Continuous Auditing (ERP-based)
# ---------------------------------------------------------------------------


def fetch_continuous_audit_evidence(
    organization_name: str,
    areas: list[dict],
    audit_scope: str | None = None,
) -> TechniqueEvidence:
    """areas: list of {"area_name", "compliance_score", "effectiveness_score", "findings", "recommendations"}.

    Mirrors POST /api/v1/strategy-monitoring/audit/analyze.
    """
    r = _reg("T08")
    try:
        missing = _blank_names(
            (("organization_name", organization_name), ("areas", areas))
        )
        if missing:
            return _no_data_missing("T08", missing)
        if not isinstance(organization_name, str):
            return _no_data_invalid("T08", "organization_name must be a string")
        defaulted: list[str] = []
        if audit_scope is None:  # sentinel default; value unchanged ("FULL")
            audit_scope = "FULL"
            defaulted.append("audit_scope")
        if not isinstance(areas, (list, tuple)):
            return _no_data_invalid("T08", "areas must be a list of rows")

        def _area_row_rule(row: dict) -> str | None:
            # Owner-verified rule: a missing score must NOT be silently
            # replaced by the historical 5.0 default; the row is dropped.
            for key in ("compliance_score", "effectiveness_score"):
                if not _is_number(row[key]):
                    return f"non-numeric row key: {key}"
            return None

        # Owner-verified required row keys; findings/recommendations may be
        # legitimately EMPTY lists (an area with no findings is normal).
        rows, skipped, reasons = _clean_rows(
            areas,
            required=(
                "area_name",
                "compliance_score",
                "effectiveness_score",
                "findings",
                "recommendations",
            ),
            allow_empty=("findings", "recommendations"),
            row_rule=_area_row_rule,
        )
        if not rows:
            return _rows_no_data("T08", "areas", skipped, reasons)

        overall = []
        weak_areas: list[str] = []
        total_findings = 0
        total_recommendations = 0

        for area in rows:
            compliance = float(area["compliance_score"])
            effectiveness = float(area["effectiveness_score"])
            avg_score = (compliance + effectiveness) / 2
            if avg_score < 5:
                weak_areas.append(str(area["area_name"]))
            total_findings += len(area["findings"] or [])
            total_recommendations += len(area["recommendations"] or [])
            overall.append(compliance)

        overall_compliance = _safe_div(sum(overall), len(overall))

        return _base(
            "T08",
            status="ok",
            metrics=[
                EvidenceMetric(name="audit_areas", value=len(rows)),
                EvidenceMetric(
                    name="overall_compliance",
                    value=round(overall_compliance, 2),
                    unit="/10",
                ),
                EvidenceMetric(
                    name="weak_areas",
                    value=len(weak_areas),
                    interpretation="Areas with average score < 5.",
                ),
                EvidenceMetric(name="total_findings", value=total_findings),
                EvidenceMetric(
                    name="total_recommendations", value=total_recommendations
                ),
                EvidenceMetric(
                    name="compliance_status",
                    value="STRONG"
                    if overall_compliance >= 8
                    else "ADEQUATE"
                    if overall_compliance >= 5
                    else "WEAK",
                ),
                *([m] if (m := _skipped_metric(skipped)) else []),
                *([m] if (m := _defaulted_metric(defaulted)) else []),
            ],
            raw_summary={
                "organization": organization_name,
                "scope": audit_scope,
                "weak_areas": weak_areas,
            },
            note="Continuous auditing: compliance and effectiveness assessed per control area.",
            endpoint=f"{r['mount']}/audit/analyze",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T08", exc)


# ---------------------------------------------------------------------------
# T12 - ERP + Accounting Information Quality
# ---------------------------------------------------------------------------


def run_data_quality_audit(
    accounts: list[dict],
    transactions: list[dict],
    journal_entries: list[dict],
    audit_period: str | None = None,
    quality_threshold: float = 75.0,
) -> DataQualityReport:
    """Three-check accounting information quality audit.

    Missing/blank containers are rejected upstream by
    ``fetch_data_quality_evidence``; an empty ledger is never scored as a
    perfect one. Row keys the code actually reads (owner-verified):
    accounts -> ``coa_mapped`` (plus ``code`` when the account is unmapped);
    transactions -> ``invoice_no``, ``vendor_id``, ``amount``;
    journal_entries -> ``amount`` (plus ``id`` for outlier rows). Rows lacking
    a required key are dropped whole and counted in ``rows_skipped``.
    """
    defaulted: list[str] = []
    if audit_period is None:  # sentinel default; value unchanged ("current")
        audit_period = "current"
        defaulted.append("audit_period")

    def _account_rule(row: dict) -> str | None:
        # code is required only for unmapped accounts (unmapped_codes listing).
        if not row["coa_mapped"] and _is_blank(row.get("code")):
            return "unmapped account without code"
        return None

    acc_rows, acc_skipped, _ = _clean_rows(
        accounts, required=("coa_mapped",), row_rule=_account_rule
    )
    tx_rows, tx_skipped, _ = _clean_rows(
        transactions,
        required=("invoice_no", "vendor_id", "amount"),
        numeric=("amount",),
    )
    je_rows, je_skipped, _ = _clean_rows(
        journal_entries, required=("amount",), numeric=("amount",)
    )

    # Check 1 - GL completeness (unmapped accounts)
    total_accounts = len(acc_rows)
    unmapped = [a for a in acc_rows if not a["coa_mapped"]]
    completeness_pct = (
        round(_safe_div(total_accounts - len(unmapped), total_accounts) * 100, 2)
        if total_accounts
        else 100.0
    )

    # Check 2 - Duplicate transactions
    seen: dict[tuple, list] = {}
    for tx in tx_rows:
        key = (tx["invoice_no"], tx["vendor_id"], tx["amount"])
        seen.setdefault(key, []).append(tx)
    duplicates = {str(k): v for k, v in seen.items() if len(v) > 1}
    duplicate_count = sum(len(v) - 1 for v in duplicates.values())
    duplicate_rate = round(_safe_div(duplicate_count, len(tx_rows)) * 100, 2)

    # Check 3 - Variance outliers (> 3 sigma from mean)
    outliers: list[dict] = []
    if len(je_rows) >= 4:
        amounts = [je["amount"] for je in je_rows]
        mean = statistics.mean(amounts)
        stdev = statistics.stdev(amounts)
        outliers = [
            je
            for je in je_rows
            if stdev > 0 and abs(je["amount"] - mean) > 3 * stdev
        ]
    outlier_rate = round(_safe_div(len(outliers), len(je_rows)) * 100, 2)
    # id is required only for outlier rows (outlier_ids listing).
    outlier_ids_missing = sum(1 for je in outliers if _is_blank(je.get("id")))

    completeness_score = completeness_pct * 0.40
    duplicate_score = max(0.0, 100.0 - duplicate_rate) * 0.35
    outlier_score = max(0.0, 100.0 - outlier_rate * 10) * 0.25
    overall = round(min(100.0, completeness_score + duplicate_score + outlier_score), 2)

    return DataQualityReport(
        audit_period=audit_period,
        gl_completeness={
            "total_accounts": total_accounts,
            "unmapped_accounts": len(unmapped),
            "completeness_pct": completeness_pct,
            "unmapped_codes": [a.get("code") for a in unmapped],
        },
        duplicate_transactions={
            "total_transactions": len(tx_rows),
            "duplicate_count": duplicate_count,
            "duplicate_rate_pct": duplicate_rate,
            "duplicate_groups": len(duplicates),
        },
        variance_outliers={
            "total_journal_entries": len(je_rows),
            "outlier_count": len(outliers),
            "outlier_rate_pct": outlier_rate,
            "outlier_ids": [je.get("id") for je in outliers],
        },
        overall_quality_score=overall,
        pass_threshold=overall >= quality_threshold,
        rows_skipped={
            "accounts": acc_skipped,
            "transactions": tx_skipped,
            "journal_entries": je_skipped + outlier_ids_missing,
        },
        inputs_defaulted=defaulted,
        quality_threshold_used=quality_threshold,
    )


def fetch_data_quality_evidence(
    accounts: list[dict],
    transactions: list[dict],
    journal_entries: list[dict],
    audit_period: str | None = None,
    quality_threshold: float = 75.0,
) -> TechniqueEvidence:
    r = _reg("T12")
    try:
        missing = _blank_names(
            (
                ("accounts", accounts),
                ("transactions", transactions),
                ("journal_entries", journal_entries),
            )
        )
        if missing:
            return _no_data_missing("T12", missing)
        for name, value in (
            ("accounts", accounts),
            ("transactions", transactions),
            ("journal_entries", journal_entries),
        ):
            if not isinstance(value, (list, tuple)):
                return _no_data_invalid("T12", f"{name} must be a list of rows")
        report = run_data_quality_audit(
            accounts, transactions, journal_entries, audit_period, quality_threshold
        )
        emptied = [
            name
            for name, total in (
                ("accounts", report.gl_completeness["total_accounts"]),
                ("transactions", report.duplicate_transactions["total_transactions"]),
                ("journal_entries", report.variance_outliers["total_journal_entries"]),
            )
            if total == 0
        ]
        if emptied:
            return _no_data_invalid(
                "T12",
                ", ".join(emptied)
                + f": all rows dropped (rows_skipped={report.rows_skipped})",
            )
        skipped_total = sum(report.rows_skipped.values())
        return _base(
            "T12",
            status="ok",
            metrics=[
                EvidenceMetric(
                    name="overall_quality_score",
                    value=report.overall_quality_score,
                    unit="/100",
                    interpretation="PASS" if report.pass_threshold else "FAIL",
                ),
                EvidenceMetric(
                    name="gl_completeness_pct",
                    value=report.gl_completeness["completeness_pct"],
                    unit="%",
                ),
                EvidenceMetric(
                    name="duplicate_rate_pct",
                    value=report.duplicate_transactions["duplicate_rate_pct"],
                    unit="%",
                ),
                EvidenceMetric(
                    name="outlier_count",
                    value=report.variance_outliers["outlier_count"],
                ),
                EvidenceMetric(
                    name="quality_threshold_used",
                    value=report.quality_threshold_used,
                    interpretation=(
                        "Unchanged internal default (75.0). Parity note: the Odoo "
                        "glue's completeness_floor_pct=75.0 is a prototype value "
                        "(docs/mapping/policy_seed.csv), not an approved policy."
                    ),
                ),
                *(
                    [EvidenceMetric(name="rows_skipped", value=skipped_total)]
                    if skipped_total
                    else []
                ),
                *(
                    [EvidenceMetric(name="inputs_defaulted", value=report.inputs_defaulted)]
                    if report.inputs_defaulted
                    else []
                ),
            ],
            raw_summary=report.model_dump(mode="json"),
            note=(
                "T12 data quality gate. Score >= 75 required before downstream SCM "
                "techniques are considered evidentially reliable."
            ),
            endpoint=f"{r['mount']}/data-quality/audit",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T12", exc)


# ---------------------------------------------------------------------------
# T13 - Balanced Scorecard
# ---------------------------------------------------------------------------


def fetch_bsc_evidence(
    financial: dict[str, float],
    customer: dict[str, float],
    internal_process: dict[str, float],
    learning_growth: dict[str, float],
) -> TechniqueEvidence:
    r = _reg("T13")
    try:
        perspectives = {
            "financial": financial,
            "customer": customer,
            "internal_process": internal_process,
            "learning_growth": learning_growth,
        }
        missing = _blank_names(tuple(perspectives.items()))
        if missing:
            return _no_data_missing("T13", missing)
        for name, value in perspectives.items():
            if not isinstance(value, dict):
                return _no_data_invalid("T13", f"{name} must be a mapping of KPI scores")
        perspective_scores: dict[str, float] = {}
        skipped_total = 0
        for name, kpis in perspectives.items():
            valid_entries: dict[str, float] = {}
            for kpi, score in kpis.items():
                if _is_blank(kpi) or not _is_number(score):
                    skipped_total += 1
                    continue
                valid_entries[kpi] = score
            if valid_entries:
                perspective_scores[name] = round(
                    _safe_div(
                        sum(min(v, 100) for v in valid_entries.values()),
                        len(valid_entries),
                    ),
                    2,
                )
        if not perspective_scores:
            return _no_data_invalid(
                "T13", f"all KPI entries dropped (rows_skipped={skipped_total})"
            )
        overall = round(
            _safe_div(sum(perspective_scores.values()), len(perspective_scores)), 2
        )

        return _base(
            "T13",
            status="ok",
            metrics=[
                EvidenceMetric(name="overall_bsc_score", value=overall, unit="/100"),
                *[
                    EvidenceMetric(name=f"{p}_score", value=s, unit="/100")
                    for p, s in perspective_scores.items()
                ],
                *([m] if (m := _skipped_metric(skipped_total)) else []),
            ],
            raw_summary={"perspective_scores": perspective_scores},
            note="Four-perspective BSC computed; overall score derived from normalised KPIs.",
            endpoint=f"{r['mount']}/bsc/scorecard",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T13", exc)


# ---------------------------------------------------------------------------
# T20 - Environmental Accounting
# ---------------------------------------------------------------------------


def fetch_environmental_evidence(
    period: str,
    waste_disposal_cost: float | None = None,
    emission_treatment_cost: float | None = None,
    compliance_cost: float | None = None,
    remediation_cost: float | None = None,
    prevention_cost: float | None = None,
    carbon_tonnes: float | None = None,
    carbon_price_per_tonne: float | None = None,
    revenue: float | None = None,
    waste_tonnes: float | None = None,
) -> TechniqueEvidence:
    """Mirrors POST /api/v1/cost-management/environmental/analyze.

    Optional inputs use None sentinels so that omission (defaulting to 0.0)
    can be reported through ``inputs_defaulted``; an explicitly provided 0
    remains a value and is never reported as defaulted.
    """
    r = _reg("T20")
    try:
        missing = _blank_names((("period", period),))
        if missing:
            return _no_data_missing("T20", missing)
        if not isinstance(period, str):
            return _no_data_invalid("T20", "period must be a string")
        optional = {
            "waste_disposal_cost": waste_disposal_cost,
            "emission_treatment_cost": emission_treatment_cost,
            "compliance_cost": compliance_cost,
            "remediation_cost": remediation_cost,
            "prevention_cost": prevention_cost,
            "carbon_tonnes": carbon_tonnes,
            "carbon_price_per_tonne": carbon_price_per_tonne,
            "revenue": revenue,
            "waste_tonnes": waste_tonnes,
        }
        defaulted = [name for name, value in optional.items() if value is None]
        resolved = {
            name: (0.0 if value is None else value) for name, value in optional.items()
        }
        for name, value in resolved.items():
            if not _is_number(value):
                return _no_data_invalid("T20", f"{name} must be numeric")
        carbon_cost = resolved["carbon_tonnes"] * resolved["carbon_price_per_tonne"]
        total_direct = (
            resolved["waste_disposal_cost"]
            + resolved["emission_treatment_cost"]
            + resolved["compliance_cost"]
            + resolved["remediation_cost"]
        )
        total_environmental = total_direct + carbon_cost
        env_ratio = _safe_div(total_environmental, resolved["revenue"]) * 100
        waste_intensity = _safe_div(resolved["waste_tonnes"], resolved["revenue"]) * 1_000_000
        carbon_intensity = _safe_div(resolved["carbon_tonnes"], resolved["revenue"]) * 1_000_000
        risk_band = (
            "LOW_RISK"
            if env_ratio < 2
            else "MODERATE_RISK"
            if env_ratio < 5
            else "HIGH_RISK"
        )

        return _base(
            "T20",
            status="ok",
            metrics=[
                EvidenceMetric(
                    name="total_environmental_cost", value=round(total_environmental, 4)
                ),
                EvidenceMetric(name="carbon_cost", value=round(carbon_cost, 4)),
                EvidenceMetric(name="prevention_cost", value=round(resolved["prevention_cost"], 4)),
                EvidenceMetric(
                    name="environmental_cost_to_revenue_pct",
                    value=round(env_ratio, 2),
                    unit="%",
                ),
                EvidenceMetric(
                    name="carbon_intensity", value=round(carbon_intensity, 4)
                ),
                EvidenceMetric(name="waste_intensity", value=round(waste_intensity, 4)),
                EvidenceMetric(name="risk_band", value=risk_band),
                *([m] if (m := _defaulted_metric(defaulted)) else []),
            ],
            raw_summary={
                "period": period,
                "carbon_tonnes": resolved["carbon_tonnes"],
                "carbon_price_per_tonne": resolved["carbon_price_per_tonne"],
                "revenue": resolved["revenue"],
            },
            note="Environmental costs aggregated and expressed as a share of revenue; risk band assigned.",
            endpoint=f"{r['mount']}/environmental/analyze",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("T20", exc)


# ---------------------------------------------------------------------------
# Appendix adapters - NOT part of the frozen T01-T29 taxonomy
# ---------------------------------------------------------------------------
# These are valid implementations retained for the thesis appendix. They are
# registered under "techniques_not_in_thesis" and excluded from
# collect_all_evidence().


def fetch_tdabc_evidence(
    practical_capacity_hours: float,
    total_resource_cost: float,
    time_equations: list[dict],
) -> TechniqueEvidence:
    """time_equations: list of {"product", "minutes_per_unit", "units"}."""
    _reg_nt("NT01")
    try:
        capacity_minutes = practical_capacity_hours * 60
        capacity_cost_rate = _safe_div(total_resource_cost, capacity_minutes)
        product_costs = [
            {
                "product": eq["product"],
                "cost_per_unit": round(capacity_cost_rate * eq["minutes_per_unit"], 4),
                "total_cost": round(
                    capacity_cost_rate * eq["minutes_per_unit"] * eq["units"], 2
                ),
            }
            for eq in time_equations
        ]
        used_minutes = sum(
            eq["minutes_per_unit"] * eq["units"] for eq in time_equations
        )
        idle_capacity_pct = max(
            0.0, 100.0 - _safe_div(used_minutes, capacity_minutes) * 100
        )
        return _base_nt(
            "NT01",
            metrics=[
                EvidenceMetric(
                    name="capacity_cost_rate",
                    value=round(capacity_cost_rate, 6),
                    unit="cost/min",
                ),
                EvidenceMetric(
                    name="idle_capacity_pct",
                    value=round(idle_capacity_pct, 2),
                    unit="%",
                ),
                EvidenceMetric(name="products_costed", value=len(product_costs)),
            ],
            raw_summary={"product_costs": product_costs},
            note="TDABC capacity cost rate derived; idle capacity quantified.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT01", exc)


def fetch_rca_evidence(
    fixed_resource_cost: float,
    variable_resource_cost: float,
    actual_output: float,
    theoretical_capacity: float,
) -> TechniqueEvidence:
    _reg_nt("NT02")
    try:
        total_cost = fixed_resource_cost + variable_resource_cost
        unit_cost = _safe_div(total_cost, actual_output)
        capacity_utilisation = _safe_div(actual_output, theoretical_capacity) * 100
        unused_capacity_cost = (
            fixed_resource_cost * (1 - _safe_div(actual_output, theoretical_capacity))
            if theoretical_capacity
            else 0.0
        )
        return _base_nt(
            "NT02",
            metrics=[
                EvidenceMetric(name="total_resource_cost", value=round(total_cost, 2)),
                EvidenceMetric(name="unit_cost", value=round(unit_cost, 4)),
                EvidenceMetric(
                    name="capacity_utilisation_pct",
                    value=round(capacity_utilisation, 2),
                    unit="%",
                ),
                EvidenceMetric(
                    name="unused_capacity_cost", value=round(unused_capacity_cost, 2)
                ),
            ],
            note="RCA separates fixed/variable resource consumption; unused capacity made visible.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT02", exc)


def fetch_kaizen_evidence(
    baseline_cost: float,
    reduction_target_pct: float,
    periods: int,
) -> TechniqueEvidence:
    _reg_nt("NT03")
    try:
        periods = int(periods)
        if periods <= 0:
            return _no_data_nt("NT03", ["periods > 0"])
        period_rate = reduction_target_pct / 100 / periods
        path = []
        cost = baseline_cost
        for p in range(1, periods + 1):
            cost = cost * (1 - period_rate)
            path.append({"period": p, "cost": round(cost, 4)})
        return _base_nt(
            "NT03",
            metrics=[
                EvidenceMetric(name="baseline_cost", value=round(baseline_cost, 2)),
                EvidenceMetric(
                    name="target_reduction_pct", value=reduction_target_pct, unit="%"
                ),
                EvidenceMetric(
                    name="total_reduction_achieved",
                    value=round(baseline_cost - cost, 2),
                ),
                EvidenceMetric(name="final_cost", value=round(cost, 2)),
            ],
            raw_summary={"reduction_path": path},
            note="Kaizen reduction path computed across periods.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT03", exc)


def fetch_lifecycle_evidence(
    cash_flows: list[float], discount_rate: float
) -> TechniqueEvidence:
    """cash_flows indexed by period; period 0 is usually the development cost."""
    _reg_nt("NT04")
    try:
        npv = sum(cf / (1 + discount_rate) ** i for i, cf in enumerate(cash_flows))
        return _base_nt(
            "NT04",
            metrics=[
                EvidenceMetric(name="npv", value=round(npv, 2)),
                EvidenceMetric(
                    name="total_undiscounted_cost", value=round(sum(cash_flows), 2)
                ),
                EvidenceMetric(
                    name="discount_rate", value=discount_rate, unit="decimal"
                ),
                EvidenceMetric(name="periods", value=len(cash_flows)),
            ],
            note="Full lifecycle NPV computed across development, production, and disposal.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT04", exc)


def fetch_benchmarking_evidence(
    company_kpis: dict[str, float],
    benchmark_kpis: dict[str, float],
) -> TechniqueEvidence:
    _reg_nt("NT05")
    try:
        gaps = {
            k: round(company_kpis.get(k, 0) - benchmark_kpis.get(k, 0), 4)
            for k in benchmark_kpis
        }
        positive = {k: v for k, v in gaps.items() if v > 0}
        negative = {k: v for k, v in gaps.items() if v < 0}
        return _base_nt(
            "NT05",
            metrics=[
                EvidenceMetric(name="kpis_benchmarked", value=len(benchmark_kpis)),
                EvidenceMetric(
                    name="positive_gaps_count",
                    value=len(positive),
                    interpretation="Company exceeds benchmark",
                ),
                EvidenceMetric(
                    name="negative_gaps_count",
                    value=len(negative),
                    interpretation="Company below benchmark",
                ),
            ],
            raw_summary={"gaps": gaps},
            note="KPI gap analysis against external benchmark completed.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT05", exc)


def fetch_throughput_evidence(
    products: list[dict], constraint_minutes: float
) -> TechniqueEvidence:
    """products: list of {"name", "price", "tvc", "minutes_per_unit"}."""
    _reg_nt("NT06")
    try:
        ranked = sorted(
            [
                {
                    "name": p["name"],
                    "throughput": p["price"] - p["tvc"],
                    "throughput_per_min": _safe_div(
                        p["price"] - p["tvc"], p.get("minutes_per_unit", 0)
                    ),
                }
                for p in products
            ],
            key=lambda x: x["throughput_per_min"],
            reverse=True,
        )
        return _base_nt(
            "NT06",
            metrics=[
                EvidenceMetric(name="products_ranked", value=len(ranked)),
                EvidenceMetric(
                    name="top_product", value=ranked[0]["name"] if ranked else "N/A"
                ),
                EvidenceMetric(
                    name="top_throughput_per_min",
                    value=round(ranked[0]["throughput_per_min"], 4) if ranked else 0.0,
                ),
            ],
            raw_summary={"ranking": ranked, "constraint_minutes": constraint_minutes},
            note="Products ranked by throughput per constraint minute (TOC).",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT06", exc)


def fetch_variance_evidence(
    standard_cost: float,
    actual_cost: float,
    standard_hours: float,
    actual_hours: float,
    standard_rate: float,
    actual_rate: float,
) -> TechniqueEvidence:
    _reg_nt("NT07")
    try:
        price_variance = (standard_rate - actual_rate) * actual_hours
        efficiency_variance = (standard_hours - actual_hours) * standard_rate
        total_variance = standard_cost - actual_cost
        return _base_nt(
            "NT07",
            metrics=[
                EvidenceMetric(
                    name="total_variance",
                    value=round(total_variance, 2),
                    interpretation="Favourable" if total_variance > 0 else "Adverse",
                ),
                EvidenceMetric(name="price_variance", value=round(price_variance, 2)),
                EvidenceMetric(
                    name="efficiency_variance", value=round(efficiency_variance, 2)
                ),
            ],
            note="Variance decomposed into price and efficiency components.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT07", exc)


def fetch_five_forces_evidence(scores: dict[str, float]) -> TechniqueEvidence:
    """scores: rivalry / new_entrants / substitutes / buyer_power / supplier_power, 0-100."""
    _reg_nt("NT08")
    try:
        avg = round(_safe_div(sum(scores.values()), len(scores)), 2)
        dominant = max(scores, key=scores.get) if scores else "N/A"
        return _base_nt(
            "NT08",
            metrics=[
                EvidenceMetric(
                    name="average_competitive_pressure", value=avg, unit="/100"
                ),
                EvidenceMetric(name="dominant_force", value=dominant),
                *[
                    EvidenceMetric(name=k, value=v, unit="/100")
                    for k, v in scores.items()
                ],
            ],
            note="Five Forces: industry attractiveness quantified; dominant pressure identified.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT08", exc)


def fetch_pestel_evidence(factor_scores: dict[str, float]) -> TechniqueEvidence:
    _reg_nt("NT09")
    try:
        avg = round(_safe_div(sum(factor_scores.values()), len(factor_scores)), 2)
        risks = {k: v for k, v in factor_scores.items() if v < 40}
        return _base_nt(
            "NT09",
            metrics=[
                EvidenceMetric(
                    name="overall_environment_score", value=avg, unit="/100"
                ),
                EvidenceMetric(name="high_risk_factors", value=list(risks.keys())),
            ],
            raw_summary={"factor_scores": factor_scores},
            note="PESTEL macro-environment scored; high-risk factors flagged.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT09", exc)


def fetch_bcg_evidence(business_units: list[dict]) -> TechniqueEvidence:
    """business_units: list of {"name", "market_share", "market_growth", "revenue"}."""
    _reg_nt("NT10")
    try:
        classifications: dict[str, list] = {
            "Star": [],
            "Cash Cow": [],
            "Question Mark": [],
            "Dog": [],
        }
        for bu in business_units:
            high_share = bu["market_share"] > 1.0
            high_growth = bu["market_growth"] > 10.0
            if high_share and high_growth:
                classifications["Star"].append(bu["name"])
            elif high_share and not high_growth:
                classifications["Cash Cow"].append(bu["name"])
            elif not high_share and high_growth:
                classifications["Question Mark"].append(bu["name"])
            else:
                classifications["Dog"].append(bu["name"])
        return _base_nt(
            "NT10",
            metrics=[
                EvidenceMetric(name="total_units", value=len(business_units)),
                *[EvidenceMetric(name=k, value=v) for k, v in classifications.items()],
            ],
            note="BCG matrix: SBUs classified into Stars, Cash Cows, Question Marks, Dogs.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT10", exc)


def fetch_var_evidence(
    returns: list[float], confidence_level: float = 0.95
) -> TechniqueEvidence:
    _reg_nt("NT11")
    try:
        if not returns:
            return _no_data_nt("NT11", ["returns (non-empty)"])
        sorted_returns = sorted(returns)
        idx = max(
            0,
            min(
                len(sorted_returns) - 1,
                int((1 - confidence_level) * len(sorted_returns)),
            ),
        )
        var = abs(sorted_returns[idx])
        expected_shortfall = abs(_safe_div(sum(sorted_returns[:idx]), idx))
        return _base_nt(
            "NT11",
            metrics=[
                EvidenceMetric(
                    name="value_at_risk",
                    value=round(var, 4),
                    unit=f"{int(confidence_level * 100)}% VaR",
                ),
                EvidenceMetric(
                    name="expected_shortfall", value=round(expected_shortfall, 4)
                ),
                EvidenceMetric(name="observations", value=len(returns)),
            ],
            note=f"Historical VaR at {int(confidence_level * 100)}% confidence; CVaR (ES) also computed.",
        )
    except Exception as exc:  # noqa: BLE001
        return _error_nt("NT11", exc)


def _base_nt(
    nid: str,
    *,
    metrics: list[EvidenceMetric],
    note: str,
    raw_summary: dict | None = None,
) -> TechniqueEvidence:
    r = _reg_nt(nid)
    return TechniqueEvidence(
        technique_id=nid,
        technique_name=r["name"],
        layer="erp",
        organ=r["organ"],
        endpoint_called=_endpoint_for(r),
        status="ok",
        metrics=metrics,
        raw_summary=raw_summary or {},
        thesis_note=note,
    )


def _no_data_nt(nid: str, missing: list[str]) -> TechniqueEvidence:
    r = _reg_nt(nid)
    return TechniqueEvidence(
        technique_id=nid,
        technique_name=r["name"],
        layer="erp",
        organ=r["organ"],
        status="no_data",
        thesis_note=f"Missing required inputs: {', '.join(sorted(missing))}",
    )


def _error_nt(nid: str, exc: Exception) -> TechniqueEvidence:
    r = _reg_nt(nid)
    return TechniqueEvidence(
        technique_id=nid,
        technique_name=r["name"],
        layer="erp",
        organ=r["organ"],
        status="error",
        error_detail=f"{type(exc).__name__}: {exc}",
    )


# ---------------------------------------------------------------------------
# Adapter binding table (frozen IDs only)
# ---------------------------------------------------------------------------
# Each entry is (adapter function, required input keys, optional defaults).
# T04 and T06 deliberately carry two adapters: one frozen ID, N evidence
# sources. collect_all_evidence() does not assume 1:1.

ERP_ADAPTERS: dict[str, list[tuple[Any, tuple[str, ...], dict[str, Any]]]] = {
    "T01": [
        (
            fetch_abc_evidence,
            ("abc_activity_data", "abc_cost_pool_total", "abc_cost_driver_quantity"),
            {},
        ),
    ],
    "T02": [
        (fetch_value_chain_evidence, ("vca_primary", "vca_support"), {}),
    ],
    "T03": [
        (
            fetch_target_costing_evidence,
            ("target_market_price", "target_profit_margin", "target_current_cost"),
            {},
        ),
    ],
    "T04": [
        (fetch_cost_driver_evidence, ("cost_drivers",), {}),
    ],
    "T05": [
        (
            fetch_monte_carlo_evidence,
            ("mc_iterations", "mc_mean_cost", "mc_std_dev"),
            {},
        ),
    ],
    "T06": [
        (fetch_eva_evidence, ("eva_nopat", "eva_invested_capital", "eva_wacc"), {}),
        (
            fetch_dcf_evidence,
            ("dcf_cash_flows", "dcf_discount_rate", "dcf_terminal_growth"),
            {},
        ),
    ],
    "T07": [
        (fetch_vrio_evidence, ("vrio_resource_scores",), {}),
    ],
    "T08": [
        (
            fetch_continuous_audit_evidence,
            ("audit_organization", "audit_areas"),
            {"audit_scope": "FULL"},
        ),
    ],
    "T12": [
        (
            fetch_data_quality_evidence,
            ("dq_accounts", "dq_transactions", "dq_journal_entries"),
            {"audit_period": "current"},
        ),
    ],
    "T13": [
        (
            fetch_bsc_evidence,
            ("bsc_financial", "bsc_customer", "bsc_internal", "bsc_learning"),
            {},
        ),
    ],
    "T20": [
        (
            fetch_environmental_evidence,
            ("env_period",),
            {
                "waste_disposal_cost": 0.0,
                "emission_treatment_cost": 0.0,
                "compliance_cost": 0.0,
                "remediation_cost": 0.0,
                "prevention_cost": 0.0,
                "carbon_tonnes": 0.0,
                "carbon_price_per_tonne": 0.0,
                "revenue": 0.0,
                "waste_tonnes": 0.0,
            },
        ),
    ],
}


def _to_source(ev: TechniqueEvidence, adapter: str) -> EvidenceSource:
    return EvidenceSource(
        adapter=adapter,
        status=ev.status,
        metrics=ev.metrics,
        detail=ev.error_detail,
        endpoint=ev.endpoint_called,
    )


def _compose(tid: str, sources: list[EvidenceSource]) -> TechniqueEvidence:
    """Merge N adapter sources into one technique record (status is worst-case)."""
    r = _reg(tid)
    merged: list[EvidenceMetric] = []
    seen: set[str] = set()
    for s in sources:
        for m in s.metrics:
            if m.name not in seen:
                seen.add(m.name)
                merged.append(m)

    statuses = [s.status for s in sources]
    if not statuses:
        status = "no_data"
    elif "error" in statuses:
        status = "error"
    elif all(s == "no_data" for s in statuses):
        status = "no_data"
    else:
        status = "ok"

    details = [s.detail for s in sources if s.detail]

    return TechniqueEvidence(
        technique_id=tid,
        technique_name=r["name"],
        layer=r["layer"],
        organ=r["organ"],
        endpoint_called=_endpoint_for(r),
        status=status,
        metrics=merged,
        evidence_sources=sources,
        raw_summary={s.adapter: s.status for s in sources},
        thesis_note=r.get("notes") or r.get("inference_rationale"),
        error_detail="; ".join(details) if status == "error" else None,
    )


# ---------------------------------------------------------------------------
# Aggregate: frozen T01-T29 evidence collection
# ---------------------------------------------------------------------------


def collect_all_evidence(inputs: dict) -> list[TechniqueEvidence]:
    """Collect evidence for every frozen technique, in frozen order.

    Returns exactly one record per frozen ID (29 records). A record may hold
    several ``evidence_sources`` when more than one adapter serves an ID.

    Missing inputs yield ``status='no_data'`` for the affected technique. An
    empty ``inputs`` dict is therefore a valid, non-raising call.

    Adapters outside the frozen taxonomy are never emitted here.
    """
    frozen = _load_registry()
    results: list[TechniqueEvidence] = []

    for tid, r in frozen.items():
        if r["layer"] == "inference":
            results.append(_inference_placeholder(tid))
            continue

        sources: list[EvidenceSource] = []
        for fn, required, optional in ERP_ADAPTERS.get(tid, []):
            missing = [k for k in required if k not in inputs]
            if missing:
                sources.append(
                    EvidenceSource(
                        adapter=fn.__name__,
                        status="no_data",
                        detail=f"missing required inputs: {', '.join(sorted(missing))}",
                        endpoint=_endpoint_for(r),
                    )
                )
                continue

            # Required keys are passed positionally, in spec order; this lets the
            # input-dict key names (abc_cost_pool_total) differ from the adapter
            # parameter names (cost_pool_total). Optional keys are keyword args
            # whose names match the adapter parameters.
            args = [inputs[k] for k in required]
            kwargs = {k: inputs.get(k, default) for k, default in optional.items()}
            try:
                ev = fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - adapters must not raise
                ev = _error(tid, exc)
            sources.append(_to_source(ev, fn.__name__))

        results.append(_compose(tid, sources))

    # T04's second source: the cross-technique meta-analysis, computed over the
    # full collection. This replaces the block that was previously mislabelled
    # as T11 (T11 is frozen as AIS Design, an inference-layer technique).
    meta = fetch_scm_meta_evidence(results)
    for idx, rec in enumerate(results):
        if rec.technique_id == "T04":
            merged = _compose(
                "T04",
                [*rec.evidence_sources, _to_source(meta, "fetch_scm_meta_evidence")],
            )
            # Sufficiency rule: the meta-analysis only aggregates the other
            # techniques' evidence, so its output alone is not ERP evidence for
            # T04. T04 may report ok only when its cost-driver adapter also ran
            # on real inputs; otherwise the record degrades to no_data.
            driver_ok = any(
                s.adapter == "fetch_cost_driver_evidence" and s.status == "ok"
                for s in merged.evidence_sources
            )
            # G13/G10 transparency at the T04 record level: the meta source is
            # always flagged as derived, and meta_only_insufficient is True only
            # when the cost-driver source did not run on real inputs.
            merged.metrics.append(
                EvidenceMetric(name="meta_only_insufficient", value=not driver_ok)
            )
            if not driver_ok:
                merged.status = "no_data"
                merged.error_detail = None
                merged.thesis_note = (
                    (merged.thesis_note + " " if merged.thesis_note else "")
                    + "Meta-analysis alone is insufficient ERP evidence: the "
                    "cost-driver source did not run on real inputs."
                )
            results[idx] = merged
            break

    return results


def collect_non_thesis_evidence(inputs: dict) -> list[TechniqueEvidence]:
    """Appendix-only collection. Never merged into ``collect_all_evidence()``.

    Each adapter is bound to its own ``NT`` id; nothing here claims a frozen ID.
    """
    specs: list[tuple[str, Any, tuple[str, ...]]] = [
        (
            "NT01",
            fetch_tdabc_evidence,
            ("tdabc_capacity_hours", "tdabc_resource_cost", "tdabc_time_equations"),
        ),
        (
            "NT02",
            fetch_rca_evidence,
            (
                "rca_fixed_cost",
                "rca_variable_cost",
                "rca_actual_output",
                "rca_theoretical_capacity",
            ),
        ),
        (
            "NT03",
            fetch_kaizen_evidence,
            ("kaizen_baseline_cost", "kaizen_reduction_pct", "kaizen_periods"),
        ),
        (
            "NT04",
            fetch_lifecycle_evidence,
            ("lifecycle_cash_flows", "lifecycle_discount_rate"),
        ),
        (
            "NT05",
            fetch_benchmarking_evidence,
            ("benchmark_company_kpis", "benchmark_kpis"),
        ),
        (
            "NT06",
            fetch_throughput_evidence,
            ("throughput_products", "throughput_constraint_minutes"),
        ),
        (
            "NT07",
            fetch_variance_evidence,
            (
                "variance_std_cost",
                "variance_act_cost",
                "variance_std_hrs",
                "variance_act_hrs",
                "variance_std_rate",
                "variance_act_rate",
            ),
        ),
        ("NT08", fetch_five_forces_evidence, ("five_forces_scores",)),
        ("NT09", fetch_pestel_evidence, ("pestel_factor_scores",)),
        ("NT10", fetch_bcg_evidence, ("bcg_business_units",)),
        ("NT11", fetch_var_evidence, ("var_returns",)),
    ]

    out: list[TechniqueEvidence] = []
    for nid, fn, required in specs:
        missing = [k for k in required if k not in inputs]
        if missing:
            out.append(_no_data_nt(nid, missing))
            continue
        try:
            out.append(fn(**{k: inputs[k] for k in required}))
        except Exception as exc:  # noqa: BLE001
            out.append(_error_nt(nid, exc))
    return out
