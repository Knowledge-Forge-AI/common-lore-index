"""Entry point of the W8 Server kit inside the owned network-namespace SDK container.

Invocation: ``/usr/local/bin/python3.12 /harness/w8_native_kit/server/run.py <machine>``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv

PYTHON_FLOOR = "3.12.16"
MACHINES = frozenset({"aarch64", "x86_64"})
CHILD = """
import os
import sys
from pathlib import Path
import common_lore_index
assert Path(common_lore_index.__file__).is_relative_to(sys.prefix)
sys.path.extend(["/harness", "/workspace/tools", "/workspace/src/test/support/python"])
from w8_native_kit.server.workflow import run_workflow
password = os.environ.pop("CLOE_PROBE_PASSWORD")
run_workflow(Path(sys.prefix), Path(sys.argv[1]), dict(os.environ), password)
"""


def main(machine: str) -> None:
    assert platform.machine() == machine and machine in MACHINES
    assert platform.python_version() == PYTHON_FLOOR
    assert not Path("/var/run/docker.sock").exists()
    sys.path.insert(0, "/harness")
    from w8_native_kit.server.server_index import install_from_index, load_records

    version = load_records()["common-lore-index"]["version"]
    with TemporaryDirectory(prefix="cloe-pg16-", dir="/tmp") as temp:
        work = Path(temp)
        installed = work / "installed"
        env = {"PATH": os.environ["PATH"], "HOME": str(work), "LANG": "C.UTF-8",
               "PIP_NO_INDEX": "1", "PIP_NO_CACHE_DIR": "1", "PIP_FIND_LINKS": "/artifacts",
               "PIP_CONFIG_FILE": "/dev/null", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
               "CLOE_GO_HELPER": "/helpers/" + machine + "/cloe-go-extract"}
        venv.create(installed, symlinks=True, with_pip=True, system_site_packages=False)
        python = installed / "bin/python"
        observed = subprocess.check_output(
            [str(python), "-I", "-c", "import platform; print(platform.python_version())"],
            cwd=work, env=env, timeout=5).strip()
        assert observed == PYTHON_FLOOR.encode()
        print(json.dumps({"event": "cloe-w8-python-floor", "interpreter": "CPython", "version": PYTHON_FLOOR,
                          "machine": platform.machine()}), flush=True)

        def run(*args: str | Path) -> str:
            return subprocess.check_output([str(item) for item in args], cwd=work, env=env, text=True, timeout=300)

        install_from_index(python, work, env)
        print(run(sys.executable, "/workspace/tools/ci/psycopg_bootstrap.py", "--python", python), end="", flush=True)
        run(python, "-m", "pip", "check")
        assert run(installed / "bin/cloe", "--version").strip() == f"cloe {version}"
        secret = os.environ.pop("CLOE_PROBE_PASSWORD")
        env["PGPASSWORD"] = secret
        print(run(python, "-I", "/harness/w8_native_kit/server/check.py", "127.0.0.1", "5439"), end="", flush=True)
        del env["PGPASSWORD"]
        env["CLOE_PROBE_PASSWORD"] = secret
        print(run(python, "-I", "-c", CHILD, work), end="", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
