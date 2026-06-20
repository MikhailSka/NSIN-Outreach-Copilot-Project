"""Hardening tests from the FR-05 code review (data integrity).

The reviewer also flagged empty `summary`; we deliberately keep empty summaries
acceptable (an explicit decision encoded in test_schema.py) — an empty summary is
unhelpful but not fabricated, so it is not an NFR-06 violation.
"""

from uuid import uuid4

import pytest

from features.extraction.application.use_cases.edit_extraction import EditExtraction
from features.extraction.domain.models import Extraction
from shared.errors import ValidationError
from tests.fakes.extraction_fakes import InMemoryExtractionRepository


async def test_edit_extraction_rejects_non_editable_field() -> None:
    # A caller must not be able to overwrite the identity via an edit.
    conversation_id = uuid4()
    repo = InMemoryExtractionRepository()
    await repo.upsert(Extraction(conversation_id=conversation_id, summary="seed"))

    with pytest.raises(ValidationError):
        await EditExtraction(repo).execute(conversation_id=conversation_id, id=uuid4())


async def test_edit_extraction_rejects_overwriting_edit_flag() -> None:
    # ...nor silently undo the re-extraction guard by flipping edited_by_user.
    conversation_id = uuid4()
    repo = InMemoryExtractionRepository()
    await repo.upsert(Extraction(conversation_id=conversation_id, summary="seed"))

    with pytest.raises(ValidationError):
        await EditExtraction(repo).execute(
            conversation_id=conversation_id, edited_by_user=False
        )
