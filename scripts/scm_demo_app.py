"""Standalone SCM demo app — Core browser + intake profiler + diagnosis run.

Bound to 127.0.0.1:8765 only. Read-only by construction: no PUT/PATCH/DELETE
and no POST anywhere under ``/core``. Nothing is persisted; uploaded workbooks
live in a temp file deleted in ``finally``.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# Placeholder DB URLs keep the bridge importable without a database (same
# pattern as the intake profiler and its tests).
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)
os.environ.setdefault(
    "DATABASE_URL_READONLY",
    "postgresql+asyncpg://placeholder:placeholder@localhost:5432/placeholder",
)

import uvicorn  # noqa: E402
from fastapi import Body, FastAPI, File, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

from app.organs.scm_diagnosis_organ import core as core_pkg  # noqa: E402
from app.organs.scm_diagnosis_organ.intake import profiler  # noqa: E402
from app.services.scm_evidence_bridge import collect_all_evidence  # noqa: E402

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_SUFFIXES = (".xlsx", ".xlsm")
HOST = "127.0.0.1"
PORT = 8765

app = FastAPI(title="SCM Demo", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/core/summary")
def core_summary() -> dict:
    return core_pkg.core_summary()


@app.get("/core/techniques")
def core_techniques() -> dict:
    return {"techniques": core_pkg.list_techniques()}


@app.get("/core/techniques/{technique_id}")
def core_technique(technique_id: str) -> dict:
    technique = core_pkg.get_technique(technique_id)
    if technique is None:
        raise HTTPException(status_code=404, detail="technique not in Core")
    rules = core_pkg.rules_for(technique_id)
    if isinstance(rules, core_pkg.NoBasis):
        rules_payload: object = {"basis": "none", "en": rules.en, "ar": rules.ar}
    else:
        rules_payload = rules
    return {
        **technique,
        "concepts": core_pkg.concepts_for(technique_id),
        "questions": core_pkg.questions_for(technique_id),
        "key_indicators": core_pkg.key_indicators_for(technique_id),
        "rules": rules_payload,
    }


@app.post("/intake/profile")
async def intake_profile(file: UploadFile = File(...)) -> dict:
    name = (file.filename or "").lower()
    if not name.endswith(ALLOWED_SUFFIXES):
        raise HTTPException(status_code=415, detail="only .xlsx/.xlsm accepted")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="file exceeds 25 MB")
    fd, tmp_path = tempfile.mkstemp(prefix="scm_profile_", suffix=".xlsx")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        return profiler.profile_workbook(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


@app.post("/diagnosis/run")
async def diagnosis_run(payload: dict = Body(default_factory=dict)) -> dict:
    inputs = payload if isinstance(payload, dict) else {}
    results = []
    for rec in collect_all_evidence(inputs):
        sources = rec.evidence_sources
        ok = sum(1 for s in sources if s.status == "ok")
        results.append(
            {
                "technique_id": rec.technique_id,
                "technique_name": rec.technique_name,
                "layer": rec.layer,
                "status": rec.status,
                "evidence_grade": {
                    "sources_ok": ok,
                    "sources_total": len(sources),
                },
                "flags": [f"{s.adapter}:{s.status}" for s in sources if s.status != "ok"],
                "thesis_note": rec.thesis_note,
                "error_detail": rec.error_detail,
            }
        )
    return {"results": results}


INDEX_HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>SCM Demo — BIO-ERP</title>
<style>
body{font-family:system-ui,sans-serif;margin:1.5rem;background:#f6f7f9;color:#1d2733}
.tabs{display:flex;gap:.5rem;margin-bottom:1rem}
.tabs button{padding:.5rem 1rem;border:1px solid #ccd3dc;background:#fff;border-radius:6px;cursor:pointer}
.tabs button.active{background:#1f5fbf;color:#fff;border-color:#1f5fbf}
.panel{display:none;background:#fff;border:1px solid #ccd3dc;border-radius:8px;padding:1rem}
.panel.active{display:block}
pre{background:#0f1720;color:#d7e0ea;padding:.8rem;border-radius:6px;overflow:auto;max-height:28rem;font-size:.8rem;direction:ltr;text-align:left}
table{border-collapse:collapse;width:100%;font-size:.85rem}
th,td{border:1px solid #ccd3dc;padding:.3rem .5rem;text-align:left}
input[type=text],textarea{width:100%;padding:.4rem;font-family:monospace}
.muted{color:#64748b;font-size:.8rem}
</style>
</head>
<body>
<h1>SCM Demo <span class="muted">BIO-ERP — Core v0 + Intake + Diagnosis</span></h1>
<div class="tabs">
<button id="tab-core" class="active" onclick="show('core')">Core / النواة</button>
<button id="tab-upload" onclick="show('upload')">Upload &amp; Profile / رفع وتوصيف</button>
<button id="tab-diag" onclick="show('diag')">Diagnosis / تشخيص</button>
</div>

<div id="panel-core" class="panel active">
<h2>Core summary / ملخص النواة</h2>
<button onclick="loadSummary()">Refresh / تحديث</button>
<pre id="core-summary"></pre>
<h2>Techniques / التقنيات</h2>
<button onclick="loadTechniques()">Load / تحميل</button>
<div id="tech-list"></div>
<div id="tech-detail"></div>
</div>

<div id="panel-upload" class="panel">
<h2>Upload workbook / رفع ملف Excel</h2>
<input type="file" id="xlsx" accept=".xlsx,.xlsm">
<button onclick="uploadProfile()">Profile / توصيف</button>
<pre id="profile-out"></pre>
</div>

<div id="panel-diag" class="panel">
<h2>Diagnosis run / تشغيل التشخيص</h2>
<textarea id="diag-input" rows="5">{}</textarea>
<button onclick="runDiagnosis()">Run / تشغيل</button>
<pre id="diag-out"></pre>
</div>

<script>
function show(name){
  for(const p of ['core','upload','diag']){
    document.getElementById('panel-'+p).classList.toggle('active', p===name);
    document.getElementById('tab-'+p).classList.toggle('active', p===name);
  }
}
async function j(url,opt){const r=await fetch(url,opt);return r.json();}
async function loadSummary(){
  document.getElementById('core-summary').textContent=JSON.stringify(await j('/core/summary'),null,2);
}
async function loadTechniques(){
  const d=await j('/core/techniques');
  const el=document.getElementById('tech-list');el.innerHTML='';
  for(const t of (d.techniques||[])){
    const b=document.createElement('button');
    b.textContent=t.id+' — '+(t.name||'');
    b.style.margin='2px';
    b.onclick=()=>loadTechnique(t.id);
    el.appendChild(b);
  }
}
async function loadTechnique(id){
  const d=await j('/core/techniques/'+encodeURIComponent(id));
  document.getElementById('tech-detail').innerHTML='<pre>'+JSON.stringify(d,null,2)+'</pre>';
}
async function uploadProfile(){
  const f=document.getElementById('xlsx').files[0];
  if(!f){alert('اختر ملف .xlsx أو .xlsm');return;}
  const fd=new FormData();fd.append('file',f);
  document.getElementById('profile-out').textContent='…';
  const r=await fetch('/intake/profile',{method:'POST',body:fd});
  document.getElementById('profile-out').textContent=JSON.stringify(await r.json(),null,2);
}
async function runDiagnosis(){
  let payload={};
  try{payload=JSON.parse(document.getElementById('diag-input').value||'{}');}catch(e){alert('JSON غير صالح');return;}
  document.getElementById('diag-out').textContent='…';
  const r=await fetch('/diagnosis/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const d=await r.json();
  const rows=(d.results||[]).map(x=>'<tr><td>'+x.technique_id+'</td><td>'+x.status+'</td><td>'+x.evidence_grade.sources_ok+'/'+x.evidence_grade.sources_total+'</td><td>'+(x.flags||[]).join('<br>')+'</td></tr>').join('');
  document.getElementById('diag-out').innerHTML='<table><tr><th>ID</th><th>Status</th><th>Grade</th><th>Flags</th></tr>'+rows+'</table>';
}
loadSummary();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


if __name__ == "__main__":
    threading.Timer(1.2, lambda: webbrowser.open(f"http://{HOST}:{PORT}/")).start()
    print("SCM demo on http://127.0.0.1:8765/ — press Ctrl+C to stop")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
