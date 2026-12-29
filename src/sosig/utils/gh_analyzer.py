import time
from typing import Optional

from .gh_utils import GitHubAnalyzerImpl
from .gh_repo_dao import RepositoryDAO
from ..core.config import settings
from ..core.logger import log
from ..core.interfaces import RepoMetrics


class RepositoryAnalyzer:
    def __init__(self, repository_dao: RepositoryDAO):
        self.repository_dao = repository_dao

    def get_fresh(self, identifier: str) -> Optional[RepoMetrics]:
        """Return the stored metrics unless they are missing or older than the cache TTL"""
        existing = self.repository_dao.get_by_path(identifier)
        if existing and self._is_analysis_fresh(existing):
            return existing
        return None

    def analyze_repository(self, repo_path: str, identifier: str, group: Optional[str] = None) -> RepoMetrics:
        """Analyze the repository at `repo_path` and store its metrics under `identifier`"""
        try:
            metrics = GitHubAnalyzerImpl(repo_path).calculate_social_signal(identifier, group)
            return self.repository_dao.save_metrics(metrics)
        except Exception as e:
            log.error(f"Error analyzing repository {repo_path}: {str(e)}")
            raise

    def _is_analysis_fresh(self, repo: RepoMetrics) -> bool:
        """Check if repository analysis is fresh enough"""
        cache_ttl = settings.database.CACHE_TTL_HOURS * 3600
        return (time.time() - (repo.last_analyzed or 0)) < cache_ttl
