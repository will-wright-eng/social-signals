import os
import time
import subprocess

import pytest

from sosig.core.db import get_db
from sosig.utils.gh_utils import (
    GitHubAPIError,
    GitCommandError,
    GitHubAnalyzerImpl,
    DefaultCommandRunner,
)
from sosig.core.interfaces import RepoMetrics


class FailingCommandRunner:
    def run_command(self, command, cwd):
        raise GitCommandError(message="Command execution failed", command=" ".join(command), returncode=1)


@pytest.fixture
def analyzer(tmp_path):
    return GitHubAnalyzerImpl(str(tmp_path), command_runner=FailingCommandRunner())


def test_open_issues_falls_back_to_zero_when_gh_fails(analyzer):
    assert analyzer.get_open_issues() == 0


def test_stars_raises_github_api_error_when_gh_fails(analyzer):
    with pytest.raises(GitHubAPIError) as exc_info:
        analyzer.get_stars()
    assert exc_info.value.status_code == 1


def test_username_raises_github_api_error_when_gh_fails(analyzer):
    with pytest.raises(GitHubAPIError):
        analyzer.get_repo_username()


def test_missing_executable_raises_git_command_error(tmp_path):
    with pytest.raises(GitCommandError):
        DefaultCommandRunner().run_command(["sosig-test-no-such-command"], str(tmp_path))


METRICS = {
    "age_days": 0,
    "update_frequency": 0,
    "contributor_count": 0,
    "stars": 0,
    "commit_count": 1,
    "lines_of_code": 0,
    "open_issues": 0,
}


@pytest.mark.parametrize("commit_count, expected", [(0, 0.0), (1, 0.0), (2, 1.0)])
def test_update_frequency_needs_two_commits_to_score(analyzer, commit_count, expected):
    normalized = analyzer._normalize_metrics({**METRICS, "commit_count": commit_count})
    assert normalized["update_frequency"] == expected


def git(cwd, *args, date="2025-01-01T00:00:00Z"):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=cwd, check=True, env={**os.environ, "GIT_COMMITTER_DATE": date})


def test_repo_age_uses_oldest_root(tmp_path):
    git(tmp_path, "init", "-q", "-b", "old")
    git(tmp_path, "commit", "-q", "--no-verify", "--allow-empty", "-m", "old", date="2020-01-01T00:00:00Z")
    git(tmp_path, "checkout", "-q", "--orphan", "new")
    git(tmp_path, "commit", "-q", "--no-verify", "--allow-empty", "-m", "new")
    git(tmp_path, "merge", "-q", "--no-verify", "--allow-unrelated-histories", "-m", "merge", "old")

    age_days = GitHubAnalyzerImpl(str(tmp_path)).get_repo_age()
    assert age_days == pytest.approx((time.time() - 1577836800) / 86400, abs=0.01)


def test_lines_of_code_counts_only_tracked_text_files(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "ünï code.txt").write_text("a\nb\n")
    (tmp_path / "image.bin").write_bytes(b"\x00\n\n\n")
    (tmp_path / "link").symlink_to("ünï code.txt")
    git(tmp_path, "add", ".")
    (tmp_path / "untracked.txt").write_text("c\n")
    assert GitHubAnalyzerImpl(str(tmp_path)).get_lines_of_code() == 2


def test_metrics_timestamps_are_set_per_instance():
    before = time.time()
    metrics = RepoMetrics("name", "path", "owner", 0, 0, 0, 0, 0, 0, 0, 0)
    assert metrics.last_analyzed >= before
    assert metrics.date_created >= before


def test_each_db_path_gets_its_own_database(tmp_path):
    first, second = (f"sqlite:///{tmp_path / name}" for name in ("a.db", "b.db"))
    assert get_db(first) is get_db(first)
    assert get_db(first) is not get_db(second)
