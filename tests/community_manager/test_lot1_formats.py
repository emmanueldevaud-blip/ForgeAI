"""Lot 1 — Programmation et formats (A04, A05, A06, A07).

Correctifs « honnêtes » : désactiver ce qui n'est pas exécutable, bloquer le
carrousel à la publication, publier les Stories sur Instagram, Facebook ou les
deux, et intégrer la musique Instagram dans la bande-son d'une Story vidéo publiée.

Ce fichier est additif : les 12 échecs A10 restent visibles tels quels.
"""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import BackgroundTasks, HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.community_manager import (
    StoryDraftPublishRequest,
    publish_draft,
    publish_story_draft,
    schedule_draft,
)
from app.schemas.sport import PublicationPublishRequest
from app.services.community_manager.studio import (
    CAROUSEL_PUBLISH_BLOCKED_MESSAGE,
    CommunityManagerStudioService,
)


def _studio_service(pub):
    service = CommunityManagerStudioService(AsyncMock(spec=AsyncSession), MagicMock(id=1))
    service.pub_service.get_publication = AsyncMock(return_value=pub)
    return service


def _story_draft():
    return SimpleNamespace(
        id=7,
        status="awaiting_validation",
        design_documents=[{"format": {"platform": "instagram"}}],
        slides=[{"published_photo_id": 11}],
        caption="Story",
        hashtags="#trail",
        audio_configuration=None,
        publication_results=[],
        published_at=None,
        current_user=SimpleNamespace(id=1),
    )


# ============================================================
# A04 — Programmation désactivée, pas de promesse mensongère
# ============================================================


async def test_schedule_endpoint_is_disabled_without_writing_status():
    """L'endpoint refuse explicitement la programmation (aucun worker ne la consomme)."""
    service = MagicMock()
    service.schedule_publication = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await schedule_draft(
            publication_id=12,
            scheduled_at=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            service=service,
        )

    assert exc_info.value.status_code == 503
    assert "désactivée" in exc_info.value.detail
    assert "worker" in exc_info.value.detail
    service.schedule_publication.assert_not_awaited()


def test_schedule_service_method_is_kept_for_future_scheduler():
    """Le code de service existe encore, mais n'est plus exposé (proposition documentée)."""
    service = CommunityManagerStudioService(AsyncMock(spec=AsyncSession), MagicMock(id=1))
    assert callable(service.schedule_publication)


# ============================================================
# A05 — Carrousel bloqué avant tout envoi à Meta
# ============================================================


def test_carousel_format_is_blocked_by_service_guard():
    pub = SimpleNamespace(
        id=3,
        visual_type="carousel",
        design={"carousel": [11, 12]},
        photo_id=11,
        status="draft",
    )
    service = _studio_service(pub)

    with pytest.raises(ValueError, match="carrousel"):
        service.assert_publishable_format(pub)


def test_single_photo_publication_still_allowed():
    """Non-régression : une photo unique reste publiable."""
    pub = SimpleNamespace(
        id=4,
        visual_type="photo",
        design={"carousel": [11]},
        photo_id=11,
        status="draft",
        content="Une photo",
        hashtags="",
        created_from="standalone",
    )
    service = _studio_service(pub)
    service.assert_publishable_format(pub)


async def test_validate_draft_rejects_carousel_without_changing_status():
    pub = SimpleNamespace(
        id=5,
        visual_type="carousel",
        design={"carousel": [11, 12]},
        photo_id=11,
        status="draft",
        content="Deux photos",
    )
    service = _studio_service(pub)

    with pytest.raises(ValueError) as exc_info:
        await service.validate_for_publication(5, MagicMock())

    assert str(exc_info.value) == CAROUSEL_PUBLISH_BLOCKED_MESSAGE
    assert pub.status == "draft"
    service.db.commit.assert_not_awaited()


async def test_publish_endpoint_blocks_carousel_before_enqueue():
    pub = SimpleNamespace(
        id=6,
        visual_type="carousel",
        design={"carousel": [11, 12]},
        photo_id=11,
        status="validated",
    )
    service = _studio_service(pub)

    with patch("app.services.photo.jobs.enqueue_job", new_callable=AsyncMock) as enqueue:
        with pytest.raises(HTTPException) as exc_info:
            await publish_draft(
                publication_id=6,
                data=PublicationPublishRequest(publication_id=6, confirm=True),
                background_tasks=BackgroundTasks(),
                service=service,
            )

    assert exc_info.value.status_code == 422
    assert "carrousel" in exc_info.value.detail
    enqueue.assert_not_awaited()


# ============================================================
# A06 — Publication Story : Instagram, Facebook ou les deux
# ============================================================


def test_story_publish_schema_accepts_supported_platforms():
    assert StoryDraftPublishRequest().platforms == ["instagram"]
    assert StoryDraftPublishRequest(platforms=["facebook"]).platforms == ["facebook"]
    assert StoryDraftPublishRequest(platforms=["both"]).platforms == ["both"]
    assert StoryDraftPublishRequest(platforms=["instagram", "facebook"]).platforms == [
        "instagram", "facebook",
    ]
    with pytest.raises(ValidationError):
        StoryDraftPublishRequest(platforms=["tiktok"])


async def test_story_publish_handler_rejects_empty_platforms(monkeypatch):
    """Défense en profondeur si un appelant contourne la validation Pydantic."""
    orchestrator = MagicMock()
    orchestrator.get_draft = AsyncMock(return_value=_story_draft())
    orchestrator.db.commit = AsyncMock()
    orchestrator.current_user.id = 1

    enqueue = AsyncMock()
    monkeypatch.setattr("app.services.photo.jobs.enqueue_job", enqueue)
    monkeypatch.setattr("app.services.photo.jobs.run_pending_jobs_now", MagicMock())

    bad_request = StoryDraftPublishRequest.model_construct(platforms=[], confirm=True)
    with pytest.raises(HTTPException) as exc_info:
        await publish_story_draft(
            draft_id=7,
            data=bad_request,
            background_tasks=BackgroundTasks(),
            orchestrator=orchestrator,
        )

    assert exc_info.value.status_code == 422
    assert "au moins une plateforme" in exc_info.value.detail
    enqueue.assert_not_awaited()


async def test_story_publish_enqueues_one_job_per_slide_and_platform(monkeypatch):
    draft = _story_draft()
    orchestrator = MagicMock()
    orchestrator.get_draft = AsyncMock(return_value=draft)
    orchestrator.db.commit = AsyncMock()
    orchestrator.current_user.id = 1

    enqueue = AsyncMock(side_effect=[SimpleNamespace(id="job-1"), SimpleNamespace(id="job-2")])
    monkeypatch.setattr("app.services.photo.jobs.enqueue_job", enqueue)
    monkeypatch.setattr("app.services.photo.jobs.run_pending_jobs_now", MagicMock())

    result = await publish_story_draft(
        draft_id=7,
        data=StoryDraftPublishRequest(platforms=["both"]),
        background_tasks=BackgroundTasks(),
        orchestrator=orchestrator,
    )

    assert enqueue.await_count == 2
    first = enqueue.await_args_list[0].kwargs["payload"]
    second = enqueue.await_args_list[1].kwargs["payload"]
    assert first["kind"] == "story_slide_publish"
    assert [first["platform"], second["platform"]] == ["instagram", "facebook"]
    assert first["expected_platforms"] == ["instagram", "facebook"]
    assert first["audio_configuration"] is None
    assert [item["platform"] for item in result["jobs"]] == ["instagram", "facebook"]
    assert result["platforms"] == ["instagram", "facebook"]
    assert "sans musique" in result["message"]


async def test_story_publish_forwards_music_to_job(monkeypatch):
    """La sélection musicale doit arriver au job qui va l'intégrer au MP4."""
    draft = _story_draft()
    draft.audio_configuration = {
        "trackId": "cfg-1", "title": "Run Free", "source": "instagram",
        "download_url": "https://cdn.example.com/preview.mp3",
    }
    orchestrator = MagicMock()
    orchestrator.get_draft = AsyncMock(return_value=draft)
    orchestrator.db.commit = AsyncMock()
    orchestrator.current_user.id = 1
    enqueue = AsyncMock(return_value=SimpleNamespace(id="job-1"))
    monkeypatch.setattr("app.services.photo.jobs.enqueue_job", enqueue)
    monkeypatch.setattr("app.services.photo.jobs.run_pending_jobs_now", MagicMock())

    result = await publish_story_draft(
        draft_id=7,
        data=StoryDraftPublishRequest(platforms=["instagram"]),
        background_tasks=BackgroundTasks(),
        orchestrator=orchestrator,
    )
    payload = enqueue.await_args.kwargs["payload"]
    assert payload["audio_configuration"] == draft.audio_configuration
    assert "intégrée" in result["message"]


# ============================================================
# A07 — Musique Story intégrée à une Story vidéo publiée
# ============================================================


def _patch_story_music(monkeypatch, image, audio_path):
    """Stub du pipeline musical : FFmpeg réel testé séparément."""
    from app.services.community_manager import story_music

    resolve = AsyncMock(return_value=SimpleNamespace(
        path=audio_path, audio_id="cfg-1", title="Run Free", artist="Meta",
        duration_ms=12000, origin="download_url",
    ))
    render = AsyncMock(return_value={"duration": 12.0, "probe": {"has_audio": True}})
    importer = AsyncMock(return_value=99)
    cleanup = AsyncMock()
    monkeypatch.setattr(story_music, "resolve_story_audio", resolve)
    monkeypatch.setattr(story_music, "render_story_music_video", render)
    monkeypatch.setattr(story_music, "import_story_video_media", importer)
    monkeypatch.setattr(story_music, "cleanup_story_video_media", cleanup)
    monkeypatch.setattr(
        "app.services.photo.service.PhotoService.resolve_file",
        AsyncMock(return_value=(image, "story.jpg", "image/jpeg")),
    )
    return resolve, render, importer, cleanup


async def test_story_job_embeds_music_in_published_video(monkeypatch, tmp_path):
    """La musique Instagram devient la bande-son d'une Story vidéo publiée.

    Aucun paramètre audio n'est envoyé à Meta : c'est le MP4 qui porte le son.
    """
    from app.services.photo import jobs

    image = tmp_path / "story.jpg"
    image.write_bytes(b"jpeg")
    audio = tmp_path / "preview.mp3"
    audio.write_bytes(b"mp3")
    resolve, render, importer, cleanup = _patch_story_music(monkeypatch, image, audio)

    user = SimpleNamespace(id=1)
    draft = _story_draft()
    db = AsyncMock()
    db.get = AsyncMock(side_effect=[user, draft])
    db.commit = AsyncMock()

    meta = MagicMock()
    meta.resolve_publish_context = AsyncMock(
        return_value=SimpleNamespace(instagram_business_account_id="ig-1")
    )
    meta.publish_story = AsyncMock(return_value="media-1")
    meta.get_media_permalink = AsyncMock(return_value="https://instagram.com/story/1")
    monkeypatch.setattr("app.services.sport_instagram_publish.MetaPublishService", MagicMock(return_value=meta))

    media = MagicMock()
    media.prepare_media_for_publish = AsyncMock(
        return_value=SimpleNamespace(
            url="https://example.com/story.mp4",
            mime_type="video/mp4",
            is_video=True,
        )
    )
    monkeypatch.setattr("app.services.sport_media_publish.MediaPublishService", MagicMock(return_value=media))

    await jobs._community_publish(
        db,
        None,
        {
            "kind": "story_slide_publish",
            "draft_id": 7,
            "slide_index": 0,
            "photo_id": 11,
            "platform": "instagram",
            "expected_platforms": ["instagram"],
            "user_id": 1,
            "audio_configuration": {
                "trackId": "cfg-1", "title": "Run Free", "source": "instagram",
                "download_url": "https://cdn.example.com/preview.mp3",
                "duration_in_ms": 12000,
            },
        },
    )

    resolve.assert_awaited_once()
    render.assert_awaited_once()
    assert render.await_args.kwargs["duration_seconds"] == 12.0  # ms -> s
    importer.assert_awaited_once()
    cleanup.assert_awaited_once()
    meta.publish_story.assert_awaited_once()
    kwargs = meta.publish_story.await_args.kwargs
    assert kwargs["is_video"] is True
    assert "audio_configuration" not in kwargs
    assert draft.publication_results[0]["platform"] == "instagram"
    assert draft.publication_results[0]["audio"]["audio_id"] == "cfg-1"
    assert draft.publication_results[0]["audio"]["embedded"] is True
    assert draft.status == "published"


async def test_story_job_fails_loudly_when_music_unavailable(monkeypatch, tmp_path):
    """Pas de Story silencieusement publiée sans musique quand elle était demandée."""
    from app.services.community_manager.story_music import StoryMusicError
    from app.services.photo import jobs

    image = tmp_path / "story.jpg"
    image.write_bytes(b"jpeg")
    audio = tmp_path / "preview.mp3"
    audio.write_bytes(b"mp3")
    _resolve, _render, _importer, cleanup = _patch_story_music(monkeypatch, image, audio)
    monkeypatch.setattr(
        "app.services.community_manager.story_music.resolve_story_audio",
        AsyncMock(side_effect=StoryMusicError("aperçu expiré")),
    )

    user = SimpleNamespace(id=1)
    draft = _story_draft()
    db = AsyncMock()
    db.get = AsyncMock(side_effect=[user, draft])
    db.commit = AsyncMock()
    meta = MagicMock()
    meta.publish_story = AsyncMock()
    monkeypatch.setattr("app.services.sport_instagram_publish.MetaPublishService", MagicMock(return_value=meta))

    with pytest.raises(StoryMusicError, match="aperçu expiré"):
        await jobs._community_publish(
            db, None,
            {
                "kind": "story_slide_publish", "draft_id": 7, "slide_index": 0,
                "photo_id": 11, "platform": "instagram", "user_id": 1,
                "audio_configuration": {"trackId": "cfg-1", "source": "instagram"},
            },
        )
    meta.publish_story.assert_not_awaited()
    cleanup.assert_not_awaited()
    assert draft.status == "failed"
    assert "aperçu expiré" in draft.error_message


async def test_story_job_publishes_facebook_page_story(monkeypatch):
    """Une slide ciblant Facebook utilise la Stories API des Pages, pas Instagram."""
    from app.services.photo import jobs

    user = SimpleNamespace(id=1)
    draft = _story_draft()
    db = AsyncMock()
    db.get = AsyncMock(side_effect=[user, draft])
    db.commit = AsyncMock()

    meta = MagicMock()
    meta.resolve_facebook_publish_context = AsyncMock(
        return_value=SimpleNamespace(facebook_page_id="page-1")
    )
    meta.publish_story_to_facebook_page = AsyncMock(return_value="story-post-1")
    meta.get_facebook_media_permalink = AsyncMock(return_value="https://facebook.com/stories/1")
    meta.publish_story = AsyncMock()
    meta.resolve_publish_context = AsyncMock()
    monkeypatch.setattr(
        "app.services.sport_instagram_publish.MetaPublishService", MagicMock(return_value=meta)
    )

    media = MagicMock()
    media.prepare_media_for_publish = AsyncMock(
        return_value=SimpleNamespace(
            url="https://example.com/story.jpg",
            mime_type="image/jpeg",
            is_video=False,
        )
    )
    monkeypatch.setattr(
        "app.services.sport_media_publish.MediaPublishService", MagicMock(return_value=media)
    )

    await jobs._community_publish(
        db,
        None,
        {
            "kind": "story_slide_publish",
            "draft_id": 7,
            "slide_index": 0,
            "photo_id": 11,
            "user_id": 1,
            "platform": "facebook",
            "expected_platforms": ["facebook"],
        },
    )

    meta.publish_story_to_facebook_page.assert_awaited_once()
    meta.publish_story.assert_not_awaited()
    assert draft.publication_results[0]["platform"] == "facebook"
    assert draft.publication_results[0]["media_id"] == "story-post-1"
    assert draft.status == "published"
