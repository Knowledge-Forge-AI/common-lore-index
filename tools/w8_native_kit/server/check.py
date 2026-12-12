"""Attest the installed dynamic C Psycopg route, migrations and cancellation on PostgreSQL 16."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

import psycopg

from common_lore_index.storage import apply_migrations, default_rdbms_root

SERVER_VERSION_NUM = 160015


def main(host: str, port: str) -> dict[str, object]:
    assert sys.flags.isolated
    assert importlib.util.find_spec("psycopg_binary") is None
    assert Path(psycopg.__file__).is_relative_to(sys.prefix)
    assert psycopg.pq.__impl__ == "c"
    assert psycopg.pq.version() == psycopg.pq.__build_version__ >= 170000
    spec = importlib.util.find_spec("psycopg_c.pq")
    assert spec is not None and spec.origin is not None
    extension = Path(spec.origin)
    assert extension.is_relative_to(sys.prefix)
    needed = subprocess.check_output(["readelf", "-d", str(extension)], text=True)
    assert "Shared library: [libpq.so.5]" in needed
    maps = Path("/proc/self/maps").read_text()
    loaded = {row.split()[-1] for row in maps.splitlines() if "/libpq.so.5." in row}
    link, = loaded
    libdir = Path(subprocess.check_output(["pg_config", "--libdir"], text=True).strip())
    assert Path(link).resolve() == (libdir / "libpq.so.5").resolve()
    assert Path(default_rdbms_root()).is_relative_to(sys.prefix)
    args = ["-h", host, "-p", port, "-U", "postgres", "-d", "cloe_fixture"]
    migrations = apply_migrations(None, args)
    assert migrations and apply_migrations(None, args) == migrations
    elapsed = -1.0
    with psycopg.connect(host=host, port=int(port), user="postgres", dbname="cloe_fixture", autocommit=True,
                         application_name="cloe_disposable_cancel") as target:
        server_version, = target.execute("SHOW server_version_num").fetchone() or ("0",)
        assert int(server_version) == SERVER_VERSION_NUM
        with psycopg.connect(host=host, port=int(port), user="postgres", dbname="cloe_fixture",
                             autocommit=True) as observer:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(target.execute, "SELECT pg_sleep(15)")
                deadline = time.monotonic() + 5
                while True:
                    active, = observer.execute(
                        "SELECT count(*) FROM pg_stat_activity WHERE pid = %s AND state = 'active'",
                        (target.info.backend_pid,),
                    ).fetchone() or (0,)
                    if active == 1:
                        break
                    if time.monotonic() > deadline:
                        raise RuntimeError("expected test query did not start")
                    time.sleep(0.025)
                start = time.monotonic()
                target.cancel_safe(timeout=4)
                try:
                    pending.result(timeout=5)
                except psycopg.errors.QueryCanceled:
                    elapsed = time.monotonic() - start
                else:
                    raise AssertionError("target test query completed instead of canceling")
                assert target.execute("SELECT 42").fetchone() == (42,)
    return {
        "event": "cloe-w8-installed-server-readback",
        "psycopg_version": psycopg.__version__,
        "implementation": psycopg.pq.__impl__,
        "libpq_link": Path(link).name,
        "libpq_build": psycopg.pq.__build_version__,
        "libpq_runtime": psycopg.pq.version(),
        "graph_migrations": len(migrations),
        "server_version_num": int(server_version),
        "cancel_seconds": round(elapsed, 4),
        "connection_reused": True,
    }


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:3]), sort_keys=True))
