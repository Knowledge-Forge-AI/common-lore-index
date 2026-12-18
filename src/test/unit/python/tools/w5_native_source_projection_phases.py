"""W5 recovery phase layers of the role-source map (ADR 0244), split from w5_native_source_projection.unit.test.

Each layer is ``(rows, earlier)``: the rows a phase re-hashed or added, as ``(member, before or None when new,
after)`` per role, and the role manifests before that phase. ``PHASES`` lists them newest first, so swapping each
layer's rows back from ``CANDIDATE`` reproduces every earlier candidate down to the pre-R1 census.
"""

# The model capsule NATIVE7 executed; no W5 recovery phase changed it.
_MODEL = "98c449731d79622eefcd11746d3c2eab03cbe7b255509d7523b6d5641db836a3"

_PRE_R1_CANDIDATE = {
    "grade": "d30123c162b83d38ac7e91376f18d521beab4ce000e47f968f45bd37528bd0bb",
    "model": _MODEL,
    "owner": "905af8060c32d2130714e78ee1623b215b2538aef9161ce9318822cd52b71eff",
    "rank": "c3bd3bb02b44860f38eac1338e4734d4fb713be2879ce228f1c98cc222414840",
}
# CLOE-RC010-W5REC-R1B (W5 recovery R1, ADR 0244): classify_preflight delegates to the new floor module, and the
# MatchedAttempt and rank-worker shortfall checks became "not READY". Each tracked row the change touched, as
# (pre-R1 sha256 or None when the row is new, candidate sha256); reverting them gives the pre-R1 candidate.
_ATTEMPT = ("tools/retrieval_w5_matched_attempt.py", "df2536778c47bb82b77e7a75c9067a1c03f1caede294e60bda6b42bb32539acc",
            "0a872e3f4af2557091c26ea9a32a8f5c0a52e62c6d8b0a0a18baf2c73b14728f")
_FLOOR = ("tools/retrieval_w5_matched_floor.py", None,
          "a309300aa54af5da388d8351ab55b966489e6bd816b00f928bcac5cab7123f29")
_WORKER = ("tools/w5_native_rank_worker.py", "792d2cfc1034e4465ce6662f307cb09b118b3867acecc1310ea4c61a015d4ee4",
           "279ace1370f987147878cacba3a72576937702c02d1df5377ad608ea5f91d9f0")
_R1_ROWS = {"grade": (_ATTEMPT, _FLOOR), "model": (), "owner": (_ATTEMPT, _FLOOR), "rank": (_ATTEMPT, _FLOOR, _WORKER)}
_PRE_R2_CANDIDATE = {
    "grade": "76abf6ddc91efc3d4b77118327e06e19aaa11dcc95c1a1341b729f3873a306b2",
    "model": _MODEL,
    "owner": "589a268c38cb38f69b60e8424e5ef38a8370e269d7da7d0419270f90255f179d",
    "rank": "20f387f49bfc78feb4cce9a40c5d91348fa2752a34d4854b9a9116c378b2a414",
}
# CLOE-RC010-W5REC-R2 (W5 recovery R2, ADR 0244): the launch gate, status mapping and terminal v2, the floor
# module's launch_preflight (T10), and the two owner readers of terminal v2. Rows as (pre-R2 sha256, candidate sha256);
# reverting them gives the R1 candidate, whose floor row is _FLOOR's.
_LAUNCH = ("tools/retrieval_w5_matched_launch.py", "715196fef362b8cb88d48b1f79ef5aa3e025cbf8d7796a3f4fbc3ce045d0d06c",
           "fe91136557327bf1f4899a879aaf296936413da4d99f32ffb7a8ec40e81561d7")
_R2_FLOOR = ("tools/retrieval_w5_matched_floor.py", _FLOOR[2],
             "cbcc1eaca74ef9e172c3fd19fc8308fec1ea43dc1f52d79a4c8bd94337522c77")
_PROBE = ("tools/w5_generated_rank_interrupt_probe.py", "c64cb4ed3c6e8f492603dc6d9ae9770d03484dc89fad1c5b1dccbe0ce72aa255",
          "7346e5c1213a0724646e2b5de61112a5bc4c1f55c28119b8ca94c8484bed54b4")
_QUALIFICATION = ("tools/w5_heldout_qualification_owner.py",
                  "1d623fa89b823edec28138e08e108445180987e23307f95eea77f2ec054c2650",
                  "95cfe3b9a9b5b49fd386eaf566f23b7e0af55a1b219d738987c99a60074fe5df")
_R2_ROWS = {"grade": (_LAUNCH, _R2_FLOOR), "model": (), "owner": (_LAUNCH, _R2_FLOOR, _PROBE, _QUALIFICATION),
            "rank": (_LAUNCH, _R2_FLOOR)}
_PRE_R3A_CANDIDATE = {
    "grade": "7e9390514c1e3a35cdbb3e461d71635a32847479ad044ef5161fd084446f0c21",
    "model": _MODEL,
    "owner": "316fe6f685f265bf988dd3266ac9811db4934a87e25f61784420f5a5edc157bd",
    "rank": "6646123361cfb94d9d7c0abd9a3f8eb845490f351252b2a517df8c8e71594664",
}
# CLOE-RC010-W5REC-R3a (W5 recovery R3a, ADR 0244, spec 3.3): the owner persists the rank journal before teardown.
# Owner-only rows as (pre-R3a sha256 or None when new, candidate sha256); rank, grade and model are unchanged.
_R3A_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_docker_native_study.py", "ff4eb03f4d5a5b8cb6fba7abca0ae113821ffab5fe1b5ba2885fb59a2a402771",
     "dcbc1225ce90b9adc0f2be53239700e0ed122940e292ea0a29fe9fc541e3260f"),
    ("tools/w5_heldout_native_owner.py", "82bd066900a12694fd9ab3439d7dfb81957b0669f365297232d79bbbbc388a6e",
     "f4083460e292d04f60f44e74fc6b2ae861475a17a9c8b5c1bf20830496dfa343"),
    ("tools/w5_native_qualification_inner.py", "c5368699218f969c6836d2439f3a91d61cbcc2a8e9604eedb3eceafbe684816c",
     "838fd770f92dd9d2311740fdfb2c07913c3fe50a83d2341e5b0b969439b9b04e"),
    ("tools/w5_native_qualification_owner.py", "c8e1fe90d1f1ab7aea3c519c89eb6d476e004777848e3da8285f64c77624745e",
     "233abbae87bd2bb293c9f810abd84c2ac1155cf716324c11634a4243e6a6b3bb"),
    ("tools/w5_native_sequential_supervisor.py", "a15e5eda565bb47d7c3cad77081009ffa932a74ea360d8427531f1a98335caa8",
     "7c3284f1ed23de39d8bf904e2ebf92bff527c69bcc8c569bcfacb8e65d89192e"),
    ("tools/w5_rank_evidence_custody.py", None, "e4fcfb6e7bd9324f87d36e0b2c9a629020d844d6901d67d9fa595198cb2c014e"))}
_PRE_R3B_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "02baf469edacd25beac06c9dc5d24280d49ec24ca44535795acf48e312384dfb"}
# CLOE-RC010-W5REC-R3b (W5 recovery R3b, ADR 0244, spec 3.3 and Appendix F): the host rank-terminal witness and the
# journal-less chain copy. Owner-only rows as (pre-R3b sha256, candidate sha256); rank, grade and model are unchanged.
_R3B_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_docker_native_study.py", "dcbc1225ce90b9adc0f2be53239700e0ed122940e292ea0a29fe9fc541e3260f",
     "d6c0f36f7d5da8f44de71b05ff6911b7dfa0e2112042cb02bcb76ebb50b9c5ff"),
    ("tools/w5_native_rank_exit_witness.py", "a7336371d0bd3bd2f052b160a8ae2240142b00df0a71b287424ca98c61663a6a",
     "1a14ecff09975e83b618a0c150f03f91c126cf3200923199401602e11eca3a7a"),
    ("tools/w5_native_sequential_supervisor.py", "7c3284f1ed23de39d8bf904e2ebf92bff527c69bcc8c569bcfacb8e65d89192e",
     "68a4e7bd729f69177c2ce641c8c0f6e6bd92324b5251c138f279def1a0f3a1b1"),
    ("tools/w5_rank_evidence_custody.py", "e4fcfb6e7bd9324f87d36e0b2c9a629020d844d6901d67d9fa595198cb2c014e",
     "f6b2e3ea8ad627e38b67b23dfe4eb47e9856be97f16b905c30812f2f0bddcbf3"),
    ("tools/w5_separated_owner_handoff.py", "b5513c9596cdfffbb664f7e559d3c485d68c2270db9d51bc4adce1a620c99447",
     "b78f38fb7e0f523bdace8f318fb8499b5373aad6a1d16f13fd5cb40ebe77b35b"))}
_PRE_R7_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "f8d39a5f4151e80e277cac071ae26e959b1b80cc492a9fe718400e159383765d"}
# CLOE-RC010-W5REC-R7 (W5 recovery R7, ADR 0244, spec 8.3 and 9 item 11): generated qualification support (the floor
# cohort, the expected plan digest, the rank-terminal frame). Owner-only rows as (pre-R7 sha256 or None when new,
# candidate sha256); rank, grade and model are unchanged.
_R7_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_generated_floor_cohort.py", None,
     "6f2a066054e6d0bf34e0fea6ad25e980c37eb8d2aef2fe6c71e77e45d411a902"),
    ("tools/w5_generated_rehearsal_fixture.py", "8f4c62642829ca59b43a392afc9194cf257c4b298408b8c9bba81a85aae41a4b",
     "fe13f698d492c848599bb0b79648a34830c5ca0f3d0a0064b7fa3169b323dc6e"),
    ("tools/w5_generated_role_staging.py", "8a27fef1e0efba0c35b15899056a2c989508e490ceda36a5a1fbff74ad0d2c0e",
     "93044260ac4677c0feae63c8978b861d46912cd557a37809825711186106900b"),
    ("tools/w5_generated_study_inputs.py", "d52c585881a036b328ecd759f97e17e72d9a5a5109dd355cde45ccb639ee72d8",
     "0aef30a1ebcf5dbf566eeb85f6150fd4733723411d59dc2dd2371e40092478c3"),
    ("tools/w5_heldout_role_staging.py", "a23b56d88782d66523b02c90778bce1fba3a98102100b789b5038ff949eaca06",
     "8ab5225a6eda537b5ea2ce4fe99864beca9fdf7f83084715daafa697c07d4bbf"),
    ("tools/w5_native_control_issuer.py", "1cd45ca8b9f133c50876c4aef989606d6a642392ecdc3ead31a17e69ce670a0b",
     "f3e1b124f1a22da04d217d182408a46ff4592487e9be1e6ff314b6319bc08cc1"),
    ("tools/w5_native_qualification_authority.py", "daac51a339a978c668680c09920b24c8286293f1698cd196728098953d226e79",
     "c5b04d6c26acf1d93943576b207d8724346b1d38c1220ea7ed3bdf7811f7c7e8"),
    ("tools/w5_native_qualification_inner.py", "838fd770f92dd9d2311740fdfb2c07913c3fe50a83d2341e5b0b969439b9b04e",
     "a59de1853af5976e55d8fc8a069eee29da9d6e43c9f106bb1700dc70b7d5146a"),
    ("tools/w5_native_qualification_live_stages.py", "153cae0b89fd66cbe4124e6439147994745659f30602a4132ecb5620617f28fd",
     "31c972c722611f13ffeac6808256fbe2a4d746d91bd2661a8e7850d9d0fd6ad9"),
    ("tools/w5_native_qualification_owner.py", "233abbae87bd2bb293c9f810abd84c2ac1155cf716324c11634a4243e6a6b3bb",
     "8cd693d9e27d767478ce8bf35fa39f1695b8ff56c431f74c5580187b301dcf78"),
    ("tools/w5_native_qualification_provision.py", "75287f8cee8e216404e7414bbd777a302bb642f0784a825e40c1d28723d86867",
     "dbaba1ab7320464ae3fdc528b41d1c86f9ba4523cd39cc2f0d7f44c7df8a2c6c"),
    ("tools/w5_native_qualification_stage_frames.py", "9f697194f690b38c6957625d2b57407d339a7f543322306c0345197e790be445",
     "b0cfc9c3492395c7dbaabdd60f3bd8d717fad228f539bdbf2317ab52d1c1d3a5"),)}
_PRE_R6M_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "65a09ef5c7023c2b9c476a67b810fecd3d56fd533fe8e152235f12235a0c8cb9"}
# CLOE-RC010-W5REC-R6m: R6b (successor launcher, a sibling of R7 from d87b6e9a) merged onto R7, plus R7 ruling F5 in the
# operational callers (not owner members). Owner-only rows as (R7 sha256, merged sha256); the custody row's R7 value
# is R3b's, because R7 did not touch it. R6b's own branch layer (owner fbd8838c from f8d39a5f) is subsumed here.
_R6M_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_heldout_role_staging.py", "8ab5225a6eda537b5ea2ce4fe99864beca9fdf7f83084715daafa697c07d4bbf",
     "0bb6b07f5e01bfae03637d08557dbda6663432bc7e5a96ae56d1222ea261bba6"),
    ("tools/w5_native_control_issuer.py", "f3e1b124f1a22da04d217d182408a46ff4592487e9be1e6ff314b6319bc08cc1",
     "d8d090bd3f12ec66329e207ad2817924fe5a8113b4ec8376feef6da21c54f397"),
    ("tools/w5_rank_evidence_custody.py", "f6b2e3ea8ad627e38b67b23dfe4eb47e9856be97f16b905c30812f2f0bddcbf3",
     "26d15bd5c40d299dd85c710c3542e249eccab55d46617248a085f80e2d817c61"))}
_PRE_R9_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "71fc542d867e94bf2616e1b4132a66c32014f2454b0ea0be2c2b484fd70ff34d"}
# CLOE-RC010-W5REC-R9 (O2 findings m6 and m7): the qualification owner's 16 KiB terminal read and the exit witness's
# unknown cleanup fact. Owner-only rows as (R6m sha256, R9 sha256); rank, grade and model are unchanged.
_R9_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_heldout_qualification_owner.py", "95cfe3b9a9b5b49fd386eaf566f23b7e0af55a1b219d738987c99a60074fe5df",
     "ff0a0df26632634a56b1a8c6b27edc3999a702a4f0da6a61cbf3315d1bf15461"),
    ("tools/w5_native_rank_exit_witness.py", "1a14ecff09975e83b618a0c150f03f91c126cf3200923199401602e11eca3a7a",
     "dadfbb627e664383c0e7460ce875bfc35c1620b23f7cb59e7a41731535e0dbba"))}
_PRE_R10_CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "28082ec480a081679296d1c8f827f92f26ca8dfb9481b81e32d109662a4c1e1f"}
# CLOE-RC010-W5REC-R10 (NATIVE10-A refused; rulings N10-1 and N10-2): the exit witness's three-member rank-authority
# census and the floor cohort's 81-line file. Owner-only rows as (R9 sha256, R10 sha256); rank, grade and model are
# unchanged.
_R10_ROWS = {"grade": (), "model": (), "rank": (), "owner": (
    ("tools/w5_generated_floor_cohort.py", "6f2a066054e6d0bf34e0fea6ad25e980c37eb8d2aef2fe6c71e77e45d411a902",
     "5bc6fda08e4f9af4ee1657245033f94be9b8e1c8d62ca8ec977528ca6dc0ef04"),
    ("tools/w5_native_rank_exit_witness.py", "dadfbb627e664383c0e7460ce875bfc35c1620b23f7cb59e7a41731535e0dbba",
     "886e21c892a136c6c62145aa9ac5e43e3a004e9951c42552a6398e3aa6a55be3"))}
CANDIDATE = _PRE_R3A_CANDIDATE | {"owner": "6a1f71fca89f8d57b340fd6118d9a0a32c880127c39d954adc90ff73a6486dea"}
PHASES = ((_R10_ROWS, _PRE_R10_CANDIDATE), (_R9_ROWS, _PRE_R9_CANDIDATE), (_R6M_ROWS, _PRE_R6M_CANDIDATE),
          (_R7_ROWS, _PRE_R7_CANDIDATE), (_R3B_ROWS, _PRE_R3B_CANDIDATE), (_R3A_ROWS, _PRE_R3A_CANDIDATE),
          (_R2_ROWS, _PRE_R2_CANDIDATE), (_R1_ROWS, _PRE_R1_CANDIDATE))
