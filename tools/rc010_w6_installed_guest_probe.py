"""Qualify the installed v0.1.0 Rust Server guest on native AMD64.

Use preinstalled, hash-bound inputs. This command performs no pulls,
builds or dependency installation.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import sys
import tempfile
import time

from rc010_w6_hosted_custody_intent import label_prefix

GUEST_MANIFEST = "sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d"
GUEST_CONFIG = "sha256:1027b00b5e347f838a953a6788820eaa24d51a61a13570020011bb85b86ae598"
GUEST_REFERENCE = "docker.io/library/python@" + GUEST_MANIFEST
PROFILE_SHA256 = "506b1b9afe56d57ad21fe03a86568f8c2d094c8848fc2cc179f5e8f05848ee39"
WHEELS = frozenset((
    "7075ef857ef86f327dbb72d1e2574dda78db5754b3a1fca6506acd7fe5d561a7",
    "e033c5a93b57c88e0a835880de39fc802909ff69f57aaff6000211c196ea5190",
))
PLATFORM = "linux/amd64"
POSTGRES_MANIFEST = "sha256:b95b87e93ceb7594715d5c71fb6e09f6fc878851ab537735d617325eb9ba8b1b"
POSTGRES_CONFIG = "sha256:74d436cb49d3398cf7b5d7b33635d43623d9e4da4b93c22db453f7d5d81181b1"
POSTGRES_REFERENCE = "docker.io/library/postgres@" + POSTGRES_MANIFEST

if sys.flags.optimize:
    raise RuntimeError("Rust qualification requires all proof assertions enabled")


def sha256(path: Path) -> str:
    assert path.is_absolute() and path.resolve() == path and path.is_file()
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def options() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "installed", "wheel", "profile", "docker", "psql", "git", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("candidate-head", "candidate-tree", "candidate-source-parent",
                 "wheel-sha256", "postgres-image-id", "ownership-token"):
        parser.add_argument("--" + name, required=True)
    return parser.parse_args()


def verify_arguments(args: argparse.Namespace) -> None:
    for path in (args.repo, args.installed, args.wheel, args.profile, args.docker, args.psql, args.git, args.receipt):
        assert path.is_absolute() and path == path.resolve()
    for value in (args.candidate_head, args.candidate_tree, args.candidate_source_parent):
        assert re.fullmatch("[0-9a-f]{40}", value)
    assert re.fullmatch("[0-9a-f]{64}", args.wheel_sha256)
    assert args.postgres_image_id == POSTGRES_CONFIG
    label_prefix(args.candidate_tree, args.ownership_token)
    assert args.installed.is_dir() and not args.installed.is_relative_to(args.repo)
    assert args.receipt.parent.is_dir() and not args.receipt.exists()
    assert not args.receipt.is_relative_to(args.repo)


@contextmanager
def owned_container(docker, create_args, *, label, image_id, inventory, environment=None):
    """Own a single create by an attempt nonce before consuming its response."""
    key, value = label.split("=", 1)

    def lookup():
        return set(docker("ps", "-aq", "--no-trunc", "--filter", f"label={label}").splitlines())

    def inspect_owned(container):
        if not re.fullmatch("[0-9a-f]{64}", container):
            raise RuntimeError("invalid owned container identity")
        row, = json.loads(docker("container", "inspect", container))
        if row["Id"] != container or row["Config"]["Labels"].get(key) != value or row["Image"] != image_id:
            raise RuntimeError("container ownership or image mismatch")
        return row

    before = inventory()
    if lookup():
        raise RuntimeError("container ownership label already in use")
    try:
        kwargs = {} if environment is None else {"environment": environment}
        container = docker("create", "--label", label, *create_args, **kwargs)
        if container in before["containers"] or lookup() != {container}:
            raise RuntimeError("create response does not match owned container")
        yield container, inspect_owned(container)
    finally:
        owned = lookup()
        if len(owned) > 1:
            raise RuntimeError("ambiguous container ownership after create")
        if owned:
            (container,) = owned
            if container in before["containers"]:
                raise RuntimeError("owned lookup returned a baseline container")
            inspect_owned(container)
            if docker("rm", "-fv", container) != container:
                raise RuntimeError("owned container removal unconfirmed")
        if lookup() or inventory() != before:
            raise RuntimeError("Docker inventory differs after owned cleanup")


def exercise(args: argparse.Namespace) -> dict[str, object]:
    verify_arguments(args)
    assert platform.system() == "Linux" and platform.machine() == "x86_64"
    installed, profile = args.installed, args.profile
    cli, python = installed / "runtime/bin/cloe", installed / "runtime/bin/python"
    psql = str(args.psql)
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    env["HOME"] = str(installed)
    env["PSYCOPG_IMPL"] = "python"
    password = secrets.token_hex(28)
    redactions = [password]

    def redact(value: str) -> str:
        for secret in redactions:
            value = value.replace(secret, "[redacted]")
        return value

    def run(*argv, accepted=(0,), environment=env, timeout=100):
        result = subprocess.run(argv, cwd=installed, env=environment, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=timeout)
        output, error = redact(result.stdout.strip()), redact(result.stderr.strip())
        if result.returncode not in accepted:
            raise RuntimeError(f"{Path(argv[0]).name} exited {result.returncode}: {error[-1400:]}")
        return output, error

    def docker(*argv, **kwargs):
        return run(str(args.docker), "--host", "unix:///var/run/docker.sock", *argv, **kwargs)[0]

    def git(revision: str) -> str:
        return run(str(args.git), "--no-replace-objects", "-C", str(args.repo), "rev-parse", revision)[0]

    assert git("HEAD") == args.candidate_head and git("HEAD^{tree}") == args.candidate_tree
    assert git("HEAD^2") == args.candidate_source_parent
    assert sha256(args.wheel) == args.wheel_sha256
    parser_wheels = tuple(profile.glob("*.whl"))
    assert len(parser_wheels) == len(WHEELS) and {sha256(path) for path in parser_wheels} == WHEELS
    preflight = """\
import hashlib
from importlib.metadata import version
from pathlib import Path
import sys
from zipfile import ZipFile
import common_lore_index
from common_lore_index.extractors.rust_pilot.prepared_profile import load_profile
from common_lore_index.extractors.rust_pilot.server_guest import rust_server_guest
import psycopg

root = Path(common_lore_index.__file__).resolve().parent.parent
assert root.is_relative_to(Path(sys.prefix).resolve())
assert sys.prefix != sys.base_prefix and version("common-lore-index") == "0.1.0"
assert psycopg.pq.__impl__ == "python"
assert load_profile(Path(sys.argv[1]), server_cpu="x86_64").profile_sha256 == sys.argv[2]
guest = rust_server_guest("linux/amd64")
assert (guest.manifest_digest, guest.config_digest) == (sys.argv[3], sys.argv[4])
with ZipFile(sys.argv[5]) as wheel:
    members = sorted(name for name in wheel.namelist() if name.startswith("common_lore_index/") and not name.endswith("/"))
    assert len(members) == len(set(members)) and members
    for name in members:
        path = (root / name).resolve()
        assert path.is_relative_to(root)
        assert hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(wheel.read(name)).digest()
"""
    run(str(python), "-I", "-c", preflight, str(profile), PROFILE_SHA256,
        GUEST_MANIFEST, GUEST_CONFIG, str(args.wheel))
    assert docker("info", "--format", "{{.Architecture}}") in {"amd64", "x86_64"}
    image, = json.loads(docker("image", "inspect", GUEST_REFERENCE))
    assert image["Os"] == "linux" and image["Architecture"] == "amd64"
    assert image["Id"] == GUEST_CONFIG
    assert docker("image", "inspect", POSTGRES_REFERENCE, "--format",
                  "{{.Id}} {{.Os}}/{{.Architecture}}") == f"{args.postgres_image_id} {PLATFORM}"

    def lifecycle(scratch: Path, host: str, port: str) -> None:
        connection = ["-h", host, "-p", port, "-U", "postgres", "-d", "cloe_fixture"]
        db_env = env | {"PGPASSWORD": password, "PGCONNECT_TIMEOUT": "2"}
        for _ in range(36):
            output, _ = run(psql, *connection, "-XAtqc", "SELECT current_setting('server_version_num')",
                            environment=db_env, accepted=(0, 2), timeout=6)
            if output:
                assert output == "160015"
                break
            time.sleep(.25)
        else:
            raise RuntimeError("disposable PostgreSQL never became ready")

        source = scratch / "source"
        source.mkdir()
        rust = source / "lib.rs"
        rust.write_text("pub fn original() {}\n")
        (source / "keep.py").write_text("VALUE = 1\n")
        home = scratch / "home"
        home.mkdir(mode=0o700)
        pw = home / "db.credential"
        pw.write_text(password)
        pw.chmod(0o600)
        (home / "repomap.local.cloe.toml").write_text(
            'schema_version = 1\n[storage]\nbackend = "postgresql"\n'
            '[service]\nmode = "local"\nmcp_transport = "stdio"\nlog_level = "info"\n'
            f'[postgres]\nhost = "{host}"\nport = {port}\ndatabase = "cloe_fixture"\nuser = "postgres"\npassword_file = {json.dumps(str(pw))}\n'
            '[server_memory]\nenabled = false\npath = "memory"\nmode = "read_only"\n'
            f'[[graphs]]\nid = "rust-fixture"\nname = "Rust fixture"\nroot_path = {json.dumps(str(source))}\n'
            'database = "cloe_fixture"\nenabled = true\nmcp_visible = false\nrefresh_policy = "manual"\n'
            'repository_name = "rust-fixture"\nprivacy = "public-dev"\nextractor_profile = "default"\n'
        )
        migrate = (
            "import sys; from common_lore_index.storage import apply_migrations,default_rdbms_root; "
            "apply_migrations(default_rdbms_root(),sys.argv[2:],psql_command=sys.argv[1])"
        )
        run(str(python), "-I", "-c", migrate, psql, *connection, environment=db_env)
        control_setup = (
            "import sys; from common_lore_index.coordinator._lifecycle_authority import LocalControlAuthority; "
            "authority = LocalControlAuthority(sys.argv[1]); "
            "assert authority.create_database(); authority.control_store().initialize_schema()"
        )
        run(str(python), "-I", "-c", control_setup, str(home))
        build = [str(cli), "ops", "refresh-rust-graph", "rust-fixture", "--cloe-home", str(home),
                 "--profile-dir", str(profile)]
        def sql(query):
            return run(psql, *connection, "-XAtqc", query, environment=db_env)[0]
        def locate(key, *args, accepted=(0,)):
            return json.loads(run(str(cli), "ops", "rust-locations", "rust-fixture", key,
                                  "--cloe-home", str(home), *args, accepted=accepted)[0])
        def function(name):
            return sql("SELECT canonical_key FROM canonical_nodes WHERE kind = 'rust.function' "
                       f"AND display_name = '{name}'")

        first = json.loads(run(*build)[0])
        original = function("original")
        observed = locate(original, "--run-id", str(first["run_id"]))
        assert observed["locations"] == [{"path": "lib.rs", "start_line": 1, "end_line": 1}]
        config_path = home / "repomap.local.cloe.toml"
        original_config = config_path.read_text()
        stripped = original_config.replace(f'password_file = {json.dumps(str(pw))}\n', "")
        config_path.write_text(stripped)
        fallback = env | {"PGPASSWORD": password}
        _, missing = run(*build, environment=fallback, accepted=(1,))
        assert "require an explicit configured PostgreSQL password" in missing
        loc = [str(cli), "ops", "rust-locations", "rust-fixture", original, "--cloe-home", str(home)]
        _, missing = run(*loc, environment=fallback, accepted=(1,))
        assert "require an explicit configured PostgreSQL password" in missing
        config_path.write_text(original_config)
        _, ambient = run(*build, environment=env | {"PGHOSTADDR":"192.0.2.1"}, accepted=(1,))
        assert "refuse ambient PostgreSQL" in ambient

        reader_secret = secrets.token_hex(24)
        redactions.append(reader_secret)
        role_secret = home / "reader.credential"
        role_secret.write_text(reader_secret)
        role_secret.chmod(0o600)
        create_reader = (
            "import os,sys,psycopg; from psycopg import sql; from pathlib import Path; "
            "secret=Path(sys.argv[3]).read_text(); "
            "c=psycopg.connect(host=sys.argv[1],port=sys.argv[2],dbname='cloe_fixture',user='postgres',password=os.environ['PGPASSWORD']); "
            "c.execute(sql.SQL('CREATE ROLE repomap_read_status LOGIN PASSWORD {}').format(sql.Literal(secret))); "
            "c.execute('GRANT SELECT ON ALL TABLES IN SCHEMA public TO repomap_read_status'); c.commit(); c.close()"
        )
        run(str(python), "-I", "-c", create_reader, host, port, str(role_secret), environment=db_env)
        config_path.write_text(original_config.replace('user = "postgres"', 'user = "repomap_read_status"').replace(json.dumps(str(pw)), json.dumps(str(role_secret))))
        assert locate(original) == observed
        config_path.write_text(original_config)
        rust.write_bytes(b"\xff")
        _, refusal = run(*build, accepted=(1,))
        assert "incomplete parser snapshot" in refusal
        assert locate(original) == observed
        rust.write_text("\npub fn replacement() {}\n")
        second = json.loads(run(*build)[0])
        assert second["run_id"] > first["run_id"]
        stale = locate(original, "--run-id", str(first["run_id"]), accepted=(1,))
        assert not stale["locations"] and stale["authority_status"] != "eligible"
        newer = function("replacement")
        assert locate(newer)["locations"] == [{"path": "lib.rs", "start_line": 2, "end_line": 2}]
        rust.unlink()
        third = json.loads(run(*build)[0])
        assert third["run_id"] > second["run_id"] and locate(newer)["locations"] == []
        assert sql("SELECT count(*) FROM runs") == "3"
        assert sql("SELECT root_path FROM repositories WHERE repository_identity='repo1:rust-fixture'") == "graph:rust-fixture"
        # Install synthetic portable history in this disposable fixture only.
        sql(
            "INSERT INTO public.runs(repository_id,status,finished_at,publication_job_id,publication_attempt,"
            "source_generation,config_generation,extractor_generation,canonicalizer_generation,execution_route,"
            "snapshot_manifest_id,snapshot_vector_json,extraction_receipt_id,publication_bundle_id,graph_candidate_id,"
            "resolver_identity,portable_canonicalizer_identity,semantic_contract_identity,quality_rule_identity,"
            "portable_protocol_version,worker_capability_identity,portable_stage_id,portable_execution_mode,"
            "portable_singleton_fencing_epoch,portable_graph_lease_fencing_epoch,family_receipts_json) "
            "SELECT id,'complete',now(),'generated-portable-fixture',1,'sg1:scope','cg1:scope','eg1:scope','kg1:scope',"
            "'portable-worker-v1','snapmanifest1:'||repeat('1',64),'[]','receipt1:'||repeat('2',64),"
            "'bundle1:'||repeat('3',64),'cand1:'||repeat('4',64),'resolver1:r','canon1:c','semantic1:s',"
            "'quality1:q','1.0','cap1:w','stage-portable','direct',0,0,'{}' "
            "FROM repositories WHERE repository_identity='repo1:rust-fixture'"
        )
        _, refused = run(*build, accepted=(1,))
        assert "retained portable publication history" in refused
        assert locate(newer, accepted=(1,))["authority_status"] == "portable_history_retained"
        assert sql("SELECT count(*) FROM runs") == "4"

    def inventory() -> dict[str, set[str]]:
        return {
            "containers": set(docker("ps", "-aq", "--no-trunc").splitlines()),
            "images": set(docker("image", "ls", "--no-trunc", "--format", "{{.ID}}").splitlines()),
            "volumes": set(docker("volume", "ls", "-q").splitlines()),
            "networks": set(docker("network", "ls", "--no-trunc", "--format", "{{.ID}}").splitlines()),
        }

    prefix = label_prefix(args.candidate_tree, args.ownership_token)
    guest_args = (
        "--pull", "never", "--platform", PLATFORM,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges=true", "--user", "65534:65534",
        "--entrypoint", "python3", GUEST_REFERENCE,
        "-I", "-B", "-c", "import platform; print(platform.python_version(), platform.machine())",
    )
    with owned_container(docker, guest_args, label=f"{prefix}-guest",
                         image_id=GUEST_CONFIG, inventory=inventory) as (guest, guest_row):
        assert guest_row["HostConfig"]["NetworkMode"] == "none"
        assert guest_row["HostConfig"]["ReadonlyRootfs"] and not guest_row["Mounts"]
        guest_python, guest_machine = docker("start", "--attach", guest, timeout=15).split()
        assert guest_python == "3.13.18" and guest_machine in {"x86_64", "amd64"}
    database_args = (
        "--pull", "never", "--platform", PLATFORM,
        "--publish", "127.0.0.1::5432", "--env", "POSTGRES_PASSWORD",
        "--env", "POSTGRES_HOST_AUTH_METHOD=scram-sha-256",
        "--env", "POSTGRES_INITDB_ARGS=--encoding=UTF8 --auth-host=scram-sha-256",
        "--env", "POSTGRES_DB=cloe_fixture", "--tmpfs",
        "/var/lib/postgresql/data:rw,nosuid,nodev,size=1g", args.postgres_image_id,
        "-c", "listen_addresses=*",
    )
    with owned_container(docker, database_args, label=f"{prefix}-postgres",
                         image_id=args.postgres_image_id, inventory=inventory,
                         environment=env | {"POSTGRES_PASSWORD": password}) as (database, row):
        assert row["HostConfig"]["PortBindings"] == {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": ""}]}
        docker("start", database)
        host, port = docker("port", database, "5432/tcp").split(":")
        assert host == "127.0.0.1" and port.isdigit() and 1024 < int(port) < 65536
        with tempfile.TemporaryDirectory(prefix="rust-amd64-", dir=installed) as work:
            lifecycle(Path(work), host, port)
    assert git("HEAD") == args.candidate_head and git("HEAD^{tree}") == args.candidate_tree
    assert sha256(args.wheel) == args.wheel_sha256
    return {
        "schema": "cloe-rust-server-installed-guest-qualification-v1",
        "status": "passed", "candidate_head": args.candidate_head, "candidate_tree": args.candidate_tree,
        "candidate_source_parent": args.candidate_source_parent, "platform": PLATFORM,
        "guest_manifest": GUEST_MANIFEST, "guest_config": GUEST_CONFIG, "guest_python": guest_python, "guest_machine": guest_machine,
        "profile_sha256": PROFILE_SHA256, "wheel_sha256": args.wheel_sha256, "postgres_version": "16.15",
        "postgres_image_id": args.postgres_image_id, "postgres_manifest": POSTGRES_MANIFEST, "owned_cleanup": True,
        "container_image_volume_network_residue": 0,
        "accepted_publications": 3, "observed_spans": [1, 2], "refusal_preserved_current": True,
        "stale_run_refused": True, "deleted_item_absent": True, "portable_history_refused": True,
        "missing_credentials_refused": True, "ambient_route_refused": True, "read_status_readback": True,
        "configured_home_maintenance": True, "graph_identity_persisted": True,
        "image_pulls": 0, "application_builds": 0, "wheel_transfers": 0,
    }


def write_receipt(path: Path, report: dict[str, object]) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(report, handle, sort_keys=True)
        handle.write("\n")


def main() -> None:
    args = options()
    verify_arguments(args)
    intent = {
        "schema": "cloe-rust-server-installed-guest-qualification-intent-v1",
        "candidate_head": args.candidate_head, "candidate_tree": args.candidate_tree,
        "candidate_source_parent": args.candidate_source_parent, "platform": PLATFORM,
        "guest_manifest": GUEST_MANIFEST, "guest_config": GUEST_CONFIG,
        "profile_sha256": PROFILE_SHA256, "wheel_sha256": args.wheel_sha256,
        "postgres_image_id": args.postgres_image_id, "postgres_manifest": POSTGRES_MANIFEST,
    }
    write_receipt(args.receipt.with_name(args.receipt.name + ".intent.json"), intent)
    write_receipt(args.receipt, exercise(args))


if __name__ == "__main__":
    main()
