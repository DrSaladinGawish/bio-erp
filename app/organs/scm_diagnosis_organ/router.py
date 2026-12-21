"""
scm_diagnosis_organ/router.py
=============================
FastAPI router for the SCM Diagnosis Organ.

Endpoints
---------
GET  /                       — service info
GET  /health                 — health check
GET  /meta/registry          — serve the frozen technique_registry.json (T04)
POST /meta/diagnose          — cross-technique SCM meta-analysis (T04)
POST /data-quality/audit     — Accounting Information Quality audit (T12)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.scm_evidence_bridge import (
    DataQualityReport,
    TechniqueEvidence,
    _blank_names,
    _no_data_missing,
    collect_all_evidence,
    run_data_quality_audit,
)

router = APIRouter()

REGISTRY_PATH = Path(__file__).parent / "technique_registry.json"


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class ServiceInfo(BaseModel):
    service: str
    version: str
    description: str
    techniques_registered: int
    erp_layer_count: int
    inference_layer_count: int


class HealthResponse(BaseModel):
    status: str
    registry_loaded: bool


class DataQualityAuditRequest(BaseModel):
    accounts: list[dict[str, Any]] = Field(
        default_factory=list,
        description="List of account objects with 'id', 'code', 'name', 'coa_mapped' (bool)",
    )
    transactions: list[dict[str, Any]] = Field(
        default_factory=list,
        description="List of transaction objects with 'invoice_no', 'vendor_id', 'amount'",
    )
    journal_entries: list[dict[str, Any]] = Field(
        default_factory=list,
        description="List of journal entries with 'id', 'amount'",
    )
    audit_period: str = Field(default="current", description="Fiscal period label")
    quality_threshold: float = Field(
        default=75.0,
        ge=0.0,
        le=100.0,
        description="Minimum score to pass quality gate (default 75)",
    )


class DiagnoseRequest(BaseModel):
    """
    Inputs for the frozen T01-T29 cross-technique diagnosis (T04).
    All fields are optional — missing fields produce status='no_data' for that technique.
    """

    inputs: dict[str, Any] = Field(
        default_factory=dict,
        description="Key-value map matching the collect_all_evidence() input schema.",
    )


class DiagnoseResponse(BaseModel):
    total_techniques: int
    erp_ok: int
    erp_no_data: int
    erp_error: int
    inference_layer: int
    overall_health: str
    evidence: list[TechniqueEvidence]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/", response_model=ServiceInfo)
def service_info():
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))
    meta = registry.get("_meta", {})
    return ServiceInfo(
        service="scm_diagnosis_organ",
        version="2.0.0",
        description=(
            "Strategic Cost Management Diagnosis Organ. "
            "Hosts the frozen technique registry (T01-T29), the T12 data-quality audit, "
            "and the T04 cross-technique meta-analysis aggregator."
        ),
        techniques_registered=len(registry.get("techniques", [])),
        erp_layer_count=meta.get("erp_layer_count", 0),
        inference_layer_count=meta.get("inference_layer_count", 0),
    )


@router.get("/health", response_model=HealthResponse)
def health_check():
    loaded = REGISTRY_PATH.exists()
    return HealthResponse(status="ok" if loaded else "degraded", registry_loaded=loaded)


@router.get("/meta/registry")
def get_registry():
    """Return the full technique_registry.json as JSON (T04 meta endpoint)."""
    if not REGISTRY_PATH.exists():
        raise HTTPException(status_code=503, detail="Registry file not found.")
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


@router.post("/meta/diagnose", response_model=DiagnoseResponse)
def cross_technique_diagnose(request: DiagnoseRequest):
    """
    T04 — Cross-technique SCM meta-analysis.

    Runs all 29 frozen techniques (11 ERP adapters + 18 inference placeholders)
    and returns a unified evidence collection with a health summary.
    """
    evidence = collect_all_evidence(request.inputs)

    erp_ok = sum(1 for e in evidence if e.layer == "erp" and e.status == "ok")
    erp_no_data = sum(1 for e in evidence if e.layer == "erp" and e.status == "no_data")
    erp_error = sum(1 for e in evidence if e.layer == "erp" and e.status == "error")
    inference = sum(1 for e in evidence if e.layer == "inference")

    if erp_error > 0:
        health = "critical"
    elif erp_ok >= 9:
        health = "healthy"
    elif erp_ok >= 5:
        health = "partial"
    else:
        health = "degraded"

    return DiagnoseResponse(
        total_techniques=len(evidence),
        erp_ok=erp_ok,
        erp_no_data=erp_no_data,
        erp_error=erp_error,
        inference_layer=inference,
        overall_health=health,
        evidence=evidence,
    )


@router.post("/data-quality/audit", response_model=DataQualityReport)
def data_quality_audit(request: DataQualityAuditRequest):
    """
    T12 — Accounting Information Quality audit.

    Three checks:
      1. GL completeness  — unmapped accounts (coa_mapped=False)
      2. Duplicate transactions — same invoice_no + vendor_id + amount
      3. Variance outliers — journal entries > 3σ from period mean

    Returns a DataQualityReport with an overall quality score (0–100).
    Score >= threshold (default 75) = PASS.
    """
    # G9 route-level guard (owner decision R6-1 = A): an empty/blank harvest
    # is a missing input, never a perfect ledger. Reuses the bridge helpers.
    missing = _blank_names(
        (
            ("accounts", request.accounts),
            ("transactions", request.transactions),
            ("journal_entries", request.journal_entries),
        )
    )
    if missing:
        raise HTTPException(
            status_code=422,
            detail=_no_data_missing("T12", missing).thesis_note,
        )
    try:
        return run_data_quality_audit(
            accounts=request.accounts,
            transactions=request.transactions,
            journal_entries=request.journal_entries,
            audit_period=request.audit_period,
            quality_threshold=request.quality_threshold,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Data quality audit failed: {exc}"
        ) from exc
