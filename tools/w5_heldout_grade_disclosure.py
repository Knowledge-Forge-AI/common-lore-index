"""Disclose, as digests only, the per-run values the held-out grade plan embeds (grade observation v2).

v1 carried only the verified terminal and the admitted observer's database witness. The grade plan also embeds
the publication pair read from the unchanged rank journal, the rank custody witness, and the grade configuration
grant (member digests, credential name and credential digest). v2 adds exactly those, so the maintainer can
recompute the grade-plan digest with ``w5_heldout_grade_plan`` from the reviewed envelope, the rank observation
and this record. It never carries the grade-plan digest or a credential.

What the record witnesses, and what it cannot: ``terminal_sha256`` is the rank terminal the supervisor verified
(it commits to the journal digest); ``publication_pair_sha256`` comes from that unchanged journal; and
``database_sha256`` is the grade observer's witness, observed only after the host disabled the ranking login,
verified session exhaustion and admitted the read-only grade observer. Login disablement and session exhaustion
are host-asserted (``w5_postgres_grade_transition``): no digest here lets the maintainer re-verify them.
Cohort-neutral: no test support and no qualification module is imported.
"""

from dataclasses import dataclass
from typing import Any

from retrieval_supplement_primitives import check_keys
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_custody_base import ConfigurationGrant

GRADE_OBSERVATION_SCHEMA = "cloe-w5-heldout-grade-observation-v2"
GRADE_OBSERVATION_FIELDS = ("schema", "rank_observation_sha256", "terminal_sha256", "database_sha256",
                            "publication_pair_sha256", "rank_custody_sha256", "grade_configuration")
_CONFIGURATION_FIELDS = ("members", "credential_name", "credential_sha256")
_FORBIDDEN = frozenset({"grade_plan_sha256", "grade_sha256", "plan_sha256", "credential", "password"})


@dataclass(frozen=True, slots=True)
class GradeDisclosure:
    """Bare-hex digests and the grade configuration grant; never the credential or the grade-plan digest."""

    terminal_sha256: str
    database_sha256: str
    publication_pair_sha256: str
    rank_custody_sha256: str
    configuration: ConfigurationGrant

    def verify(self) -> None:
        for value in (self.terminal_sha256, self.database_sha256, self.publication_pair_sha256,
                      self.rank_custody_sha256):
            require_match(type(value) is str and digest_value(value) == value, "w5_heldout_grade_disclosure")
        require_match(type(self.configuration) is ConfigurationGrant, "w5_heldout_grade_disclosure")
        self.configuration.identity()


def disclose_grade(*, terminal_sha256: str, database_sha256: str, publication_pair_sha256: str,
                   rank_custody_sha256: str, configuration: ConfigurationGrant) -> GradeDisclosure:
    disclosure = GradeDisclosure(digest_value(terminal_sha256), digest_value(database_sha256),
                                 digest_value(publication_pair_sha256), digest_value(rank_custody_sha256),
                                 configuration)
    disclosure.verify()
    return disclosure


def grade_observation_record(*, rank_observation_sha256: str, disclosure: GradeDisclosure) -> dict[str, Any]:
    """The canonical v2 record; ``read_grade_observation`` is its strict inverse (given the owner)."""
    require_match(type(disclosure) is GradeDisclosure, "w5_heldout_grade_observation")
    disclosure.verify()
    configuration = disclosure.configuration
    return {
        "schema": GRADE_OBSERVATION_SCHEMA,
        "rank_observation_sha256": "sha256:" + digest_value(rank_observation_sha256.removeprefix("sha256:")),
        "terminal_sha256": disclosure.terminal_sha256,
        "database_sha256": disclosure.database_sha256,
        "publication_pair_sha256": disclosure.publication_pair_sha256,
        "rank_custody_sha256": disclosure.rank_custody_sha256,
        "grade_configuration": {"members": [list(member) for member in configuration.members],
                                "credential_name": configuration.credential_name,
                                "credential_sha256": configuration.credential_sha256},
    }


@dataclass(frozen=True, slots=True)
class GradeObservation:
    rank_observation_sha256: str
    disclosure: GradeDisclosure


def _refuse_secrets(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            require_match(key not in _FORBIDDEN, "w5_heldout_grade_observation_forbidden")
            _refuse_secrets(item)
    elif isinstance(value, list):
        for item in value:
            _refuse_secrets(item)


def read_grade_observation(record: object, *, configuration_owner: tuple[int, int]) -> GradeObservation:
    """Strictly parse a v2 record; the grade configuration owner comes from the rank observation's owners."""
    _refuse_secrets(record)
    observed = check_keys(record, GRADE_OBSERVATION_FIELDS, "w5_heldout_grade_observation")
    require_match(observed["schema"] == GRADE_OBSERVATION_SCHEMA, "w5_heldout_grade_observation_schema")
    configuration = check_keys(observed["grade_configuration"], _CONFIGURATION_FIELDS,
                               "w5_heldout_grade_observation_configuration")
    members = configuration["members"]
    require_match(type(members) is list and all(type(member) is list and len(member) == 2
                                                and all(type(part) is str for part in member) for member in members)
                  and type(configuration["credential_name"]) is str
                  and type(configuration["credential_sha256"]) is str, "w5_heldout_grade_observation_configuration")
    names = ("terminal_sha256", "database_sha256", "publication_pair_sha256", "rank_custody_sha256")
    require_match(all(type(observed[name]) is str for name in (*names, "rank_observation_sha256")),
                  "w5_heldout_grade_observation_shape")
    rank = str(observed["rank_observation_sha256"])
    require_match(rank.startswith("sha256:"), "w5_heldout_grade_observation_shape")
    disclosure = disclose_grade(
        **{name: observed[name] for name in names},
        configuration=ConfigurationGrant(configuration_owner, tuple((name, digest) for name, digest in members),
                                         configuration["credential_name"], configuration["credential_sha256"]),
    )
    return GradeObservation("sha256:" + digest_value(rank.removeprefix("sha256:")), disclosure)
