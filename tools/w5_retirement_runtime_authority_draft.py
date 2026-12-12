"""Bind one retirement approval to the controller's pre-rank endpoint witness."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256

from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_retirement_approval_reader_draft import read_approved_scope
from w5_retirement_attachment_draft import Endpoint, verify_attachment
from w5_retirement_issuer import ApprovedScope, verify_scope

_LIMIT = 4096
_FIELDS = ("schema", "scope_sha256", "endpoint_sha256")


def endpoint_sha256(endpoint: Endpoint) -> str:
    return sha256(canonical_bytes(asdict(endpoint))).hexdigest()


@dataclass(frozen=True, slots=True)
class ApprovedRetirementRuntime:
    scope: ApprovedScope
    endpoint: Endpoint
    observe_endpoint: Callable[[], Endpoint]

    def observe_attachment_sha256(self) -> str:
        return verify_attachment(self.endpoint, self.observe_endpoint())

    def matches_open_socket(self, pid: int, birth: int, socket: tuple[int, int, int, int]) -> bool:
        return (pid, birth, socket) == (self.endpoint.pid, self.endpoint.process_start, self.endpoint.socket)


def bind_retirement_runtime(
    *, envelope_raw: bytes, expected_envelope_sha256: str, scope_raw: bytes,
    endpoint: Endpoint, observe_endpoint: Callable[[], Endpoint], route, rank_plan, catalog_identity: str,
) -> ApprovedRetirementRuntime:
    """Require the launch authority's pin to cover both the scope and observed endpoint."""
    require_match(type(envelope_raw) is bytes and 0 < len(envelope_raw) <= _LIMIT
                  and sha256(envelope_raw).hexdigest() == digest_value(expected_envelope_sha256),
                  "w5_runtime_retirement_approval_pin")
    envelope = check_keys(strict_json(envelope_raw, maximum_bytes=_LIMIT), _FIELDS, "w5_runtime_retirement_envelope")
    require_match(envelope_raw == canonical_bytes(envelope) and envelope["schema"] == "cloe-w5-retirement-runtime-v1",
                  "w5_runtime_retirement_approval_wire")
    scope = read_approved_scope(scope_raw, expected_sha256=envelope["scope_sha256"])
    require_match(type(endpoint) is Endpoint and endpoint_sha256(endpoint) == digest_value(envelope["endpoint_sha256"]),
                  "w5_runtime_retirement_endpoint_pin")
    bound = ApprovedRetirementRuntime(scope, endpoint, observe_endpoint)
    verify_scope(scope, route=route, plan=rank_plan, catalog_identity=catalog_identity,
                 observed_attachment_sha256=bound.observe_attachment_sha256())
    return bound
