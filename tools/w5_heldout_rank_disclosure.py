"""Disclose, as digests only, every per-run value the held-out rank plan embeds (rank observation v4).

The v2 observation carried the endpoint, route, catalog identity, guest backings and measured owners. The rank
command template and plan also embed per-run values v2 did not disclose: the evaluator commitment, the publication
digests, the rank configuration grant (member and credential digests) and the split runtime logins and
configuration digests. v3 added exactly those, plus the endpoint's attachment digest the retirement scope names.
v4 (CALLER5, resolution D1; v3 refused) reports the published recipe itself instead of its digest: the two graph
names and the two retained-result digests, one of which names the random ``direct-<token>`` job id. The recipe
digest is derived from those fields, so the maintainer's rank plan binds it; the reviewed envelope pins only the
recipe's inputs. It never carries a credential, the rank-plan digest, the command digest or the retirement
digest: the maintainer recomputes those with ``w5_heldout_rank_plan`` from the reviewed envelope and this record.
Cohort-neutral: no test support and no qualification module is imported.
"""

from dataclasses import asdict, dataclass, fields
from hashlib import sha256
from typing import Any

from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_json, strict_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_control_issuer import PublicationFiles
from w5_native_custody_base import ConfigurationGrant
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint
from w5_retained_publication_runtime import PublicationRecipe
from w5_retirement_runtime_authority_draft import endpoint_sha256

RANK_OBSERVATION_SCHEMA = "cloe-w5-heldout-rank-observation-v4"
OBSERVATION_FIELDS = (
    "schema", "decision_sha256", "endpoint_sha256", "attachment_sha256", "database_route", "catalog_identity",
    "guest_backings", "guest_owners", "input_commitment", "publication", "rank_configuration", "split_runtime",
)
# ``publication`` keys: the published recipe's fields, then the digests of the other publication files.
PUBLICATION_FIELDS = ("recipe", "profile_sha256", "catalog_sha256", "sqlite_route_sha256", "sqlite_config_sha256")
RECIPE_FIELDS = tuple(field.name for field in fields(PublicationRecipe))
_RECIPE_LIMIT = 64 * 1024
_CONFIGURATION_FIELDS = ("members", "credential_name", "credential_sha256")
_AUTHORITY_FIELDS = ("configuration_sha256", "login")
_FORBIDDEN = frozenset({"rank_sha256", "rank_plan_sha256", "command_sha256", "retirement_sha256", "credential",
                        "password"})


def recipe_sha256(recipe: PublicationRecipe) -> str:
    """Bare hex digest of the canonical recipe bytes the publisher wrote."""
    return sha256(canonical_bytes(asdict(recipe))).hexdigest()


def read_recipe(raw: bytes) -> PublicationRecipe:
    """Strictly parse published canonical recipe bytes; the recipe names per-run results and is never pinned."""
    require_match(type(raw) is bytes, "w5_heldout_publication_recipe")
    record = check_keys(strict_json(raw, maximum_bytes=_RECIPE_LIMIT), RECIPE_FIELDS, "w5_heldout_publication_recipe")
    require_match(raw == canonical_bytes(record) and all(type(record[name]) is str for name in RECIPE_FIELDS),
                  "w5_heldout_publication_recipe")
    recipe = PublicationRecipe(**record)
    _verify_recipe(recipe)
    return recipe


def _verify_recipe(recipe: PublicationRecipe) -> None:
    require_match(type(recipe) is PublicationRecipe
                  and all(type(getattr(recipe, name)) is str for name in RECIPE_FIELDS)
                  and bool(recipe.sqlite_graph) and bool(recipe.postgres_graph), "w5_heldout_publication_recipe")
    digest_value(recipe.sqlite_result_sha256)
    digest_value(recipe.postgres_result_sha256)


@dataclass(frozen=True, slots=True)
class RankDisclosure:
    """The per-run values the issued rank plan embeds beyond the reviewed envelope's pins."""

    commitment: InputCommitment
    # Bare hex, in order: recipe, profile, catalog, SQLite route, SQLite config; the recipe digest is ``recipe``'s.
    publication: tuple[str, str, str, str, str]
    configuration: ConfigurationGrant  # owner, member digests, credential name and digest; never the credential
    rank: PostgresAuthority
    grade: PostgresAuthority
    recipe: PublicationRecipe

    def verify(self) -> None:
        require_match(type(self.commitment) is InputCommitment and type(self.configuration) is ConfigurationGrant
                      and type(self.publication) is tuple and len(self.publication) == len(PUBLICATION_FIELDS),
                      "w5_heldout_rank_disclosure")
        for value in self.publication:
            digest_value(value)
        _verify_recipe(self.recipe)
        require_match(self.publication[0] == recipe_sha256(self.recipe), "w5_heldout_rank_disclosure_recipe")
        self.configuration.identity()
        # The issuer's own consistency rule: the rank login's configuration digest covers the granted members.
        require_match(digest_json(self.configuration.members) == "sha256:" + self.rank.configuration_sha256,
                      "w5_heldout_rank_disclosure_configuration")

    def split(self, release_wheel_sha256: str) -> SplitRuntimeAuthority:
        """The plan's split runtime; the release wheel is a reviewed envelope pin, never an observation."""
        return SplitRuntimeAuthority(self.rank, self.grade, digest_value(release_wheel_sha256))


def disclose_rank(*, commitment: InputCommitment, files: PublicationFiles, configuration: ConfigurationGrant,
                  split: SplitRuntimeAuthority) -> RankDisclosure:
    """Digest the provisioned publication files; the bytes themselves stay on the owner side."""
    require_match(type(files) is PublicationFiles and type(split) is SplitRuntimeAuthority,
                  "w5_heldout_rank_disclosure")
    publication = (sha256(files.recipe).hexdigest(), sha256(files.profile).hexdigest(),
                   sha256(files.catalog).hexdigest(), digest_value(files.sqlite_route_sha256),
                   sha256(files.sqlite_config).hexdigest())
    disclosure = RankDisclosure(commitment, publication, configuration, split.rank, split.grade,
                                read_recipe(files.recipe))
    disclosure.verify()
    return disclosure


def guest_owner_observation(owners: ObservedGuestOwnership) -> dict[str, list[int]]:
    """The eight measured in-guest owners, by name; the rank plan embeds the same values."""
    require_match(type(owners) is ObservedGuestOwnership, "w5_heldout_rank_observation_owners")
    owners.verify()
    return {field.name: list(getattr(owners, field.name)) for field in fields(ObservedGuestOwnership)}


def _authority(authority: PostgresAuthority) -> dict[str, str]:
    return {"configuration_sha256": authority.configuration_sha256, "login": authority.login}


def rank_observation_record(
    *, decision_sha256: str, endpoint: Endpoint, database_route: StudyDatabase, catalog_identity: str,
    guest_backings, owners: ObservedGuestOwnership, disclosure: RankDisclosure,
) -> dict[str, Any]:
    """The canonical v4 record; ``read_rank_observation`` is its strict inverse."""
    require_match(type(disclosure) is RankDisclosure and type(endpoint) is Endpoint
                  and type(database_route) is StudyDatabase, "w5_heldout_rank_observation")
    disclosure.verify()
    configuration = disclosure.configuration
    owner_record = guest_owner_observation(owners)
    require_match(tuple(owner_record["rank_configuration"]) == configuration.owner,
                  "w5_heldout_rank_observation_configuration_owner")
    return {
        "schema": RANK_OBSERVATION_SCHEMA,
        "decision_sha256": decision_sha256,
        "endpoint_sha256": endpoint_sha256(endpoint),
        "attachment_sha256": digest_value(endpoint.attachment_sha256),
        "database_route": asdict(database_route),
        "catalog_identity": catalog_identity,
        "guest_backings": [[role, target, list(identity)] for role, target, identity in guest_backings],
        "guest_owners": owner_record,
        "input_commitment": asdict(disclosure.commitment),
        "publication": {"recipe": asdict(disclosure.recipe)}
                       | dict(zip(PUBLICATION_FIELDS[1:], disclosure.publication[1:], strict=True)),
        "rank_configuration": {"members": [list(member) for member in configuration.members],
                               "credential_name": configuration.credential_name,
                               "credential_sha256": configuration.credential_sha256},
        "split_runtime": {"rank": _authority(disclosure.rank), "grade": _authority(disclosure.grade)},
    }


@dataclass(frozen=True, slots=True)
class RankObservation:
    """A parsed v4 observation: every value the maintainer's rank-plan computation consumes."""

    decision_sha256: str
    endpoint_sha256: str
    attachment_sha256: str
    database_route: StudyDatabase
    catalog_identity: str
    owners: ObservedGuestOwnership
    disclosure: RankDisclosure


def _owner(value: object) -> tuple[int, int]:
    require_match(type(value) is list and len(value) == 2 and all(type(part) is int for part in value),
                  "w5_heldout_rank_observation_owners")
    assert isinstance(value, list)
    return value[0], value[1]


def _refuse_secrets(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            require_match(key not in _FORBIDDEN, "w5_heldout_rank_observation_forbidden")
            _refuse_secrets(item)
    elif isinstance(value, list):
        for item in value:
            _refuse_secrets(item)


def read_rank_observation(record: object) -> RankObservation:
    """Strictly parse a v4 record; unknown, missing or secret-bearing keys refuse."""
    _refuse_secrets(record)
    observed = check_keys(record, OBSERVATION_FIELDS, "w5_heldout_rank_observation")
    require_match(observed["schema"] == RANK_OBSERVATION_SCHEMA, "w5_heldout_rank_observation_schema")
    route = check_keys(observed["database_route"], ("database", "supervisor", "server_version_number"),
                       "w5_heldout_rank_observation_route")
    owners = check_keys(observed["guest_owners"], tuple(f.name for f in fields(ObservedGuestOwnership)),
                        "w5_heldout_rank_observation_owners")
    measured = ObservedGuestOwnership(*(_owner(owners[f.name]) for f in fields(ObservedGuestOwnership)))
    measured.verify()
    commitment = InputCommitment(**check_keys(observed["input_commitment"],
                                              tuple(f.name for f in fields(InputCommitment)),
                                              "w5_heldout_rank_observation_commitment"))
    publication = check_keys(observed["publication"], PUBLICATION_FIELDS, "w5_heldout_rank_observation_publication")
    recipe_fields = check_keys(publication["recipe"], RECIPE_FIELDS, "w5_heldout_rank_observation_publication")
    require_match(all(type(value) is str for value in recipe_fields.values()), "w5_heldout_rank_observation_shape")
    recipe = PublicationRecipe(**recipe_fields)
    _verify_recipe(recipe)
    configuration = check_keys(observed["rank_configuration"], _CONFIGURATION_FIELDS,
                               "w5_heldout_rank_observation_configuration")
    members = configuration["members"]
    require_match(type(members) is list and all(type(member) is list and len(member) == 2
                                                and all(type(part) is str for part in member) for member in members),
                  "w5_heldout_rank_observation_configuration")
    split = check_keys(observed["split_runtime"], ("rank", "grade"), "w5_heldout_rank_observation_split")
    rank, grade = (check_keys(split[role], _AUTHORITY_FIELDS, "w5_heldout_rank_observation_split")
                   for role in ("rank", "grade"))
    digests = [publication[name] for name in PUBLICATION_FIELDS[1:]]
    require_match(all(type(value) is str for value in (*rank.values(), *grade.values(), *digests,
                                                       configuration["credential_name"],
                                                       configuration["credential_sha256"],
                                                       observed["catalog_identity"])),
                  "w5_heldout_rank_observation_shape")
    require_match(type(route["database"]) is str and type(route["supervisor"]) is str
                  and type(route["server_version_number"]) is int, "w5_heldout_rank_observation_route")
    profile_sha256, catalog_sha256, route_sha256, sqlite_config_sha256 = (digest_value(value) for value in digests)
    disclosure = RankDisclosure(
        commitment,
        (recipe_sha256(recipe), profile_sha256, catalog_sha256, route_sha256, sqlite_config_sha256),
        ConfigurationGrant(measured.rank_configuration, tuple((name, digest) for name, digest in members),
                           configuration["credential_name"], configuration["credential_sha256"]),
        PostgresAuthority(digest_value(rank["configuration_sha256"]), rank["login"]),
        PostgresAuthority(digest_value(grade["configuration_sha256"]), grade["login"]),
        recipe,
    )
    disclosure.verify()
    return RankObservation(
        observed["decision_sha256"], digest_value(observed["endpoint_sha256"]),
        digest_value(observed["attachment_sha256"]), StudyDatabase(**route), observed["catalog_identity"],
        measured, disclosure,
    )
