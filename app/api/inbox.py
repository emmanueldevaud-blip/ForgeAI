from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_module_enabled, require_permission
from app.db.session import get_db
from app.models.inbox import ImportInboxRule, ImportInboxRun
from app.services.inbox import ensure_default_rules, ensure_inbox_dirs, list_handlers, scan_and_process_inbox

router = APIRouter(prefix="/inbox", tags=["inbox"])


class InboxRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    enabled: bool = True
    module: str = Field(min_length=1, max_length=50)
    path_pattern: str = Field(min_length=1, max_length=255)
    handler_key: str = Field(min_length=1, max_length=100)
    options_json: dict[str, Any] | None = None
    archive_processed: bool = True
    priority: int = 100


class InboxRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    enabled: bool | None = None
    module: str | None = Field(default=None, min_length=1, max_length=50)
    path_pattern: str | None = Field(default=None, min_length=1, max_length=255)
    handler_key: str | None = Field(default=None, min_length=1, max_length=100)
    options_json: dict[str, Any] | None = None
    archive_processed: bool | None = None
    priority: int | None = None


def _rule_to_dict(r: ImportInboxRule) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "enabled": r.enabled,
        "module": r.module,
        "path_pattern": r.path_pattern,
        "handler_key": r.handler_key,
        "options_json": r.options_json,
        "archive_processed": r.archive_processed,
        "priority": r.priority,
        "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
        "last_status": r.last_status,
        "last_error": r.last_error,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _run_to_dict(r: ImportInboxRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "rule_id": r.rule_id,
        "handler_key": r.handler_key,
        "file_path": r.file_path,
        "file_name": r.file_name,
        "file_size": r.file_size,
        "file_mtime": r.file_mtime.isoformat() if r.file_mtime else None,
        "file_hash": r.file_hash,
        "status": r.status,
        "message": r.message,
        "result_json": r.result_json,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


@router.get("/rules")
async def list_rules(
    _: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    ensure_inbox_dirs()
    rows = list((await db.execute(select(ImportInboxRule).order_by(ImportInboxRule.priority.asc(), ImportInboxRule.id.asc()))).scalars().all())
    return {"items": [_rule_to_dict(r) for r in rows], "handlers": list_handlers()}


@router.post("/rules")
@router.post("/rules/")
async def create_rule(
    payload: InboxRuleCreate,
    _: object = Depends(require_permission("chiffrage.edit")),
    db: AsyncSession = Depends(get_db),
):
    if payload.handler_key not in list_handlers():
        # allow unknown for future extensibility? keep strict for now
        pass
    row = ImportInboxRule(**payload.model_dump())
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _rule_to_dict(row)


@router.put("/rules/{rule_id}")
async def update_rule(
    rule_id: int,
    payload: InboxRuleUpdate,
    _: object = Depends(require_permission("chiffrage.edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ImportInboxRule, rule_id)
    if not row:
        return {"detail": "Not found"}
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return _rule_to_dict(row)


@router.delete("/rules/{rule_id}")
@router.delete("/rules/{rule_id}/")
async def delete_rule(
    rule_id: int,
    _: object = Depends(require_permission("chiffrage.edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ImportInboxRule, rule_id)
    if not row:
        return {"deleted": False}
    await db.delete(row)
    await db.commit()
    return {"deleted": True}


@router.get("/runs")
async def list_runs(
    limit: int = 50,
    _: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    limit = max(1, min(limit, 200))
    rows = list((await db.execute(select(ImportInboxRun).order_by(desc(ImportInboxRun.id)).limit(limit))).scalars().all())
    return {"items": [_run_to_dict(r) for r in rows]}


@router.api_route("/scan", methods=["POST", "GET"])
@router.api_route("/scan/", methods=["POST", "GET"])
async def trigger_scan(
    rule_id: int | None = None,
    _: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    ensure_inbox_dirs()
    await ensure_default_rules(db)
    result = await scan_and_process_inbox(db, only_rule_id=rule_id)
    return result


@router.post("/seed-defaults")
@router.post("/seed-defaults/")
async def seed_defaults(
    _: object = Depends(require_permission("chiffrage.edit")),
    db: AsyncSession = Depends(get_db),
):
    ensure_inbox_dirs()
    created = await ensure_default_rules(db)
    return {"created": len(created), "items": [_rule_to_dict(r) for r in created]}
