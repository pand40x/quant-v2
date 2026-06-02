"""Data-health HTTP surface, mounted under /api/health (separate from the
top-level /health liveness route, which is untouched)."""
from __future__ import annotations

from dataclasses import asdict
from enum import Enum

from fastapi import APIRouter, HTTPException

from app.modules.data_health.models.registry import REGISTRY
from app.modules.data_health.models.report import HealthReport, ManifestGroup, SourceHealth
from app.modules.data_health.service import build_health_report, build_manifest

router = APIRouter(prefix="/api/health")


def _enums_to_values(obj):
    """Recursively replace Status enums with their .value (str)."""
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _enums_to_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_enums_to_values(v) for v in obj]
    return obj


def _report_json(rep: HealthReport) -> dict:
    return _enums_to_values(asdict(rep))


def _source_json(src: SourceHealth) -> dict:
    return _enums_to_values(asdict(src))


def _manifest_json(groups: list[ManifestGroup]) -> dict:
    return {"manifest": _enums_to_values([asdict(g) for g in groups])}


@router.get("/data")
async def data_health():
    return _report_json(await build_health_report())


@router.get("/data/{source_id}")
async def source_health(source_id: str):
    rep = await build_health_report()
    src = next((s for s in rep.sources if s.source_id == source_id), None)
    if src is None:
        raise HTTPException(404, f"unknown source {source_id}")
    return _source_json(src)


@router.get("/manifest")
async def manifest():
    return _manifest_json(build_manifest(REGISTRY))
