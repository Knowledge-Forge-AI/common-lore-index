"""Install the reviewed CLOE Server wheel inputs by name from a disposable file index."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import subprocess
from typing import Any, Mapping
from urllib.parse import quote, unquote, urlsplit

HARNESS = Path("/harness")
REFUSALS = {
    "missing-typing-dependency": ({"omit": "typing-extensions"}, "no matching distribution found for typing-extensions"),
    "corrupt-project-wheel": ({"corrupt": "common-lore-index"}, "do not match the hashes"),
    "corrupt-typing-wheel": ({"corrupt": "typing-extensions"}, "do not match the hashes"),
}


def load_records(harness: Path = HARNESS) -> dict[str, dict[str, Any]]:
    declaration = json.loads((harness / "index-inputs.json").read_bytes())
    records = {item["name"]: item for item in declaration["packages"]}
    assert len(records) == 2 and set(records) == {"common-lore-index", "typing-extensions"}
    return records


def install_from_index(python: Path, work: Path, env: Mapping[str, str]) -> dict[str, Any]:
    records = load_records()
    requirements = work / "server-index.lock"
    requirements.write_text("".join(
        f"{name}=={item['version']} --hash=sha256:{item['sha256']}\n" for name, item in sorted(records.items())
    ))
    install_env = {key: value for key, value in env.items() if key not in {"PIP_NO_INDEX", "PIP_FIND_LINKS"}}
    assert install_env["PIP_CONFIG_FILE"] == "/dev/null"

    def make_index(label: str, *, omit: str | None = None,
                   corrupt: str | None = None) -> tuple[Path, dict[str, Path]]:
        index = work / label
        artifacts: dict[str, Path] = {}
        for name, item in records.items():
            if name == omit:
                continue
            source = Path(item["path"])
            expected = item["sha256"]
            assert source.is_file() and sha256(source.read_bytes()).hexdigest() == expected
            package = index / name
            package.mkdir(parents=True)
            artifact = package / source.name
            copyfile(source, artifact)
            assert sha256(artifact.read_bytes()).hexdigest() == expected
            if name == corrupt:
                with artifact.open("r+b") as stream:
                    old = stream.read(1)
                    stream.seek(0)
                    stream.write(bytes([old[0] ^ 1]))
                assert sha256(artifact.read_bytes()).hexdigest() != expected
            package.joinpath("index.html").write_text(
                f'<a href="{quote(artifact.name)}#sha256={expected}">wheel</a>\n',
            )
            artifacts[name] = artifact.resolve(strict=True)
        return index, artifacts

    def resolve(index: Path, *args: str | Path) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [str(python), "-m", "pip", "install", "--no-input", "--no-cache-dir", "--only-binary", ":all:",
             "--index-url", index.as_uri(), "--require-hashes", "-r", str(requirements), *map(str, args)],
            cwd=work, env=install_env, capture_output=True, timeout=30, check=False,
        )

    negative_outcomes = {}
    for label, (options, keyword) in REFUSALS.items():
        index, _ = make_index(label, **options)
        response = resolve(index, "--dry-run", "--ignore-installed")
        message = (response.stdout + response.stderr).decode("utf-8", errors="replace").lower()
        assert response.returncode != 0 and keyword in message, label
        negative_outcomes[label] = True

    index, expected_artifacts = make_index("server-simple-index")
    report_path = work / "server-index-install.json"
    result = resolve(index, "--report", report_path)
    assert result.returncode == 0 and report_path.is_file(), "verified Server index installation failed"
    report_bytes = report_path.read_bytes()
    observed: dict[str, dict[str, str]] = {}
    for selection in json.loads(report_bytes)["install"]:
        metadata, download = selection["metadata"], selection["download_info"]
        name = metadata["name"].lower().replace("_", "-")
        assert name in records and name not in observed
        url = urlsplit(download["url"])
        assert url.scheme == "file" and url.netloc in {"", "localhost"} and not url.query
        assert Path(unquote(url.path)).resolve(strict=True) == expected_artifacts[name]
        digest = download["archive_info"]["hashes"]["sha256"]
        assert digest == records[name]["sha256"] and metadata["version"] == records[name]["version"]
        observed[name] = {"version": metadata["version"], "sha256": digest}
    assert set(records) == set(observed)
    event = {
        "event": "cloe-w8-installed-server-file-index",
        "resolved_by_distribution_name": True, "observed": observed,
        "report_sha256": sha256(report_bytes).hexdigest(), "refusals": negative_outcomes,
    }
    print(json.dumps(event, sort_keys=True), flush=True)
    return event
