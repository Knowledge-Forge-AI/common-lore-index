"""Assemble the generated local inputs for the isolated native rehearsal."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import partial
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from types import MappingProxyType

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home, sqlite_graph_database_path
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from retrieval_w5_matched_inputs import MatchedInput, require_match
from w5_generated_capsule_staging import stage_generated_role_capsule
from w5_generated_model_staging import stage_generated_model
from w5_generated_postgres_bootstrap import STUDY_DATABASE, PUBLISHER_LOGIN, GeneratedCredentials
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_generated_role_config import CONFIG_MEMBER, PORT, RoleConfiguration, prepare_generated_role_configurations
from w5_generated_role_roots import allocate_generated_role_roots
from w5_generated_study_inputs import stage_generated_study_inputs, stage_native_qualification_study_inputs
from w5_study_publication_producer import publish_body_fixture, write_body_home


@dataclass(frozen=True, slots=True)
class _PublisherRoute:
    """The publisher's PostgreSQL route; satisfies the producer's structural ``PostgresEndpoint``."""

    host: str
    port: int
    database: str
    user: str
    password: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class GeneratedRehearsalFixture:
    mounts: Mapping[str, Mapping[str, Path]] = field(repr=False)
    inputs: MatchedInput = field(repr=False)
    postgres_home: Path = field(repr=False)
    database_roles: Mapping[str, RoleConfiguration] = field(repr=False)
    credentials: GeneratedCredentials = field(repr=False)
    sqlite_database: Path = field(repr=False)
    sqlite_result_sha256: str
    sqlite_run: int
    sqlite_generation: int
    projection_policy: BodyProjectionPolicy = field(repr=False)
    model_artifact_profile_sha256: str


def prepare_generated_rehearsal_fixture(
    root, *, owner_uid, owner_gid, capsules, worker_inputs,
):
    """Materialize the safe generated checkpoint without contacting PostgreSQL or a model."""
    return _prepare_fixture(
        root, owner_uid=owner_uid, owner_gid=owner_gid, capsules=capsules,
        worker_inputs=worker_inputs, stage_study_inputs=stage_generated_study_inputs,
    )


def prepare_native_qualification_fixture(root, *, owner_uid, owner_gid, capsules, worker_inputs, make_archives=None):
    """Prepare only a fixed body-dependent generated qualification cohort (the native one unless ``make_archives``)."""
    stage = stage_native_qualification_study_inputs if make_archives is None else partial(
        stage_native_qualification_study_inputs, make_archives=make_archives)
    return _prepare_fixture(
        root, owner_uid=owner_uid, owner_gid=owner_gid, capsules=capsules,
        worker_inputs=worker_inputs, stage_study_inputs=stage,
    )


def _prepare_fixture(root, *, owner_uid, owner_gid, capsules, worker_inputs, stage_study_inputs):
    require_match(root.resolve(strict=True) == root and root.is_dir() and not any(root.iterdir())
                  and set(capsules) == {"rank", "grade"}, "w5_generated_fixture_root")
    backings, captured = root / "backings", root / "captured"
    for directory in (backings, captured):
        directory.mkdir(mode=0o700)
    owner = dict(guest_uid=owner_uid, guest_gid=owner_gid)
    mounts = allocate_generated_role_roots(backings, **owner)
    inputs, identity, bindings, policy, publication_policy = stage_study_inputs(
        mounts=mounts, captured=captured, **owner,
    )

    for role, capsule in capsules.items():
        stage_generated_role_capsule(role=role, mounts=mounts[role], **capsule, **owner)
    model = stage_generated_model(mounts=mounts["model"], **worker_inputs, **owner)

    publications = mounts["rank"]["/publications"]
    sqlite_home = write_body_home(publications / "sqlite-local", captured, identity=identity, bindings=bindings,
                                  policy=publication_policy)
    accepted = publish_body_fixture(sqlite_home, identity=identity, policy=policy)
    sqlite_result_sha256 = stage_generated_retained_publication(accepted, publications)
    config = load_graph_registry_config_home(sqlite_home)
    require_match(type(config) is LocalSqliteConfig, "w5_generated_fixture_sqlite_config")
    assert type(config) is LocalSqliteConfig
    graph, = config.graphs
    sqlite_database = sqlite_graph_database_path(config, graph)

    credentials = GeneratedCredentials(publisher=token_hex(24), rank=token_hex(24), grade=token_hex(24))
    database = _PublisherRoute(host="127.0.0.1", port=PORT, database=STUDY_DATABASE,
                               user=PUBLISHER_LOGIN, password=credentials.publisher)
    postgres_home = write_body_home(root / "postgres-publisher", captured, identity=identity, bindings=bindings,
                                    policy=publication_policy, postgres=database)
    template = (postgres_home / CONFIG_MEMBER).read_bytes()
    configs = prepare_generated_role_configurations(
        template, template_sha256=sha256(template).hexdigest(), rank_root=mounts["rank"]["/postgres-config"],
        grade_root=mounts["grade"]["/postgres-config"], credentials=credentials, **owner,
    )
    run_id = accepted.accepted_reference.run_id
    generation = accepted.accepted_reference.accepted_generation
    require_match(type(run_id) is int and type(generation) is int, "w5_generated_fixture_publication_identity")
    assert type(run_id) is int and type(generation) is int
    return GeneratedRehearsalFixture(
        mounts, inputs, postgres_home, MappingProxyType(configs), credentials, sqlite_database, sqlite_result_sha256,
        run_id, generation,
        policy, model.source_identity_sha256,
    )
