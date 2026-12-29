import time
from typing import Optional

from sqlalchemy.orm import Mapped, DeclarativeBase, mapped_column

from .interfaces import RepoMetrics


class Base(DeclarativeBase):
    pass


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    path: Mapped[str]
    username: Mapped[Optional[str]]
    age_days: Mapped[Optional[float]]
    update_frequency_days: Mapped[Optional[float]]
    contributor_count: Mapped[Optional[int]]
    stars: Mapped[Optional[int]]
    commit_count: Mapped[Optional[int]]
    social_signal: Mapped[Optional[float]]
    last_analyzed: Mapped[Optional[float]]
    lines_of_code: Mapped[Optional[int]]
    open_issues: Mapped[Optional[int]]
    group: Mapped[Optional[str]]
    date_created: Mapped[float] = mapped_column(default=time.time)

    def __repr__(self) -> str:
        return f"Repository(name={self.name}, social_signal={self.social_signal})"

    def to_metrics(self) -> RepoMetrics:
        """Convert database model to RepoMetrics data class"""
        return RepoMetrics(
            id=self.id,
            **{field: getattr(self, field) for field in RepoMetrics.get_metric_fields()},
        )

    @classmethod
    def from_metrics(cls, metrics: RepoMetrics) -> "Repository":
        """Create database model from RepoMetrics data class"""
        return cls(
            **{field: getattr(metrics, field) for field in RepoMetrics.get_metric_fields()},
        )

    @classmethod
    def validate_fields(cls):
        """Validate that Repository model matches RepoMetrics fields"""
        repo_fields = set(cls.__table__.columns.keys()) - {"id"}
        metrics_fields = set(RepoMetrics.get_metric_fields())

        if repo_fields != metrics_fields:
            missing = metrics_fields - repo_fields
            extra = repo_fields - metrics_fields
            raise ValueError(
                f"Repository model fields don't match RepoMetrics:\nMissing fields: {missing}\nExtra fields: {extra}",
            )
