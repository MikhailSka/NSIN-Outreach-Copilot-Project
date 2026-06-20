"""Unit tests for the Docker-backed Ollama engine adapter (SET-2 device control).

``DockerOllamaEngine.ensure_running(use_gpu=...)`` boots the bundled Ollama
container via docker-py. These tests mock ``docker.from_env`` (no Docker daemon
is touched) and assert the device wiring: a GPU start adds a ``device_requests``
reservation, a CPU start adds none, and an existing container on a *different*
device is recreated so the choice always takes effect.
"""

from types import SimpleNamespace
from typing import Any

import pytest

from features.settings.adapters.outbound.docker import ollama_engine
from features.settings.adapters.outbound.docker.ollama_engine import DockerOllamaEngine


class FakeContainers:
    """Stands in for ``client.containers``: records ``run`` kwargs, scripts ``get``."""

    def __init__(self, existing: Any | None = None) -> None:
        self._existing = existing
        self.run_calls: list[dict[str, Any]] = []

    def get(self, name: str) -> Any:
        if self._existing is None:
            from docker.errors import NotFound

            raise NotFound(f"no such container: {name}")
        return self._existing

    def run(self, image: str, **kwargs: Any) -> None:
        self.run_calls.append(kwargs)


class FakeClient:
    """Stands in for the docker-py client returned by ``docker.from_env``."""

    def __init__(self, containers: FakeContainers) -> None:
        self.containers = containers
        self.closed = False

    def close(self) -> None:
        self.closed = True


def _patch_docker(monkeypatch: pytest.MonkeyPatch, client: FakeClient) -> None:
    monkeypatch.setattr(ollama_engine.docker, "from_env", lambda: client)


class TestRunsFreshContainer:
    def test_gpu_start_adds_device_requests(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        containers = FakeContainers(existing=None)  # no container yet → run fresh
        _patch_docker(monkeypatch, FakeClient(containers))

        DockerOllamaEngine()._ensure_running_sync(use_gpu=True)

        assert len(containers.run_calls) == 1
        # GPU reservation present (equivalent to ``docker run --gpus all``).
        assert "device_requests" in containers.run_calls[0]
        assert containers.run_calls[0]["device_requests"]

    def test_cpu_start_omits_device_requests(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        containers = FakeContainers(existing=None)
        _patch_docker(monkeypatch, FakeClient(containers))

        DockerOllamaEngine()._ensure_running_sync(use_gpu=False)

        assert len(containers.run_calls) == 1
        # No device request on CPU — Ollama runs on the CPU.
        assert "device_requests" not in containers.run_calls[0]


class TestRecreatesOnDeviceMismatch:
    def test_existing_cpu_container_recreated_for_gpu(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        removed: list[bool] = []
        # Existing container has NO device request (started on CPU)…
        existing = SimpleNamespace(
            status="running",
            attrs={"HostConfig": {"DeviceRequests": []}},
            start=lambda: None,
            remove=lambda force: removed.append(force),
        )
        containers = FakeContainers(existing=existing)
        _patch_docker(monkeypatch, FakeClient(containers))

        # …a GPU start must remove it and run a fresh GPU container.
        DockerOllamaEngine()._ensure_running_sync(use_gpu=True)

        assert removed == [True]
        assert len(containers.run_calls) == 1
        assert "device_requests" in containers.run_calls[0]

    def test_existing_matching_container_is_not_recreated(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        started: list[bool] = []
        # Existing container already has a GPU device request and is stopped…
        existing = SimpleNamespace(
            status="exited",
            attrs={"HostConfig": {"DeviceRequests": [{"Capabilities": [["gpu"]]}]}},
            start=lambda: started.append(True),
            remove=lambda force: None,
        )
        containers = FakeContainers(existing=existing)
        _patch_docker(monkeypatch, FakeClient(containers))

        # …a GPU start just (re)starts it; it never runs a new container.
        DockerOllamaEngine()._ensure_running_sync(use_gpu=True)

        assert started == [True]
        assert containers.run_calls == []
