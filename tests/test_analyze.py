import os
import time
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

from sosig.main import app
from sosig.core.db import get_db
from sosig.core.models import Repository
from sosig.utils.gh_repo_service import resolve_source

runner = CliRunner()

GH_STUB = """#!/bin/sh
if [ "$1 $2" = "repo clone" ]; then
    [ -d "$REMOTES/$3" ] || { echo "not found" >&2; exit 1; }
    exec git clone -q "$REMOTES/$3" "$4"
fi
case "$*" in
    *stargazerCount*) echo "{\\"stargazerCount\\": $(cat stars)}" ;;
    *owner*) echo "{\\"owner\\": {\\"login\\": \\"$(cat owner)\\"}}" ;;
    *issues*) echo '{"issues": {"totalCount": 0}}' ;;
esac
"""


def make_repo(path, owner, stars):
    path.mkdir(parents=True)
    (path / "owner").write_text(owner)
    (path / "stars").write_text(str(stars))
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "--no-verify", "-m", "init"]):
        subprocess.run([*git, *args], cwd=path, check=True)


@pytest.fixture
def remotes(tmp_path, monkeypatch):
    """Serve alice/cli and bob/cli through a stub `gh`, backed by a temporary database"""
    root = tmp_path / "remotes"
    make_repo(root / "alice" / "cli", "alice", 10)
    make_repo(root / "bob" / "cli", "bob", 99)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(GH_STUB)
    (bin_dir / "gh").chmod(0o755)

    monkeypatch.setenv("REMOTES", str(root))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    yield root
    get_db().engine.dispose()


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "workspace"
    path.mkdir()
    (path / "keep").write_text("important")
    return path


def analyze(workspace, *args):
    return runner.invoke(app, ["gh", "analyze", *args, "--workspace", str(workspace)])


def stored_rows():
    with get_db().get_session() as session:
        return {r.path: (r.name, r.username, r.stars) for r in session.query(Repository).all()}


@pytest.mark.parametrize("repo, exit_code", [("alice/cli", 0), ("does-not-exist/xyz", 1)])
def test_workspace_contents_survive(remotes, workspace, repo, exit_code):
    assert analyze(workspace, repo).exit_code == exit_code
    assert [p.name for p in workspace.iterdir()] == ["keep"]


def test_no_cleanup_keeps_clone_and_can_be_repeated(remotes, workspace):
    for _ in range(2):
        assert analyze(workspace, "alice/cli", "--no-cleanup", "--force").exit_code == 0
    assert len(list(workspace.glob("run-*/0/cli/.git"))) == 2


@pytest.mark.parametrize("batched", [True, False])
def test_same_named_remotes_are_stored_separately(remotes, workspace, batched):
    for args in [["alice/cli", "bob/cli"]] if batched else [["alice/cli"], ["bob/cli"]]:
        assert analyze(workspace, *args).exit_code == 0
    assert stored_rows() == {"alice/cli": ("cli", "alice", 10), "bob/cli": ("cli", "bob", 99)}


def test_dot_is_stored_by_absolute_path(remotes, workspace, monkeypatch):
    for owner in ("alice", "bob"):
        monkeypatch.chdir(remotes / owner / "cli")
        assert analyze(workspace, ".").exit_code == 0
    assert stored_rows() == {
        str((remotes / "alice" / "cli").resolve()): ("cli", "alice", 10),
        str((remotes / "bob" / "cli").resolve()): ("cli", "bob", 99),
    }


def test_batch_continues_past_failure_and_exits_nonzero(remotes, workspace):
    result = analyze(workspace, "does-not-exist/xyz", "bob/cli")
    assert result.exit_code == 1
    assert "Failed to analyze 1 of 2" in result.output
    assert list(stored_rows()) == ["bob/cli"]


def test_fresh_result_is_reused_without_cloning(remotes, workspace):
    assert analyze(workspace, "alice/cli").exit_code == 0
    shutil.rmtree(remotes / "alice")
    assert analyze(workspace, "alice/cli").exit_code == 0
    assert analyze(workspace, "alice/cli", "--force").exit_code == 1


def test_expired_result_is_analyzed_again_and_keeps_its_group(remotes, workspace):
    assert analyze(workspace, "alice/cli", "--group", "tools").exit_code == 0
    with get_db().get_session() as session:
        session.query(Repository).update({"last_analyzed": time.time() - 25 * 3600, "stars": 0})

    assert analyze(workspace, "alice/cli").exit_code == 0
    with get_db().get_session() as session:
        repo = session.query(Repository).one()
        assert (repo.stars, repo.group) == (10, "tools")
        assert repo.to_metrics().last_analyzed > time.time() - 60


def test_unexpected_error_exits_nonzero(workspace, mocker):
    mocker.patch("sosig.commands.gh_cmds._init_services", side_effect=RuntimeError("boom"))
    assert analyze(workspace, "alice/cli").exit_code == 1


@pytest.mark.parametrize(
    "source",
    [
        "Owner/Repo",
        "github.com/Owner/Repo",
        "https://github.com/Owner/Repo",
        "https://github.com/Owner/Repo.git",
        "https://github.com/Owner/Repo/",
        "git@github.com:Owner/Repo.git",
        "ssh://git@github.com/Owner/Repo.git",
    ],
)
def test_remote_forms_share_one_identifier(source):
    assert resolve_source(source) == ("owner/repo", "Repo")


def test_other_hosts_stay_in_the_identifier():
    assert resolve_source("https://git.example.com/Owner/Repo") == ("git.example.com/owner/repo", "Repo")
