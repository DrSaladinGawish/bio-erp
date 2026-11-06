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
        driver_rate = _safe_div(cost_pool_total, cost_driver_quantity)
        total_allocated = sum(a.get("cost", 0) for a in activity_data)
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
                EvidenceMetric(name="activity_count", value=len(activity_data)),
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
        activities = list(primary_activities) + list(support_activities)
        total_cost = sum(a["cost"] for a in activities)
        total_value = sum(a["value_added"] for a in activities)
        high_leverage = [
            a["name"]
            for a in activities
            if a.get("cost", 0) > 0
            and _safe_div(a.get("value_added", 0), a.get("cost", 0)) > 1.5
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
        structural = [d for d in drivers if d.get("type") == "structural"]
        executional = [d for d in drivers if d.get("type") == "executional"]
        total_driven_cost = sum(d.get("rate", 0) * d.get("volume", 0) for d in drivers)
        return _base(
            "T04",
            status="ok",
            metrics=[
                EvidenceMetric(name="total_cost_drivers", value=len(drivers)),
                EvidenceMetric(name="structural_drivers", value=len(structural)),
                EvidenceMetric(name="executional_drivers", value=len(executional)),
                EvidenceMetric(
                    name="total_driven_cost", value=round(total_driven_cost, 2)
                ),
            ],
            raw_summary={"drivers": drivers},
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
                EvidenceMetric(
                    name="erp_evidence_coverage_pct", value=round(coverage, 2), unit="%"
                ),
            ],
            raw_summary={
                "erp_status": {e.technique_id: e.status for e in erp},
                "inference_ids": [e.technique_id for e in inference],
            },
            note="Cross-technique SCM diagnosis aggregated over the frozen T01-T29 collection.",
            endpoint=f"{r['mount']}/meta/diagnose",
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
    confidence_level: float = 0.95,
) -> TechniqueEvidence:
    """Monte Carlo leg of T05. LP and PERT are not yet adapted (partial)."""
    r = _reg("T05")
    try:
        iterations = int(iterations)
        if iterations <= 0:
            return _no_data("T05", ["mc_iterations > 0"])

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
        if not free_cash_flows:
            return _no_data("T06", ["dcf_cash_flows (non-empty)"])

        pv_fcfs = [
            cf / (1 + discount_rate) ** (i + 1) for i, cf in enumerate(free_cash_flows)
        ]

        spread = discount_rate - terminal_growth
        terminal_value = 0.0
        if spread > 0:
            terminal_value = (
                (free_cash_flows[-1] * (1 + terminal_growth))
                / spread
                / (1 + discount_rate) ** len(free_cash_flows)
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
        sustained = [
            name
            for name, s in resource_scores.items()
            if all(s.get(k) for k in ("valuable", "rare", "inimitable", "organised"))
        ]
        return _base(
            "T07",
            status="ok",
            metrics=[
                EvidenceMetric(name="resources_evaluated", value=len(resource_scores)),
                EvidenceMetric(
                    name="sustainable_advantage_count", value=len(sustained)
                ),
                EvidenceMetric(name="sustainable_advantage_resources", value=sustained),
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
    audit_scope: str = "FULL",
) -> TechniqueEvidence:
    """areas: list of {"area_name", "compliance_score", "effectiveness_score", "findings", "recommendations"}.

    Mirrors POST /api/v1/strategy-monitoring/audit/analyze.
    """
    r = _reg("T08")
    try:
        if not areas:
            return _no_data("T08", ["audit_areas (non-empty)"])

        overall = []
        weak_areas: list[str] = []
        total_findings = 0
        total_recommendations = 0

        for area in areas:
            compliance = float(area.get("compliance_score", 5.0))
            effectiveness = float(area.get("effectiveness_score", 5.0))
            avg_score = (compliance + effectiveness) / 2
            if avg_score < 5:
                weak_areas.append(str(area.get("area_name", "unnamed")))
            total_findings += len(area.get("findings") or [])
            total_recommendations += len(area.get("recommendations") or [])
            overall.append(compliance)

        overall_compliance = _safe_div(sum(overall), len(overall))

        return _base(
            "T08",
            status="ok",
            metrics=[
                EvidenceMetric(name="audit_areas", value=len(areas)),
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
    audit_period: str = "current",
    quality_threshold: float = 75.0,
) -> DataQualityReport:
    """Three-check accounting information quality audit.

    accounts: list of {"id", "code", "name", "coa_mapped"}
    transactions: list of {"invoice_no", "vendor_id", "amount", "date"}
    journal_entries: list of {"id", "amount", "date"}
    """
    # Check 1 - GL completeness (unmapped accounts)
    total_accounts = len(accounts)
    unmapped = [a for a in accounts if not a.get("coa_mapped", True)]
    completeness_pct = (
        round(_safe_div(total_accounts - len(unmapped), total_accounts) * 100, 2)
        if total_accounts
        else 100.0
    )

    # Check 2 - Duplicate transactions
    seen: dict[tuple, list] = {}
    for tx in transactions:
        key = (tx.get("invoice_no", ""), tx.get("vendor_id", ""), tx.get("amount", 0))
        seen.setdefault(key, []).append(tx)
    duplicates = {str(k): v for k, v in seen.items() if len(v) > 1}
    duplicate_count = sum(len(v) - 1 for v in duplicates.values())
    duplicate_rate = round(_safe_div(duplicate_count, len(transactions)) * 100, 2)

    # Check 3 - Variance outliers (> 3 sigma from mean)
    outliers: list[dict] = []
    if len(journal_entries) >= 4:
        amounts = [je["amount"] for je in journal_entries]
        mean = statistics.mean(amounts)
        stdev = statistics.stdev(amounts)
        outliers = [
            je
            for je in journal_entries
            if stdev > 0 and abs(je["amount"] - mean) > 3 * stdev
        ]
    outlier_rate = round(_safe_div(len(outliers), len(journal_entries)) * 100, 2)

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
            "total_transactions": len(transactions),
            "duplicate_count": duplicate_count,
            "duplicate_rate_pct": duplicate_rate,
            "duplicate_groups": len(duplicates),
        },
        variance_outliers={
            "total_journal_entries": len(journal_entries),
            "outlier_count": len(outliers),
            "outlier_rate_pct": outlier_rate,
            "outlier_ids": [je.get("id") for je in outliers],
        },
        overall_quality_score=overall,
        pass_threshold=overall >= quality_threshold,
    )


def fetch_data_quality_evidence(
    accounts: list[dict],
    transactions: list[dict],
    journal_entries: list[dict],
    audit_period: str = "current",
    quality_threshold: float = 75.0,
) -> TechniqueEvidence:
    r = _reg("T12")
    try:
        report = run_data_quality_audit(
            accounts, transactions, journal_entries, audit_period, quality_threshold
        )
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
        perspective_scores: dict[str, float] = {}
        for name, kpis in perspectives.items():
            if kpis:
                perspective_scores[name] = round(
                    _safe_div(sum(min(v, 100) for v in kpis.values()), len(kpis)), 2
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
    waste_disposal_cost: float = 0.0,
    emission_treatment_cost: float = 0.0,
    compliance_cost: float = 0.0,
    remediation_cost: float = 0.0,
    prevention_cost: float = 0.0,
    carbon_tonnes: float = 0.0,
    carbon_price_per_tonne: float = 0.0,
    revenue: float = 0.0,
    waste_tonnes: float = 0.0,
) -> TechniqueEvidence:
    """Mirrors POST /api/v1/cost-management/environmental/analyze."""
    r = _reg("T20")
    try:
        carbon_cost = carbon_tonnes * carbon_price_per_tonne
        total_direct = (
            waste_disposal_cost
            + emission_treatment_cost
            + compliance_cost
            + remediation_cost
        )
        total_environmental = total_direct + carbon_cost
        env_ratio = _safe_div(total_environmental, revenue) * 100
        waste_intensity = _safe_div(waste_tonnes, revenue) * 1_000_000
        carbon_intensity = _safe_div(carbon_tonnes, revenue) * 1_000_000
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
                EvidenceMetric(name="prevention_cost", value=round(prevention_cost, 4)),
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
            ],
            raw_summary={
                "period": period,
                "carbon_tonnes": carbon_tonnes,
                "carbon_price_per_tonne": carbon_price_per_tonne,
                "revenue": revenue,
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
            results[idx] = _compose(
                "T04",
                [*rec.evidence_sources, _to_source(meta, "fetch_scm_meta_evidence")],
            )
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
