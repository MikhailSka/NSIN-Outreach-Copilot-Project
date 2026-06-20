"""Integration tests for the FR-01 / RW-3 documents & goals HTTP API.

Uses the ``api_client`` fixture (defined in this module's conftest extension)
that routes HTTP requests through ASGITransport, overriding the DB session
dependency with the function-scoped ``db_session`` (rolled back per test).

RW-3 replaces the single active profile with MULTIPLE uploaded grounding
documents. Tests:
- POST /documents with a valid .md file + doc_type=cover_letter → 200, active true.
- GET /documents lists the uploaded document.
- A SECOND upload does NOT deactivate the first — GET /documents has 2.
- DELETE /documents/{id} → 204 and the document is gone.
- POST /documents with an empty .md file → 422.
- POST /documents with unsupported extension (cv.exe / cv.txt) → 422.
- PUT /goals with a target role → 200 and GET /goals reflects it (unchanged).
- Second PUT /goals updates (GET shows new values), no duplicate (unchanged).
"""

import io

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio(loop_scope="session")


def _md_file(name: str, content: bytes) -> dict:
    return {"file": (name, io.BytesIO(content), "text/markdown")}


# ---------------------------------------------------------------------------
# POST /documents — happy path
# ---------------------------------------------------------------------------


class TestPostDocumentHappyPath:
    async def test_upload_md_returns_200(self, api_client: AsyncClient) -> None:
        content = b"# My CV\n\nFive years in cloud architecture."
        response = await api_client.post(
            "/documents", files=_md_file("cv.md", content)
        )
        assert response.status_code == 200

    async def test_upload_with_doc_type_cover_letter(
        self, api_client: AsyncClient
    ) -> None:
        content = b"# Cover letter\n\nI am excited to apply."
        response = await api_client.post(
            "/documents",
            files=_md_file("letter.md", content),
            data={"doc_type": "cover_letter"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["doc_type"] == "cover_letter"
        assert data["is_active"] is True

    async def test_upload_default_doc_type_is_cv(
        self, api_client: AsyncClient
    ) -> None:
        content = b"# CV\n\nExperience."
        response = await api_client.post(
            "/documents", files=_md_file("resume.md", content)
        )
        assert response.json()["doc_type"] == "cv"

    async def test_upload_response_has_expected_fields(
        self, api_client: AsyncClient
    ) -> None:
        content = b"# My CV\n\nSolution Architect with 7 years."
        response = await api_client.post(
            "/documents", files=_md_file("cv.md", content)
        )
        data = response.json()
        for key in (
            "id",
            "filename",
            "doc_type",
            "format",
            "text_length",
            "is_active",
            "parsed_at",
        ):
            assert key in data

    async def test_upload_filename_reflected(self, api_client: AsyncClient) -> None:
        content = b"# CV\n\nContent."
        response = await api_client.post(
            "/documents", files=_md_file("my_resume.md", content)
        )
        assert response.json()["filename"] == "my_resume.md"

    async def test_upload_format_is_md(self, api_client: AsyncClient) -> None:
        content = b"# CV\n\nContent."
        response = await api_client.post(
            "/documents", files=_md_file("cv.md", content)
        )
        assert response.json()["format"] == "md"

    async def test_upload_text_length_nonzero(self, api_client: AsyncClient) -> None:
        content = b"# CV\n\nSome actual content."
        response = await api_client.post(
            "/documents", files=_md_file("cv.md", content)
        )
        assert response.json()["text_length"] > 0


# ---------------------------------------------------------------------------
# GET /documents — lists uploaded documents (no deactivation on second upload)
# ---------------------------------------------------------------------------


class TestListDocuments:
    async def test_get_lists_uploaded_document(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.post(
            "/documents", files=_md_file("cv.md", b"# CV\n\nContent.")
        )
        response = await api_client.get("/documents")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["filename"] == "cv.md"

    async def test_second_upload_keeps_both(self, api_client: AsyncClient) -> None:
        await api_client.post(
            "/documents", files=_md_file("cv.md", b"# CV v1\n\nFirst.")
        )
        await api_client.post(
            "/documents",
            files=_md_file("letter.md", b"# Letter\n\nSecond."),
            data={"doc_type": "cover_letter"},
        )
        data = (await api_client.get("/documents")).json()
        assert len(data) == 2
        # Both remain active — nothing was deactivated.
        assert all(d["is_active"] is True for d in data)
        assert {d["filename"] for d in data} == {"cv.md", "letter.md"}

    async def test_get_empty_when_none(self, api_client: AsyncClient) -> None:
        response = await api_client.get("/documents")
        assert response.status_code == 200
        assert response.json() == []


# ---------------------------------------------------------------------------
# DELETE /documents/{id}
# ---------------------------------------------------------------------------


class TestDeleteDocument:
    async def test_delete_returns_204_and_removes(
        self, api_client: AsyncClient
    ) -> None:
        created = (
            await api_client.post(
                "/documents", files=_md_file("cv.md", b"# CV\n\nContent.")
            )
        ).json()
        doc_id = created["id"]

        delete_resp = await api_client.delete(f"/documents/{doc_id}")
        assert delete_resp.status_code == 204

        listed = (await api_client.get("/documents")).json()
        assert all(d["id"] != doc_id for d in listed)

    async def test_delete_leaves_other_documents(
        self, api_client: AsyncClient
    ) -> None:
        keep = (
            await api_client.post(
                "/documents", files=_md_file("keep.md", b"# Keep\n\nA.")
            )
        ).json()
        drop = (
            await api_client.post(
                "/documents", files=_md_file("drop.md", b"# Drop\n\nB.")
            )
        ).json()

        await api_client.delete(f"/documents/{drop['id']}")
        listed = (await api_client.get("/documents")).json()
        assert len(listed) == 1
        assert listed[0]["id"] == keep["id"]


# ---------------------------------------------------------------------------
# Unsupported extension → 422
# ---------------------------------------------------------------------------


class TestPostDocumentUnsupportedFormat:
    async def test_exe_extension_returns_422(self, api_client: AsyncClient) -> None:
        response = await api_client.post(
            "/documents",
            files={
                "file": (
                    "cv.exe",
                    io.BytesIO(b"definitely not a cv"),
                    "application/octet-stream",
                )
            },
        )
        assert response.status_code == 422

    async def test_exe_extension_error_lists_accepted_formats(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.post(
            "/documents",
            files={
                "file": (
                    "virus.exe",
                    io.BytesIO(b"definitely not a cv"),
                    "application/octet-stream",
                )
            },
        )
        body = response.text
        assert "pdf" in body.lower() or "accepted" in body.lower()

    async def test_txt_extension_returns_422(self, api_client: AsyncClient) -> None:
        response = await api_client.post(
            "/documents",
            files={"file": ("cv.txt", io.BytesIO(b"plain text resume"), "text/plain")},
        )
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# Empty file → 422
# ---------------------------------------------------------------------------


class TestPostDocumentEmptyFile:
    async def test_empty_md_returns_422(self, api_client: AsyncClient) -> None:
        response = await api_client.post(
            "/documents", files=_md_file("empty.md", b"")
        )
        assert response.status_code == 422

    async def test_whitespace_only_md_returns_422(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.post(
            "/documents", files=_md_file("blank.md", b"   \n  ")
        )
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# PUT /goals → 200 and GET /goals reflects it (unchanged from FR-01)
# ---------------------------------------------------------------------------


class TestPutGoals:
    async def test_put_goals_returns_200(self, api_client: AsyncClient) -> None:
        payload = {
            "target_roles": ["Solution Architect"],
            "avoid_roles": [],
            "priorities": ["remote"],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        response = await api_client.put("/goals", json=payload)
        assert response.status_code == 200

    async def test_put_goals_get_reflects_target_role(
        self, api_client: AsyncClient
    ) -> None:
        payload = {
            "target_roles": ["Cloud Architect"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        await api_client.put("/goals", json=payload)
        get_response = await api_client.get("/goals")
        assert get_response.status_code == 200
        assert "Cloud Architect" in get_response.json()["target_roles"]

    async def test_put_goals_response_has_target_roles(
        self, api_client: AsyncClient
    ) -> None:
        payload = {
            "target_roles": ["SA"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        response = await api_client.put("/goals", json=payload)
        assert "target_roles" in response.json()

    async def test_put_goals_notes_persisted(self, api_client: AsyncClient) -> None:
        payload = {
            "target_roles": ["SA"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": "Warsaw-based roles preferred",
        }
        await api_client.put("/goals", json=payload)
        get_response = await api_client.get("/goals")
        assert get_response.json()["notes"] == "Warsaw-based roles preferred"


# ---------------------------------------------------------------------------
# Second PUT /goals updates, no duplicate (unchanged from FR-01)
# ---------------------------------------------------------------------------


class TestPutGoalsUpsert:
    async def test_second_put_updates_target_roles(
        self, api_client: AsyncClient
    ) -> None:
        first = {
            "target_roles": ["SA"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        second = {**first, "target_roles": ["Principal Engineer"]}
        await api_client.put("/goals", json=first)
        await api_client.put("/goals", json=second)
        get_response = await api_client.get("/goals")
        assert get_response.json()["target_roles"] == ["Principal Engineer"]

    async def test_second_put_preserves_id(self, api_client: AsyncClient) -> None:
        base = {
            "target_roles": ["SA"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        r1 = await api_client.put("/goals", json=base)
        r2 = await api_client.put("/goals", json={**base, "target_roles": ["TA"]})
        assert r1.json()["id"] == r2.json()["id"]

    async def test_second_put_does_not_create_duplicate(
        self, api_client: AsyncClient
    ) -> None:
        base = {
            "target_roles": ["SA"],
            "avoid_roles": [],
            "priorities": [],
            "deal_breakers": [],
            "allow_strategic_exceptions": True,
            "notes": None,
        }
        await api_client.put("/goals", json=base)
        await api_client.put("/goals", json={**base, "notes": "updated"})
        get_response = await api_client.get("/goals")
        assert isinstance(get_response.json(), dict)
        assert get_response.json()["notes"] == "updated"


# ---------------------------------------------------------------------------
# GET /goals — no goals yet → empty defaults (not 404 per spec)
# ---------------------------------------------------------------------------


class TestGetGoalsEmpty:
    async def test_get_goals_when_none_returns_200_with_defaults(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.get("/goals")
        assert response.status_code == 200
        data = response.json()
        assert "target_roles" in data
        assert isinstance(data["target_roles"], list)
