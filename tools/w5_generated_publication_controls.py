"""Bind the generated guest publication controls to the completed setup."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import PurePosixPath
import tomllib

from common_lore_index.ops.config_local import load_graph_registry_config_home, local_graph_binding, sqlite_graph_database_path
from common_lore_index.ops.config_local import LocalSqliteConfig
from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_control_issuer import PublicationFiles
from w5_retained_publication_runtime import PublicationRecipe


def bind_generated_publication_controls(fixture, *, postgres_output, postgres_report_sha256):
    """Verify publisher outputs and reproduce the guest's relative SQLite route."""
    publications = fixture.mounts["rank"]["/publications"]
    sqlite_home = publications / "sqlite-local"
    sqlite = load_graph_registry_config_home(sqlite_home)
    require_match(type(sqlite) is LocalSqliteConfig, "w5_generated_publication_controls_sqlite")
    assert type(sqlite) is LocalSqliteConfig
    graph, = sqlite.graphs
    database = sqlite_graph_database_path(sqlite, graph)
    require_match(database == fixture.sqlite_database and database.resolve(strict=True) == database
                  and database.is_relative_to(sqlite_home) and sqlite.config_files == ("body.cloe.toml",),
                  "w5_generated_publication_controls_sqlite")

    raw = read_member(postgres_output, "publisher-result.json", max_bytes=8192,
                      expected_sha256="sha256:" + digest_value(postgres_report_sha256))
    result = check_keys(strict_json(raw, maximum_bytes=8192), (
        "schema", "graph_id", "retained_result_sha256", "study_catalog_sha256",
    ), "w5_generated_publication_controls_postgres")
    require_match(result["schema"] == "cloe-w5-generated-postgres-publication-v1" and raw == canonical_bytes(result)
                  and result["graph_id"] == graph.id == fixture.projection_policy.graph_id,
                  "w5_generated_publication_controls_postgres")
    catalog = read_member(postgres_output, "study-catalog.json", max_bytes=256 * 1024,
                          expected_sha256="sha256:" + digest_value(result["study_catalog_sha256"]))
    recipe = PublicationRecipe(graph.id, result["graph_id"], digest_value(fixture.sqlite_result_sha256),
                               digest_value(result["retained_result_sha256"]))
    binding = local_graph_binding(graph)
    path = PurePosixPath("/publications") / database.relative_to(publications).as_posix()
    route_sha256 = sha256(canonical_bytes({
        "graph_id": binding.graph_id, "repository_identity": binding.repository_identity, "database_path": str(path),
    })).hexdigest()
    config = read_member(sqlite_home, "body.cloe.toml", max_bytes=256 * 1024)
    policy = fixture.projection_policy
    return PublicationFiles(
        canonical_bytes(asdict(recipe)), canonical_bytes(tomllib.loads(config.decode("utf-8"))),
        canonical_bytes(policy.to_dict() | {"max_projected_files": policy.max_projected_files}),
        catalog, route_sha256,
    )
