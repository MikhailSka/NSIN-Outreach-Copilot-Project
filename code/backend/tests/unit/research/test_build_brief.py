"""Unit tests for the BuildBrief use-case (FR-06 / NFR-04).

All tests use:
- ``FakeLLM`` (deterministic, no live model)
- ``FakeWebResearch`` (controllable search/fetch)
- ``InMemoryResearchBriefRepository``

Scenarios follow the specification:
1. Happy path — search + LLM → full Brief, persisted.
2. job_url provided and fetchable → position fields populated, fetch called.
3. Degradation: web search fails → no raise; "limited research" fit_flag.
4. Degradation: job fetch unreachable (fail_fetch) → no raise; "position link unreachable" flag.
5. Degradation: job page returns None → same "position link unreachable" flag.
6. Degradation: LLM invalid twice → no raise; minimal Brief + "limited research" flag.
7. Citations: sources from WebSources are non-empty, every entry has a url.
"""

import json
from uuid import UUID, uuid4

import pytest

# Production modules — do NOT exist yet (RED phase).
from features.research.application.use_cases.build_brief import BuildBrief
from features.research.domain.models import Brief, WebSource
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.research_fakes import FakeWebResearch, InMemoryResearchBriefRepository

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# JSON fixture helpers
# ---------------------------------------------------------------------------

_CONV_ID = uuid4()
_JOB_URL = "https://jobs.example.com/42"


def _valid_payload_json(**overrides: object) -> str:
    base: dict = {
        "company_summary": "Globex Corp builds energy infrastructure.",
        "company_size": "1000-5000",
        "news": ["Globex won Best Employer 2025."],
        "position_requirements": ["Python", "FastAPI"],
        "position_responsibilities": ["Design APIs", "Review PRs"],
        "relevance_notes": "Strong Python match.",
        "fit_flags": [],
    }
    base.update(overrides)
    return json.dumps(base)


def _two_web_sources() -> list[WebSource]:
    return [
        WebSource(title="Globex About", url="https://globex.com/about", snippet="Energy company."),
        WebSource(title="Globex News", url="https://news.co/globex", snippet="Award 2025."),
    ]


# ---------------------------------------------------------------------------
# Helper factory
# ---------------------------------------------------------------------------


def _make_uc(
    llm_responses: list[str] | None = None,
    search_results: list[WebSource] | None = None,
    pages: dict[str, str] | None = None,
    *,
    fail_search: bool = False,
    fail_fetch: bool = False,
) -> tuple[BuildBrief, InMemoryResearchBriefRepository, FakeLLM, FakeWebResearch]:
    llm = FakeLLM(responses=llm_responses or [_valid_payload_json()])
    web = FakeWebResearch(
        search_results=search_results if search_results is not None else _two_web_sources(),
        pages=pages or {},
        fail_search=fail_search,
        fail_fetch=fail_fetch,
    )
    repo = InMemoryResearchBriefRepository()
    uc = BuildBrief(llm=llm, web=web, briefs=repo)
    return uc, repo, llm, web


# ---------------------------------------------------------------------------
# 1. Happy path — search + LLM → full Brief
# ---------------------------------------------------------------------------


class TestBuildBriefHappyPath:
    async def test_returns_brief_domain_object(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert isinstance(result, Brief)

    async def test_researched_company_set_on_result(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert result.researched_company == "Globex Corp"

    async def test_conversation_id_set_on_result(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert result.conversation_id == _CONV_ID

    async def test_company_summary_from_llm(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert result.company_summary == "Globex Corp builds energy infrastructure."

    async def test_news_from_llm(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert "Globex won Best Employer 2025." in result.news

    async def test_sources_contains_both_web_sources(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        urls = {s.url for s in result.sources}
        assert "https://globex.com/about" in urls
        assert "https://news.co/globex" in urls

    async def test_result_is_persisted(self) -> None:
        uc, repo, _, _ = _make_uc()
        await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert repo.count() == 1

    async def test_persisted_brief_retrievable_by_conversation(self) -> None:
        uc, repo, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        stored = await repo.get_by_conversation(_CONV_ID)
        assert stored is not None
        assert stored.id == result.id

    async def test_id_assigned_by_repository(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert result.id is not None

    async def test_search_called_with_company_name(self) -> None:
        uc, _, _, web = _make_uc()
        await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        assert "Globex Corp" in web.search_calls[0]

    async def test_no_fit_flags_on_happy_path(self) -> None:
        uc, _, _, _ = _make_uc(
            llm_responses=[_valid_payload_json(fit_flags=[])],
        )
        result = await uc.execute(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
        )
        # No degradation flags on a clean run.
        assert "limited research" not in result.fit_flags
        assert "position link unreachable" not in result.fit_flags


# ---------------------------------------------------------------------------
# 2. job_url provided and page available
# ---------------------------------------------------------------------------


class TestBuildBriefWithJobUrl:
    async def test_position_source_url_set_to_job_url(self) -> None:
        uc, _, _, _ = _make_uc(
            llm_responses=[_valid_payload_json()],
            pages={_JOB_URL: "Requirements: Python. Responsibilities: build APIs."},
        )
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert result.position_source_url == _JOB_URL

    async def test_fetch_called_with_job_url(self) -> None:
        uc, _, _, web = _make_uc(
            llm_responses=[_valid_payload_json()],
            pages={_JOB_URL: "Requires Python skills."},
        )
        await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert _JOB_URL in web.fetch_calls

    async def test_position_requirements_populated_from_llm(self) -> None:
        uc, _, _, _ = _make_uc(
            llm_responses=[_valid_payload_json(position_requirements=["Python", "FastAPI"])],
            pages={_JOB_URL: "Requirements: Python, FastAPI."},
        )
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert "Python" in result.position_requirements

    async def test_position_responsibilities_populated_from_llm(self) -> None:
        uc, _, _, _ = _make_uc(
            llm_responses=[
                _valid_payload_json(position_responsibilities=["Design APIs", "Review PRs"])
            ],
            pages={_JOB_URL: "Responsibilities: Design APIs."},
        )
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert "Design APIs" in result.position_responsibilities

    async def test_no_job_url_means_no_fetch_call(self) -> None:
        uc, _, _, web = _make_uc()
        await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=None,
        )
        assert web.fetch_calls == []

    async def test_no_job_url_means_position_source_url_is_none(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=None,
        )
        assert result.position_source_url is None


# ---------------------------------------------------------------------------
# 3. Degradation — web search fails
# ---------------------------------------------------------------------------


class TestBuildBriefSearchFailure:
    async def test_does_not_raise_when_search_fails(self) -> None:
        uc, _, _, _ = _make_uc(fail_search=True)
        # Must NOT raise — NFR-04 resilience rule.
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert isinstance(result, Brief)

    async def test_limited_research_flag_when_search_fails(self) -> None:
        uc, _, _, _ = _make_uc(fail_search=True)
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert "limited research" in result.fit_flags

    async def test_researched_company_preserved_when_search_fails(self) -> None:
        uc, _, _, _ = _make_uc(fail_search=True)
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert result.researched_company == "Globex Corp"

    async def test_brief_still_persisted_when_search_fails(self) -> None:
        uc, repo, _, _ = _make_uc(fail_search=True)
        await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert repo.count() == 1


# ---------------------------------------------------------------------------
# 4. Degradation — job link unreachable (fail_fetch=True)
# ---------------------------------------------------------------------------


class TestBuildBriefFetchFailure:
    async def test_does_not_raise_when_fetch_raises(self) -> None:
        uc, _, _, _ = _make_uc(fail_fetch=True)
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert isinstance(result, Brief)

    async def test_position_link_unreachable_flag_when_fetch_raises(self) -> None:
        uc, _, _, _ = _make_uc(fail_fetch=True)
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert "position link unreachable" in result.fit_flags

    async def test_company_summary_still_present_when_fetch_raises(self) -> None:
        uc, _, _, _ = _make_uc(
            llm_responses=[_valid_payload_json()],
            fail_fetch=True,
        )
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert result.company_summary is not None

    async def test_does_not_raise_when_fetch_returns_none(self) -> None:
        # page dict has no entry for this URL → fetch returns None
        uc, _, _, _ = _make_uc(pages={})
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert isinstance(result, Brief)

    async def test_position_link_unreachable_flag_when_page_is_none(self) -> None:
        # URL not in pages dict → fetch returns None → flag set
        uc, _, _, _ = _make_uc(pages={})
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
            job_url=_JOB_URL,
        )
        assert "position link unreachable" in result.fit_flags


# ---------------------------------------------------------------------------
# 5. Degradation — LLM returns invalid JSON twice
# ---------------------------------------------------------------------------


class TestBuildBriefLLMFailure:
    async def test_does_not_raise_when_llm_fails_twice(self) -> None:
        uc, _, _, _ = _make_uc(llm_responses=["bad json", "also bad"])
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert isinstance(result, Brief)

    async def test_limited_research_flag_when_llm_fails_twice(self) -> None:
        uc, _, _, _ = _make_uc(llm_responses=["bad json", "also bad"])
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert "limited research" in result.fit_flags

    async def test_researched_company_preserved_when_llm_fails(self) -> None:
        uc, _, _, _ = _make_uc(llm_responses=["bad json", "also bad"])
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert result.researched_company == "Globex Corp"

    async def test_brief_still_persisted_when_llm_fails_twice(self) -> None:
        uc, repo, _, _ = _make_uc(llm_responses=["bad json", "also bad"])
        await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert repo.count() == 1

    async def test_retry_on_first_bad_response_uses_second(self) -> None:
        """LLM bad on first call, valid on second → succeeds without a flag."""
        valid = _valid_payload_json(company_summary="Retry succeeded.")
        uc, _, _, _ = _make_uc(llm_responses=["nope", valid])
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert result.company_summary == "Retry succeeded."
        assert "limited research" not in result.fit_flags

    async def test_exactly_two_llm_calls_on_double_failure(self) -> None:
        uc, _, llm, _ = _make_uc(llm_responses=["bad", "bad"])
        await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert len(llm.calls) == 2


# ---------------------------------------------------------------------------
# 6. Citations — sources non-empty, every entry has a url
# ---------------------------------------------------------------------------


class TestBuildBriefCitations:
    async def test_sources_non_empty_when_web_returns_results(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        assert len(result.sources) > 0

    async def test_every_source_has_url(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        for source in result.sources:
            assert source.url, f"Source has empty url: {source!r}"

    async def test_source_urls_match_web_results(self) -> None:
        uc, _, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        urls = {s.url for s in result.sources}
        assert "https://globex.com/about" in urls

    async def test_sources_empty_when_search_fails(self) -> None:
        uc, _, _, _ = _make_uc(fail_search=True)
        result = await uc.execute(
            conversation_id=uuid4(),
            researched_company="Globex Corp",
        )
        # Sources come from web results; if search failed, no sources.
        assert result.sources == []
