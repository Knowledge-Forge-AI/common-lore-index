"""Exact optional artifact route within the existing native AMD64 job."""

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


def violations(job: dict[str, Any], steps: Sequence[dict[str, Any]], prepare_index: int) -> list[str]:
    """Admit the pinned download only as the exact three-step read-only route."""
    permissions = job.get("permissions")
    indices = [
        idx for idx, step in enumerate(steps)
        if (step.get("id") == "w6-supply"
            or str(step.get("uses", "")).startswith("actions/download-artifact@")
            or "rc010_w6_hosted_supply_workflow.py" in str(step.get("run", "")))
    ]
    if (permissions != {"actions": "read", "contents": "read"}
            or prepare_index < 3 or indices != list(range(prepare_index - 3, prepare_index))
            or list(steps[prepare_index - 3:prepare_index]) != STEPS):
        return ["d12-native-amd64 requires the exact read-only W6 artifact route before D12 prepare"]
    return []
