"""Execute mixed-v1 store requests through the same bindings used for admission."""

from dataclasses import dataclass, field
from pathlib import Path

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.projection_build import CapturedTextProjection
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_graph import execute_graph_baseline_task
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_store_destination import MixedStoreDestination, resolve_mixed_store_destination
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import require


@dataclass(frozen=True, slots=True)
class MixedStoreRoute:
    """One independently pinned store and the exact adapter inputs for an arm."""

    arm: str
    pin: VerifiedPublicationPin = field(repr=False)
    home: Path = field(repr=False)
    psql_command: str = field(default="psql", repr=False)
    projection: CapturedTextProjection | None = field(default=None, repr=False)
    expected_projection_sha256: str | None = None

    def destination(self, generation: int) -> MixedStoreDestination:
        config = None
        if self.arm == "postgres_native_fts:postgresql":
            loaded = load_graph_registry_config_home(self.home)
            require(isinstance(loaded, OpsConfig), "mixed_store_route:postgresql_config")
            assert isinstance(loaded, OpsConfig)
            config = loaded
        return resolve_mixed_store_destination(
            self.arm, generation, self.pin,
            projection=self.projection, expected_projection_sha256=self.expected_projection_sha256,
            lexical_config=config,
        )

    def execute(self, request: MixedExecutionRequest) -> TaskOutcome:
        """Check the live destination before giving the request to its bound adapter."""
        require(request.arm == self.arm and request.graph_id == self.pin.graph_id, "mixed_store_route:request")
        destination = self.destination(request.generation)
        require(request.destination_sha256 == destination.sha256, "mixed_store_route:destination_changed")
        if self.arm.startswith("current_graph_baseline:"):
            return execute_graph_baseline_task(
                request, self.home, psql_command=self.psql_command, expected_pin=self.pin,
            )
        if self.arm.startswith("captured_projection_reference:"):
            assert self.projection is not None
            return execute_projection_reference_task(
                request, self.projection, current_accepted=destination.accepted_reference,
            )
        return execute_postgres_native_fts_task(
            request, self.home, expected_publication=destination.accepted_reference,
            expected_lexical_generation_id=destination.lexical_generation_id,
        )
