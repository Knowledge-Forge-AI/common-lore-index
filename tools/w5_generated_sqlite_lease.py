"""Keep one generated WAL database readable through the read-only guest mount."""

from contextlib import contextmanager
import os
import stat

from common_lore_index.storage.sqlite_local.connection import read_transaction, sidecar_paths
from common_lore_index.storage.sqlite_local.schema import accepted_identity
from retrieval_w5_matched_inputs import require_match


@contextmanager
def hold_generated_sqlite_snapshot(database, binding, *, guest_uid, guest_gid, expected_run, expected_generation):
    """Hold a committed reader transaction and pin the sidecars before guest admission."""
    require_match(database.is_absolute() and database.resolve(strict=True) == database
                  and type(guest_uid) is int and guest_uid > 0 and type(guest_gid) is int and guest_gid > 0
                  and type(expected_run) is int and expected_run > 0
                  and type(expected_generation) is int and expected_generation > 0, "w5_generated_sqlite_identity")
    paths = (database, *sidecar_paths(database))
    with read_transaction(database, binding) as reader:
        accepted = accepted_identity(reader)
        require_match(accepted is not None and (accepted.run_id, accepted.generation) == (expected_run, expected_generation),
                      "w5_generated_sqlite_accepted")
        members = {}
        for path in paths:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                before = os.fstat(descriptor)
                require_match(stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
                              "w5_generated_sqlite_owned_file")
                if (before.st_uid, before.st_gid) != (guest_uid, guest_gid):
                    os.fchown(descriptor, guest_uid, guest_gid)
                os.fchmod(descriptor, 0o600)
                final = os.fstat(descriptor)
                require_match((final.st_uid, final.st_gid, stat.S_IMODE(final.st_mode)) == (guest_uid, guest_gid, 0o600),
                              "w5_generated_sqlite_owned_file")
                members[path] = final.st_dev, final.st_ino, final.st_size
            finally:
                os.close(descriptor)

        def verify():
            for path, identity in members.items():
                observed = path.lstat()
                require_match(stat.S_ISREG(observed.st_mode) and observed.st_nlink == 1
                              and (observed.st_uid, observed.st_gid, stat.S_IMODE(observed.st_mode)) == (guest_uid, guest_gid, 0o600)
                              and (observed.st_dev, observed.st_ino, observed.st_size) == identity,
                              "w5_generated_sqlite_member_drift")
            return True

        verify()
        yield verify
        verify()
