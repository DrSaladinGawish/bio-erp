"""Core v0 loader — immutable in-memory release from byte-identical vendored files.

Facts fixed for this round: the Core is a read-only, versioned consultant
reference; nothing ever writes to it. v0 lives as vendored files plus a
manifest (``core/data``). Counts belong to release ``core-v1.0-seed`` and are
recorded in its manifest; they are observations, never ceilings. Questions may
open authored follow-ups only through a link carrying a non-empty reference
code. Where the Core has no cited rule the answer is exactly the bilingual
``NoBasis`` text. The Core never overrides ERP facts.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

CORE_DIR = Path(__file__).resolve().parent / "data"
MANIFEST_NAME = "manifest.json"
RELEASE_NAME = "core-v1.0-seed"

NO_BASIS_EN = "No basis in the Core"
NO_BASIS_AR = "لا يوجد أساس في الـ Core"


class CoreIntegrityError(RuntimeError):
    """Raised when vendored Core bytes disagree with the manifest."""


@dataclass(frozen=True)
class NoBasis:
    en: str = NO_BASIS_EN
    ar: str = NO_BASIS_AR


@dataclass(frozen=True)
class Technique:
    id: str
    name: str
    name_ar: str | None
    category: str | None
    key_indicators: tuple[str, ...] | None
    raw: tuple[tuple[str, Any], ...]


@dataclass(frozen=True)
class Concept:
    id: str
    name_ar: str | None
    gt_category: str | None
    business_dimension: str | None
    component_no: Any
    raw: tuple[tuple[str, Any], ...]


@dataclass(frozen=True)
class Question:
    id: str
    technique_id: str
    text: str
    paradigm: str | None
    concept_ids: tuple[str, ...]


@dataclass(frozen=True)
class FollowUp:
    """Authored follow-up link; an empty ``ref_code`` is rejected."""

    parent_question_id: str
    child_question_id: str
    trigger: str
    ref_code: str

    def __post_init__(self) -> None:
        if not isinstance(self.ref_code, str) or not self.ref_code.strip():
            raise ValueError("FollowUp.ref_code must be non-empty")


@dataclass(frozen=True)
class Rule:
    id: str
    technique_id: str
    statement: str
    ref_code: str
    source_note: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.ref_code, str) or not self.ref_code.strip():
            raise ValueError("Rule.ref_code must be non-empty")


@dataclass(frozen=True)
class Edge:
    kind: str
    src: str
    dst: str
    source_file: str
    source_field: str


@dataclass(frozen=True)
class LoadReport:
    unresolved: tuple[Mapping[str, Any], ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class CoreRelease:
    release: str
    manifest: Mapping[str, Any]
    techniques: tuple[Technique, ...]
    concepts: tuple[Concept, ...]
    questions: tuple[Question, ...]
    edges: tuple[Edge, ...]
    rules: tuple[Rule, ...]
    follow_ups: tuple[FollowUp, ...]
    technique_index: Mapping[str, Technique]
    concept_index: Mapping[str, Concept]
    questions_by_technique: Mapping[str, tuple[Question, ...]]
    load_report: LoadReport
    counts: Mapping[str, int]


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _verify_manifest(data_dir: Path) -> dict:
    manifest_path = data_dir / MANIFEST_NAME
    if not manifest_path.exists():
        raise CoreIntegrityError(f"{MANIFEST_NAME}")
    manifest = _load_json(manifest_path)
    files = manifest.get("files") or {}
    for name, entry in files.items():
        target = data_dir / name
        if not target.exists():
            raise CoreIntegrityError(name)
        raw = target.read_bytes()
        if len(raw) != int(entry.get("bytes", -1)):
            raise CoreIntegrityError(name)
        if _sha256(raw) != str(entry.get("sha256", "")):
            raise CoreIntegrityError(name)
    return manifest


def _techniques_payload(data_dir: Path) -> list[dict]:
    payload = _load_json(data_dir / "techniques.json")
    if isinstance(payload, dict) and isinstance(payload.get("techniques"), list):
        return payload["techniques"]
    return payload if isinstance(payload, list) else []


def _concepts_payload(data_dir: Path) -> list[dict]:
    payload = _load_json(data_dir / "concepts.json")
    if isinstance(payload, dict) and isinstance(payload.get("concepts"), list):
        return payload["concepts"]
    return payload if isinstance(payload, list) else []


def _questions_payload(data_dir: Path) -> dict[str, dict]:
    payload = _load_json(data_dir / "diagnostic_questions_29_techniques.json")
    blocks = payload.get("diagnostic_questions") if isinstance(payload, dict) else None
    return blocks or {}


def _rules(data_dir: Path) -> tuple[Rule, ...]:
    path = data_dir / "core_rules.json"
    if not path.exists():
        return ()
    rows = _load_json(path)
    rows = rows.get("rules") if isinstance(rows, dict) else rows
    rules = []
    for row in rows or []:
        rule = Rule(
            id=str(row.get("id")),
            technique_id=str(row.get("technique_id")),
            statement=str(row.get("statement")),
            ref_code=str(row.get("ref_code") or ""),
            source_note=row.get("source_note"),
        )
        rules.append(rule)
    return tuple(rules)


def load_core(data_dir: str | Path | None = None) -> CoreRelease:
    """Load and verify the vendored Core. No fallback on any mismatch."""
    directory = Path(data_dir) if data_dir else CORE_DIR
    manifest = _verify_manifest(directory)

    techniques: list[Technique] = []
    technique_index: dict[str, Technique] = {}
    concepts: list[Concept] = []
    concept_index: dict[str, Concept] = {}
    questions: list[Question] = []
    questions_by_tech: dict[str, list[Question]] = {}
    edges: list[Edge] = []
    unresolved: list[dict] = []
    notes: list[str] = []

    question_blocks = _questions_payload(directory)
    key_indicators_by_tech: dict[str, tuple[str, ...]] = {}
    for tid, block in question_blocks.items():
        if isinstance(block, dict) and isinstance(block.get("key_indicators"), list):
            key_indicators_by_tech[str(tid)] = tuple(block["key_indicators"])

    for entry in _techniques_payload(directory):
        tid = str(entry.get("code") or entry.get("id"))
        entry_key_indicators = entry.get("key_indicators")
        key_indicators = (
            tuple(entry_key_indicators)
            if isinstance(entry_key_indicators, list)
            else key_indicators_by_tech.get(tid)
        )
        technique = Technique(
            id=tid,
            name=str(entry.get("name_en") or entry.get("name") or ""),
            name_ar=entry.get("name_ar"),
            category=entry.get("category"),
            key_indicators=key_indicators,
            raw=tuple((str(k), v) for k, v in entry.items()),
        )
        techniques.append(technique)
        technique_index[tid] = technique

    for entry in _concepts_payload(directory):
        cid = str(entry.get("code") or entry.get("id"))
        concept = Concept(
            id=cid,
            name_ar=entry.get("name_ar"),
            gt_category=entry.get("gt_category") or entry.get("gt_category_en"),
            business_dimension=entry.get("business_dimension"),
            component_no=entry.get("component_no"),
            raw=tuple((str(k), v) for k, v in entry.items()),
        )
        concepts.append(concept)
        concept_index[cid] = concept

    for tid, block in sorted(question_blocks.items()):
        if tid not in technique_index:
            unresolved.append(
                {"kind": "question_block_technique", "value": tid,
                 "source_file": "diagnostic_questions_29_techniques.json",
                 "source_field": "diagnostic_questions"}
            )
        for q in block.get("questions", []):
            question = Question(
                id=str(q.get("id")),
                technique_id=tid,
                text=str(q.get("text") or ""),
                paradigm=q.get("paradigm"),
                concept_ids=tuple(str(c) for c in (q.get("concept_ids") or [])),
            )
            questions.append(question)
            questions_by_tech.setdefault(tid, []).append(question)
            if tid in technique_index:
                edges.append(
                    Edge("technique->question", tid, question.id,
                         "diagnostic_questions_29_techniques.json", "questions")
                )
            for concept_id in question.concept_ids:
                if concept_id in concept_index:
                    edges.append(
                        Edge("question->concept", question.id, concept_id,
                             "diagnostic_questions_29_techniques.json", "concept_ids")
                    )
                else:
                    unresolved.append(
                        {"kind": "question_concept_ref", "value": concept_id,
                         "question": question.id,
                         "source_file": "diagnostic_questions_29_techniques.json",
                         "source_field": "concept_ids"}
                    )

    follow_ups: tuple[FollowUp, ...] = ()
    rules = _rules(directory)

    manifest_counts = dict(manifest.get("node_counts") or {})
    real_counts = {
        "techniques": len(techniques),
        "concepts": len(concepts),
        "questions": len(questions),
        "rules": len(rules),
        "follow_ups": len(follow_ups),
    }
    for key, real in real_counts.items():
        expected = manifest_counts.get(key)
        if expected is not None and int(expected) != real:
            notes.append(
                f"count difference for {key}: manifest={expected} real={real}"
            )

    release = CoreRelease(
        release=str(manifest.get("release") or RELEASE_NAME),
        manifest=MappingProxyType(dict(manifest)),
        techniques=tuple(techniques),
        concepts=tuple(concepts),
        questions=tuple(questions),
        edges=tuple(edges),
        rules=rules,
        follow_ups=follow_ups,
        technique_index=MappingProxyType(technique_index),
        concept_index=MappingProxyType(concept_index),
        questions_by_technique=MappingProxyType(
            {tid: tuple(qs) for tid, qs in questions_by_tech.items()}
        ),
        load_report=LoadReport(unresolved=tuple(unresolved), notes=tuple(notes)),
        counts=MappingProxyType(real_counts),
    )
    _install(release)
    return release


_CORE: CoreRelease | None = None


def _install(release: CoreRelease) -> None:
    global _CORE
    _CORE = release


def try_load_core() -> CoreRelease | None:
    """Load once; return None (never raise) when the vendored Core is absent."""
    global _CORE
    if _CORE is not None:
        return _CORE
    try:
        return load_core()
    except CoreIntegrityError:
        return None
    except Exception:
        return None


def core_summary() -> dict:
    core = try_load_core()
    if core is None:
        return {
            "core": "unavailable",
            "reason": "core data files/manifest not vendored (Part A skipped)",
        }
    return {
        "core": "available",
        "release": core.release,
        "counts": dict(core.counts),
        "unresolved": len(core.load_report.unresolved),
        "notes": list(core.load_report.notes),
    }


def list_techniques() -> list[dict]:
    core = try_load_core()
    if core is None:
        return []
    return [
        {"id": t.id, "name": t.name, "name_ar": t.name_ar, "category": t.category}
        for t in core.techniques
    ]


def get_technique(technique_id: str) -> dict | None:
    core = try_load_core()
    if core is None:
        return None
    t = core.technique_index.get(technique_id)
    if t is None:
        return None
    return {
        "id": t.id,
        "name": t.name,
        "name_ar": t.name_ar,
        "category": t.category,
        "key_indicators": list(t.key_indicators) if t.key_indicators is not None else None,
    }


def concepts_for(technique_id: str) -> list[dict]:
    core = try_load_core()
    if core is None:
        return []
    hits = []
    for q in core.questions_by_technique.get(technique_id, ()):  # authored links only
        for concept_id in q.concept_ids:
            concept = core.concept_index.get(concept_id)
            if concept is not None:
                hits.append(
                    {
                        "id": concept.id,
                        "name_ar": concept.name_ar,
                        "gt_category": concept.gt_category,
                        "business_dimension": concept.business_dimension,
                    }
                )
    return hits


def questions_for(technique_id: str) -> list[dict]:
    core = try_load_core()
    if core is None:
        return []
    return [
        {"id": q.id, "text": q.text, "paradigm": q.paradigm}
        for q in core.questions_by_technique.get(technique_id, ())
    ]


def key_indicators_for(technique_id: str) -> list[str] | None:
    """Verbatim, only when the techniques file itself carries the field."""
    core = try_load_core()
    if core is None:
        return None
    t = core.technique_index.get(technique_id)
    if t is None or t.key_indicators is None:
        return None
    return list(t.key_indicators)


def rules_for(technique_id: str) -> list[dict] | NoBasis:
    core = try_load_core()
    hits = []
    if core is not None:
        hits = [
            {
                "id": r.id,
                "statement": r.statement,
                "ref_code": r.ref_code,
                "source_note": r.source_note,
            }
            for r in core.rules
            if r.technique_id == technique_id
        ]
    return hits if hits else NoBasis()
