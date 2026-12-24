"""Identity records for the split W5 launch and grade authority."""

from dataclasses import dataclass, field

from retrieval_w5_matched_inputs import digest_value, require_match


@dataclass(frozen=True, slots=True)
class PostgresAuthority:
    configuration_sha256: str
    login: str = field(repr=False)

    def __post_init__(self) -> None:
        digest_value(self.configuration_sha256)
        require_match(
            type(self.login) is str and self.login.isprintable() and 1 <= len(self.login.encode("utf-8")) <= 63,
            "postgres_login_shape",
        )


@dataclass(frozen=True, slots=True)
class SplitRuntimeAuthority:
    rank: PostgresAuthority
    grade: PostgresAuthority
    release_artifact_sha256: str

    def __post_init__(self) -> None:
        require_match(type(self.rank) is PostgresAuthority and type(self.grade) is PostgresAuthority,
                      "split_authority_shape")
        require_match(self.rank.login != self.grade.login
                      and self.rank.configuration_sha256 != self.grade.configuration_sha256,
                      "split_authority_not_independent")
        digest_value(self.release_artifact_sha256)


@dataclass(frozen=True, slots=True)
class RankExitEvidence:
    """Custodian witness issued after the ranking process and workers exit."""

    ranking_plan_sha256: str
    ranking_terminal_sha256: str
    exit_status: int
    process_cleanup_verified: bool

    def verify(self, plan_sha256: str, terminal_sha256: str) -> None:
        require_match(
            self.ranking_plan_sha256 == digest_value(plan_sha256)
            and self.ranking_terminal_sha256 == digest_value(terminal_sha256)
            and type(self.exit_status) is int and self.exit_status == 0
            and self.process_cleanup_verified is True,
            "grade_rank_exit_evidence",
        )
