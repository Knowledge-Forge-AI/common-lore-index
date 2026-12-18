"""W5REC-R7: the generated below-floor cohort, the two allowed qualification cohorts and the expected plan digest.

W5 recovery spec sections 8.3 and 9 item 11. The floor cohort differs from the native qualification cohort only in
one public, gold-free file that the product chunker splits into exactly two lexical entries (``F5``); the authority
accepts exactly these two cohorts; the inner module's expected-field rules; and the plan's optional
``expected_measurement_sha256`` reaches the issued ``rank-plan.json`` only when given.

W5REC-R10 (ruling N10-2): the floor file is now 81 ASCII lines, and one test proves through the product's
descriptor path that every semantic record and fusion query is at most 400 tokens, so ``F8`` cannot fire.
No exact token-count test exists: ``tokenizers`` is not installed in the test environment and the pinned model's
``tokenizer.json`` is not available to tests.
"""

import ast
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tarfile

import pytest

from common_lore_index.retrieval.lexical_policy import PRODUCTION_MAX_CHUNK_BYTES, PRODUCTION_MAX_CHUNK_LINES
from common_lore_index.retrieval.projection_chunks import build_file_chunks
from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from w5_generated_floor_cohort import (
    FLOOR_CONDITIONS, FLOOR_FILE, FLOOR_LINES, FLOOR_QUALIFICATION_COHORT, _archives, archives_commitment,
    floor_file_bytes, floor_qualification_commitment, make_floor_qualification_archives,
)
from w5_generated_role_config import RoleConfiguration
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_role_staging import ObservedGuestOwnership, ReleaseInputs, stage_heldout_rank
from w5_native_control_issuer import RoleProgram
from w5_native_qualification_authority import (
    generated_qualification_commitments, native_qualification_commitment, qualification_archives,
    require_native_qualification_commitment,
)
import w5_native_qualification_floor as host_floor
from w5_native_qualification_inner import expected_qualification
from w5_native_qualification_stage_frames import RANK_TERMINAL_WITNESS
from w5_native_rank_exit_witness import WITNESS_SCHEMA
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
from w5_synthetic_matched_archives import NATIVE_QUALIFICATION_COHORT, _source, make_native_qualification_archives


def _chunks(archives) -> dict[str, int]:
    """Lexical entries per population file under the production chunk limits; only multi-entry files are returned."""
    counts = {}
    for name, raw in archives.evaluator.items():
        if name.startswith("population/"):
            chunks = build_file_chunks(
                file_projection_id="generated", binding_id=name.split("/")[1], source_relative_path=name,
                normalized_text=raw.decode(), artifact_privacy="public", policy_digest="generated",
                publication_bundle_id="generated", max_chunk_lines=PRODUCTION_MAX_CHUNK_LINES,
                max_chunk_bytes=PRODUCTION_MAX_CHUNK_BYTES)
            if len(chunks) != 1:
                counts[name] = len(chunks)
    return counts


def test_the_parameterized_builder_rebuilds_the_native_cohort_byte_for_byte() -> None:
    native = make_native_qualification_archives()
    rebuilt = _archives(NATIVE_QUALIFICATION_COHORT, _source)
    assert rebuilt.evaluator == native.evaluator and rebuilt.grader == native.grader
    assert archives_commitment(native) == native_qualification_commitment()


def test_the_floor_cohort_differs_only_in_one_public_file_and_the_digests_over_it() -> None:
    native, floor = make_native_qualification_archives(), make_floor_qualification_archives()
    member = "population/{}/{}".format(*FLOOR_FILE)
    assert set(native.evaluator) == set(floor.evaluator) and set(native.grader) == set(floor.grader)
    assert {name for name in native.evaluator if native.evaluator[name] != floor.evaluator[name]} == {
        "cohort.json", "source-frame.json", member}
    assert floor.evaluator[member] == floor_file_bytes()
    # The file is public and carries no gold: the cases, plans and schedule are the native ones.
    assert json.loads(floor.evaluator["cohort.json"])["binding_policy"][FLOOR_FILE[0]] == "public-dev"
    golds = {(gold["binding"], gold["path"]) for row in json.loads(native.grader["golds.json"]) for gold in row["golds"]}
    assert golds and FLOOR_FILE not in golds and floor.grader["golds.json"] == native.grader["golds.json"]
    for name in ("cases.json", "native-plans.json", "lexical-plans.json", "schedule.json"):
        assert floor.evaluator[name] == native.evaluator[name]
    frame = {(row["binding"], row["path"]): row for row in json.loads(floor.evaluator["source-frame.json"])["files"]}
    assert frame[FLOOR_FILE]["sha256"] == sha256(floor_file_bytes()).hexdigest()
    assert frame[FLOOR_FILE]["bytes"] == len(floor_file_bytes())
    commitment = floor_qualification_commitment()
    assert commitment.cohort == FLOOR_QUALIFICATION_COHORT and commitment.cases_sha256 == (
        native_qualification_commitment().cases_sha256)
    assert commitment.evaluation_sha256 != native_qualification_commitment().evaluation_sha256


def test_the_product_chunker_projects_exactly_one_two_entry_file_only_in_the_floor_cohort() -> None:
    assert _chunks(make_native_qualification_archives()) == {}
    member = "population/{}/{}".format(*FLOOR_FILE)
    assert _chunks(make_floor_qualification_archives()) == {member: 2}
    raw = floor_file_bytes()
    assert raw.isascii() and len(raw.decode().splitlines()) == FLOOR_LINES == 81
    defined = [node.name for node in ast.walk(ast.parse(raw)) if isinstance(node, ast.FunctionDef)]
    assert defined == ["canopy_{}".format(FLOOR_FILE[1].removeprefix("specimen_").removesuffix(".py"))]
    chunks = build_file_chunks(
        file_projection_id="generated", binding_id=FLOOR_FILE[0], source_relative_path=member,
        normalized_text=raw.decode(), artifact_privacy="public", policy_digest="generated",
        publication_bundle_id="generated", max_chunk_lines=PRODUCTION_MAX_CHUNK_LINES,
        max_chunk_bytes=PRODUCTION_MAX_CHUNK_BYTES)
    assert [(chunk.start_line, chunk.end_line) for chunk in chunks] == [(1, 80), (81, FLOOR_LINES)]
    assert FLOOR_CONDITIONS == ("F5_multi_entry_file",)


def test_every_floor_cohort_semantic_record_is_provably_at_most_400_tokens(tmp_path: Path) -> None:
    """N10-2: every semantic record of every floor-cohort population file, and every fusion query, has
    ``len(model_text) + 2 <= 400``, which bounds its token count by 400 (F8 fires above 512).

    The records are built by the product path: a SQLite publication of the population files, then
    ``prepare_public_text_generation`` (descriptor admission, ``map_excerpt``, ``encode_model_text``) and
    ``matched_document_records``, as ``build_matched_worker_request`` encodes them; each text is re-derived here from
    its descriptor with ``map_excerpt`` and ``encode_model_text``, as ``_require_request_documents`` does. Extraction
    and model text do not depend on the database backend, so PostgreSQL yields the same records. Queries are the
    task clues ``matched_worker_queries`` sends; they are the native cohort's, unchanged.

    Why the bound holds. Assumption, not derived from repository code (no ``tokenizer.json`` is in the repository):
    the pinned ``BAAI/bge-small-en-v1.5`` tokenizer (pinned by the guest retention records) is BERT WordPiece,
    i.e. ``BertNormalizer`` + ``BertPreTokenizer`` + ``WordPiece`` with ``[CLS]``/``[SEP]`` post-processing, applied
    with special tokens and no truncation (``retrieval_semantic_generator_runtime.py``). On ASCII text the
    normalizer (control-character cleaning, lowercasing, accent stripping, padding around CJK characters) never
    lengthens the text. Pre-tokenization splits it into non-empty runs of non-whitespace characters. WordPiece turns
    each run either into pieces of at least one character each or into a single ``[UNK]``. So the token count is at
    most the number of non-whitespace characters plus 2, which is at most ``len(text) + 2``.
    """
    from dataclasses import replace

    from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
    from common_lore_index_test_support.retrieval_body_publication_fixture import (
        BodyStoreFixture, publish_body_fixture, write_body_home,
    )
    from retrieval_public_text_contracts import PrivateMarkerScope
    from retrieval_public_text_excerpt import encode_model_text, map_excerpt
    from retrieval_w5_matched_design import Arm
    from retrieval_w5_matched_inputs import load_matched_input
    from retrieval_w5_matched_publications import refusal_for
    from retrieval_w5_matched_worker_queries import matched_document_records
    from w5_synthetic_matched_archives import EVALUATOR, PUBLIC, synthetic_policy

    archives = make_floor_qualification_archives()
    population = {tuple(name.split("/")[1:]): raw for name, raw in archives.evaluator.items()
                  if name.startswith("population/")}
    assert len(population) == 24 and all(raw.isascii() for raw in population.values())
    for (alias, path), raw in population.items():
        (tmp_path / "source" / alias).mkdir(parents=True, exist_ok=True)
        (tmp_path / "source" / alias / path).write_bytes(raw)
    policy, bindings = synthetic_policy()
    published = {alias: bindings[alias] for alias in PUBLIC}
    public_policy = replace(policy, bindings={key: policy.bindings[key] for key in published.values()})
    identity = make_body_identity()
    home = write_body_home(tmp_path / "sqlite", tmp_path / "source", identity=identity, bindings=published,
                           policy=public_policy)
    scope = PrivateMarkerScope.create(("SYNTHETIC_PRIVATE_MARKER",))
    prepared = BodyStoreFixture(publish_body_fixture(home, identity=identity, policy=policy)).public_text(scope)
    # The file nodes carry no excerpt span on either backend; they yield no semantic record.
    assert {(item.canonical_key, item.reason) for item in prepared.exclusions} == {
        (f"file:{alias}/{path}", "public_text_span_invalid") for alias, path in population}
    alias_of = {binding: alias for alias, binding in published.items()}
    texts, spans = [], set()
    for document, record in zip(prepared.documents, matched_document_records(prepared), strict=True):
        descriptor = document.descriptor
        key = (alias_of[descriptor["source_binding_id"]], descriptor["source_relative_path"])
        span, _ = map_excerpt(population[key], descriptor["start_line"], descriptor["end_line"],
                              projected_raw_line_count=None, private_markers=scope.markers)
        assert span is not None and record.text == document.model_text == encode_model_text(
            descriptor["canonical_key"], descriptor["kind"], descriptor["display_name"], key[1], span.excerpt,
            private_markers=scope.markers)
        spans.add((key, descriptor["start_line"], descriptor["end_line"]))
        texts.append(record.text)
    assert {key for key, _, _ in spans} == set(population) and len(texts) == 48
    assert (FLOOR_FILE, 1, FLOOR_LINES) in spans
    commitment = archives.write(tmp_path / "custody", include_grade=False)
    inputs = load_matched_input(tmp_path / "custody", EVALUATOR, commitment)
    queries = [task.clue for task in inputs.tasks if refusal_for(task, Arm.FUSION) is None]
    assert queries and all(text.isascii() for text in texts + queries)
    longest = max(texts + queries, key=len)
    assert len(longest) + 2 <= 400, (len(longest), longest[:120])


def test_exactly_two_generated_qualification_cohorts_are_accepted() -> None:
    native, floor = generated_qualification_commitments()
    assert (native, floor) == (native_qualification_commitment(), floor_qualification_commitment())
    for commitment in (native, floor):
        require_native_qualification_commitment(commitment)
    for other in (replace(native, frame_sha256="0" * 64), replace(floor, cohort=NATIVE_QUALIFICATION_COHORT),
                  replace(floor, evaluation_sha256=native.evaluation_sha256)):
        with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
            require_native_qualification_commitment(other)
    selected = {digest_json(asdict(commitment)): qualification_archives(digest_json(asdict(commitment)))
                for commitment in (native, floor)}
    (n_commitment, n_make, n_floor), (f_commitment, f_make, f_floor) = selected.values()
    assert (n_commitment, n_floor, f_commitment, f_floor) == (native, False, floor, True)
    assert n_make().evaluator == make_native_qualification_archives().evaluator
    assert f_make().evaluator == make_floor_qualification_archives().evaluator
    for value in (None, "sha256:" + "0" * 64, digest_json(asdict(native)).removeprefix("sha256:")):
        with pytest.raises(ValueError, match="w5_qualification_inner_scope"):
            qualification_archives(value, code="w5_qualification_inner_scope")


def test_the_floor_cohort_stages_its_own_evaluator_and_grader(tmp_path: Path) -> None:
    from w5_generated_role_roots import allocate_generated_role_roots
    from w5_generated_study_inputs import stage_native_qualification_study_inputs

    roles, captured = tmp_path / "roles", tmp_path / "captured"
    for path in (roles, captured):
        path.mkdir(mode=0o700)
    owner = {"guest_uid": os.getuid(), "guest_gid": os.getgid()}
    mounts = allocate_generated_role_roots(roles, **owner)
    inputs, *_ = stage_native_qualification_study_inputs(mounts=mounts, captured=captured,
                                                         make_archives=make_floor_qualification_archives, **owner)
    assert inputs.commitment == floor_qualification_commitment() and len(inputs.files) == 24
    staged = {item.binding + "/" + item.path: item.content for item in inputs.files}
    assert staged["/".join(FLOOR_FILE)] == floor_file_bytes()


@pytest.mark.parametrize(("bundle", "floor", "expected"), (
    ({}, False, None),
    ({"expected_measurement_sha256": "a" * 64}, False, "a" * 64),
    ({"qualification_expected_floor": True}, True, None),
    ({"qualification_failure_point": "before_observer"}, False, None),
))
def test_the_inner_module_accepts_only_consistent_expected_fields(bundle: dict, floor: bool, expected) -> None:
    assert expected_qualification(bundle, floor=floor) == expected


@pytest.mark.parametrize(("bundle", "floor"), (
    ({}, True),
    ({"qualification_expected_floor": True}, False),
    ({"qualification_expected_floor": False}, False),
    ({"qualification_expected_floor": True, "qualification_failure_point": "after_observer"}, True),
    ({"qualification_expected_floor": True, "expected_measurement_sha256": "a" * 64}, True),
    ({"qualification_failure_point": "before_observer", "expected_measurement_sha256": "a" * 64}, False),
    ({"expected_measurement_sha256": "sha256:" + "a" * 64}, False),
    ({"expected_measurement_sha256": "A" * 64}, False),
    ({"expected_measurement_sha256": 7}, False),
))
def test_the_inner_module_refuses_inconsistent_expected_fields(bundle: dict, floor: bool) -> None:
    with pytest.raises(ValueError, match="w5_qualification_inner_expected"):
        expected_qualification(bundle, floor=floor)


def test_the_copied_constants_equal_their_sources() -> None:
    import w5_generated_floor_cohort as cohort
    assert host_floor.FLOOR_CONDITIONS == cohort.FLOOR_CONDITIONS
    assert RANK_TERMINAL_WITNESS == WITNESS_SCHEMA


# The expected plan digest: the real issuer behind the real staging, as w5_heldout_rank_plan's test drives it.

_BOOTSTRAP = (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
_MANIFEST = b'{"fixture/rank.py":"sha256:' + b"1" * 64 + b'"}'
_OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))


def _issue(tmp_path: Path, **expected):
    tmp_path.mkdir(exist_ok=True)
    source = "sha256:" + sha256(_MANIFEST).hexdigest()
    template = role_command_template(role="rank", bootstrap=_BOOTSTRAP, bootstrap_sha256=sha256(_BOOTSTRAP).hexdigest(),
                                     source_sha256=source, policy_sha256="0" * 64, mode="held_out",
                                     credential="pgpass.secret")
    world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                  envelope_pins={"rank_source": source,
                                 "rank_command_shape": reviewed_command_shape_sha256(template, "rank")}).authorize()
    prepared = prepare_primary(world.ledger, decision_raw=world.decision, expected_decision=digest_bytes(world.decision),
                               runtime_envelope=world.envelope, review_receipt=world.review,
                               expected_cohort=world.cohort, source=world.source)
    members = (("body.cloe.toml", "e" * 64),)
    roles = {"rank": RoleConfiguration(PostgresAuthority(sha256(canonical_bytes(members)).hexdigest(), "cloe_w5_rank"),
                                       "e" * 64, "9" * 64),
             "grade": RoleConfiguration(PostgresAuthority("8" * 64, "cloe_w5_grade"), "7" * 64, "6" * 64)}
    witness = world.witness
    release = ReleaseInputs(witness.runtime_archive_sha256, world.split.release_artifact_sha256,
                            witness.worker_source_sha256, witness.artifact_profile_sha256, witness.requirements_sha256)
    controls = world.mounts["rank"]["/controls"]
    os.chown(controls, os.getuid(), os.getgid())
    controls.chmod(0o700)
    (controls / "role-source-manifest.json").write_bytes(_MANIFEST)
    plan, _ = stage_heldout_rank(
        mounts=world.mounts, commitment=world.commitment, database_roles=roles, files=published_files(),
        program=RoleProgram(_BOOTSTRAP, sha256(_MANIFEST).hexdigest()), owners=_OWNERS, release=release,
        prepared_primary=prepared, guest_uid=os.getuid(), guest_gid=os.getgid(), **expected)
    return plan, (controls / "rank-plan.json").read_bytes()


def test_the_expected_measurement_reaches_the_issued_rank_plan_only_when_given(tmp_path: Path) -> None:
    plain, plain_raw = _issue(tmp_path / "plain")
    measured, measured_raw = _issue(tmp_path / "measured", expected_measurement_sha256="5" * 64)
    assert plain.expected_measurement_sha256 is None and json.loads(plain_raw)["expected_measurement_sha256"] is None
    assert measured.expected_measurement_sha256 == "5" * 64
    assert json.loads(measured_raw)["expected_measurement_sha256"] == "5" * 64
    # The published plan is the issued plan, and its identity covers the new value.
    assert measured_raw == canonical_bytes(asdict(measured)) and plain_raw == canonical_bytes(asdict(plain))
    assert measured.identity() != replace(measured, expected_measurement_sha256=None).identity()


@pytest.mark.parametrize("value", ("sha256:" + "5" * 64, "5" * 63, "G" * 64))
def test_a_malformed_expected_measurement_is_refused_before_any_control_is_published(tmp_path: Path, value) -> None:
    with pytest.raises(ValueError):
        _issue(tmp_path, expected_measurement_sha256=value)
    assert not list((tmp_path / "w").rglob("rank-plan.json"))


def test_the_floor_archive_member_is_the_tar_member(tmp_path: Path) -> None:
    from w5_synthetic_matched_archives import synthetic_tar
    with tarfile.open(fileobj=io.BytesIO(synthetic_tar(make_floor_qualification_archives().evaluator))) as archive:
        member = archive.extractfile("population/{}/{}".format(*FLOOR_FILE))
        assert member is not None and member.read() == floor_file_bytes()
