import os

# Ensure the suite never touches a live model regardless of local .env.
os.environ.setdefault("LLM_PROVIDER", "fake")

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest_asyncio.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
