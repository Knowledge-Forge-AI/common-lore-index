"""Prove the W2-BUILD-5 seal inputs: custody file reads, the ``dispatch_run`` identifier, receipts and checkout.

The ``dispatch_run`` identifier is ``sha256:`` and the SHA-256 of the exact bytes of the retained run record, which
the sealer reads itself. These tests pin that derivation against an independent ``hashlib`` digest and refuse a
link (final or parent), a missing, oversize or non-regular file, a string argument, a record that is only a digest,
and a party census without a ``cohort-author`` and a ``direct-author``. They also pin the step receipt and
destinations parsers and the clean-checkout identity on a generated Git repository. Every file is generated.
"""

from __future__ import annotations

import hashlib
from itertools import product
import json
import os
from pathlib import Path
import subprocess
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_source_closure import source_digests
from retrieval_evaluation_w2_closure import matched_closure

CLOSURE = sha(b"generated closure")


SUPPLEMENT_ROLES = ("supplement-author", "supplement-author-review", "supplement-direct-author",
                    "supplement-direct-author-review")


def _runs(root: Path) -> list[tuple[str, Any]]:
    """The two original author runs, then the four supplement author runs (W2-SUPP-4); the first is the longest."""
    runs = []
    for role in ("cohort-author", "direct-author"):
        path = root / f"{role}.json"
        path.write_bytes(f'{{"generated": "{role} run record"}}\n'.encode())
        runs.append((role, path))
    for number, role in enumerate(SUPPLEMENT_ROLES):
        path = root / f"{role}.json"
        path.write_bytes(f'{{"generated": "s{number}"}}\n'.encode())
        runs.append((role, path))
    return runs


def test_the_identifier_is_the_digest_of_the_exact_run_record_bytes(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    runs = _runs(root)
    first = seal_inputs.dispatch_run_parties(runs)
    assert first == seal_inputs.dispatch_run_parties(runs)
    for party, (role, path) in zip(first, runs, strict=True):
        assert party == {"role": role, "kind": "dispatch_run", "tunes_retrieval": False,
                         "identifier": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()}
    runs[0][1].write_bytes(runs[0][1].read_bytes() + b" ")
    assert seal_inputs.dispatch_run_parties(runs)[0]["identifier"] != first[0]["identifier"]


def test_optional_reviews_are_recorded_and_the_author_roles_are_required(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    runs = _runs(root)
    review = root / "review.json"
    review.write_bytes(b"generated review run record")
    parties = seal_inputs.dispatch_run_parties([*runs, ("direct-author-review", review)])
    assert [party["role"] for party in parties] == ["cohort-author", "direct-author", *SUPPLEMENT_ROLES,
                                                     "direct-author-review"]
    refused("w2_seal:author_parties", lambda: seal_inputs.dispatch_run_parties(runs[:1]))
    refused("w2_seal:author_parties", lambda: seal_inputs.dispatch_run_parties(runs[1:]))
    refused("w2_seal:dispatch_run_role", lambda: seal_inputs.dispatch_run_parties([*runs, ("prompter", review)]))
    refused("w2_seal:dispatch_run_reused", lambda: seal_inputs.dispatch_run_parties([*runs, runs[0]]))
    refused("w2_seal:dispatch_run_reused",
            lambda: seal_inputs.dispatch_run_parties([runs[0], ("direct-author", runs[0][1]), *runs[2:]]))
    refused("w2_seal:dispatch_run_reused",
            lambda: seal_inputs.dispatch_run_parties([*runs, ("cohort-author-review", runs[1][1])]))
    own_review = seal_inputs.dispatch_run_parties([*runs, ("cohort-author-review", runs[0][1])])
    assert [party["role"] for party in own_review] == ["cohort-author", "direct-author", *SUPPLEMENT_ROLES,
                                                       "cohort-author-review"]


@pytest.mark.parametrize("role", SUPPLEMENT_ROLES)
def test_every_supplement_author_role_is_required(tmp_path: Path, role: str) -> None:
    runs = _runs(tmp_path.resolve())
    refused("w2_seal:author_parties",
            lambda: seal_inputs.dispatch_run_parties([run for run in runs if run[0] != role]))


def test_one_run_cannot_stand_on_both_supplement_sides(tmp_path: Path) -> None:
    runs = dict(_runs(tmp_path.resolve()))
    for left, right in (("supplement-author", "supplement-direct-author"),
                        ("supplement-author-review", "supplement-direct-author-review"),
                        ("supplement-author", "supplement-direct-author-review")):
        edited = {**runs, right: runs[left]}
        refused("w2_seal:dispatch_run_reused", lambda: seal_inputs.dispatch_run_parties(list(edited.items())))
    same_side = {**runs, "supplement-author-review": runs["supplement-author"]}
    assert len(seal_inputs.dispatch_run_parties(list(same_side.items()))) == 6


def test_a_supplied_identifier_is_refused(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    runs = _runs(root)
    digest = sha(runs[0][1].read_bytes())
    refused("w2_seal:dispatch_run_input", lambda: seal_inputs.dispatch_run_parties([(runs[0][0], digest), runs[1]]))
    refused("w2_seal:dispatch_run_input",
            lambda: seal_inputs.dispatch_run_parties([(runs[0][0], str(runs[0][1])), runs[1]]))
    for content in (digest, digest.removeprefix("sha256:"), f"  {digest.upper()}\n"):
        runs[0][1].write_text(content)
        refused("w2_seal:dispatch_run_precomputed", lambda: seal_inputs.dispatch_run_parties(runs))


def test_links_missing_oversize_and_non_regular_files_are_refused(tmp_path: Path, monkeypatch: Any) -> None:
    root = tmp_path.resolve()
    runs = _runs(root)
    target = runs[0][1]
    link = root / "link.json"
    link.symlink_to(target)
    refused("w2_seal:custody_file_path", lambda: seal_inputs.dispatch_run_parties([(runs[0][0], link), *runs[1:]]))
    (root / "real").mkdir()
    (root / "real" / "run.json").write_bytes(target.read_bytes())
    (root / "parent").symlink_to(root / "real")
    refused("w2_seal:custody_file_path",
            lambda: seal_inputs.dispatch_run_parties([(runs[0][0], root / "parent" / "run.json"), runs[1]]))
    refused("w2_seal:custody_file_path",
            lambda: seal_inputs.dispatch_run_parties([(runs[0][0], root / "real" / ".." / "real" / "run.json"),
                                                      runs[1]]))
    refused("w2_seal:custody_file_path",
            lambda: seal_inputs.dispatch_run_parties([(runs[0][0], Path("relative.json")), runs[1]]))
    refused("w2_seal:custody_file", lambda: seal_inputs.dispatch_run_parties([(runs[0][0], root / "absent"), runs[1]]))
    refused("w2_seal:custody_file", lambda: seal_inputs.dispatch_run_parties([(runs[0][0], root / "real"), runs[1]]))
    monkeypatch.setattr(seal_inputs, "MAX_RUN_RECORD_BYTES", len(target.read_bytes()) - 1)
    refused("w2_seal:custody_file", lambda: seal_inputs.dispatch_run_parties(runs))
    monkeypatch.setattr(seal_inputs, "MAX_RUN_RECORD_BYTES", len(target.read_bytes()))
    assert len(seal_inputs.dispatch_run_parties(runs)) == 6
    fifo = root / "fifo"
    os.mkfifo(fifo)
    refused("w2_seal:custody_file", lambda: seal_inputs.read_custody_file(fifo, 1024))


def test_member_journals_must_name_exactly_the_council(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    council = {"first": "generated-model-1 high", "second": "generated-model-2 high", "third": "generated-model-3 high"}
    journals = []
    for name in council:
        (root / name).write_text(f"generated journal {name}")
        journals.append((name, root / name))
    members = seal_inputs.member_journals(journals, council)
    assert members == {name: {"model_effort": council[name], "journal_sha256": sha(f"generated journal {name}".encode())}
                       for name in sorted(council)}
    refused("w2_seal:member_journals", lambda: seal_inputs.member_journals(journals[:2], council))
    refused("w2_seal:member_journals", lambda: seal_inputs.member_journals([*journals, journals[0]], council))
    refused("w2_seal:member_journals",
            lambda: seal_inputs.member_journals([*journals[:2], ("other", root / "third")], council))


def _destinations() -> dict[tuple[str, int], str]:
    return {(arm, generation): sha(f"{arm}/{generation}".encode())
            for arm, generation in product(W3_DEFAULT_ARMS, (1, 2))}


def test_destinations_parse_and_digest_under_the_freeze_rule() -> None:
    destinations = _destinations()
    rows = sorted([arm, generation, value] for (arm, generation), value in destinations.items())
    raw = canon({"schema": "cloe-w2-matched-destinations-v1", "destinations": rows})
    assert seal_inputs.read_destinations(raw) == destinations
    rule = sorted((arm, generation, value) for (arm, generation), value in destinations.items())
    expected = "sha256:" + hashlib.sha256(json.dumps(rule, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert seal_inputs.destinations_sha256(destinations) == expected
    for edited in (rows[:-1], [*rows[1:], rows[0]], [*rows[:-1], [rows[-1][0], rows[-1][1], rows[0][2]]],
                   [*rows[:-1], [rows[-1][0], "2", rows[-1][2]]], [*rows[:-1], [rows[-1][0], 3, rows[-1][2]]]):
        refused("w2_seal:destinations", lambda edited=edited: seal_inputs.read_destinations(
            canon({"schema": "cloe-w2-matched-destinations-v1", "destinations": edited})))
    refused("w2_seal:destinations", lambda: seal_inputs.read_destinations(raw + b"\n"))


def test_step_receipts_have_fixed_outputs_and_name_the_live_checkout() -> None:
    outputs = {"destinations_sha256": sha(b"generated destinations")}
    raw = seal_inputs.step_receipt("setup", "1" * 40, "2" * 40, CLOSURE, outputs)
    assert raw == canon({"schema": "cloe-w2-matched-step-receipt-v1", "step": "setup", "commit": "1" * 40,
                         "tree": "2" * 40, "closure_sha256": CLOSURE, "outputs": outputs})
    live = {"commit": "1" * 40, "tree": "2" * 40, "closure": CLOSURE}
    assert seal_inputs.read_step_receipt(raw, "setup", **live) == outputs
    refused("w2_seal:receipt", lambda: seal_inputs.read_step_receipt(raw, "witness", **live))
    refused("w2_seal:receipt_checkout", lambda: seal_inputs.read_step_receipt(raw, "setup", **(live | {"commit": "3" * 40})))
    refused("w2_seal:receipt_checkout", lambda: seal_inputs.read_step_receipt(raw, "setup", **(live | {"tree": "3" * 40})))
    refused("w2_seal:receipt_closure", lambda: seal_inputs.read_step_receipt(raw, "setup", **(live | {"closure": sha(b"x")})))
    refused("w2_seal:receipt_outputs", lambda: seal_inputs.step_receipt("setup", "1" * 40, "2" * 40, CLOSURE, {}))
    assert set(seal_inputs.STEP_OUTPUTS) == {"catalog", "setup", "witness"}


def test_the_closure_digests_are_the_live_matched_closure() -> None:
    digests = seal_inputs.closure_digests(seal_inputs.REPO)
    assert digests == source_digests(matched_closure(seal_inputs.REPO))
    assert "tools/retrieval_evaluation_w2_cohort.py" in digests
    assert seal_inputs.closure_sha256(digests) == sha(canon(digests))


def _git(repo: Path, *args: str) -> str:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(("git", "-C", str(repo), "-c", "user.name=generated", "-c", "user.email=generated@invalid",
                           "-c", "commit.gpgsign=false", *args), check=True, capture_output=True,
                          env=environment).stdout.decode()


def test_the_checkout_identity_is_the_clean_head_and_tree(tmp_path: Path) -> None:
    repo = tmp_path.resolve() / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "generated.txt").write_text("generated\n")
    _git(repo, "add", "generated.txt")
    _git(repo, "commit", "-q", "-m", "generated")
    assert seal_inputs.checkout_identity(repo) == (_git(repo, "rev-parse", "HEAD").strip(),
                                                   _git(repo, "rev-parse", "HEAD^{tree}").strip())
    (repo / "untracked.txt").write_text("generated\n")
    refused("w2_seal:checkout_dirty", lambda: seal_inputs.checkout_identity(repo))
    refused("w2_seal:checkout", lambda: seal_inputs.checkout_identity(tmp_path.resolve() / "absent"))
    assert seal_inputs.REPO == Path(seal_inputs.__file__).resolve().parents[1]

