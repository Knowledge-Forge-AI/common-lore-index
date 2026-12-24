"""Generated diagnostic qualification wiring for NATIVE10-C (phase W5REC-R7; ADR 0244).

W5 recovery spec sections 5.4, 8.3 and 9 item 11. NATIVE10-C runs the approved preflight diagnostic
(``tools/run_w5_heldout_preflight_diagnostic.py``) on the generated native qualification cohort, whose expected
condition set is empty, so that NATIVE10-B can complete on the same cohort. This module prepares what that run
needs and nothing else:

- ``prepare_generated_diagnostic`` creates one fresh private base outside any qualification home. It builds the
  generated reservation and recovery ledgers of section 5.4 with R4b's builder (``build_generated_ledgers``,
  through the validating writer; there is no precondition bypass), writes a custody directory holding only the
  committed ``evaluator.tar`` (never ``grade.tar``; section 5.2), and writes the canonical host configuration
  that ``read_host_inputs`` accepts.
- ``generated_attempt_1_envelope`` builds the generated counterpart of attempt 1's reviewed runtime-v2 envelope.
  Attempt 1 ran on the sealed cohort, so its ``input_commitment`` pin cannot equal a generated diagnostic's. The
  generated envelope carries the diagnostic envelope's nine attempt-1 pins (``ATTEMPT_1_PINS``) unchanged, and
  deterministic generated values for every other pin. Its ``publication_inputs`` pin is
  ``generated_attempt_1_sha256``, the value the generated plan's ``attempt_1_sha256`` must carry.

The diagnostic envelope, its review, the plan (including ``item_7_check_sha256``, the section 8.1 item 7 checker's
result on H, which does not depend on the cohort) and the approval stay custodian and operator records; this
module never writes them. The module's name is outside ``w5_preflight_diagnostic_*``, so it is not part of the
diagnostic program the envelope pins.
"""

from collections.abc import Mapping
from dataclasses import asdict
import hashlib
import os
from pathlib import Path

from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment, require_match
from run_w5_heldout_preflight_diagnostic import HOST_SCHEMA, read_host_inputs
from w5_generated_recovery_ledger import GeneratedLedgers, build_generated_ledgers
from w5_heldout_reviewed_runtime import _PINS_V2, RUNTIME_SCHEMA_V2, read_runtime_pins
from w5_preflight_diagnostic_plan import ATTEMPT_1_PINS, CUSTODY_MEMBER, read_custody_directory
from w5_native_qualification_authority import native_qualification_commitment
from w5_recovery_ledger import refuse_qualification_home
from w5_synthetic_matched_archives import make_native_qualification_archives, synthetic_tar

HOST_CONFIGURATION = "host-configuration.json"
ROOTS = ("reservation", "recovery", "runs", "custody")
_CODE = "w5_generated_diagnostic"


def diagnostic_commitment() -> tuple[InputCommitment, str]:
    """NATIVE10-C's cohort: the generated native qualification commitment and its ``sha256:`` digest."""
    commitment = native_qualification_commitment()
    return commitment, digest_json(asdict(commitment))


def _generated(cohort_sha256: str, label: str) -> str:
    return hashlib.sha256(f"cloe-w5-generated-diagnostic\n{label}\n{cohort_sha256}\n".encode("ascii")).hexdigest()


def generated_attempt_1_sha256(cohort_sha256: str) -> str:
    """The generated attempt-1 ``publication_inputs`` pin (bare hex) that the plan's ``attempt_1_sha256`` carries."""
    return _generated(cohort_sha256, "attempt-1-publication-inputs")


def generated_attempt_1_envelope(pins: Mapping[str, str], *, cohort_sha256: str) -> bytes:
    """A canonical runtime-v2 envelope carrying exactly the nine attempt-1 pins of the diagnostic envelope."""
    require_match(isinstance(pins, Mapping) and set(pins) == set(ATTEMPT_1_PINS), _CODE + "_attempt_1_pins")
    values = {name: pins[name] if name in pins else "sha256:" + _generated(cohort_sha256, "attempt-1-" + name)
              for name in _PINS_V2}
    values["publication_inputs"] = "sha256:" + generated_attempt_1_sha256(cohort_sha256)
    raw = canonical_bytes({
        "schema": RUNTIME_SCHEMA_V2, "commit": _generated(cohort_sha256, "attempt-1-commit")[:40],
        "tree": _generated(cohort_sha256, "attempt-1-tree")[:40], "cohort_sha256": cohort_sha256, "pins": values,
    })
    parsed = read_runtime_pins(raw)
    require_match(all(parsed.pins[name] == pins[name] for name in ATTEMPT_1_PINS), _CODE + "_attempt_1_pins")
    return raw


def _private_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    os.chmod(path, 0o700)
    return path


def prepare_generated_diagnostic(
    base: Path, *, records: Mapping[str, Path], worker_source_closure: Mapping[str, str],
    private_markers: tuple[str, ...], database_args: tuple[str, ...], database_environment: tuple[str, ...],
    model_root: Path, docker: Path, socket: Path, psql: Path, nsenter: Path,
) -> tuple[Path, bytes, GeneratedLedgers]:
    """Create ``base`` with fresh ledgers, custody and runs roots; return the host configuration path and bytes.

    ``base`` must not exist, its parent must resolve to itself, and no directory on the way may be a qualification
    home. The configuration is written last, exclusively, and only after ``read_host_inputs`` accepts its bytes.
    """
    require_match(isinstance(base, Path) and base.is_absolute() and not os.path.lexists(base)
                  and base.parent.resolve(strict=True) == base.parent, _CODE + "_base")
    refuse_qualification_home(base.parent)
    commitment, cohort = diagnostic_commitment()
    _private_directory(base)
    roots = {name: _private_directory(base / name) for name in ROOTS}
    ledgers = build_generated_ledgers(roots["reservation"], roots["recovery"], cohort_sha256=cohort)
    member = roots["custody"] / CUSTODY_MEMBER
    descriptor = os.open(member, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(synthetic_tar(make_native_qualification_archives().evaluator))
    read_custody_directory(roots["custody"], commitment)
    raw = canonical_bytes({
        "schema": HOST_SCHEMA, "cohort_sha256": cohort,
        "records": {name: str(path) for name, path in records.items()},
        "custody": str(roots["custody"]), "runs_root": str(roots["runs"]),
        "reservation_root": str(roots["reservation"]), "recovery_root": str(roots["recovery"]),
        "model_root": str(model_root), "docker": str(docker), "socket": str(socket), "psql": str(psql),
        "nsenter": str(nsenter), "reservation_identity": list(ledgers.reservation_identity),
        "recovery_identity": list(ledgers.recovery_identity),
        "worker_source_closure": dict(worker_source_closure), "private_markers": list(private_markers),
        "database": {"args": list(database_args), "environment": list(database_environment)},
    })
    inputs = read_host_inputs(raw)
    require_match(inputs.cohort_sha256 == cohort and inputs.paths["custody"] == roots["custody"], _CODE + "_host")
    path = base / HOST_CONFIGURATION
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
    return path, raw, ledgers


__all__ = [
    "HOST_CONFIGURATION", "ROOTS", "diagnostic_commitment", "generated_attempt_1_envelope",
    "generated_attempt_1_sha256", "prepare_generated_diagnostic",
]
