"""Prepare separate native guest configurations from one generated publication."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import tomllib

from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_postgres_bootstrap import GRADE_LOGIN, PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE, GeneratedCredentials
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_native_custody_base import ConfigurationGrant


CONFIG_MEMBER = "body.cloe.toml"
CREDENTIAL_MEMBER = "pgpass.secret"
GUEST_CREDENTIAL = "/postgres-config/" + CREDENTIAL_MEMBER
CONFIG_LIMIT = 256 * 1024
PORT = 5439


@dataclass(frozen=True, slots=True)
class RoleConfiguration:
    authority: PostgresAuthority
    config_sha256: str
    credential_sha256: str

    def configuration_grant(self, observed_guest_owner):
        """Use the identity measured inside the guest when issuing its plan."""
        require_match(type(observed_guest_owner) is tuple and len(observed_guest_owner) == 2
                      and all(type(part) is int for part in observed_guest_owner)
                      and observed_guest_owner[0] >= 0 and observed_guest_owner[1] > 0,
                      "w5_generated_role_config_guest_owner")
        return ConfigurationGrant(observed_guest_owner, ((CONFIG_MEMBER, self.config_sha256),),
                                  CREDENTIAL_MEMBER, self.credential_sha256)


def _render(template, parsed, login):
    lines = template.splitlines(keepends=True)
    section, = (i for i, line in enumerate(lines) if line == "[postgres]\n")
    end = next((i for i in range(section + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    postgres = dict(parsed["postgres"])
    for key, value in (("user", login), ("password_file", GUEST_CREDENTIAL)):
        line, = (i for i in range(section + 1, end) if re.match(rf"\s*{key}\s*=", lines[i]))
        lines[line] = f"{key} = {json.dumps(value)}\n"
        postgres[key] = value
    rendered = "".join(lines)
    require_match(tomllib.loads(rendered) == parsed | {"postgres": postgres}, "w5_generated_role_config_projection")
    return rendered.encode("utf-8")


def prepare_generated_role_configurations(
    template: bytes, *, template_sha256, rank_root: Path, grade_root: Path, credentials, guest_uid, guest_gid,
):
    """Stage exact config and credential files before handing roots to native admission."""
    require_match(type(template) is bytes and 0 < len(template) <= CONFIG_LIMIT
                  and sha256(template).hexdigest() == digest_value(template_sha256)
                  and type(credentials) is GeneratedCredentials, "w5_generated_role_config_template")
    credentials.verify()
    text = template.decode("utf-8")
    data = tomllib.loads(text)
    postgres = data.get("postgres")
    graphs = data.get("graphs")
    require_match(data.get("storage") == {"backend": "postgresql"} and type(postgres) is dict
                  and set(postgres) == {"host", "port", "database", "user", "password_file"}
                  and (postgres["host"], postgres["port"], postgres["database"], postgres["user"])
                  == ("127.0.0.1", PORT, STUDY_DATABASE, PUBLISHER_LOGIN)
                  and type(postgres["password_file"]) is str and Path(postgres["password_file"]).is_absolute()
                  and Path(postgres["password_file"]).name == CREDENTIAL_MEMBER
                  and type(graphs) is list and len(graphs) == 1 and type(graphs[0]) is dict
                  and graphs[0].get("database") == STUDY_DATABASE,
                  "w5_generated_role_config_route")
    require_match(not rank_root.samefile(grade_root) and not any(rank_root.iterdir()) and not any(grade_root.iterdir()),
                  "w5_generated_role_config_roots")
    stages = []
    for login, secret, root in ((RANK_LOGIN, credentials.rank, rank_root), (GRADE_LOGIN, credentials.grade, grade_root)):
        config = _render(text, data, login)
        require_match(len(config) <= CONFIG_LIMIT, "w5_generated_role_config_projection")
        publish = bind_guest_member_publisher(root, guest_uid=guest_uid, guest_gid=guest_gid, maximum=CONFIG_LIMIT)
        stages.append((login, config, secret.encode("ascii"), publish))

    results = []
    for login, config, secret, publish in stages:
        credential_pin = publish(CREDENTIAL_MEMBER, secret)
        config_pin = publish(CONFIG_MEMBER, config)
        digest = digest_json(((CONFIG_MEMBER, config_pin),)).removeprefix("sha256:")
        results.append(RoleConfiguration(PostgresAuthority(digest, login), config_pin, credential_pin))
    rank, grade = results
    return {"rank": rank, "grade": grade}
