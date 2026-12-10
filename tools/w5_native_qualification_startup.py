"""Verify and enter the generated native qualification from an owned supervisor."""

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import stat
import subprocess
import sys


INPUTS = Path("/inputs")
WHEEL = INPUTS / "common_lore_index-0.1.0-py3-none-any.whl"
VENV = Path("/tmp/w5-generated-supervisor-python")
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "PIP_CONFIG_FILE": os.devnull}


def verified(path, digest, maximum, *, digest_only=False):
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or path.resolve(strict=True) != path:
        raise ValueError("generated supervisor input pin")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= maximum
                or not os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY):
            raise ValueError("generated supervisor input owner or mount")
        if digest_only:
            raw = None
            observed = file_digest(stream, "sha256")
        else:
            raw = stream.read(maximum + 1)
            observed = sha256(raw)
        if observed.hexdigest() != digest or (raw is not None and len(raw) != info.st_size):
            raise ValueError("generated supervisor input digest")
        return raw


def scope(bundle_pin, grant_pin):
    bundle = json.loads(verified(INPUTS / "bundle.json", bundle_pin, 65536))
    grant = verified(INPUTS / "grant.json", grant_pin, 8192)
    if (bundle["mode"] != "generated-native-qualification" or bundle["attempt_id"] != "rc010-w5-native-qualification1"
            or type(bundle["slots"]) is not int or bundle["slots"] != 72
            or bundle["native_platform"] != "linux/arm64" or bundle["sealed_inputs_opened"] is not False):
        raise ValueError("generated supervisor scope")
    return bundle, grant


def stage_python(bundle):
    if VENV.exists():
        raise ValueError("generated supervisor Python environment occupied")
    verified(WHEEL, bundle["release_wheel_sha256"], 32 * 1024**2, digest_only=True)
    subprocess.run(
        (sys.executable, "-I", "-B", "-m", "venv", "--system-site-packages", "--without-pip", str(VENV)),
        check=True, env=ENV, timeout=30, stdin=subprocess.DEVNULL, capture_output=True,
    )
    interpreter = VENV / "bin/python"
    subprocess.run(
        (interpreter, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir",
         "install", "--ignore-installed", "--no-deps", "--no-index", "--no-compile", str(WHEEL)),
        check=True, env=ENV, timeout=60, stdin=subprocess.DEVNULL, capture_output=True,
    )
    return interpreter


def tool_path(name):
    found = shutil.which(name, path=ENV["PATH"])
    if found is None:
        raise ValueError("generated supervisor SDK tool unavailable")
    return Path(found)


def run_verified(bundle, grant, bundle_pin):
    if Path(sys.executable) != VENV / "bin/python":
        raise ValueError("generated supervisor Python interpreter mismatch")
    owner = INPUTS / "owner"
    root = owner / "source"
    verifier = owner / "verify-source.py"
    verified(verifier, bundle["owner_verifier_sha256"], 64 * 1024)
    if not os.statvfs(root).f_flag & os.ST_RDONLY:
        raise ValueError("generated supervisor owner source mount")
    run_path(str(verifier))["verify_publisher_source"](root, owner / "source-manifest.json", bundle["owner_source_sha256"])
    grant_module = root / "tools/w5_native_qualification_preparation.py"
    verified(grant_module, bundle["supervisor_grant_source_sha256"], 128 * 1024)
    sys.path[:0] = [str(root / name) for name in ("tools", "installed", "support")]
    import w5_native_qualification_preparation
    from w5_native_qualification_activation import materialize_activation
    from w5_native_qualification_inner import run_inner_qualification
    from w5_native_qualification_live_stages import bind_stage_exchange, verify_outer_backings
    from w5_native_qualification_pin import CONTROL_ROOT
    from w5_native_qualification_owner import QualificationApproval
    from w5_native_qualification_publication_exchange import (
        APPROVAL_MOUNT, publication_exchange,
    )
    from w5_native_qualification_stage_authority import bind_stage_authority
    from w5_native_qualification_transport import publication_frame
    if Path(w5_native_qualification_preparation.__file__).resolve(strict=True) != grant_module:
        raise ValueError("generated supervisor grant module origin")

    def emit(frame):
        sys.stdout.buffer.write(frame)
        sys.stdout.buffer.flush()

    def approve_runtime(observation):
        # The held-out qualification owner created both under its disposable home and requires these exact paths.
        authority = Path("/work/qualification-home/approvals")
        ledger = Path("/work/qualification-home/ledger")
        handoff = publication_exchange(observation, private_approval=authority, emit=emit, timeout=240)
        publication = "sha256:" + sha256(publication_frame(observation)).hexdigest()
        exchange = bind_stage_exchange(approval_mount=APPROVAL_MOUNT, private_approval=authority, emit=emit, timeout=90)
        decision, decision_pin, activation_frame = materialize_activation(
            handoff.decision, envelope=handoff.envelope, review=handoff.review,
            cohort=observation.scope.cohort_sha256, ledger=ledger, publication=publication, exchange=exchange,
        )
        stage_authority = bind_stage_authority(
            publication_sha256=publication, activation_request_sha256=activation_frame,
            approval_root=authority, exchange=exchange,
        )
        return QualificationApproval(
            decision, decision_pin, handoff.envelope, handoff.review, handoff.result,
            ledger, authority, stage_authority.rank, stage_authority.model, stage_authority.grade,
            lambda mounts: verify_outer_backings(APPROVAL_MOUNT, CONTROL_ROOT, mounts),
        )

    authority = w5_native_qualification_preparation.bind_preparation_grant(
        grant, expected_grant_sha256="sha256:" + sha256(grant).hexdigest(),
        expected_bundle_sha256=bundle_pin, approve_runtime=approve_runtime,
    )
    terminal = run_inner_qualification(
        authority=authority, docker=tool_path("docker"), dockerd=tool_path("dockerd"), python=Path(sys.executable),
        psql=tool_path("psql"), nsenter=tool_path("nsenter"), wait_timeout=300, controller_timeout=240,
    )
    failure_point = bundle.get("qualification_failure_point")
    if failure_point is not None:
        # The host accepts this line only in place of the declared point's stage frame; an invalid record refuses.
        from w5_native_qualification_stage_frames import failure_terminal_line
        emit(failure_terminal_line(terminal, bundle_sha256=bundle_pin, failure_point=failure_point) + b"\n")
        return
    print(json.dumps({"schema": "cloe-w5-generated-supervisor-terminal-v1", "bundle_sha256": bundle_pin,
                      "terminal_sha256": sha256(terminal).hexdigest(), "terminal_bytes": len(terminal)}), flush=True)


def main():
    if not (sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and len(sys.argv) in (3, 4, 6)):
        raise ValueError("generated supervisor interpreter flags")
    bundle_pin, grant_pin = sys.argv[1:3]
    bundle, grant = scope(bundle_pin, grant_pin)
    if len(sys.argv) == 6:
        if sys.argv[3] != "deliver-pin":
            raise ValueError("generated supervisor command")
        program = INPUTS / "owner/source/tools/w5_native_qualification_pin.py"
        verified(program, bundle["approval_pin_source_sha256"], 64 * 1024)
        deliver = run_path(str(program))["deliver_pin"]
        deliver(sys.argv[5], stage=sys.argv[4])
        return
    if len(sys.argv) == 3:
        interpreter = stage_python(bundle)
        os.execve(interpreter, (str(interpreter), "-I", "-B", sys.argv[0], bundle_pin, grant_pin, "run"), ENV)
    if sys.argv[3] != "run":
        raise ValueError("generated supervisor command")
    run_verified(bundle, grant, bundle_pin)


def refusal_code(error):
    """Report a bounded refusal code or hashed site from the exact generated capsule."""
    message = str(error)
    if re.fullmatch(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}", message):
        return message
    categories = {
        "BodyStudyRefusal": "body_study", "StudySchemaRefusal": "study_schema",
        "MatchedPlanRefusal": "matched_plan", "ValueError": "value", "PermissionError": "permission",
        "FileNotFoundError": "missing", "TimeoutError": "timeout", "CalledProcessError": "child",
        "RuntimeError": "runtime", "OSError": "os",
    }
    category = categories.get(type(error).__name__, "other")
    detail = category
    frame = error.__traceback__
    for _ in range(64):
        if frame is None:
            break
        site = frame.tb_frame.f_code.co_filename
        line = frame.tb_lineno
        if (re.fullmatch(r"/inputs/(?:startup\.py|owner/source/(?:installed|support|tools)/[a-zA-Z0-9_./-]+\.py)", site)
                and 1 <= line <= 999999):
            detail = f"{category}_site_{sha256(site.encode('ascii')).hexdigest()[:12]}_line_{line}"
        frame = frame.tb_next
    return "w5_qualification_diagnostic_" + detail


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": refusal_code(error)}), flush=True)
        raise SystemExit(2) from None
