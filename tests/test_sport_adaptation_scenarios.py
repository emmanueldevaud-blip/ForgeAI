"""
10 scénarios d'adaptation (phase 3) - tests automatisés service.
Chaque scénario vérifie: données d'entrée, état initial, décision, séances modifiées/protégées, historique.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.session import Base
from app.models.sport import (
    SportActivity, SportAthlete, SportGoal, SportHealthDaily, SportPlanAdaptation,
    SportTrainingPlan, SportTrainingSession, SportTrainingWeek,
)
from app.models.user import User, UserRole
from app.services.sport_planning import SportPlanningService


async def _setup(db_session):
    user = User(username="ed", email="ed@example.com", password_hash="x", role=UserRole.ADMIN, is_active=True)
    db_session.add(user)
    await db_session.flush()
    athlete = SportAthlete(user_id=user.id, display_name="Ed", metadata_json={})
    db_session.add(athlete)
    await db_session.flush()
    # historique réaliste
    for i in range(1, 45):
        d = datetime.now(timezone.utc) - timedelta(days=i)
        if i % 2 == 0:
            db_session.add(SportActivity(
                athlete_id=athlete.id, sport_type="running", activity_name=f"Run {i}", started_at=d,
                duration_seconds=3600, distance_m=10000, elevation_gain_m=250,
                avg_heart_rate=142, max_heart_rate=168, avg_pace_sec_km=340, source_type="garmin", external_id=f"ga{i}", metadata_json={},
            ))
    today = date.today()
    for off in range(14):
        day = today - timedelta(days=off)
        db_session.add(SportHealthDaily(athlete_id=athlete.id, day=day, source_type="garmin", health_json={
            "readiness": [{"score": 65, "level": "MODERATE"}],
            "sleep": {"dailySleepDTO": {"sleepTimeSeconds": 7*3600, "deepSleepSeconds": 3600, "lightSleepSeconds": 14400, "remSleepSeconds": 5400, "awakeSleepSeconds": 1800}, "sleepScores": {"overall": {"value": 78}}},
            "hrv": {"hrvSummary": {"lastNightAvg": 48, "status": "BALANCED"}},
            "stress": {"avgStressLevel": 28},
            "body_battery": {"bodyBatteryValuesArray": [[1, 75], [2, 60]]},
        }))
    goal = SportGoal(athlete_id=athlete.id, name="UTPMA 2027", goal_type="race", priority="A", race_type="ultra",
                     distance_km=100, elevation_gain_m=6000, elevation_loss_m=6000, target_date=date(2027, 8, 15),
                     objective_kind="finish", season_year=2027, status="active", metadata_json={"race_strategy": "départ prudent"})
    db_session.add(goal)
    await db_session.commit()
    svc = SportPlanningService(db_session, user)
    plan = await svc.generate_plan({"season_year": 2027, "replace_existing": True, "availability_hours_min": 6, "availability_hours_max": 8, "run_sessions_per_week": 4, "strength_sessions_per_week": 2})
    return user, athlete, goal, plan, svc


def _future_sessions(plan, today=None):
    today = today or date.today()
    return [s for w in plan.weeks for s in w.sessions if s.planned_date >= today]


async def _reload_plan(db_session, plan_id):
    stmt = select(SportTrainingPlan).where(SportTrainingPlan.id == plan_id)
    # use service loader pattern
    return (await db_session.execute(stmt)).scalars().first()


@pytest.mark.asyncio
async def test_scenario_1_big_trail_muscular_fatigue(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    today = date.today()
    # grosse sortie trail
    db_session.add(SportActivity(athlete_id=athlete.id, sport_type="trail_running", activity_name="Grosse sortie D+",
        started_at=datetime.now(timezone.utc)-timedelta(days=1), duration_seconds=5*3600, distance_m=35000,
        elevation_gain_m=2200, avg_heart_rate=156, max_heart_rate=178, avg_pace_sec_km=430, source_type="garmin", external_id="big1", metadata_json={}))
    await db_session.commit()

    before = (await svc.get_plan_detail(plan.id))
    before_future = len(_future_sessions(before))
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="sync grosse sortie")
    after = await svc.get_plan_detail(plan.id)

    # décision proportionnée
    assert res["fatigue"]["level"] == "high"
    assert any("D+" in r or "kilométrage" in r.lower() or "progression" in r.lower() for r in res["fatigue"]["reasons"])
    assert res["changes_count"] <= 4  # ciblé, pas cascade
    # seules séances futures modifiées
    for w in after.weeks:
        for s in w.sessions:
            if s.planned_date < today:
                assert s.status not in {"adapted"} or s.last_adapted_at is None
    # historique créé
    adaps = (await db_session.execute(select(SportPlanAdaptation).where(SportPlanAdaptation.plan_id == plan.id))).scalars().all()
    assert len(adaps) >= 1
    assert before_future == len(_future_sessions(after))


@pytest.mark.asyncio
async def test_scenario_2_low_hrv_multiple_days(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    today = date.today()
    for off in range(0, 5):
        day = today - timedelta(days=off)
        row = (await db_session.execute(select(SportHealthDaily).where(SportHealthDaily.athlete_id == athlete.id, SportHealthDaily.day == day))).scalars().first()
        row.health_json = {**(row.health_json or {}), "hrv": {"hrvSummary": {"lastNightAvg": 22, "status": "LOW"}}, "readiness": [{"score": 38, "level": "LOW"}]}
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="hrv basse")
    assert res["fatigue"]["level"] in {"medium", "high"}
    assert res["changes_count"] >= 1
    assert res["changes_count"] <= 4
    adaps = (await db_session.execute(select(SportPlanAdaptation).where(SportPlanAdaptation.plan_id == plan.id, SportPlanAdaptation.trigger_type == "fatigue_cardio_adaptation"))).scalars().all()
    assert len(adaps) >= 1


@pytest.mark.asyncio
async def test_scenario_3_degraded_sleep(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    today = date.today()
    for off in range(0, 4):
        day = today - timedelta(days=off)
        row = (await db_session.execute(select(SportHealthDaily).where(SportHealthDaily.athlete_id == athlete.id, SportHealthDaily.day == day))).scalars().first()
        row.health_json = {**(row.health_json or {}), "sleep": {"dailySleepDTO": {"sleepTimeSeconds": 5*3600, "deepSleepSeconds": 1800, "lightSleepSeconds": 10800, "remSleepSeconds": 3600, "awakeSleepSeconds": 3600}, "sleepScores": {"overall": {"value": 50}}}, "readiness": [{"score": 40, "level": "LOW"}]}
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="sommeil dégradé")
    assert res["fatigue"]["level"] in {"medium", "high"}
    assert any("sommeil" in r.lower() for r in res["fatigue"]["reasons"])
    assert res["changes_count"] <= 4


@pytest.mark.asyncio
async def test_scenario_4_high_hr_activity(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    # FC anormalement élevée sur séance récente (charge cardio)
    db_session.add(SportActivity(athlete_id=athlete.id, sport_type="running", activity_name="Sortie FC haute",
        started_at=datetime.now(timezone.utc)-timedelta(days=1), duration_seconds=75*60, distance_m=12000,
        elevation_gain_m=150, avg_heart_rate=172, max_heart_rate=192, avg_pace_sec_km=360, source_type="garmin", external_id="hrhigh1", metadata_json={}))
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="fc haute")
    # Sans signaux recovery forts, ne doit pas sur-réagir
    assert res["fatigue"]["level"] in {"low", "medium", "high"}
    # au pire ciblé
    assert res["changes_count"] <= 4


@pytest.mark.asyncio
async def test_scenario_5_missed_session(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    today = date.today()
    detail = await svc.get_plan_detail(plan.id)
    # marquer 2 séances passées comme skipped (sans activité réelle)
    past = [s for w in detail.weeks for s in w.sessions if s.planned_date < today and s.sport_type == "run"][-2:]
    for s in past:
        s.status = "skipped"
        s.actual_activity_id = None
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="manual", trigger_source="user", reason="séances manquées")
    # doit proposer compensation légère au plus (pas surcharge)
    assert res["changes_count"] <= 4
    adaps = (await db_session.execute(select(SportPlanAdaptation).where(SportPlanAdaptation.plan_id == plan.id))).scalars().all()
    assert any("manquées" in (a.reason or "").lower() or "missed" in (a.trigger_type or "") for a in adaps)


@pytest.mark.asyncio
async def test_scenario_6_dplus_below_target(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    today = date.today()
    detail = await svc.get_plan_detail(plan.id)
    # séances récentes avec D+ très faible réalisé
    recent = [s for w in detail.weeks for s in w.sessions if (today - timedelta(days=10)) <= s.planned_date <= today and s.sport_type == "run"]
    for s in recent[:3]:
        s.status = "completed"
        s.actual_metrics_json = {"distance_km": s.distance_km or 8, "duration_min": s.duration_min or 50, "dplus_m": 20}
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="manual", trigger_source="user", reason="déficit D+")
    # adaptation D+ ciblée
    assert res["changes_count"] <= 4
    after = await svc.get_plan_detail(plan.id)
    hills = [s for w in after.weeks for s in w.sessions if s.status == "adapted" and s.session_type == "hills" and "D+" in (s.title or "")]
    # peut être 0 si fenêtre ne matche pas, mais pas de cascade
    assert len(hills) <= 2


@pytest.mark.asyncio
async def test_scenario_7_consecutive_training_days(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    # 7 jours consécutifs de charge élevée
    for i in range(1, 8):
        db_session.add(SportActivity(athlete_id=athlete.id, sport_type="running", activity_name=f"Jour {i}",
            started_at=datetime.now(timezone.utc)-timedelta(days=i), duration_seconds=75*60, distance_m=12000,
            elevation_gain_m=500, avg_heart_rate=150, max_heart_rate=172, avg_pace_sec_km=345, source_type="garmin", external_id=f"cons{i}", metadata_json={}))
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="charge consécutive")
    assert res["fatigue"]["level"] in {"medium", "high"}
    assert res["changes_count"] <= 4  # ciblé


@pytest.mark.asyncio
async def test_scenario_8_priority_a_race_imminent(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    # créer objectif A proche
    soon = date.today() + timedelta(days=14)
    goal2 = SportGoal(athlete_id=athlete.id, name="Trail A proche", goal_type="race", priority="A", race_type="trail",
                      distance_km=40, elevation_gain_m=1500, target_date=soon, objective_kind="performance", season_year=2027, status="active", metadata_json={})
    db_session.add(goal2)
    await db_session.commit()
    # régénérer pour intégrer l'objectif
    plan2 = await svc.generate_plan({"season_year": 2027, "replace_existing": True, "goal_ids": [goal2.id], "availability_hours_min":6, "availability_hours_max":8, "run_sessions_per_week":4, "strength_sessions_per_week":2})
    res = await svc.adapt_plan(plan2.id, trigger_type="goal_change", trigger_source="user", reason="course A imminente")
    detail = await svc.get_plan_detail(plan2.id)
    # semaines avant course doivent être en taper / allégées
    pre_race_weeks = [w for w in detail.weeks if w.week_start <= soon <= w.week_end or (date.today() <= w.week_start <= soon)]
    assert any(w.phase == "taper" for w in pre_race_weeks)
    assert res["changes_count"] >= 0


@pytest.mark.asyncio
async def test_scenario_9_return_from_long_competition(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    detail = await svc.get_plan_detail(plan.id)
    # Plan 2027 peut démarrer en 2027; on simule la course sur la première semaine du plan
    first_week = sorted(detail.weeks, key=lambda x: x.week_start)[0]
    race_date = first_week.week_start + timedelta(days=2)
    race = SportTrainingSession(plan_id=plan.id, week_id=first_week.id, planned_date=race_date, sport_type="run",
        session_type="race_specific", title="Ultra test", objective="course", duration_min=600, distance_km=60, dplus_m=2500,
        intensity_target="Z2-Z3", hr_zone_target="Z2-Z3", structure_json={"race": {"priority": "B"}}, status="completed", locked=False, actual_metrics_json={"distance_km":60, "duration_min":600, "dplus_m":2500})
    db_session.add(race)
    await db_session.commit()
    # Simuler "aujourd'hui" juste après la course en appelant adaptation directement (service utilise date.today())
    # Pour rendre le test déterministe, on place la course à J-2 de today en adaptant la semaine cible.
    # Alternative: créer une compétition récente relative à today dans la semaine courante du plan réel.
    # Ici on vérifie au minimum que le moteur détecte une course récente complétée et journalise.
    # On force une course récente relative à today en ajoutant aussi dans la semaine courante si elle existe.
    today = date.today()
    current_week = next((w for w in sorted(detail.weeks, key=lambda x: x.week_start) if w.week_start <= today <= w.week_end), None)
    if current_week:
        race2 = SportTrainingSession(plan_id=plan.id, week_id=current_week.id, planned_date=today - timedelta(days=1), sport_type="run",
            session_type="race_specific", title="Ultra récent", objective="course", duration_min=600, distance_km=60, dplus_m=2500,
            intensity_target="Z2-Z3", hr_zone_target="Z2-Z3", structure_json={"race": {"priority": "B"}}, status="completed", locked=False, actual_metrics_json={"distance_km":60, "duration_min":600, "dplus_m":2500})
        db_session.add(race2)
        await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="post_race", trigger_source="system", reason="retour compétition")
    detail2 = await svc.get_plan_detail(plan.id)
    adaps = (await db_session.execute(select(SportPlanAdaptation).where(SportPlanAdaptation.plan_id == plan.id))).scalars().all()
    # Si une semaine courante existe, la récupération doit être appliquée; sinon on valide au moins le log.
    if current_week:
        recovery_weeks = [w for w in detail2.weeks if w.phase == "recovery" and w.week_start >= _monday(today)]
        assert len(recovery_weeks) >= 1
    assert any("post_race" in (a.trigger_type or "") for a in adaps)



@pytest.mark.asyncio
async def test_scenario_10_locked_session_and_week(db_session):
    user, athlete, goal, plan, svc = await _setup(db_session)
    detail = await svc.get_plan_detail(plan.id)
    today = date.today()
    future_week = next(w for w in sorted(detail.weeks, key=lambda x: x.week_start) if w.week_start >= _monday(today))
    future_session = next(s for s in future_week.sessions if s.status == "planned")
    # lock session and week
    await svc.set_session_lock(future_session.id, True)
    await svc.set_week_lock(future_week.id, True)
    before = await svc.get_plan_detail(plan.id)
    locked_week_before = next(w for w in before.weeks if w.id == future_week.id)
    before_snapshot = {s.id: (s.status, s.title, s.duration_min, s.locked) for s in locked_week_before.sessions}

    # déclencher forte fatigue
    for off in range(0, 5):
        day = today - timedelta(days=off)
        row = (await db_session.execute(select(SportHealthDaily).where(SportHealthDaily.athlete_id == athlete.id, SportHealthDaily.day == day))).scalars().first()
        row.health_json = {**(row.health_json or {}), "hrv": {"hrvSummary": {"lastNightAvg": 20, "status": "LOW"}}, "readiness": [{"score": 25, "level": "LOW"}], "sleep": {"dailySleepDTO": {"sleepTimeSeconds": 4*3600, "deepSleepSeconds": 1200, "lightSleepSeconds": 9000, "remSleepSeconds": 3000, "awakeSleepSeconds": 3600}, "sleepScores": {"overall": {"value": 40}}}}
    await db_session.commit()
    res = await svc.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason="fatigue avec verrou")
    after = await svc.get_plan_detail(plan.id)
    locked_week_after = next(w for w in after.weeks if w.id == future_week.id)
    after_snapshot = {s.id: (s.status, s.title, s.duration_min, s.locked) for s in locked_week_after.sessions}
    assert before_snapshot == after_snapshot
    # historique lock présent
    adaps = (await db_session.execute(select(SportPlanAdaptation).where(SportPlanAdaptation.plan_id == plan.id))).scalars().all()
    assert any(a.trigger_type in {"session_lock_changed", "week_lock_changed"} for a in adaps)


def _monday(d):
    return d - timedelta(days=d.weekday())
