"""Derive the disposable PostgreSQL process identity from its verified archive."""

from hashlib import sha256
import json
import tarfile


def _read(archive, item, limit):
    if not item.isfile() or not 0 < item.size <= limit:
        raise ValueError("invalid PostgreSQL archive metadata")
    with archive.extractfile(item) as source:
        return source.read(limit + 1)


def _passwd_uid(archive, names):
    for name in reversed(names):
        layer = archive.getmember(name)
        if not layer.isfile():
            raise ValueError("invalid PostgreSQL archive layer")
        with archive.extractfile(layer) as source, tarfile.open(fileobj=source, mode="r|*") as files:
            passwd = None
            obscured = False
            for item in files:
                path = item.name.removeprefix("./").removesuffix("/")
                if path in ("etc/.wh.passwd", ".wh.etc", "etc/.wh..wh..opq"):
                    obscured = True
                if path == "etc/passwd":
                    if passwd is not None:
                        raise ValueError("duplicate PostgreSQL image passwd file")
                    passwd = _read(files, item, 65536)
            if passwd is not None:
                [account] = [entry.split(":") for entry in passwd.decode("ascii").splitlines() if entry.startswith("postgres:")]
                if len(account) != 7 or not account[2].isdigit() or int(account[2]) <= 0:
                    raise ValueError("invalid PostgreSQL image account")
                return int(account[2])
            if obscured:
                raise ValueError("PostgreSQL image passwd file is masked")
    raise ValueError("PostgreSQL image account unavailable")


def archive_process_identity(stream, *, config_sha256, layers):
    """Read pinned image metadata without unpacking or executing its filesystem."""
    with tarfile.open(fileobj=stream, mode="r:") as archive:
        [manifest] = json.loads(_read(archive, archive.getmember("manifest.json"), 65536))
        raw = _read(archive, archive.getmember(manifest["Config"]), 1024 * 1024)
        if "sha256:" + sha256(raw).hexdigest() != config_sha256:
            raise ValueError("PostgreSQL image config mismatch")
        config = json.loads(raw)
        if ((config["os"], config["architecture"]) != ("linux", "arm64")
                or config["rootfs"]["diff_ids"] != list(layers) or len(manifest["Layers"]) != len(layers)):
            raise ValueError("PostgreSQL image platform or layer mismatch")
        internal = config["config"]
        environment = tuple(internal["Env"])
        keys = [entry.partition("=")[0] for entry in environment]
        if (internal.get("Healthcheck") or not environment or len(set(keys)) != len(keys)
                or not all("=" in entry and not any(character in entry for character in "\r\n\0") for entry in environment)):
            raise ValueError("unexpected PostgreSQL image environment")
        return _passwd_uid(archive, manifest["Layers"]), environment
