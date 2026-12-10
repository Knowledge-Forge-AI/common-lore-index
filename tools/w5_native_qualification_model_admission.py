"""Release one model request for the exact generated native cohort."""

from w5_heldout_model_admission import bind_heldout_model_admission
from w5_native_qualification_authority import require_native_qualification_commitment


def bind_native_qualification_model_admission(*, attempt_id, worker_source_closure, confirm_model_authorization):
    """Require a separately approved request still bound to the generated cohort."""
    return bind_heldout_model_admission(
        attempt_id=attempt_id, worker_source_closure=worker_source_closure,
        confirm_model_authorization=confirm_model_authorization,
        verify_commitment=require_native_qualification_commitment, code="w5_qualification_model",
    )
