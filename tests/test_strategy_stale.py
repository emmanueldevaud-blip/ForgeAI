
import asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import select

from app.db.session import Base
import app.models  # noqa
from app.models.sport import SportAthlete, SportGoal, Roadbook, Checkpoint, RaceStrategy
from app.services.strategy_service import StrategyService


async def _setup():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    db = Session()
    athlete = SportAthlete(user_id=1)
    db.add(athlete); await db.flush()
    goal = SportGoal(athlete_id=athlete.id, name='UTPMA', goal_type='race', target_date=None, distance_km=105, elevation_gain_m=4800, priority='A', status='active')
    db.add(goal); await db.flush()
    rb = Roadbook(athlete_id=athlete.id, goal_id=goal.id, nom_course='UTPMA 2027', distance_totale_km=105, dplus_totaux_m=4800, dminus_totaux_m=4800,
                  date_heure_depart=datetime(2027,5,1,4,0,tzinfo=timezone.utc), objectif_chrono='24h', status='draft')
    db.add(rb); await db.flush()
    cps = [
        Checkpoint(roadbook_id=rb.id, nom='Depart', km_cumule=0, km_depuis_precedent=0, dplus_depuis_precedent=0, dminus_depuis_precedent=0, ord_idx=0),
        Checkpoint(roadbook_id=rb.id, nom='P1', km_cumule=25, km_depuis_precedent=25, dplus_depuis_precedent=1200, dminus_depuis_precedent=800, ord_idx=1, has_ravitaillement=True, temps_arret_prevu_min=5),
        Checkpoint(roadbook_id=rb.id, nom='P2', km_cumule=60, km_depuis_precedent=35, dplus_depuis_precedent=1800, dminus_depuis_precedent=1500, ord_idx=2, has_ravitaillement=True, temps_arret_prevu_min=8, barrier_time_min_from_start=900),
        Checkpoint(roadbook_id=rb.id, nom='Arrivee', km_cumule=105, km_depuis_precedent=45, dplus_depuis_precedent=1800, dminus_depuis_precedent=2500, ord_idx=3),
    ]
    for c in cps: db.add(c)
    await db.commit()
    return engine, db, athlete, rb


def test_recalc_select_compare_after_checkpoint_changes():
    async def run():
        engine, db, athlete, rb = await _setup()
        svc = StrategyService(db, athlete)

        # initial recalc
        r1 = await svc.recalculate(rb.id, persist=True)
        assert r1['status'] == 'ok'
        strats = (await db.execute(select(RaceStrategy).where(RaceStrategy.roadbook_id==rb.id).order_by(RaceStrategy.id))).scalars().all()
        assert {s.scenario_type for s in strats} == {'prudent','equilibre','ambitieux'}
        ids_before = {s.scenario_type: s.id for s in strats}

        # select ambitieux
        selected = await svc.select_scenario(rb.id, 'ambitieux')
        assert selected.scenario_type == 'ambitieux'

        # compare after selection
        r2 = await svc.compare(rb.id, persist=False)
        assert r2['selected_scenario'] == 'ambitieux'

        # modify checkpoint-like change: invalidate + recalc (simulates endpoint flow)
        await svc.invalidate_strategies(rb.id, reason='checkpoint_updated')
        await db.commit()
        r3 = await svc.recalculate(rb.id, persist=True)
        assert r3['status'] == 'ok'

        # ids preserved
        strats2 = (await db.execute(select(RaceStrategy).where(RaceStrategy.roadbook_id==rb.id).order_by(RaceStrategy.id))).scalars().all()
        ids_after = {s.scenario_type: s.id for s in strats2}
        assert ids_after == ids_before

        # selection still works after recalc
        selected2 = await svc.select_scenario(rb.id, 'prudent')
        assert selected2.id == ids_before['prudent']
        r4 = await svc.compare(rb.id, persist=False)
        assert r4['selected_scenario'] == 'prudent'

        # delete/recreate-like: replace checkpoints simulation (delete segments, keep strategies)
        # simulate by invalidating and recalculating again
        await svc.invalidate_strategies(rb.id, reason='checkpoints_replaced')
        await db.commit()
        r5 = await svc.recalculate(rb.id, persist=True)
        assert r5['status'] == 'ok'
        strats3 = (await db.execute(select(RaceStrategy).where(RaceStrategy.roadbook_id==rb.id))).scalars().all()
        assert len(strats3) == 3
        assert {s.scenario_type for s in strats3} == {'prudent','equilibre','ambitieux'}

        # reload-like fresh service
        svc2 = StrategyService(db, athlete)
        r6 = await svc2.compare(rb.id, persist=False)
        assert r6['status'] == 'ok'
        assert len(r6['comparison']['scenarios']) == 3

        await db.close()
        await engine.dispose()
    asyncio.run(run())
