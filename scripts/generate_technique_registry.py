"""
generate_technique_registry.py
==============================

Builds ``app/organs/scm_diagnosis_organ/technique_registry.json`` from the
FROZEN thesis technique list.

The frozen file is the sole authority for:

  * the set of technique IDs (T01-T29)
  * each technique's name (``name_en``)
  * each technique's category, references, Arabic name, and note

Nothing in this script types a technique name by hand. The only hand-written
data is the *implementation* metadata (which organ or adapter implements a
technique), which is not part of the frozen taxonomy.

Every generated entry carries ``generated_from`` so that a hand-edited
registry is detectable:

    "generated_from": "<frozen path>#sha256=<digest>"

Usage
-----
    python scripts/generate_technique_registry.py
    python scripts/generate_technique_registry.py --frozen <path> --out <path>

The default frozen path can be overridden with the ``SCM_FROZEN_TECHNIQUE_LIST``
environment variable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENDORED_FROZEN = (
    PROJECT_ROOT
    / "app"
    / "organs"
    / "scm_diagnosis_organ"
    / "frozen"
    / "technique_list_T01_T29_frozen_v1.0.json"
)

DEFAULT_FROZEN = Path(
    os.environ.get(
        "SCM_FROZEN_TECHNIQUE_LIST",
        str(VENDORED_FROZEN),
    )
)
DEFAULT_OUT = (
    PROJECT_ROOT / "app" / "organs" / "scm_diagnosis_organ" / "technique_registry.json"
)

# Expected digest of frozen v1.0. Refuses to build against anything else unless
# --force is passed, because a changed taxonomy is a thesis-level event.
EXPECTED_FROZEN_SHA256 = (
    "a49e6c80737fe876616c10a3678424cb40d0a1bb1bd5b951184ac14ab1f4fd14"
)

# ---------------------------------------------------------------------------
# Layer boundary (frozen to the thesis argument, not to what is convenient)
# ---------------------------------------------------------------------------
# T09/T10/T11 and T14-T19, T21-T29 are inference-layer techniques: they require
# semantic reasoning, qualitative judgement, or external AI/sustainability data
# that an ERP cannot compute from its own transactions.
INFERENCE_IDS = frozenset(
    [
        "T09",
        "T10",
        "T11",
        "T14",
        "T15",
        "T16",
        "T17",
        "T18",
        "T19",
        "T21",
        "T22",
        "T23",
        "T24",
        "T25",
        "T26",
        "T27",
        "T28",
        "T29",
    ]
)

# ---------------------------------------------------------------------------
# Implementation metadata (organ / mount / endpoints / adapters)
# ---------------------------------------------------------------------------
# Keys are frozen IDs. Values describe how BIO-ERP evidences that technique.
# A technique may have more than one adapter (T04, T06).
#
# Endpoint-level routing override: a technique record carries one ``organ`` and
# one ``mount`` (schema 2.1, unchanged). When a single technique is evidenced by
# endpoints that live under a DIFFERENT organ/mount than the technique-level
# default (T04's cross-technique meta-analysis lives in scm_diagnosis_organ,
# not cost_management_organ), the endpoint dict may carry optional
# ``organ`` / ``mount`` keys. These are additive, backward-compatible fields:
# consumers that ignore them keep the technique-level behaviour, and the
# schema version is NOT bumped. If a fix ever needs a 2.2 bump or splitting a
# technique into two registry entries, that is a stop-and-ask event.

ERP_IMPLEMENTATIONS: dict[str, dict] = {
    "T01": {
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/abc/calculate-rate",
                "role": "compute_driver_rates",
            },
            {"method": "POST", "path": "/abc/allocate", "role": "allocate_overhead"},
            {"method": "POST", "path": "/abc/full-analysis", "role": "full_abc_report"},
        ],
        "evidence_fn": ["fetch_abc_evidence"],
        "status": "implemented",
        "notes": "Driver-rate engine plus overhead allocation over the cost_management services layer.",
    },
    "T02": {
        "organ": "resource_capability_organ",
        "mount": "/api/v1/resource-capability",
        "endpoints": [
            {
                "method": "POST",
                "path": "/value-chain/analyze",
                "role": "value_chain_report",
            },
        ],
        "evidence_fn": ["fetch_value_chain_evidence"],
        "status": "implemented",
        "notes": "Primary and support activities mapped to cost and value-added, per the organ's value-chain engine.",
    },
    "T03": {
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/target/calculate",
                "role": "target_cost_computation",
            },
            {"method": "POST", "path": "/target/cost-sheet", "role": "cost_sheet"},
            {"method": "POST", "path": "/target/summary", "role": "target_summary"},
        ],
        "evidence_fn": ["fetch_target_costing_evidence"],
        "status": "implemented",
        "notes": "Market-driven allowable cost with cost-gap detection feeding value engineering.",
    },
    "T04": {
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/abc/calculate-rate",
                "role": "driver_rate_analysis",
            },
            {
                "method": "POST",
                "path": "/meta/diagnose",
                "role": "cross_technique_meta_analysis",
                # Endpoint-level override: this endpoint is hosted by
                # scm_diagnosis_organ, not the technique-level cost_management
                # organ. Optional keys, schema stays 2.1.
                "organ": "scm_diagnosis_organ",
                "mount": "/api/v1/scm-diagnosis",
            },
        ],
        "evidence_fn": ["fetch_cost_driver_evidence", "fetch_scm_meta_evidence"],
        "status": "implemented",
        "notes": "Two sources. Per-technique cost-driver classification (structural vs executional) plus the cross-technique meta-analysis aggregator hosted by scm_diagnosis_organ.",
    },
    "T05": {
        "organ": "risk_uncertainty_organ",
        "mount": "/api/v1/risk-uncertainty",
        "endpoints": [
            {
                "method": "POST",
                "path": "/monte-carlo/run",
                "role": "monte_carlo_simulation",
            },
        ],
        "evidence_fn": ["fetch_monte_carlo_evidence"],
        "status": "implemented_partial",
        "notes": "Monte Carlo is adapted. LP and PERT are not yet adapted through the evidence bridge and are marked partial; the frozen technique bundles three OR methods in one ID.",
    },
    "T06": {
        "organ": "financial_value_organ",
        "mount": "/api/v1/financial-value",
        "endpoints": [
            {"method": "POST", "path": "/eva/calculate", "role": "eva_computation"},
            {
                "method": "POST",
                "path": "/economic-profit/calculate",
                "role": "economic_profit",
            },
            {"method": "POST", "path": "/dcf/valuation", "role": "dcf_valuation"},
        ],
        "evidence_fn": ["fetch_eva_evidence", "fetch_dcf_evidence"],
        "status": "implemented",
        "notes": "Two adapters, one ID: EVA (value-based performance) and DCF (intrinsic value) together evidence ERP-enabled financial performance.",
    },
    "T07": {
        "organ": "resource_capability_organ",
        "mount": "/api/v1/resource-capability",
        "endpoints": [
            {"method": "POST", "path": "/vrio/analyze", "role": "vrio_analysis"},
        ],
        "evidence_fn": ["fetch_vrio_evidence"],
        "status": "implemented",
        "notes": "VRIO evaluation identifies resources that yield sustained competitive advantage.",
    },
    "T08": {
        "organ": "strategy_monitoring_organ",
        "mount": "/api/v1/strategy-monitoring",
        "endpoints": [
            {"method": "POST", "path": "/audit/analyze", "role": "strategic_audit"},
        ],
        "evidence_fn": ["fetch_continuous_audit_evidence"],
        "status": "implemented",
        "notes": "Continuous auditing evidenced through the strategy-monitoring audit engine: per-area compliance and effectiveness with findings and recommendations.",
    },
    "T12": {
        "organ": "scm_diagnosis_organ",
        "mount": "/api/v1/scm-diagnosis",
        "endpoints": [
            {
                "method": "POST",
                "path": "/data-quality/audit",
                "role": "accounting_information_quality_audit",
            },
        ],
        "evidence_fn": ["fetch_data_quality_evidence"],
        "status": "implemented",
        "notes": "Prerequisite quality gate. Three checks: GL completeness, duplicate transactions, variance outliers. Downstream SCM conclusions are only reliable when this passes.",
    },
    "T13": {
        "organ": "strategic_performance_organ",
        "mount": "/api/v1/strategic-performance",
        "endpoints": [
            {"method": "POST", "path": "/bsc/scorecard", "role": "bsc_scorecard"},
            {"method": "POST", "path": "/kpi/framework", "role": "kpi_framework"},
            {
                "method": "POST",
                "path": "/dashboard/summary",
                "role": "performance_dashboard",
            },
        ],
        "evidence_fn": ["fetch_bsc_evidence"],
        "status": "implemented",
        "notes": "Four-perspective scorecard with weighted perspective and KPI scoring.",
    },
    "T20": {
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/environmental/analyze",
                "role": "environmental_cost_analysis",
            },
        ],
        "evidence_fn": ["fetch_environmental_evidence"],
        "status": "implemented",
        "notes": "Environmental costing: waste, emission treatment, compliance, remediation, prevention, and carbon cost, expressed as a share of revenue.",
    },
}

# Why each inference-layer technique cannot be computed from ERP transactions.
INFERENCE_RATIONALE: dict[str, str] = {
    "T09": "Requires model-driven strategy inference over cost behaviour rather than a deterministic cost computation.",
    "T10": "Public-sector budgeting and audit judgement depend on policy context and non-ERP records.",
    "T11": "AIS design is an architectural decision about information systems, not a transaction-derived measure.",
    "T14": "Digital-economy integration is a firm-level transformation construct evidenced by external market data.",
    "T15": "ERP+AI integration maturity is assessed through capability and architecture evidence, not ledger data.",
    "T16": "Warehousing optimisation claims require external benchmark and network design inputs.",
    "T17": "AI capability and data culture are organisational maturity judgements, not computable quantities.",
    "T18": "Green transformation strategy is a firm-level strategic posture, not a transactional figure.",
    "T19": "Sustainability accounting aggregates non-financial environmental and social data outside the ERP ledger.",
    "T21": "Disclosure reporting requires narrative framing and assurance evidence beyond ERP output.",
    "T22": "SDG implementation and reporting is policy-driven and mapped to external goal frameworks.",
    "T23": "Eco-innovation assessment depends on technology and R&D evidence not captured transactionally.",
    "T24": "Environmental governance is an oversight and accountability judgement.",
    "T25": "Carbon neutrality accounting requires scope boundaries, offsets, and emission factors maintained outside ERP.",
    "T26": "Supply-chain resilience and agility are probabilistic capability judgements under disruption scenarios.",
    "T27": "A sustainable digital SCM decision framework is a reasoning model, not a computation.",
    "T28": "AI-ESG integrated performance assessment fuses unstructured ESG evidence with model-based scoring.",
    "T29": "Predictive analytics and explainable AI forecasting are inferential model outputs, by definition outside deterministic ERP scope.",
}

# ---------------------------------------------------------------------------
# Non-thesis adapters
# ---------------------------------------------------------------------------
# These are valid, working implementations that were built alongside the organ
# but are NOT part of the frozen T01-T29 taxonomy. They are preserved in the
# registry under "techniques_not_in_thesis" and are deliberately excluded from
# collect_all_evidence(). They belong in a thesis appendix, not the core list.
NON_THESIS: list[dict] = [
    {
        "id": "NT01",
        "name": "Time-Driven Activity-Based Costing (TDABC)",
        "evidence_fn": "fetch_tdabc_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {"method": "POST", "path": "/tdabc/product-cost", "role": "product_cost"}
        ],
    },
    {
        "id": "NT02",
        "name": "Resource Consumption Accounting (RCA)",
        "evidence_fn": "fetch_rca_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/rca/capacity-analysis",
                "role": "capacity_cost_analysis",
            }
        ],
    },
    {
        "id": "NT03",
        "name": "Kaizen Costing",
        "evidence_fn": "fetch_kaizen_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/kaizen/reduction-path",
                "role": "incremental_reduction_plan",
            }
        ],
    },
    {
        "id": "NT04",
        "name": "Life-Cycle Costing",
        "evidence_fn": "fetch_lifecycle_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/lifecycle/npv-analysis",
                "role": "full_lifecycle_npv",
            }
        ],
    },
    {
        "id": "NT05",
        "name": "Benchmarking",
        "evidence_fn": "fetch_benchmarking_evidence",
        "organ": "env_scanning_organ",
        "mount": "/api/v1/env-scanning",
        "endpoints": [
            {
                "method": "POST",
                "path": "/benchmarking/analyze",
                "role": "benchmark_analysis",
            }
        ],
    },
    {
        "id": "NT06",
        "name": "Throughput Accounting",
        "evidence_fn": "fetch_throughput_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/throughput/ranking",
                "role": "product_throughput_ranking",
            }
        ],
    },
    {
        "id": "NT07",
        "name": "Strategic Variance Analysis",
        "evidence_fn": "fetch_variance_evidence",
        "organ": "cost_management_organ",
        "mount": "/api/v1/cost-management",
        "endpoints": [
            {
                "method": "POST",
                "path": "/standard/variances",
                "role": "standard_cost_variances",
            }
        ],
    },
    {
        "id": "NT08",
        "name": "Five Forces Analysis",
        "evidence_fn": "fetch_five_forces_evidence",
        "organ": "business_strategy_organ",
        "mount": "/api/v1/business-strategy",
        "endpoints": [
            {
                "method": "POST",
                "path": "/five-forces/analyze",
                "role": "five_forces_report",
            }
        ],
    },
    {
        "id": "NT09",
        "name": "PESTEL Analysis",
        "evidence_fn": "fetch_pestel_evidence",
        "organ": "env_scanning_organ",
        "mount": "/api/v1/env-scanning",
        "endpoints": [
            {"method": "POST", "path": "/pestel/analyze", "role": "pestel_report"}
        ],
    },
    {
        "id": "NT10",
        "name": "BCG Growth-Share Matrix",
        "evidence_fn": "fetch_bcg_evidence",
        "organ": "strategy_formulation_organ",
        "mount": "/api/v1/strategy-formulation",
        "endpoints": [
            {"method": "POST", "path": "/bcg/analyze", "role": "bcg_portfolio_matrix"}
        ],
    },
    {
        "id": "NT11",
        "name": "Value at Risk (VaR)",
        "evidence_fn": "fetch_var_evidence",
        "organ": "risk_uncertainty_organ",
        "mount": "/api/v1/risk-uncertainty",
        "endpoints": [
            {"method": "POST", "path": "/var/calculate", "role": "value_at_risk"}
        ],
    },
]


# ---------------------------------------------------------------------------
# Grounded Theory metadata (Chapter 3 / methodology)
# ---------------------------------------------------------------------------
# The five categories are Strauss & Corbin's paradigm model as operationalised
# by Mehrabanpour, Hejazi & Ramezanian (2024). They describe the *architecture*
# that responds to the phenomenon, not individual techniques: the 11 erp /
# 18 inference split is a property of the architecture, so a per-technique
# category assignment would be contradictory.
#
# ``components`` below are BIO-ERP architectural components named from the
# thesis mapping. The paper's 69 verbatim component labels were NOT transcribed
# because the DOI could not be resolved from the build environment (see
# ``_meta.gt_note``); only the user-supplied architecture mapping is asserted.
GT_CITATION = (
    "Mehrabanpour, M., Hejazi, R., & Ramezanian, M. (2024). "
    "[Grounded theory model of the components and concepts of accounting and "
    "auditing]. Accounting and Auditing Review, 31(4), 817-849. "
    "https://doi.org/10.22059/ACCTGREV.2024.375432.1008940"
)

GT_NOTE = (
    "The paper reports 69 components and 176 concepts across these 5 "
    "categories. Its verbatim component labels were not transcribed because "
    "the DOI did not resolve from the build environment (Crossref 404, "
    "publisher unreachable). 'components' here therefore lists only the "
    "BIO-ERP architectural components instantiated by the thesis mapping; "
    "substitute paper-verbatim labels once the PDF/component list is supplied."
)

GT_FRAMEWORK: dict[str, dict[str, object]] = {
    "causal_conditions": {
        "components": [
            "Complexity of financial and cost data",
            "Technological evolution (AI / NLP capability shift)",
        ],
        "bio_erp_mapping": (
            "The phenomenon that justifies the Evidence Factory: structured "
            "transactional cost and financial data are too voluminous and "
            "interdependent for unaided analysis, while mature NLP/ML tooling "
            "now makes semantic inference feasible. Together these conditions "
            "motivate a two-layer architecture rather than either an ERP report "
            "or an AI model alone."
        ),
    },
    "contextual_conditions": {
        "components": [
            "BIO-ERP_2 IT infrastructure (Component 7)",
        ],
        "bio_erp_mapping": (
            "BIO-ERP_2 is the organisational and technical context in which the "
            "phenomenon is observed: FastAPI routers, PostgreSQL transactional "
            "schema, SQLAlchemy async sessions, and the 20 strategic organ "
            "mount points. This context supplies the structured inputs and the "
            "deployment surface on which the Evidence Factory runs."
        ),
    },
    "development_strategies": {
        "components": [
            "scm_evidence_bridge ERP-layer evidence factory",
            "Deterministic adapters over organ endpoints (11 ERP-layer techniques)",
        ],
        "bio_erp_mapping": (
            "The action taken in context: the scm_evidence_bridge executes the 11 "
            "ERP-layer techniques as deterministic adapters "
            "(fetch_cost_driver_evidence, fetch_value_chain_evidence, "
            "fetch_target_costing_evidence, fetch_scm_meta_evidence, "
            "fetch_or_monte_carlo_evidence, fetch_eva_evidence + "
            "fetch_dcf_evidence, fetch_vrio_evidence, fetch_continuous_audit_evidence, "
            "fetch_data_quality_evidence, fetch_bsc_evidence, "
            "fetch_environmental_accounting_evidence) and normalise their output "
            "into a common evidence envelope."
        ),
    },
    "intervening_conditions": {
        "components": [
            "Cognitive boundary of deterministic computation",
            "Technological boundary requiring semantic / probabilistic reasoning",
        ],
        "bio_erp_mapping": (
            "The structural conditions that mediate the strategy: techniques "
            "whose meaning depends on unstructured narrative, expert judgement, "
            "or probabilistic modelling cannot be reduced to deterministic SQL. "
            "This boundary forces the remaining 18 techniques into the "
            "SCM_AI_Research inference layer, so the ERP acts as evidence "
            "factory and the research layer performs inference."
        ),
    },
    "outcomes": {
        "components": [
            "collect_all_evidence() evidence JSON",
            "POST /api/v1/scm-diagnosis/meta/diagnose diagnosis output",
        ],
        "bio_erp_mapping": (
            "The consequence of the strategy: collect_all_evidence() emits one "
            "provenance-stamped JSON envelope covering all 29 frozen techniques "
            "(11 erp + 18 inference), which "
            "POST /api/v1/scm-diagnosis/meta/diagnose consumes to produce the "
            "diagnosis, layer attribution, and no_data/error accounting used in "
            "the thesis evaluation."
        ),
    },
}


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build_registry(frozen_path: Path, frozen_raw: bytes) -> dict:
    """Emit the registry purely from the frozen taxonomy + implementation map."""
    frozen = json.loads(frozen_raw.decode("utf-8-sig"))
    techniques = frozen["techniques"]

    digest = sha256_bytes(frozen_raw)
    provenance = f"{frozen_path.name}#sha256={digest}"

    generated: list[dict] = []
    for t in techniques:
        tid = t["code"]
        layer = "inference" if tid in INFERENCE_IDS else "erp"

        if layer == "inference":
            entry = {
                "id": tid,
                "name": t["name_en"],
                "layer": "inference",
                "status": "inference_layer",
                "organ": "SCM_AI_Research",
                "mount": None,
                "endpoints": [],
                "evidence_fn": None,
                "inference_rationale": INFERENCE_RATIONALE[tid],
                "category": t["category"],
                "primary_refs": t["primary_refs"],
                "secondary_refs": t["secondary_refs"],
                "name_ar": t["name_ar"],
                "frozen_note": t["note"],
                "generated_from": provenance,
            }
        else:
            impl = ERP_IMPLEMENTATIONS[tid]
            entry = {
                "id": tid,
                "name": t["name_en"],
                "layer": "erp",
                "status": impl["status"],
                "organ": impl["organ"],
                "mount": impl["mount"],
                "endpoints": impl["endpoints"],
                "evidence_fn": impl["evidence_fn"],
                "category": t["category"],
                "primary_refs": t["primary_refs"],
                "secondary_refs": t["secondary_refs"],
                "name_ar": t["name_ar"],
                "frozen_note": t["note"],
                "notes": impl["notes"],
                "generated_from": provenance,
            }

        generated.append(entry)

    erp_ids = [e["id"] for e in generated if e["layer"] == "erp"]
    inference_ids = [e["id"] for e in generated if e["layer"] == "inference"]

    return {
        "_meta": {
            "schema_version": "2.1",
            "generator": "scripts/generate_technique_registry.py",
            "generated_at": date.today().isoformat(),
            "authority": "frozen thesis technique list — do not hand edit",
            "source_file": frozen_path.name,
            "source_sha256": digest,
            "source_status": frozen.get("_status"),
            "source_instruction": frozen.get("_instruction"),
            "total_techniques": len(generated),
            "layers": {
                "erp": "Deterministic computation inside BIO-ERP (FastAPI + PostgreSQL) from structured transactional data.",
                "inference": "Semantic / NLP / probabilistic reasoning in the SCM_AI_Research layer; ERP is the evidence factory.",
            },
            "erp_layer_count": len(erp_ids),
            "inference_layer_count": len(inference_ids),
            "gt_framework": GT_FRAMEWORK,
            "gt_citation": GT_CITATION,
            "gt_note": GT_NOTE,
        },
        "techniques": generated,
        "techniques_not_in_thesis": [
            {
                **nt,
                "status": "implemented",
                "layer": "erp",
                "note": (
                    "Implemented alongside the organ but NOT part of the frozen T01-T29 "
                    "taxonomy. Excluded from collect_all_evidence(). Retained for the "
                    "thesis appendix."
                ),
                "generated_from": provenance,
            }
            for nt in NON_THESIS
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, default=DEFAULT_FROZEN)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow building against a frozen file whose sha256 differs from v1.0.",
    )
    args = parser.parse_args()

    if not args.frozen.exists():
        print(f"ERROR: frozen technique list not found: {args.frozen}", file=sys.stderr)
        return 2

    if not VENDORED_FROZEN.exists():
        print(f"ERROR: vendored frozen list not found: {VENDORED_FROZEN}", file=sys.stderr)
        return 5
    vendored_digest = sha256_bytes(VENDORED_FROZEN.read_bytes())
    if vendored_digest != EXPECTED_FROZEN_SHA256:
        print(
            "ERROR: vendored frozen list digest does not match EXPECTED_FROZEN_SHA256.\n"
            f"  expected {EXPECTED_FROZEN_SHA256}\n"
            f"  vendored {vendored_digest}",
            file=sys.stderr,
        )
        return 5

    frozen_raw = args.frozen.read_bytes()
    digest = sha256_bytes(frozen_raw)
    if digest != EXPECTED_FROZEN_SHA256 and not args.force:
        print(
            "ERROR: frozen technique list digest does not match frozen v1.0.\n"
            f"  expected {EXPECTED_FROZEN_SHA256}\n"
            f"  actual   {digest}\n"
            "A changed frozen list is a thesis-level event: bump the version and log it, "
            "then pass --force deliberately.",
            file=sys.stderr,
        )
        return 3

    registry = build_registry(args.frozen, frozen_raw)

    frozen_ids = [
        t["code"] for t in json.loads(frozen_raw.decode("utf-8-sig"))["techniques"]
    ]
    emitted_ids = [t["id"] for t in registry["techniques"]]
    if frozen_ids != emitted_ids:
        print(
            f"ERROR: id set/order drift\n  frozen  {frozen_ids}\n  emitted {emitted_ids}",
            file=sys.stderr,
        )
        return 4

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": emit LF deterministically on every OS. The registry is a
    # generated artifact whose bytes the drift gate compares directly.
    args.out.write_text(
        json.dumps(registry, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(f"frozen   : {args.frozen}")
    print(f"sha256   : {digest}")
    print(f"registry : {args.out}")
    print(
        f"techniques: {len(registry['techniques'])} "
        f"(erp={registry['_meta']['erp_layer_count']}, "
        f"inference={registry['_meta']['inference_layer_count']})"
    )
    print(f"not in thesis: {len(registry['techniques_not_in_thesis'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
