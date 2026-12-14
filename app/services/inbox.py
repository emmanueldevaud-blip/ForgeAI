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

async def _handle_intendance_expenses(db: AsyncSession, path: Path, options: dict[str, Any]) -> InboxHandlerResult:
    """Import dépenses intendance (même logique que /intendance/expenses/imports + validate)."""
    import uuid
    from openpyxl import load_workbook
    from sqlalchemy import func, select
    from app.models import (
        IntendanceAccountCode, IntendanceCardAlias, IntendanceExpense,
        IntendanceImportBatch, IntendanceImportStagedRow,
    )
    from app.services.intendance_expense import expense_duplicate_key, expense_fingerprint, normalize_date, normalize_text, parse_excel_row

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    headers = [cell.value for cell in next(sheet.iter_rows(max_row=1))]
    header_aliases = {
        "Req Number": "A", "Detail Required Date": "B", "Bank Card Description": "C",
        "Item Description": "D", "Quantity": "E", "UOM Code": "F",
        "DetailExpectedPrice": "G", "Corporation": "H", "Cost Center Code": "I",
        "Cost Center": "I", "Detail Account Description": "J", "Prepared By Name": "K",
    }
    normalized_headers = {normalize_text(header).lower(): index for index, header in enumerate(headers) if header is not None}
    required_headers = ["Req Number", "Detail Required Date", "Item Description", "Quantity", "UOM Code", "DetailExpectedPrice", "Corporation", "Detail Account Description", "Prepared By Name"]
    missing_headers = [header for header in required_headers if header.lower() not in normalized_headers]
    if missing_headers or not ("cost center code" in normalized_headers or "cost center" in normalized_headers):
        raise ValueError("En-têtes Excel inattendus pour import dépenses intendance")

    column_indexes = {letter: normalized_headers.get(header.lower()) for header, letter in header_aliases.items() if header.lower() in normalized_headers}
    batch = IntendanceImportBatch(reference=uuid.uuid4().hex, file_name=path.name, uploaded_by=None)
    db.add(batch)
    await db.flush()

    rows = list(sheet.iter_rows(min_row=2, values_only=True))
    previous_date = None
    mapped_rows = []
    for values in rows:
        mapped_values = {letter: (values[index] if index is not None and index < len(values) else None) for letter, index in column_indexes.items()}
        mapped_values.setdefault("C", None)
        mapped_rows.append(mapped_values)

    seen = set()
    for offset, mapped_values in enumerate(mapped_rows):
        number = offset + 2
        current_date = normalize_date(mapped_values.get("B"))
        if current_date is None and previous_date is not None:
            mapped_values["B"] = previous_date
        elif current_date is None:
            for next_values in mapped_rows[offset + 1:]:
                next_date = normalize_date(next_values.get("B"))
                if next_date is not None:
                    mapped_values["B"] = next_date
                    break
        elif current_date is not None:
            previous_date = current_date
        parsed = parse_excel_row(mapped_values, number)
        fp = expense_fingerprint(parsed)
        parsed["fingerprint"] = fp
        parsed["is_duplicate_in_file"] = fp in seen
        seen.add(fp)
        db.add(IntendanceImportStagedRow(batch_id=batch.id, **{k: v for k, v in parsed.items() if k in {"line_number","fingerprint","req_number","expense_date","bank_card","item_description","quantity","uom","amount","corporation","cost_center","account_code","account_label","prepared_by","invalid_reason","is_duplicate_in_file"}}))

    existing_rows = (await db.execute(select(IntendanceExpense.expense_date, IntendanceExpense.account_label, IntendanceExpense.item_description, IntendanceExpense.amount))).all()
    existing = {
        expense_duplicate_key({"expense_date": expense_date, "account_label": account_label, "item_description": item_description, "amount": amount})
        for expense_date, account_label, item_description, amount in existing_rows
    }
    existing_fingerprints = {r[0] for r in (await db.execute(select(IntendanceExpense.fingerprint))).all()}
    await db.flush()
    staged = (await db.execute(select(IntendanceImportStagedRow).where(IntendanceImportStagedRow.batch_id == batch.id))).scalars().all()
    for row in staged:
        row.is_duplicate_existing = expense_duplicate_key(row) in existing or row.fingerprint in existing_fingerprints
    batch.rows_total = len(staged)
    batch.rows_new = sum(not r.invalid_reason and not r.is_duplicate_existing and not r.is_duplicate_in_file for r in staged)
    batch.rows_duplicate_existing = sum(r.is_duplicate_existing for r in staged)
    batch.rows_duplicate_in_file = sum(r.is_duplicate_in_file for r in staged)
    batch.rows_invalid = sum(bool(r.invalid_reason) for r in staged)

    # Auto-validate (même logique que endpoint validate)
    aliases = {x.alias: x.user_name for x in (await db.execute(select(IntendanceCardAlias))).scalars().all()}
    codes = {x.code: x for x in (await db.execute(select(IntendanceAccountCode))).scalars().all()}
    existing_fps = {r[0] for r in (await db.execute(select(IntendanceExpense.fingerprint))).all()}
    existing_keys = {
        expense_duplicate_key({"expense_date": r[0], "account_label": r[1], "item_description": r[2], "amount": r[3]})
        for r in (await db.execute(select(IntendanceExpense.expense_date, IntendanceExpense.account_label, IntendanceExpense.item_description, IntendanceExpense.amount))).all()
    }
    for account_code in {row.account_code for row in staged_rows if row.account_code and row.account_code not in codes}:
        code = IntendanceAccountCode(code=account_code, category="Non affecté")
        db.add(code)
        codes[account_code] = code
    created = 0
    for row in staged:
        if row.invalid_reason or row.is_duplicate_existing or row.is_duplicate_in_file:
            continue
        if row.fingerprint in existing_fps:
            continue
        if expense_duplicate_key(row) in existing_keys:
            continue
        code = codes.get(row.account_code or "")
        db.add(IntendanceExpense(
            fingerprint=row.fingerprint, req_number=row.req_number, expense_date=row.expense_date,
            bank_card=row.bank_card, item_description=row.item_description, quantity=row.quantity, uom=row.uom,
            amount=row.amount, corporation=row.corporation, cost_center=row.cost_center,
            account_code=row.account_code, account_label=row.account_label, prepared_by=row.prepared_by,
            category=code.category if code else None, user_name=aliases.get(row.bank_card),
            import_batch_id=batch.id, created_by=None,
        ))
        created += 1
        existing_keys.add(expense_duplicate_key(row))
        existing_fps.add(row.fingerprint)

    batch.status = "validated"
    batch.validated_at = datetime.utcnow()
    batch.created_count = created
    await db.commit()

    return InboxHandlerResult(True, "Import dépenses intendance terminé", {
        "batch_id": batch.id,
        "reference": batch.reference,
        "file_name": path.name,
        "rows_total": batch.rows_total,
        "rows_new": batch.rows_new,
        "created": created,
        "duplicates_existing": batch.rows_duplicate_existing,
        "duplicates_in_file": batch.rows_duplicate_in_file,
        "invalid": batch.rows_invalid,
    })



HANDLERS: dict[str, HandlerFn] = {
    "chiffrage.cost_details": _handle_chiffrage_cost_details,
    "chiffrage.budget_details": _handle_chiffrage_budget_details,
    "chiffrage.budget_ede": _handle_chiffrage_budget_ede,
    "chiffrage.projects": _handle_chiffrage_projects,
    "chiffrage.catalogue_articles": _handle_chiffrage_catalogue_articles,
    "chiffrage.standard_article_costs": _handle_chiffrage_standard_article_costs,
    "intendance.expenses": _handle_intendance_expenses,
}


def list_handlers() -> list[str]:
    return sorted(HANDLERS.keys())


async def ensure_default_rules(db: AsyncSession) -> list[ImportInboxRule]:
    """Create default rules when missing (additive, no overwrite)."""
    wanted = [
        dict(name="Chiffrage - Coût réel PMC", module="chiffrage", path_pattern="fichiers/PT - Cost details.xlsx", handler_key="chiffrage.cost_details", priority=10),
        dict(name="Chiffrage - Budget PMC", module="chiffrage", path_pattern="fichiers/PT - Budget details.xlsx", handler_key="chiffrage.budget_details", priority=20),
        dict(name="Chiffrage - Projets", module="chiffrage", path_pattern="fichiers/PT - Liste des projets.xlsx", handler_key="chiffrage.projects", priority=30),
        dict(name="Chiffrage - Catalogue articles", module="chiffrage", path_pattern="fichiers/Catalogue d'articles.xlsx", handler_key="chiffrage.catalogue_articles", priority=40),
        dict(name="Chiffrage - Article costs", module="chiffrage", path_pattern="fichiers/outil-chiffrage-cost-plan-*.xlsx", handler_key="chiffrage.standard_article_costs", priority=50),
        dict(name="Intendance - Dépenses (COST)", module="intendance", path_pattern="fichiers/COST - *.xlsx", handler_key="intendance.expenses", priority=60),
    ]
    existing = list((await db.execute(select(ImportInboxRule))).scalars().all())
    existing_keys = {(r.handler_key, r.path_pattern) for r in existing}
    created = []
    for item in wanted:
        key = (item["handler_key"], item["path_pattern"])
        if key in existing_keys:
            continue
        created.append(ImportInboxRule(**item))
    if not created:
        return []
    db.add_all(created)
    await db.commit()
    for r in created:
        await db.refresh(r)
    return created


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
