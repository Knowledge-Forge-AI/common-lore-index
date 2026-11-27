"""Select the exact Docker Official Image admitted for the Rust Server guest."""

from dataclasses import dataclass

QUALIFICATION_PYTHON_VERSION = "3.13.12"
SERVER_GUEST_PYTHON_VERSION = "3.13.18"
PILOT_PYTHON_VERSIONS = frozenset({QUALIFICATION_PYTHON_VERSION, SERVER_GUEST_PYTHON_VERSION})
SERVER_GUEST_REPOSITORY = "docker.io/library/python"


@dataclass(frozen=True, slots=True)
class RustServerGuest:
    platform: str
    manifest_digest: str
    config_digest: str

    @property
    def image_reference(self) -> str:
        return f"{SERVER_GUEST_REPOSITORY}@{self.manifest_digest}"


_SERVER_GUESTS = {
    "linux/amd64": RustServerGuest(
        "linux/amd64",
        "sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d",
        "sha256:1027b00b5e347f838a953a6788820eaa24d51a61a13570020011bb85b86ae598",
    ),
    "linux/arm64": RustServerGuest(
        "linux/arm64",
        "sha256:23b1477718ab33f0a4ce93553ba085a09ac7ea65171c7f4af028a9aca223ab5d",
        "sha256:4be5d4ca113d1a039585fa443f597720537df7936dbd24c078a17aae840bbb1d",
    ),
}


def rust_server_guest(platform: str) -> RustServerGuest:
    try:
        return _SERVER_GUESTS[platform]
    except KeyError:
        raise ValueError("unsupported Rust Server guest platform") from None
