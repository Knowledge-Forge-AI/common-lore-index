"""Prototype the fixed rank text query on the existing study-owner role."""

from psycopg import sql

from common_lore_index.storage.lexical_driver import execute_fetchone
from retrieval_w5_matched_inputs import require_match


IDENTITY = """SELECT session_user::text, current_user::text,
                     pg_catalog.current_setting('transaction_read_only'),
                     pg_catalog.current_setting('transaction_isolation')"""


def enter_read_only_study_role(connection, *, rank_login, study_owner):
    """Switch only inside a fresh read-only transaction for the verified rank login."""
    require_match(type(rank_login) is str and type(study_owner) is str and bool(rank_login)
                  and bool(study_owner) and rank_login != study_owner, "w5_rank_text_role_identity")
    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    initial = execute_fetchone(connection, IDENTITY, operation="w5_rank_text_initial_identity")
    require_match(initial == (rank_login, rank_login, "on", "repeatable read"), "w5_rank_text_initial_identity")
    connection.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(study_owner)))
    expected = (rank_login, study_owner, "on", "repeatable read")
    effective = execute_fetchone(connection, IDENTITY, operation="w5_rank_text_effective_identity")
    require_match(effective == expected, "w5_rank_text_effective_identity")
    return expected


def read_rank_text_from_study_role(connection, *, rank_login, study_owner, query, approved_query):
    """Run the exact query on a fresh rank connection using transaction-local role scope."""
    require_match(type(query) is str and type(approved_query) is str and query == approved_query,
                  "w5_rank_text_role_query")
    try:
        expected = enter_read_only_study_role(connection, rank_login=rank_login, study_owner=study_owner)
        result = execute_fetchone(connection, query, operation="w5_rank_text_canonical_read")
        closed = execute_fetchone(connection, IDENTITY, operation="w5_rank_text_final_identity")
        require_match(closed == expected, "w5_rank_text_final_identity")
    except BaseException:
        try:
            connection.rollback()
        except Exception:
            # The connection owner closes it and the first refusal is retained.
            pass
        raise
    connection.rollback()
    return result
