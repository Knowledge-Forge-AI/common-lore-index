"""Pinned item 6 allowances of the W5 carry-forward check (W5 recovery spec section 8.1, item 6; section 3.1).

R8 sets these constants; nothing derives them from the diff. The JSON report prints them for the O2 review. Paths
are statement index paths: at the module and class level one index; inside an opened function the path continues
through compound statements (``body``, ``orelse``, ``finalbody``, ``handlers``) as in R2's allowance test
(``retrieval_w5_matched_launch_allowance.unit.test.py``), whose ``run_matched_ranking`` positions these repeat.
A pinned text is the ``ast.unparse`` of the H statement, used wherever the spec states the change exactly; the
``run_matched_ranking`` statements are left to the section 3.1 rule check, which is what the spec states for them.
"""

from types import MappingProxyType as _Map

from w5_recovery_carry_forward_ast import Scope

ATTEMPT = "tools/retrieval_w5_matched_attempt.py"
LAUNCH = "tools/retrieval_w5_matched_launch.py"
FLOOR = "tools/retrieval_w5_matched_floor.py"
RANK_WORKER = "tools/w5_native_rank_worker.py"
FLOOR_MODULE = "retrieval_w5_matched_floor"

_IDENTITY_BRANCH = (
    "if self.expected_measurement_sha256 is None:\n"
    "    del plan['expected_measurement_sha256']\n"
    "else:\n"
    "    require_match(self.split_runtime is not None and self.mode == 'held_out', 'launch_measurement_scope')\n"
    "    digest_value(self.expected_measurement_sha256)\n"
    "    schema = 'cloe-w5-matched-launch-v5'"
)
# The run_matched_ranking allowance (spec section 3.1): inserted by H path, replaced by 43d6659c path -> H path.
RANKING_INITIALIZER = (17,)
RANKING_GATE_WHILE = (17, "body", 6, "body", 13, "body", 0)
RANKING_STATUS_MAPPING = (17, "body", 7)
RANKING_CLEANUP_OVERRIDE = (17, "finalbody", 0, "body", 1)
RANKING_PUBLISH = (17, "finalbody", 4)
RANKING_SCOPE = Scope(
    inserted=_Map({RANKING_INITIALIZER: None, (18, "body", 6, "body", 13, "body", 0): None,
                   (18, "body", 6, "body", 13, "body", 1): None}),
    replaced=_Map({
        RANKING_GATE_WHILE: ((18, "body", 6, "body", 13, "body", 2), None),
        RANKING_STATUS_MAPPING: ((18, "body", 7), None),
        RANKING_CLEANUP_OVERRIDE: ((18, "finalbody", 0, "body", 1), None),
        RANKING_PUBLISH: ((18, "finalbody", 4), None),
    }),
)
# Section 3.1 allow-list for the inserted statements (R2 fixed the closed name set).
CLOSED_NAMES = frozenset({"detailed_verdict", "floor_conditions", "technical_conditions", "measurement_sha256",
                          "ranking_gate"})
READ_NAMES = frozenset({"pair", "runtime", "plan", "expected_plan_sha256", "attempt", "Preflight", "FitObservation"})
READ_ATTRIBUTES = frozenset({("runtime", "fit"), ("runtime", "baselines"), ("runtime", "postgres"),
                             ("plan", "expected_measurement_sha256"), ("attempt", "preflight")})
GATE_NAME = "ranking_gate"
MAPPING_CALLS = frozenset({"all", "any", "sum"})
PUBLISH_EXTRA_CALLS = frozenset({"sorted", "list"})

ALLOWANCES = _Map({
    ATTEMPT: Scope(
        inserted=_Map({(14,): "from retrieval_w5_matched_floor import boolean_preflight"}),
        opened=_Map({
            "classify_preflight": Scope(
                inserted=_Map({(1,): "return boolean_preflight(publications, fit, FitObservation)"}),
                removed=frozenset((index,) for index in range(1, 17)),
            ),
            "MatchedAttempt": Scope(opened=_Map({"__init__": Scope(replaced=_Map({(5,): (
                (5,), "require_match(not shortfall or self._preflight is not Preflight.READY, 'fit_shortfall')")}))})),
        }),
    ),
    LAUNCH: Scope(
        inserted=_Map({(21,): "from retrieval_w5_matched_floor import launch_preflight"}),
        opened=_Map({
            "MatchedLaunchPlan": Scope(
                inserted=_Map({(11,): "expected_measurement_sha256: str | None = None"}),
                opened=_Map({"identity": Scope(inserted=_Map({(11,): _IDENTITY_BRANCH}))}),
            ),
            "run_matched_ranking": RANKING_SCOPE,
        }),
    ),
    RANK_WORKER: Scope(opened=_Map({"bind_worker_ranking_runtime": Scope(replaced=_Map({(7, "body", 2): (
        (7, "body", 2), "require_match(classify_preflight(pair, fit) is not Preflight.READY, "
                        "'w5_native_worker_partial_fit')")}))})),
})
# Which role key sets each bounded path may change in (spec item 6 table); the floor module is added to all three.
BOUNDED_ROLES = _Map({ATTEMPT: ("rank", "grade"), LAUNCH: ("rank", "grade"), FLOOR: ("rank", "grade"),
                      RANK_WORKER: ("rank",)})
# Modules the floor module may not reach at any level (no cycle through attempt.py's new import).
FLOOR_FORBIDDEN = tuple(f"tools/retrieval_w5_matched_{name}.py" for name in ("attempt", "baselines", "postgres",
                                                                              "launch"))
