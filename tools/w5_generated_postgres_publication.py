"""Prepare the generated PostgreSQL publication from inside its isolated network namespace."""

from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from retrieval_public_text_study_schema import StudyNames
from retrieval_body_study_files import publish_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_inputs import require_match
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, PUBLISHER_LOGIN, STUDY_DATABASE
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_generated_role_config import PORT
from w5_study_catalog_producer import create_study_relations, install_candidate_schema, run_study_sql
from w5_study_publication_producer import publish_body_fixture


_IDENTITY_SQL = """
SELECT pg_catalog.inet_server_addr() = '127.0.0.1'::inet
   AND pg_catalog.inet_server_port() = %d
   AND pg_catalog.current_database() = '%s'
   AND current_user = '%s' AND session_user = '%s'
   AND pg_catalog.current_setting('server_version_num')::integer = %d
""" % (PORT, STUDY_DATABASE, PUBLISHER_LOGIN, PUBLISHER_LOGIN, BOOTSTRAP_ROUTE.server_version_number)


@dataclass(frozen=True, slots=True)
class SyntheticPostgresHandle:
    psql_command: str
    psql_args: tuple[str, ...]

    def psql_scalar(self, sql):
        return run_study_sql(self, sql).strip()


@dataclass(frozen=True, slots=True)
class GeneratedPostgresPublication:
    graph_id: str
    result_sha256: str
    catalog: bytes


def prepare_generated_postgres_publication(fixture, identity, *, psql: Path, catalog_identity: str, verify_network_owner):
    """Publish one exact generated cohort after the caller proves the private route."""
    require_match(fixture.inputs.commitment.cohort == DRY_COHORT, "w5_generated_pg_publication_scope")
    return _prepare_generated_publication(
        fixture, identity, psql=psql, catalog_identity=catalog_identity, verify_network_owner=verify_network_owner,
    )


def prepare_native_qualification_postgres_publication(
    fixture, identity, *, psql: Path, catalog_identity: str, verify_network_owner,
):
    """Publish only the fixed generated native-qualification cohort."""
    from w5_native_qualification_authority import require_native_qualification_commitment

    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(fixture.inputs.is_factory_issued(), "w5_native_qualification_input_authority")
    return _prepare_generated_publication(
        fixture, identity, psql=psql, catalog_identity=catalog_identity, verify_network_owner=verify_network_owner,
    )


def prepare_heldout_postgres_publication(
    fixture, identity, *, commitment, psql: Path, catalog_identity: str, verify_network_owner,
):
    """Publish one held-out cohort through the same recipe; the dry and native-qualification cohorts refuse.

    ``fixture`` carries only the PostgreSQL home, the projection policy and the publications root; no evaluator
    input is read here.
    """
    from dataclasses import asdict

    from retrieval_supplement_primitives import digest_json
    from retrieval_w5_matched_inputs import InputCommitment
    from w5_heldout_operational_caller import NATIVE_QUALIFICATION_COHORT

    require_match(type(commitment) is InputCommitment and commitment.cohort != DRY_COHORT
                  and digest_json(asdict(commitment)) != NATIVE_QUALIFICATION_COHORT,
                  "w5_heldout_pg_publication_scope")
    return _prepare_generated_publication(
        fixture, identity, psql=psql, catalog_identity=catalog_identity, verify_network_owner=verify_network_owner,
    )


def _prepare_generated_publication(fixture, identity, *, psql, catalog_identity, verify_network_owner):
    require_match(psql.is_absolute() and psql.name == "psql" and verify_network_owner() is True,
                  "w5_generated_pg_publication_scope")
    names = StudyNames(catalog_identity)
    config = load_graph_registry_config_home(fixture.postgres_home)
    require_match(type(config) is OpsConfig and len(config.graphs) == 1, "w5_generated_pg_publication_route")
    graph, = config.graphs
    assert type(config) is OpsConfig
    postgres = config.postgres
    require_match(graph.id == identity.graph_id == fixture.projection_policy.graph_id and graph.database == STUDY_DATABASE
                  and (postgres.host, postgres.port, postgres.database, postgres.user) == ("127.0.0.1", PORT, STUDY_DATABASE, PUBLISHER_LOGIN),
                  "w5_generated_pg_publication_route")
    handle = SyntheticPostgresHandle(str(psql), tuple(postgres.psql_args()))

    def verify_route():
        require_match(verify_network_owner() is True and handle.psql_scalar(_IDENTITY_SQL) == "t",
                      "w5_generated_pg_publication_authenticated_route")

    verify_route()
    accepted = publish_body_fixture(fixture.postgres_home, identity=identity, policy=fixture.projection_policy,
                                    psql_command=handle.psql_command)
    verify_route()
    lexical = build_graph_lexical_generation(
        config, graph.id, authorize_body=True,
        selected_binding_ids=tuple(sorted(fixture.projection_policy.selected_binding_ids)),
    )
    require_match(lexical.result == "published", "w5_generated_pg_publication_lexical")
    verify_route()
    install_candidate_schema(handle)
    catalog = create_study_relations(handle, names)
    verify_route()
    result = stage_generated_retained_publication(accepted, fixture.mounts["rank"]["/publications"])
    return GeneratedPostgresPublication(graph.id, result, canonical_bytes(catalog.to_private_dict()))


def publish_generated_postgres_result(publication, output: Path):
    """Publish the catalog separately, then seal its digest in the completion record."""
    require_match(type(publication) is GeneratedPostgresPublication and output.resolve(strict=True) == output
                  and output.is_dir() and not any(output.iterdir()), "w5_generated_pg_publication_output")
    catalog_sha = sha256(publication.catalog).hexdigest()
    publish_member(output, "study-catalog.json", publication.catalog)
    report = canonical_bytes({
        "schema": "cloe-w5-generated-postgres-publication-v1", "graph_id": publication.graph_id,
        "retained_result_sha256": publication.result_sha256, "study_catalog_sha256": catalog_sha,
    })
    publish_member(output, "publisher-result.json", report)
    return sha256(report).hexdigest()
