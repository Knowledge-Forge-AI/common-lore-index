"""Read one accepted SQLite or PostgreSQL publication and its verified retained portable attempt.

Product-side home of the readers the W5 study publication producer uses. The definitions moved verbatim from
test support (NATIVE7 exercised them there); the graph id is now always explicit, which every producer call
already passed. Test support re-exports these objects and keeps its mixed-v1 defaulting wrappers.

The definitions live unchanged in ``w5_study_publication_reader_core`` (CLOE-RC010-CI175-FIXES3); this module
re-exports the same objects for its existing tools callers.
"""

from w5_study_publication_reader_core import (
    PublicationObserver as PublicationObserver,
    PublishedCorpusState as PublishedCorpusState,
    _load_and_validate_retained_attempt as _load_and_validate_retained_attempt,
    read_postgres_accepted_publication as read_postgres_accepted_publication,
    read_postgres_matched_accepted_publication as read_postgres_matched_accepted_publication,
    read_sqlite_accepted_publication as read_sqlite_accepted_publication,
)

__all__ = [
    "PublicationObserver",
    "PublishedCorpusState",
    "read_postgres_accepted_publication",
    "read_postgres_matched_accepted_publication",
    "read_sqlite_accepted_publication",
]
