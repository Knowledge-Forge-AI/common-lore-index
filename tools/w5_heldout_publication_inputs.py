"""Pin the held-out publication recipe's inputs and deterministic parameters, never its run outputs (D1).

The published ``publication-recipe.json`` names per-run results: the retained PostgreSQL ``portable-result.json``
carries a random ``direct-<token>`` job id, so its digest cannot be known before the run. A v2 reviewed envelope
therefore pins ``publication_inputs``: the digest of one canonical record over the sealed cohort commitment
(``input_commitment``, the same value as the envelope's own ``input_commitment`` pin, repeated so that this one
record is the whole recipe input and can be recomputed alone), the fixed body identity, both recipe graphs, the
fixed projection parameters and the program digests of the publication chain listed in ``PUBLICATION_PROGRAM``.

The projection profile's full bytes depend on the alias names in the sealed ``cohort.json`` binding policy, so
they are not pinned here: the program digests cover their derivation, and ``check_published_files`` checks the
fixed parameters the published profile must carry. The per-run recipe, profile, catalog and SQLite digests are
reported in the rank observation and bound by the maintainer-approved rank plan.

Limit: ``PUBLICATION_PROGRAM`` names the publication chain's own modules, not their transitive imports; the
envelope's ``commit`` and ``tree`` pins cover the rest of the checkout.
Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Mapping
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_heldout_rank_disclosure import read_recipe
from w5_heldout_study_inputs import HELDOUT_BODY_IDENTITY, HELDOUT_GRAPH, heldout_projection_policy
from w5_retained_publication_runtime import PublicationRecipe

PUBLICATION_INPUTS_SCHEMA = "cloe-w5-heldout-publication-inputs-v1"
PUBLICATION_PROGRAM = (
    "tools/w5_heldout_catalog_publisher.py",
    "tools/w5_heldout_publisher_child.py",
    "tools/w5_heldout_study_inputs.py",
    "tools/w5_study_publication_producer.py",
    "tools/w5_study_publication_readers.py",
    "tools/w5_study_catalog_producer.py",
    "tools/w5_generated_publication_staging.py",
    "tools/w5_generated_publication_controls.py",
    "tools/w5_generated_role_config.py",
    "tools/w5_generated_postgres_publication.py",
    "tools/w5_generated_postgres_launch.py",
)
# The profile parameters that do not depend on the sealed aliases.
PROJECTION_LIMITS = ("policy_version", "max_chunk_lines", "max_chunk_bytes", "max_projected_file_bytes",
                     "max_input_artifact_bytes", "max_aggregate_input_bytes", "max_projected_files")
_PROGRAM_LIMIT = 256 * 1024
_FILE_LIMIT = 256 * 1024


def require_recipe_graphs(recipe: PublicationRecipe, record: Mapping[str, Any], code: str) -> None:
    """The per-run recipe must name exactly the pinned graphs; its result digests are bound by the rank plan."""
    graphs = record["recipe_graphs"]
    require_match(type(recipe) is PublicationRecipe
                  and (recipe.sqlite_graph, recipe.postgres_graph) == (graphs["sqlite"], graphs["postgres"]), code)


def projection_limits() -> dict[str, Any]:
    """The fixed profile parameters of the held-out recipe; placeholder aliases never reach the record."""
    policy, _bindings = heldout_projection_policy(("public-a", "public-b"), ("denied-a", "denied-b"))
    profile = policy.to_dict() | {"max_projected_files": policy.max_projected_files}
    return {name: profile[name] for name in PROJECTION_LIMITS}


def read_publication_program(repo: Path) -> Mapping[str, str]:
    """``{member: sha256}`` for the publication chain at ``repo``; each member is read once, bounded."""
    require_match(isinstance(repo, Path) and repo.is_absolute(), "w5_heldout_publication_program")
    program = {}
    for member in PUBLICATION_PROGRAM:
        try:
            raw = read_member(repo, member, max_bytes=_PROGRAM_LIMIT)
        except (OSError, ValueError):
            require_match(False, "w5_heldout_publication_program")
            raise AssertionError("unreachable") from None
        program[member] = sha256(raw).hexdigest()
    return MappingProxyType(program)


def publication_inputs_record(commitment: InputCommitment, program: Mapping[str, str]) -> dict[str, Any]:
    """The canonical record the envelope's ``publication_inputs`` pin digests."""
    require_match(type(commitment) is InputCommitment and isinstance(program, Mapping)
                  and tuple(program) == PUBLICATION_PROGRAM, "w5_heldout_publication_inputs")
    return {
        "schema": PUBLICATION_INPUTS_SCHEMA,
        "input_commitment": digest_json(asdict(commitment)),
        "body_identity": asdict(HELDOUT_BODY_IDENTITY),
        "recipe_graphs": {"sqlite": HELDOUT_GRAPH, "postgres": HELDOUT_GRAPH},
        "projection_limits": projection_limits(),
        "program": {member: digest_value(program[member]) for member in PUBLICATION_PROGRAM},
    }


def publication_inputs_sha256(commitment: InputCommitment, program: Mapping[str, str]) -> str:
    """``sha256:``-prefixed, as the envelope pins it."""
    return digest_json(publication_inputs_record(commitment, program))


def check_published_files(files, record: Mapping[str, Any]) -> PublicationRecipe:
    """Require the published recipe and profile to carry the pinned graphs and fixed projection parameters."""
    try:
        recipe = read_recipe(files.recipe)
    except ValueError:
        require_match(False, "w5_heldout_publication_inputs_recipe")
        raise AssertionError("unreachable") from None
    require_recipe_graphs(recipe, record, "w5_heldout_publication_inputs_recipe")
    try:
        profile = strict_json(files.profile, maximum_bytes=_FILE_LIMIT)
    except ValueError:
        require_match(False, "w5_heldout_publication_inputs_profile")
        raise AssertionError("unreachable") from None
    require_match(type(profile) is dict and files.profile == canonical_bytes(profile)
                  and profile.get("graph_id") == record["recipe_graphs"]["sqlite"]
                  and all(profile.get(name) == value for name, value in record["projection_limits"].items()),
                  "w5_heldout_publication_inputs_profile")
    return recipe
