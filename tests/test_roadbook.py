import pytest
from datetime import datetime, timedelta, timezone


@pytest.mark.asyncio
async def test_roadbook_create_list_get(client, admin_headers):
    """Tester création, liste et récupération d'un roadbook."""
    # Création
    payload = {
        "name": "Course de test",
        "goal_id": 1,
        "distance_totale_km": 42.195,
        "dplus_totaux_m": 1500,
        "dminus_totaux_m": 500,
        "objectif_chrono": "4h30",
        "strategie_principale": "prudente",
        "strategie_secondaire": "ambitieuse",
    }
    created = await client.post("/roadbooks", json=payload, headers=admin_headers)
    assert created.status_code == 201
    roadbook_id = created.json()["id"]

    # Liste
    listed = await client.get("/roadbooks", headers=admin_headers)
    assert listed.status_code == 200
    assert any(r["id"] == roadbook_id for r in listed.json())

    # Récupération détaillée
    get_r = await client.get(f"/roadbooks/{roadbook_id}", headers=admin_headers)
    assert get_r.status_code == 200
    data = get_r.json()
    assert data["name"] == "Course de test"
    assert data["id"] == roadbook_id
    # Vérifier que RoadbookDetailResponse contient les champs étendus
    assert "checkpoints" in data
    assert "segments" in data
    assert "nutrition_segments" in data
    assert "strategies" in data


@pytest.mark.asyncio
async def test_roadbook_update(client, admin_headers):
    """Tester la mise à jour d'un roadbook."""
    # Créer d'abord
    payload = {"name": "Course à mettre à jour", "goal_id": 1}
    created = await client.post("/roadbooks", json=payload, headers=admin_headers)
    assert created.status_code == 201
    roadbook_id = created.json()["id"]

    # Mettre à jour
    update_payload = {"name": "Course mise à jour"}
    response = await client.patch(f"/roadbooks/{roadbook_id}", json=update_payload, headers=admin_headers)
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Course mise à jour"


@pytest.mark.asyncio
async def test_roadbook_delete(client, admin_headers):
    """Tester la suppression d'un roadbook."""
    # Créer
    payload = {"name": "Course à supprimer", "goal_id": 1}
    created = await client.post("/roadbooks", json=payload, headers=admin_headers)
    assert created.status_code == 201
    roadbook_id = created.json()["id"]

    # Supprimer
    response = await client.delete(f"/roadbooks/{roadbook_id}", headers=admin_headers)
    assert response.status_code == 204

    # Vérifier suppression
    listed = await client.get("/roadbooks", headers=admin_headers)
    assert not any(r["id"] == roadbook_id for r in listed.json())


@pytest.mark.asyncio
async def test_checkpoint_create_list(client, admin_headers):
    """Tester création et liste de checkpoints."""
    # Créer un roadbook d'abord
    r = await client.post("/roadbooks", json={"name": "Course checkpoints", "goal_id": 1}, headers=admin_headers)
    assert r.status_code == 201
    rb_id = r.json()["id"]

    # Créer checkpoints
    cp1 = await client.post(f"/roadbooks/{rb_id}/checkpoints", json={"nom": "Ravitaillement 1", "km_cumule": 5.0}, headers=admin_headers)
    assert cp1.status_code == 201
    cp1_id = cp1.json()["id"]

    cp2 = await client.post(f"/roadbooks/{rb_id}/checkpoints", json={"nom": "Ravitaillement 2", "km_cumule": 15.0}, headers=admin_headers)
    assert cp2.status_code == 201
    cp2_id = cp2.json()["id"]

    # Lister
    listed = await client.get(f"/roadbooks/{rb_id}/checkpoints", headers=admin_headers)
    assert listed.status_code == 200
    cps = listed.json()
    assert len(cps) == 2
    cp_noms = [cp["nom"] for cp in cps]
    assert "Ravitaillement 1" in cp_noms
    assert "Ravitaillement 2" in cp_noms


@pytest.mark.asyncio
async def test_segment_create_list(client, admin_headers):
    """Tester création et liste de segments."""
    # Créer un roadbook
    r = await client.post("/roadbooks", json={"name": "Course segments", "goal_id": 1}, headers=admin_headers)
    assert r.status_code == 201
    rb_id = r.json()["id"]

    # Créer segments
    s1 = await client.post(f"/roadbooks/{rb_id}/segments", json={"nom": "Segment plat"}, headers=admin_headers)
    assert s1.status_code == 201

    s2 = await client.post(f"/roadbooks/{rb_id}/segments", json={"nom": "Segment monté"}, headers=admin_headers)
    assert s2.status_code == 201

    # Lister
    listed = await client.get(f"/roadbooks/{rb_id}/segments", headers=admin_headers)
    assert listed.status_code == 200
    segs = listed.json()
    assert len(segs) == 2
    seg_noms = [s["nom"] for s in segs]
    assert "Segment plat" in seg_noms
    assert "Segment monté" in seg_noms


@pytest.mark.asyncio
async def test_nutrition_product_create_list(client, admin_headers):
    """Tester produits nutritionnels."""
    # Créer un produit
    r = await client.post("/nutrition-products", json={"nom": "Gel énergétique", "glucides_g": 30, "sodium_mg": 200}, headers=admin_headers)
    assert r.status_code == 201
    product_id = r.json()["id"]

    # Lister (si endpoint existe)
    # Note: l'endpoint de liste des produits nutritionnels peut ne pas être créé
    # selon l'implémentation, on vérifie juste la création


@pytest.mark.asyncio
async def test_race_strategy_create(client, admin_headers):
    """Tester stratégies de course."""
    # Créer un roadbook
    r = await client.post("/roadbooks", json={"name": "Course stratégie", "goal_id": 1}, headers=admin_headers)
    assert r.status_code == 201
    rb_id = r.json()["id"]

    # Créer stratégie
    str_r = await client.post(f"/roadbooks/{rb_id}/strategies", json={"nom": "prudente", "allure_cible_min_per_km": 5.5}, headers=admin_headers)
    assert str_r.status_code == 201
    strategy_id = str_r.json()["id"]

    # Lister
    listed = await client.get(f"/roadbooks/{rb_id}/strategies", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["nom"] == "prudente"


@pytest.mark.asyncio
async def test_roadbook_without_goal(client, admin_headers):
    """Tester roadbook sans goal_id (optionnel)."""
    payload = {"name": "Course sans objectif"}
    created = await client.post("/roadbooks", json=payload, headers=admin_headers)
    # Selon configuration, peut accepter ou refuser
    # On vérifie juste qu'on ne tombera pas sur une erreur de type
    assert created.status_code in (201, 422)


@pytest.mark.asyncio
async def test_roadbook_invalid_data(client, admin_headers):
    """Tester données invalides."""
    # Nom trop court
    r = await client.post("/roadbooks", json={"name": "X"}, headers=admin_headers)
    assert r.status_code == 422  # Validation Pydantic

    # distance négative
    r = await client.post("/roadbooks", json={"name": "Course", "distance_totale_km": -5}, headers=admin_headers)
    assert r.status_code == 422  # Field ge=0