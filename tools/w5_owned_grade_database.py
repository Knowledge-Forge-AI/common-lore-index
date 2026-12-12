"""Witness grade privileges through the same disposable database attachment."""

from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_observer import verify_catalog_observer
from w5_retirement_issuer import ApprovedScope, verify_scope


def bind_owned_grade_database(
    *, open_observer, verify_owned_observer, rank, catalog_identity, attachment_sha256,
    retirement_scope: ApprovedScope | None = None, study_route=None, observe_attachment_sha256=None,
):
    """Return grade admission and freshness readback from the pinned role route."""
    split = rank.split_runtime
    require_match(split is not None and rank.mode in {"synthetic", "held_out"}, "w5_owned_grade_database_plan")
    if rank.mode == "held_out":
        require_match(type(retirement_scope) is ApprovedScope and study_route is not None
                      and callable(observe_attachment_sha256), "w5_owned_grade_definitive_scope")
    else:
        require_match(retirement_scope is None and study_route is None and observe_attachment_sha256 is None,
                      "w5_owned_grade_synthetic_scope")
    names = StudyNames(catalog_identity)
    attachment = digest_value(attachment_sha256)

    def check_attachment():
        if retirement_scope is not None:
            require_match(attachment == retirement_scope.attachment_sha256, "w5_owned_grade_attachment_pin")
            verify_scope(retirement_scope, route=study_route, plan=rank, catalog_identity=catalog_identity,
                         observed_attachment_sha256=observe_attachment_sha256())

    def observe():
        check_attachment()
        with open_observer() as connection:
            with connection.transaction():
                connection.execute("SET TRANSACTION READ ONLY")
                verify_catalog_observer(connection, split.grade.login, names, retired_rank=split.rank.login)
                witness = connection.execute("""
                    SELECT oid::bigint, pg_catalog.pg_postmaster_start_time()::text,
                           pg_catalog.inet_server_addr() IS NULL
                      FROM pg_catalog.pg_database
                     WHERE datname = pg_catalog.current_database()
                """).fetchone()
                require_match(type(witness) is tuple and len(witness) == 3
                              and type(witness[0]) is int and witness[0] > 0
                              and type(witness[1]) is str and bool(witness[1]) and witness[2] is True
                              and verify_owned_observer() is True, "w5_owned_grade_database_identity")
        check_attachment()
        return digest_json({
            "schema": "cloe-w5-owned-grade-database-v1", "attachment": attachment,
            "database_oid": witness[0], "postmaster_start": witness[1], "rank_plan": rank.identity(),
            "catalog": catalog_identity,
        }).removeprefix("sha256:")

    def verify(grade, observed_names, retired_rank):
        require_match((grade, observed_names, retired_rank) == (split.grade.login, names, split.rank.login),
                      "w5_owned_grade_database_roles")
        observe()
        return True

    return verify, observe
