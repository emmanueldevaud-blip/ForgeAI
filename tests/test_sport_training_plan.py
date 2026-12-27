from datetime import date, datetime, timedelta, timezone

import pytest


def _dt(days_ago=0, hour=7):
    d = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return d.replace(hour=hour, minute=0, second=0, microsecond=0).isoformat()


async def _create_activity(client, admin_headers, **kwargs):
    payload = {
        "sport_type": "running",
        "activity_name": kwargs.get("activity_name", "Run"),
        "started_at": kwargs.get("started_at", _dt(1)),
        "duration_seconds": kwargs.get("duration_seconds", 3600),
        "distance_m": kwargs.get("distance_m", 10000),
        "elevation_gain_m": kwargs.get("elevation_gain_m", 200),
        "avg_heart_rate": kwargs.get("avg_heart_rate", 145),
        "max_heart_rate": kwargs.get("max_heart_rate", 165),
        "avg_pace_sec_km": kwargs.get("avg_pace_sec_km", 360),
        "source_type": "garmin",
    }
    payload.update({k: v for k, v in kwargs.items() if k not in payload})
    r = await client.post("/sport/activities", json=payload, headers=admin_headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.asyncio
async def test_season_goals_and_plan_generation(client, admin_headers):
    # seed some Garmin-like history
    for i in range(1, 9):
        await _create_activity(client, admin_headers, started_at=_dt(i*3), distance_m=9000 + i*200, duration_seconds=3300 + i*60, elevation_gain_m=180 + i*10, avg_heart_rate=142)

    goal_payload = {
        "name": "UTPMA 2027",
        "goal_type": "race",
        "priority": "A",
        "race_type": "ultra",
        "distance_km": 105,
        "elevation_gain_m": 5000,
        "elevation_loss_m": 5000,
        "target_date": "2027-08-15",
        "objective_kind": "finish",
        "season_year": 2027,
        "status": "active",
        "metadata_json": {"race_strategy": "Départ prudent, gestion ravitos"},
    }
    created = await client.post("/sport/goals", json=goal_payload, headers=admin_headers)
    assert created.status_code == 201
    goal = created.json()
    assert goal["priority"] == "A"
    assert goal["distance_km"] == 105
    assert goal["season_year"] == 2027

    season = await client.get("/sport/goals/season?year=2027", headers=admin_headers)
    assert season.status_code == 200
    body = season.json()
    assert body["season_year"] == 2027
    assert any(g["name"] == "UTPMA 2027" for g in body["goals"])
    assert "realized" in body
    assert "projected" in body

    # Le réalisé récent doit refléter les 28 derniers jours MÊME si la saison
    # 2027 n'a pas encore commencé (activités seedées en décembre 2026).
    # Régression du bug « pas couru dans les 28 jours » alors que c'est faux.
    utpma = next(g for g in body["goals"] if g["name"] == "UTPMA 2027")
    recent = utpma["recent_28d"]
    assert recent["activities"] == 8, recent
    assert recent["distance_km"] == 79.2, recent
    assert recent["dplus_m"] == 1800, recent
    # pas de faux risque « D+ récent insuffisant » avec un vrai volume récent
    assert not any("insuffisant" in r for r in utpma["reasons"]), utpma["reasons"]
    # saison non commencée : projection fondée sur le rythme récent, pas sur 0
    assert body["realized"]["activities_count"] == 0
    assert body["projected"]["basis"] == "recent_28d"
    assert body["projected"]["distance_km"] > 0
    # agrégat 28 j de la saison (nouvelle carte « 28 derniers jours »)
    assert body["recent_28d"]["activities_count"] == 8
    assert body["recent_28d"]["distance_km"] == 79.2
    assert body["recent_28d"]["dplus_m"] == 1800


@pytest.mark.asyncio
async def test_any_season_not_locked_to_2027(client, admin_headers):
    """La page/saison ne doit pas être verrouillée sur 2027 : toute saison
    2020-2100 est supportée côté API (liste, synthèse de saison, création)."""
    created = await client.post(
        "/sport/goals",
        json={"name": "Objectif automne 2026", "goal_type": "race", "priority": "B",
              "race_type": "trail", "distance_km": 30, "target_date": "2026-12-31",
              "season_year": 2026, "status": "active"},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["season_year"] == 2026

    s2026 = await client.get("/sport/goals/season?year=2026", headers=admin_headers)
    assert s2026.status_code == 200
    assert any(g["name"] == "Objectif automne 2026" for g in s2026.json()["goals"])

    s2027 = await client.get("/sport/goals/season?year=2027", headers=admin_headers)
    assert s2027.status_code == 200
    assert all(g["name"] != "Objectif automne 2026" for g in s2027.json()["goals"])

    listing = await client.get("/sport/goals", headers=admin_headers)
    assert any(g["name"] == "Objectif automne 2026" for g in listing.json())

    gen = await client.post("/sport/training-plan/generate", json={
        "season_year": 2027,
        "availability_hours_min": 6,
        "availability_hours_max": 8,
        "run_sessions_per_week": 4,
        "strength_sessions_per_week": 2,
        "replace_existing": True,
    }, headers=admin_headers)
    assert gen.status_code == 200, gen.text
    plan = gen.json()
    assert plan["season_year"] == 2027
    assert len(plan["weeks"]) >= 8
    assert len(plan["adaptations"]) >= 1
    # session structure
    any_week = plan["weeks"][0]
    assert any_week["target_hours"] is not None
    assert len(any_week["sessions"]) >= 4
    s = any_week["sessions"][0]
    assert s["title"]
    assert s["objective"]
    assert s["status"] == "planned"
    # must include run and strength
    types = {x["sport_type"] for w in plan["weeks"][:4] for x in w["sessions"]}
    assert "run" in types
    assert "strength" in types

    fetched = await client.get("/sport/training-plan?season_year=2027", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == plan["id"]


@pytest.mark.asyncio
async def test_plan_adaptation_and_locks(client, admin_headers):
    # minimal goal
    await client.post("/sport/goals", json={"name": "Trail test", "goal_type": "race", "priority": "B", "race_type": "trail", "distance_km": 40, "elevation_gain_m": 1500, "target_date": "2027-06-01", "season_year": 2027, "status": "active"}, headers=admin_headers)
    gen = await client.post("/sport/training-plan/generate", json={"season_year": 2027, "replace_existing": True}, headers=admin_headers)
    assert gen.status_code == 200
    plan = gen.json()
    # pick a future planned session
    future_session = None
    for w in plan["weeks"]:
        for s in w["sessions"]:
            if s["status"] == "planned":
                future_session = s
                break
        if future_session:
            break
    assert future_session is not None

    # lock session
    lock = await client.patch(f"/sport/training-plan/sessions/{future_session['id']}/lock", json={"locked": True}, headers=admin_headers)
    assert lock.status_code == 200
    assert lock.json()["locked"] is True

    # manual adaptation
    adapt = await client.post(f"/sport/training-plan/{plan['id']}/adapt", json={"trigger_type": "manual", "reason": "test"}, headers=admin_headers)
    assert adapt.status_code == 200
    body = adapt.json()
    assert "changes_count" in body
    assert body["plan"]["id"] == plan["id"]

    # locked session remains locked
    refreshed = await client.get("/sport/training-plan?season_year=2027", headers=admin_headers)
    assert refreshed.status_code == 200
    sessions = [s for w in refreshed.json()["weeks"] for s in w["sessions"] if s["id"] == future_session["id"]]
    assert sessions and sessions[0]["locked"] is True


@pytest.mark.asyncio
async def test_goal_update_triggers_plan_adaptation(client, admin_headers):
    created = await client.post("/sport/goals", json={"name": "Course A", "goal_type": "race", "priority": "A", "race_type": "trail", "distance_km": 50, "elevation_gain_m": 2000, "target_date": "2027-09-10", "season_year": 2027, "status": "active"}, headers=admin_headers)
    assert created.status_code == 201
    goal_id = created.json()["id"]
    gen = await client.post("/sport/training-plan/generate", json={"season_year": 2027, "replace_existing": True}, headers=admin_headers)
    assert gen.status_code == 200

    upd = await client.patch(f"/sport/goals/{goal_id}", json={"priority": "B", "target_date": "2027-09-17"}, headers=admin_headers)
    assert upd.status_code == 200
    assert upd.json()["priority"] == "B"

    plan = await client.get("/sport/training-plan?season_year=2027", headers=admin_headers)
    assert plan.status_code == 200
    adaptations = plan.json().get("adaptations", [])
    assert any(a["trigger_type"] in {"goal_change", "plan_generated"} for a in adaptations)


@pytest.mark.asyncio
async def test_goal_delete_lifecycle(client, admin_headers):
    created = await client.post(
        "/sport/goals",
        json={"name": "Objectif a supprimer", "goal_type": "race", "priority": "C",
              "season_year": 2027, "status": "active"},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    goal_id = created.json()["id"]

    # modification avant suppression (couverture du PATCH sur ce même objectif)
    upd = await client.patch(f"/sport/goals/{goal_id}", json={"priority": "B"}, headers=admin_headers)
    assert upd.status_code == 200, upd.text
    assert upd.json()["priority"] == "B"

    deleted = await client.delete(f"/sport/goals/{goal_id}", headers=admin_headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True
    assert deleted.json()["goal_id"] == goal_id

    listing = await client.get("/sport/goals", headers=admin_headers)
    assert goal_id not in [g["id"] for g in listing.json()]

    again = await client.delete(f"/sport/goals/{goal_id}", headers=admin_headers)
    assert again.status_code == 404


@pytest.mark.asyncio
async def test_delete_goal_used_by_plan(client, admin_headers):
    created = await client.post(
        "/sport/goals",
        json={"name": "Objectif reference par le plan", "goal_type": "race", "priority": "A",
              "race_type": "trail", "distance_km": 50, "elevation_gain_m": 2000,
              "target_date": "2027-09-10", "season_year": 2027, "status": "active"},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    goal_id = created.json()["id"]

    gen = await client.post("/sport/training-plan/generate", json={"season_year": 2027}, headers=admin_headers)
    assert gen.status_code == 200, gen.text

    deleted = await client.delete(f"/sport/goals/{goal_id}", headers=admin_headers)
    assert deleted.status_code == 200, deleted.text

    plan = await client.get("/sport/training-plan?season_year=2027", headers=admin_headers)
    assert plan.status_code == 200, plan.text
    body = plan.json()
    # le plan survit et aucune référence ne pointe encore vers l'objectif supprimé
    assert body.get("id")
    assert all(c.get("objective_goal_id") != goal_id for c in body.get("cycles", []))
    assert goal_id not in (body.get("goal_ids_json") or [])
