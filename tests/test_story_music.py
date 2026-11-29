"""Musique des Stories publiées : récupération MP3, cache et rendu vidéo.

Ces tests vérifient le contrat « jamais de Story musicale sans bande-son réelle »
sans dépendre d'un appel Meta ni d'un FFmpeg réel (le rendu FFmpeg est validé
séparément par les tests du pipeline Reel).
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.community_manager import story_music


def test_selected_track_requires_instagram_id_and_respects_cleared():
    assert story_music.selected_track({"trackId": "123", "source": "instagram"})["trackId"] == "123"
    assert story_music.selected_track({"trackId": "123", "cleared": True}) is None
    assert story_music.selected_track({"trackId": "", "source": "instagram"}) is None
    assert story_music.selected_track({"trackId": "p.mp3", "source": "local"}) is None
    assert story_music.selected_track(None) is None


def test_preview_url_rejects_instagram_page_and_non_http():
    assert story_music._safe_preview_url("https://cdn.example.com/a.mp3?sig=1").endswith("a.mp3?sig=1")
    assert story_music._safe_preview_url("https://www.instagram.com/reel/ABC/") == ""
    assert story_music._safe_preview_url("javascript:alert(1)") == ""
    assert story_music._safe_preview_url(None) == ""


def test_target_duration_is_bounded_for_stories():
    assert story_music._target_duration({"duration": 180}, 153.76) == 60.0
    assert story_music._target_duration({"duration": 9.5}, 0) == 9.5
    assert story_music._target_duration({"duration": 1.0}, 2.0) == 12.0
    assert story_music._target_duration({"duration": 5.0}, 20.0) == 5.0


async def test_resolve_story_audio_uses_cache(monkeypatch, tmp_path):
    cached = tmp_path / "cached.mp3"
    cached.write_bytes(b"mp3")
    monkeypatch.setattr(story_music, "_cache_path", lambda _audio_id: cached)
    download = AsyncMock()
    monkeypatch.setattr(story_music, "_download_audio", download)

    source = await story_music.resolve_story_audio(
        None, {"trackId": "123", "source": "instagram", "title": "Song"}
    )
    assert source.path == cached
    assert source.origin == "cache"
    download.assert_not_awaited()


async def test_resolve_story_audio_refreshes_expired_preview(monkeypatch, tmp_path):
    cached = tmp_path / "cached.mp3"
    monkeypatch.setattr(story_music, "_cache_path", lambda _audio_id: cached)
    monkeypatch.setattr(
        story_music, "_download_audio",
        AsyncMock(side_effect=[story_music.StoryMusicError("expiré"), None]),
    )
    monkeypatch.setattr(
        story_music, "_refresh_audio_metadata",
        AsyncMock(return_value={
            "audio_id": "123", "title": "Fraîche", "display_artist": "Artiste",
            "duration_in_ms": 15000,
            "download_url": "https://cdn.example.com/fresh.mp3",
        }),
    )
    source = await story_music.resolve_story_audio(
        None,
        {"trackId": "123", "source": "instagram", "download_url": "https://cdn.example.com/old.mp3"},
    )
    assert source.origin == "refreshed"
    assert source.title == "Fraîche"
    assert cached.exists() is False  # le stub ne écrit pas le fichier, seule la source est vérifiée


async def test_resolve_story_audio_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(story_music, "_cache_path", lambda _audio_id: tmp_path / "none.mp3")
    monkeypatch.setattr(
        story_music, "_download_audio", AsyncMock(side_effect=story_music.StoryMusicError("expiré"))
    )
    monkeypatch.setattr(story_music, "_refresh_audio_metadata", AsyncMock(return_value=None))
    with pytest.raises(story_music.StoryMusicError, match="Musique Instagram indisponible"):
        await story_music.resolve_story_audio(None, {"trackId": "123", "source": "instagram"})


async def test_render_story_music_video_embeds_aac(monkeypatch, tmp_path):
    from app.services.studio_render import StudioRenderService

    image = tmp_path / "story.jpg"
    audio = tmp_path / "song.mp3"
    output = tmp_path / "story.mp4"
    image.write_bytes(b"jpeg")
    audio.write_bytes(b"mp3")
    commands = []
    monkeypatch.setattr(StudioRenderService, "_find_binary", classmethod(lambda cls, name: f"/bin/{name}"))
    monkeypatch.setattr(
        StudioRenderService, "_ffprobe",
        classmethod(lambda cls, path: {
            "has_audio": True, "audio_codec": "mp3", "duration": 15.0,
            "has_video": False, "video_codec": None, "size": 100,
        } if path == audio else {
            "has_video": True, "has_audio": True, "video_codec": "h264",
            "audio_codec": "aac", "duration": 12.0, "size": 100,
        }),
    )
    monkeypatch.setattr(
        StudioRenderService, "_run_ffmpeg", staticmethod(lambda command: commands.append(command))
    )
    info = await story_music.render_story_music_video(image, audio, output, duration_seconds=12000)
    assert info["duration"] == 12.0
    assert len(commands) == 3
    assert any("-loop" in command and "libx264" in command for command in commands)
    assert any("-c:a" in command and "aac" in command for command in commands)
    assert commands[-1][-1] == str(output)


async def test_render_story_music_video_rejects_missing_audio(monkeypatch, tmp_path):
    from app.services.studio_render import StudioRenderService

    image = tmp_path / "story.jpg"
    audio = tmp_path / "song.mp3"
    output = tmp_path / "story.mp4"
    image.write_bytes(b"jpeg")
    audio.write_bytes(b"mp3")
    monkeypatch.setattr(StudioRenderService, "_find_binary", classmethod(lambda cls, name: f"/bin/{name}"))
    monkeypatch.setattr(
        StudioRenderService, "_ffprobe",
        classmethod(lambda cls, path: {"has_audio": False, "audio_codec": None, "duration": 0}),
    )
    run = MagicMock()
    monkeypatch.setattr(StudioRenderService, "_run_ffmpeg", staticmethod(lambda command: run()))
    with pytest.raises(story_music.StoryMusicError, match="pas de piste lisible"):
        await story_music.render_story_music_video(image, audio, output)
    run.assert_not_called()
