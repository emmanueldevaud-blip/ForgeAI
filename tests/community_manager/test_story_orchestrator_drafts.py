"""Liste des brouillons Story Studio : comptage et filtrage.

Régression : ``list_drafts`` utilisait ``sa.func.count`` alors que le module
importe ``func`` (pas de alias ``sa``), ce qui provoquait un ``NameError`` et
un HTTP 500 sur ``/community-manager/story-studio/drafts``.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.story_orchestrator import StoryOrchestrator

pytestmark = pytest.mark.asyncio


async def _orchestrator(athlete_id: int = 7) -> StoryOrchestrator:
    orchestrator = object.__new__(StoryOrchestrator)
    orchestrator.current_user = MagicMock()
    orchestrator.db = AsyncMock()
    orchestrator._get_athlete = AsyncMock(return_value=SimpleNamespace(id=athlete_id))
    return orchestrator


async def test_list_drafts_counts_without_sa_alias() -> None:
    orchestrator = await _orchestrator()
    draft = SimpleNamespace(id=1)

    count_result = MagicMock()
    count_result.scalar.return_value = 5
    rows_result = MagicMock()
    rows_result.scalars.return_value.all.return_value = [draft]
    statements: list = []

    async def fake_execute(statement):
        statements.append(statement)
        return count_result if len(statements) == 1 else rows_result

    orchestrator.db.execute = AsyncMock(side_effect=fake_execute)

    result = await orchestrator.list_drafts()

    assert result == {
        "items": [draft],
        "total": 5,
        "page": 1,
        "page_size": 20,
        "total_pages": 1,
    }
    assert len(statements) == 2
    assert "count(" in str(statements[0]).lower()


async def test_list_drafts_filters_status_and_paginates() -> None:
    orchestrator = await _orchestrator()

    count_result = MagicMock()
    count_result.scalar.return_value = 5
    rows_result = MagicMock()
    rows_result.scalars.return_value.all.return_value = []
    statements: list = []

    async def fake_execute(statement):
        statements.append(statement)
        return count_result if len(statements) == 1 else rows_result

    orchestrator.db.execute = AsyncMock(side_effect=fake_execute)

    result = await orchestrator.list_drafts(status="published", page=2, page_size=3)

    assert result["total"] == 5
    assert result["page"] == 2
    assert result["page_size"] == 3
    assert result["total_pages"] == 2
    assert "count(" in str(statements[0]).lower()
    assert "story_drafts.status" in str(statements[0])
