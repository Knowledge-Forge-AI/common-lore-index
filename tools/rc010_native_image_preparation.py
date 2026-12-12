"""Admit and prepare the three native release images before the D12 build."""

import ast
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess

from rc010_w6_hosted_plan_materialization import verified_supply
from retrieval_supplement_primitives import strict_json

SCHEMA = "cloe-native-image-preparation-grant-v1"
PREPARATION_JOB = "d12-native-amd64"
ACTIONS_WORKFLOW = ".github/workflows/repomap-release-qualification.yml"
PSQL = Path("/usr/lib/postgresql/16/bin/psql")
FIELDS = frozenset(("schema","repository","pull_request","workflow_ordinal","attempt",
                    "base","staging","tree","image_set_sha256"))
ARCHS = {"x86_64","amd64"}


class PrerequisiteRefused(RuntimeError):
    """Controlled refusal carrying a safe code."""


def require(condition, code):
    if not condition:
        raise PrerequisiteRefused(code)


def canonical(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode()


def digest(raw):
    return sha256(raw).hexdigest()


def read_bounded(path, limit):
    with path.open("rb") as stream:
        data=stream.read(limit+1)
    require(0<len(data)<=limit,"oversized_or_empty_input")
    return data


def exact_grant(raw, expected_digest, env, payload, checkout, images):
    require(digest(raw)==expected_digest,"native_image_grant_digest")
    g=strict_json(raw,maximum_bytes=8192)
    require(type(g) is dict and set(g)==FIELDS and g["schema"]==SCHEMA,"native_image_grant_schema")
    require(type(g["pull_request"]) is int and g["pull_request"]>0
            and type(g["workflow_ordinal"]) is int and g["workflow_ordinal"]>0
            and type(g["attempt"]) is int and g["attempt"]==1,"native_image_grant_attempt")
    for key in ("base","staging","tree"):
        require(type(g[key]) is str and re.fullmatch("[0-9a-f]{40}",g[key]),"native_image_grant_git_shape")
    require(g["image_set_sha256"]==digest(canonical(images)),"native_image_grant_image_set")
    require(env.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and env.get("RUNNER_OS")=="Linux" and env.get("RUNNER_ARCH")=="X64"
            and env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_JOB")==PREPARATION_JOB,"native_image_runner")
    require(env.get("GITHUB_REPOSITORY")==g["repository"] and env.get("GITHUB_EVENT_NAME")=="pull_request"
            and env.get("GITHUB_REF")==f'refs/pull/{g["pull_request"]}/merge'
            and env.get("GITHUB_RUN_NUMBER")==str(g["workflow_ordinal"]) and env.get("GITHUB_RUN_ATTEMPT")=="1"
            and env.get("GITHUB_WORKFLOW_REF","").partition("@")[0]==f'{g["repository"]}/{ACTIONS_WORKFLOW}'
            and re.fullmatch("[1-9][0-9]*",env.get("GITHUB_RUN_ID","")),"native_image_grant_event")
    pr=payload["pull_request"]
    require(type(payload["number"]) is int and payload["number"]==g["pull_request"]
            and (pr["base"]["ref"],pr["head"]["ref"])==("main","staging")
            and (pr["base"]["repo"]["full_name"],pr["head"]["repo"]["full_name"])==(g["repository"],g["repository"])
            and (pr["base"]["sha"],pr["head"]["sha"])==(g["base"],g["staging"]),"native_image_grant_pr")
    require(checkout["head"]==env.get("GITHUB_SHA")==env.get("CANDIDATE_SHA")
            and checkout["tree"]==g["tree"]==env.get("CANDIDATE_TREE")
            and checkout["parents"]==[g["base"],g["staging"]],"native_image_grant_candidate")
    return {"grant_sha256":expected_digest,"candidate":checkout["head"],"tree":checkout["tree"],
            "run_id":env["GITHUB_RUN_ID"],"attempt":1,"runner":"github-hosted"}


def expected_images(policy_raw, probe_raw):
    pins = {}
    names = {"GUEST_MANIFEST", "GUEST_CONFIG", "POSTGRES_MANIFEST", "POSTGRES_CONFIG"}
    for node in ast.parse(probe_raw).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in names:
            pins[node.targets[0].id] = ast.literal_eval(node.value)
    require(set(pins)==names,"missing_probe_pins")
    tables = json.loads(policy_raw)["derivatives"]
    postgres = tables["postgres:16.15-trixie"]["platforms"]["amd64"]
    python = tables["python:3.12-slim-trixie"]["platforms"]["amd64"]
    require((postgres["manifest"],postgres["config"])==(pins["POSTGRES_MANIFEST"],pins["POSTGRES_CONFIG"]),
            "postgres_pin_mismatch")
    return {"guest":("docker.io/library/python@"+pins["GUEST_MANIFEST"],pins["GUEST_CONFIG"],None),
            "postgres":("docker.io/library/postgres@"+postgres["manifest"],postgres["config"],postgres["rootfs"]),
            "python312":("docker.io/library/python@"+python["manifest"],python["config"],python["rootfs"])}


def verify(expected, observed, *, system, host_arch, docker_os, docker_arch, psql_version, libpq_version):
    archs={"x86_64","amd64"}
    require(system=="Linux" and host_arch in archs and docker_os=="linux" and docker_arch in archs,
            "native_amd64_required")
    require(type(psql_version) is str and psql_version.startswith("psql (PostgreSQL) 16."),"postgres_client_required")
    require(type(libpq_version) is int and libpq_version > 0,"system_libpq_required")
    require(set(observed)==set(expected),"missing_cached_images")
    for role,(reference,config,layers) in expected.items():
        item=observed[role]
        require(item["Id"]==config and (item["Os"],item["Architecture"])==("linux","amd64"),"bad_image:"+role)
        if layers is not None:
            require(item["RootFS"]["Layers"]==layers,"bad_layers:"+role)
    return {"controller":"linux/amd64","engine":"linux/amd64","psql_major":16,"system_libpq":libpq_version,
            "images":{role:{"reference":entry[0],"configuration":entry[1]} for role,entry in expected.items()}}



def inspect_cached(engine, reference):
    result=engine("image","inspect",reference)
    if result.returncode:
        require(result.returncode == 1 and result.stdout.strip() in ("", "[]") and re.fullmatch(
            r"(?:Error response from daemon|Error): No such image: [^\r\n]+\r?\n?",result.stderr
        ),"native_image_inspect_failed")
        return None
    rows=json.loads(result.stdout)
    require(type(rows) is list and len(rows)==1,"native_image_inspect_count")
    return rows[0]


def verify_installed_grant(raw, expected_digest, native_grant, images):
    require(digest(raw)==expected_digest,"native_image_bad_installed_grant_digest")
    candidate=strict_json(raw,maximum_bytes=8192)
    require(type(candidate) is dict and candidate.get("schema")=="cloe-rust-installed-hosted-grant-v1",
            "native_image_bad_installed_grant")
    for field in ("repository","pull_request","workflow_ordinal","attempt","base","staging","tree"):
        require(type(candidate.get(field)) is type(native_grant[field]) and candidate[field]==native_grant[field],
                "native_image_installed_grant_candidate")
    pins=candidate.get("pins")
    require(type(pins) is dict,"native_image_installed_grant_pins")
    for role in ("guest","postgres"):
        reference,config,_=images[role]
        require(pins.get(role+"_manifest")==reference.split("@",1)[1]
                and pins.get(role+"_config")==config,"native_image_installed_grant_pins")
    return candidate


def prepare_images(images, engine, host, record):
    require(host["system"]=="Linux" and host["host_arch"] in ARCHS and host["docker_os"]=="linux"
            and host["docker_arch"] in ARCHS,"native_amd64_required")
    require(host["psql_version"].startswith("psql (PostgreSQL) 16.") and host["libpq_version"]>0,
            "native_client_prerequisites")
    seen={role:inspect_cached(engine,reference) for role,(reference,_,_) in images.items()}
    for role,item in seen.items():
        if item is not None:
            verify({role:images[role]},{role:item},**{key:value for key,value in host.items() if key!="psql_sha256"})
    starts=[]
    for role,item in seen.items():
        reference,config,_=images[role]
        if item is None:
            record(f"pull-intent-{role}.json",{"role":role,"reference":reference,"configuration":config})
            starts.append(role)
            result=engine("image","pull","--platform","linux/amd64",reference,timeout=300)
            require(result.returncode==0,"native_image_pull_failed:"+role)
            item=inspect_cached(engine,reference)
            require(item is not None,"native_image_missing_after_pull:"+role)
        seen[role]=item
        verify({role:images[role]},{role:item},**{key:value for key,value in host.items() if key!="psql_sha256"})
        if role in starts:
            record(f"pull-verified-{role}.json",{"role":role,"reference":reference,"configuration":config})
    measured=verify(images,seen,**{key:value for key,value in host.items() if key!="psql_sha256"})
    return measured|{"pulls_started":len(starts),"newly_requested_roles":starts,
                    "host_psql_sha256":host["psql_sha256"],"retention":"github-hosted-job-lifetime"}


def main():
    env=os.environ
    runner=Path(env["RUNNER_TEMP"])
    repo=Path(env["GITHUB_WORKSPACE"])
    require(runner==runner.resolve(strict=True) and runner.is_dir()
            and repo==repo.resolve(strict=True) and not runner.is_relative_to(repo),"native_image_runner_root")
    out=runner/"cloe-native-image-preparation"
    out.mkdir(mode=0o700)

    def record(name,value):
        fd=os.open(out/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(canonical(value))
            stream.flush()
            os.fsync(stream.fileno())

    bind={}
    try:
        git=shutil.which("git")
        if git is None:
            raise PrerequisiteRefused("native_image_git")
        def rev(*args):
            return subprocess.check_output((git,"--no-replace-objects","-C",str(repo),*args),
                                           timeout=15,text=True).strip()
        checkout={"head":rev("rev-parse","HEAD"),"tree":rev("rev-parse","HEAD^{tree}"),
                  "parents":rev("show","-s","--format=%P","HEAD").split()}
        require(not rev("status","--porcelain"),"native_image_dirty_checkout")
        images=expected_images((repo/"tools/ci/debian_stable_slim.json").read_bytes(),
                              (repo/"tools/rc010_w6_installed_guest_probe.py").read_bytes())
        raw=env.get("CLOE_NATIVE_IMAGE_PREPARATION_GRANT","").encode()
        event=strict_json(read_bounded(Path(env["GITHUB_EVENT_PATH"]),2*1024**2),maximum_bytes=2*1024**2)
        bind=exact_grant(raw,env.get("CLOE_NATIVE_IMAGE_PREPARATION_GRANT_SHA256",""),env,event,checkout,images)
        require(platform.system()=="Linux" and platform.machine() in ARCHS,"native_amd64_required")
        if env.get("CLOE_W6_INSTALLED_GRANT") or env.get("CLOE_W6_INSTALLED_GRANT_SHA256"):
            require(env.get("CLOE_W6_INSTALLED_GRANT") and env.get("CLOE_W6_INSTALLED_GRANT_SHA256"),
                    "native_image_partial_installed_grant")
            installed=verify_installed_grant(env["CLOE_W6_INSTALLED_GRANT"].encode(),
                                             env["CLOE_W6_INSTALLED_GRANT_SHA256"],
                                             strict_json(raw,maximum_bytes=8192),images)
            try:
                verified_supply(Path(env.get("W6_SUPPLY_ROOT","")),runner,installed["server_kit_sha256"],
                                installed["pins"]["package_payload_sha256"])
            except (KeyError,OSError,TypeError,ValueError):
                raise PrerequisiteRefused("native_image_invalid_installed_supply") from None
        docker=shutil.which("docker")
        if docker is None:
            raise PrerequisiteRefused("native_image_docker")
        config=out/"docker-config"
        config.mkdir(mode=0o700)
        stable_env={"PATH":os.defpath,"LC_ALL":"C","HOME":str(out)}
        def engine(*args,timeout=20):
            return subprocess.run((docker,"--config",str(config),"--host","unix:///var/run/docker.sock",*args),check=False,
                                  capture_output=True,text=True,timeout=timeout,env=stable_env)
        info=engine("info","--format","{{.OSType}} {{.Architecture}}")
        require(info.returncode==0 and len(info.stdout.split())==2,"native_image_docker_info")
        docker_os,docker_arch=info.stdout.split()
        require(docker_os=="linux" and docker_arch in ARCHS,"native_amd64_required")
        psql=subprocess.check_output((str(PSQL),"--version"),text=True,timeout=10,env=stable_env).strip()
        library=ctypes.CDLL("libpq.so.5")
        library.PQlibVersion.restype=ctypes.c_int
        host={"system":platform.system(),"host_arch":platform.machine(),"docker_os":docker_os,"docker_arch":docker_arch,
              "psql_version":psql,"psql_sha256":digest(PSQL.read_bytes()),"libpq_version":library.PQlibVersion()}
        record("preparation-intent.json",bind|{"image_set_sha256":digest(canonical(images)),"host":host})
        result=prepare_images(images,engine,host,record)
    except (PrerequisiteRefused,OSError,ValueError,KeyError,TypeError,SyntaxError,IndexError,
            AttributeError,subprocess.SubprocessError) as error:
        reason=str(error) if isinstance(error,PrerequisiteRefused) else type(error).__name__
        record("preparation-result.json",bind|{"status":"held","reason":reason})
        raise SystemExit(reason) from None
    record("preparation-result.json",bind|result|{"status":"ready"})


if __name__=="__main__":main()
