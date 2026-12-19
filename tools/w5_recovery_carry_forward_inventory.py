"""The retention inventory rule of 4(c) of the W5 carry-forward check (W5 recovery spec 8.1; Appendix D, B2; ADR 0245).

Between ``43d6659c`` and H only ``files`` and ``cohorts`` change, and only by addition, except the one recorded
member of ``tools-ci.python_retention``. The INV2 and INV3 additions (the 15 ``files`` entries of the table's added
paths and four cohort records) and the recorded record are frozen at their INV4 content. Entries are compared as
canonical JSON. R8 readings: base ``files`` entries keep their relative order, no ``files`` path repeats, and
cohort ids stay strictly sorted (``validate_cohorts`` requires the last; it is restated here).
"""

from __future__ import annotations

import json
from typing import Any

from w5_recovery_carry_forward_context import Context, Item
from w5_recovery_carry_forward_paths import allowed
from w5_recovery_carry_forward_profile import (
    INV_COHORTS, INVENTORY, INVENTORY_FIELDS, RECORDED_COHORT, RECORDED_MEMBER, table_added,
)

_RECORD_FIELDS = ("admission", "governing_profile", "id", "rationale", "root")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def item_4c_inventory(context: Context, item: Item, inv4: dict | None = None) -> None:
    base, head = context.json("base", INVENTORY), context.json("head", INVENTORY)
    if inv4 is None:
        raw = context.git.blob(context.inv4, INVENTORY)
        inv4 = json.loads(raw) if raw is not None else None
    if not all(isinstance(value, dict) for value in (base, head, inv4)):
        item.fail("inventory_unreadable")
        return
    assert isinstance(base, dict) and isinstance(head, dict) and isinstance(inv4, dict)
    if set(head) != set(base):
        item.fail("inv_top_level_keys", added=sorted(set(head) - set(base)), removed=sorted(set(base) - set(head)))
    for name in INVENTORY_FIELDS:
        if canonical(base.get(name)) != canonical(head.get(name)):
            item.fail("inv_other_field_changed", field=name)
    added_paths = _files(context, item, base.get("files"), head.get("files"))
    _cohorts(item, base.get("cohorts"), head.get("cohorts"), added_paths)
    _inv4_freeze(item, head, inv4)


def _entries(value: Any) -> list[dict] | None:
    if isinstance(value, list) and all(isinstance(entry, dict) and isinstance(entry.get("path"), str)
                                       for entry in value):
        return value
    return None


def _files(context: Context, item: Item, base_value: Any, head_value: Any) -> set[str]:
    base, head = _entries(base_value), _entries(head_value)
    if base is None or head is None:
        item.fail("inv_files_shape")
        return set()
    head_by_path: dict[str, dict] = {}
    for entry in head:
        if entry["path"] in head_by_path:
            item.fail("inv_files_duplicate", source="reading", path=entry["path"])
        head_by_path[entry["path"]] = entry
    base_paths = [entry["path"] for entry in base]
    for entry in base:
        if entry["path"] not in head_by_path:
            item.fail("inv_files_entry_removed", path=entry["path"])
        elif canonical(entry) != canonical(head_by_path[entry["path"]]):
            item.fail("inv_files_entry_changed", path=entry["path"])
    known = set(base_paths)
    if [entry["path"] for entry in head if entry["path"] in known] != [p for p in base_paths if p in head_by_path]:
        item.fail("inv_files_order", source="reading")
    added = {path for path in head_by_path if path not in known}
    for path in sorted(added):
        if context.changed.get(path) != "A":
            item.fail("inv_files_added_not_new", path=path)
        if not allowed(path):
            item.fail("inv_files_added_not_allowed", path=path)
    return added


def _cohorts(item: Item, base_value: Any, head_value: Any, added_paths: set[str]) -> None:
    ok = all(isinstance(value, list) and all(isinstance(record, dict) and isinstance(record.get("id"), str)
                                             for record in value) for value in (base_value, head_value))
    if not ok:
        item.fail("inv_cohorts_shape")
        return
    base = {record["id"]: record for record in base_value}
    head = {record["id"]: record for record in head_value}
    ids = [record["id"] for record in head_value]
    if len(set(ids)) != len(ids):
        item.fail("inv_cohort_reused_id")
    if ids != sorted(ids):
        item.fail("inv_cohort_ids_unsorted", source="reading")
    for identifier, record in base.items():
        if identifier not in head:
            item.fail("inv_cohort_removed", id=identifier)
        elif identifier == RECORDED_COHORT:
            _recorded(item, record, head[identifier])
        elif canonical(record) != canonical(head[identifier]):
            item.fail("inv_cohort_changed", id=identifier)
    order = [identifier for identifier in ids if identifier in base]
    if order != [record["id"] for record in base_value if record["id"] in head]:
        item.fail("inv_cohort_reordered")
    for identifier in (identifier for identifier in ids if identifier not in base):
        members = head[identifier].get("members")
        if not isinstance(members, list) or not members:
            item.fail("inv_cohort_members_shape", id=identifier)
            continue
        strays = sorted(str(member) for member in members if member not in added_paths)
        if strays:
            item.fail("inv_cohort_member_not_added_file", id=identifier, members=strays)


def _recorded(item: Item, base: dict, head: dict) -> None:
    """The ADR 0245 exception: exactly the one member added, in sorted position, every other field identical."""
    old: Any = base.get("members")
    new: Any = head.get("members")
    expected = sorted([*old, RECORDED_MEMBER]) if isinstance(old, list) and RECORDED_MEMBER not in old else None
    if expected is None or new != expected or old != sorted(old):
        item.fail("inv_recorded_members", id=RECORDED_COHORT)
    if set(base) != set(head) or any(canonical(base.get(name)) != canonical(head.get(name)) for name in _RECORD_FIELDS):
        item.fail("inv_recorded_fields", id=RECORDED_COHORT)


def _inv4_freeze(item: Item, head: dict, inv4: dict) -> None:
    head_files = {entry.get("path"): entry for entry in _entries(head.get("files")) or ()}
    inv4_files = {entry.get("path"): entry for entry in _entries(inv4.get("files")) or ()}
    for path in table_added():
        if path not in inv4_files or canonical(head_files.get(path)) != canonical(inv4_files[path]):
            item.fail("inv_inv4_files_entry", path=path)
    head_cohorts = {record.get("id"): record for record in head.get("cohorts") or () if isinstance(record, dict)}
    inv4_cohorts = {record.get("id"): record for record in inv4.get("cohorts") or () if isinstance(record, dict)}
    for identifier in (*INV_COHORTS, RECORDED_COHORT):
        frozen = inv4_cohorts.get(identifier)
        if frozen is None or canonical(head_cohorts.get(identifier)) != canonical(frozen):
            item.fail("inv_inv4_cohort", id=identifier)
