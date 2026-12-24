"""The unregistered-shard rejection names its owner without leaking argv, environment or token values."""

from __future__ import annotations

from dataclasses import replace

from runner_coverage_diagnostics import create_shard_snapshot, unregistered_shard_message

SHARD = ".coverage.b5153a0a0842.pid103457.Xn3T25Hx.H6AIXtWi4F7h"


def _snapshot():
    return create_shard_snapshot(
        shard_name=SHARD, file_type="unregistered", size_bytes=4096, sha256="0" * 64,
        reader_status="unregistered_shard_rejected", stage="pre_combine", child_probe_id="pid=103457",
    )


def test_the_message_keeps_the_shard_name_first_and_then_names_the_owner() -> None:
    samples = [{"category": "inside_selected_source", "digest": str(i) * 16, "safe_label": f"pkg/m{i}.py"}
               for i in range(5)]
    snap = replace(_snapshot(), ppid=4242, launch_role="unregistered", test_owner="tests/x.int.test.py::t",
                   launch_shape="cpython:-c", failure_class="valid_sqlite", measured_files_count=5,
                   measured_classification={"retained_samples": samples})

    message = unregistered_shard_message(snap, SHARD)

    assert message.startswith(f"unregistered coverage shard rejected: {SHARD}; owner: ")
    for field in ("probe=pid=103457", "ppid=4242", "role=unregistered", "test_owner=tests/x.int.test.py::t",
                  "launch_shape=cpython:-c", "failure_class=valid_sqlite", "measured_files=5",
                  "measured_sample=pkg/m0.py,pkg/m1.py,pkg/m2.py"):
        assert field in message
    assert "pkg/m3.py" not in message and len(message) < 1000


def test_argv_environment_and_token_values_never_reach_the_message() -> None:
    snap = replace(_snapshot(), sys_argv="['python3', '-c', 'SECRET-ARGV']", sys_argv_digest="feedface",
                   failure_reason="token=SECRET-TOKEN", has_token=True, launch_shape="cpython:-c")

    message = unregistered_shard_message(snap, SHARD)

    assert "SECRET" not in message and "feedface" not in message and "has_token" not in message


def test_an_unattributed_shard_still_reports_its_probe_and_bounds_each_field() -> None:
    bare = replace(_snapshot(), child_probe_id=None)
    assert unregistered_shard_message(bare, SHARD).endswith("; owner: unknown")

    long_owner = replace(_snapshot(), test_owner="o" * 500)
    message = unregistered_shard_message(long_owner, SHARD)
    assert "o" * 160 in message and "o" * 161 not in message
