from __future__ import annotations
from decimal import Decimal
from pathlib import Path
from fastapi import UploadFile
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from openpyxl import load_workbook

from app.models.chiffrage import ChiffrageArticleReference, ChiffrageRatioReference


def _to_text(v):
    if v is None: return None
    s = str(v).strip()
    return s or None


def _to_decimal(v):
    if v is None: return None
    if isinstance(v, bool): return None
    if isinstance(v, (int,)): return Decimal(str(v))
    if isinstance(v, Decimal): return v
    if isinstance(v, float):
        if v != v or v in (float('inf'), float('-inf')): return None
        return Decimal(str(v))
    s = str(v).strip().replace(' ', '').replace('\u00a0','').replace(',', '.')
    if not s: return None
    # reject obvious non-numeric
    if any(c.isalpha() for c in s.replace('E','').replace('e','').replace('+','').replace('-','').replace('.','')):
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def _norm(s):
    return str(s or '').strip().lower().replace('é','e').replace('è','e').replace('ê','e').replace('à','a').replace('ù','u').replace('ô','o').replace('ï','i').replace("'",'')


def _find_header(ws, required_any_sets):
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=30, values_only=True), start=1):
        vals = [_norm(v) for v in row]
        ok = True
        for req in required_any_sets:
            if not any(any(r == v or r in v for v in vals) for r in req):
                ok = False; break
        if ok:
            mapping = {}
            for idx,v in enumerate(vals):
                if not v: continue
                mapping.setdefault(v, idx)
            return i, mapping, list(row)
    return None, {}, []


def _gv(row, hm, *keys):
    for k in keys:
        nk = _norm(k)
        # exact
        if nk in hm:
            idx = hm[nk]
            return row[idx] if idx < len(row) else None
        # contains
        for mk, idx in hm.items():
            if nk == mk or nk in mk:
                return row[idx] if idx < len(row) else None
    return None


async def list_ratios(db: AsyncSession, *, q: str | None = None, limit: int = 500):
    stmt = select(ChiffrageRatioReference).order_by(ChiffrageRatioReference.code.asc()).limit(limit)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where((func.lower(ChiffrageRatioReference.code).like(like)) | (func.lower(func.coalesce(ChiffrageRatioReference.label, '')).like(like)))
    return list((await db.execute(stmt)).scalars().all())


async def list_articles(db: AsyncSession, *, q: str | None = None, territory: str | None = None, limit: int = 500):
    stmt = select(ChiffrageArticleReference).order_by(ChiffrageArticleReference.code.asc()).limit(limit)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where((func.lower(ChiffrageArticleReference.code).like(like)) | (func.lower(func.coalesce(ChiffrageArticleReference.label, '')).like(like)))
    if territory:
        like = f"%{territory.strip().lower()}%"
        stmt = stmt.where(func.lower(func.coalesce(ChiffrageArticleReference.territory, '')).like(like))
    return list((await db.execute(stmt)).scalars().all())


async def import_references_from_xlsx(db: AsyncSession, *, file: UploadFile, replace_source: bool = False):
    content = await file.read()
    if not content:
        raise ValueError('Fichier vide.')
    tmp = Path('data') / 'chiffrage' / 'imports'
    tmp.mkdir(parents=True, exist_ok=True)
    safe = ''.join(c for c in (file.filename or 'refs.xlsx') if c.isalnum() or c in ('-','_','.')).strip() or 'refs.xlsx'
    p = tmp / f"_refs_{safe}"
    p.write_bytes(content)
    wb = load_workbook(filename=str(p), read_only=False, data_only=True)
    names = wb.sheetnames
    ratio_sheet = next((n for n in names if _norm(n) in {'ratios','ratio','tab_ratios'}), None)
    if not ratio_sheet:
        ratio_sheet = next((n for n in names if 'ratio' in _norm(n) and 'article' not in _norm(n) and 'explication' not in _norm(n)), None)
    article_sheet = next((n for n in names if _norm(n) in {'articles','article','tab_article','tab_articles'}), None)
    if not article_sheet:
        article_sheet = next((n for n in names if 'article' in _norm(n) and 'explication' not in _norm(n)), None)

    imported = {'ratios': 0, 'articles': 0, 'sheets': names, 'ratio_sheet': ratio_sheet, 'article_sheet': article_sheet, 'warnings': []}

    if ratio_sheet:
        ws = wb[ratio_sheet]
        hr, hm, _ = _find_header(ws, [["code"], ["ratio"]])
        if not hr:
            imported['warnings'].append(f"Feuille {ratio_sheet}: en-tête non reconnu.")
        else:
            source_name = f'xlsx:{ratio_sheet}'
            if replace_source:
                await db.execute(delete(ChiffrageRatioReference).where(ChiffrageRatioReference.source_name == source_name))
            seen = set()
            for idx, row in enumerate(ws.iter_rows(min_row=hr+1, values_only=True), start=hr+1):
                if not row or all(v is None or str(v).strip()=='' for v in row):
                    continue
                code = _to_text(_gv(row, hm, 'code'))
                label = _to_text(_gv(row, hm, 'ratio', 'designation', 'libelle', 'label', 'description'))
                if not code and not label:
                    continue
                # skip section header rows like A0000-000 with no useful value
                unit = _to_text(_gv(row, hm, 'unite', 'udm', 'unit', 'unit�'))
                value = _to_decimal(_gv(row, hm, 'pu ratio', 'rate', 'valeur', 'prix', 'pu', 'montant', 'amount'))
                article = _to_text(_gv(row, hm, 'article'))
                qty = _to_decimal(_gv(row, hm, 'quantite unitaire', 'quantite'))
                article_unit = _to_text(_gv(row, hm, 'unite article'))
                pu_article = _to_decimal(_gv(row, hm, 'pu article'))
                key = (source_name, code or '', label or '', str(value or ''), article or '', str(idx))
                if key in seen:
                    continue
                seen.add(key)
                db.add(ChiffrageRatioReference(
                    source_name=source_name,
                    code=code or (label[:80] if label else f'ROW-{idx}'),
                    label=label,
                    unit_code=unit,
                    typology_scope=None,
                    value=value,
                    currency_code='EUR',
                    metadata_json={
                        'sheet': ratio_sheet,
                        'row_number': idx,
                        'article': article,
                        'quantity': str(qty) if qty is not None else None,
                        'article_unit': article_unit,
                        'pu_article': str(pu_article) if pu_article is not None else None,
                        'raw': [(_to_text(v) if v is not None else None) for v in list(row)[:20]],
                    },
                ))
                imported['ratios'] += 1

    if article_sheet:
        ws = wb[article_sheet]
        hr, hm, _ = _find_header(ws, [["code"], ["designation", "libelle", "label"]])
        if not hr:
            imported['warnings'].append(f"Feuille {article_sheet}: en-tête non reconnu.")
        else:
            source_name = f'xlsx:{article_sheet}'
            if replace_source:
                await db.execute(delete(ChiffrageArticleReference).where(ChiffrageArticleReference.source_name == source_name))
            seen = set()
            # detect territory price columns
            header_vals = [_norm(c.value) for c in next(ws.iter_rows(min_row=hr, max_row=hr))]
            territory_cols = []
            for idx, hv in enumerate(header_vals):
                if hv.startswith('pu-') or hv.startswith('pu '):
                    territory_cols.append((idx, hv.replace('pu-','').replace('pu ','').upper()))
            for idx, row in enumerate(ws.iter_rows(min_row=hr+1, values_only=True), start=hr+1):
                if not row or all(v is None or str(v).strip()=='' for v in row):
                    continue
                code = _to_text(_gv(row, hm, 'code', 'code article'))
                label = _to_text(_gv(row, hm, 'designation article', 'designation', 'libelle', 'label', 'description'))
                if not code and not label:
                    continue
                category = _to_text(_gv(row, hm, 'categorie', 'category'))
                unit = _to_text(_gv(row, hm, 'unite', 'udm', 'unit'))
                price = _to_decimal(_gv(row, hm, 'pu-fra', 'prix', 'price', 'pu', 'montant'))
                territory_prices = {}
                for col_idx, terr in territory_cols:
                    val = _to_decimal(row[col_idx]) if col_idx < len(row) else None
                    if val is not None:
                        territory_prices[terr] = str(val)
                dedupe_key = (source_name, code or '', label or '', str(price or ''), str(idx))
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                db.add(ChiffrageArticleReference(
                    source_name=source_name,
                    code=code or (label[:80] if label else f'ROW-{idx}'),
                    label=label,
                    unit_code=unit,
                    territory='FRA' if price is not None else (next(iter(territory_prices.keys()), None)),
                    price=price,
                    currency_code='EUR',
                    metadata_json={
                        'sheet': article_sheet,
                        'row_number': idx,
                        'category': category,
                        'territory_prices': territory_prices,
                        'raw': [(_to_text(v) if v is not None else None) for v in list(row)[:20]],
                    },
                ))
                imported['articles'] += 1

    await db.commit()
    return imported


# --- Lot 8: matching / proposals ---

from sqlalchemy import select
from app.models.chiffrage import (
    ChiffrageLine, ChiffrageVersion, ChiffrageProject, ChiffrageReferenceMatch,
    ChiffrageRatioReference, ChiffrageArticleReference,
)
from datetime import datetime, timezone


def _norm_text(v):
    return str(v or '').strip().lower()


async def suggest_reference_matches(db: AsyncSession, *, version_id: int, limit: int = 200):
    version = (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == version_id))).scalar_one_or_none()
    if not version:
        raise ValueError("Version introuvable")
    project = (await db.execute(select(ChiffrageProject).where(ChiffrageProject.id == version.project_id))).scalar_one_or_none()
    lines = list((await db.execute(select(ChiffrageLine).where(ChiffrageLine.version_id == version_id, ChiffrageLine.level == 5).order_by(ChiffrageLine.sort_order.asc()).limit(limit))).scalars().all())
    ratios = list((await db.execute(select(ChiffrageRatioReference))).scalars().all())
    articles = list((await db.execute(select(ChiffrageArticleReference))).scalars().all())
    existing = list((await db.execute(select(ChiffrageReferenceMatch).where(ChiffrageReferenceMatch.version_id == version_id, ChiffrageReferenceMatch.status.in_(["proposed","confirmed"])))).scalars().all())
    existing_keys = {(m.line_id, m.ref_type, m.ref_id) for m in existing}

    # indexes
    ratios_by_code = {}
    for r in ratios:
        ratios_by_code.setdefault(_norm_text(r.code), []).append(r)
    articles_by_code = {}
    for a in articles:
        articles_by_code.setdefault(_norm_text(a.code), []).append(a)

    proposals = []
    for line in lines:
        line_code = _norm_text(line.ratio_code)
        line_label = _norm_text(line.label)
        line_unit = _norm_text(line.unit_code)
        # ratio candidates
        candidates = []
        if line_code and line_code in ratios_by_code:
            for ref in ratios_by_code[line_code]:
                reason = [f"Code ratio exact: {line.ratio_code} == {ref.code}"]
                confidence = "high"
                checks = {"unit_match": None, "value_match": None}
                if line_unit and ref.unit_code:
                    checks["unit_match"] = _norm_text(ref.unit_code) == line_unit
                    reason.append(f"Unité ref={ref.unit_code} / ligne={line.unit_code} {'OK' if checks['unit_match'] else 'DIFFÉRENTE'}")
                    if not checks["unit_match"]:
                        confidence = "medium"
                if ref.value is not None and line.unit_cost is not None:
                    try:
                        delta = abs(Decimal(str(line.unit_cost)) - Decimal(str(ref.value)))
                        checks["value_match"] = str(delta)
                        reason.append(f"PU ligne={line.unit_cost} / ref={ref.value} (delta={delta})")
                    except Exception:
                        pass
                candidates.append({
                    "ref_type": "ratio", "ref_id": ref.id, "ref_code": ref.code, "ref_label": ref.label,
                    "ref_unit": ref.unit_code, "ref_value": str(ref.value) if ref.value is not None else None,
                    "ref_currency": ref.currency_code, "confidence": confidence,
                    "reason": " ; ".join(reason), "checks": checks,
                })
        # article candidates by code inside ratio_code? sometimes article code appears in label not code; be conservative
        if line_code and line_code in articles_by_code:
            for ref in articles_by_code[line_code]:
                reason = [f"Code article exact: {line.ratio_code} == {ref.code}"]
                confidence = "medium"
                checks = {"unit_match": None, "territory": ref.territory}
                if line_unit and ref.unit_code:
                    checks["unit_match"] = _norm_text(ref.unit_code) == line_unit
                    reason.append(f"Unité ref={ref.unit_code} / ligne={line.unit_code} {'OK' if checks['unit_match'] else 'DIFFÉRENTE'}")
                if ref.price is not None and line.unit_cost is not None:
                    try:
                        delta = abs(Decimal(str(line.unit_cost)) - Decimal(str(ref.price)))
                        reason.append(f"PU ligne={line.unit_cost} / ref={ref.price} (delta={delta})")
                    except Exception:
                        pass
                candidates.append({
                    "ref_type": "article", "ref_id": ref.id, "ref_code": ref.code, "ref_label": ref.label,
                    "ref_unit": ref.unit_code, "ref_value": str(ref.price) if ref.price is not None else None,
                    "ref_currency": ref.currency_code, "confidence": confidence,
                    "reason": " ; ".join(reason), "checks": checks,
                })
        # label fallback (low confidence) only when no code candidate
        if not candidates and line_label:
            for ref in ratios:
                rl = _norm_text(ref.label)
                if rl and (rl == line_label or (len(rl) > 8 and rl in line_label)):
                    candidates.append({
                        "ref_type": "ratio", "ref_id": ref.id, "ref_code": ref.code, "ref_label": ref.label,
                        "ref_unit": ref.unit_code, "ref_value": str(ref.value) if ref.value is not None else None,
                        "ref_currency": ref.currency_code, "confidence": "low",
                        "reason": f"Libellé proche (fallback prudent): '{ref.label}'",
                        "checks": {"unit_match": (_norm_text(ref.unit_code)==line_unit) if (line_unit and ref.unit_code) else None},
                    })
                    if len(candidates) >= 3: break

        if candidates:
            # mark ambiguity
            high = [c for c in candidates if c['confidence']=='high']
            ambiguous = len(high) > 1 or (len(candidates) > 1 and len(high) == 0)
            for c in candidates:
                key = (line.id, c['ref_type'], c['ref_id'])
                c['already_linked'] = key in existing_keys
                c['ambiguous'] = ambiguous
            proposals.append({
                "line_id": line.id,
                "row_index": line.sort_order,
                "line_label": line.label,
                "line_code": line.ratio_code,
                "line_unit": line.unit_code,
                "line_unit_cost": str(line.unit_cost) if line.unit_cost is not None else None,
                "line_amount": str(line.amount_excl_inflation) if line.amount_excl_inflation is not None else None,
                "candidates": candidates[:5],
                "ambiguous": ambiguous,
            })
    return {
        "version_id": version_id,
        "project_id": version.project_id,
        "project_name": project.name if project else None,
        "lines_scanned": len(lines),
        "proposals": proposals,
        "total_proposals": len(proposals),
    }


async def create_reference_match(db: AsyncSession, *, version_id: int, line_id: int, ref_type: str, ref_id: int, user=None, note: str | None = None):
    version = (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == version_id))).scalar_one_or_none()
    if not version:
        raise ValueError("Version introuvable")
    line = (await db.execute(select(ChiffrageLine).where(ChiffrageLine.id == line_id, ChiffrageLine.version_id == version_id))).scalar_one_or_none()
    if not line:
        raise ValueError("Ligne introuvable pour cette version")
    if ref_type not in {"ratio","article"}:
        raise ValueError("ref_type invalide")
    if ref_type == "ratio":
        ref = (await db.execute(select(ChiffrageRatioReference).where(ChiffrageRatioReference.id == ref_id))).scalar_one_or_none()
    else:
        ref = (await db.execute(select(ChiffrageArticleReference).where(ChiffrageArticleReference.id == ref_id))).scalar_one_or_none()
    if not ref:
        raise ValueError("Référence introuvable")
    # prevent duplicate active link
    existing = (await db.execute(select(ChiffrageReferenceMatch).where(ChiffrageReferenceMatch.line_id == line_id, ChiffrageReferenceMatch.ref_type == ref_type, ChiffrageReferenceMatch.ref_id == ref_id, ChiffrageReferenceMatch.status.in_(["proposed","confirmed"])))).scalar_one_or_none()
    if existing:
        return existing
    ref_code = getattr(ref, 'code', None)
    ref_label = getattr(ref, 'label', None)
    # confidence
    confidence = "medium"
    reason_parts = [f"Proposition manuelle/assistée sur code={line.ratio_code}"]
    if _norm_text(ref_code) and _norm_text(ref_code) == _norm_text(line.ratio_code):
        confidence = "high"
        reason_parts.append("Code exact")
    line_unit = _norm_text(line.unit_code)
    ref_unit = _norm_text(getattr(ref, 'unit_code', None))
    if line_unit and ref_unit:
        reason_parts.append(f"Unité {'OK' if line_unit==ref_unit else 'différente'} ({line.unit_code} vs {getattr(ref,'unit_code',None)})")
        if line_unit != ref_unit and confidence == "high":
            confidence = "medium"
    m = ChiffrageReferenceMatch(
        project_id=version.project_id,
        version_id=version_id,
        line_id=line_id,
        ref_type=ref_type,
        ref_id=ref_id,
        ref_code=ref_code,
        ref_label=ref_label,
        confidence=confidence,
        reason=" ; ".join(reason_parts),
        status="proposed",
        proposed_by_id=getattr(user, 'id', None),
        note=note,
        metadata_json={
            "line_code": line.ratio_code,
            "line_label": line.label,
            "line_unit": line.unit_code,
            "line_unit_cost": str(line.unit_cost) if line.unit_cost is not None else None,
            "ref_unit": getattr(ref,'unit_code',None),
            "ref_value": str(getattr(ref,'value', None) if ref_type=='ratio' else getattr(ref,'price',None)) if (getattr(ref,'value', None) if ref_type=='ratio' else getattr(ref,'price',None)) is not None else None,
            "ref_currency": getattr(ref,'currency_code',None),
            "ref_territory": getattr(ref,'territory',None),
        },
    )
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return m


async def list_reference_matches(db: AsyncSession, *, version_id: int):
    rows = list((await db.execute(select(ChiffrageReferenceMatch).where(ChiffrageReferenceMatch.version_id == version_id).order_by(ChiffrageReferenceMatch.created_at.desc(), ChiffrageReferenceMatch.id.desc()))).scalars().all())
    return rows


async def set_reference_match_status(db: AsyncSession, *, match_id: int, status: str, user=None, note: str | None = None):
    m = (await db.execute(select(ChiffrageReferenceMatch).where(ChiffrageReferenceMatch.id == match_id))).scalar_one_or_none()
    if not m:
        raise ValueError("Rapprochement introuvable")
    if status == 'confirmed':
        if m.status not in {'proposed'}:
            raise ValueError("Seule une proposition peut être confirmée")
        m.status = 'confirmed'
        m.confirmed_by_id = getattr(user,'id',None)
        m.confirmed_at = datetime.now(timezone.utc)
    elif status == 'rejected':
        if m.status not in {'proposed'}:
            raise ValueError("Seule une proposition peut être refusée")
        m.status = 'rejected'
    elif status == 'reverted':
        if m.status != 'confirmed':
            raise ValueError("Seul un rapprochement confirmé peut être annulé")
        m.status = 'reverted'
        m.reverted_by_id = getattr(user,'id',None)
        m.reverted_at = datetime.now(timezone.utc)
    else:
        raise ValueError("Statut invalide")
    if note:
        m.note = ((m.note + "\n") if m.note else "") + note
    await db.commit()
    await db.refresh(m)
    return m
