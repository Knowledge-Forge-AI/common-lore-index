"""Provision the installed Rust launcher from one authenticated Server kit."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile

from rc010_w6_wheel_payload_identity import authenticate
from retrieval_supplement_primitives import strict_json

MAX_KIT_BYTES = 16 * 1024**2
MAX_UNPACKED_BYTES = 32 * 1024**2
MAX_MEMBERS = 256
HEX40 = re.compile("[0-9a-f]{40}")
HEX64 = re.compile("[0-9a-f]{64}")
PRODUCT = "version/common_lore_index-0.1.0-py3-none-any.whl"
DEPENDENCIES = {
    "artifacts/psycopg-3.3.6-py3-none-any.whl": "a1db9f7148b06a28606767efaca51fa6f9398c5c0a3810519be69d7000bdb631",
    "artifacts/typing_extensions-4.16.0-py3-none-any.whl": "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
}


@dataclass(frozen=True, slots=True)
class LauncherPins:
    source: str
    tree: str
    kit_sha256: str
    payload_sha256: str


def _read_wheels(kit: Path, pins: LauncherPins) -> dict[str, bytes]:
    if not kit.is_file():
        raise ValueError("installed_launcher_kit_missing")
    with kit.open("rb") as stream:
        raw = stream.read(MAX_KIT_BYTES + 1)
    if not 0 < len(raw) <= MAX_KIT_BYTES or sha256(raw).hexdigest() != pins.kit_sha256:
        raise ValueError("installed_launcher_kit_digest")
    wanted = {PRODUCT, *DEPENDENCIES}
    names: set[str] = set()
    selected: dict[str, bytes] = {}
    remaining = MAX_UNPACKED_BYTES
    with tarfile.open(fileobj=BytesIO(raw), mode="r|gz") as archive:
        for entry in archive:
            member = PurePosixPath(entry.name)
            if (len(names) >= MAX_MEMBERS or entry.name in names or member.is_absolute()
                    or ".." in member.parts or member.as_posix() != entry.name
                    or not entry.isfile() or entry.issparse() or not 0 < entry.size <= remaining):
                raise ValueError("installed_launcher_kit_member")
            names.add(entry.name)
            remaining -= entry.size
            if entry.name in wanted or entry.name == "manifest.json":
                body = archive.extractfile(entry)
                if body is None:
                    raise ValueError("installed_launcher_kit_payload")
                with body:
                    selected[entry.name] = body.read(entry.size + 1)
                if len(selected[entry.name]) != entry.size:
                    raise ValueError("installed_launcher_kit_payload")
    if set(selected) != wanted | {"manifest.json"}:
        raise ValueError("installed_launcher_kit_census")
    manifest = strict_json(selected.pop("manifest.json"), maximum_bytes=128 * 1024)
    if (type(manifest) is not dict or manifest.get("candidate") != pins.source
            or manifest.get("candidate_tree") != pins.tree or type(manifest.get("members")) is not dict
            or names != set(manifest["members"]) | {"manifest.json"}):
        raise ValueError("installed_launcher_kit_source")
    expected = DEPENDENCIES | {PRODUCT: manifest.get("wheel_sha256")}
    for name, content in selected.items():
        entry = manifest["members"][name]
        digest = sha256(content).hexdigest()
        if (type(entry) is not dict or entry.get("sha256") != digest or entry.get("size") != len(content)
                or digest != expected[name]):
            raise ValueError("installed_launcher_kit_wheel")
    return selected


def provision(
    kit: Path, destination: Path, python: Path, payload_manifest: bytes, pins: LauncherPins,
    *, darwin_libpq_dir: Path | None = None,
) -> dict[str, object]:
    """Create a new disposable installed runtime with pip's local-file resolver."""
    if not all(path.is_absolute() and path.resolve() == path for path in (kit, destination, python)):
        raise ValueError("installed_launcher_path")
    if (not all(HEX40.fullmatch(value) for value in (pins.source, pins.tree))
            or not all(HEX64.fullmatch(value) for value in (pins.kit_sha256, pins.payload_sha256))
            or sha256(payload_manifest).hexdigest() != pins.payload_sha256):
        raise ValueError("installed_launcher_pins")
    if darwin_libpq_dir is not None and (
        sys.platform != "darwin" or not darwin_libpq_dir.is_absolute()
        or darwin_libpq_dir.resolve() != darwin_libpq_dir or not (darwin_libpq_dir / "libpq.dylib").is_file()
    ):
        raise ValueError("installed_launcher_darwin_libpq_path")
    selected = _read_wheels(kit, pins)
    destination.mkdir(mode=0o700, exist_ok=False)
    wheels = destination / "wheels"
    wheels.mkdir(mode=0o700)
    requirements = destination / "requirements.txt"
    for name, content in selected.items():
        with open(wheels / PurePosixPath(name).name, "xb", opener=_owner_file) as handle:
            handle.write(content)
    product = wheels / PurePosixPath(PRODUCT).name
    wheel_sha256 = authenticate(product, payload_manifest, pins.payload_sha256, pins.tree)
    with open(requirements, "x", opener=_owner_file, encoding="ascii") as requirements_file:
        for name, content in sorted(selected.items()):
            wheel = wheels / PurePosixPath(name).name
            requirements_file.write(f"{wheel.as_uri()} --hash=sha256:{sha256(content).hexdigest()}\n")

    env = {"PATH": str(python.parent), "HOME": str(destination), "LC_ALL": "C", "PIP_CONFIG_FILE": os.devnull}

    def run(*argv: str) -> str:
        result = subprocess.run(argv, cwd=destination, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, check=False, timeout=90, text=True)
        if result.returncode != 0:
            raise RuntimeError("installed_launcher_offline_command_failed")
        return result.stdout.strip()

    runtime = destination / "runtime"
    run(str(python), "-IB", "-m", "venv", str(runtime))
    interpreter = str(runtime / "bin/python")
    pip = [interpreter, "-IB", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    run(*pip, "install", "--no-index", "--no-cache-dir", "--only-binary=:all:",
        "--require-hashes", "-r", str(requirements))
    run(*pip, "check")
    env["PSYCOPG_IMPL"] = "python"
    if darwin_libpq_dir is not None:
        env["DYLD_LIBRARY_PATH"] = str(darwin_libpq_dir)
    observation = json.loads(run(interpreter, "-IB", "-c", """
import importlib.metadata as m
import json
from pathlib import Path
import sys
import common_lore_index
import psycopg
assert sys.prefix != sys.base_prefix
assert Path(common_lore_index.__file__).is_relative_to(Path(sys.prefix))
assert psycopg.pq.__impl__ == 'python' and psycopg.pq.version() > 0
print(json.dumps({
    'libpq_version': psycopg.pq.version(),
    'psycopg_impl': psycopg.pq.__impl__,
    'package_versions': {p: m.version(p) for p in ['common-lore-index','psycopg','typing-extensions']},
}))
"""))
    if observation["package_versions"] != {
        "common-lore-index": "0.1.0", "psycopg": "3.3.6", "typing-extensions": "4.16.0",
    }:
        raise RuntimeError("installed_launcher_package_versions")
    return observation | {"wheel_sha256": wheel_sha256, "wheel_filename": product.name}


def _owner_file(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)
