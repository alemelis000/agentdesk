import pytest

from app.sandbox.manager import SandboxManager


def test_resolves_workspace_workdir(tmp_path):
    nested = tmp_path / "packages"
    nested.mkdir()
    manager = SandboxManager("session", tmp_path, allow_host_subprocess=True)

    assert manager.resolve_workdir("/workspace/packages") == nested.resolve()


def test_rejects_workdir_escape(tmp_path):
    manager = SandboxManager("session", tmp_path, allow_host_subprocess=True)

    with pytest.raises(ValueError):
        manager.resolve_workdir("/workspace/../../outside")
