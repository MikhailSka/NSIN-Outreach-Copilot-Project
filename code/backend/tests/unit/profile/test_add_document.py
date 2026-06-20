"""Unit tests for the RW-3 document use cases (AddDocument / ListDocuments /
DeleteDocument).

RW-3 changes FR-01 from a single active profile to MULTIPLE uploaded documents
(CV, cover letter, others), where every active document feeds the AI grounding.

All dependencies are replaced with in-memory fakes — no database, filesystem, or
network. Tests cover:
- Happy add: valid content → active Profile stored with the requested doc_type.
- Empty/whitespace text → ValidationError raised, nothing persisted.
- A SECOND add does NOT deactivate the first — both remain active, ``list`` returns
  both, and ``get_grounding_text`` concatenates both documents' text.
- ListDocuments returns every stored document (newest first).
- DeleteDocument removes a document; deleting an unknown id raises NotFoundError.
"""

import pytest

from features.profile.application.use_cases.add_document import AddDocument
from features.profile.application.use_cases.delete_document import DeleteDocument
from features.profile.application.use_cases.list_documents import ListDocuments
from features.profile.domain.models import Profile
from shared.db.enums import ProfileDocType, ProfileFormat
from shared.errors import NotFoundError, ValidationError
from tests.fakes.profile_fakes import FakeDocumentExtractor, InMemoryProfileRepository

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_add(
    extracted_text: str = "Some CV content",
) -> tuple[AddDocument, InMemoryProfileRepository]:
    extractor = FakeDocumentExtractor(text=extracted_text)
    documents = InMemoryProfileRepository()
    uc = AddDocument(extractor=extractor, documents=documents)
    return uc, documents


# ---------------------------------------------------------------------------
# AddDocument — happy path
# ---------------------------------------------------------------------------


class TestAddDocumentHappyPath:
    async def test_returns_profile_domain_object(self) -> None:
        uc, _ = _make_add("Full CV text here")
        result = await uc.execute(
            filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"%PDF-1.4"
        )
        assert isinstance(result, Profile)

    async def test_returned_document_is_active(self) -> None:
        uc, _ = _make_add("Some text")
        result = await uc.execute(
            filename="cv.docx", fmt=ProfileFormat.docx, content=b"docx bytes"
        )
        assert result.is_active is True

    async def test_default_doc_type_is_cv(self) -> None:
        uc, _ = _make_add("text")
        result = await uc.execute(
            filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
        )
        assert result.doc_type is ProfileDocType.cv

    async def test_doc_type_preserved(self) -> None:
        uc, _ = _make_add("text")
        result = await uc.execute(
            filename="letter.md",
            fmt=ProfileFormat.md,
            content=b"# Letter",
            doc_type=ProfileDocType.cover_letter,
        )
        assert result.doc_type is ProfileDocType.cover_letter

    async def test_returned_document_raw_text_equals_extracted(self) -> None:
        expected = "This is my experience"
        uc, _ = _make_add(expected)
        result = await uc.execute(
            filename="cv.md", fmt=ProfileFormat.md, content=b"# CV"
        )
        assert result.raw_text == expected

    async def test_returned_document_filename_preserved(self) -> None:
        uc, _ = _make_add("text")
        result = await uc.execute(
            filename="my_resume.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
        )
        assert result.filename == "my_resume.pdf"

    async def test_document_has_server_assigned_id(self) -> None:
        uc, _ = _make_add("text")
        result = await uc.execute(
            filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
        )
        assert result.id is not None

    async def test_document_is_persisted_in_repository(self) -> None:
        uc, documents = _make_add("content")
        result = await uc.execute(
            filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
        )
        assert result.id is not None  # set by the repository on persist
        stored = await documents.get(result.id)
        assert stored is not None
        assert stored.raw_text == "content"


# ---------------------------------------------------------------------------
# AddDocument — empty / whitespace text
# ---------------------------------------------------------------------------


class TestAddDocumentEmptyText:
    async def test_empty_string_raises_validation_error(self) -> None:
        uc, _ = _make_add(extracted_text="")
        with pytest.raises(ValidationError):
            await uc.execute(
                filename="scanned.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
            )

    async def test_whitespace_only_raises_validation_error(self) -> None:
        uc, _ = _make_add(extracted_text="   \n\t  ")
        with pytest.raises(ValidationError):
            await uc.execute(
                filename="blank.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
            )

    async def test_empty_text_nothing_added_to_repo(self) -> None:
        uc, documents = _make_add(extracted_text="")
        with pytest.raises(ValidationError):
            await uc.execute(
                filename="scanned.pdf", fmt=ProfileFormat.pdf, content=b"bytes"
            )
        assert documents.all_documents() == []


# ---------------------------------------------------------------------------
# RW-3 core: a second add does NOT deactivate the first
# ---------------------------------------------------------------------------


class TestAddDocumentKeepsAll:
    async def test_second_add_keeps_both_active(self) -> None:
        uc, documents = _make_add("text")
        await uc.execute(filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"b1")
        await uc.execute(
            filename="letter.pdf",
            fmt=ProfileFormat.pdf,
            content=b"b2",
            doc_type=ProfileDocType.cover_letter,
        )
        assert documents.active_count() == 2

    async def test_list_returns_both_documents(self) -> None:
        uc, documents = _make_add("text")
        await uc.execute(filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"b1")
        await uc.execute(filename="cv2.pdf", fmt=ProfileFormat.pdf, content=b"b2")
        listed = await documents.list()
        assert len(listed) == 2

    async def test_grounding_text_concatenates_both(self) -> None:
        # Each add gets distinct text so we can prove BOTH feed the grounding.
        extractor = FakeDocumentExtractor()  # placeholder, replaced per-call below
        documents = InMemoryProfileRepository()

        cv_uc = AddDocument(
            extractor=FakeDocumentExtractor(text="CV: ten years of Python."),
            documents=documents,
        )
        letter_uc = AddDocument(
            extractor=FakeDocumentExtractor(text="Letter: motivated and remote-first."),
            documents=documents,
        )
        await cv_uc.execute(filename="cv.md", fmt=ProfileFormat.md, content=b"x")
        await letter_uc.execute(
            filename="letter.md",
            fmt=ProfileFormat.md,
            content=b"y",
            doc_type=ProfileDocType.cover_letter,
        )

        grounding = await documents.get_grounding_text()
        assert "ten years of Python" in grounding
        assert "motivated and remote-first" in grounding
        # Each document carries a header naming its doc_type + filename.
        assert "cv: cv.md" in grounding
        assert "cover_letter: letter.md" in grounding
        del extractor

    async def test_grounding_text_empty_when_no_documents(self) -> None:
        _, documents = _make_add("text")
        assert await documents.get_grounding_text() == ""


# ---------------------------------------------------------------------------
# ListDocuments
# ---------------------------------------------------------------------------


class TestListDocuments:
    async def test_empty_when_none(self) -> None:
        _, documents = _make_add("text")
        uc = ListDocuments(documents=documents)
        assert await uc.execute() == []

    async def test_lists_all_added(self) -> None:
        add, documents = _make_add("text")
        await add.execute(filename="a.pdf", fmt=ProfileFormat.pdf, content=b"a")
        await add.execute(filename="b.pdf", fmt=ProfileFormat.pdf, content=b"b")
        uc = ListDocuments(documents=documents)
        result = await uc.execute()
        assert {d.filename for d in result} == {"a.pdf", "b.pdf"}


# ---------------------------------------------------------------------------
# DeleteDocument
# ---------------------------------------------------------------------------


class TestDeleteDocument:
    async def test_delete_removes_document(self) -> None:
        add, documents = _make_add("text")
        doc = await add.execute(
            filename="cv.pdf", fmt=ProfileFormat.pdf, content=b"a"
        )
        assert doc.id is not None
        uc = DeleteDocument(documents=documents)
        await uc.execute(doc.id)
        assert await documents.get(doc.id) is None

    async def test_delete_leaves_others_intact(self) -> None:
        add, documents = _make_add("text")
        keep = await add.execute(
            filename="keep.pdf", fmt=ProfileFormat.pdf, content=b"a"
        )
        drop = await add.execute(
            filename="drop.pdf", fmt=ProfileFormat.pdf, content=b"b"
        )
        assert drop.id is not None
        uc = DeleteDocument(documents=documents)
        await uc.execute(drop.id)
        remaining = await documents.list()
        assert len(remaining) == 1
        assert remaining[0].id == keep.id

    async def test_delete_unknown_raises_not_found(self) -> None:
        from uuid import uuid4

        _, documents = _make_add("text")
        uc = DeleteDocument(documents=documents)
        with pytest.raises(NotFoundError):
            await uc.execute(uuid4())
