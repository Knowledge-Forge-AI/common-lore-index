"""Measurement guest P of the W5 preflight diagnostic: its container entry (ADR 0244; recovery spec 5.1, G.10 R1).

P runs twice, as two one-use containers from one profile and one capsule:

- **requests**: bind the publications under P's own login, prepare the public text, build R_D and R_Q with
  ``build_split_requests`` and write them with ``admission-identities.json``;
- **measure**: rebuild R_D and R_Q the same way, require their SHA-256 digests to equal the two the controller
  hashed and wrote into the stage input, read the two verifier outputs, build the fit with ``fit_from_outputs``,
  attest the baselines and write the section 5.3 measurement.

P decodes the cases (``load_matched_input``), as the rank guest does. It binds its ``MatchedPostgres`` without the
study catalog, with a vector-generation reader that returns none, and reads the canonical publication through the
tracked ``RankPublicationObserver`` bound to its own login and configuration digest, which issues no ``SET ROLE``
(spec 5.1, G.10 reading R2). It never parses a worker response, calls an executor or ``MatchedPostgres.query``.

The closed stage input is ``w5_preflight_diagnostic_inputs``'s: every value in it is the controller's own.

W5REC-R13: both stages build their private marker scope under the run's one ``privacy_scope_id`` from that input
(``measurement_scope``), so the descriptor identities, document record ids and representation report identity, and
with them R_D and R_Q, are the same bytes in both processes. Within each process the scope object is still the one
``measured_public_text`` and ``build_split_requests`` bind by identity.
"""

from collections.abc import Mapping, Sequence
import dataclasses
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from typing import Any

from common_lore_index.ops.config_local import build_local_sqlite_config_from_payload, load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from retrieval_body_study_files import publish_member, read_member
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_semantic_provenance import AcceptedStoreReadback, verify_publication_provenance_from_adapter
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_baselines import attest_matched_baselines
from retrieval_w5_matched_inputs import InputCommitment, load_matched_input, require_match
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from retrieval_w5_matched_observer import config_bytes
from retrieval_w5_matched_postgres import bind_matched_postgres
from retrieval_w5_matched_publications import bind_matched_provisioning, read_native_capture
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication
from w5_preflight_diagnostic_exchange import read_verifier_output
from w5_preflight_diagnostic_identities import MEMBER as IDENTITIES_MEMBER
from w5_preflight_diagnostic_identities import encode_admission_identities
from w5_preflight_diagnostic_inputs import (
    INPUT_LIMIT, INPUT_MEMBER, MEASUREMENT_LOGIN, MEASUREMENT_MEMBER, MODES, REQUEST_MEMBERS, STAGES, VERIFIER_MEMBERS,
    read_measurement_input,
)
from w5_preflight_diagnostic_measurement import fit_from_outputs, measure
from w5_preflight_diagnostic_output import canonical
from w5_preflight_diagnostic_requests import build_split_requests, measured_public_text
from w5_publication_controls_binding import measure_sqlite_route
from w5_publication_policy_loader import load_publication_policy
from w5_publication_route_loader import RECIPE_MEMBER, SQLITE_CONFIG_MEMBER
from w5_retained_publication_runtime import (
    PublicationRecipe, RankPublicationObserver, bind_retained_sqlite, retained_inputs,
)

CONTROL_LIMIT = 256 * 1024
REQUEST_LIMIT = 4 * 1024 * 1024
ROOTS = {"controls": Path("/controls"), "evaluator": Path("/evaluator"), "publications": Path("/publications"),
         "postgres_config": Path("/postgres-config"), "input": Path("/input"), "output": Path("/output"),
         "scratch": Path("/scratch")}


def _route(controls: Path, publications: Path, publication: Mapping[str, str]) -> tuple[PublicationRecipe, Any]:
    """``load_publication_route``'s reads (``w5_publication_route_loader.py:26-44``), pinned by the stage input."""
    recipe_raw = read_member(controls, RECIPE_MEMBER, max_bytes=CONTROL_LIMIT,
                             expected_sha256="sha256:" + publication["recipe_sha256"])
    row = strict_json(recipe_raw, maximum_bytes=CONTROL_LIMIT)
    require_match(type(row) is dict and canonical_bytes(row) == recipe_raw, "w5_diagnostic_publication_recipe")
    recipe = PublicationRecipe(**row)
    config_raw = read_member(controls, SQLITE_CONFIG_MEMBER, max_bytes=CONTROL_LIMIT,
                             expected_sha256="sha256:" + publication["sqlite_config_sha256"])
    payload = strict_json(config_raw, maximum_bytes=CONTROL_LIMIT)
    require_match(type(payload) is dict and canonical_bytes(payload) == config_raw, "w5_diagnostic_publication_sqlite")
    config = build_local_sqlite_config_from_payload(
        payload, config_path=str(controls / SQLITE_CONFIG_MEMBER), config_home=str(publications / "sqlite-local"),
        config_files=(SQLITE_CONFIG_MEMBER,),
    )
    require_match(measure_sqlite_route(config, recipe.sqlite_graph, publications) == publication["sqlite_route_sha256"],
                  "w5_diagnostic_publication_sqlite")
    return recipe, config


def measurement_scope(stage_input: Mapping[str, Any]) -> PrivateMarkerScope:
    """The stage's scope: the input's markers, under the run's privacy scope id the controller minted (W5REC-R13).

    ``replace`` re-runs ``__post_init__`` (token and id pattern) and keeps the token, the sorted unique markers and
    their private digest, so the scope still passes ``require_scope``.
    """
    return dataclasses.replace(PrivateMarkerScope.create(tuple(stage_input["private_markers"])),
                               scope_id=stage_input["privacy_scope_id"])


def run_stage(stage_input: Mapping[str, Any], roots: Mapping[str, Path]) -> dict[str, bytes]:
    """One stage of P on its mounts; returns ``{output member: bytes}``."""
    commitment = InputCommitment(**stage_input["input_commitment"])
    publication = stage_input["publication"]
    controls, publications = roots["controls"], roots["publications"]
    inputs = load_matched_input(roots["evaluator"], EVALUATOR_MEMBER, commitment)
    recipe, sqlite_config = _route(controls, publications, publication)
    policy = load_publication_policy(controls, publication["policy_sha256"])
    config = load_graph_registry_config_home(roots["postgres_config"])
    require_match(type(config) is OpsConfig and config_bytes(config) == "sha256:" + stage_input["authority_sha256"],
                  "w5_diagnostic_measurement_authority")
    assert type(config) is OpsConfig
    observer = RankPublicationObserver(PostgresAuthority(stage_input["authority_sha256"], MEASUREMENT_LOGIN))
    scope = measurement_scope(stage_input)
    profile = "sha256:" + stage_input["artifact_profile_sha256"]
    with TemporaryDirectory(prefix="diagnostic-", dir=roots["scratch"]) as directory:
        work = Path(directory)
        sqlite_spool, pg_spool = work / "sqlite-spool", work / "postgres-spool"
        for spool in (sqlite_spool, pg_spool):
            spool.mkdir(mode=0o700)
        sqlite, projection = bind_retained_sqlite(
            recipe, approved_recipe_sha256=publication["recipe_sha256"], config=sqlite_config,
            publication_root=publications, spool=sqlite_spool, policy=policy,
        )
        view = materialize_native_search_view(
            work / "native", manifest=projection.manifest, bundle=projection.bundle, store=projection.store,
            policy=policy, selected_aliases=inputs.public_bindings, include_extracted_metadata_for_non_body=False,
        )

        def readback() -> AcceptedStoreReadback:
            accepted, receipt, mapping = read_postgres_matched_accepted_publication(
                config, recipe.postgres_graph, observer=observer)
            retained = retained_inputs(publications / "postgres-attempts", pg_spool, accepted, receipt,
                                       recipe.postgres_result_sha256)
            return AcceptedStoreReadback(recipe.postgres_graph, str(accepted.repository_id), "postgresql", mapping,
                                         receipt, retained)

        pin = verify_publication_provenance_from_adapter(readback, policy=policy)
        postgres = bind_matched_postgres(config, pin=pin, policy=policy, read_vector_generation=lambda: None)
        sources = {
            "sqlite": sqlite, "postgres": pin, "sqlite_policy": policy, "postgres_policy": policy,
            "expected_policy_sha256": publication["policy_sha256"],
            "read_sqlite_capture": lambda: read_native_capture(view, sqlite, policy), "read_postgres_capture": postgres,
        }
        capture = bind_matched_provisioning(inputs, **sources)
        preparation, text = measured_public_text(config, pin=pin, observer=observer, readback_adapter=readback,
                                                 policy=policy, scope=scope)
        attempts = stage_input["attempt_ids"]
        split = build_split_requests(capture, preparation, scope=scope, document_attempt_id=attempts["document"],
                                     query_attempt_id=attempts["query"], plan_sha256=stage_input["plan_sha256"],
                                     artifact_profile_identity=profile)
        if stage_input["stage"] == "requests":
            identities = encode_admission_identities(document=split.document, query=split.query,
                                                     artifact_profile_sha256=stage_input["artifact_profile_sha256"])
            return {REQUEST_MEMBERS["document"]: split.document, REQUEST_MEMBERS["query"]: split.query,
                    IDENTITIES_MEMBER: identities}
        require_match({mode: sha256(raw).hexdigest() for mode, raw in (("document", split.document),
                                                                        ("query", split.query))}
                      == stage_input["request_sha256"], "w5_diagnostic_measurement_requests")
        outputs = {mode: read_verifier_output(read_member(roots["input"], VERIFIER_MEMBERS[mode],
                                                          max_bytes=REQUEST_LIMIT), mode=mode) for mode in MODES}
        pair = capture._pair
        readiness = attest_matched_baselines(pair, view, postgres)
        fit = fit_from_outputs(pair, postgres, preparation, split, outputs["document"], outputs["query"],
                               baseline_readiness=readiness, plan_sha256=stage_input["plan_sha256"],
                               artifact_profile_identity=profile)
        result = measure(pair, fit, baseline_readiness=readiness, postgres=postgres,
                         plan_sha256=stage_input["plan_sha256"], requests=split, preparation=preparation, text=text)
        return {MEASUREMENT_MEMBER: canonical(result)}


def main(argv: Sequence[str] | None = None) -> int:
    """Container entry: ``<stage>``; reads ``/input`` and writes only ``/output``."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    require_match(len(arguments) == 1 and arguments[0] in STAGES, "w5_diagnostic_measurement_stage")
    stage_input = read_measurement_input(read_member(ROOTS["input"], INPUT_MEMBER, max_bytes=INPUT_LIMIT))
    require_match(stage_input["stage"] == arguments[0], "w5_diagnostic_measurement_stage")
    for name, raw in run_stage(stage_input, ROOTS).items():
        publish_member(ROOTS["output"], name, raw)
    return 0


if __name__ == "__main__":  # pragma: no cover - container entry
    raise SystemExit(main())
