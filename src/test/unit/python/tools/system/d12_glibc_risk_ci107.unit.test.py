"""ADR 0101 2026-12-12 amendment: the CI107 PostgreSQL index joins the approved bases; nothing else changes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index.runtime import release
from tools.system import d12_glibc_risk as risk
from tools.system.d12_glibc_risk import GlibcRiskError

REPO_ROOT = Path(__file__).resolve().parents[6]
RECORD_BYTES = (REPO_ROOT / risk.RECORD_RELPATH).read_bytes()
RECORD = json.loads(RECORD_BYTES)
RECORD_SHA256 = "5ed32d84313cadab05514c0372b53c0e9e3081de9d2df072cde4bf989e2b0231"
HISTORICAL_POSTGRES = "postgres:16.15-trixie@" + RECORD["postgres_index"]
HISTORICAL_PYTHON = "python:3.12-slim-trixie@" + RECORD["python_index"]
CI107_INDEX = "sha256:5db6dac2ef5dcff512f4f00a009c3c332b9f2f28f24277175bf3e4a3d02ef83a"
CI107_POSTGRES = "postgres:16.15-trixie@" + CI107_INDEX
CI84_POSTGRES = "postgres:16.15-trixie@sha256:1beaa3084eee2676f20a9cd9928f0bf2c5bf674f8e49f81017912183d377c61c"
# CI176 retained amd64 observations of the CI107 base (candidate and pinned server image).
CI176_LIBC_SHA = "9792e3cbb541c8f44c7acf5f14f4022ea62998ecc787d326bed4d8b6547dfd92"
CI176_NOTICE_SHA = "f5788886720a2605a946e81d571e6c8162b09f58d2e2ceb8d36e5768fccd850d"
CI176_CANDIDATE_ID = "sha256:9026ee32665c61cd72e461729f9e252105cbe3c5d4307f4c6a36f5f48df2234c"
CI176_SERVER_ID = "sha256:74d436cb49d3398cf7b5d7b33635d43623d9e4da4b93c22db453f7d5d81181b1"
NATIVE_AMD = {"platform": "linux/amd64", "execution": "native"}


def _inventory(platform: str = "linux/amd64", *, libc6: str = risk.SOURCE_VERSION,
               libc_bin: str = risk.SOURCE_VERSION) -> dict[str, Any]:
    dpkg, machine, triplet = risk.PLATFORMS[platform]
    real = f"/usr/lib/{triplet}/libc.so.6"
    return {
        "os": [risk.OS_PRETTY_NAME, machine, dpkg],
        "packages": [["libc-bin", libc_bin, dpkg], ["libc6", libc6, dpkg]],
        "files": [{"role": "library", "invoked": real, "resolved": real, "kind": "elf", "sha256": CI176_LIBC_SHA,
                   "interpreter": "-", "owner": "libc6", "md5": "match"}],
        "links": [["/usr/local/bin/python3", "libc.so.6", real]],
        "notices": {risk.LIBC_NOTICE: CI176_NOTICE_SHA},
    }


def _post_build(base: str, **inventory_kw: str) -> dict[str, Any]:
    return risk.evaluate_d12_post_build(
        candidate_image_id=CI176_CANDIDATE_ID, candidate_inventory=_inventory(**inventory_kw),
        server_image_id=CI176_SERVER_ID, server_inventory=_inventory(**inventory_kw), base_reference=base,
        platform="linux/amd64", availability=NATIVE_AMD)


def test_approved_bases_are_the_closed_historical_pair_plus_the_ci107_postgres_index() -> None:
    assert risk.BASE_REFERENCES == (HISTORICAL_POSTGRES, HISTORICAL_PYTHON, CI107_POSTGRES)
    assert risk.CI107_POSTGRES_INDEX == CI107_INDEX and risk.APPROVED_INDEXES == (
        RECORD["postgres_index"], RECORD["python_index"], CI107_INDEX)
    # The record and its fixed fields keep the ADR 0101 historical indexes; only the assessor gained a base.
    assert risk.FIXED_RECORD_VALUES["postgres_index"] == risk.POSTGRES_INDEX == RECORD["postgres_index"]
    assert risk.FIXED_RECORD_VALUES["accepts_image_or_other_findings"] is False
    assert risk.SOURCE_VERSION == RECORD["source_version"] == "2.41-12+deb13u4"


def test_tripwire_ci107_literal_is_the_current_postgres_release_pin() -> None:
    # Deliberate: an ADR 0105 index refresh fails here until a fresh glibc disposition covers the new index.
    assert release.POSTGRES_RELEASE_IMAGE == CI107_POSTGRES


def test_ci107_base_is_accepted_with_the_unchanged_finite_record() -> None:
    result = _post_build(CI107_POSTGRES)
    assert result["status"] == risk.ACCEPTED == "accepted_unresolved"
    assert result["record_sha256"] == risk.APPROVED_RECORD_SHA256 == RECORD_SHA256
    assert result["retained_catalogue_sha256"] == RECORD["retained_catalogue_sha256"]
    assert result["findings"] == RECORD["advisories"]
    assert tuple(f["id"] for f in result["findings"]) == risk.FINDING_IDS and len(risk.FINDING_IDS) == 21
    assert {(f["class"], f["disposition"]) for f in result["findings"]} == {("affected", risk.ACCEPTED)}
    assert result["image_qualified"] is False and result["accepts_image_or_other_findings"] is False
    assert [(i["label"], i["image_id"], i["base_reference"]) for i in result["images"]] == [
        ("candidate", CI176_CANDIDATE_ID, CI107_POSTGRES), ("server", CI176_SERVER_ID, CI107_POSTGRES)]
    for image in result["images"]:
        assert image["glibc_packages"] == [[name, "2.41-12+deb13u4", "amd64"] for name in ("libc6", "libc-bin")]
        assert image["libc"]["sha256"] == CI176_LIBC_SHA and image["notice"]["sha256"] == CI176_NOTICE_SHA


def test_ci107_base_on_native_arm64_still_requires_the_observed_runtime_rows() -> None:
    image = {"label": "arm", "base_reference": CI107_POSTGRES, "image_id": "sha256:" + "7" * 64,
             "platform": "linux/arm64", "execution": "native", "inventory": _inventory("linux/arm64")}
    assert risk.assess_glibc_disposition([image])["status"] == risk.ACCEPTED
    image["inventory"] = _inventory("linux/arm64", libc6="2.41-12+deb13u5")
    with pytest.raises(GlibcRiskError, match="libc6 package rows"):
        risk.assess_glibc_disposition([image])


@pytest.mark.parametrize(("inventory_kw", "match"), [
    ({"libc6": "2.41-12+deb13u5"}, "libc6 package rows"),
    ({"libc_bin": "2.41-12+deb13u5"}, "libc-bin package rows"),
    ({"libc6": "2.42-1", "libc_bin": "2.42-1"}, "libc6 package rows"),
], ids=["libc6-version", "libc-bin-version", "both-version"])
def test_ci107_base_with_a_changed_libc_version_refuses(inventory_kw: dict[str, str], match: str) -> None:
    result = _post_build(CI107_POSTGRES, **inventory_kw)
    assert result["status"] == risk.REFUSED and match in result["refusal"] and "findings" not in result
    assert result["image_qualified"] is False and result["accepts_image_or_other_findings"] is False


@pytest.mark.parametrize("base", [
    CI84_POSTGRES,
    "postgres:16.15-trixie@sha256:" + "0" * 64,
    "python:3.12-slim-trixie@" + CI107_INDEX,
    CI107_INDEX,
    "postgres:16.15-trixie",
    release.PYTHON_RELEASE_IMAGE,
    release.GO_RELEASE_IMAGE,
], ids=["ci84-postgres", "zero-index", "ci107-index-wrong-repository", "bare-index", "tag-only", "python-pin", "go"])
def test_unknown_bases_still_refuse(base: str) -> None:
    assert base not in risk.BASE_REFERENCES
    with pytest.raises(GlibcRiskError, match="not an approved index"):
        risk.assess_glibc_disposition([{"label": "candidate", "base_reference": base,
                                         "image_id": CI176_CANDIDATE_ID, "platform": "linux/amd64",
                                         "execution": "native", "inventory": _inventory()}])
    result = _post_build(base)
    assert result["status"] == risk.REFUSED and "not an approved index" in result["refusal"]
    assert result["record_sha256"] == risk.APPROVED_RECORD_SHA256 and result["image_qualified"] is False


def test_ci107_index_digest_is_not_an_image_identity() -> None:
    result = risk.evaluate_d12_post_build(
        candidate_image_id=CI107_INDEX, candidate_inventory=_inventory(), server_image_id=CI176_SERVER_ID,
        server_inventory=_inventory(), base_reference=CI107_POSTGRES, platform="linux/amd64",
        availability=NATIVE_AMD)
    assert result["status"] == risk.REFUSED and "index digest is not an image identity" in result["refusal"]


def test_amendment_leaves_the_record_bytes_untouched() -> None:
    assert hashlib.sha256((REPO_ROOT / risk.RECORD_RELPATH).read_bytes()).hexdigest() == RECORD_SHA256
    assert risk.load_approved_record() == RECORD
