"""Generated mixed-v1 destination assertions kept outside shared readback."""

from dataclasses import replace
from pathlib import Path
import sys

import pytest

from common_lore_index.retrieval.projection_build import CapturedTextProjection
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_mixed_ranking import NativeLaunch
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_store_destination import MixedStoreDestination, resolve_mixed_store_destination
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def prove_mixed_store_refusals(
    arm: str, reference_arm: str, pin: VerifiedPublicationPin,
    projection: CapturedTextProjection, expected_projection_sha256: str,
) -> None:
    """Keep wrong-generation, wrong-backend and projection drift cases with readback support."""
    with pytest.raises(ValueError, match="mixed_store_destination:generation"):
        resolve_mixed_store_destination(arm, 2, pin)
    inverse = "postgresql" if pin.backend == "sqlite" else "sqlite"
    with pytest.raises(ValueError, match="mixed_store_destination:backend"):
        resolve_mixed_store_destination(f"current_graph_baseline:{inverse}", 1, pin)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_identity"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=replace(projection, candidate_id="substituted"),
            expected_projection_sha256=expected_projection_sha256,
        )
    changed = replace(projection, aggregate_input_bytes_read=projection.aggregate_input_bytes_read + 1)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_anchor"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=changed, expected_projection_sha256=expected_projection_sha256,
        )


def execute_bound_fts(
    request: MixedExecutionRequest, *, home: Path, destination: MixedStoreDestination,
) -> TaskOutcome:
    assert destination.lexical_generation_id is not None
    return execute_postgres_native_fts_task(
        request, home, expected_publication=destination.accepted_reference,
        expected_lexical_generation_id=destination.lexical_generation_id,
    )


def prove_fts_refuses_other_generation(
    request: MixedExecutionRequest, home: Path, destination: MixedStoreDestination,
) -> None:
    wrong = "lexgen1:" + "0" * 64
    assert destination.lexical_generation_id != wrong
    with pytest.raises(ValueError, match="postgres_native_fts:lexical_generation_changed"):
        execute_postgres_native_fts_task(
            request, home, expected_publication=destination.accepted_reference,
            expected_lexical_generation_id=wrong,
        )


_GENERATED_NATIVE_CHILD = """
from pathlib import Path
import sys
source = Path(sys.argv[1])
sys.path[:0] = [str(source / "tools"), str(source / "src/main/python")]
from retrieval_body_study_files import publish_member
from retrieval_evaluation_mixed_request import decode_mixed_execution_request
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

document = strict_json(bytes.fromhex(sys.argv[2]))
view = MaterializedNativeView(
    Path(document["root"]), tuple(document["paths"]),
    {key: tuple(value) for key, value in document["bindings"].items()},
    document["surfaces"], document["excluded"],
)
request = decode_mixed_execution_request(
    bytes.fromhex(sys.argv[3]), expected_sha256=sys.argv[4], destination_sha256=sys.argv[5],
)
state, envelope, elapsed, accounting = execute_native_baseline_task(request, view)
frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + bytes((10,))
publish_member(Path(sys.argv[6]), "metadata.json", canonical_bytes({
    "request_sha256": sys.argv[4], "destination_sha256": sys.argv[5],
    "stdout_sha256": digest_bytes(frame), "state": state.value,
    "elapsed_ns": elapsed, "byte_accounting": accounting.to_dict(),
}))
sys.stdout.buffer.write(frame)
"""


def fixture_native_launch(
    metadata_root: Path, native_view: MaterializedNativeView, raw: bytes, destination: str,
) -> NativeLaunch:
    metadata_root.mkdir(mode=0o700)
    cwd = metadata_root.parent
    source_root = Path(__file__).resolve().parents[5]
    view_payload = canonical_bytes({
        "root": str(native_view.view_root), "paths": native_view.selected_relative_paths,
        "bindings": dict(native_view.path_to_binding), "surfaces": dict(native_view.path_to_surface),
        "excluded": dict(native_view.excluded_bindings),
    }).hex()
    argv = (
        sys.executable, "-I", "-B", "-c", _GENERATED_NATIVE_CHILD, str(source_root),
        view_payload, raw.hex(), digest_bytes(raw), destination, str(metadata_root),
    )
    return NativeLaunch(argv, cwd, metadata_root, native_command_sha256(argv, cwd), 10)
