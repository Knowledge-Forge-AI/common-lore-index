"""Golden digests and render helpers of the rank entry render tests.

Moved unchanged out of ``w5_rank_entry_render.unit.test.py`` by CLOE-RC010-RELEASE-HYGIENE1 (400-line file-length
profile); that module's docstring records where each digest comes from.
"""


import json
from hashlib import sha256
from pathlib import Path

import w5_rank_entry_render as render
from retrieval_supplement_primitives import canonical_bytes

REPO = Path(render.__file__).resolve().parents[1]
TEMPLATE_SHA256 = "55823c6727a13fa65838c517586a3002726548df680b817a2e76caff406d9ecd"
BOOTSTRAP_SHA256 = "83e5bb56ed9e29ee53c0e4ca1b529b126b2306cf46404ac3aaa6b07eee91e903"
AUXILIARY_SHA256 = "e880c6afce85851f618bf23f6c4f42c5b74cf128ad505c73b8fceb3a832d086f"
QUALIFICATION_ENTRY = "844a5184ceaca22f24dcf5e24bf43b374420e9fb08dca75b7e6a48db076cacd3"
SYNTHETIC_ENTRY = "faf64d18cb59c71d7580dc3a546a1dafd940eb8877b3ecd6ea0670842aa3b9c3"
# Executed as 6cbc2a43; since then installed, entry and W5REC-R1B and -R2 tracked rows changed
# (w5_native_source_projection; 20f387f4 before W5REC-R2).
RANK_MANIFEST = "6646123361cfb94d9d7c0abd9a3f8eb845490f351252b2a517df8c8e71594664"
CI176_ENTRY = "0585d9c67bc1fb4114735a544ce9c1594d53207bc300df701c8796c66d81d376"
CI176_RUNTIME_SHA256 = "466dcca411aad0ff6f9c0a747cce5625342130aefbca4ef4039bddf72eefe626"
CI176_WHEEL = "f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a"
RUNTIME_RECEIPT = canonical_bytes({
    "artifact_profile_sha256": "033cf41ffc5ca108b6e26638573554bac64b84be744903809904ef3364722180",
    "release_wheel_sha256": "79ba7f7f9863f5d59e079bca1b131136a1eacdf0e578ed888153041f4fbd1905",
    "requirements_sha256": "0adf170008a08e879ad0b5df9eefbf5b3a054695a60b6b5dcc3b8f47cc41d92b",
    "role": "rank",
    "runtime_archive_sha256": "efa131b8123911f523845d4b36411936a2e63a66c15457cdc5ac86cd4c7a3a66",
})
RUNTIME_SHA256 = "8bf1c6b099d9e005661f849b1da06769ac5afd2f523e7f0e6827458a165fa74e"
OPERATIONAL_ATTEMPT = "rc010-w5-operational-golden1"
OPERATIONAL_MARKERS = ("GOLDEN_FIXTURE_PRIVATE_MARKER",)
OPERATIONAL_AUXILIARY = "1856a4772c4eff8b9f399c6a0c9085ee55bf048daf9b713192d87178bbaa3f1c"
OPERATIONAL_ENTRY = "368697c307e9b3ae30c5ec6f04835050f9ffdbd2698a7e80c532ddb754742d46"
OPERATIONAL_MANIFEST = "4a63e2f9e35217b2ab4caf6bdf8ec2a412583c67cb87187bf3e436243a92dbc1"
OPERATIONAL_SHAPE = "sha256:0029cd39772f17bfdfff6f4549bc86de0815bf281b0ce499981b86bb939c9d22"


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def rendered(modes=render.QUALIFICATION_MODES, template: bytes | None = None, **digests) -> bytes:
    values = dict(bootstrap_sha256=BOOTSTRAP_SHA256, runtime_receipt_sha256=RUNTIME_SHA256,
                  rank_auxiliary_sha256=AUXILIARY_SHA256) | digests
    return render.render_rank_entry(render.read_template(REPO) if template is None else template,
                                    diagnostic_modes=modes, **values)


def _real_map() -> tuple[bytes, dict]:
    raw = (REPO / render.MAP).read_bytes()
    return raw, json.loads(raw)


def _operational(repo: Path = REPO, map_raw: bytes | None = None, *, receipt: bytes = RUNTIME_RECEIPT,
                 auxiliary: bytes | None = None, map_sha256: str | None = None):
    raw = _real_map()[0] if map_raw is None else map_raw
    aux = render.render_rank_auxiliary(repo, attempt_id=OPERATIONAL_ATTEMPT, private_markers=OPERATIONAL_MARKERS) \
        if auxiliary is None else auxiliary
    return render.operational_rank_source(repo, raw, expected_map_sha256=map_sha256 or sha(raw),
                                          runtime_receipt=receipt, auxiliary=aux)
