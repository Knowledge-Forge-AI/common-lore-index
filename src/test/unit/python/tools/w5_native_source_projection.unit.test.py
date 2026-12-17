"""Prove the W5 role-source map reader accepts only exact pinned census bytes."""

import ast
import json
from hashlib import sha256
from pathlib import Path

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_native_source_projection import artifact_source, project_role_source, safe_member, tracked_origins

_ROLES = ("grade", "model", "owner", "rank")
_RUNTIME = b"RUNTIME = 'generated rank runtime'\n"
_SUPPORT = b"SUPPORT = 'generated owner support'\n"


def _row(origin: str, raw: bytes) -> dict[str, str]:
    return {"sha256": sha256(raw).hexdigest(), "tracked_origin": origin}


def _manifest(role: str, entries: dict[str, dict[str, str]]) -> bytes:
    prefix = "" if role == "owner" else "sha256:"
    return canonical_bytes({member: prefix + row["sha256"] for member, row in entries.items()})


def _census(root: Path) -> dict[str, dict[str, dict[str, str]]]:
    (root / "tools").mkdir()
    (root / "tools/generated_runtime.py").write_bytes(_RUNTIME)
    support = root / "src/test/support/python/generated_support"
    support.mkdir(parents=True)
    (support / "owned.py").write_bytes(_SUPPORT)
    runtime = _row("tools/generated_runtime.py", _RUNTIME)
    installed = {"artifact_source": "release_wheel", "sha256": "1" * 64}
    return {
        "rank": {"entry/rank.py": {"artifact_source": "rendered_entry", "sha256": "2" * 64},
                 "installed/generated.py": installed, "tools/generated_runtime.py": runtime},
        "grade": {"entry/grade.py": {"artifact_source": "rendered_entry", "sha256": "3" * 64},
                  "tools/generated_runtime.py": runtime},
        "owner": {"installed/generated.py": installed, "tools/generated_runtime.py": runtime,
                  "support/generated_support/owned.py": _row("src/test/support/python/generated_support/owned.py", _SUPPORT)},
        "model": {"generated_runtime.py": runtime},
    }


def _map(roles: dict[str, dict[str, dict[str, str]]]) -> bytes:
    pins = {role: sha256(_manifest(role, roles[role])).hexdigest() for role in roles}
    value = {"base_head": "0" * 40, "manifest_sha256": pins, "roles": roles, "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


def _project(root: Path, mapping: bytes, role: str, manifest: bytes | None = None) -> dict[str, bytes]:
    roles = json.loads(mapping)["roles"]
    manifest = _manifest(role, roles[role]) if manifest is None else manifest
    return project_role_source(
        root, mapping, expected_map_sha256=sha256(mapping).hexdigest(), role=role,
        manifest_bytes=manifest, expected_manifest_sha256=sha256(manifest).hexdigest(),
    )


@pytest.mark.parametrize("role", _ROLES)
def test_every_role_reads_exactly_its_pinned_tracked_members(tmp_path: Path, role: str) -> None:
    roles = _census(tmp_path)
    result = _project(tmp_path, _map(roles), role)
    expected = {member for member, row in roles[role].items() if "tracked_origin" in row}
    assert set(result) == expected
    assert all(raw in (_RUNTIME, _SUPPORT) for raw in result.values())


@pytest.mark.parametrize("role", ("rank", "owner"))
def test_drifted_member_bytes_refuse_with_a_member_digest_mismatch(tmp_path: Path, role: str) -> None:
    mapping = _map(_census(tmp_path))
    (tmp_path / "tools/generated_runtime.py").write_bytes(_RUNTIME + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        _project(tmp_path, mapping, role)


def test_manifest_census_and_identity_must_match_the_map(tmp_path: Path) -> None:
    roles = _census(tmp_path)
    mapping = _map(roles)
    fewer = canonical_bytes({"entry/rank.py": "sha256:" + "2" * 64})
    with pytest.raises(ValueError, match="w5_source_projection_census"):
        _project(tmp_path, mapping, "rank", fewer)
    with pytest.raises(ValueError, match="w5_source_projection_input_identity"):
        project_role_source(tmp_path, mapping, expected_map_sha256="0" * 64, role="rank",
                            manifest_bytes=_manifest("rank", roles["rank"]),
                            expected_manifest_sha256=json.loads(mapping)["manifest_sha256"]["rank"])
    with pytest.raises(ValueError, match="w5_source_projection_role"):
        _project(tmp_path, mapping, "supervisor", _manifest("rank", roles["rank"]))


def test_member_census_must_equal_the_supplied_manifest(tmp_path: Path) -> None:
    roles = _census(tmp_path)
    extra = dict(roles["grade"]) | {"tools/unlisted.py": _row("tools/unlisted.py", b"")}
    manifest = _manifest("grade", extra)
    roles["grade"] = extra
    mapping = _map(roles)
    del roles["grade"]["tools/unlisted.py"]
    altered = json.loads(mapping)
    altered["roles"]["grade"] = roles["grade"]
    raw = json.dumps(altered, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(ValueError, match="w5_source_projection_member_census"):
        _project(tmp_path, raw, "grade", manifest)


@pytest.mark.parametrize("fault", ("foreign_origin", "artifact_for_tracked", "foreign_artifact"))
def test_origins_and_artifact_sources_are_role_scoped(tmp_path: Path, fault: str) -> None:
    roles = _census(tmp_path)
    code = "w5_source_projection_role_origin"
    if fault == "foreign_origin":
        roles["grade"]["tools/generated_runtime.py"] = _row("tools/w5_role_sources/rank/generated_runtime.py", _RUNTIME)
    elif fault == "artifact_for_tracked":
        roles["grade"]["tools/generated_runtime.py"] = {"artifact_source": "release_wheel", "sha256": "4" * 64}
    else:
        roles["grade"]["entry/grade.py"] = {"artifact_source": "release_wheel", "sha256": "3" * 64}
        code = "w5_source_projection_artifact"
    with pytest.raises(ValueError, match=code):
        _project(tmp_path, _map(roles), "grade")


def test_origin_and_artifact_policies_are_closed() -> None:
    assert tracked_origins("model", "generated.py") == {"tools/generated.py"}
    assert tracked_origins("model", "nested/generated.py") == set()
    assert tracked_origins("owner", "support/package/module.py") == {"src/test/support/python/package/module.py"}
    assert tracked_origins("owner", "support/../escape.py") == set()
    assert tracked_origins("owner", "resources/rdbms/changelog.yaml") == {"src/main/resources/rdbms/changelog.yaml"}
    assert tracked_origins("owner", "resources/rdbms/2026/06/28-001-core.sql") == {
        "src/main/resources/rdbms/2026/06/28-001-core.sql"}
    for refused in ("resources/rdbms/../escape.sql", "resources/rdbms/notes.txt", "resources/rdbms/x.py",
                    "resources/other/changelog.yaml", "resources/rdbms/"):
        assert tracked_origins("owner", refused) == set()
    for role in ("rank", "grade", "model"):
        assert tracked_origins(role, "resources/rdbms/changelog.yaml") == set()
    assert tracked_origins("grade", "tools/generated.py") == {
        "tools/generated.py", "tools/w5_role_sources/grade/generated.py", "tools/w5_role_sources/guest/generated.py",
    }
    assert tracked_origins("owner", "tools/generated.py") == {"tools/generated.py", "tools/w5_role_sources/owner/generated.py"}
    assert artifact_source("rank", "entry/rank.py") == "rendered_entry"
    assert artifact_source("owner", "entry/rank.py") is None
    assert artifact_source("model", "installed/generated.py") is None
    assert not safe_member("tools/../generated.py") and not safe_member("tools\\generated.py")


_REPO = Path(__file__).resolve().parents[5]
_MAP = _REPO / "tools/w5_role_sources/source-map-v1.json"
# The guest capsule manifests NATIVE7 executed on b1b116f9, tree 8f0e512d, published as a92cafbc
# (role capsules v11, model worker). The owner census was
# re-rendered by CALLER2 around the held-out qualification owner; NATIVE7 executed owner projection 731b22d8.
_EXECUTED = {
    "grade": "35d3109ebb4bd247a5ad71c9f7c7d26caff2d7fc77f7ca887e5897ecbaf60209",
    "model": "98c449731d79622eefcd11746d3c2eab03cbe7b255509d7523b6d5641db836a3",
    "owner": "8dc6744ae48fd47e8199346e7abadd91d3c722353fede54cfcfbacd4f2057408",
    "rank": "6cbc2a43a168b571e09074d70fb20a8ad40986a001a72e37e8c496f73096431b",
}
# CLOE-RC010-UNIT-REGRESSIONS1 broke two production import cycles after NATIVE8 ran these manifests:
# an annotation-only Protocol in staged_ingestion.py and removal of a never-raising NavigationSearchQuery
# validation in context_contracts.py. CLOE-RC010-CI175-FIXES1 then compacted staged_ingestion.py to the
# file-length limit without a semantic change. The rebuilt release wheel changes exactly these installed rows
# (executed digest, candidate digest), so the candidate census differs from the executed one only here.
_EXECUTED_TO_CANDIDATE_ROWS = {
    "installed/common_lore_index-0.1.0.dist-info/RECORD": (
        "9f28a20695b6534919d070c44ee7dd17d31880bdf06926c1a1f39a409efb1c8a",
        "940c00aa3aa3e31beaaf6549a2c6a5b437187a00a561091778453d19912a8655"),
    "installed/common_lore_index/retrieval/context_contracts.py": (
        "c5946f27661537f716881328ae9d394f612998c9196608a616133be2dc203e23",
        "06deedd58997f54a7223d5e4ce5fe13697ff669f4b6d5bb8a1003b792e75f6f4"),
    "installed/common_lore_index/storage/staged_ingestion.py": (
        "21026e03af2453e3fa07159d10a1c864158824f69e0b9ae7bcddcc56bb384405",
        "5ff03b9aaef4d40f60a457801049e8239b96c5d7c9d8438579666079f0e272ea"),
}
# CLOE-RC010-CI175-FIXES3 moved the code tools needed out of test support, so the owner's tracked import closure
# changed (343 to 236 members). The fixture records each differing row's executed value (null: not executed).
_OWNER_EXECUTED_ROWS = json.loads((Path(__file__).resolve().parents[3] / "fixtures/w5_role_sources"
                                   / "owner-ci175-fixes3-executed-rows.json").read_bytes())["executed_rows"]
# CLOE-RC010-W5-PRIOR-REFRESH1 re-rendered the rank and grade entries from the CI176 runtime receipts (release wheel
# f378e4ce); each entry row is (executed digest, candidate digest).
_EXECUTED_TO_CANDIDATE_ENTRIES = {
    "grade": ("entry/grade.py", "d0ee688c3e535dd705bbcb9e6feaa872ce8b415cf6a30e215004bb6cec917703",
              "b9cba1fa3a40b693bdcbdb003688fcd4ed5659f2dd76df0efd12808fbc1b1fff"),
    "rank": ("entry/rank.py", "844a5184ceaca22f24dcf5e24bf43b374420e9fb08dca75b7e6a48db076cacd3",
             "0585d9c67bc1fb4114735a544ce9c1594d53207bc300df701c8796c66d81d376"),
}
_PRE_R1_CANDIDATE = {
    "grade": "d30123c162b83d38ac7e91376f18d521beab4ce000e47f968f45bd37528bd0bb",
    "model": _EXECUTED["model"],
    "owner": "905af8060c32d2130714e78ee1623b215b2538aef9161ce9318822cd52b71eff",
    "rank": "c3bd3bb02b44860f38eac1338e4734d4fb713be2879ce228f1c98cc222414840",
}
# CLOE-RC010-W5REC-R1B (W5 recovery R1, ADR 0244): classify_preflight delegates to the new floor module, and the
# MatchedAttempt and rank-worker shortfall checks became "not READY". Each tracked row the change touched, as
# (pre-R1 sha256 or None when the row is new, candidate sha256); reverting them gives the pre-R1 candidate.
_ATTEMPT = ("tools/retrieval_w5_matched_attempt.py", "df2536778c47bb82b77e7a75c9067a1c03f1caede294e60bda6b42bb32539acc",
            "0a872e3f4af2557091c26ea9a32a8f5c0a52e62c6d8b0a0a18baf2c73b14728f")
_FLOOR = ("tools/retrieval_w5_matched_floor.py", None,
          "a309300aa54af5da388d8351ab55b966489e6bd816b00f928bcac5cab7123f29")
_WORKER = ("tools/w5_native_rank_worker.py", "792d2cfc1034e4465ce6662f307cb09b118b3867acecc1310ea4c61a015d4ee4",
           "279ace1370f987147878cacba3a72576937702c02d1df5377ad608ea5f91d9f0")
_R1_ROWS = {"grade": (_ATTEMPT, _FLOOR), "model": (), "owner": (_ATTEMPT, _FLOOR), "rank": (_ATTEMPT, _FLOOR, _WORKER)}
_PRE_R2_CANDIDATE = {
    "grade": "76abf6ddc91efc3d4b77118327e06e19aaa11dcc95c1a1341b729f3873a306b2",
    "model": _EXECUTED["model"],
    "owner": "589a268c38cb38f69b60e8424e5ef38a8370e269d7da7d0419270f90255f179d",
    "rank": "20f387f49bfc78feb4cce9a40c5d91348fa2752a34d4854b9a9116c378b2a414",
}
# CLOE-RC010-W5REC-R2 (W5 recovery R2, ADR 0244): the launch gate, status mapping and terminal v2, the floor
# module's launch_preflight (T10), and the two owner readers of terminal v2. Rows as (pre-R2 sha256, candidate sha256);
# reverting them gives the R1 candidate, whose floor row is _FLOOR's.
_LAUNCH = ("tools/retrieval_w5_matched_launch.py", "715196fef362b8cb88d48b1f79ef5aa3e025cbf8d7796a3f4fbc3ce045d0d06c",
           "fe91136557327bf1f4899a879aaf296936413da4d99f32ffb7a8ec40e81561d7")
_R2_FLOOR = ("tools/retrieval_w5_matched_floor.py", _FLOOR[2],
             "cbcc1eaca74ef9e172c3fd19fc8308fec1ea43dc1f52d79a4c8bd94337522c77")
_PROBE = ("tools/w5_generated_rank_interrupt_probe.py", "c64cb4ed3c6e8f492603dc6d9ae9770d03484dc89fad1c5b1dccbe0ce72aa255",
          "7346e5c1213a0724646e2b5de61112a5bc4c1f55c28119b8ca94c8484bed54b4")
_QUALIFICATION = ("tools/w5_heldout_qualification_owner.py",
                  "1d623fa89b823edec28138e08e108445180987e23307f95eea77f2ec054c2650",
                  "95cfe3b9a9b5b49fd386eaf566f23b7e0af55a1b219d738987c99a60074fe5df")
_R2_ROWS = {"grade": (_LAUNCH, _R2_FLOOR), "model": (), "owner": (_LAUNCH, _R2_FLOOR, _PROBE, _QUALIFICATION),
            "rank": (_LAUNCH, _R2_FLOOR)}
_PRE_R3A_CANDIDATE = {
    "grade": "7e9390514c1e3a35cdbb3e461d71635a32847479ad044ef5161fd084446f0c21",
    "model": _EXECUTED["model"],
    "owner": "316fe6f685f265bf988dd3266ac9811db4934a87e25f61784420f5a5edc157bd",
    "rank": "6646123361cfb94d9d7c0abd9a3f8eb845490f351252b2a517df8c8e71594664",
}
# CLOE-RC010-W5REC-R3a (W5 recovery R3a, ADR 0244, spec 3.3): the owner persists the rank journal before teardown.
# Owner-only rows as (pre-R3a sha256 or None when new, candidate sha256); rank, grade and model are unchanged.
_R3A_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_docker_native_study.py", "ff4eb03f4d5a5b8cb6fba7abca0ae113821ffab5fe1b5ba2885fb59a2a402771",
     "dcbc1225ce90b9adc0f2be53239700e0ed122940e292ea0a29fe9fc541e3260f"),
    ("tools/w5_heldout_native_owner.py", "82bd066900a12694fd9ab3439d7dfb81957b0669f365297232d79bbbbc388a6e",
     "f4083460e292d04f60f44e74fc6b2ae861475a17a9c8b5c1bf20830496dfa343"),
    ("tools/w5_native_qualification_inner.py", "c5368699218f969c6836d2439f3a91d61cbcc2a8e9604eedb3eceafbe684816c",
     "838fd770f92dd9d2311740fdfb2c07913c3fe50a83d2341e5b0b969439b9b04e"),
    ("tools/w5_native_qualification_owner.py", "c8e1fe90d1f1ab7aea3c519c89eb6d476e004777848e3da8285f64c77624745e",
     "233abbae87bd2bb293c9f810abd84c2ac1155cf716324c11634a4243e6a6b3bb"),
    ("tools/w5_native_sequential_supervisor.py", "a15e5eda565bb47d7c3cad77081009ffa932a74ea360d8427531f1a98335caa8",
     "7c3284f1ed23de39d8bf904e2ebf92bff527c69bcc8c569bcfacb8e65d89192e"),
    ("tools/w5_rank_evidence_custody.py", None, "e4fcfb6e7bd9324f87d36e0b2c9a629020d844d6901d67d9fa595198cb2c014e"))}
_PRE_R3B_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "02baf469edacd25beac06c9dc5d24280d49ec24ca44535795acf48e312384dfb"}
# CLOE-RC010-W5REC-R3b (W5 recovery R3b, ADR 0244, spec 3.3 and Appendix F): the host rank-terminal witness and the
# journal-less chain copy. Owner-only rows as (pre-R3b sha256, candidate sha256); rank, grade and model are unchanged.
_R3B_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_docker_native_study.py", "dcbc1225ce90b9adc0f2be53239700e0ed122940e292ea0a29fe9fc541e3260f",
     "d6c0f36f7d5da8f44de71b05ff6911b7dfa0e2112042cb02bcb76ebb50b9c5ff"),
    ("tools/w5_native_rank_exit_witness.py", "a7336371d0bd3bd2f052b160a8ae2240142b00df0a71b287424ca98c61663a6a",
     "1a14ecff09975e83b618a0c150f03f91c126cf3200923199401602e11eca3a7a"),
    ("tools/w5_native_sequential_supervisor.py", "7c3284f1ed23de39d8bf904e2ebf92bff527c69bcc8c569bcfacb8e65d89192e",
     "68a4e7bd729f69177c2ce641c8c0f6e6bd92324b5251c138f279def1a0f3a1b1"),
    ("tools/w5_rank_evidence_custody.py", "e4fcfb6e7bd9324f87d36e0b2c9a629020d844d6901d67d9fa595198cb2c014e",
     "f6b2e3ea8ad627e38b67b23dfe4eb47e9856be97f16b905c30812f2f0bddcbf3"),
    ("tools/w5_separated_owner_handoff.py", "b5513c9596cdfffbb664f7e559d3c485d68c2270db9d51bc4adce1a620c99447",
     "b78f38fb7e0f523bdace8f318fb8499b5373aad6a1d16f13fd5cb40ebe77b35b"))}
_PRE_R7_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "f8d39a5f4151e80e277cac071ae26e959b1b80cc492a9fe718400e159383765d"}
# CLOE-RC010-W5REC-R7 (W5 recovery R7, ADR 0244, spec 8.3 and 9 item 11): generated qualification support (the floor
# cohort, the expected plan digest, the rank-terminal frame). Owner-only rows as (pre-R7 sha256 or None when new,
# candidate sha256); rank, grade and model are unchanged.
_R7_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_generated_floor_cohort.py", None,
     "6f2a066054e6d0bf34e0fea6ad25e980c37eb8d2aef2fe6c71e77e45d411a902"),
    ("tools/w5_generated_rehearsal_fixture.py", "8f4c62642829ca59b43a392afc9194cf257c4b298408b8c9bba81a85aae41a4b",
     "fe13f698d492c848599bb0b79648a34830c5ca0f3d0a0064b7fa3169b323dc6e"),
    ("tools/w5_generated_role_staging.py", "8a27fef1e0efba0c35b15899056a2c989508e490ceda36a5a1fbff74ad0d2c0e",
     "93044260ac4677c0feae63c8978b861d46912cd557a37809825711186106900b"),
    ("tools/w5_generated_study_inputs.py", "d52c585881a036b328ecd759f97e17e72d9a5a5109dd355cde45ccb639ee72d8",
     "0aef30a1ebcf5dbf566eeb85f6150fd4733723411d59dc2dd2371e40092478c3"),
    ("tools/w5_heldout_role_staging.py", "a23b56d88782d66523b02c90778bce1fba3a98102100b789b5038ff949eaca06",
     "8ab5225a6eda537b5ea2ce4fe99864beca9fdf7f83084715daafa697c07d4bbf"),
    ("tools/w5_native_control_issuer.py", "1cd45ca8b9f133c50876c4aef989606d6a642392ecdc3ead31a17e69ce670a0b",
     "f3e1b124f1a22da04d217d182408a46ff4592487e9be1e6ff314b6319bc08cc1"),
    ("tools/w5_native_qualification_authority.py", "daac51a339a978c668680c09920b24c8286293f1698cd196728098953d226e79",
     "c5b04d6c26acf1d93943576b207d8724346b1d38c1220ea7ed3bdf7811f7c7e8"),
    ("tools/w5_native_qualification_inner.py", "838fd770f92dd9d2311740fdfb2c07913c3fe50a83d2341e5b0b969439b9b04e",
     "a59de1853af5976e55d8fc8a069eee29da9d6e43c9f106bb1700dc70b7d5146a"),
    ("tools/w5_native_qualification_live_stages.py", "153cae0b89fd66cbe4124e6439147994745659f30602a4132ecb5620617f28fd",
     "31c972c722611f13ffeac6808256fbe2a4d746d91bd2661a8e7850d9d0fd6ad9"),
    ("tools/w5_native_qualification_owner.py", "233abbae87bd2bb293c9f810abd84c2ac1155cf716324c11634a4243e6a6b3bb",
     "8cd693d9e27d767478ce8bf35fa39f1695b8ff56c431f74c5580187b301dcf78"),
    ("tools/w5_native_qualification_provision.py", "75287f8cee8e216404e7414bbd777a302bb642f0784a825e40c1d28723d86867",
     "dbaba1ab7320464ae3fdc528b41d1c86f9ba4523cd39cc2f0d7f44c7df8a2c6c"),
    ("tools/w5_native_qualification_stage_frames.py", "9f697194f690b38c6957625d2b57407d339a7f543322306c0345197e790be445",
     "b0cfc9c3492395c7dbaabdd60f3bd8d717fad228f539bdbf2317ab52d1c1d3a5"),)}
_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "65a09ef5c7023c2b9c476a67b810fecd3d56fd533fe8e152235f12235a0c8cb9"}
_NATIVE7_OWNER = "731b22d8d7c2b23fe6d4660df4c5316b95b81e318fd2ac818256fe26bb38bff5"
_QUALIFICATION_RANK_ENTRY = _EXECUTED_TO_CANDIDATE_ENTRIES["rank"][2]


def _real() -> tuple[bytes, dict]:
    raw = _MAP.read_bytes()
    return raw, json.loads(raw)


def test_real_map_reconstructs_the_executed_capsule_manifests() -> None:
    raw, mapping = _real()
    assert raw == json.dumps(mapping, indent=2, sort_keys=True).encode() + b"\n"
    assert mapping["manifest_sha256"] == _CANDIDATE
    for role in _ROLES:
        rows = mapping["roles"][role]
        assert sha256(_manifest(role, rows)).hexdigest() == _CANDIDATE[role]
        rows = dict(rows)
        # Swap each phase's rows back, newest first (a new row has no earlier digest), and check its manifests.
        for phase_rows, earlier in ((_R7_ROWS, _PRE_R7_CANDIDATE), (_R3B_ROWS, _PRE_R3B_CANDIDATE),
                                    (_R3A_ROWS, _PRE_R3A_CANDIDATE), (_R2_ROWS, _PRE_R2_CANDIDATE),
                                    (_R1_ROWS, _PRE_R1_CANDIDATE)):
            for member, before, after in phase_rows[role]:
                assert rows.pop(member) == {"sha256": after, "tracked_origin": member}
                if before is not None:
                    rows[member] = {"sha256": before, "tracked_origin": member}
            assert sha256(_manifest(role, rows)).hexdigest() == earlier[role]
        executed = dict(rows)
        for member, (before, after) in _EXECUTED_TO_CANDIDATE_ROWS.items():
            if member in rows:
                assert rows[member] == {"artifact_source": "release_wheel", "sha256": after}
                executed[member] = {"artifact_source": "release_wheel", "sha256": before}
        if role in _EXECUTED_TO_CANDIDATE_ENTRIES:
            entry, before, after = _EXECUTED_TO_CANDIDATE_ENTRIES[role]
            assert rows[entry] == {"artifact_source": "rendered_entry", "sha256": after}
            executed[entry] = {"artifact_source": "rendered_entry", "sha256": before}
        if role == "owner":
            assert _OWNER_EXECUTED_ROWS and all(rows.get(member) != row for member, row in _OWNER_EXECUTED_ROWS.items())
            executed.update({member: row for member, row in _OWNER_EXECUTED_ROWS.items() if row is not None})
            for member in [member for member, row in _OWNER_EXECUTED_ROWS.items() if row is None]:
                del executed[member]
        assert sha256(_manifest(role, executed)).hexdigest() == _EXECUTED[role]
        assert (role == "model") is (executed == rows)


@pytest.mark.parametrize("role", _ROLES)
def test_real_map_projects_every_executed_role_from_the_repository(role: str) -> None:
    raw, mapping = _real()
    result = _project(_REPO, raw, role)
    assert set(result) == {member for member, row in mapping["roles"][role].items() if "tracked_origin" in row}


def test_owner_rdbms_members_are_the_tracked_changelog_and_equal_their_wheel_twins() -> None:
    owner = _real()[1]["roles"]["owner"]
    resources = {member: row for member, row in owner.items() if member.startswith("resources/")}
    tracked = {path.relative_to(_REPO / "src/main/resources/rdbms").as_posix()
               for path in (_REPO / "src/main/resources/rdbms").rglob("*") if path.is_file()}
    # The executed capsule is pinned; a later tracked changelog addition must not invalidate it.
    assert len(resources) == 19 and {member.removeprefix("resources/rdbms/") for member in resources} <= tracked
    for member, row in resources.items():
        relative = member.removeprefix("resources/rdbms/")
        assert row == {"sha256": row["sha256"], "tracked_origin": "src/main/resources/rdbms/" + relative}
        assert owner["installed/share/common-lore-index/rdbms/" + relative] == {
            "artifact_source": "release_wheel", "sha256": row["sha256"]}


def test_rehearsal_grant_is_outside_the_owner_census_and_its_import_closure() -> None:
    raw, mapping = _real()
    owner = mapping["roles"]["owner"]
    assert "tools/w5_generated_rehearsal_grant.py" not in owner and (_REPO / "tools/w5_generated_rehearsal_grant.py").is_file()
    members = _project(_REPO, raw, "owner")
    for member, source in members.items():
        assert b"rehearsal_grant" not in source, member
        if member.endswith(".py"):
            for node in ast.walk(ast.parse(source)):
                names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                         else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
                assert not any(name.split(".")[-1] == "w5_generated_rehearsal_grant" for name in names), member


def test_rank_entry_pin_is_the_held_out_capable_qualification_render() -> None:
    rank = _real()[1]["roles"]["rank"]
    assert rank["entry/rank.py"] == {"artifact_source": "rendered_entry", "sha256": _QUALIFICATION_RANK_ENTRY}


def test_owner_rerender_keeps_every_guest_census_and_the_owner_wheel_members() -> None:
    raw, mapping = _real()
    assert mapping["manifest_sha256"]["owner"] != _NATIVE7_OWNER
    owner = mapping["roles"]["owner"]
    assert "tools/w5_heldout_qualification_owner.py" in owner and "tools/w5_heldout_study_scope.py" in owner
    assert sum(member.startswith(("installed/", "resources/")) for member in owner) == 901
    for role in ("rank", "grade", "model"):
        assert sha256(_manifest(role, mapping["roles"][role])).hexdigest() == _CANDIDATE[role]
        assert not any("heldout" in member for member in mapping["roles"][role])
    assert set(_project(_REPO, raw, "owner")) == {member for member, row in owner.items() if "tracked_origin" in row}



def test_the_reader_refuses_an_operational_rank_manifest_as_the_census_manifest() -> None:
    """CALLER6: the operational rank manifest replaces the entry row, so the map's reader never accepts it.

    The operational render is pinned by the reviewed envelope's ``rank_source``, not by the map; the map stays
    byte-identical and keeps pinning the qualification render, which the reader still accepts.
    """
    raw, mapping = _real()
    rows = mapping["roles"]["rank"]
    operational = canonical_bytes({member: "sha256:" + ("4" * 64 if member == "entry/rank.py" else row["sha256"])
                                   for member, row in rows.items()})
    with pytest.raises(ValueError, match="w5_source_projection_census"):
        project_role_source(_REPO, raw, expected_map_sha256=sha256(raw).hexdigest(), role="rank",
                            manifest_bytes=operational, expected_manifest_sha256=sha256(operational).hexdigest())
    assert set(_project(_REPO, raw, "rank")) == {member for member, row in rows.items() if "tracked_origin" in row}
