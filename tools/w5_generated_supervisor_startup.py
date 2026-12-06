"""Verify and enter the generated native rehearsal from an owned supervisor."""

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
    if (bundle["mode"] != "synthetic" or bundle["slots"] != 72 or bundle["study_authority"] != "none"
            or bundle["sealed_inputs_opened"] is not False):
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
    grant_module = root / "tools/w5_generated_rehearsal_grant.py"
    verified(grant_module, bundle["supervisor_grant_source_sha256"], 128 * 1024)
    sys.path[:0] = [str(root / name) for name in ("tools", "installed", "support")]
    from w5_generated_inner_rehearsal import run_inner_rehearsal
    import w5_generated_rehearsal_grant
    if Path(w5_generated_rehearsal_grant.__file__).resolve(strict=True) != grant_module:
        raise ValueError("generated supervisor grant module origin")

    authority = w5_generated_rehearsal_grant.bind_grant(grant, bundle=bundle, bundle_sha256=bundle_pin, backings=Path("/work/rehearsal/backings"))
    terminal = run_inner_rehearsal(
        authority=authority, docker=tool_path("docker"), dockerd=tool_path("dockerd"), python=Path(sys.executable),
        psql=tool_path("psql"), nsenter=tool_path("nsenter"), wait_timeout=300, controller_timeout=240,
    )
    print(json.dumps({"schema": "cloe-w5-generated-supervisor-terminal-v1", "bundle_sha256": bundle_pin,
                      "terminal_sha256": sha256(terminal).hexdigest(), "terminal_bytes": len(terminal)}), flush=True)


def main():
    if not (sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and len(sys.argv) in (3, 4)):
        raise ValueError("generated supervisor interpreter flags")
    bundle_pin, grant_pin = sys.argv[1:3]
    bundle, grant = scope(bundle_pin, grant_pin)
    if len(sys.argv) == 3:
        interpreter = stage_python(bundle)
        os.execve(interpreter, (str(interpreter), "-I", "-B", sys.argv[0], bundle_pin, grant_pin, "run"), ENV)
    if sys.argv[3] != "run":
        raise ValueError("generated supervisor command")
    run_verified(bundle, grant, bundle_pin)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        message = str(error)
        reason = message if re.fullmatch(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}", message) else type(error).__name__
        print(json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": reason}), flush=True)
        raise SystemExit(2) from None
