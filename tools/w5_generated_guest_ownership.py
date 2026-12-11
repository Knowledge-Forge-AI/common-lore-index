"""Run bounded rank/grade stat probes through their exact Docker owner."""

from hashlib import sha256
from secrets import token_hex
import subprocess

from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_engine import bind_role_engine
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_role_inspection import check_role_backings
from w5_native_role_lifecycle import RoleOwnershipUnverified, retain_unverified, run_owned_role


LABEL = "org.common-lore-index.phase"
PROBE_MOUNTS = {
    "rank": ("/attempt", "/evaluator", "/rank-authority", "/postgres-config"),
    "grade": ("/grader", "/assessment", "/grade-authority", "/postgres-config"),
}


def _parse_witness(raw, role, uid, gid):
    envelope = check_keys(strict_json(raw, maximum_bytes=8192), ("schema", "role", "uid", "gid", "owners"),
                          "w5_guest_owner_witness")
    require_match(raw == canonical_bytes(envelope) + b"\n"
                  and envelope["schema"] == "cloe-w5-generated-guest-owners-v1" and envelope["role"] == role
                  and type(envelope["uid"]) is int and type(envelope["gid"]) is int
                  and (envelope["uid"], envelope["gid"]) == (uid, gid), "w5_guest_owner_witness")
    owners = check_keys(envelope["owners"], PROBE_MOUNTS[role], "w5_guest_owner_witness")
    require_match(all(type(value) is list and len(value) == 2 and all(type(item) is int for item in value)
                      and value[0] >= 0 and value[1] > 0 for value in owners.values()), "w5_guest_owner_witness")
    return {name: tuple(value) for name, value in owners.items()}


def bind_generated_guest_owner_probe(*, docker, socket, probe, probe_sha256, timeout=20, run=subprocess.run):
    """Measure only the pinned dirent identities, with the probe disconnected from the database."""
    require_match(type(probe) is bytes and 0 < len(probe) <= 16 * 1024
                  and sha256(probe).hexdigest() == digest_value(probe_sha256), "w5_guest_owner_probe_source")
    code = probe.decode("utf-8")
    # The probe's own engine creates only owner-probe names; the study guests' engine refuses them.
    engine = bind_role_engine(docker, socket, verify_database=lambda _: False, wait_timeout=timeout, run=run,
                              owner_probe=True)

    def measure(runtime, mounts):
        runtime.validate()
        frozen = check_role_backings(**mounts)
        answers = {}
        for role, targets in PROBE_MOUNTS.items():
            selected = {target: mounts[role][target] for target in targets}
            require_match(all(not any(character in str(path) for character in (",", '"', "\n", "\r"))
                              for path in selected.values()), "w5_guest_owner_probe_path")
            # Never a study guest name: Docker inspection must show no rank or grade start before binding.
            name = f"cloe-w5-owner-probe-{role}-{token_hex(16)}"
            command = ("-I", "-B", "-c", code, role, str(runtime.uid), str(runtime.gid))
            options = ["--name", name, "--pull", "never", "--platform", "linux/arm64", "--network", "none",
                       "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
                       "--ipc", "none", "--user", f"{runtime.uid}:{runtime.gid}", "--env", "HOME=/nonexistent",
                       "--label", f"{LABEL}={runtime.phase}", "--entrypoint", "/usr/local/bin/python3", "--log-driver", "json-file",
                       "--tmpfs", "/dev/mqueue:ro,nosuid,nodev,noexec,size=4k"]
            for target, path in selected.items():
                options.extend(("--mount", f"type=bind,src={path},dst={target},readonly,bind-recursive=readonly,bind-propagation=rprivate"))
            identifier = ""
            try:
                identifier = engine["create"]((*options, runtime.image, *command))
            except BaseException as error:
                retain_unverified(error, RoleOwnershipUnverified(identifier, runtime.image, runtime.phase, name))

            def inspect(container):
                row = engine["inspect"](container)
                require_match(row.get("Name") == "/" + name, "w5_guest_owner_probe_name")
                return row

            def preflight(row):
                host, config = row["HostConfig"], row["Config"]
                observed = row["Mounts"]
                require_match(check_role_backings(**mounts) == frozen and host["NetworkMode"] == "none"
                              and host["ReadonlyRootfs"] is True and host["Privileged"] is False
                              and set(host["CapDrop"]) == {"ALL"} and not host.get("CapAdd")
                              and host["IpcMode"] == "none" and not host.get("Binds") and not host.get("VolumesFrom")
                              and all(host.get(mode) in (None, "", "private") for mode in ("PidMode", "UTSMode", "UsernsMode"))
                              and host.get("LogConfig", {}).get("Type") == "json-file"
                              and host["Tmpfs"] == {"/dev/mqueue": "ro,nosuid,nodev,noexec,size=4k"}
                              and set(host["SecurityOpt"]) in ({"no-new-privileges=true"}, {"no-new-privileges:true"})
                              and config["User"] == f"{runtime.uid}:{runtime.gid}" and tuple(config["Cmd"]) == command
                              and config["Entrypoint"] == ["/usr/local/bin/python3"]
                              and len(observed) == len(selected) and all(mount["Type"] == "bind" and mount["RW"] is False
                                                                       and mount["Propagation"] == "rprivate" for mount in observed)
                              and {mount["Destination"]: mount["Source"] for mount in observed}
                              == {target: str(path) for target, path in selected.items()}, "w5_guest_owner_probe_preflight")

            def wait(container):
                result = engine["wait"](container)
                if result == 0:
                    receipt = run((str(docker), "--host", "unix://" + str(socket), "container", "logs", "--tail", "2", container),
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False)
                    require_match(receipt.returncode == 0 and receipt.stderr == b"", "w5_guest_owner_probe_logs")
                    answers[role] = _parse_witness(receipt.stdout, role, runtime.uid, runtime.gid)
                return result

            exit_ = run_owned_role(
                identifier, image=runtime.image, phase=runtime.phase, candidate_name=name,
                inspect=inspect, preflight=preflight, start=engine["start"], wait=wait, stop=engine["stop"],
                remove=engine["remove"], census=engine["census"],
            )
            require_match(exit_.permits_terminal_verification and role in answers, "w5_guest_owner_probe_exit")
        require_match(check_role_backings(**mounts) == frozen, "w5_guest_owner_probe_backing_drift")
        rank, grade = answers["rank"], answers["grade"]
        result = ObservedGuestOwnership(rank["/attempt"], rank["/evaluator"], rank["/rank-authority"], grade["/grade-authority"],
                                        rank["/postgres-config"], grade["/postgres-config"], grade["/grader"], grade["/assessment"])
        result.verify()
        return result

    return measure
