"""Carry the rank custody observation into grade under a separate approved digest."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from retrieval_body_study_files import publish_member, read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_custody_base import ConfigurationEvidence, RankCustodyEvidence


SCHEMA = "cloe-w5-native-rank-custody-v2"
MAXIMUM = 8192


def custody_owner(raw):
    require_match(type(raw) is list and len(raw) == 2 and type(raw[0]) is int and type(raw[1]) is int
                  and raw[0] >= 0 and raw[1] > 0, "w5_rank_custody_envelope_owner")
    return tuple(raw)


def decode(raw: bytes, *, plan_sha256: str) -> RankCustodyEvidence:
    payload = check_keys(strict_json(raw, maximum_bytes=MAXIMUM), ("schema", "rank_custody"), "w5_rank_custody_envelope")
    require_match(payload["schema"] == SCHEMA and canonical_bytes(payload) == raw, "w5_rank_custody_envelope")
    custody = check_keys(payload["rank_custody"], ("plan_sha256", "evidence_owners", "configuration"),
                         "w5_rank_custody_envelope_fields")
    require_match(custody["plan_sha256"] == digest_value(plan_sha256)
                  and type(custody["evidence_owners"]) is list and len(custody["evidence_owners"]) == 4,
                  "w5_rank_custody_envelope_binding")
    owners = tuple(custody_owner(raw_owner) for raw_owner in custody["evidence_owners"])
    require_match(len(set(owners)) == 4, "w5_rank_custody_envelope_owner")
    config = check_keys(custody["configuration"],
                        ("credential_owner", "credential_sha256", "member_sha256", "configuration_sha256"),
                        "w5_rank_custody_envelope_config")
    member_sha256 = config["member_sha256"]
    require_match(type(member_sha256) is list and 1 <= len(member_sha256) <= 8, "w5_rank_custody_envelope_config")
    evidence = ConfigurationEvidence(custody_owner(config["credential_owner"]), digest_value(config["credential_sha256"]),
                                     tuple(digest_value(item) for item in member_sha256),
                                     digest_value(config["configuration_sha256"]))
    return RankCustodyEvidence(custody["plan_sha256"], owners, evidence)


def publish_rank_custody(authority: Path, custody: RankCustodyEvidence) -> str:
    require_match(type(custody) is RankCustodyEvidence, "w5_rank_custody_envelope_shape")
    plan = digest_value(custody.plan_sha256)
    raw = canonical_bytes({"schema": SCHEMA, "rank_custody": asdict(custody)})
    require_match(decode(raw, plan_sha256=plan) == custody, "w5_rank_custody_envelope_shape")
    publish_member(authority, f"native-custody-{plan}.json", raw)
    return sha256(raw).hexdigest()


def read_rank_custody(
    authority: Path, *, approved_rank_plan_sha256: str, approved_rank_custody_sha256: str,
) -> RankCustodyEvidence:
    plan = digest_value(approved_rank_plan_sha256)
    raw = read_member(authority, f"native-custody-{plan}.json", max_bytes=MAXIMUM,
                      expected_sha256="sha256:" + digest_value(approved_rank_custody_sha256))
    return decode(raw, plan_sha256=plan)
