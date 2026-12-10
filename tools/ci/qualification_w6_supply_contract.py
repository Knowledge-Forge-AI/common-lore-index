"""Exact optional artifact route and native image preparation in the native AMD64 job.

The native preparation step lives here, beside the W6 route it consumes, because
it is positioned relative to that route and ``qualification_native_contracts``
is at the file-length ceiling.
"""

from typing import Any, Sequence

DOWNLOAD = "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"
CONFIG = "CLOE_W6_SUPPLY_CONFIGURATION"
CONFIG_VALUE = "${{ vars.CLOE_W6_SUPPLY_CONFIGURATION }}"
TOKEN = "${{ github.token }}"
OUTPUT_ROOT = "${{ steps.w6-supply.outputs.root }}"
OUTPUT_ARTIFACT = "${{ steps.w6-supply.outputs.artifact-id }}"
IF_PREPARED = "${{ steps.w6-supply.outputs.artifact-id != '' }}"
RUN = "python3 -B tools/rc010_w6_hosted_supply_workflow.py"
STEPS = [
    {
        "name": "Verify Rust installed-input artifact metadata",
        "id": "w6-supply",
        "if": "${{ vars.CLOE_W6_SUPPLY_CONFIGURATION != '' }}",
        "env": {CONFIG: CONFIG_VALUE, "GH_TOKEN": TOKEN},
        "run": RUN + " prepare",
    },
    {
        "name": "Download exact Rust installed-input archive",
        "if": IF_PREPARED,
        "uses": DOWNLOAD,
        "with": {
            "artifact-ids": OUTPUT_ARTIFACT,
            "path": OUTPUT_ROOT + "/download",
            "github-token": TOKEN,
            "repository": "${{ github.repository }}",
            "run-id": "${{ steps.w6-supply.outputs.run-id }}",
            "skip-decompress": True,
            "digest-mismatch": "error",
        },
    },
    {
        "name": "Verify and stage Rust installed inputs",
        "if": IF_PREPARED,
        "env": {CONFIG: CONFIG_VALUE, "W6_SUPPLY_ROOT": OUTPUT_ROOT},
        "run": RUN + ' stage "${W6_SUPPLY_ROOT}"',
    },
]


NATIVE_GRANTS = ("CLOE_NATIVE_IMAGE_PREPARATION_GRANT", "CLOE_NATIVE_IMAGE_PREPARATION_GRANT_SHA256",
                 "CLOE_W6_INSTALLED_GRANT", "CLOE_W6_INSTALLED_GRANT_SHA256")
NATIVE_PREPARATION_RUN = "python3 -B tools/rc010_native_image_preparation.py"
NATIVE_PREPARATION: dict[str, Any] = {
    "name": "Prepare pinned native release images",
    "id": "native-preparation",
    "if": "${{ " + " || ".join(f"vars.{name} != ''" for name in NATIVE_GRANTS) + " }}",
    "env": {**{name: "${{ vars." + name + " }}" for name in NATIVE_GRANTS}, "W6_SUPPLY_ROOT": OUTPUT_ROOT},
    "run": NATIVE_PREPARATION_RUN,
}
W6_ROUTE_VIOLATION = "d12-native-amd64 requires the exact read-only W6 artifact route before D12 prepare"
NATIVE_PREPARATION_VIOLATION = (
    "d12-native-amd64 requires the exact native image preparation step immediately before D12 prepare"
)


def violations(job: dict[str, Any], steps: Sequence[dict[str, Any]], prepare_index: int) -> list[str]:
    """Admit the W6 route, then exactly one native image preparation step, immediately before D12 prepare.

    Native preparation consumes the staged W6 root and must verify the pinned
    image set before D12 prepare takes its Docker baseline.
    """
    found: list[str] = []
    permissions = job.get("permissions")
    indices = [
        idx for idx, step in enumerate(steps)
        if (step.get("id") == "w6-supply"
            or str(step.get("uses", "")).startswith("actions/download-artifact@")
            or "rc010_w6_hosted_supply_workflow.py" in str(step.get("run", "")))
    ]
    if (permissions != {"actions": "read", "contents": "read"}
            or prepare_index < 4 or indices != list(range(prepare_index - 4, prepare_index - 1))
            or list(steps[prepare_index - 4:prepare_index - 1]) != STEPS):
        found.append(W6_ROUTE_VIOLATION)
    native = [
        idx for idx, step in enumerate(steps)
        if step.get("id") == "native-preparation" or "rc010_native_image_preparation.py" in str(step.get("run", ""))
    ]
    if prepare_index < 1 or native != [prepare_index - 1] or steps[prepare_index - 1] != NATIVE_PREPARATION:
        found.append(NATIVE_PREPARATION_VIOLATION)
    return found
