"""Tests selection automatique musique locale (priorite paroles FR)."""

from app.services.community_manager import audio


def _fake_track(track_id: str, *, mood: str = "energetic", vocals: str = "instrumental", language: str = "instrumental"):
    return audio.TrackInfo(
        track_id=track_id,
        filename=track_id,
        title=track_id,
        artist="Test",
        duration=120.0,
        mood=mood,
        tags=("test",),
        license=audio.LICENSE_CC0,
        license_name=audio.LICENSE_NAME,
        license_url=audio.LICENSE_URL,
        source=audio.LICENSE_SOURCE,
        attribution=audio.LICENSE_ATTRIBUTION,
        available=True,
        vocals=vocals,
        language=language,
    )


def test_list_tracks_exposes_language(monkeypatch):
    monkeypatch.setattr(audio, "_CATALOG", {
        "fr.mp3": _fake_track("fr.mp3", vocals="confirmed", language="fr"),
    })
    tracks = audio.list_tracks()
    assert tracks[0]["language"] == "fr"
    assert tracks[0]["vocals"] == "confirmed"


def test_normalize_audio_config_exposes_language(monkeypatch):
    monkeypatch.setattr(audio, "_CATALOG", {
        "fr.mp3": _fake_track("fr.mp3", vocals="confirmed", language="fr"),
    })
    cfg = audio.normalize_audio_config({"track_id": "fr.mp3"})
    assert cfg["language"] == "fr"
    assert cfg["vocals"] == "confirmed"


def test_select_track_prioritizes_french_confirmed_vocals(monkeypatch):
    monkeypatch.setattr(audio, "_CATALOG", {
        "fr.mp3": _fake_track("fr.mp3", mood="energetic", vocals="confirmed", language="fr"),
        "inst.mp3": _fake_track("inst.mp3", mood="energetic", vocals="instrumental", language="instrumental"),
    })
    monkeypatch.setattr(audio, "_ENERGETIC_IDS", ["fr.mp3", "inst.mp3"])
    monkeypatch.setattr(audio, "_CALM_IDS", [])
    monkeypatch.setattr(audio, "_ALL_IDS", ["fr.mp3", "inst.mp3"])
    monkeypatch.setattr(audio.random, "choice", lambda pool: pool[0])

    selected = audio.select_track(activity=None, tone="epique", force=True)

    assert selected["track_id"] == "fr.mp3"
    assert selected["language"] == "fr"
    assert "priorité paroles françaises" in selected["selection_reason"]


def test_select_track_falls_back_when_no_french_eligible(monkeypatch):
    monkeypatch.setattr(audio, "_CATALOG", {
        "fr.mp3": _fake_track("fr.mp3", mood="energetic", vocals="confirmed", language="fr"),
        "inst.mp3": _fake_track("inst.mp3", mood="energetic", vocals="instrumental", language="instrumental"),
    })
    monkeypatch.setattr(audio, "_ENERGETIC_IDS", ["fr.mp3", "inst.mp3"])
    monkeypatch.setattr(audio, "_CALM_IDS", [])
    monkeypatch.setattr(audio, "_ALL_IDS", ["fr.mp3", "inst.mp3"])
    monkeypatch.setattr(audio.random, "choice", lambda pool: pool[0])

    selected = audio.select_track(activity=None, tone="epique", force=True, exclude_track_ids={"fr.mp3"})

    assert selected["track_id"] == "inst.mp3"
    assert "fallback catalogue (aucune FR éligible)" in selected["selection_reason"]
    assert "exclusion récents" in selected["selection_reason"]


def test_select_track_keeps_existing_when_not_forced(monkeypatch):
    monkeypatch.setattr(audio, "_CATALOG", {
        "fr.mp3": _fake_track("fr.mp3", mood="energetic", vocals="confirmed", language="fr"),
        "inst.mp3": _fake_track("inst.mp3", mood="energetic", vocals="instrumental", language="instrumental"),
    })
    existing = {"track_id": "inst.mp3", "title": "keep"}

    selected = audio.select_track(activity=None, tone="epique", existing=existing, force=False)

    assert selected["track_id"] == "inst.mp3"
    assert "conservée" in selected["selection_reason"]
