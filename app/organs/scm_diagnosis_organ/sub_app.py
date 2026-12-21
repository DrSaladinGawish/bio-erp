"""
scm_diagnosis_organ/sub_app.py
==============================
FastAPI sub-application factory for scm_diagnosis_organ.
Mounted at: /api/v1/scm-diagnosis
"""

from fastapi import FastAPI

from app.organs.scm_diagnosis_organ.router import router


def create_scm_diagnosis_app() -> FastAPI:
    app = FastAPI(
        title="SCM Diagnosis Organ",
        description=(
            "Strategic Cost Management Diagnosis Organ. "
            "Serves the frozen technique registry (T01-T29), the T12 data-quality audit endpoint, "
            "and the cross-technique meta-analysis aggregator (T04)."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.include_router(router)
    return app


scm_diagnosis_app = create_scm_diagnosis_app()
