import re
import shutil
from typing import List, Tuple, Optional
from pathlib import Path

from ..core.logger import log
from ..utils.gh_utils import GitHubAPIError, GitCommandError
from ..core.interfaces import RepoMetrics
from ..utils.gh_analyzer import RepositoryAnalyzer
from ..utils.gh_repo_dao import RepositoryDAO


def resolve_source(source: str) -> Tuple[str, str]:
    """Return the (identifier, name) of a local path or any repository form `gh repo clone` accepts"""
    if Path(source).exists():
        local_path = Path(source).resolve()
        return str(local_path), local_path.name

    slug = re.sub(r"^(\w+://)?([^@/]+@)?", "", source).replace(":", "/", 1)
    slug = slug.rstrip("/").removesuffix(".git")
    slug = re.sub(r"^(www\.)?github\.com/", "", slug, flags=re.IGNORECASE)
    # GitHub owner and repository names are case-insensitive
    return slug.lower(), slug.split("/")[-1]


class RepositoryService:
    """Service class to handle repository analysis operations"""

    def __init__(self, repository_dao: RepositoryDAO, analyzer: RepositoryAnalyzer):
        self.repository_dao = repository_dao
        self.analyzer = analyzer

    def analyze_repositories(
        self,
        paths: List[str],
        run_dir: Path,
        force: bool = False,
        group: Optional[str] = None,
    ) -> Tuple[List[RepoMetrics], List[str]]:
        """Analyze multiple repositories and return their metrics and the paths that failed"""
        results = []
        failed = []
        for index, path in enumerate(paths):
            try:
                identifier, name = resolve_source(path)
                # Numbered parents keep same-named repositories in one run apart
                repo_path = run_dir / str(index) / name
                results.append(self._analyze_single_repo(path, repo_path, identifier, force, group))
            except (GitCommandError, GitHubAPIError, OSError) as e:
                log.error(f"Error analyzing {path}: {str(e)}")
                failed.append(path)
        return results, failed

    def get_all_repositories(self, sort_by: str = "social_signal") -> List[RepoMetrics]:
        """Get all repositories sorted by the specified field"""
        return self.repository_dao.get_all(sort_by=sort_by)

    def _analyze_single_repo(
        self,
        source_path: str,
        target_path: Path,
        identifier: str,
        force: bool,
        group: Optional[str] = None,
    ) -> RepoMetrics:
        """Analyze a single repository and return its metrics"""
        cached = None if force else self.analyzer.get_fresh(identifier)
        if cached:
            return cached

        self._prepare_repository(source_path, target_path)
        return self.analyzer.analyze_repository(str(target_path), identifier, group)

    def _prepare_repository(self, source: str, target: Path) -> None:
        """Prepare repository for analysis by copying or cloning"""
        if Path(source).exists():
            shutil.copytree(source, target)
        else:
            self._clone_repository(source, target)

    @staticmethod
    def _clone_repository(repo_url: str, target_path: Path) -> None:
        """Clone repository using GitHub CLI"""
        from subprocess import CalledProcessError, run

        try:
            run(
                ["gh", "repo", "clone", repo_url, str(target_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        except CalledProcessError as e:
            raise GitCommandError(
                message="Failed to clone repository",
                command=f"gh repo clone {repo_url}",
                stderr=e.stderr,
            )
