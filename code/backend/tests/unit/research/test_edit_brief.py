"""Unit tests for the EditBrief use-case (FR-06 editable brief, SET-1).

EditBrief lets the user correct the AI-generated research brief in place: it
loads the conversation's brief, applies ONLY the provided fields, and persists.
Like EditExtraction it is a true partial update (untouched fields preserved) and
raises ``NotFoundError`` when no brief exists for the conversation.

Editable fields: company_summary, company_size, news, position_requirements,
position_responsibilities, relevance_notes. Identity / sources / server-managed
fields are not editable here.
"""

from uuid import uuid4

import pytest

from features.research.application.use_cases.edit_brief import EditBrief
from features.research.domain.models import Brief, Source
from shared.errors import NotFoundError
from tests.fakes.research_fakes import InMemoryResearchBriefRepository

pytestmark = pytest.mark.asyncio

_CONV_ID = uuid4()


async def _seed(repo: InMemoryResearchBriefRepository, **overrides: object) -> Brief:
    defaults: dict = {
        "conversation_id": _CONV_ID,
        "researched_company": "Globex Corp",
        "company_summary": "Original summary.",
        "company_size": "1000-5000",
        "news": ["Original news."],
        "sources": [Source(title="About", url="https://globex.com")],
        "position_requirements": ["Python"],
        "position_responsibilities": ["Design APIs"],
        "relevance_notes": "Original notes.",
    }
    defaults.update(overrides)
    return await repo.upsert(Brief(**defaults))


def _make_uc(repo: InMemoryResearchBriefRepository) -> EditBrief:
    return EditBrief(briefs=repo)


class TestEditBriefAppliesFields:
    async def test_company_summary_is_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, company_summary="New summary."
        )
        assert result.company_summary == "New summary."

    async def test_company_size_is_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, company_size="5000+"
        )
        assert result.company_size == "5000+"

    async def test_news_list_is_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, news=["Fresh A", "Fresh B"]
        )
        assert result.news == ["Fresh A", "Fresh B"]

    async def test_position_requirements_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, position_requirements=["Go", "gRPC"]
        )
        assert result.position_requirements == ["Go", "gRPC"]

    async def test_position_responsibilities_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID,
            position_responsibilities=["Own the platform"],
        )
        assert result.position_responsibilities == ["Own the platform"]

    async def test_relevance_notes_updated(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, relevance_notes="Strong match now."
        )
        assert result.relevance_notes == "Strong match now."


class TestEditBriefPreservesOtherFields:
    async def test_unedited_company_size_preserved(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo, company_size="keep-size")
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, company_summary="changed"
        )
        assert result.company_size == "keep-size"

    async def test_sources_preserved_across_edit(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, relevance_notes="changed"
        )
        assert [s.url for s in result.sources] == ["https://globex.com"]

    async def test_researched_company_preserved(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo, researched_company="KeepCo")
        result = await _make_uc(repo).execute(
            conversation_id=_CONV_ID, news=["x"]
        )
        assert result.researched_company == "KeepCo"


class TestEditBriefPersists:
    async def test_result_is_stored(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        await _make_uc(repo).execute(
            conversation_id=_CONV_ID, company_summary="persisted"
        )
        stored = await repo.get_by_conversation(_CONV_ID)
        assert stored is not None
        assert stored.company_summary == "persisted"


class TestEditBriefNotFound:
    async def test_raises_not_found_when_no_brief(self) -> None:
        repo = InMemoryResearchBriefRepository()
        with pytest.raises(NotFoundError):
            await _make_uc(repo).execute(
                conversation_id=uuid4(), company_summary="x"
            )

    async def test_raises_not_found_for_wrong_conversation(self) -> None:
        repo = InMemoryResearchBriefRepository()
        await _seed(repo)
        with pytest.raises(NotFoundError):
            await _make_uc(repo).execute(
                conversation_id=uuid4(), company_summary="ghost"
            )
