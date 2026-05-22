import asyncio
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, AsyncIterator

from app.schemas import ExecuteCommandResponse, SandboxSession

if TYPE_CHECKING:
    from app.features.mocking import MockingEngine


@dataclass
class TerminalChunk:
    data: str
    stream: str = "stdout"


class SandboxManager:
    def __init__(self, session_id: str, project_dir: Path, allow_host_subprocess: bool = False, target_url: str = "", mocking_engine: "MockingEngine | None" = None, backend_port: int = 3000) -> None:
        self.session = SandboxSession(id=session_id, project_dir=str(project_dir), target_url=target_url, status="running")
        self.project_dir = project_dir
        self.allow_host_subprocess = allow_host_subprocess
        self.mocking_engine = mocking_engine
        self.backend_port = backend_port

    def _mocking_env(self) -> dict[str, str]:
        """Build env vars that redirect AI/service SDKs to our local mock endpoints."""
        if not self.mocking_engine or not self.mocking_engine.state.enabled:
            return {}
        base = f"http://127.0.0.1:{self.backend_port}"
        return {
            "OPENAI_BASE_URL": f"{base}/v1/mock/openai/v1",
            "OPENAI_API_BASE": f"{base}/v1/mock/openai/v1",
            "OPENAI_API_KEY": "sk-agentdesk-mock",
            "ANTHROPIC_BASE_URL": f"{base}/v1/mock/anthropic",
            "ANTHROPIC_API_KEY": "sk-ant-agentdesk-mock",
            "STRIPE_API_KEY": "sk_test_agentdesk_mock",
        }

    def get_session(self) -> SandboxSession:
        return self.session

    def resolve_workdir(self, workdir: str | None = None) -> Path:
        if not workdir or workdir == "/workspace":
            return self.project_dir
        relative = workdir.removeprefix("/workspace").lstrip("/\\")
        resolved = (self.project_dir / relative).resolve()
        if resolved != self.project_dir and self.project_dir not in resolved.parents:
            raise ValueError("Working directory escapes workspace")
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError("Working directory does not exist")
        return resolved

    async def execute(self, command: str, timeout: int = 30, workdir: str | None = None) -> ExecuteCommandResponse:
        started = time.perf_counter()
        if not self.allow_host_subprocess:
            return ExecuteCommandResponse(
                stdout="",
                stderr="Command execution is disabled in demo mode. Enable AGENTDESK_ENABLE_HOST_SUBPROCESS=true only for trusted local development.",
                exit_code=126,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )

        process = await asyncio.create_subprocess_shell(
            command,
            cwd=self.resolve_workdir(workdir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, **self._mocking_env()},
        )
        try:
            stdout_raw, stderr_raw = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except TimeoutError:
            process.kill()
            stdout_raw, stderr_raw = await process.communicate()
            return ExecuteCommandResponse(
                stdout=stdout_raw.decode(errors="replace"),
                stderr=stderr_raw.decode(errors="replace") + "\nCommand timed out.",
                exit_code=124,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )

        return ExecuteCommandResponse(
            stdout=stdout_raw.decode(errors="replace"),
            stderr=stderr_raw.decode(errors="replace"),
            exit_code=process.returncode or 0,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    async def execute_stream(self, command: str, timeout: int = 300, workdir: str | None = None) -> AsyncIterator[TerminalChunk]:
        if not self.allow_host_subprocess:
            yield TerminalChunk(
                data=(
                    "Command execution is disabled. Set AGENTDESK_ENABLE_HOST_SUBPROCESS=true "
                    "for trusted local development.\r\n"
                ),
                stream="stderr",
            )
            return

        process = await asyncio.create_subprocess_shell(
            command,
            cwd=self.resolve_workdir(workdir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, **self._mocking_env()},
        )

        async def read_stream(stream: asyncio.StreamReader | None, stream_name: str, queue: asyncio.Queue[TerminalChunk]) -> None:
            if stream is None:
                return
            while True:
                chunk = await stream.readline()
                if not chunk:
                    break
                await queue.put(TerminalChunk(data=chunk.decode(errors="replace").replace("\n", "\r\n"), stream=stream_name))

        queue: asyncio.Queue[TerminalChunk] = asyncio.Queue()
        stdout_task = asyncio.create_task(read_stream(process.stdout, "stdout", queue))
        stderr_task = asyncio.create_task(read_stream(process.stderr, "stderr", queue))
        wait_task = asyncio.create_task(process.wait())
        deadline_task = asyncio.create_task(asyncio.sleep(timeout))

        try:
            while True:
                if deadline_task.done() and process.returncode is None:
                    process.kill()
                    yield TerminalChunk(data="\r\nCommand timed out.\r\n", stream="stderr")
                    break

                if wait_task.done() and queue.empty():
                    break

                try:
                    yield await asyncio.wait_for(queue.get(), timeout=0.1)
                except TimeoutError:
                    continue
        finally:
            await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
            deadline_task.cancel()
            if process.returncode is None:
                process.kill()
                await process.wait()

        exit_code = await wait_task
        if exit_code != 0:
            yield TerminalChunk(data=f"\r\nProcess exited with code {exit_code}.\r\n", stream="stderr")
