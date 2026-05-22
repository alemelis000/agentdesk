import pytest

from app.sandbox.filesystem import WorkspaceFilesystem


@pytest.mark.asyncio
async def test_read_write_file(tmp_path):
    filesystem = WorkspaceFilesystem(tmp_path)

    bytes_written = await filesystem.write_text("/workspace/src/server.js", "console.log('ok')\n")
    content = await filesystem.read_text("/workspace/src/server.js")

    assert bytes_written == len("console.log('ok')\n")
    assert content == "console.log('ok')\n"


def test_rejects_path_traversal(tmp_path):
    filesystem = WorkspaceFilesystem(tmp_path)

    with pytest.raises(Exception):
        filesystem.resolve_path("/workspace/../../secret.txt")
