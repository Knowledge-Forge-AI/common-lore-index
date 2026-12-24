"""Items 3, 4(a), 4(b), 5 and 7 of the W5 carry-forward check (W5 recovery spec section 8.1).

Every closure is computed by a frozen copy in an isolated child (``run_frozen``): the ``43d6659c`` copies of
``matched_closure``/``source_digests``, ``static_closure`` and ``read_publication_program`` on both trees, and each
tree's own ``context_candidate_source_files`` for 4(b). The checker adds only the map comparisons. Maps are reported
by size and canonical digest; every differing member is listed.
"""

from __future__ import annotations

from hashlib import sha256
import json
from typing import Any

from w5_recovery_carry_forward_context import Context, Item, error_of
from w5_recovery_carry_forward_paths import allowed
from w5_recovery_carry_forward_profile import (
    ADDED_PROGRAM_ENTRY, MAP, PUBLICATION_PROGRAM, RANK_OVERLAYS, TREATMENT_EXCEPTIONS, W4_ROOTS,
)


def map_digest(value: Any) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def differing(left: dict, right: dict) -> list[str]:
    return sorted(key for key in set(left) | set(right) if left.get(key) != right.get(key))


def _pair(item: Item, results: dict[str, Any]) -> bool:
    """Record frozen-child errors and non-map results; True only when every result is a map."""
    errors = {name: error_of(value) for name, value in results.items() if error_of(value) is not None}
    if errors:
        item.fail("frozen_error", errors=errors)
    shapes = sorted(name for name, value in results.items() if name not in errors and not isinstance(value, dict))
    if shapes:
        item.fail("frozen_result_shape", results=shapes)
    return not errors and not shapes


def w4_entries(context: Context) -> list[str]:
    return sorted(path[len("tools/"):-3] for path in context.listings["base"]
                  if path.startswith("tools/retrieval_evaluation") and path.endswith(".py") and path.count("/") == 1)


def item_3(context: Context) -> Item:
    item = Item("3")
    results = {side: context.frozen("base", side, "w2") for side in ("base", "head")}
    if _pair(item, results):
        item.details = {"members": len(results["head"]), "sha256": map_digest(results["head"])}
        diff = differing(results["base"], results["head"])
        if diff:
            item.fail("w2_closure_changed", paths=diff)
    return item


def item_4a(context: Context) -> Item:
    item = Item("4a")
    entries = w4_entries(context)
    item.details["entries"] = len(entries)
    if context.profile.w4_entry_count is not None and len(entries) != context.profile.w4_entry_count:
        item.fail("w4_entry_count", source="reading", found=len(entries))
    argument = {"roots": list(W4_ROOTS), "entries": entries}
    results = {side: context.frozen("base", side, "closure", argument) for side in ("base", "head")}
    if _pair(item, results):
        item.details |= {"members": len(results["head"]), "sha256": map_digest(results["head"])}
        diff = differing(results["base"], results["head"])
        if diff:
            item.fail("w4_closure_changed", paths=diff)
    return item


def restricted_4b(result: dict) -> dict:
    return {path: digest for path, digest in result.items() if not (path.startswith("tools/") and path.endswith(".py"))}


def item_4b(context: Context) -> Item:
    item = Item("4b")
    results = {side: context.frozen(side, side, "w4b") for side in ("base", "head")}
    if _pair(item, results):
        base, head = restricted_4b(results["base"]), restricted_4b(results["head"])
        item.details = {"members": len(head), "sha256": map_digest(head),
                        "whole_tools_difference": differing(results["base"], results["head"])}
        diff = differing(base, head)
        if diff:
            item.fail("w4_candidate_set_changed", paths=diff)
    return item


def rank_view_map(context: Context, side: str, closure: dict, item: Item) -> dict[str, list]:
    """Item 5(b): each member mapped to ``[tracked_origin, digest]``; membership and digests checked."""
    rank = context.roles(side).get("rank", {})
    mapped = {}
    for path, digest in closure.items():
        if path.startswith("tools/"):
            entry = rank.get(path)
            if not isinstance(entry, dict) or entry.get("sha256") != digest:
                item.fail("rank_view_member", side=side, path=path)
            mapped[path] = [entry.get("tracked_origin") if isinstance(entry, dict) else None, digest]
        else:
            # R8 reading (plan-review finding F6): a src/main/python member matches its installed/ rank key.
            installed = "installed/" + path.removeprefix("src/main/python/")
            entry = rank.get(installed)
            if not path.startswith("src/main/python/") or not isinstance(entry, dict) or entry.get("sha256") != digest:
                item.fail("rank_view_installed_member", source="reading", side=side, path=path)
            mapped[path] = [path, digest]
    return mapped


def item_5(context: Context) -> Item:
    item = Item("5")
    results = {f"{view}-{side}": context.t_closure(side, view == "rank")
               for view in ("host", "rank") for side in ("base", "head")}
    if _pair(item, results):
        allowed_diff = set(TREATMENT_EXCEPTIONS)
        host = differing(results["host-base"], results["host-head"])
        item.details["host"] = {"members": len(results["host-head"]), "differing": host}
        if set(host) - allowed_diff:
            item.fail("host_view_changed", paths=sorted(set(host) - allowed_diff))
        rank = {side: rank_view_map(context, side, results[f"rank-{side}"], item) for side in ("base", "head")}
        diff = differing(rank["base"], rank["head"])
        item.details["rank"] = {"members": len(rank["head"]), "differing": diff}
        if set(diff) - allowed_diff:
            item.fail("rank_view_changed", paths=sorted(set(diff) - allowed_diff))
    overlays = {side: {path: meta for path, meta in context.listings[side].items() if path.startswith(RANK_OVERLAYS)}
                for side in ("base", "head")}
    if overlays["base"] != overlays["head"]:
        item.fail("rank_overlay_changed", paths=differing(overlays["base"], overlays["head"]))
    models = {side: context.roles(side).get("model") for side in ("base", "head")}
    origins = {side: {key: context.read(side, entry.get("tracked_origin", "")) if isinstance(entry, dict) else None
                      for key, entry in (models[side] or {}).items()} for side in ("base", "head")}
    if not models["base"] or models["base"] != models["head"] or origins["base"] != origins["head"]:
        item.fail("model_sources_changed")
    return item


def item_7(context: Context) -> Item:
    item = Item("7")
    results = {"base": context.frozen("base", "base", "program"), "head": context.frozen("base", "head", "program"),
               "own": context.frozen("head", "head", "program")}
    if not _pair(item, results):
        return item
    base, head, own = results["base"], results["head"], results["own"]
    program = base["PUBLICATION_PROGRAM"]
    if program != list(PUBLICATION_PROGRAM):
        item.fail("publication_program_pin", source="reading")
    for path in program:
        if context.listings["base"].get(path) != context.listings["head"].get(path):
            item.fail("publication_program_changed", path=path)
    for path in base["OPERATIONAL_DATA"]:
        if path != MAP and context.listings["base"].get(path) != context.listings["head"].get(path):
            item.fail("operational_data_changed", path=path)
    diff = differing(base["members"], head["members"])
    for path in diff:
        if path != MAP and not (path.startswith("tools/") and allowed(path) and path not in program):
            item.fail("program_member_not_allowed", path=path)
    if own["PROGRAM_ENTRIES"] != [*base["PROGRAM_ENTRIES"], ADDED_PROGRAM_ENTRY]:
        item.fail("program_entries_changed", found=own["PROGRAM_ENTRIES"])
    for name in ("PROGRAM_ROOTS", "PUBLICATION_PROGRAM", "OPERATIONAL_DATA"):
        if own[name] != base[name]:
            item.fail("program_constant_changed", name=name)
    missing = sorted(path for path, digest in head["members"].items() if own["members"].get(path) != digest)
    if missing:
        item.fail("program_not_superset", paths=missing)
    extra = sorted(set(own["members"]) - set(head["members"]))
    for path in extra:
        if not (path.startswith("tools/") and allowed(path) and path not in program):
            item.fail("program_extra_not_allowed", path=path)
    item.details = {"differing": diff, "extra": extra, "members": {"base": len(base["members"]),
                    "head": len(head["members"]), "head_own": len(own["members"])},
                    "program_entries": own["PROGRAM_ENTRIES"]}
    return item
