"""Reconstruct an approved study catalog for live inventory comparison."""

from collections import Counter
import re
from collections.abc import Mapping
from typing import cast

from retrieval_body_study_files import read_member
from retrieval_public_text_study_catalog import CONSTRAINT_KEYS, ChildIndex, CreationRecord, IndexIdentity, RelationIdentity, StudyCatalog
from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match


CATALOG_MEMBER = "publication-study-catalog.json"
CATALOG_LIMIT = 96 * 1024
PG_IDENTIFIER = re.compile(r"[a-z0-9_]{1,63}\Z")
FINGERPRINT = re.compile(r"[a-f0-9]{64}\Z")


def _oid(value):
    require_match(type(value) is int and 0 < value < 2**32, "w5_catalog_oid")
    return value


def _relation(raw, name):
    row = check_keys(raw, ("name", "oid", "definition_sha256"), "w5_catalog_relation")
    fingerprint = row["definition_sha256"]
    require_match(row["name"] == name and type(fingerprint) is str and FINGERPRINT.fullmatch(fingerprint) is not None,
                  "w5_catalog_relation")
    return RelationIdentity(name, _oid(row["oid"]), fingerprint)


def _child(raw, relations, owner):
    row = check_keys(raw, ("relation", "oid", "name", "item"), "w5_catalog_child")
    relation, oid, name, item = row["relation"], _oid(row["oid"]), row["name"], row["item"]
    require_match(type(relation) is str and relation in relations and type(name) is str
                  and PG_IDENTIFIER.fullmatch(name) is not None and type(item) is str and item.isascii()
                  and len(item) <= 8192
                  and item.startswith(f"index|{oid}|{name}|{relations[relation].oid}|")
                  and item.endswith(f"|true|true|true||{owner}|p"), "w5_catalog_child")
    return ChildIndex(relation, oid, name, item)


def load_publication_catalog(controls, expected_sha256):
    """Load pinned inventory without substituting for its later PostgreSQL check."""
    raw = read_member(controls, CATALOG_MEMBER, max_bytes=CATALOG_LIMIT,
                      expected_sha256="sha256:" + digest_value(expected_sha256))
    row = check_keys(strict_json(raw, maximum_bytes=CATALOG_LIMIT),
                     ("study_identity", "owner", "batch", "entry", "children", "indexes"), "w5_catalog")
    names = StudyNames(row["study_identity"], row["owner"])
    batch, entry = _relation(row["batch"], names.batch_table), _relation(row["entry"], names.entry_table)
    keys_by_relation = cast(Mapping[str, Mapping[object, int]], CONSTRAINT_KEYS)
    counts = {key: sum(keys.values()) for key, keys in keys_by_relation.items()}
    require_match(type(row["children"]) is list and len(row["children"]) == sum(counts.values())
                  and type(row["indexes"]) is list and len(row["indexes"]) <= 4, "w5_catalog_inventory")
    children = tuple(_child(item, {"batch": batch, "entry": entry}, names.owner) for item in row["children"])
    require_match(Counter(child.relation for child in children) == counts, "w5_catalog_inventory")
    indexes = []
    for raw_index in row["indexes"]:
        index = check_keys(raw_index, ("name", "batch_id", "oid", "item"), "w5_catalog_index")
        indexes.append(IndexIdentity(index["name"], index["batch_id"], _oid(index["oid"]), entry.oid, index["item"]))
    oids = [batch.oid, entry.oid, *(child.oid for child in children), *(index.oid for index in indexes)]
    require_match(len(oids) == len(set(oids)), "w5_catalog_duplicate_oid")
    catalog = StudyCatalog(CreationRecord(names, batch, entry, children), tuple(indexes))
    require_match(canonical_bytes(catalog.to_private_dict()) == raw, "w5_catalog_wire")
    return catalog
