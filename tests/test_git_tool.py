from agent.tools.git_tool import GitTool
import tempfile
from pathlib import Path


def test_git_init_status_commit_roundtrip():
    tmp = Path(tempfile.mkdtemp())
    git = GitTool(tmp)
    git.init_if_needed()
    git._terminal.run("git config user.email test@example.com")
    git._terminal.run("git config user.name Test")

    (tmp / "file.txt").write_text("hello")
    git.add(".")
    result = git.commit("initial commit")
    assert result.returncode == 0

    log = git.log()
    assert "initial commit" in log.stdout
