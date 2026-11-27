"""Portable mixed-language worker on the pinned native Python supplier; no application build."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tarfile
import textwrap

import typing_extensions

from common_lore_index.runtime import python_payload, release
from common_lore_index_test_support import d12_core_image as d12
from common_lore_index_test_support.portable_worker_scenarios import package_worker_code
from common_lore_index_test_support.resource_docker_current import CurrentRunDockerContainers
from common_lore_index_test_support.resource_run import active_resource_run

PROGRAM = textwrap.dedent(r'''
    import json, os, pathlib, re, shutil, sys
    sys.path[:0] = ['/probe/code/src/main/python', '/probe/support']
    from common_lore_index.artifacts.bundle import PublicationBundle
    from common_lore_index.artifacts.references import ArtifactReference
    from common_lore_index.artifacts.store import FileSystemArtifactStore
    from common_lore_index.coordinator._portable_capability import create_portable_capability
    from common_lore_index.coordinator._portable_worker_launch import run_portable_worker
    from common_lore_index_test_support.portable_worker_scenarios import create_test_sealed_capability, coordinator_test_limits
    from common_lore_index.extractors.languages import go_helper

    executable = pathlib.Path(go_helper.__file__).resolve().parents[2] / '_bin' / go_helper.platform_tag() / go_helper.HELPER_NAME
    work = pathlib.Path('/probe/work'); work.mkdir(mode=0o700)
    configured_helper = work / go_helper.HELPER_NAME
    instrumented_name = str(configured_helper) + '.cover'
    shutil.copy2(executable, instrumented_name)

    def probe(name, override, *, success):
        if override is None:
            os.environ.pop(go_helper.HELPER_ENV, None)
        else:
            os.environ[go_helper.HELPER_ENV] = override
        root = work / name
        root.mkdir(mode=0o700)
        workspace = root / 'workspace'; workspace.mkdir(mode=0o700)
        store = FileSystemArtifactStore(root / 'store')
        seed = root / 'sup_seed_src_job-probe'; seed.mkdir()
        (seed / 'main.py').write_text('VALUE = 1\n')
        (seed / 'helper.go').write_text('package main\nfunc Greet() string { return "hello" }\n')
        capability = create_test_sealed_capability(root, store, workspace, job_id='job-probe')
        result = run_portable_worker(create_portable_capability(root, capability),
                                     {'job_id': capability.job_id, 'attempt': 1}, coordinator_test_limits())
        terminal = result.terminal
        record = {'scenario': name, 'status': terminal.get('status'),
                  'category': terminal.get('error_category'), 'cleaned': result.process_group_cleaned,
                  'cause': re.findall(r'refresh-failure:[A-Za-z0-9_:-]+', result.stderr)}
        assert record['cleaned'] and not list(workspace.iterdir()), record
        portable = terminal.get('portable_snapshot') or {}
        if success:
            assert record['status'] == 'succeeded' and not record['cause'], record
            assert 'AUDIT_DENIED:subprocess.Popen:' not in result.stderr, record
            bundle = PublicationBundle.from_bytes(store.read(ArtifactReference.from_mapping(portable['bundle'])))
            assert any(row.get('kind') == 'go.source_function' and row.get('display_name') == 'Greet'
                       for rows in bundle.families.values() for row in rows), record
        else:
            assert record['status'] == 'failed' and not portable.get('bundle'), record
            reason = 'helper_launch_denied' if name == 'wrong-basename' else 'helper_unavailable'
            assert record['cause'] == ['refresh-failure:portable-worker:' + reason], record
        return record

    assert os.access(executable, os.X_OK)
    records = [probe('packaged', None, success=True),
               probe('runner-override-with-packaged-helper', instrumented_name, success=True)]
    executable.rename(configured_helper)
    assert not executable.exists() and os.access(configured_helper, os.X_OK)
    non_executable = work / 'disabled-bin' / go_helper.HELPER_NAME
    non_executable.parent.mkdir()
    non_executable.write_bytes(b'not executable')
    records.extend([probe('configured', str(configured_helper), success=True),
                    probe('absent', None, success=False),
                    probe('empty', '', success=False),
                    probe('relative', go_helper.HELPER_NAME, success=False),
                    probe('missing', str(work / 'missing' / go_helper.HELPER_NAME), success=False),
                    probe('non-executable', str(non_executable), success=False),
                    probe('wrong-basename', '/bin/true', success=False)])
    print(json.dumps({'python': sys.version.split()[0], 'scenarios': records}), flush=True)
''')

# Test-only observation preserves every real refusal; it grants no additional authority.
TRACE = textwrap.dedent('''
    import os, sys
    from common_lore_index.coordinator import _portable_authority as authority
    original = authority._validate_audit_event
    def observed(event, args, *rest):
        try:
            return original(event, args, *rest)
        except PermissionError:
            os.write(2, ('AUDIT_DENIED:' + event + ':' + sys._getframe(2).f_code.co_name + '\\n').encode())
            raise
    authority._validate_audit_event = observed
''')


def _archive(code: Path) -> bytes:
    support = Path(__file__).resolve().parents[6] / 'src/test/support/python/common_lore_index_test_support'
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        archive.add(code, arcname='probe/code', filter=lambda item: None if '__pycache__' in item.name else item)
        archive.add(support, arcname='probe/support/common_lore_index_test_support',
                    filter=lambda item: None if '__pycache__' in item.name else item)
        archive.add(typing_extensions.__file__, arcname='probe/code/src/main/python/typing_extensions.py')
        raw = TRACE.encode(); member = tarfile.TarInfo('probe/code/src/main/python/sitecustomize.py')
        member.size = len(raw); member.mode = 0o644; archive.addfile(member, io.BytesIO(raw))
    assert buffer.tell() < 20_000_000
    return buffer.getvalue()


def test_packaged_mixed_worker_on_native_python_supplier(tmp_path, capsys) -> None:
    run = active_resource_run(); assert run is not None
    client = d12.locate_run_boundary().client
    machine = str(client.info().get('Architecture') or '').lower()
    assert machine in ('arm64', 'aarch64', 'amd64', 'x86_64')
    platform = 'linux/arm64' if machine in ('arm64', 'aarch64') else 'linux/amd64'
    base = d12.verify_bases(client, platform, (release.PYTHON_RELEASE_IMAGE,))[release.PYTHON_RELEASE_IMAGE]
    expected = (python_payload.PYTHON_31216_ARM64_CONFIG if platform == 'linux/arm64'
                else python_payload.PYTHON_31216_AMD64_CONFIG)
    assert base['id'] == expected
    code = tmp_path / 'code'
    package_worker_code(code)
    owner = CurrentRunDockerContainers(run, client)
    identity = owner.create(str(base['id']), ['-I', '-B', '-c', PROGRAM],
                            role='packaged-native-worker', entrypoint=['python3'], network_mode='none')
    try:
        container = client.containers.get(identity)
        assert container.put_archive('/', _archive(code))
        container.start()
        result = container.wait(timeout=60)
        output = container.logs(stdout=True, stderr=False).decode()
        error = container.logs(stdout=False, stderr=True).decode()[-4000:]
        with capsys.disabled():
            print('NATIVE_PACKAGED_WORKER_JSON:' + output.strip(), flush=True)
        assert result['StatusCode'] == 0, (output, error)
        assert json.loads(output)['python'] == release.PYTHON_RELEASE_VERSION
    finally:
        owner.cleanup(identity)
    owner.verify_baseline()
