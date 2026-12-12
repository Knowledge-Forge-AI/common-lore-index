"""Publish a worker cleanup receipt only after the exact owned lifecycle closes."""

from collections.abc import Callable
import re

from retrieval_w5_matched_inputs import require_match
from w5_model_cleanup_binding import ModelCleanupBinding
from w5_native_role_lifecycle import RoleExit


def publish_model_cleanup(publish, binding, observed_exit, *, identifier, image, phase, verify_absent: Callable[[str], bool]):
    """Record a successful, removed worker without exposing its container ID to rank."""
    require_match(type(binding) is ModelCleanupBinding and type(observed_exit) is RoleExit
                  and type(identifier) is str and re.fullmatch(r"[a-f0-9]{64}", identifier) is not None
                  and (observed_exit.identifier, observed_exit.image, observed_exit.phase) == (identifier, image, phase)
                  and type(observed_exit.exit_code) is int and observed_exit.exit_code == 0
                  and observed_exit.oom_killed is False and observed_exit.interrupted is False,
                  "w5_model_cleanup_owner")
    require_match(verify_absent(identifier) is True, "w5_model_cleanup_absence")
    publish(binding.member, binding.encoded())
