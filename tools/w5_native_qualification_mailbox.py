"""Prepare exact synthetic qualification replies in the private owner mailbox.

Adopted from the NATIVE7 (v11) handoff mailbox helper. The projection, its scope evidence, the prior inputs
(whose grant.json supplies the protocol) and the owner projection come from the reviewed attempt binding instead
of per-attempt constants. This checkout's HEAD must be the reviewed candidate (the projection evidence's and the
bundle's), whose tree fixes the host import census. Every loaded repository module must be in that census at its
pin, equal its HEAD blob and be compiled from source, checked at entry and again before anything is published.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402

from retrieval_body_study_files import publish_pinned_root_member, read_member, read_pinned_root  # noqa: E402
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json  # noqa: E402
from w5_heldout_authority_channel import private_authority_backing  # noqa: E402
from w5_native_qualification_attempt import (  # noqa: E402
    git, load, read_attempt_binding, read_host_closure, require_host, sha, verify_loaded_sources,
)
from w5_native_qualification_runtime_offer import render_runtime_offer  # noqa: E402
from w5_native_qualification_stage_frames import read_stage_frame  # noqa: E402

SOURCE = Path(__file__).resolve().parents[1]
STAGES = ("activation", "rank", "model", "grade")


def main(argv=None):
    if not __debug__ or sys.flags.optimize:
        raise RuntimeError("generated qualification requires non-optimized Python")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binding", required=True, type=Path)
    cli.add_argument("--binding-sha256", required=True)
    cli.add_argument("--mailbox", required=True, type=Path)
    cli.add_argument("--stage", required=True, choices=("offer", "publication", *STAGES))
    cli.add_argument("--expected-observation", required=True)
    cli.add_argument("--review-result", type=Path)
    cli.add_argument("--review-result-sha256")
    args = cli.parse_args(argv)
    binding = read_attempt_binding(args.binding, args.binding_sha256)
    R = binding.run_root
    root = args.mailbox
    require_host(root.is_relative_to(R / "private") and root.resolve(strict=True) == root, "mailbox_path")
    require_host(root == binding.mailbox, "mailbox_binding")
    identity = private_authority_backing(root).identity
    scope = load(binding.projection_evidence)
    require_host(not scope["native_start"] and not scope["sealed_inputs_opened"], "mailbox_scope")
    bundle_raw = (binding.projection / "bundle.json").read_bytes()
    require_host(sha(bundle_raw) == scope["bundle_sha256"], "mailbox_bundle")
    bundle = strict_json(bundle_raw, maximum_bytes=65536)
    head = git(SOURCE, "show", "-s", "--format=%H %T").decode().split()
    require_host(head == [scope["candidate"], scope["tree"]] == [bundle["candidate_commit"], bundle["candidate_tree"]],
                 "mailbox_candidate")
    pins = read_host_closure(SOURCE)
    verify_loaded_sources(SOURCE, pins=pins)
    require_host(bundle["mode"] == "generated-native-qualification" and bundle["slots"] == 72, "mailbox_bundle_mode")
    target = "publication" if args.stage == "offer" else args.stage

    def publish(name, raw):
        verify_loaded_sources(SOURCE, pins=pins)
        publish_pinned_root_member(root, name, raw, expected_identity=identity)

    with read_pinned_root(root, expected_identity=identity) as read:
        def prior_observation(name):
            raw = read_member(root, name, max_bytes=4096)
            return read(name, max_bytes=4096, expected_sha256=digest_bytes(raw))

        observation = read(f"{target}-observation.json", max_bytes=4096, expected_sha256=args.expected_observation)
        if target == "publication":
            prior_grant = load(binding.inputs["prior"] / "grant.json")
            require_host(prior_grant["mode"] == "synthetic", "mailbox_prior_grant")
            protocol = "sha256:" + prior_grant["protocol_sha256"]
            owner = binding.inputs["owner"] / "source/tools"
            envelope = render_runtime_offer(observation, bundle=bundle, scope=scope,
                                            role_bootstrap=(owner/"w5_role_source_bootstrap.py").read_bytes(), protocol=protocol)
        else:
            publication = digest_bytes(prior_observation("publication-observation.json"))
            index = STAGES.index(target)
            previous = publication if not index else digest_bytes(prior_observation(f"{STAGES[index-1]}-observation.json"))
            read_stage_frame(observation, stage=target, publication_sha256=publication, previous_sha256=previous)
    if args.stage == "offer":
        require_host(args.review_result is None, "mailbox_offer_review")
        print(envelope.decode("utf-8"))
    elif args.stage == "publication":
        require_host(args.review_result is not None and args.review_result.resolve(strict=True) == args.review_result,
                     "mailbox_review_path")
        require_host(args.review_result.is_relative_to(R / "private"), "mailbox_review_path")
        parent_identity = private_authority_backing(args.review_result.parent).identity
        with read_pinned_root(args.review_result.parent, expected_identity=parent_identity) as read:
            result = read(args.review_result.name, max_bytes=65536, expected_sha256=args.review_result_sha256)
        approval = strict_json(result, maximum_bytes=65536)
        require_host(set(approval) == {"schema","verdict","runtime_envelope_sha256","publication_observation_sha256"},
                     "mailbox_review_fields")
        require_host(approval == {
            "schema":"cloe-w5-generated-runtime-review-v1", "verdict":"pass",
            "runtime_envelope_sha256":digest_bytes(envelope), "publication_observation_sha256":args.expected_observation,
        } and result == canonical_bytes(approval), "mailbox_review_result")
        review = canonical_bytes({
            "schema":"cloe-w5-heldout-runtime-review-v1","runtime_envelope_sha256":digest_bytes(envelope),
            "review_result_sha256":digest_bytes(result),"verdict":"pass",
        })
        activation = canonical_bytes({
            "schema":"cloe-w5-native-qualification-activation-template-v1","runtime_envelope_sha256":digest_bytes(envelope),
            "review_receipt_sha256":digest_bytes(review),"cohort_sha256":scope["cohort_sha256"],"max_attempts":1,
        })
        outputs = {"runtime-envelope.json":envelope,"review-receipt.json":review,
                   "review-result.txt":result,"activation-template.json":activation}
        for name, raw in outputs.items():
            publish(name, raw)
        publish("publication-selection.json", canonical_bytes({
            "observation_sha256":args.expected_observation,
            "runtime_envelope_sha256":digest_bytes(envelope),"review_receipt_sha256":digest_bytes(review),
            "review_result_sha256":digest_bytes(result),"activation_template_sha256":digest_bytes(activation),
        }))
    else:
        require_host(args.review_result is None, "mailbox_stage_review")
        publish(f"{target}-selection.json", canonical_bytes({
            "schema":"cloe-w5-native-qualification-stage-reply-v1","stage":target,
            "request_sha256":args.expected_observation,"approved":True,
        }))


if __name__ == "__main__":
    main()
