import tempfile
from pathlib import Path

import pytest

from agent.tools.filesystem import FilesystemTool, PathEscapeError
from agent.tools.policy import ApprovalRequired
from agent.tools.terminal import TerminalTool


def make_fs():
    tmp = tempfile.mkdtemp()
    return FilesystemTool(tmp), Path(tmp)


def test_write_and_read_new_file():
    fs, root = make_fs()
    result = fs.write_file("hello.txt", "hi there")
    assert result.previous_content is None
    assert fs.read_file("hello.txt") == "hi there"


def test_overwrite_requires_approval():
    fs, root = make_fs()
    fs.write_file("hello.txt", "v1")
    with pytest.raises(ApprovalRequired):
        fs.write_file("hello.txt", "v2")
    # With approval it succeeds and captures previous content for rollback.
    result = fs.write_file("hello.txt", "v2", approved=True)
    assert result.previous_content == "v1"
    assert fs.read_file("hello.txt") == "v2"


def test_delete_requires_approval_and_restore_works():
    fs, root = make_fs()
    fs.write_file("a.txt", "content")
    with pytest.raises(ApprovalRequired):
        fs.delete_file("a.txt")
    previous = fs.delete_file("a.txt", approved=True)
    assert previous == "content"
    assert not (root / "a.txt").exists()
    fs.restore_file("a.txt", previous)
    assert fs.read_file("a.txt") == "content"


def test_path_escape_is_rejected():
    fs, root = make_fs()
    with pytest.raises(PathEscapeError):
        fs.read_file("../../etc/passwd")


def test_terminal_runs_within_sandbox_cwd():
    fs, root = make_fs()
    terminal = TerminalTool(root)
    result = terminal.run("pwd")
    assert str(root) in result.stdout


def test_terminal_destructive_command_requires_approval():
    fs, root = make_fs()
    terminal = TerminalTool(root)
    with pytest.raises(ApprovalRequired):
        terminal.run("rm -rf some_dir")
    result = terminal.run("rm -rf some_dir", approved=True)
    assert result.returncode in (0, 1)  # dir may not exist; just confirm it ran
