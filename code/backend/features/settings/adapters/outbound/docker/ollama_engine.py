"""Docker-backed Ollama engine control (SET-2 "Start Ollama" button).

Implements :class:`~features.settings.application.ports.outbound.OllamaEngine` by
talking to the Docker daemon through the socket mounted into the API container
(`docker-compose.yml` → ``/var/run/docker.sock``). It boots the bundled Ollama
container on the compose network so the API reaches it at ``http://ollama:11434``
(Docker DNS resolves the container name on a user-defined network).

The backend cannot start the *host's* ``ollama serve`` process — container
isolation forbids it — but with Docker access it CAN start a sibling Ollama
container, which is what the UI's "Start Ollama" button drives. The blocking
docker-py calls run in a worker thread so the event loop is never blocked.

**Compute device (SET-2):** the caller passes ``use_gpu`` to ``ensure_running``
— resolved from the persisted ``ollama_device`` setting (default GPU). True
reserves the host NVIDIA GPU for the container so inference runs on the
accelerator instead of pegging the CPU/RAM; False starts it with no device
request (CPU inference) — e.g. on a machine without a supported GPU. The passed
value is authoritative (it supersedes the legacy ``OLLAMA_DEVICE`` env var). If a
container already exists with a *different* device than requested, it is
recreated so the choice always takes effect.
"""

import asyncio
import os

import docker
from docker.errors import APIError, NotFound

from shared.errors import ProviderError

_DEFAULT_NETWORK = "code_default"
_DEFAULT_VOLUME = "code_ollama_data"
_DEFAULT_INTERNAL_URL = "http://ollama:11434"


class DockerOllamaEngine:
    """Starts the bundled Ollama container via the mounted Docker socket (SET-2)."""

    def __init__(
        self,
        container_name: str = "ollama",
        image: str = "ollama/ollama",
    ) -> None:
        self._name = container_name
        self._image = image
        self._network = os.environ.get("OLLAMA_COMPOSE_NETWORK", _DEFAULT_NETWORK)
        self._volume = os.environ.get("OLLAMA_DATA_VOLUME", _DEFAULT_VOLUME)
        self._base_url = os.environ.get("OLLAMA_INTERNAL_URL", _DEFAULT_INTERNAL_URL)

    async def ensure_running(self, *, use_gpu: bool) -> str:
        await asyncio.to_thread(self._ensure_running_sync, use_gpu)
        return self._base_url

    def _ensure_running_sync(self, use_gpu: bool) -> None:
        try:
            client = docker.from_env()
        except Exception as exc:  # noqa: BLE001 - surface a clear cause
            raise ProviderError(
                f"Could not reach Docker from the backend: {exc}"
            ) from exc
        try:
            existing = self._get_existing(client)
            if existing is not None:
                # Recreate only when the device preference changed; otherwise just
                # ensure it's running (cheap, and preserves the container + volume).
                if self._container_has_gpu(existing) == use_gpu:
                    if existing.status != "running":
                        existing.start()
                    return
                existing.remove(force=True)
            self._run_container(client, use_gpu)
        except APIError as exc:
            detail = getattr(exc, "explanation", None) or str(exc)
            raise ProviderError(f"Failed to start Ollama: {detail}") from exc
        finally:
            client.close()

    def _run_container(self, client: "docker.DockerClient", use_gpu: bool) -> None:  # type: ignore[name-defined]
        kwargs: dict = {
            "name": self._name,
            "detach": True,
            "network": self._network,
            "ports": {"11434/tcp": 11434},
            "volumes": {self._volume: {"bind": "/root/.ollama", "mode": "rw"}},
            "restart_policy": {"Name": "unless-stopped"},
        }
        if use_gpu:
            # Reserve every NVIDIA GPU for the container (equivalent to
            # ``docker run --gpus all``); Ollama auto-detects and uses it.
            kwargs["device_requests"] = [
                docker.types.DeviceRequest(count=-1, capabilities=[["gpu"]])
            ]
        client.containers.run(self._image, **kwargs)

    @staticmethod
    def _container_has_gpu(container: "docker.models.containers.Container") -> bool:  # type: ignore[name-defined]
        """Whether an existing container was started with a GPU device request."""
        host_config = container.attrs.get("HostConfig") or {}
        return bool(host_config.get("DeviceRequests"))

    def _get_existing(self, client: "docker.DockerClient"):  # type: ignore[name-defined]
        try:
            return client.containers.get(self._name)
        except NotFound:
            return None
