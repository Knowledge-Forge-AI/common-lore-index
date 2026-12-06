"""Start the maintained W5 model worker after verifying its source capsule."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

ENTRY = "retrieval_semantic_generator_worker.py"
PIN = re.compile(r"sha256:[a-f0-9]{64}")


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, maximum):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        info = os.fstat(handle.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= maximum, "w5_worker_member")
        raw = handle.read(maximum + 1)
        require(len(raw) == info.st_size, "w5_worker_member_drift")
    return raw


def verify_capsule(source, manifest_raw, expected):
    require(PIN.fullmatch(expected) is not None and digest(manifest_raw) == expected, "w5_worker_manifest")
    values = json.loads(manifest_raw)
    require(type(values) is dict and ENTRY in values and 0 < len(values) <= 32
            and manifest_raw == json.dumps(values, sort_keys=True, separators=(",", ":")).encode(),
            "w5_worker_manifest_format")
    require(set(values) == {member.name for member in source.iterdir()}, "w5_worker_source_census")
    entry = None
    for name, pin in values.items():
        require(re.fullmatch(r"[a-z][a-z0-9_]+\.(?:py|json)", name) is not None and PIN.fullmatch(pin) is not None,
                "w5_worker_member_name")
        data = read(source / name, 512 * 1024)
        require(digest(data) == pin, "w5_worker_source_drift")
        if name == ENTRY:
            entry = data
    return entry


def launch_argv(bootstrap, manifest_sha256, admission_sha256, requirements_sha256):
    require(all(type(pin) is str and PIN.fullmatch(pin) for pin in (manifest_sha256, admission_sha256, requirements_sha256)),
            "w5_worker_launch_identity")
    return ("-I", "-B", "-c", bootstrap.decode("utf-8"), manifest_sha256, admission_sha256, requirements_sha256)


def check_scratch(mountinfo, scratch):
    entries = [line.partition(" - ") for line in mountinfo.splitlines() if line.split()[4:5] == [str(scratch)]]
    require(len(entries) == 1, "w5_worker_scratch_census")
    pre, separator, post = entries[0]
    flags = set(pre.split()[5].split(","))
    require(separator == " - " and post.split()[0] == "tmpfs"
            and {"rw", "nosuid", "nodev"} <= flags and not flags & {"noexec", "ro"},
            "w5_worker_scratch_flags")


def prepare_dependencies(model, scratch, expected):
    from retrieval_semantic_generator_artifacts import derive_offline_requirements, verify_artifact_directory

    profile = verify_artifact_directory(model)
    raw = derive_offline_requirements(profile).encode()
    require(digest(raw) == expected, "w5_worker_requirements")
    path = scratch / "requirements.txt"
    path.write_bytes(raw)
    site = scratch / "site"
    command = (
        sys.executable, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir",
        "install", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps", "--no-compile",
        "--target", str(site), "-r", str(path),
    )
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent", "PIP_CONFIG_FILE": os.devnull,
           "TMPDIR": str(scratch), "LANG": "C.UTF-8"}
    result = subprocess.run(command, cwd=model, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=120, check=False)
    require(result.returncode == 0 and site.is_dir(), "w5_worker_offline_dependencies")
    return site


def verify_worker_admission(root, request, admission, expected):
    from retrieval_semantic_generator_worker_protocol import (
        MAX_ADMISSION_BYTES, MAX_REQUEST_BYTES, WORKER_SOURCE_FILES, parse_controller_admission, parse_worker_request,
    )

    request_raw = read(request / "request.json", MAX_REQUEST_BYTES)
    admission_raw = read(admission / "admission.json", MAX_ADMISSION_BYTES)
    document, _ = parse_worker_request(request_raw)
    closure = {name: digest(read(root / name, 512 * 1024)) for name in WORKER_SOURCE_FILES}
    parse_controller_admission(admission_raw, expected_admission_sha256=expected, request=document,
                              request_sha256=digest(request_raw), source_closure=closure)


def record_preimport_refusal(response, code):
    try:
        with os.fdopen(os.open(response / "worker-preimport-failure",
                               os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as stream:
            stream.write(code)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        return


def run_verified_worker(worker, program, request, admission, model, response, admission_sha256):
    from importlib import import_module

    numpy = import_module("numpy")
    onnxruntime = import_module("onnxruntime")
    tokenizers = import_module("tokenizers")
    make_native_runtime_factory = import_module("retrieval_semantic_generator_kernel_runtime_factory").make_native_runtime_factory
    from retrieval_semantic_generator_kernel_runtime_types import NativeRuntimeModules
    from retrieval_semantic_generator_worker_protocol import WorkerRequestError

    modules = NativeRuntimeModules(numpy, onnxruntime, tokenizers, tokenizers.__version__)
    namespace = {"__name__": ENTRY.removesuffix(".py"), "__file__": program}
    exec(compile(worker, program, "exec"), namespace)
    try:
        namespace["run_worker"](
            request / "request.json", model, response,
            admission_path=admission / "admission.json",
            expected_admission_sha256=admission_sha256,
            runtime_factory=make_native_runtime_factory(modules),
        )
    except (WorkerRequestError, OSError):
        return 1
    return 0


def main():
    root = Path("/source")
    control = Path("/control")
    request = Path("/request")
    admission = Path("/admission")
    model = Path("/model")
    response = Path("/response")
    scratch = Path("/scratch")
    response_verified = False
    try:
        require(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and os.geteuid() != 0
                and len(sys.argv) == 4 and not Path("/var/run/docker.sock").exists(), "w5_worker_process_isolation")
        require(all(os.statvfs(path).f_flag & os.ST_RDONLY for path in (root, control, request, admission, model))
                and not (os.statvfs(response).f_flag & os.ST_RDONLY) and not any(response.iterdir()),
                "w5_worker_mount_mode")
        response_verified = True
        worker = verify_capsule(root, read(control / "worker-source-manifest.json", 65536), sys.argv[1])
        require(all(PIN.fullmatch(value) is not None for value in sys.argv[2:]), "w5_worker_launch_identity")
        check_scratch(Path("/proc/self/mountinfo").read_text(), scratch)
    except (OSError, TypeError, ValueError):
        if response_verified:
            record_preimport_refusal(response, b"source\n")
        sys.stderr.write("w5_worker_preimport_refused\n")
        return 2
    program = str(root / ENTRY)
    sys.path.insert(0, str(root))
    try:
        verify_worker_admission(root, request, admission, sys.argv[2])
    except (OSError, ValueError, RuntimeError):
        record_preimport_refusal(response, b"admission\n")
        sys.stderr.write("w5_worker_preimport_admission_refused\n")
        return 2
    with TemporaryDirectory(prefix="w5-dependencies-", dir=scratch) as directory:
        try:
            site = prepare_dependencies(model, Path(directory), sys.argv[3])
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            record_preimport_refusal(response, b"dependencies\n")
            sys.stderr.write("w5_worker_offline_dependencies_refused\n")
            return 2
        sys.path.insert(1, str(site))
        try:
            return run_verified_worker(worker, program, request, admission, model, response, sys.argv[2])
        except ImportError:
            record_preimport_refusal(response, b"runtime-import\n")
            sys.stderr.write("w5_worker_runtime_import_refused\n")
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
