"""DockerSandboxManager — executes commands inside an isolated Docker container.

Falls back to a warning if Docker is unavailable or the image pull fails.
Usage: set AGENTDESK_SANDBOX_MODE=docker to activate.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

from app.schemas import ExecuteCommandResponse, SandboxSession
from app.sandbox.manager import SandboxManager, TerminalChunk

logger = logging.getLogger(__name__)

SANDBOX_IMAGE = os.getenv("AGENTDESK_DOCKER_IMAGE", "python:3.12-slim")
CONTAINER_WORKDIR = "/workspace"


class DockerSandboxManager(SandboxManager):
    """SandboxManager that runs commands inside a Docker container."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._container_id: str | None = None
        self._docker_available: bool = False
        self._session.status = "idle"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start_container(self) -> bool:
        """Pull image and start a long-running container. Returns True on success."""
        try:
            import docker  # type: ignore
        except ImportError:
            logger.warning("docker SDK not installed — pip install docker")
            return False

        try:
            client = docker.from_env()
            client.ping()
        except Exception as e:
            logger.warning("docker_unavailable", extra={"error": str(e)})
            return False

        try:
            logger.info("docker_pulling_image", extra={"image": SANDBOX_IMAGE})
            client.images.pull(SANDBOX_IMAGE)
            container = client.containers.run(
                SANDBOX_IMAGE,
                command="tail -f /dev/null",
                detach=True,
                remove=True,
                working_dir=CONTAINER_WORKDIR,
                volumes={str(self.project_dir): {"bind": CONTAINER_WORKDIR, "mode": "rw"}},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="1g",
                nano_cpus=int(2e9),
                network_mode="none",
            )
            self._container_id = container.id
            self._docker_available = True
            self._session.status = "running"
            logger.info("docker_container_started", extra={"container_id": self._container_id[:12]})
            return True
        except Exception as e:
            logger.exception("docker_start_failed", extra={"error": str(e)})
            return False

    async def stop_container(self) -> None:
        if not self._container_id:
            return
        try:
            import docker
            client = docker.from_env()
            container = client.containers.get(self._container_id)
            container.stop(timeout=5)
        except Exception:
            pass
        self._container_id = None
        self._docker_available = False

    # ------------------------------------------------------------------
    # Command execution (overrides SandboxManager)
    # ------------------------------------------------------------------

    async def execute(self, command: str, timeout: int = 30, workdir: str | None = None) -> ExecuteCommandResponse:
        if not self._docker_available or not self._container_id:
            return ExecuteCommandResponse(
                stdout="",
                stderr="Docker sandbox not available. Run start_container() first or check Docker installation.",
                exit_code=126,
                duration_ms=0,
            )

        started = time.perf_counter()
        try:
            import docker
            client = docker.from_env()
            container = client.containers.get(self._container_id)
            cwd = CONTAINER_WORKDIR if not workdir else f"{CONTAINER_WORKDIR}/{workdir.removeprefix('/workspace').lstrip('/')}"
            exit_code, output = container.exec_run(
                cmd=["sh", "-c", command],
                workdir=cwd,
                environment=self._mocking_env(),
                demux=True,
                timeout=timeout,
            )
            stdout_b, stderr_b = output if isinstance(output, tuple) else (output, b"")
            return ExecuteCommandResponse(
                stdout=(stdout_b or b"").decode("utf-8", errors="replace"),
                stderr=(stderr_b or b"").decode("utf-8", errors="replace"),
                exit_code=exit_code or 0,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except Exception as e:
            return ExecuteCommandResponse(
                stdout="",
                stderr=f"Docker execution error: {e}",
                exit_code=1,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )

    async def execute_stream(self, command: str, timeout: int = 300, workdir: str | None = None):
        if not self._docker_available:
            yield TerminalChunk(data="Docker sandbox not available.\r\n", stream="stderr")
            return

        result = await self.execute(command, timeout=timeout, workdir=workdir)
        if result.stdout:
            yield TerminalChunk(data=result.stdout.replace("\n", "\r\n"), stream="stdout")
        if result.stderr:
            yield TerminalChunk(data=result.stderr.replace("\n", "\r\n"), stream="stderr")
        if result.exit_code != 0:
            yield TerminalChunk(data=f"\r\nProcess exited with code {result.exit_code}.\r\n", stream="stderr")
