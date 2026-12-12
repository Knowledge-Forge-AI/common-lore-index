import importlib.util
import json
import os
import shutil
import sys
import tomllib
import zipfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from common_lore_index.coordinator._control_schema import discover_control_migrations
from common_lore_index.storage import discover_migrations


REPO_ROOT = Path(__file__).resolve().parents[6]


def _verify_wheel_contents(
    wheel: Path,
    expected_version: str,
    tmp_path: Path,
    cap: Any,
    family_suffix: str,
) -> None:
    from runner_coverage_execution import prepare_child_coverage_environment
    from runner_coverage_observer import launch_observed_process

    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        metadata = archive.read(f"common_lore_index-{expected_version}.dist-info/METADATA").decode("utf-8")
    header = metadata.split("\n\n", 1)[0].splitlines()

    requirements = [line for line in header if line.startswith("Requires-Dist: ")]
    unconditional = [line for line in requirements if "; extra ==" not in line]

    assert unconditional == ["Requires-Dist: typing-extensions==4.16.0"]
    assert [line for line in requirements if "psycopg" in line] == [
        'Requires-Dist: psycopg[c]==3.3.6; extra == "postgres"'
    ]
    assert "Provides-Extra: postgres" in header

    graph_resources = tuple(
        path.relative_to(REPO_ROOT / "src/main/resources").as_posix()
        for path in sorted((REPO_ROOT / "src/main/resources/rdbms").rglob("*"))
        if path.is_file()
    )
    control_resources = tuple(
        path.relative_to(REPO_ROOT / "src/main/resources").as_posix()
        for path in sorted(
            (REPO_ROOT / "src/main/resources/coordinator-rdbms").rglob("*")
        )
        if path.is_file()
    )
    installed_data = {
        name.split(".data/data/share/common-lore-index/", 1)[1]
        for name in names
        if ".data/data/share/common-lore-index/" in name
    }

    assert installed_data == {*graph_resources, *control_resources}
    october = {path for path in control_resources if path.startswith("coordinator-rdbms/2026/10/")}
    assert october, "October coordinator migration catalog must be nonempty"
    assert october <= installed_data

    install_root = tmp_path / f"installed_{family_suffix}"
    pip_install_env = prepare_child_coverage_environment(
        os.environ, family="arch7f_pip", capability=cap
    )
    pip_install = launch_observed_process(
        (
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--target",
            str(install_root),
            str(wheel),
        ),
        family="arch7f_pip",
        env=pip_install_env,
        capability=cap,
    )
    assert pip_install.returncode == 0, pip_install.stderr[-2_000:]
    probe_env = prepare_child_coverage_environment(
        os.environ,
        family="arch7f_probe",
        extra_env={"PYTHONPATH": str(install_root)},
        capability=cap,
    )
    probe = launch_observed_process(
        (
            sys.executable,
            "-c",
            "import json,sys,sysconfig; "
            "from pathlib import Path; "
            "data_root=Path(sys.argv[1]); "
            "original_get_path=sysconfig.get_path; "
            "sysconfig.get_path=lambda name,*args,**kwargs: "
            "str(data_root) if name == 'data' else "
            "original_get_path(name,*args,**kwargs); "
            "from common_lore_index.storage import discover_migrations; "
            "from common_lore_index.coordinator._control_schema import "
            "discover_control_migrations; "
            "encode=lambda items: [(item.relative_path,item.changeset_id,"
            "item.checksum) for item in items]; "
            "print(json.dumps({'graph':encode(discover_migrations()),"
            "'control':encode(discover_control_migrations())},sort_keys=True))",
            str(install_root),
        ),
        family="arch7f_probe",
        env=probe_env,
        capability=cap,
    )
    assert probe.returncode == 0, probe.stderr[-2_000:]
    installed = json.loads(probe.stdout)
    source_graph = [
        [item.relative_path, item.changeset_id, item.checksum]
        for item in discover_migrations(REPO_ROOT / "src/main/resources/rdbms")
    ]
    source_control = [
        [item.relative_path, item.changeset_id, item.checksum]
        for item in discover_control_migrations(
            REPO_ROOT / "src/main/resources/coordinator-rdbms"
        )
    ]

    assert installed == {"control": source_control, "graph": source_graph}


def test_wheel_contains_complete_graph_and_control_migration_catalogs(
    tmp_path: Path,
) -> None:
    if importlib.util.find_spec("setuptools") is None:
        pytest.skip("setuptools build backend is unavailable")
    from runner_coverage_bootstrap import resolve_bootstrap_capability
    from runner_coverage_execution import prepare_child_coverage_environment
    from runner_coverage_observer import launch_observed_process

    cap = resolve_bootstrap_capability(env=os.environ)
    wheel_directory = tmp_path / "wheel_private"
    wheel_directory.mkdir()
    pip_env = prepare_child_coverage_environment(os.environ, family="arch7f_pip", capability=cap)
    wheel_build = launch_observed_process(
        (
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(wheel_directory),
            str(REPO_ROOT),
        ),
        family="arch7f_pip",
        env=pip_env,
        capability=cap,
    )
    assert wheel_build.returncode == 0, wheel_build.stderr[-2_000:]
    wheel = next(wheel_directory.glob("common_lore_index-*.whl"))
    version = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]["version"]
    _verify_wheel_contents(wheel, version, tmp_path, cap, "private")


def test_projected_public_wheel_contains_complete_graph_and_control_migration_catalogs(
    tmp_path: Path,
) -> None:
    if importlib.util.find_spec("setuptools") is None:
        pytest.skip("setuptools build backend is unavailable")
    from ci.public_export_policy import DEFAULT_TARGET_VERSION, check_version_consistency
    from runner_coverage_bootstrap import resolve_bootstrap_capability
    from runner_coverage_execution import prepare_child_coverage_environment
    from runner_coverage_observer import launch_observed_process

    projected_src = tmp_path / "projected_source"
    projected_src.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        shutil.copyfile(REPO_ROOT / name, projected_src / name)
    shutil.copytree(REPO_ROOT / "src/main", projected_src / "src/main")
    assert check_version_consistency(projected_src) == []

    cap = resolve_bootstrap_capability(env=os.environ)
    wheel_directory = tmp_path / "wheel_public"
    wheel_directory.mkdir()
    pip_env = prepare_child_coverage_environment(os.environ, family="arch7f_pip", capability=cap)
    wheel_build = launch_observed_process(
        (sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
         "--no-build-isolation", "--wheel-dir", str(wheel_directory), str(projected_src)),
        family="arch7f_pip",
        env=pip_env,
        capability=cap,
    )
    assert wheel_build.returncode == 0, wheel_build.stderr[-2_000:]
    wheel, = wheel_directory.glob(f"common_lore_index-{DEFAULT_TARGET_VERSION}-*.whl")
    _verify_wheel_contents(wheel, DEFAULT_TARGET_VERSION, tmp_path, cap, "public")


def test_source_distribution_rebuilds_an_equivalent_installed_wheel(
    tmp_path_factory: pytest.TempPathFactory, tmp_path: Path,
) -> None:
    from hashlib import sha256

    from installed_experience_pins import CANDIDATE_VERSION
    from common_lore_index_test_support.installed_candidate import (
        DIST_INFO, candidate_sdist_wheel, candidate_wheel, expected_inventory, wheel_inventory,
    )
    from common_lore_index_test_support.installed_environment import run_child
    from common_lore_index_test_support.installed_experience_driver import pure_environment
    from common_lore_index_test_support.installed_origin import closure, observe_origin

    direct = candidate_wheel(tmp_path_factory)
    archive, rebuilt = candidate_sdist_wheel(direct, tmp_path / "source archive proof")
    expected = expected_inventory()
    record = f"{DIST_INFO}/RECORD"

    def members(wheel: Path) -> dict[str, str]:
        facts = wheel_inventory(wheel)
        assert facts.record_valid and not (facts.pth_members or facts.forbidden_members)
        assert expected <= facts.names <= expected | {f"{DIST_INFO}/top_level.txt"}
        with zipfile.ZipFile(wheel) as reader:
            names = reader.namelist()
            assert len(names) == len(facts.names)
            return {name: sha256(reader.read(name)).hexdigest() for name in names if name != record}

    rebuilt_members = members(rebuilt)
    assert rebuilt_members == members(direct.wheel)
    env = pure_environment(tmp_path / "rebuilt Local environment", replace(direct, wheel=rebuilt))
    normal = observe_origin(env, REPO_ROOT, isolated=False)
    isolated = observe_origin(env, REPO_ROOT, isolated=True)
    assert closure("pure-local", normal, isolated)
    cli = run_child(env, (str(env.wrapper("cloe")), "--version"))
    assert cli.exit == 0 and cli.stdout == f"cloe {CANDIDATE_VERSION}\n"
    print(json.dumps({"event": "cloe-source-distribution-roundtrip", "input_count": direct.input_count,
                      "input_sha256": direct.input_sha256, "wheel_members": len(rebuilt_members),
                      "sdist_sha256": sha256(archive.read_bytes()).hexdigest(),
                      "direct_wheel_sha256": direct.sha256,
                      "rebuilt_wheel_sha256": sha256(rebuilt.read_bytes()).hexdigest(),
                      "wheel_payload_equivalent": True, "fresh_local_install": True}, sort_keys=True))


def test_temporary_index_resolves_exact_candidate_and_refuses_bad_artifacts(
    tmp_path_factory: pytest.TempPathFactory,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from hashlib import sha256
    from html import escape
    from urllib.parse import quote, unquote, urlparse

    from common_lore_index.server._mcp_dispatch import MCP_PROTOCOL_VERSION
    from installed_experience_pins import CANDIDATE_DISTRIBUTION, CANDIDATE_VERSION, CODE_KIND, GRAPH_ID
    from common_lore_index_test_support.installed_candidate import (
        DIST_INFO, candidate_wheel, wheel_inventory,
    )
    from common_lore_index_test_support.installed_environment import (
        InstalledEnvironment, create_environment, pip_check, run_child,
    )
    from common_lore_index_test_support.installed_origin import closure, observe_origin
    from common_lore_index_test_support.installed_projection import project_sdk_distribution, requirement_from_wheel

    from common_lore_index_test_support.installed_experience_driver import publish_tiny
    from common_lore_index_test_support.installed_experience_fixture import (
        current_config_name, expectations, tiny_home, write_tiny_material,
    )
    from common_lore_index_test_support.installed_mcp_session import useful_question

    candidate = candidate_wheel(tmp_path_factory)
    assert wheel_inventory(candidate.wheel).record_valid
    with zipfile.ZipFile(candidate.wheel) as archive:
        metadata = archive.read(f"{DIST_INFO}/METADATA").decode()
    python_requirement, = (
        line.removeprefix("Requires-Python: ") for line in metadata.splitlines()
        if line.startswith("Requires-Python: ")
    )

    def make_index(name: str, *, corrupt: bool = False) -> tuple[Path, Path]:
        index = tmp_path / name
        project = index / CANDIDATE_DISTRIBUTION
        project.mkdir(parents=True)
        artifact = project / candidate.wheel.name
        body = candidate.wheel.read_bytes()
        artifact.write_bytes(body + b"altered" if corrupt else body)
        link = f"{quote(artifact.name)}#sha256={candidate.sha256}"
        (project / "index.html").write_text(
            f'<a href="{link}" data-requires-python="{escape(python_requirement)}">wheel</a>\n',
            encoding="utf-8",
        )
        return index, artifact

    def pip_args(env: InstalledEnvironment) -> tuple[str, ...]:
        return (sys.executable, "-m", "pip", "--disable-pip-version-check",
                "--no-input", "--python", str(env.python))

    offline_index = {
        "PIP_CONFIG_FILE": os.devnull, "PIP_NO_INDEX": "0", "PIP_FIND_LINKS": "",
        "PIP_EXTRA_INDEX_URL": "", "PIP_TRUSTED_HOST": "",
    }
    requirement = f"{CANDIDATE_DISTRIBUTION}=={CANDIDATE_VERSION}"
    lock = tmp_path / "candidate.txt"
    lock.write_text(f"{requirement} --hash=sha256:{candidate.sha256}\n", encoding="utf-8")
    local = create_environment(tmp_path / "temporary index Local", "pure-local")
    index, artifact = make_index("verified")
    report = tmp_path / "install-report.json"
    result = run_child(local, (*pip_args(local), "install", "--index-url", index.as_uri(),
        "--no-deps", "--no-cache-dir", "--require-hashes", "--report", str(report), "-r", str(lock)),
        extra=offline_index, family="arch7f_pip")
    assert result.exit == 0
    installed, = json.loads(report.read_text())["install"]
    assert installed["metadata"]["name"] == CANDIDATE_DISTRIBUTION
    assert installed["metadata"]["version"] == CANDIDATE_VERSION
    url = urlparse(installed["download_info"]["url"])
    assert url.scheme == "file" and Path(unquote(url.path)) == artifact
    assert installed["download_info"]["archive_info"]["hashes"]["sha256"] == candidate.sha256
    assert sha256(artifact.read_bytes()).hexdigest() == candidate.sha256

    dependency, version = requirement_from_wheel(candidate.wheel, DIST_INFO)
    project_sdk_distribution(dependency, version, local.purelib)
    assert pip_check(local).exit == 0
    assert closure("pure-local", observe_origin(local, REPO_ROOT, isolated=False),
                   observe_origin(local, REPO_ROOT, isolated=True))
    cli = run_child(local, (str(local.wrapper("cloe")), "--version"))
    assert cli.exit == 0 and cli.stdout == f"cloe {CANDIDATE_VERSION}\n"

    material = write_tiny_material(tmp_path / "source material")
    home = tiny_home(tmp_path / "index-installed home", material, config_name=current_config_name())
    assert publish_tiny(local, home, tmp_path / "index-refresh guard.log", GRAPH_ID) == 1
    material.rename(tmp_path / "hidden source material")
    assert not material.exists()
    database = home / "state" / "sqlite-local" / "graphs" / f"{GRAPH_ID}.sqlite3"
    publication = sha256(database.read_bytes()).hexdigest()
    expected = expectations()
    answer = useful_question(
        local, (str(local.wrapper("cloe")), "mcp", "serve", "--cloe-home", str(home)),
        graph_id=GRAPH_ID, code_query=expected.code_query, code_kind=CODE_KIND,
        docs_query=expected.docs_query, protocol=MCP_PROTOCOL_VERSION,
    )
    assert answer.complete and answer.protocol_version == MCP_PROTOCOL_VERSION
    assert answer.facts["code_path"][0] == expected.code_path
    assert answer.facts["code_line"][0] == expected.code_line
    assert answer.facts["docs_path"][0] == expected.docs_path
    assert sha256(database.read_bytes()).hexdigest() == publication

    other = create_environment(tmp_path / "temporary index negatives", "pure-local")
    bad, _ = make_index("wrong-bytes", corrupt=True)
    failure = run_child(other, (*pip_args(other), "install", "--index-url", bad.as_uri(),
        "--no-deps", "--no-cache-dir", "--require-hashes", "-r", str(lock)),
        extra=offline_index, family="arch7f_pip")
    assert failure.exit != 0 and "DO NOT MATCH THE HASHES" in failure.stderr
    incompatible = run_child(other, (*pip_args(other), "download", "--index-url", index.as_uri(),
        "--no-deps", "--no-cache-dir", "--only-binary", ":all:", "--python-version", "3.11",
        "--dest", str(tmp_path / "incompatible"), requirement), extra=offline_index, family="arch7f_pip")
    assert incompatible.exit != 0 and "Requires-Python" in incompatible.stderr
    assert not other.wrapper("cloe").exists()
    with capsys.disabled():
        print(json.dumps({
            "event": "cloe-temporary-file-index-rehearsal",
            "version": CANDIDATE_VERSION,
            "wheel_sha256": candidate.sha256,
            "input_sha256": candidate.input_sha256,
            "wrong_bytes_refused": True,
            "unsupported_python_refused": True,
            "dependency_provisioning": "verified-sdk-projection",
            "source_blind_mcp_readback": True,
        }, sort_keys=True))
