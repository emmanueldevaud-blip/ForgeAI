r"""Import 3 race references (Bourbon 2025, GTA 2026, UTPMA 2027) into ForgeAI Sport.

Safe by default: dry-run unless --apply is passed.
Uses an explicit SQLite DB path (--db). Does NOT touch .env or prod.
Idempotent by source_key stored in metadata_json.

Usage:
  uv run --frozen python scripts/import_race_references_2025_2027.py --db C:\path\to\db.sqlite --dry-run
  uv run --frozen python scripts/import_race_references_2025_2027.py --db C:\path\to\db.sqlite --apply
"""
from __future__ import annotations

import argparse
import asyncio
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.session import Base
from app.models.sport import Checkpoint, RaceStrategy, Roadbook, SportAthlete, SportGoal
from app.models.user import User  # noqa: F401
from app.services.strategy_service import StrategyService

ROOT = Path(__file__).resolve().parents[1]

def _f(v: Any) -> float | None:
    if v is None or isinstance(v, bool): return None
    try: return float(v)
    except Exception: return None

def _s(v: Any) -> str | None:
    if v is None: return None
    s = str(v).strip(); return s or None

def _minutes_from_time(v: Any) -> float | None:
    if v is None: return None
    if hasattr(v, "hour") and hasattr(v, "minute"):
        return v.hour * 60 + v.minute + getattr(v, "second", 0) / 60
    if isinstance(v, (int, float)) and 0 <= float(v) < 10:
        return float(v) * 24 * 60
    return None

SUMMARY_NAMES = {'moyenne','total','totaux','resume','résumé'}

def read_bourbon(path: Path) -> dict[str, Any]:
    wb = load_workbook(path, data_only=True); ws = wb[wb.sheetnames[0]]
    headers = []
    for c in range(2, ws.max_column + 1):
        name = _s(ws.cell(1, c).value)
        if name and name.strip().lower() not in SUMMARY_NAMES:
            headers.append((c, name))
    rows: dict[str, list[Any]] = {}
    for r in range(1, ws.max_row + 1):
        label = _s(ws.cell(r, 1).value)
        if label: rows[label.lower()] = [ws.cell(r, c).value for c, _ in headers]
    def row(label: str):
        name_l = label.lower().strip()
        for k,v in rows.items():
            if k.strip() == name_l: return v
        for k,v in rows.items():
            if name_l in k: return v
        return [None]*len(headers)
    checkpoints=[]; prev_km=prev_dplus=prev_dminus=0.0
    for i, (_, name) in enumerate(headers):
        km_cum=_f(row('km cumul')[i]) if i < len(row('km cumul')) else None
        dplus_cum=_f(row('d+ cumul')[i]) if i < len(row('d+ cumul')) else None
        dminus_cum=_f(row('d- cumul')[i]) if i < len(row('d- cumul')) else None
        km_seg=_f(row('km')[i]) if i < len(row('km')) else None
        dplus_seg=_f(row('d+')[i]) if i < len(row('d+')) else None
        dminus_seg=_f(row('d-')[i]) if i < len(row('d-')) else None
        if km_cum is None and km_seg is not None: km_cum = prev_km + km_seg
        if dplus_cum is None and dplus_seg is not None: dplus_cum = prev_dplus + dplus_seg
        if dminus_cum is None and dminus_seg is not None: dminus_cum = prev_dminus + dminus_seg
        rav=row('ravitaillement'); assist=row('assitance perso'); cumt=row('temps cumul')
        checkpoints.append({
            'nom': name, 'ord_idx': i,
            'km_cumule': km_cum, 'km_depuis_precedent': km_seg,
            'dplus_depuis_precedent': dplus_seg, 'dminus_depuis_precedent': dminus_seg,
            'has_ravitaillement': str(rav[i]).strip().lower()=='oui' if i < len(rav) and rav[i] is not None else False,
            'assistance_personnelle_autorisee': str(assist[i]).strip().lower()=='oui' if i < len(assist) and assist[i] is not None else False,
            'cum_time_min': _minutes_from_time(cumt[i]) if i < len(cumt) else None,
        })
        prev_km = km_cum if km_cum is not None else prev_km
        prev_dplus = dplus_cum if dplus_cum is not None else prev_dplus
        prev_dminus = dminus_cum if dminus_cum is not None else prev_dminus
    return {'name':'Grand Raid de la Réunion - Bourbon (Semi-Raid)', 'source':'BOURBON.xlsx#Feuil1', 'checkpoints': checkpoints}

def read_gta_utpma(path: Path, *, course_name: str, source_name: str) -> dict[str, Any]:
    wb = load_workbook(path, data_only=True); ws = wb[wb.sheetnames[0]]
    blocks=[]
    for r in range(1, ws.max_row+1):
        label=_s(ws.cell(r,1).value)
        if label and label.upper().startswith('OBJECTIF'): blocks.append((r,label))
    scenarios=[]
    for start_row,label in blocks:
        header_row=start_row+1
        cols=[]
        for c in range(2, ws.max_column+1):
            h=_s(ws.cell(header_row,c).value)
            if h and h.strip().lower() not in SUMMARY_NAMES: cols.append((c,h))
        values={}
        for rr in range(header_row, min(header_row+25, ws.max_row+1)):
            l=_s(ws.cell(rr,1).value)
            if l: values[l.lower()] = [ws.cell(rr,c).value for c,_ in cols]
        def row(name:str):
            name_l = name.lower().strip()
            # exact first
            for k,v in values.items():
                if k.strip() == name_l: return v
            # prefix/contains fallback
            for k,v in values.items():
                if name_l in k: return v
            return [None]*len(cols)
        checkpoints=[]; prev_km=prev_dplus=prev_dminus=0.0
        for i,(_, cp_name) in enumerate(cols):
            km_cum=_f(row('km cumul')[i]) if i < len(row('km cumul')) else None
            dplus_cum=_f(row('d+ cumul')[i]) if i < len(row('d+ cumul')) else None
            dminus_cum=_f(row('d- cumul')[i]) if i < len(row('d- cumul')) else None
            km_seg=_f(row('km')[i]) if i < len(row('km')) else None
            dplus_seg=_f(row('d+')[i]) if i < len(row('d+')) else None
            dminus_seg=_f(row('d-')[i]) if i < len(row('d-')) else None
            if km_cum is None and km_seg is not None: km_cum = prev_km + km_seg
            if dplus_cum is None and dplus_seg is not None: dplus_cum = prev_dplus + dplus_seg
            if dminus_cum is None and dminus_seg is not None: dminus_cum = prev_dminus + dminus_seg
            is_placeholder = (km_seg is not None and abs(km_seg - 0.1) < 0.02 and (dplus_seg or 0) <= 0.11 and (dminus_seg or 0) <= 0.11 and not cp_name.lower().startswith(('p','arriv','d�part','depart','aurillac','aubusson')))
            if is_placeholder:
                prev_km = km_cum if km_cum is not None else prev_km
                prev_dplus = dplus_cum if dplus_cum is not None else prev_dplus
                prev_dminus = dminus_cum if dminus_cum is not None else prev_dminus
                continue
            rav=row('ravitaillement'); assist=row('assitance perso'); cumt=row('temps cumul')
            checkpoints.append({'nom':cp_name,'ord_idx':len(checkpoints),'km_cumule':km_cum,'km_depuis_precedent':km_seg,'dplus_depuis_precedent':dplus_seg,'dminus_depuis_precedent':dminus_seg,'has_ravitaillement':str(rav[i]).strip().lower()=='oui' if i < len(rav) and rav[i] is not None else False,'assistance_personnelle_autorisee':str(assist[i]).strip().lower()=='oui' if i < len(assist) and assist[i] is not None else False,'cum_time_min':_minutes_from_time(cumt[i]) if i < len(cumt) else None})
            prev_km = km_cum if km_cum is not None else prev_km
            prev_dplus = dplus_cum if dplus_cum is not None else prev_dplus
            prev_dminus = dminus_cum if dminus_cum is not None else prev_dminus
        scenarios.append({'label':label,'source_block_row':start_row,'checkpoints':checkpoints})
    # collect nutrition/aid rows for provenance
    nutrition_rows=[]
    for rr in range(1, ws.max_row+1):
        l=_s(ws.cell(rr,1).value)
        if l and l.lower() in ('ravitaillement','assitance perso','besoin nutrition','eau (ml)','glucide (gr)','sodium (gr)'):
            nutrition_rows.append(l)
    return {'name':course_name,'source':source_name,'scenarios':scenarios,'nutrition_rows_present':sorted(set(nutrition_rows))}

async def ensure_athlete(session) -> SportAthlete:
    res = await session.execute(select(SportAthlete).order_by(SportAthlete.id.asc()))
    athlete = res.scalars().first()
    if athlete: return athlete
    athlete = SportAthlete(display_name='Athlete ForgeAI')
    session.add(athlete); await session.flush(); return athlete

async def upsert_goal(session, athlete_id:int, spec:dict) -> tuple[SportGoal,bool]:
    source_key = spec['metadata_json']['source_key']
    res = await session.execute(select(SportGoal).where(SportGoal.athlete_id==athlete_id))
    for g in res.scalars().all():
        if (g.metadata_json or {}).get('source_key') == source_key:
            return g, False
    g = SportGoal(athlete_id=athlete_id, **spec)
    session.add(g); await session.flush(); return g, True

async def upsert_roadbook(session, athlete_id:int, goal_id:int, spec:dict) -> tuple[Roadbook,bool]:
    source_key = spec.pop('reference_source_key')
    res = await session.execute(select(Roadbook).where(Roadbook.athlete_id==athlete_id))
    for rb in res.scalars().all():
        notes = rb.calculation_notes or ''
        if f'source_key={source_key}' in notes:
            # keep link to goal if missing
            if rb.goal_id is None and goal_id is not None:
                rb.goal_id = goal_id
            return rb, False
    notes = (spec.pop('calculation_notes','') or '')
    notes = (notes + f"\nsource_key={source_key}").strip()
    rb = Roadbook(athlete_id=athlete_id, goal_id=goal_id, calculation_notes=notes, **spec)
    session.add(rb); await session.flush(); return rb, True

async def replace_checkpoints(session, roadbook_id:int, checkpoints:list[dict]):
    res = await session.execute(select(Checkpoint).where(Checkpoint.roadbook_id==roadbook_id).order_by(Checkpoint.ord_idx, Checkpoint.id))
    existing = list(res.scalars().all())
    if existing:
        return False
    for cp in checkpoints:
        session.add(Checkpoint(roadbook_id=roadbook_id, **cp))
    await session.flush(); return True

def _strategy_params(name:str, target_min: float|None):
    # simple explicit presets; engine will compute actuals
    presets = {
        'prudent': dict(pace_multiplier=1.08, fatigue_base_pct_per_hour=2.0, fatigue_dplus_pct_per_1000m=1.5, night_slowdown_pct=8.0, walk_grade_up_pct_threshold=12.0, walk_speed_kmh=4.2, stop_multiplier=1.2),
        'equilibre': dict(pace_multiplier=1.0, fatigue_base_pct_per_hour=1.5, fatigue_dplus_pct_per_1000m=1.0, night_slowdown_pct=5.0, walk_grade_up_pct_threshold=15.0, walk_speed_kmh=4.5, stop_multiplier=1.0),
        'ambitieux': dict(pace_multiplier=0.94, fatigue_base_pct_per_hour=1.0, fatigue_dplus_pct_per_1000m=0.7, night_slowdown_pct=3.0, walk_grade_up_pct_threshold=18.0, walk_speed_kmh=4.8, stop_multiplier=0.85),
    }
    p = presets[name].copy(); p['target_finish_min']=target_min; return p

async def ensure_strategies(session, roadbook:Roadbook, *, selected:str, targets:dict[str,float|None], source_note:str):
    res = await session.execute(select(RaceStrategy).where(RaceStrategy.roadbook_id==roadbook.id))
    existing = list(res.scalars().all())
    by = {s.scenario_type:s for s in existing}
    created=[]
    for name in ['prudent','equilibre','ambitieux']:
        if name in by: continue
        params=_strategy_params(name, targets.get(name))
        st = RaceStrategy(roadbook_id=roadbook.id, nom=name, description=f'Scénario {name} ({source_note})', scenario_type=name,
            is_selected=(name==selected), actif=True, pace_multiplier=params['pace_multiplier'], fatigue_base_pct_per_hour=params['fatigue_base_pct_per_hour'],
            fatigue_dplus_pct_per_1000m=params['fatigue_dplus_pct_per_1000m'], night_slowdown_pct=params['night_slowdown_pct'], walk_grade_up_pct_threshold=params['walk_grade_up_pct_threshold'],
            walk_speed_kmh=params['walk_speed_kmh'], stop_multiplier=params['stop_multiplier'], target_finish_min=params['target_finish_min'],
            parameters_json=params)
        session.add(st); created.append(name)
    if existing and not any(s.is_selected for s in existing):
        for s in existing:
            if s.scenario_type==selected: s.is_selected=True; break
    await session.flush(); return created

def _mask_db_url(url: str) -> str:
    if '://' in url and '@' in url:
        prefix = url.split('://', 1)[0] + '://'
        rest = url.split('@', 1)[1]
        return prefix + '***@' + rest
    return url


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True, help='SQLite file path OR full SQLAlchemy async URL (e.g. mysql+asyncmy://...)')
    ap.add_argument('--apply', action='store_true', help='Actually write data')
    ap.add_argument('--dry-run', action='store_true', help='Do not commit (default behavior without --apply)')
    args = ap.parse_args()
    db_arg = args.db
    if '://' in db_arg:
        db_url = db_arg
        is_sqlite = db_url.startswith('sqlite')
        db_label = _mask_db_url(db_url)
    else:
        db_path = Path(db_arg)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db_url = f'sqlite+aiosqlite:///{db_path.as_posix()}'
        is_sqlite = True
        db_label = str(db_path)
    engine = create_async_engine(db_url, future=True)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    if is_sqlite:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    bourbon = read_bourbon(ROOT/'BOURBON.xlsx')
    gta = read_gta_utpma(ROOT/'GTA.xlsx', course_name='Grand Trail des Templiers', source_name='GTA.xlsx#Feuil1')
    utpma = read_gta_utpma(ROOT/'UTPMA.xlsx', course_name='UTPMA', source_name='UTPMA.xlsx#Feuil1')

    report = []
    async with Session() as session:
        athlete = await ensure_athlete(session)
        # Bourbon 2025 (historique terminé)
        b_goal_spec = dict(name='Bourbon (Semi-Raid) 2025', goal_type='race', target_date=date(2025,10,24), status='done', priority='A', race_type='ultra_trail', distance_km=round(max((c['km_cumule'] or 0) for c in bourbon['checkpoints']),2), elevation_gain_m=round(max((c.get('dplus_depuis_precedent') or 0) for c in bourbon['checkpoints']) if False else sum((c.get('dplus_depuis_precedent') or 0) for c in bourbon['checkpoints']),1), season_year=2025, objective_kind='historical_reference', is_locked=True,
            metadata_json={'source_key':'race-ref:bourbon-2025','provenance':['BOURBON.xlsx (plan/nutrition historique)'],'history':'finished','actual_result':{'status':'finished','source':'reference Excel (pas de chrono réel importé dans le fichier)'}})
        b_goal, b_goal_created = await upsert_goal(session, athlete.id, b_goal_spec)
        b_rb, b_rb_created = await upsert_roadbook(session, athlete.id, b_goal.id, dict(nom_course=bourbon['name'], distance_totale_km=b_goal_spec['distance_km'], dplus_totaux_m=b_goal_spec['elevation_gain_m'], status='archived', reference_source='excel_bourbon', calculation_notes='Historique Bourbon 2025. Source plan/nutrition: BOURBON.xlsx. Aucun temps réel inventé.', reference_source_key='race-ref:bourbon-2025'))
        b_cp_created = await replace_checkpoints(session, b_rb.id, bourbon['checkpoints'])
        b_strats = await ensure_strategies(session, b_rb, selected='equilibre', targets={'prudent':None,'equilibre':None,'ambitieux':None}, source_note='référence historique Bourbon 2025')
        report.append({'race':'Bourbon 2025','goal_id':b_goal.id,'goal_created':b_goal_created,'roadbook_id':b_rb.id,'roadbook_created':b_rb_created,'checkpoints_created':b_cp_created,'strategies_created':b_strats,'source':bourbon['source']})

        # GTA 2026 (historique terminé, résultat réel connu)
        gta_main = gta['scenarios'][0] if gta['scenarios'] else {'checkpoints':[]}
        gta_distance = 130.0
        gta_dplus = 5300.0
        gta_goal_spec = dict(name='Grand Trail des Templiers 2026', goal_type='race', target_date=date(2026,10,25), status='done', priority='A', race_type='ultra_trail', distance_km=gta_distance, elevation_gain_m=gta_dplus, season_year=2026, objective_kind='historical_result', is_locked=True,
            metadata_json={'source_key':'race-ref:gta-2026','provenance':['GTA.xlsx (plan principal/secondaire)','Résultat réel fourni par utilisateur (chat)'],'history':'finished','actual_result':{'status':'finished','distance_km':130.0,'dplus_m':5300.0,'finish_time':'19:37:00','finish_time_minutes':1177,'source':'résultat réel utilisateur (Garmin mentionné, données brutes non importées dans le repo)'}})
        g_goal, g_goal_created = await upsert_goal(session, athlete.id, gta_goal_spec)
        g_rb, g_rb_created = await upsert_roadbook(session, athlete.id, g_goal.id, dict(nom_course='Grand Trail des Templiers (GTA) 2026', distance_totale_km=gta_distance, dplus_totaux_m=gta_dplus, status='archived', reference_source='excel_gta+user_result', calculation_notes='Historique GTA 2026. Résultat réel: 130 km, 5300 m D+, 19h37 (source utilisateur/Garmin mentionné). Plan segments/nutrition: GTA.xlsx. Aucune donnée Garmin brute inventée.', reference_source_key='race-ref:gta-2026'))
        g_cp_created = await replace_checkpoints(session, g_rb.id, gta_main['checkpoints'])
        # 3 scenarios: prudent/équilibre/ambitieux; map principal/secondary as targets when available
        main_min = None; sec_min=None
        if gta['scenarios']:
            cps=gta['scenarios'][0]['checkpoints']; main_min=cps[-1]['cum_time_min'] if cps and cps[-1].get('cum_time_min') else None
        if len(gta['scenarios'])>1:
            cps=gta['scenarios'][1]['checkpoints']; sec_min=cps[-1]['cum_time_min'] if cps and cps[-1].get('cum_time_min') else None
        g_strats = await ensure_strategies(session, g_rb, selected='equilibre', targets={'prudent':sec_min,'equilibre':main_min or 1177.0,'ambitieux':None}, source_note='GTA 2026 plan Excel + résultat réel 19h37')
        report.append({'race':'GTA 2026','goal_id':g_goal.id,'goal_created':g_goal_created,'roadbook_id':g_rb.id,'roadbook_created':g_rb_created,'checkpoints_created':g_cp_created,'strategies_created':g_strats,'source':gta['source'],'real_result':'130km / 5300m D+ / 19h37 (utilisateur)'})

        # UTPMA 2027 (objectif futur actif prioritaire)
        ut_main = utpma['scenarios'][0] if utpma['scenarios'] else {'checkpoints':[]}
        ut_distance = round(max((c['km_cumule'] or 0) for c in ut_main['checkpoints']),2) if ut_main['checkpoints'] else None
        ut_dplus = round(sum((c.get('dplus_depuis_precedent') or 0) for c in ut_main['checkpoints']),1) if ut_main['checkpoints'] else None
        ut_goal_spec = dict(name='UTPMA 2027', goal_type='race', target_date=date(2027,5,15), status='active', priority='A', race_type='ultra_trail', distance_km=round(ut_distance,2) if ut_distance else None, elevation_gain_m=ut_dplus, season_year=2027, objective_kind='primary_target', is_locked=False,
            metadata_json={'source_key':'race-ref:utpma-2027','provenance':['UTPMA.xlsx (plan principal/secondaire, structure partielle)'],'history':'future_target','notes':'Objectif futur prioritaire. Données Excel partielles: checkpoints P1/P2/arrivée importés; micro-segments 0.1km placeholders ignorés. Barrières/temps réels à compléter.'})
        u_goal, u_goal_created = await upsert_goal(session, athlete.id, ut_goal_spec)
        u_rb, u_rb_created = await upsert_roadbook(session, athlete.id, u_goal.id, dict(nom_course='UTPMA 2027', distance_totale_km=ut_goal_spec['distance_km'], dplus_totaux_m=ut_goal_spec['elevation_gain_m'], status='draft', reference_source='excel_utpma', calculation_notes='Objectif futur UTPMA 2027. Source: UTPMA.xlsx (partiel). Checkpoints importés depuis lignes significatives; placeholders 0.1km exclus; barrières/arrêts à compléter.', reference_source_key='race-ref:utpma-2027'))
        u_cp_created = await replace_checkpoints(session, u_rb.id, ut_main['checkpoints'])
        main_min = ut_main['checkpoints'][-1]['cum_time_min'] if ut_main.get('checkpoints') and ut_main['checkpoints'][-1].get('cum_time_min') else None
        sec_min = None
        if len(utpma['scenarios'])>1:
            cps=utpma['scenarios'][1]['checkpoints']; sec_min=cps[-1]['cum_time_min'] if cps and cps[-1].get('cum_time_min') else None
        u_strats = await ensure_strategies(session, u_rb, selected='equilibre', targets={'prudent':sec_min,'equilibre':main_min,'ambitieux':None}, source_note='UTPMA 2027 plan Excel (partiel)')
        # ensure 3 strategies exist (explicit requirement)
        res = await session.execute(select(RaceStrategy).where(RaceStrategy.roadbook_id==u_rb.id))
        st_count = len(list(res.scalars().all()))
        report.append({'race':'UTPMA 2027','goal_id':u_goal.id,'goal_created':u_goal_created,'roadbook_id':u_rb.id,'roadbook_created':u_rb_created,'checkpoints_created':u_cp_created,'strategies_created':u_strats,'strategies_total':st_count,'source':utpma['source'],'note':'données Excel partielles; pas d\'invention'})

        athlete_id = athlete.id
        if args.apply and not args.dry_run:
            await session.commit()
            committed=True
        else:
            await session.rollback()
            committed=False
    await engine.dispose()
    print(json.dumps({'committed':committed,'db':db_label,'athlete_id':athlete_id,'report':report}, ensure_ascii=False, indent=2, default=str))

if __name__ == '__main__':
    asyncio.run(main())
