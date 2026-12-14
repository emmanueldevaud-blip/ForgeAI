from __future__ import annotations

import asyncio
import fnmatch
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

settings = get_settings()
from app.models.inbox import ImportInboxRule, ImportInboxRun

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".xlsx", ".xlsm", ".xls"}


@dataclass
class InboxHandlerResult:
    ok: bool
    message: str
    result: dict[str, Any] | None = None


HandlerFn = Callable[[AsyncSession, Path, dict[str, Any]], Awaitable[InboxHandlerResult]]


def _root() -> Path:
    return Path(settings.INBOX_ROOT_PATH)


def ensure_inbox_dirs() -> Path:
    root = _root()
    (root / "_processed").mkdir(parents=True, exist_ok=True)
    (root / "_error").mkdir(parents=True, exist_ok=True)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _rel(path: Path) -> str:
    try:
        return path.relative_to(_root()).as_posix()
    except Exception:
        return path.as_posix()


def _match_rule(rule: ImportInboxRule, rel_path: str) -> bool:
    pat = (rule.path_pattern or "").replace("\\", "/").strip()
    rel_path = rel_path.replace("\\", "/")
    if not pat:
        return False
    # Match either full relative path or filename
    return fnmatch.fnmatch(rel_path, pat) or fnmatch.fnmatch(Path(rel_path).name, pat)


def _upload_from_path(path: Path) -> UploadFile:
    return UploadFile(filename=path.name, file=BytesIO(path.read_bytes()))


async def _handle_chiffrage_cost_details(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import apply_cost_details_import

    res = await apply_cost_details_import(db, file=_upload_from_path(path))
    return InboxHandlerResult(True, "Import coût réel PMC terminé", res)


async def _handle_chiffrage_budget_details(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import apply_budget_details_import

    res = await apply_budget_details_import(db, file=_upload_from_path(path))
    return InboxHandlerResult(True, "Import budget PMC terminé", res)


async def _handle_chiffrage_budget_ede(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import apply_budget_ede_details_import

    project_id = options.get("project_id")
    if not project_id:
        return InboxHandlerResult(False, "project_id requis dans options_json pour budget_ede", None)
    res = await apply_budget_ede_details_import(db, file=_upload_from_path(path), project_id=int(project_id))
    return InboxHandlerResult(True, "Import budget EDE terminé", res)


async def _handle_chiffrage_projects(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import import_projects_from_excel

    res = await import_projects_from_excel(db, file=_upload_from_path(path))
    return InboxHandlerResult(True, "Import projets terminé", res)


async def _handle_chiffrage_catalogue_articles(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import apply_import_catalogue_articles

    res = await apply_import_catalogue_articles(db, file_bytes=path.read_bytes(), source_file=path.name, actor_user_id=None)
    return InboxHandlerResult(True, "Import catalogue articles terminé", res)


async def _handle_chiffrage_standard_article_costs(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    from app.services.chiffrage import apply_import_standard_article_costs

    res = await apply_import_standard_article_costs(db, file_bytes=path.read_bytes(), source_file=path.name, actor_user_id=None)
    return InboxHandlerResult(True, "Import article costs terminé", res)


HANDLERS: dict[str, HandlerFn] = {
    "chiffrage.cost_details": _handle_chiffrage_cost_details,
    "chiffrage.budget_details": _handle_chiffrage_budget_details,
    "chiffrage.budget_ede": _handle_chiffrage_budget_ede,
    "chiffrage.projects": _handle_chiffrage_projects,
    "chiffrage.catalogue_articles": _handle_chiffrage_catalogue_articles,
    "chiffrage.standard_article_costs": _handle_chiffrage_standard_article_costs,
}


def list_handlers() -> list[str]:
    return sorted(HANDLERS.keys())


async def ensure_default_rules(db: AsyncSession) -> list[ImportInboxRule]:
    """Create default chiffrage rules if none exist (additive, no overwrite)."""
    existing = (await db.execute(select(ImportInboxRule.id).limit(1))).first()
    if existing:
        return []
    defaults = [
        ImportInboxRule(name="Chiffrage - Coût réel PMC", module="chiffrage", path_pattern="chiffrage/PT - Cost details.xlsx", handler_key="chiffrage.cost_details", priority=10),
        ImportInboxRule(name="Chiffrage - Budget PMC", module="chiffrage", path_pattern="chiffrage/PT - Budget details.xlsx", handler_key="chiffrage.budget_details", priority=20),
        ImportInboxRule(name="Chiffrage - Projets", module="chiffrage", path_pattern="chiffrage/PT - Liste des projets.xlsx", handler_key="chiffrage.projects", priority=30),
        ImportInboxRule(name="Chiffrage - Catalogue articles", module="chiffrage", path_pattern="chiffrage/Catalogue d'articles.xlsx", handler_key="chiffrage.catalogue_articles", priority=40),
        ImportInboxRule(name="Chiffrage - Article costs", module="chiffrage", path_pattern="chiffrage/outil-chiffrage-cost-plan-*.xlsx", handler_key="chiffrage.standard_article_costs", priority=50),
    ]
    db.add_all(defaults)
    await db.commit()
    for r in defaults:
        await db.refresh(r)
    return defaults


def _archive_path(path: Path, status: str) -> Path:
    root = _root()
    base = root / ("_processed" if status == "success" else "_error")
    date_dir = base / datetime.now().strftime("%Y-%m-%d")
    date_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S")
    target = date_dir / f"{stamp}__{path.name}"
    i = 1
    while target.exists():
        target = date_dir / f"{stamp}_{i}__{path.name}"
        i += 1
    return target


async def _already_processed(db: AsyncSession, rule_id: int | None, file_hash: str) -> bool:
    q = select(ImportInboxRun.id).where(
        ImportInboxRun.file_hash == file_hash,
        ImportInboxRun.status == "success",
    )
    if rule_id is not None:
        q = q.where(ImportInboxRun.rule_id == rule_id)
    return (await db.execute(q.limit(1))).first() is not None


async def scan_and_process_inbox(db: AsyncSession, *, only_rule_id: int | None = None) -> dict[str, Any]:
    root = ensure_inbox_dirs()
    rules_q = select(ImportInboxRule).where(ImportInboxRule.enabled.is_(True)).order_by(ImportInboxRule.priority.asc(), ImportInboxRule.id.asc())
    if only_rule_id is not None:
        rules_q = rules_q.where(ImportInboxRule.id == only_rule_id)
    rules = list((await db.execute(rules_q)).scalars().all())
    if not rules:
        await ensure_default_rules(db)
        rules = list((await db.execute(rules_q)).scalars().all())

    # collect candidate files
    candidates: list[Path] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = _rel(p)
        if rel.startswith("_processed/") or rel.startswith("_error/"):
            continue
        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        candidates.append(p)

    processed = 0
    skipped = 0
    errors = 0
    results: list[dict[str, Any]] = []

    for path in sorted(candidates):
        rel = _rel(path)
        rule = next((r for r in rules if _match_rule(r, rel)), None)
        if not rule:
            continue
        handler = HANDLERS.get(rule.handler_key)
        if not handler:
            errors += 1
            results.append({"file": rel, "status": "error", "message": f"Handler inconnu: {rule.handler_key}"})
            continue

        try:
            stat = path.stat()
            if stat.st_size > settings.INBOX_MAX_FILE_SIZE_MB * 1024 * 1024:
                raise ValueError(f"Fichier trop volumineux (> {settings.INBOX_MAX_FILE_SIZE_MB} Mo)")
            file_hash = await asyncio.to_thread(_sha256, path)
            mtime = datetime.fromtimestamp(stat.st_mtime)

            if await _already_processed(db, rule.id, file_hash):
                skipped += 1
                results.append({"file": rel, "status": "skipped", "message": "Déjà importé (même hash)"})
                continue

            started = datetime.utcnow()
            run = ImportInboxRun(
                rule_id=rule.id,
                handler_key=rule.handler_key,
                file_path=rel,
                file_name=path.name,
                file_size=stat.st_size,
                file_mtime=mtime,
                file_hash=file_hash,
                status="running" if False else "error",  # placeholder, updated below
                message=None,
                result_json=None,
                started_at=started,
            )
            # mark as running by using status 'running'
            run.status = "running"
            db.add(run)
            await db.flush()

            out = await handler(db, path, rule.options_json or {})
            run.status = "success" if out.ok else "error"
            run.message = out.message
            run.result_json = out.result
            run.finished_at = datetime.utcnow()
            rule.last_run_at = run.finished_at
            rule.last_status = run.status
            rule.last_error = None if out.ok else out.message
            await db.commit()

            if out.ok:
                processed += 1
                if rule.archive_processed and settings.INBOX_ARCHIVE_PROCESSED:
                    target = _archive_path(path, "success")
                    await asyncio.to_thread(path.replace, target)
                results.append({"file": rel, "status": "success", "message": out.message, "result": out.result})
            else:
                errors += 1
                target = _archive_path(path, "error")
                await asyncio.to_thread(path.replace, target)
                results.append({"file": rel, "status": "error", "message": out.message, "result": out.result})

        except Exception as e:
            await db.rollback()
            logger.exception("[INBOX] Erreur import fichier %s", rel)
            # record failed run
            try:
                stat = path.stat() if path.exists() else None
                run = ImportInboxRun(
                    rule_id=rule.id,
                    handler_key=rule.handler_key,
                    file_path=rel,
                    file_name=path.name,
                    file_size=stat.st_size if stat else None,
                    file_mtime=datetime.fromtimestamp(stat.st_mtime) if stat else None,
                    file_hash=None,
                    status="error",
                    message=str(e),
                    result_json=None,
                    started_at=datetime.utcnow(),
                    finished_at=datetime.utcnow(),
                )
                db.add(run)
                rule.last_run_at = run.finished_at
                rule.last_status = "error"
                rule.last_error = str(e)
                await db.commit()
            except Exception:
                await db.rollback()
            if path.exists():
                try:
                    target = _archive_path(path, "error")
                    await asyncio.to_thread(path.replace, target)
                except Exception:
                    pass
            errors += 1
            results.append({"file": rel, "status": "error", "message": str(e)})

    return {"processed": processed, "skipped": skipped, "errors": errors, "results": results, "rules": len(rules)}
